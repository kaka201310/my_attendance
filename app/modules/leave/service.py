"""请假业务：按天假单、混提审批、额度校验与单天删除。

lv_request 只是审批容器，业务字段全在 lv_request_day；
额度由 balance.py 按天重放推导，服务层只负责写事实表与状态流转。
"""

from sqlalchemy import case, select

from app.common.codes import assign_request_no
from app.common.errors import BadRequestError, ForbiddenError, NotFoundError
from app.common.security import own_employee_id, scoped_employee_ids
from app.common.utils import D, daterange, hours_between, now, parse_date, parse_dt
from app.domain import approval, events, overlap
from app.extensions import db
from app.modules.leave import balance
from app.models.leave import LeaveRequest, LeaveRequestDay, LeaveType
from app.models.org import Employee


def _type(type_id):
    leave_type = db.session.get(LeaveType, type_id)
    if leave_type is None or leave_type.status != 1:
        raise BadRequestError("假期类型无效")
    return leave_type


def _derived_times(day, hours, period, item=None):
    """由请假日期、时段和时长推导展示用起止时间；显式时间优先。"""
    from datetime import datetime, timedelta

    item = item or {}
    if item.get("start_time") and item.get("end_time"):
        return parse_dt(item["start_time"]), parse_dt(item["end_time"])
    start_hour = 13 if period in ("afternoon", "pm") else 9
    start = datetime.combine(day, datetime.min.time()) + timedelta(hours=start_hour)
    return start, start + timedelta(hours=float(hours))


def _normalize_days(data):
    """把请求归一为 [{type_id, leave_date, start_time, end_time, hours, period, reason}]。

    支持两种入参：
    - days 数组（混提，每个假别可不同）
    - 旧格式 type_id + start_time/end_time，按天展开
    """
    result = []
    if data.get("days"):
        for item in data["days"]:
            if not item.get("type_id") or not item.get("leave_date"):
                raise BadRequestError("days 每项需要 type_id 与 leave_date")
            hours = D(item.get("hours"))
            if hours <= 0:
                raise BadRequestError("请假时长必须大于 0")
            day = parse_date(item["leave_date"])
            period = item.get("period", "full")
            start, end = _derived_times(day, hours, period, item)
            result.append({
                "type_id": int(item["type_id"]),
                "leave_date": day,
                "start_time": start, "end_time": end,
                "hours": hours,
                "period": period,
                "reason": item.get("reason") or data.get("reason"),
            })
        return result

    type_id = data.get("type_id")
    start = parse_dt(data["start_time"])
    end = parse_dt(data["end_time"])
    if end <= start:
        raise BadRequestError("结束时间必须晚于开始时间")
    hours = hours_between(start, end)
    if hours <= 0:
        raise BadRequestError("请假时长必须大于 0")
    for day in daterange(start.date(), end.date()):
        from datetime import datetime, timedelta
        day_start = max(start, datetime.combine(day, datetime.min.time()))
        day_end = min(end, datetime.combine(day + timedelta(days=1), datetime.min.time()))
        day_hours = hours_between(day_start, day_end)
        if day_hours > 0:
            result.append({
                "type_id": int(type_id), "leave_date": day,
                "start_time": day_start, "end_time": day_end,
                "hours": day_hours, "period": "custom" if day_hours < 8 else "full",
                "reason": data.get("reason"),
            })
    return result


def create(employee_id, data):
    specs = _normalize_days(data)
    if not specs:
        raise BadRequestError("请假明细不能为空")

    # 单次上限按每个假别合计判断
    totals = {}
    for spec in specs:
        totals[spec["type_id"]] = totals.get(spec["type_id"], D(0)) + spec["hours"]
        _type(spec["type_id"])
    for type_id, total in totals.items():
        leave_type = db.session.get(LeaveType, type_id)
        if leave_type.max_hours and total > leave_type.max_hours:
            raise BadRequestError("超过单次请假上限")

    balance.check_quota(employee_id, specs)
    # 同一员工待审批/已通过的假单不得有时间重叠
    overlap.ensure_no_overlap(
        employee_id, specs, LeaveRequest, LeaveRequestDay, "请假", "leave_date"
    )

    request = LeaveRequest(employee_id=employee_id, status="pending")
    db.session.add(request)
    assign_request_no(request, "LO")
    for spec in specs:
        db.session.add(LeaveRequestDay(
            request_id=request.id, employee_id=employee_id,
            type_id=spec["type_id"], leave_date=spec["leave_date"],
            start_time=spec.get("start_time"), end_time=spec.get("end_time"),
            hours=spec["hours"], period=spec["period"], reason=spec["reason"],
            attachment_ids=data.get("attachments"), status="active",
        ))
    db.session.commit()
    return request.to_dict()


