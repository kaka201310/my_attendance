"""假期与调休额度账本：冻结 -> 扣减 / 释放，加班入账调休。

归属请假与额度模块：请假单据在提交/审批/撤销时同步操作账本；
加班产生的调休入账通过领域事件异步消费，避免加班模块直接依赖账本。
"""

from datetime import date

from sqlalchemy import select

from app.common.errors import ConflictError
from app.common.utils import D
from app.extensions import db
from app.models.leave import LeaveBalance, LeaveType


def comp_type_id():
    row = db.session.scalar(select(LeaveType.id).where(LeaveType.code == "compoff"))
    return row


def _balance_row(employee_id, type_id, year, create=True):
    row = db.session.scalar(
        select(LeaveBalance).where(
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.type_id == type_id,
            LeaveBalance.year == year,
        ).with_for_update()
    )
    if row is None and create:
        row = LeaveBalance(employee_id=employee_id, type_id=type_id, year=year)
        db.session.add(row)
        db.session.flush()
    return row


def freeze(employee_id, type_id, year, hours):
    """申请提交时冻结额度，防止并发超额。"""
    hours = D(hours)
    row = _balance_row(employee_id, type_id, year)
    if row.remaining < hours:
        raise ConflictError("假期余额不足")
    row.frozen_hours = D(row.frozen_hours) + hours
    return row


def deduct(employee_id, type_id, year, hours):
    """审批通过：冻结转为已用。"""
    hours = D(hours)
    row = _balance_row(employee_id, type_id, year)
    row.frozen_hours = max(D(0), D(row.frozen_hours) - hours)
    row.used_hours = D(row.used_hours) + hours
    return row


def release(employee_id, type_id, year, hours):
    """驳回 / 撤销：释放冻结。"""
    hours = D(hours)
    row = _balance_row(employee_id, type_id, year, create=False)
    if row:
        row.frozen_hours = max(D(0), D(row.frozen_hours) - hours)
    return row


def credit_compoff(employee_id, hours, year=None):
    """加班审批通过后入账调休；统一写入 lv_balance 的 compoff 账本。"""
    year = year or date.today().year
    hours = D(hours)
    type_id = comp_type_id()
    if not type_id:
        return None
    row = _balance_row(employee_id, type_id, year)
    row.total_hours = D(row.total_hours) + hours
    return row
