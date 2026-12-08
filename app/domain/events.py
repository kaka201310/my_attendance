"""日报领域事件：业务事务内登记待重算日期，后台 worker 幂等消费。

事件只携带 employee_id + 日期，不携带数据快照；处理器重读当前业务状态，
复用 calculate_daily 这一套唯一的日报算法，因此重放天然幂等。
"""

from flask import current_app
from sqlalchemy import select

from app.extensions import db, scheduler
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


def run_pending(app, limit=50):
    """APScheduler 任务入口：自带应用上下文和异常回滚。"""
    with app.app_context():
        try:
            done, failed = process_pending(limit)
            if done or failed:
                current_app.logger.info(
                    "日报异步重算：成功 %d 条，失败 %d 条", done, failed
                )
        except Exception:
            db.session.rollback()
            current_app.logger.exception("日报异步重算任务处理失败")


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
        id="daily-recalc-worker",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
