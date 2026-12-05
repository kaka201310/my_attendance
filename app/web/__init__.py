"""Web 页面层：Jinja2 模板 + 原生 JS，数据统一来自 /api。"""

from flask import Blueprint

bp = Blueprint(
    "web",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/static",
)

from . import routes  # noqa: E402,F401  注册页面路由
