"""页面路由：只装配页面上下文，不处理业务数据。"""

from flask import redirect, render_template, request, url_for
from flask_login import current_user, login_required, logout_user

from app.modules.auth.service import profile

from . import bp

# 侧边栏菜单：group 用于分区，key 同时作为模板名与 JS 初始化器名
NAV = [
    {"key": "dashboard", "label": "工作台", "icon": "grid", "group": "概览"},
    {"key": "schedule", "label": "排班管理", "icon": "calendar", "group": "考勤业务"},
    {"key": "punch", "label": "打卡管理", "icon": "fingerprint", "group": "考勤业务"},
    {"key": "leave", "label": "请假管理", "icon": "file", "group": "考勤业务"},
    {"key": "overtime", "label": "加班管理", "icon": "clock", "group": "考勤业务"},
    {"key": "report", "label": "考勤报表", "icon": "chart", "group": "统计与设置"},
    {"key": "admin", "label": "组织与班次", "icon": "settings", "group": "统计与设置"},
]


def _safe_next(target):
    """只允许站内相对路径，避免开放重定向。"""
    return target if target and target.startswith("/") and not target.startswith("//") else "/dashboard"


def _page(key, title, **extra):
    return render_template(
        f"{key}.html",
        page=key,
        title=title,
        nav=NAV,
        me=profile(current_user),
        **extra,
    )


@bp.get("/")
def index():
    return redirect(url_for("web.dashboard" if current_user.is_authenticated else "web.login"))


@bp.get("/login")
def login():
    if current_user.is_authenticated:
        return redirect(_safe_next(request.args.get("next")))
    return render_template("login.html", title="登录", next=_safe_next(request.args.get("next")))


@bp.get("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("web.login"))


@bp.get("/dashboard")
@login_required
def dashboard():
    return _page("dashboard", "工作台")


@bp.get("/schedule")
@login_required
def schedule():
    return _page("schedule", "排班管理")


@bp.get("/punch")
@login_required
def punch():
    return _page("punch", "打卡管理")


@bp.get("/leave")
@login_required
def leave():
    return _page("leave", "请假管理")


@bp.get("/overtime")
@login_required
def overtime():
    return _page("overtime", "加班管理")


def _request_detail(kind, title, request_id):
    return render_template(
        "request_detail.html", page=kind, title=title, nav=NAV,
        me=profile(current_user), kind=kind, request_id=request_id,
    )


@bp.get("/leave-requests/<int:request_id>")
@login_required
def leave_request_detail(request_id):
    return _request_detail("leave", "请假申请详情", request_id)


@bp.get("/overtime-requests/<int:request_id>")
@login_required
def overtime_request_detail(request_id):
    return _request_detail("overtime", "加班申请详情", request_id)


@bp.get("/report")
@login_required
def report():
    return _page("report", "考勤报表")


@bp.get("/admin")
@login_required
def admin():
    return _page("admin", "组织与班次")


@bp.get("/m/punch")
@login_required
def mobile_punch():
    """移动端 H5 打卡页，独立布局便于手机使用。"""
    return render_template("mobile.html", title="移动打卡", me=profile(current_user))
