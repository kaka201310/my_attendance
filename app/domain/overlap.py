"""时间段重叠校验：提交前拦截同一员工同类型单据的时间冲突。

规则：同一员工的待审批/已通过申请中，active 按天明细占用的时间段
[start, end) 不得与新提交的时间段相交；同一提交内部的明细也不能相交。
撤销、驳回及已删除的天不占用时间。无起止时间的旧数据按整天占用处理。
"""

from datetime import datetime, time, timedelta

from sqlalchemy import select, text

from app.common.errors import ConflictError
from app.extensions import db

# 占用时间段的单据状态
BUSY_STATUSES = ("pending", "approved")


def lock_employee(employee_id):
    """员工级行锁，串行化同一员工的提交，避免并发写入互相冲突的时间段。"""
    db.session.execute(
        text("SELECT id FROM hr_employee WHERE id = :id FOR UPDATE"),
        {"id": employee_id},
    )


def _range(start, end, day):
    """归一为 (start, end)；缺时间时按整天占用。"""
    if isinstance(start, datetime) and isinstance(end, datetime):
        return start, end
    on = day or (start.date() if isinstance(start, datetime) else None)
    if on is None:
        return None
    base = datetime.combine(on, time.min)
    return base, base + timedelta(days=1)


def _overlaps(a, b):
    """半开区间 [start, end) 相交判定：首尾相接不算重叠。"""
    return a[0] < b[1] and b[0] < a[1]


def ensure_no_overlap(employee_id, specs, request_model, day_model, label, date_key):
    """校验新提交不与同员工 pending/approved 的 active 明细时间段重叠。

    specs 为归一后的按天明细字典，需含 date_key 及 start_time/end_time。
    request_model / day_model 分别为审批容器与按天实体模型。
    """
    if not specs:
        return
    lock_employee(employee_id)

    incoming = []
    for spec in specs:
        span = _range(spec.get("start_time"), spec.get("end_time"), spec.get(date_key))
        if span:
            incoming.append(span)

    # 同一提交内部（混提多天/多段）也不允许重叠
    for i in range(len(incoming)):
        for j in range(i + 1, len(incoming)):
            if _overlaps(incoming[i], incoming[j]):
                raise ConflictError("%s提交内部存在时间段重叠" % label)

    date_col = getattr(day_model, date_key)
    query = (
        select(day_model, request_model.request_no)
        .join(request_model, day_model.request_id == request_model.id)
        .where(
            request_model.employee_id == employee_id,
            request_model.status.in_(BUSY_STATUSES),
            day_model.status == "active",
        )
    )
    dates = [spec[date_key] for spec in specs if spec.get(date_key)]
    if dates:
        query = query.where(date_col.between(min(dates), max(dates)))

    for existing, request_no in db.session.execute(query).all():
        span = _range(existing.start_time, existing.end_time, getattr(existing, date_key))
        if not span:
            continue
        for new_span in incoming:
            if _overlaps(new_span, span):
                doc_no = request_no or ("#%s" % existing.request_id)
                raise ConflictError(
                    "%s时间与已提交的%s单 %s（%s-%s）重叠" % (
                        label, label, doc_no,
                        span[0].strftime("%H:%M"), span[1].strftime("%H:%M"),
                    )
                )
