"""基础支撑业务：组织、员工、考勤组、月报导出。"""

from sqlalchemy import select

from app.common.security import scoped_employee_ids
from app.extensions import db
from app.models.org import Department, Employee
from app.models.punch import Monthly
from app.models.schedule import Group


def employee_query(user, keyword=None, department_id=None):
    query = select(Employee).where(Employee.status == 1)
    visible = scoped_employee_ids(user)
    if visible is not None:
        query = query.where(Employee.id.in_(visible or [-1]))
    if keyword:
        query = query.where(Employee.name.like(f"%{keyword}%"))
    if department_id:
        query = query.where(Employee.department_id == department_id)
    return query.order_by(Employee.id)


def departments():
    rows = db.session.scalars(select(Department).where(Department.status == 1)).all()
    return [row.to_dict() for row in rows]


def groups():
    rows = db.session.scalars(select(Group).where(Group.status == 1)).all()
    return [row.to_dict() for row in rows]


def monthly_rows(user, month):
    query = select(Monthly).where(Monthly.stat_month == month)
    visible = scoped_employee_ids(user)
    if visible is not None:
        query = query.where(Monthly.employee_id.in_(visible or [-1]))
    return db.session.scalars(query.order_by(Monthly.employee_id)).all()
