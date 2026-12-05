"""排班接口。"""

from flask import request
from flask_login import current_user, login_required

from app.common.errors import BadRequestError
from app.common.response import ok, paginate
from app.common.security import own_employee_id, require

from . import bp
from . import service


def _employee_for(user):
    data = request.get_json(silent=True) or {}
    employee_id = (request.args.get("employee_id", type=int)
                   or (int(data["employee_id"]) if data.get("employee_id") else None))
    return employee_id or own_employee_id(user)


@bp.get("/shifts")
@login_required
def list_shifts():
    return ok(service.shifts())


@bp.post("/shifts")
@login_required
@require("schedule:write")
def add_shift():
    data = request.get_json(silent=True) or {}
    if not data.get("name") or not data.get("start_time") or not data.get("end_time"):
        raise BadRequestError("name / start_time / end_time 必填")
    return ok(service.create_shift(data))


@bp.put("/shifts/<int:shift_id>")
@login_required
@require("schedule:write")
def edit_shift(shift_id):
    return ok(service.update_shift(shift_id, request.get_json(silent=True) or {}))


@bp.get("/schedules")
@login_required
def list_schedules():
    query = service.schedule_query(
        current_user,
        employee_id=_employee_for(current_user),
        start=request.args.get("start"),
        end=request.args.get("end"),
    )
    return paginate(query, lambda row: row.to_dict(),
                    request.args.get("page", 1), request.args.get("page_size", 50))


@bp.post("/schedules/generate")
@login_required
@require("schedule:write")
def generate_schedules():
    data = request.get_json(silent=True) or {}
    if not data.get("group_id") or not data.get("start") or not data.get("end"):
        raise BadRequestError("group_id / start / end 必填")
    return ok(service.generate(
        data["group_id"], data["start"], data["end"],
        shift_id=data.get("shift_id", 1), employee_ids=data.get("employee_ids"),
        template_id=data.get("template_id"),
    ))


@bp.put("/schedules/<int:schedule_id>")
@login_required
@require("schedule:write")
def edit_schedule(schedule_id):
    return ok(service.update_schedule(schedule_id, request.get_json(silent=True) or {}))


@bp.post("/shift-swaps")
@login_required
def request_swap():
    data = request.get_json(silent=True) or {}
    if not data.get("date") or not data.get("to_shift_id"):
        raise BadRequestError("date / to_shift_id 必填")
    return ok(service.create_swap(_employee_for(current_user), data))


@bp.get("/calendar")
@login_required
def calendar():
    return ok(service.calendar_rows(
        request.args.get("start"), request.args.get("end")
    ))


@bp.post("/calendar")
@login_required
@require("schedule:calendar")
def save_calendar():
    data = request.get_json(silent=True) or {}
    rows = data.get("items") if isinstance(data, dict) else data
    if not isinstance(rows, list) or not rows:
        raise BadRequestError("需提供 items 数组")
    return ok(service.upsert_calendar(rows))


@bp.get("/templates")
@login_required
def list_templates():
    return ok(service.templates())


@bp.post("/templates")
@login_required
@require("schedule:template")
def add_template():
    data = request.get_json(silent=True) or {}
    if not data.get("name"):
        raise BadRequestError("name 必填")
    return ok(service.create_template(data))


@bp.put("/templates/<int:template_id>/items")
@login_required
@require("schedule:template")
def edit_template_items(template_id):
    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    return ok(service.save_template_items(template_id, items))


@bp.put("/groups/<int:group_id>")
@login_required
@require("schedule:write")
def edit_group(group_id):
    return ok(service.update_group(group_id, request.get_json(silent=True) or {}))


@bp.get("/shift-swaps")
@login_required
def list_swaps():
    query = service.swap_query(current_user, _employee_for(current_user),
                               request.args.get("status"))
    return paginate(query, lambda row: row.to_dict(),
                    request.args.get("page", 1), request.args.get("page_size", 20))


@bp.post("/shift-swaps/<int:swap_id>/approve")
@login_required
@require("schedule:approve")
def approve_swap(swap_id):
    data = request.get_json(silent=True) or {}
    return ok(service.decide_swap(
        swap_id, current_user.id,
        data.get("action", "approve"), data.get("comment"),
    ))
