"""统一成功响应与分页封装。"""

from flask import g, jsonify
from sqlalchemy import func, select

from app.extensions import db


def ok(data=None, message="ok", **extra):
    body = {
        "code": 0,
        "message": message,
        "data": data,
        "trace_id": getattr(g, "trace_id", "-"),
    }
    body.update(extra)
    return jsonify(body)


def paginate(query, serializer, page=1, size=20):
    """对 SQLAlchemy Query/Select 做分页；serializer 接收 ORM 对象。"""
    page = max(int(page), 1)
    size = min(max(int(size), 1), 200)
    total = db.session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows = db.session.scalars(query.limit(size).offset((page - 1) * size)).all()
    return ok({
        "items": [serializer(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": size,
    })