def detail(user, request_id):
    """申请详情：按天明细 + 审批进度，带数据范围校验。"""
    from app.models.auth import User

    request = db.session.get(LeaveRequest, request_id)
    if request is None:
        raise NotFoundError("请假单不存在")
    visible = scoped_employee_ids(user)
    if visible is not None and request.employee_id not in visible:
        raise ForbiddenError("无权查看该请假单")

    employee = db.session.get(Employee, request.employee_id)
    approver = db.session.get(User, request.approver_id) if request.approver_id else None
    data = request.to_dict()
    data["employee_name"] = employee.name if employee else ("员工 #%s" % request.employee_id)
    data["approver_name"] = (approver.real_name or approver.username) if approver else None
    data["approvals"] = approval.history("leave", request_id)
    return data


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
    # 待审批置顶，其余按创建时间/ID 倒序
    pending_first = case((LeaveRequest.status == "pending", 0), else_=1)
    return query.order_by(pending_first.asc(), LeaveRequest.id.desc())


def _active_days(request_id):
    return db.session.scalars(
        select(LeaveRequestDay).where(
            LeaveRequestDay.request_id == request_id,
            LeaveRequestDay.status == "active",
        ).order_by(LeaveRequestDay.leave_date, LeaveRequestDay.id)
    ).all()


def decide(request_id, approver_id, action, comment=None):
    request = db.session.get(LeaveRequest, request_id)
    if request is None:
        raise NotFoundError("请假单不存在")
    days = _active_days(request_id)

    def on_approved():
        for day in days:
            day.approved_at = now()
        events.mark_daily_dirty(
            request.employee_id, [day.leave_date for day in days]
        )

    approval.decide(request, "leave", action, approver_id, comment,
                    on_approved=on_approved if action == "approve" else None)
    if action != "approve":
        events.mark_daily_dirty(
            request.employee_id, [day.leave_date for day in days]
        )
    db.session.commit()
    return request.to_dict()


def cancel(request_id, user):
    request = db.session.get(LeaveRequest, request_id)
    if request is None:
        raise NotFoundError("请假单不存在")
    if own_employee_id(user) != request.employee_id and user.data_scope != "all":
        raise ForbiddenError("只能撤销本人申请")
    days = _active_days(request_id)

    def on_cancelled():
        events.mark_daily_dirty(
            request.employee_id, [day.leave_date for day in days]
        )

    approval.cancel(request, on_cancelled=on_cancelled)
    db.session.commit()
    return request.to_dict()


def delete_day(day_id, user, reason=None):
    """单天删除：只改该行状态并留痕；最后一天删除时整单自动取消。

    权限约定：审批前员工可删，审批后仅管理员可删；权限校验在路由层按
    user.data_scope 处理，服务层负责状态与留痕。
    """
    day = db.session.get(LeaveRequestDay, day_id)
    if day is None:
        raise NotFoundError("请假明细不存在")
    request = db.session.get(LeaveRequest, day.request_id)
    if day.status != "active":
        raise BadRequestError("该明细已删除")
    if own_employee_id(user) != day.employee_id and user.data_scope != "all":
        raise ForbiddenError("只能删除本人申请")

    day.status = "deleted"
    day.deleted_at = now()
    day.deleted_by = user.id
    day.delete_reason = reason

    events.mark_daily_dirty(day.employee_id, [day.leave_date])
    if not _active_days(day.request_id) and request.status in ("draft", "pending"):
        approval.cancel(request)
    db.session.commit()
    return request.to_dict()


def types():
    return [row.to_dict() for row in db.session.scalars(
        select(LeaveType).where(LeaveType.status == 1).order_by(LeaveType.id)
    ).all()]


def balances(user, employee_id=None):
    if employee_id:
        return balance.balances(employee_id)
    visible = scoped_employee_ids(user)
    if visible is None:
        visible = db.session.scalars(select(Employee.id)).all()
    result = []
    for emp in visible:
        for row in balance.balances(emp):
            result.append({**row, "employee_id": emp})
    return result
