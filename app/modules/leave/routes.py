"""请假接口。"""

from flask import request
from flask_login import current_user, login_required

from app.common.errors import BadRequestError
from app.common.response import ok, paginate
from app.common.security import own_employee_id, require

from . import bp
from . import service


def _employee():
    data = request.get_json(silent=True) or {}
    return (request.args.get("employee_id", type=int)
            or (int(data["employee_id"]) if data.get("employee_id") else None)
            or own_employee_id(current_user))


@bp.get("/leave-requests")
@login_required
def list_requests():
    query = service.query(current_user, _employee(), request.args.get("status"))
    return paginate(query, lambda row: row.to_dict(),
                    request.args.get("page", 1), request.args.get("page_size", 20))


@bp.post("/leave-requests")
@login_required
def apply_leave():
    data = request.get_json(silent=True) or {}
    if not data.get("days") and not (
        data.get("type_id") and data.get("start_time") and data.get("end_time")
    ):
        raise BadRequestError("days 或 type_id / start_time / end_time 必填")
    return ok(service.create(_employee(), data))


@bp.get("/leave-requests/<int:request_id>")
@login_required
def get_leave_request(request_id):
    """申请详情：按天明细与审批进度。"""
    return ok(service.detail(current_user, request_id))


@bp.post("/leave-requests/<int:request_id>/approve")
@login_required
@require("leave:approve")
def approve_leave(request_id):
    data = request.get_json(silent=True) or {}
    return ok(service.decide(
        request_id, current_user.id,
        data.get("action", "approve"), data.get("comment"),
    ))


@bp.post("/leave-requests/<int:request_id>/cancel")
@login_required
def cancel_leave(request_id):
    return ok(service.cancel(request_id, current_user))


@bp.delete("/leave-days/<int:day_id>")
@login_required
def delete_leave_day(day_id):
    """单天删除：审批前员工可删，审批后需数据范围为 all 的管理员。"""
    from app.common.errors import ForbiddenError
    from app.common.security import own_employee_id
    from app.extensions import db
    from app.models.leave import LeaveRequest, LeaveRequestDay

    day = db.session.get(LeaveRequestDay, day_id)
    if day is None:
        raise ForbiddenError("请假明细不存在")
    request_row = db.session.get(LeaveRequest, day.request_id)
    if request_row.status in ("approved", "rejected", "cancelled") and current_user.data_scope != "all":
        raise ForbiddenError("已审批单据只有管理员可以删除明细")
    data = request.get_json(silent=True) or {}
    return ok(service.delete_day(day_id, current_user, data.get("reason")))


@bp.get("/leave-balances")
@login_required
def leave_balances():
    return ok(service.balances(current_user, _employee()))


@bp.get("/leave-types")
@login_required
def leave_types():
    """请假申请表单的假别选项。"""
    return ok(service.types())
