"""账号、角色、权限模型。"""

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db

from .base import Timed

user_roles = db.Table(
    "sys_user_role",
    db.Column("user_id", db.BigInteger, db.ForeignKey("sys_user.id"), primary_key=True),
    db.Column("role_id", db.BigInteger, db.ForeignKey("sys_role.id"), primary_key=True),
)

role_permissions = db.Table(
    "sys_role_permission",
    db.Column("role_id", db.BigInteger, db.ForeignKey("sys_role.id"), primary_key=True),
    db.Column(
        "permission_id", db.BigInteger, db.ForeignKey("sys_permission.id"), primary_key=True
    ),
)


class User(Timed, UserMixin):
    __tablename__ = "sys_user"

    username = db.Column(db.String(64), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    real_name = db.Column(db.String(64), nullable=False, default="")
    phone = db.Column(db.String(20))
    email = db.Column(db.String(128))
    status = db.Column(db.SmallInteger, nullable=False, default=1)
    last_login_at = db.Column(db.DateTime)

    roles = db.relationship(
        "Role", secondary=user_roles, backref="users", lazy="selectin"
    )

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

    @property
    def data_scope(self):
        from app.common.security import max_scope

        return max_scope(self)

    def to_dict(self, fields=None):
        return {
            "id": self.id,
            "username": self.username,
            "real_name": self.real_name,
            "roles": [role.code for role in self.roles],
            "data_scope": self.data_scope,
        }


class Role(db.Model):
    __tablename__ = "sys_role"

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    code = db.Column(db.String(32), nullable=False, unique=True)
    name = db.Column(db.String(64), nullable=False)
    data_scope = db.Column(db.String(16), nullable=False, default="self")
    description = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    permissions = db.relationship(
        "Permission", secondary=role_permissions, backref="roles", lazy="selectin"
    )

    def to_dict(self, fields=None):
        return {"id": self.id, "code": self.code, "name": self.name,
                "data_scope": self.data_scope}


class Permission(db.Model):
    __tablename__ = "sys_permission"

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    code = db.Column(db.String(64), nullable=False, unique=True)
    name = db.Column(db.String(64), nullable=False)
    module = db.Column(db.String(32), nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    def to_dict(self, fields=None):
        return {"id": self.id, "code": self.code, "name": self.name,
                "module": self.module}
