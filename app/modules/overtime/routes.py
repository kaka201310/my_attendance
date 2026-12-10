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
    if not data.get("days") and not (data.get("start_time") and data.get("end_time")):
        raise BadRequestError("days 或 start_time / end_time 必填")
    return ok(service.create(_employee(), data))


@bp.get("/overtime-requests/<int:request_id>")
@login_required
def get_overtime_request(request_id):
    """申请详情：按天明细与审批进度。"""
    return ok(service.detail(current_user, request_id))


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


@bp.delete("/overtime-days/<int:day_id>")
@login_required
def delete_overtime_day(day_id):
    """单天删除：审批前员工可删，审批后需数据范围为 all 的管理员。"""
    from app.common.errors import ForbiddenError
    from app.extensions import db
    from app.models.overtime import OvertimeRequest, OvertimeRequestDay

    day = db.session.get(OvertimeRequestDay, day_id)
    if day is None:
        raise ForbiddenError("加班明细不存在")
    request_row = db.session.get(OvertimeRequest, day.request_id)
    if request_row.status in ("approved", "rejected", "cancelled") and current_user.data_scope != "all":
        raise ForbiddenError("已审批单据只有管理员可以删除明细")
    data = request.get_json(silent=True) or {}
    return ok(service.delete_day(day_id, current_user, data.get("reason")))


@bp.get("/compoff")
@login_required
def compoff():
    return ok(service.compoff(current_user, _employee()))


@bp.get("/overtime-types")
@login_required
def overtime_types():
    """加班申请表单的加班类型选项。"""
    return ok(service.types())
