"""支撑模型：审批流水、通知、审计日志。"""

from app.extensions import db

from .base import Base


class Approval(Base):
    __tablename__ = "wf_approval"

    biz_type = db.Column(db.String(32), nullable=False)
    biz_id = db.Column(db.BigInteger, nullable=False)
    node = db.Column(db.Integer, nullable=False, default=1)
    approver_id = db.Column(db.BigInteger, nullable=False)
    action = db.Column(db.String(16), nullable=False)
    comment = db.Column(db.String(500))
    acted_at = db.Column(db.DateTime, server_default=db.func.now())

    def to_dict(self, fields=None):
        return {
            "id": self.id, "biz_type": self.biz_type, "biz_id": self.biz_id,
            "node": self.node, "approver_id": self.approver_id, "action": self.action,
            "comment": self.comment,
            "acted_at": self.acted_at.isoformat(sep=" ") if self.acted_at else None,
        }


class Notice(Base):
    __tablename__ = "sys_notice"

    user_id = db.Column(db.BigInteger, nullable=False)
    title = db.Column(db.String(128), nullable=False)
    content = db.Column(db.String(1000))
    is_read = db.Column(db.SmallInteger, nullable=False, default=0)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class AuditLog(Base):
    __tablename__ = "sys_audit_log"

    user_id = db.Column(db.BigInteger)
    module = db.Column(db.String(32), nullable=False)
    action = db.Column(db.String(64), nullable=False)
    target_id = db.Column(db.BigInteger)
    detail = db.Column(db.Text)
    ip = db.Column(db.String(64))
    created_at = db.Column(db.DateTime, server_default=db.func.now())
