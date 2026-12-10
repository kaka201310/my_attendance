"""加班业务：按天实体、混提审批、日历判定与单天删除。

ot_request 是审批容器，业务字段全在 ot_request_day；
创建支持 days 数组混提（兼容旧 start_time/end_time 单天入参）；
审批按天认定工时并打 approved_at，调休折算按天累加发事件；
单天删除只改明细状态并留痕，最后一天删除时整单自动取消。
"""

from datetime import datetime, timedelta

from sqlalchemy import case, select

from app.common.codes import assign_request_no
from app.common.errors import BadRequestError, ForbiddenError, NotFoundError
from app.common.security import own_employee_id, scoped_employee_ids
from app.common.utils import D, daterange, hours_between, money, now, parse_date, parse_dt
from app.domain import approval, events, overlap
from app.extensions import db
from app.models.org import Employee
from app.models.leave import LeaveType
from app.models.overtime import OvertimeRequest, OvertimeRequestDay
from app.models.schedule import Group, WorkCalendar

# 调休折算倍率：工作日 1:1，周末 1:1.5，法定节假日 1:2，调休上班日按工作日
COMPOFF_RATE = {"workday": D("1"), "weekend": D("1.5"),
                "holiday": D("2"), "makeup_work": D("1")}

DAY_TYPE_TO_OT = {"workday": "workday", "makeup_work": "makeup_work",
                  "weekend": "weekend", "holiday": "holiday"}

# 申请表单可选的加班类型；auto 表示由工作日历判定
OT_TYPES = [
    {"code": "auto", "name": "自动判定"},
    {"code": "workday", "name": "工作日"},
    {"code": "makeup_work", "name": "调休上班"},
    {"code": "weekend", "name": "周末"},
    {"code": "holiday", "name": "法定节假日"},
]


def types():
    return OT_TYPES


def resolve_ot_type(day):
    """加班类型以工作日历为准；日历未维护时回退到星期判断。"""
    row = db.session.scalar(select(WorkCalendar).where(WorkCalendar.cal_date == day))
    if row:
        return DAY_TYPE_TO_OT.get(row.day_type, "workday" if day.weekday() < 5 else "weekend")
    return "workday" if day.weekday() < 5 else "weekend"


def _group_of(employee_id):
    employee = db.session.get(Employee, employee_id)
    return db.session.get(Group, employee.group_id) if employee else None


def _normalize_days(data):
    """归一为 [{work_date, start_time, end_time, hours, ot_type, ...}]。

    - days 数组（混提，每天独立日期/时段）
    - 旧格式 start_time + end_time，跨天按自然日展开
    """
    result = []
    if data.get("days"):
        for item in data["days"]:
            if not item.get("start_time") or not item.get("end_time"):
                raise BadRequestError("days 每项需要 start_time 与 end_time")
            result.append(_build_day_spec(
                parse_dt(item["start_time"]), parse_dt(item["end_time"]), item
            ))
        return result

    start = parse_dt(data["start_time"])
    end = parse_dt(data["end_time"])
    for day in daterange(start.date(), end.date()):
        day_start = max(start, datetime.combine(day, datetime.min.time()))
        day_end = min(end, datetime.combine(day + timedelta(days=1), datetime.min.time()))
        if day_end > day_start:
            result.append(_build_day_spec(day_start, day_end, data))
    return result


def _build_day_spec(start, end, data):
    if end <= start:
        raise BadRequestError("结束时间必须晚于开始时间")
    hours = hours_between(start, end)
    if hours <= 0:
        raise BadRequestError("加班时长必须大于 0")
    selected = data.get("ot_type") or "auto"
    if selected == "auto":
        ot_type = resolve_ot_type(start.date())
    elif selected in {item["code"] for item in OT_TYPES}:
        ot_type = selected
    else:
        raise BadRequestError("加班类型无效")
    return {
        "start_time": start, "end_time": end, "hours": hours,
        "work_date": start.date(), "ot_type": ot_type,
        "compensation": data.get("compensation", "compoff"),
        "work_content": data.get("work_content"),
        "reason": data.get("reason"),
        "attachment_ids": data.get("attachment_ids"),
    }


def create(employee_id, data):
    specs = _normalize_days(data)
    if not specs:
        raise BadRequestError("加班明细不能为空")

    group = _group_of(employee_id)
    min_minutes = group.min_overtime_minutes if group else 30
    max_hours = D(group.max_overtime_hours_day) if group else D("4")
    for spec in specs:
        if spec["hours"] * 60 < min_minutes:
            raise BadRequestError(f"加班不足 {min_minutes} 分钟不予认定")
        if spec["hours"] > max_hours:
            raise BadRequestError(f"单日加班不得超过 {float(max_hours):g} 小时")

    # 同一员工待审批/已通过的加班单不得有时间重叠
    overlap.ensure_no_overlap(
        employee_id, specs, OvertimeRequest, OvertimeRequestDay, "加班", "work_date"
    )

    request = OvertimeRequest(employee_id=employee_id, status="pending")
    db.session.add(request)
    assign_request_no(request, "OT")
    for spec in specs:
        db.session.add(OvertimeRequestDay(
            request_id=request.id, employee_id=employee_id,
            work_date=spec["work_date"], start_time=spec["start_time"],
            end_time=spec["end_time"], hours=spec["hours"], ot_type=spec["ot_type"],
            compensation=spec["compensation"], work_content=spec["work_content"],
            attachment_ids=spec["attachment_ids"], reason=spec["reason"],
            status="active",
        ))
    db.session.commit()
    return request.to_dict()


