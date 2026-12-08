"""排班业务：日历判定、模板套用、班次展开、调班与规则配置。"""

from datetime import timedelta

from sqlalchemy import select

from app.common.errors import BadRequestError, NotFoundError
from app.common.security import scoped_employee_ids
from app.common.utils import daterange, parse_date
from app.domain import approval
from app.domain.attendance import recalc_range, shift_bounds
from app.extensions import db
from app.models.org import Employee
from app.models.schedule import (
    Group, Schedule, ScheduleSegment, ScheduleTemplate, ScheduleTemplateItem,
    Shift, ShiftSwap, WorkCalendar,
)

RULE_FIELDS = (
    "flexible_minutes", "late_tolerance_minutes", "early_tolerance_minutes",
    "absent_threshold_minutes", "min_overtime_minutes",
    "max_overtime_hours_day", "max_overtime_hours_month",
)


def shifts():
    return [row.to_dict() for row in db.session.scalars(
        select(Shift).where(Shift.status == 1).order_by(Shift.id)
    ).all()]


def create_shift(data):
    from datetime import time

    shift = Shift(
        name=data["name"],
        start_time=time.fromisoformat(data["start_time"]),
        end_time=time.fromisoformat(data["end_time"]),
        cross_day=int(bool(data.get("cross_day", False))),
        break_minutes=data.get("break_minutes", 0),
        work_minutes=data.get("work_minutes", 480),
        flexible_minutes=data.get("flexible_minutes", 0),
        color=data.get("color", "#409eff"),
    )
    db.session.add(shift)
    db.session.commit()
    return shift.to_dict()


def update_shift(shift_id, data):
    from datetime import time

    shift = db.session.get(Shift, shift_id)
    if shift is None:
        raise NotFoundError("班次不存在")
    for key in ("name", "break_minutes", "work_minutes", "flexible_minutes", "color"):
        if key in data:
            setattr(shift, key, data[key])
    for key in ("start_time", "end_time"):
        if key in data:
            setattr(shift, key, time.fromisoformat(data[key]))
    if "cross_day" in data:
        shift.cross_day = int(bool(data["cross_day"]))
    db.session.commit()
    _refresh_bounds(shift_id)
    return shift.to_dict()


