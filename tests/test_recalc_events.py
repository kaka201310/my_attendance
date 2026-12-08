"""日报异步重算任务：登记去重、幂等消费与失败保留。"""

from datetime import date, timedelta

from sqlalchemy import func, select

from app import create_app
from app.domain.events import mark_daily_dirty, process_pending
from app.extensions import db
from app.models.recalc import RecalcTask


def test_recalc_task_dedup_and_consume():
    app = create_app()
    day = date.today() + timedelta(days=400)

    with app.app_context():
        db.session.query(RecalcTask).where(
            RecalcTask.employee_id == 1, RecalcTask.stat_date == day
        ).delete()
        db.session.commit()

        assert mark_daily_dirty(1, [day, day]) == 1
        db.session.commit()
        assert mark_daily_dirty(1, [day]) == 0
        db.session.commit()

        count = db.session.scalar(
            select(func.count()).select_from(RecalcTask).where(
                RecalcTask.employee_id == 1, RecalcTask.stat_date == day
            )
        )
        assert count == 1

        done, failed = process_pending()
        assert done >= 1
        assert failed == 0

        remain = db.session.scalar(
            select(func.count()).select_from(RecalcTask).where(
                RecalcTask.employee_id == 1, RecalcTask.stat_date == day
            )
        )
        assert remain == 0