def detail(user, request_id):
    """申请详情：按天明细 + 审批进度，带数据范围校验。"""
    from app.models.auth import User

    request = db.session.get(OvertimeRequest, request_id)
    if request is None:
        raise NotFoundError("加班单不存在")
    visible = scoped_employee_ids(user)
    if visible is not None and request.employee_id not in visible:
        raise ForbiddenError("无权查看该加班单")

    employee = db.session.get(Employee, request.employee_id)
    approver = db.session.get(User, request.approver_id) if request.approver_id else None
    data = request.to_dict()
    data["employee_name"] = employee.name if employee else ("员工 #%s" % request.employee_id)
    data["approver_name"] = (approver.real_name or approver.username) if approver else None
    data["approvals"] = approval.history("overtime", request_id)
    return data


def query(user, employee_id=None, status=None):
    query = select(OvertimeRequest)
    if employee_id:
        query = query.where(OvertimeRequest.employee_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(OvertimeRequest.employee_id.in_(visible or [-1]))
    if status:
        query = query.where(OvertimeRequest.status == status)
    # 待审批置顶，其余按创建时间/ID 倒序
    pending_first = case((OvertimeRequest.status == "pending", 0), else_=1)
    return query.order_by(pending_first.asc(), OvertimeRequest.id.desc())


def _active_days(request_id):
    return db.session.scalars(
        select(OvertimeRequestDay).where(
            OvertimeRequestDay.request_id == request_id,
            OvertimeRequestDay.status == "active",
        ).order_by(OvertimeRequestDay.work_date, OvertimeRequestDay.id)
    ).all()


def decide(request_id, approver_id, action, comment=None, recognized=None):
    """审批通过时按天认定工时与调休工时，逐天打标并发调休事件。"""
    request = db.session.get(OvertimeRequest, request_id)
    if request is None:
        raise NotFoundError("加班单不存在")
    recognized = recognized or {}
    days = _active_days(request_id)

    def apply():
        dirty = []
        for day in days:
            per_day = recognized.get("days", {}).get(str(day.id), {}) if recognized.get("days") else {}
            actual = D(per_day.get("actual_hours") or recognized.get("actual_hours") or day.hours)
            if actual <= 0:
                raise BadRequestError("认定工时必须大于 0")
            rate = COMPOFF_RATE.get(day.ot_type, D("1"))
            comp_value = per_day.get("comp_hours") if per_day.get("comp_hours") is not None \
                else recognized.get("comp_hours")
            comp = D(comp_value if comp_value is not None else money(actual * rate))
            if comp < 0:
                raise BadRequestError("调休工时不能为负数")

            day.actual_hours = money(actual)
            day.comp_hours = money(comp)
            day.approved_at = now()
            content = per_day.get("work_content") or recognized.get("work_content")
            if content:
                day.work_content = content
            if day.compensation == "compoff":
                events.emit_domain_event(
                    "overtime_compoff", request.employee_id, day.id,
                    {"hours": str(comp), "year": day.work_date.year,
                     "work_date": day.work_date.isoformat()},
                )
            dirty.append(day.work_date)
        events.mark_daily_dirty(request.employee_id, dirty)

    approval.decide(request, "overtime", action, approver_id, comment,
                    on_approved=apply if action == "approve" else None)
    if action != "approve":
        events.mark_daily_dirty(request.employee_id, [d.work_date for d in days])
    db.session.commit()
    return request.to_dict()


def delete_day(day_id, user, reason=None):
    """单天删除：只改该行状态并留痕；最后一天删除时整单自动取消。"""
    day = db.session.get(OvertimeRequestDay, day_id)
    if day is None:
        raise NotFoundError("加班明细不存在")
    request_row = db.session.get(OvertimeRequest, day.request_id)
    if day.status != "active":
        raise BadRequestError("该明细已删除")
    if own_employee_id(user) != day.employee_id and user.data_scope != "all":
        raise ForbiddenError("只能删除本人申请")

    day.status = "deleted"
    day.deleted_at = now()
    day.deleted_by = user.id
    day.delete_reason = reason

    events.mark_daily_dirty(day.employee_id, [day.work_date])
    if not _active_days(day.request_id) and request_row.status in ("draft", "pending"):
        approval.cancel(request_row)
    db.session.commit()
    return request_row.to_dict()


def compoff(user, employee_id=None):
    """调休余额由请假域的按天重放汇总得出。"""
    from app.modules.leave.balance import comp_type_id, summary

    type_id = comp_type_id()
    if not type_id:
        return []
    if employee_id:
        targets = [employee_id]
    else:
        visible = scoped_employee_ids(user)
        targets = visible if visible is not None else db.session.scalars(
            select(Employee.id)
        ).all()
    return [{**summary(emp, type_id), "employee_id": emp} for emp in targets]
