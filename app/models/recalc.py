"""日报异步重算任务：业务事务内登记，后台 worker 幂等消费。"""

from app.extensions import db
from app.models.base import Timed


class RecalcTask(Timed):
    __tablename__ = "att_recalc_task"

    employee_id = db.Column(db.BigInteger, nullable=False)
    stat_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending")
    attempts = db.Column(db.Integer, nullable=False, default=0)
    last_error = db.Column(db.String(500))

    __table_args__ = (
        db.UniqueConstraint("employee_id", "stat_date", name="uk_emp_date"),
        db.Index("idx_status_id", "status", "id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "employee_id": self.employee_id,
            "stat_date": self.stat_date.isoformat() if self.stat_date else None,
            "status": self.status,
            "attempts": self.attempts,
            "last_error": self.last_error,
        }
