"""加班业务：日历判定、规则校验、审批认定与单一调休账本入账。"""

from sqlalchemy import select

from app.common.errors import BadRequestError, NotFoundError
from app.common.security import scoped_employee_ids
from app.common.utils import D, hours_between, money, parse_dt
from app.domain import approval, events
from app.extensions import db
from app.models.org import Employee
from app.models.leave import LeaveBalance, LeaveType
from app.models.overtime import OvertimeRequest
from app.models.schedule import Group, WorkCalendar

# 调休折算倍率：工作日 1:1，周末 1:1.5，法定节假日 1:2，调休上班日按工作日
COMPOFF_RATE = {"workday": D("1"), "weekend": D("1.5"),
                "holiday": D("2"), "makeup_work": D("1")}

DAY_TYPE_TO_OT = {"workday": "workday", "makeup_work": "makeup_work",
                  "weekend": "weekend", "holiday": "holiday"}


def resolve_ot_type(day):
    """加班类型以工作日历为准；日历未维护时回退到星期判断。"""
    row = db.session.scalar(select(WorkCalendar).where(WorkCalendar.cal_date == day))
    if row:
        return DAY_TYPE_TO_OT.get(row.day_type, "workday" if day.weekday() < 5 else "weekend")
    return "workday" if day.weekday() < 5 else "weekend"


def _group_of(employee_id):
    employee = db.session.get(Employee, employee_id)
    return db.session.get(Group, employee.group_id) if employee else None


def create(employee_id, data):
    start = parse_dt(data["start_time"])
    end = parse_dt(data["end_time"])
    if end <= start:
        raise BadRequestError("结束时间必须晚于开始时间")
    hours = hours_between(start, end)
    if hours <= 0:
        raise BadRequestError("加班时长必须大于 0")

    group = _group_of(employee_id)
    min_minutes = group.min_overtime_minutes if group else 30
    max_hours = D(group.max_overtime_hours_day) if group else D("4")
    if hours * 60 < min_minutes:
        raise BadRequestError(f"加班不足 {min_minutes} 分钟不予认定")
    if hours > max_hours:
        raise BadRequestError(f"单日加班不得超过 {float(max_hours):g} 小时")

    ot_type = resolve_ot_type(start.date())
    request = OvertimeRequest(
        employee_id=employee_id, work_date=start.date(),
        start_time=start, end_time=end, hours=hours, ot_type=ot_type,
        compensation=data.get("compensation", "compoff"),
        work_content=data.get("work_content"),
        reason=data.get("reason"), status="pending",
    )
    db.session.add(request)
    db.session.commit()
    return request.to_dict()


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
    return query.order_by(OvertimeRequest.id.desc())


def decide(request_id, approver_id, action, comment=None, recognized=None):
    """审批通过时可调整认定工时与调休工时。"""
    request = db.session.get(OvertimeRequest, request_id)
    if request is None:
        raise NotFoundError("加班单不存在")
    recognized = recognized or {}

    def apply():
        actual = D(recognized.get("actual_hours") or request.hours)
        if actual <= 0:
            raise BadRequestError("认定工时必须大于 0")
        rate = COMPOFF_RATE.get(request.ot_type, D("1"))
        comp = D(recognized.get("comp_hours") if recognized.get("comp_hours") is not None
                 else money(actual * rate))
        if comp < 0:
            raise BadRequestError("调休工时不能为负数")

        request.actual_hours = money(actual)
        request.comp_hours = money(comp)
        if recognized.get("work_content"):
            request.work_content = recognized["work_content"]
        if request.compensation == "compoff":
            events.emit_domain_event(
                "overtime_compoff", request.employee_id, request.id,
                {"hours": str(comp), "year": request.work_date.year},
            )
        events.mark_daily_dirty(request.employee_id, [request.work_date])

    approval.decide(request, "overtime", action, approver_id, comment,
                    on_approved=apply if action == "approve" else None)
    if action != "approve":
        events.mark_daily_dirty(request.employee_id, [request.work_date])
    db.session.commit()
    return request.to_dict()


def compoff(user, employee_id=None):
    """调休余额统一从 lv_balance 的 compoff 账本读取。"""
    type_id = db.session.scalar(select(LeaveType.id).where(LeaveType.code == "compoff"))
    if not type_id:
        return []
    query = select(LeaveBalance).where(LeaveBalance.type_id == type_id)
    if employee_id:
        query = query.where(LeaveBalance.employee_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(LeaveBalance.employee_id.in_(visible or [-1]))
    return [{
        **row.to_dict(),
        "remaining_hours": float(row.remaining),
    } for row in db.session.scalars(query.order_by(LeaveBalance.year.desc())).all()]
