"""加班接口。"""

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


@bp.get("/overtime-requests")
@login_required
def list_requests():
    query = service.query(current_user, _employee(), request.args.get("status"))
    return paginate(query, lambda row: row.to_dict(),
                    request.args.get("page", 1), request.args.get("page_size", 20))


@bp.post("/overtime-requests")
@login_required
def apply_overtime():
    data = request.get_json(silent=True) or {}
    if not data.get("start_time") or not data.get("end_time"):
        raise BadRequestError("start_time / end_time 必填")
    return ok(service.create(_employee(), data))


@bp.post("/overtime-requests/<int:request_id>/approve")
@login_required
@require("overtime:approve")
def approve_overtime(request_id):
    data = request.get_json(silent=True) or {}
    return ok(service.decide(
        request_id, current_user.id,
        data.get("action", "approve"), data.get("comment"),
        recognized={
            "actual_hours": data.get("actual_hours"),
            "comp_hours": data.get("comp_hours"),
            "work_content": data.get("work_content"),
        },
    ))


@bp.get("/compoff")
@login_required
def compoff():
    return ok(service.compoff(current_user, _employee()))
