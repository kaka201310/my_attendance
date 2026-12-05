"""组织、员工、考勤组与报表导出接口。"""

from io import BytesIO

from flask import Response, request
from flask_login import current_user, login_required
from openpyxl import Workbook

from app.common.response import ok, paginate

from . import bp
from . import service


@bp.get("/employees")
@login_required
def employees():
    query = service.employee_query(
        current_user,
        keyword=request.args.get("keyword"),
        department_id=request.args.get("department_id"),
    )
    return paginate(query, lambda row: row.to_dict(),
                    request.args.get("page", 1), request.args.get("page_size", 20))


@bp.get("/departments")
@login_required
def departments():
    return ok(service.departments())


@bp.get("/groups")
@login_required
def groups():
    return ok(service.groups())


@bp.get("/reports/export")
@login_required
def export_monthly():
    month = request.args.get("month")
    if not month:
        from app.common.errors import BadRequestError
        raise BadRequestError("缺少 month 参数")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "月度考勤"
    sheet.append(["员工ID", "月份", "出勤天数", "实际出勤", "迟到次数", "早退次数",
                  "缺勤天数", "请假小时", "加班小时", "调休小时"])
    for row in service.monthly_rows(current_user, month):
        sheet.append([row.employee_id, row.stat_month, float(row.work_days),
                      float(row.actual_days), row.late_times, row.early_times,
                      float(row.absent_days), float(row.leave_hours),
                      float(row.overtime_hours), float(row.compoff_hours)])

    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return Response(
        stream.getvalue(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="attendance_{month}.xlsx"'},
    )
