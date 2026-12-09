"""假期与调休额度：按天重放模型。

真相只有两张事实表：lv_grant（授予批次）与 lv_request_day（按天使用）。
余额不存可变汇总列，每次查询按 leave_date 升序、FEFO（valid_to 升序）
重放所有有效假单，因此取消/删天只改单据状态，额度自动归位。

重放的输入过滤：day.status = active 且 request.status ∈ (pending, approved)。
调休入账通过领域事件异步消费，最终写一条 compoff 授予批次。
"""

from datetime import date

from sqlalchemy import select, text

from app.common.errors import ConflictError
from app.common.utils import D
from app.extensions import db
from app.models.leave import LeaveGrant, LeaveRequest, LeaveRequestDay, LeaveType


def comp_type_id():
    return db.session.scalar(select(LeaveType.id).where(LeaveType.code == "compoff"))


def lock_employee(employee_id):
    """员工级行锁：串行化该员工的额度校验，避免并发提交超额。"""
    db.session.execute(
        text("SELECT id FROM hr_employee WHERE id = :id FOR UPDATE"),
        {"id": employee_id},
    )


def _grants(employee_id, type_id):
    return db.session.scalars(
        select(LeaveGrant).where(
            LeaveGrant.employee_id == employee_id,
            LeaveGrant.type_id == type_id,
            LeaveGrant.status == "active",
        ).order_by(LeaveGrant.valid_to, LeaveGrant.id)
    ).all()


def _days(employee_id, type_id, extra=None):
    rows = db.session.execute(
        select(LeaveRequestDay, LeaveRequest.status)
        .join(LeaveRequest, LeaveRequest.id == LeaveRequestDay.request_id)
        .where(
            LeaveRequestDay.employee_id == employee_id,
            LeaveRequestDay.type_id == type_id,
            LeaveRequestDay.status == "active",
            LeaveRequest.status.in_(("pending", "approved")),
        )
    ).all()
    result = [
        (row.leave_date, D(row.hours), status, row.request_id, row.id)
        for row, status in rows
    ]
    for spec in extra or []:
        result.append((
            spec["leave_date"], D(spec["hours"]), "pending",
            spec.get("request_id") or 0, spec.get("id") or 0,
        ))
    return sorted(result, key=lambda item: (item[0], item[3], item[4]))


def replay(employee_id, type_id, extra=None):
    """重放一个假别，返回 (grants, remaining, used, frozen)。

    remaining / used / frozen 均为 {grant_id: Decimal}；used 统计 approved
    单据占用，frozen 统计 pending 单据占用。
    """
    grants = _grants(employee_id, type_id)
    remaining = {g.id: D(g.granted_hours) for g in grants}
    used = {g.id: D(0) for g in grants}
    frozen = {g.id: D(0) for g in grants}

    for leave_date, hours, status, _request_id, _day_id in _days(employee_id, type_id, extra):
        need = hours
        for grant in grants:
            if need <= 0:
                break
            if not (grant.valid_from <= leave_date <= grant.valid_to):
                continue
            take = min(need, remaining[grant.id])
            remaining[grant.id] -= take
            need -= take
            if status == "approved":
                used[grant.id] += take
            else:
                frozen[grant.id] += take
    return grants, remaining, used, frozen


def check_quota(employee_id, day_specs):
    """提交前校验：把新假单合并进重放，任一批次出现负剩余即余额不足。"""
    day_specs = list(day_specs)
    if not day_specs:
        return
    lock_employee(employee_id)
    by_type = {}
    for spec in day_specs:
        by_type.setdefault(spec["type_id"], []).append(spec)
    for type_id, specs in by_type.items():
        _grants_, remaining, _used, _frozen = replay(employee_id, type_id, specs)
        if any(value < 0 for value in remaining.values()):
            raise ConflictError("假期余额不足")


def available(employee_id, type_id, on_date=None):
    """指定日期的可用额度：只汇总在该日有效的批次剩余。"""
    on_date = on_date or date.today()
    grants, remaining, _used, _frozen = replay(employee_id, type_id)
    ids = {g.id for g in grants if g.valid_from <= on_date <= g.valid_to}
    return sum((v for gid, v in remaining.items() if gid in ids), D(0))


def summary(employee_id, type_id, on_date=None):
    """按假别汇总授予/已用/冻结/剩余。

    on_date 给定时只统计该日有效的批次（用于月报口径）；不给定时
    统计全部 active 批次，避免尚未生效的未来授予在列表里显示为 0。
    """
    grants, remaining, used, frozen = replay(employee_id, type_id)
    current = (
        [g for g in grants if g.valid_from <= on_date <= g.valid_to]
        if on_date else grants
    )
    total = sum((D(g.granted_hours) for g in current), D(0))
    used_sum = sum((used[g.id] for g in current), D(0))
    frozen_sum = sum((frozen[g.id] for g in current), D(0))
    return {
        "total_hours": total, "used_hours": used_sum, "frozen_hours": frozen_sum,
        "remaining_hours": sum((remaining[g.id] for g in current), D(0)),
    }


def balances(employee_id, on_date=None):
    """全部假别的额度汇总，供 /api/leave-balances 使用。"""
    rows = db.session.execute(
        select(LeaveType.id, LeaveType.name).where(LeaveType.status == 1).order_by(LeaveType.id)
    ).all()
    result = []
    for type_id, name in rows:
        if not db.session.scalar(
            select(LeaveGrant.id).where(LeaveGrant.employee_id == employee_id,
                                   LeaveGrant.type_id == type_id, LeaveGrant.status == "active")
        ):
            continue
        result.append({"type_id": type_id, "type_name": name,
                       **{k: float(v) for k, v in summary(employee_id, type_id, on_date).items()}})
    return result


def credit_compoff(employee_id, hours, year=None, work_date=None):
    """加班审批通过后入账调休：新增一条 compoff 授予批次。"""
    type_id = comp_type_id()
    if not type_id:
        return None
    year = year or (work_date.year if work_date else date.today().year)
    start = work_date or date(year, 1, 1)
    end = date(year, 12, 31)
    grant = LeaveGrant(
        employee_id=employee_id, type_id=type_id, source="compoff",
        source_year=year, granted_hours=D(hours),
        valid_from=start, valid_to=end, status="active",
        remark="加班折算调休",
    )
    db.session.add(grant)
    db.session.flush()
    return grant
