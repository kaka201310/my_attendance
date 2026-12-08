"""请假业务：申请校验、审批联动、余额冻结与扣减。"""

from sqlalchemy import select

from app.common.errors import BadRequestError, NotFoundError
from app.common.security import scoped_employee_ids
from app.common.utils import daterange, hours_between, parse_dt
from app.domain import approval, events
from app.extensions import db
from app.modules.leave import balance
from app.models.leave import LeaveBalance, LeaveRequest, LeaveType


def create(employee_id, data):
    leave_type = db.session.get(LeaveType, data.get("type_id"))
    if leave_type is None or leave_type.status != 1:
        raise BadRequestError("假期类型无效")

    start = parse_dt(data["start_time"])
    end = parse_dt(data["end_time"])
    if end <= start:
        raise BadRequestError("结束时间必须晚于开始时间")
    hours = hours_between(start, end)
    if hours <= 0:
        raise BadRequestError("请假时长必须大于 0")
    if leave_type.max_hours and hours > leave_type.max_hours:
        raise BadRequestError("超过单次请假上限")

    if leave_type.need_balance:
        balance.freeze(employee_id, leave_type.id, start.year, hours)

    request = LeaveRequest(
        employee_id=employee_id, type_id=leave_type.id,
        start_time=start, end_time=end, duration_hours=hours,
        reason=data.get("reason"), attachment_ids=data.get("attachments"),
        status="pending",
    )
    db.session.add(request)
    db.session.commit()
    return request.to_dict()


def query(user, employee_id=None, status=None):
    query = select(LeaveRequest)
    if employee_id:
        query = query.where(LeaveRequest.employee_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(LeaveRequest.employee_id.in_(visible or [-1]))
    if status:
        query = query.where(LeaveRequest.status == status)
    return query.order_by(LeaveRequest.id.desc())


def decide(request_id, approver_id, action, comment=None):
    request = db.session.get(LeaveRequest, request_id)
    if request is None:
        raise NotFoundError("请假单不存在")
    leave_type = db.session.get(LeaveType, request.type_id)

    def apply():
        if leave_type.need_balance:
            balance.deduct(request.employee_id, leave_type.id,
                           request.start_time.year, request.duration_hours)
        events.mark_daily_dirty(
            request.employee_id,
            daterange(request.start_time.date(), request.end_time.date()),
        )

    approval.decide(request, "leave", action, approver_id, comment,
                    on_approved=apply if action == "approve" else None)
    if action != "approve" and leave_type.need_balance:
        balance.release(request.employee_id, leave_type.id,
                        request.start_time.year, request.duration_hours)
    db.session.commit()
    return request.to_dict()


def cancel(request_id, user):
    request = db.session.get(LeaveRequest, request_id)
    if request is None:
        raise NotFoundError("请假单不存在")
    from app.common.security import own_employee_id

    if own_employee_id(user) != request.employee_id and user.data_scope != "all":
        from app.common.errors import ForbiddenError
        raise ForbiddenError("只能撤销本人申请")
    leave_type = db.session.get(LeaveType, request.type_id)

    def on_cancel():
        if leave_type.need_balance:
            balance.release(request.employee_id, leave_type.id,
                            request.start_time.year, request.duration_hours)
        events.mark_daily_dirty(
            request.employee_id,
            daterange(request.start_time.date(), request.end_time.date()),
        )

    approval.cancel(request, on_cancelled=on_cancel)
    db.session.commit()
    return request.to_dict()


def types():
    return [row.to_dict() for row in db.session.scalars(
        select(LeaveType).where(LeaveType.status == 1).order_by(LeaveType.id)
    ).all()]


def balances(user, employee_id=None):
    query = select(LeaveBalance, LeaveType.name).join(
        LeaveType, LeaveType.id == LeaveBalance.type_id
    )
    if employee_id:
        query = query.where(LeaveBalance.employee_id == employee_id)
    else:
        visible = scoped_employee_ids(user)
        if visible is not None:
            query = query.where(LeaveBalance.employee_id.in_(visible or [-1]))
    return [
        {**row.to_dict(), "type_name": name}
        for row, name in db.session.execute(query.order_by(LeaveBalance.year.desc())).all()
    ]
