"""组织与员工模型。"""

from app.extensions import db

from .base import Timed


class Department(Timed):
    __tablename__ = "org_department"

    name = db.Column(db.String(128), nullable=False)
    parent_id = db.Column(db.BigInteger)
    leader_id = db.Column(db.BigInteger)
    sort = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.SmallInteger, nullable=False, default=1)


class Employee(Timed):
    __tablename__ = "hr_employee"

    employee_no = db.Column(db.String(32), nullable=False, unique=True)
    user_id = db.Column(db.BigInteger, unique=True)
    name = db.Column(db.String(64), nullable=False)
    department_id = db.Column(db.BigInteger)
    group_id = db.Column(db.BigInteger)
    hire_date = db.Column(db.Date)
    leave_date = db.Column(db.Date)
    status = db.Column(db.SmallInteger, nullable=False, default=1)
    phone = db.Column(db.String(20))

    def to_dict(self, fields=None):
        return {
            "id": self.id,
            "employee_no": self.employee_no,
            "name": self.name,
            "department_id": self.department_id,
            "group_id": self.group_id,
            "status": self.status,
            "hire_date": self.hire_date.isoformat() if self.hire_date else None,
        }
