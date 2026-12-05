"""加班模块模型：加班单、调休余额。"""

from app.extensions import db

from .base import Timed


class OvertimeRequest(Timed):
    __tablename__ = "ot_request"

    employee_id = db.Column(db.BigInteger, nullable=False)
    work_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    hours = db.Column(db.Numeric(6, 2), nullable=False)
    ot_type = db.Column(db.String(16), nullable=False)
    compensation = db.Column(db.String(16), nullable=False, default="compoff")
    actual_hours = db.Column(db.Numeric(6, 2))
    comp_hours = db.Column(db.Numeric(6, 2))
    work_content = db.Column(db.String(500))
    attachment_ids = db.Column(db.Text)
    reason = db.Column(db.String(500))
    status = db.Column(db.String(16), nullable=False, default="pending")
    approver_id = db.Column(db.BigInteger)
    approved_at = db.Column(db.DateTime)
    approve_comment = db.Column(db.String(500))

    def to_dict(self, fields=None):
        return {
            "id": self.id, "employee_id": self.employee_id,
            "date": self.work_date.isoformat(),
            "start_time": self.start_time.isoformat(sep=" "),
            "end_time": self.end_time.isoformat(sep=" "),
            "hours": float(self.hours), "ot_type": self.ot_type,
            "compensation": self.compensation, "status": self.status,
            "actual_hours": float(self.actual_hours) if self.actual_hours is not None else None,
            "comp_hours": float(self.comp_hours) if self.comp_hours is not None else None,
            "work_content": self.work_content, "reason": self.reason,
        }
