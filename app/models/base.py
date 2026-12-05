"""模型基类与通用序列化。"""

from datetime import date, datetime
from decimal import Decimal

from app.extensions import db


def plain(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


class Base(db.Model):
    __abstract__ = True
    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)

    def to_dict(self, fields=None):
        columns = fields or [c.name for c in self.__table__.columns]
        return {name: plain(getattr(self, name)) for name in columns}


class Created(Base):
    __abstract__ = True
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class Timed(Base):
    __abstract__ = True
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    updated_at = db.Column(
        db.DateTime, server_default=db.func.now(), onupdate=db.func.now()
    )
