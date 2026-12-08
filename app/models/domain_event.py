"""领域事件：业务事务内落库，后台 worker 幂等消费。"""

from app.extensions import db
from app.models.base import Timed


class DomainEvent(Timed):
    __tablename__ = "att_domain_event"

    event_type = db.Column(db.String(32), nullable=False)
    employee_id = db.Column(db.BigInteger, nullable=False)
    ref_id = db.Column(db.BigInteger, nullable=False)
    payload = db.Column(db.JSON)
    status = db.Column(db.String(16), nullable=False, default="pending")
    attempts = db.Column(db.Integer, nullable=False, default=0)
    last_error = db.Column(db.String(500))

    __table_args__ = (
        db.UniqueConstraint("event_type", "ref_id", name="uk_type_ref"),
        db.Index("idx_status_id", "status", "id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "event_type": self.event_type,
            "employee_id": self.employee_id,
            "ref_id": self.ref_id,
            "payload": self.payload,
            "status": self.status,
            "attempts": self.attempts,
            "last_error": self.last_error,
        }
