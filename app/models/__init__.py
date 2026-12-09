"""模型注册入口：导入即完成 SQLAlchemy 映射。"""

from .auth import Permission, Role, User
from .base import Base, Timed
from .domain_event import DomainEvent
from .leave import LeaveGrant, LeaveRequest, LeaveRequestDay, LeaveType
from .org import Department, Employee
from .overtime import OvertimeRequest, OvertimeRequestDay
from .punch import Daily, Monthly, Punch, PunchCorrect
from .recalc import RecalcTask
from .schedule import (
    Group, Schedule, ScheduleSegment, ScheduleTemplate, ScheduleTemplateItem,
    Shift, ShiftSwap, WorkCalendar,
)
from .support import Approval, AuditLog, Notice

__all__ = [
    "Base", "Timed", "DomainEvent", "User", "Role", "Permission", "Department", "Employee",
    "Group", "Shift", "Schedule", "ScheduleSegment", "ShiftSwap", "WorkCalendar",
    "ScheduleTemplate", "ScheduleTemplateItem", "Punch", "PunchCorrect",
    "Daily", "Monthly", "RecalcTask", "LeaveType", "LeaveGrant", "LeaveRequest", "LeaveRequestDay",
    "OvertimeRequest", "OvertimeRequestDay", "Approval", "Notice", "AuditLog",
]