def sync_schedule_segments(schedule):
    """按排班快照物化时段明细；休息日（shift_id 为空）不生成时段。"""
    old = db.session.scalars(
        select(ScheduleSegment).where(ScheduleSegment.schedule_id == schedule.id)
    ).all()
    if old:
        for row in old:
            db.session.delete(row)
        db.session.flush()

    if not schedule.shift_id:
        return 0
    shift = db.session.get(Shift, schedule.shift_id)
    if shift is None:
        return 0

    start_at = schedule.shift_start
    end_at = schedule.shift_end
    if not start_at or not end_at:
        start_at, end_at = shift_bounds(schedule.schedule_date, shift)
    total = int((end_at - start_at).total_seconds() // 60)
    break_minutes = max(0, int(shift.break_minutes or 0))

    if 0 < break_minutes < total:
        work_end = end_at - timedelta(minutes=break_minutes)
        work_minutes = int(shift.work_minutes or 0) or int(
            (work_end - start_at).total_seconds() // 60
        )
        rows = (
            (1, "work", start_at, work_end, work_minutes, 1),
            (2, "break", work_end, end_at, break_minutes, 0),
        )
    else:
        work_minutes = int(shift.work_minutes or 0) or total
        rows = ((1, "work", start_at, end_at, work_minutes, 1),)

    for no, seg_type, begin, finish, minutes, paid in rows:
        db.session.add(ScheduleSegment(
            schedule_id=schedule.id,
            employee_id=schedule.employee_id,
            schedule_date=schedule.schedule_date,
            group_id=schedule.group_id,
            segment_no=no,
            segment_type=seg_type,
            plan_start=begin,
            plan_end=finish,
            plan_minutes=minutes,
            is_paid=paid,
            source=schedule.source or "generate",
            status=schedule.status or "normal",
        ))
    return len(rows)


def _refresh_bounds(schedule_id):
    """按班次配置重算单条排班的完整时间点，并同步时段明细。"""
    schedule = db.session.get(Schedule, schedule_id)
    if schedule is None:
        return
    shift = db.session.get(Shift, schedule.shift_id) if schedule.shift_id else None
    if shift:
        schedule.shift_start, schedule.shift_end = shift_bounds(schedule.schedule_date, shift)
    else:
        schedule.shift_start = schedule.shift_end = None
    sync_schedule_segments(schedule)


def schedule_query(user, employee_id=None, start=None, end=None):
    query = select(Schedule)
    if start:
        query = query.where(Schedule.schedule_date >= parse_date(start))
    if end:
        query = query.where(Schedule.schedule_date <= parse_date(end))
    if employee_id:
        query = query.where(Schedule.employee_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(Schedule.employee_id.in_(visible or [-1]))
    return query.order_by(Schedule.schedule_date, Schedule.employee_id)


def _is_workday(group, day):
    """工作日历优先；未维护日期再回退到考勤组配置。"""
    row = db.session.scalar(select(WorkCalendar).where(WorkCalendar.cal_date == day))
    if row:
        return row.day_type in ("workday", "makeup_work")
    if group.workday_type == "custom":
        return str(day.isoweekday()) in (group.workdays or "").split(",")
    if group.workday_type == "shift":
        return True
    return day.weekday() < 5


def _template_map(template_id):
    template = db.session.get(ScheduleTemplate, template_id)
    if template is None or template.status != 1:
        raise NotFoundError("排班模板不存在或已停用")
    items = db.session.scalars(
        select(ScheduleTemplateItem).where(ScheduleTemplateItem.template_id == template_id)
    ).all()
    return template.cycle_days, {item.day_index: item for item in items}


def generate(group_id, start, end, shift_id=1, employee_ids=None, template_id=None):
    group = db.session.get(Group, group_id)
    if group is None:
        raise NotFoundError("考勤组不存在")

    query = select(Employee).where(Employee.group_id == group_id, Employee.status == 1)
    if employee_ids:
        query = query.where(Employee.id.in_(employee_ids))
    employees = db.session.scalars(query).all()
    if not employees:
        raise BadRequestError("该考勤组没有可用员工")

    cycle, items = _template_map(template_id) if template_id else (None, {})
    first, last = parse_date(start), parse_date(end)
    plans = []
    for day in daterange(first, last):
        if template_id:
            item = items.get(((day - first).days % cycle) + 1)
            if item is None or item.is_rest:
                continue
            plans.append((day, item.shift_id or shift_id))
        elif _is_workday(group, day):
            plans.append((day, shift_id))
    if not plans:
        raise BadRequestError("区间内没有可排班的工作日")

    existing = set(db.session.execute(
        select(Schedule.employee_id, Schedule.schedule_date).where(
            Schedule.employee_id.in_([e.id for e in employees]),
            Schedule.schedule_date.between(first, last),
        )
    ).all())

    created = 0
    new_schedules = []
    for employee in employees:
        for day, day_shift_id in plans:
            if (employee.id, day) in existing:
                continue
            shift = db.session.get(Shift, day_shift_id)
            start_at, end_at = shift_bounds(day, shift) if shift else (None, None)
            schedule = Schedule(
                employee_id=employee.id, schedule_date=day, shift_id=day_shift_id,
                shift_start=start_at, shift_end=end_at, group_id=group_id,
                source="template" if template_id else "generate",
            )
            db.session.add(schedule)
            new_schedules.append(schedule)
            created += 1
    db.session.flush()
    for schedule in new_schedules:
        sync_schedule_segments(schedule)
    db.session.commit()
    return {"created": created, "days": len(plans), "employees": len(employees),
            "source": "template" if template_id else "group"}


def update_schedule(schedule_id, data):
    schedule = db.session.get(Schedule, schedule_id)
    if schedule is None:
        raise NotFoundError("排班记录不存在")
    for key in ("shift_id", "status", "remark", "group_id"):
        if key in data:
            setattr(schedule, key, data[key])
    if "date" in data:
        schedule.schedule_date = parse_date(data["date"])
    _refresh_bounds(schedule_id)
    db.session.commit()
    recalc_range(schedule.employee_id, schedule.schedule_date, schedule.schedule_date)
    return schedule.to_dict()


def swap_query(user, employee_id=None, status=None):
    query = select(ShiftSwap)
    if employee_id:
        query = query.where(ShiftSwap.applicant_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(ShiftSwap.applicant_id.in_(visible or [-1]))
    if status:
        query = query.where(ShiftSwap.status == status)
    return query.order_by(ShiftSwap.id.desc())


def create_swap(applicant_id, data):
    swap = ShiftSwap(
        applicant_id=applicant_id,
        target_employee_id=data.get("target_employee_id"),
        swap_date=parse_date(data["date"]),
        from_shift_id=data.get("from_shift_id"),
        to_shift_id=data.get("to_shift_id"),
        reason=data.get("reason"),
        status="pending",
    )
    db.session.add(swap)
    db.session.commit()
    return swap.to_dict()


def decide_swap(swap_id, approver_id, action, comment=None):
    swap = db.session.get(ShiftSwap, swap_id)
    if swap is None:
        raise NotFoundError("调班单不存在")

    def apply():
        applicant = db.session.scalar(select(Schedule).where(
            Schedule.employee_id == swap.applicant_id,
            Schedule.schedule_date == swap.swap_date,
        ))
        if applicant:
            applicant.shift_id = swap.to_shift_id
            applicant.source = "swap"
            _refresh_bounds(applicant.id)
        if swap.target_employee_id:
            target = db.session.scalar(select(Schedule).where(
                Schedule.employee_id == swap.target_employee_id,
                Schedule.schedule_date == swap.swap_date,
            ))
            if target:
                target.shift_id = swap.from_shift_id
                target.source = "swap"
                _refresh_bounds(target.id)
        recalc_range(swap.applicant_id, swap.swap_date, swap.swap_date)
        if swap.target_employee_id:
            recalc_range(swap.target_employee_id, swap.swap_date, swap.swap_date)

    approval.decide(swap, "shift_swap", action, approver_id, comment, on_approved=apply)
    db.session.commit()
    return swap.to_dict()


# ---------- 工作日历 ----------

def calendar_rows(start=None, end=None):
    query = select(WorkCalendar)
    if start:
        query = query.where(WorkCalendar.cal_date >= parse_date(start))
    if end:
        query = query.where(WorkCalendar.cal_date <= parse_date(end))
    return [row.to_dict() for row in db.session.scalars(
        query.order_by(WorkCalendar.cal_date)
    ).all()]


def upsert_calendar(rows):
    """批量维护日历：day_type 取 workday/weekend/holiday/makeup_work。"""
    valid = {"workday", "weekend", "holiday", "makeup_work"}
    changed = 0
    for item in rows:
        day = parse_date(item["date"])
        day_type = item.get("day_type")
        if day_type not in valid:
            raise BadRequestError(f"无效的日期类型：{day_type}")
        row = db.session.scalar(select(WorkCalendar).where(WorkCalendar.cal_date == day))
        if row is None:
            row = WorkCalendar(cal_date=day)
            db.session.add(row)
            changed += 1
        elif row.day_type != day_type:
            changed += 1
        row.day_type = day_type
        row.holiday_name = item.get("holiday_name")
        row.remark = item.get("remark")
    db.session.commit()
    return {"changed": changed}


# ---------- 排班模板 ----------

def templates():
    rows = db.session.scalars(
        select(ScheduleTemplate).where(ScheduleTemplate.status == 1).order_by(ScheduleTemplate.id)
    ).all()
    result = []
    for row in rows:
        items = db.session.scalars(
            select(ScheduleTemplateItem).where(
                ScheduleTemplateItem.template_id == row.id
            ).order_by(ScheduleTemplateItem.day_index)
        ).all()
        result.append({**row.to_dict(), "items": [item.to_dict() for item in items]})
    return result


def create_template(data):
    cycle = int(data.get("cycle_days", 7))
    if cycle not in (7, 14, 30):
        raise BadRequestError("周期天数仅支持 7 / 14 / 30")
    template = ScheduleTemplate(name=data["name"], cycle_days=cycle, status=1)
    db.session.add(template)
    db.session.flush()
    save_template_items(template.id, data.get("items", []), cycle)
    db.session.commit()
    return templates()[-1]


def save_template_items(template_id, items, cycle=None):
    template = db.session.get(ScheduleTemplate, template_id)
    if template is None:
        raise NotFoundError("排班模板不存在")
    cycle = cycle or template.cycle_days
    old = db.session.scalars(
        select(ScheduleTemplateItem).where(ScheduleTemplateItem.template_id == template_id)
    ).all()
    for row in old:
        db.session.delete(row)
    db.session.flush()
    for item in items:
        index = int(item["day_index"])
        if not 1 <= index <= cycle:
            raise BadRequestError("day_index 超出模板周期")
        db.session.add(ScheduleTemplateItem(
            template_id=template_id, day_index=index,
            shift_id=item.get("shift_id"), is_rest=int(bool(item.get("is_rest", False))),
        ))
    db.session.commit()
    return {"count": len(items)}


# ---------- 考勤组规则 ----------

def update_group(group_id, data):
    group = db.session.get(Group, group_id)
    if group is None:
        raise NotFoundError("考勤组不存在")
    for key in RULE_FIELDS:
        if key in data and data[key] is not None:
            setattr(group, key, data[key])
    if "workday_type" in data:
        group.workday_type = data["workday_type"]
    if "workdays" in data:
        group.workdays = data["workdays"]
    db.session.commit()
    return group.to_dict()
