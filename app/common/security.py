"""功能权限与数据范围校验。"""

from functools import wraps

from flask_login import current_user
from sqlalchemy import select

from app.extensions import db

from .errors import ForbiddenError, UnauthorizedError


def max_scope(user):
    """取用户所有角色中最宽的数据范围：self < dept < all。"""
    scopes = {role.data_scope for role in user.roles}
    for scope in ("all", "dept", "self"):
        if scope in scopes:
            return scope
    return "self"


def has_permission(user, code):
    return any(p.code == code for role in user.roles for p in role.permissions)


def require(*codes):
    """路由级权限装饰器：需具备全部指定权限码（管理员放行）。"""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                raise UnauthorizedError()
            if max_scope(current_user) == "all":
                return fn(*args, **kwargs)
            if not all(has_permission(current_user, code) for code in codes):
                raise ForbiddenError("缺少必要权限")
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def own_employee_id(user):
    """用户绑定的员工档案 ID。"""
    from app.models.org import Employee

    row = db.session.execute(
        select(Employee.id).where(Employee.user_id == user.id)
    ).first()
    return row[0] if row else None


def scoped_employee_ids(user, employee_id=None):
    """当前用户可见的员工 ID 集合；None 表示全公司不限制。"""
    from app.models.org import Employee

    scope = max_scope(user)
    if scope == "all":
        return None

    own = employee_id or own_employee_id(user)
    if own is None:
        return []

    if scope == "self":
        return [own]

    row = db.session.execute(
        select(Employee.department_id).where(Employee.id == own)
    ).first()
    dept_id = row[0] if row else None
    if dept_id is None:
        return [own]

    rows = db.session.execute(
        select(Employee.id).where(Employee.department_id == dept_id)
    ).all()
    return [r[0] for r in rows]
