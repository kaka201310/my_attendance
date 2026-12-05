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
    if not data.get("type_id") or not data.get("start_time") or not data.get("end_time"):
        raise BadRequestError("type_id / start_time / end_time 必填")
    return ok(service.create(_employee(), data))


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


@bp.get("/leave-balances")
@login_required
def leave_balances():
    return ok(service.balances(current_user, _employee()))


@bp.get("/leave-types")
@login_required
def leave_types():
    """请假申请表单的假别选项。"""
    return ok(service.types())
