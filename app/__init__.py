"""应用工厂：只做装配，不写业务逻辑。"""

import uuid

from flask import Flask, g, jsonify, redirect, request, url_for

from app.common.errors import UnauthorizedError, register_errors
from app.config import Config
from app.extensions import db, login_manager, migrate


def create_app(config_class=Config):
    # 静态资源统一由 web 蓝图管理，关闭应用默认 /static 路由避免冲突
    app = Flask(__name__, static_folder=None)
    app.config.from_object(config_class)
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    for extension in (db, migrate, login_manager):
        extension.init_app(app)

    # 导入模型以完成注册表
    from app import models  # noqa: F401
    from app.models.auth import User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        # 页面请求跳转登录页；API 请求保持统一 JSON 错误响应
        if not request.path.startswith("/api/"):
            return redirect(url_for("web.login", next=request.full_path.rstrip("?&")))
        return jsonify({
            "code": UnauthorizedError.code,
            "message": UnauthorizedError.message,
            "data": None,
            "trace_id": "-",
        }), UnauthorizedError.status

    @app.before_request
    def assign_trace_id():
        g.trace_id = uuid.uuid4().hex[:12]

    register_errors(app)
    register_blueprints(app)
    register_commands(app)

    if app.config.get("RECALC_WORKER_ENABLED") and not app.config.get("TESTING"):
        from app.domain.events import start_worker

        start_worker(app)
    return app


def register_blueprints(app):
    from app.web import bp as web_bp
    from app.modules.auth import bp as auth_bp
    from app.modules.leave import bp as leave_bp
    from app.modules.overtime import bp as overtime_bp
    from app.modules.punch import bp as punch_bp
    from app.modules.schedule import bp as schedule_bp
    from app.modules.support import bp as support_bp

    app.register_blueprint(web_bp)

    for blueprint, prefix in (
        (auth_bp, "/api/auth"),
        (schedule_bp, "/api"),
        (punch_bp, "/api"),
        (leave_bp, "/api"),
        (overtime_bp, "/api"),
        (support_bp, "/api"),
    ):
        app.register_blueprint(blueprint, url_prefix=prefix)


def register_commands(app):
    from app.cli import register_cli

    register_cli(app)
