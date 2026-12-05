"""统一业务异常与错误响应。"""

import logging

from flask import g, jsonify
from werkzeug.exceptions import HTTPException

from app.extensions import db

log = logging.getLogger(__name__)


class AppError(Exception):
    code = 50001
    status = 500
    message = "系统错误"

    def __init__(self, message=None, code=None, status=None):
        self.message = message or self.message
        self.code = code or self.code
        self.status = status or self.status
        super().__init__(self.message)


class BadRequestError(AppError):
    code, status, message = 40001, 400, "参数错误"


class UnauthorizedError(AppError):
    code, status, message = 40101, 401, "未登录"


class ForbiddenError(AppError):
    code, status, message = 40301, 403, "无权限"


class NotFoundError(AppError):
    code, status, message = 40401, 404, "资源不存在"


class ConflictError(AppError):
    code, status, message = 40901, 409, "状态冲突"


def register_errors(app):
    @app.errorhandler(AppError)
    def _business_error(exc):
        db.session.rollback()
        return jsonify({
            "code": exc.code, "message": exc.message,
            "data": None, "trace_id": getattr(g, "trace_id", "-"),
        }), exc.status

    @app.errorhandler(HTTPException)
    def _http_error(exc):
        return jsonify({
            "code": exc.code or 50001, "message": exc.description,
            "data": None, "trace_id": getattr(g, "trace_id", "-"),
        }), exc.code or 500

    @app.errorhandler(Exception)
    def _unknown_error(exc):
        db.session.rollback()
        log.exception("未处理异常: %s", exc)
        return jsonify({
            "code": 50001, "message": "系统错误",
            "data": None, "trace_id": getattr(g, "trace_id", "-"),
        }), 500
