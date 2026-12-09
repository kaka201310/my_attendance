"""领域事件：业务事务内落库，后台 worker 幂等消费。

两类事件：
- 日报重算任务（RecalcTask）：只携带 employee_id + 日期，处理器重读来源数据，
  复用 calculate_daily 这一套唯一实现，重放幂等。
- 通用领域事件（DomainEvent）：按 (event_type, ref_id) 唯一，
  用于加班审批向请假与额度域入账调休等跨域协作。
"""

from datetime import date

from flask import current_app
from sqlalchemy import select

from app.extensions import db, scheduler
from app.models.domain_event import DomainEvent
from app.models.recalc import RecalcTask


def mark_daily_dirty(employee_id, days):
    """登记待重算日期；同一员工同一天只保留一条，失败任务重新置为 pending。

    调用方必须仍在本次业务事务内，由调用方统一 commit。
    """
    days = sorted({day for day in days if day is not None})
    if not days:
        return 0

    tasks = db.session.scalars(
        select(RecalcTask).where(
            RecalcTask.employee_id == employee_id,
            RecalcTask.stat_date.in_(days),
        )
    ).all()
    existing = {task.stat_date: task for task in tasks}

    added = 0
    for day in days:
        task = existing.get(day)
        if task is None:
            db.session.add(RecalcTask(employee_id=employee_id, stat_date=day))
            added += 1
        elif task.status == "failed":
            task.status = "pending"
            task.attempts = 0
            task.last_error = None
    db.session.flush()
    return added


def process_pending(limit=50):
    """消费一批待重算任务，返回 (成功数, 失败数)。

    使用 FOR UPDATE SKIP LOCKED 抢占，多 worker 也不会重复处理；
    成功的任务直接删除，失败的任务保留 failed 状态供 flask recalc 兜底。
    """
    tasks = db.session.scalars(
        select(RecalcTask)
        .where(RecalcTask.status == "pending")
        .order_by(RecalcTask.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    if not tasks:
        return 0, 0

    from app.domain.attendance import calculate_daily

    done = failed = 0
    for task in tasks:
        try:
            calculate_daily(task.employee_id, task.stat_date)
            db.session.delete(task)
            done += 1
        except Exception as exc:
            task.attempts += 1
            task.status = "failed"
            task.last_error = str(exc)[:500]
            failed += 1
    db.session.commit()
    return done, failed


def emit_domain_event(event_type, employee_id, ref_id, payload=None):
    """在同一业务事务内登记领域事件；同一单据同一类型只入账一次。"""
    event = db.session.scalar(
        select(DomainEvent).where(
            DomainEvent.event_type == event_type,
            DomainEvent.ref_id == ref_id,
        )
    )
    if event is not None:
        if event.status == "failed":
            event.status = "pending"
            event.attempts = 0
            event.last_error = None
            event.payload = payload
        return False
    db.session.add(DomainEvent(
        event_type=event_type, employee_id=employee_id,
        ref_id=ref_id, payload=payload or {},
    ))
    db.session.flush()
    return True


def _handle_overtime_compoff(event):
    """调休入账：由请假与额度模块负责，加班模块不直接依赖账本。"""
    from app.modules.leave.balance import credit_compoff

    payload = event.payload or {}
    work_date = payload.get("work_date")
    credit_compoff(
        event.employee_id, payload["hours"], payload.get("year"),
        date.fromisoformat(work_date) if work_date else None,
    )


_EVENT_HANDLERS = {"overtime_compoff": _handle_overtime_compoff}


def process_domain_events(limit=50):
    """消费通用领域事件，返回 (成功数, 失败数)。"""
    events = db.session.scalars(
        select(DomainEvent)
        .where(DomainEvent.status == "pending")
        .order_by(DomainEvent.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    if not events:
        return 0, 0

    done = failed = 0
    for event in events:
        try:
            handler = _EVENT_HANDLERS.get(event.event_type)
            if handler is None:
                raise ValueError(f"未注册的领域事件类型: {event.event_type}")
            handler(event)
            db.session.delete(event)
            done += 1
        except Exception as exc:
            event.attempts += 1
            event.status = "failed"
            event.last_error = str(exc)[:500]
            failed += 1
    db.session.commit()
    return done, failed


def run_pending(app, limit=50):
    """APScheduler 任务入口：自带应用上下文和异常回滚。"""
    with app.app_context():
        try:
            daily_done, daily_failed = process_pending(limit)
            event_done, event_failed = process_domain_events(limit)
            done = daily_done + event_done
            failed = daily_failed + event_failed
            if done or failed:
                current_app.logger.info(
                    "领域事件处理：成功 %d 条，失败 %d 条", done, failed
                )
        except Exception:
            db.session.rollback()
            current_app.logger.exception("领域事件处理失败")


def start_worker(app):
    """注册并启动准实时消费任务；重复调用不会产生多个 worker。"""
    if scheduler.running:
        return
    interval = max(1, int(app.config.get("RECALC_WORKER_INTERVAL_SECONDS", 3)))
    scheduler.add_job(
        run_pending,
        trigger="interval",
        seconds=interval,
        args=[app],
        id="domain-event-worker",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
