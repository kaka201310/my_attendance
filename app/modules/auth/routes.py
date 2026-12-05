"""认证接口。"""

from flask import request
from flask_login import current_user, login_required, login_user, logout_user

from app.common.response import ok

from . import bp
from . import service
from .service import login as do_login


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    user = do_login(data.get("username"), data.get("password"))
    login_user(user)
    return ok(service.profile(user))


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    return ok({"logged_out": True})


@bp.get("/me")
@login_required
def me():
    return ok(service.profile(current_user))
