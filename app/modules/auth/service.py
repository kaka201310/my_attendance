"""认证业务：口令校验、会话管理。"""

from sqlalchemy import select

from app.common.errors import UnauthorizedError
from app.common.utils import now
from app.extensions import db
from app.models.auth import User


def profile(user):
    """页面与前端共用的用户上下文：身份、角色、数据范围、权限、员工档案。"""
    from app.common.security import own_employee_id

    return {
        **user.to_dict(),
        "employee_id": own_employee_id(user),
        "permissions": sorted({
            permission.code
            for role in user.roles
            for permission in role.permissions
        }),
    }


def login(username, password):
    user = db.session.scalar(select(User).where(User.username == username))
    if user is None or user.status != 1 or not user.check_password(password):
        raise UnauthorizedError("账号或口令错误")
    user.last_login_at = now()
    db.session.commit()
    return user
