"""打卡接口。"""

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


@bp.post("/punches")
@login_required
def punch():
    data = request.get_json(silent=True) or {}
    if not data.get("punch_type") and not data.get("direction"):
        data["punch_type"] = "in"
    return ok(service.create_punch(data, current_user))


@bp.get("/punches")
@login_required
def list_punches():
    query = service.punch_query(current_user, _employee(),
                                request.args.get("start"), request.args.get("end"))
    return paginate(query, lambda row: row.to_dict(),
                    request.args.get("page", 1), request.args.get("page_size", 50))


@bp.post("/punch-corrections")
@login_required
def request_correction():
    data = request.get_json(silent=True) or {}
    return ok(service.create_correction(_employee(), data))


@bp.get("/punch-corrections")
@login_required
def list_corrections():
    query = service.correction_query(
        current_user, _employee(), request.args.get("status")
    )
    return paginate(query, lambda row: row.to_dict(),
                    request.args.get("page", 1), request.args.get("page_size", 20))


@bp.post("/punch-corrections/<int:correction_id>/approve")
@login_required
@require("punch:approve")
def approve_correction(correction_id):
    data = request.get_json(silent=True) or {}
    return ok(service.decide_correction(
        correction_id, current_user.id, data.get("action", "approve"),
        data.get("comment"),
    ))


@bp.get("/daily")
@login_required
def daily():
    query = service.daily_query(current_user, _employee(),
                                request.args.get("start"), request.args.get("end"))
    return paginate(query, lambda row: row.to_dict(),
                    request.args.get("page", 1), request.args.get("page_size", 50))


@bp.get("/monthly")
@login_required
def monthly():
    query = service.monthly_query(current_user, request.args.get("month"), _employee())
    return paginate(query, lambda row: row.to_dict(),
                    request.args.get("page", 1), request.args.get("page_size", 50))


@bp.post("/daily/recalc")
@login_required
@require("punch:write")
def recalc():
    data = request.get_json(silent=True) or {}
    if not data.get("start") and not data.get("month"):
        raise BadRequestError("需提供 start/end 或 month")
    return ok(service.recalc(data, current_user))
