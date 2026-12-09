"""运维命令：建表、建管理员、演示数据、重算、启动服务。"""

from datetime import date, datetime, time, timedelta
from pathlib import Path
from secrets import token_urlsafe

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select, text

from app.common.utils import D, money, parse_date
from app.extensions import db


def register_cli(app):
    app.cli.add_command(init_db_cmd)
    app.cli.add_command(create_admin_cmd)
    app.cli.add_command(seed_demo_cmd)
    app.cli.add_command(create_demo_users_cmd)
    app.cli.add_command(migrate_v2_cmd)
    app.cli.add_command(seed_calendar_cmd)
    app.cli.add_command(recalc_cmd)
    app.cli.add_command(serve_cmd)


@click.command("init-db")
@with_appcontext
def init_db_cmd():
    """按 database/schema.sql 建表并写入基础数据。"""
    path = Path(current_app.root_path).parent / "database" / "schema.sql"
    sql = path.read_text(encoding="utf-8")
    with db.engine.connect() as conn:
        for statement in sql.split(";"):
            statement = statement.strip()
            if statement:
                conn.execute(text(statement))
        conn.commit()
    seed_calendar_cmd.callback(year=date.today().year)
    click.echo(f"[OK] 已执行 {path}，并导入当年工作日历")


@click.command("create-admin")
@click.argument("username")
@click.argument("password")
@click.option("--name", default="系统管理员", show_default=True)
@with_appcontext
def create_admin_cmd(username, password, name):
    """创建管理员账号：flask create-admin <用户名> <口令>"""
    from app.models.auth import Role, User

    if db.session.scalar(select(User).where(User.username == username)):
        click.echo("[跳过] 用户已存在")
        return

    roles = db.session.scalars(
        select(Role).where(Role.code.in_(["admin", "hr"]))
    ).all()
    user = User(username=username, real_name=name)
    user.set_password(password)
    user.roles.extend(roles)
    db.session.add(user)
    db.session.commit()
    click.echo(f"[OK] 管理员 {username} 已创建")


@click.command("seed-demo")
@with_appcontext
def seed_demo_cmd():
    """生成演示数据：部门、员工、考勤组、排班与若干打卡。"""
    from app.models.org import Department, Employee
    from app.models.punch import Punch
    from app.models.schedule import Group, Schedule
    from app.modules.schedule.service import sync_schedule_segments

    today = date.today()
    month_start = today.replace(day=1)

    dept = db.session.scalar(select(Department).where(Department.name == "研发部"))
    if dept is None:
        dept = Department(name="研发部")
        db.session.add(dept)
        db.session.flush()

    group = db.session.scalar(select(Group).where(Group.name == "研发考勤组"))
    if group is None:
        group = Group(name="研发考勤组", department_id=dept.id, workday_type="mon_fri")
        db.session.add(group)
        db.session.flush()

    emp = db.session.scalar(select(Employee).where(Employee.employee_no == "D001"))
    if emp is None:
        emp = Employee(employee_no="D001", name="张三", department_id=dept.id,
                       group_id=group.id, hire_date=month_start)
        db.session.add(emp)
        db.session.flush()

    created = 0
    day = month_start
    while day <= today:
        if day.weekday() < 5:
            exists = db.session.scalar(
                select(Schedule).where(Schedule.employee_id == emp.id,
                                       Schedule.schedule_date == day)
            )
            if not exists:
                schedule = Schedule(employee_id=emp.id, schedule_date=day,
                                    shift_id=1, group_id=group.id, source="generate")
                db.session.add(schedule)
                db.session.flush()
                sync_schedule_segments(schedule)
                created += 1
            if day < today:
                for kind, hour in (("in", 9), ("out", 18)):
                    db.session.add(Punch(
                        employee_id=emp.id,
                        punch_time=datetime.combine(day, time(hour, 5)),
                        punch_type=kind, method="gps", source="normal", status="valid",
                    ))
        day += timedelta(days=1)

    db.session.commit()
    click.echo(f"[OK] 演示数据完成：新增排班 {created} 条，员工 {emp.employee_no}")


@click.command("create-demo-users")
@with_appcontext
def create_demo_users_cmd():
    """创建演示账号：员工 zhangsan、主管 manager（需先执行 seed-demo）。"""
    from app.models.auth import Role, User
    from app.models.org import Employee

    base = db.session.scalar(select(Employee).where(Employee.employee_no == "D001"))
    if base is None:
        raise click.ClickException("请先执行 flask seed-demo")

    leader = db.session.scalar(select(Employee).where(Employee.employee_no == "D002"))
    if leader is None:
        leader = Employee(
            employee_no="D002", name="李四", department_id=base.department_id,
            group_id=base.group_id, hire_date=date.today().replace(day=1),
        )
        db.session.add(leader)
        db.session.flush()

    accounts = (
        ("zhangsan", "张三", "employee", base),
        ("manager", "李四", "manager", leader),
    )
    created_accounts = []
    for username, name, role_code, employee in accounts:
        user = db.session.scalar(select(User).where(User.username == username))
        if user is None:
            password = token_urlsafe(18)
            role = db.session.scalar(select(Role).where(Role.code == role_code))
            user = User(username=username, real_name=name)
            user.set_password(password)
            user.roles.append(role)
            db.session.add(user)
            db.session.flush()
            created_accounts.append((username, password))
        employee.user_id = user.id
    db.session.commit()
    click.echo("[OK] 演示账号 zhangsan / manager 已创建并绑定员工档案")
    if created_accounts:
        click.echo("请立即保存新生成的演示账号口令（之后不会再次显示）：")
        for username, password in created_accounts:
            click.echo(f"{username}: {password}")


@click.command("migrate-v2")
@with_appcontext
def migrate_v2_cmd():
    """把旧模型幂等升级为当前模型（日历/模板 + 规则下沉 + 时段明细 + 事件 + 批次额度/按天假单）。"""
    from app.models.schedule import Schedule, ScheduleSegment
    from app.modules.schedule.service import sync_schedule_segments

    path = Path(current_app.root_path).parent / "database" / "schema.sql"
    with db.engine.connect() as conn:
        for statement in path.read_text(encoding="utf-8").split(";"):
            statement = statement.strip()
            if statement:
                conn.execute(text(statement))
        conn.commit()

    def columns(table):
        return {row[0] for row in db.session.execute(text(f"SHOW COLUMNS FROM `{table}`"))}

    additions = {
        "att_group": {
            "flexible_minutes": "INT NOT NULL DEFAULT 5",
            "late_tolerance_minutes": "INT NOT NULL DEFAULT 0",
            "early_tolerance_minutes": "INT NOT NULL DEFAULT 0",
            "absent_threshold_minutes": "INT NOT NULL DEFAULT 240",
            "min_overtime_minutes": "INT NOT NULL DEFAULT 30",
            "max_overtime_hours_day": "DECIMAL(4,2) NOT NULL DEFAULT 4.00",
            "max_overtime_hours_month": "DECIMAL(5,2) NOT NULL DEFAULT 36.00",
        },
        "att_schedule": {
            "shift_start": "DATETIME DEFAULT NULL",
            "shift_end": "DATETIME DEFAULT NULL",
        },
        "ot_request": {
            "actual_hours": "DECIMAL(6,2) DEFAULT NULL",
            "comp_hours": "DECIMAL(6,2) DEFAULT NULL",
            "work_content": "VARCHAR(500) DEFAULT NULL",
            "attachment_ids": "TEXT DEFAULT NULL",
        },
    }
    changed = 0
    for table, fields in additions.items():
        existing = columns(table)
        for name, definition in fields.items():
            if name not in existing:
                db.session.execute(text(f"ALTER TABLE `{table}` ADD COLUMN `{name}` {definition}"))
                changed += 1
    db.session.commit()

    # 排班时段明细：历史排班按现有班次幂等物化 work/break 段
    backfilled = 0
    for schedule in db.session.scalars(
        select(Schedule).where(Schedule.shift_id.is_not(None))
    ).all():
        exists = db.session.scalar(
            select(ScheduleSegment.id).where(ScheduleSegment.schedule_id == schedule.id)
        )
        if not exists:
            sync_schedule_segments(schedule)
            backfilled += 1
    db.session.commit()

    # 旧版 ot_compoff 并入调休授予批次
    tables = {row[0] for row in db.session.execute(text("SHOW TABLES"))}
    if "ot_compoff" in tables:
        type_id = db.session.scalar(text("SELECT id FROM lv_type WHERE code='compoff'"))
        for employee_id, year, total, used in db.session.execute(text(
            "SELECT employee_id, year, total_hours, used_hours FROM ot_compoff"
        )).all():
            db.session.execute(text(
                "INSERT INTO lv_grant (employee_id, type_id, source, source_year, "
                "granted_hours, opening_hours, valid_from, valid_to, status, remark) "
                "VALUES (:e, :t, 'imported', :y, :total, :used, :f, :to, 'active', :r)"
            ), {"e": employee_id, "t": type_id, "y": year, "total": total,
                "used": used, "f": date(year, 1, 1), "to": date(year, 12, 31),
                "r": "ot_compoff 存量导入"})
        db.session.execute(text("DROP TABLE ot_compoff"))
        db.session.commit()
        click.echo("[OK] ot_compoff 已并入 lv_grant 授予批次")

    # lv_balance 存量余额 -> lv_grant 批次（期初已用记入 opening_hours）
    if "lv_balance" in tables:
        for row in db.session.execute(text(
            "SELECT employee_id, type_id, year, total_hours, used_hours, frozen_hours "
            "FROM lv_balance"
        )).all():
            employee_id, type_id, year, total, used, frozen = row
            db.session.execute(text(
                "INSERT INTO lv_grant (employee_id, type_id, source, source_year, "
                "granted_hours, opening_hours, valid_from, valid_to, status, remark) "
                "VALUES (:e, :t, 'imported', :y, :total, :occupied, :f, :to, 'active', :r)"
            ), {"e": employee_id, "t": type_id, "y": year, "total": total,
                "occupied": D(used) + D(frozen), "f": date(year, 1, 1),
                "to": date(year, 12, 31), "r": "lv_balance 存量导入"})
        db.session.execute(text("DROP TABLE lv_balance"))
        db.session.commit()
        click.echo("[OK] lv_balance 已转为 lv_grant 批次，旧表已删除")

    # lv_request 旧列展开为 lv_request_day，再删列
    balance_cols = columns("lv_request")
    if "start_time" in balance_cols:
        rows = db.session.execute(text(
            "SELECT id, employee_id, type_id, start_time, end_time, duration_hours, "
            "reason, attachment_ids, approved_at FROM lv_request"
        )).all()
        for rid, emp, type_id, start, end, duration, reason, attachments, approved_at in rows:
            existing = db.session.scalar(text(
                "SELECT COUNT(*) FROM lv_request_day WHERE request_id=:r"
            ), {"r": rid})
            if existing:
                continue
            total_minutes = max(1, int((end - start).total_seconds() // 60))
            cursor = start
            while cursor < end:
                day = cursor.date()
                day_end = min(end, datetime.combine(day + timedelta(days=1), time.min))
                minutes = max(0, int((day_end - cursor).total_seconds() // 60))
                if minutes > 0:
                    hours = D(minutes) / D(60) * D(duration) / (D(total_minutes) / D(60))
                    db.session.execute(text(
                        "INSERT INTO lv_request_day (request_id, employee_id, type_id, "
                        "leave_date, hours, period, reason, attachment_ids, status, approved_at) "
                        "VALUES (:r, :e, :t, :d, :h, 'custom', :reason, :att, 'active', :app)"
                    ), {"r": rid, "e": emp, "t": type_id, "d": day, "h": money(hours),
                        "reason": reason, "att": attachments, "app": approved_at})
                cursor = day_end
        for column in ("start_time", "end_time", "duration_hours", "type_id",
                       "reason", "attachment_ids"):
            db.session.execute(text(f"ALTER TABLE lv_request DROP COLUMN `{column}`"))
        db.session.commit()
        click.echo("[OK] lv_request 已展开为按天明细，旧业务列已删除")

    # 回填排班完整时间点与加班认定值
    db.session.execute(text("""
        UPDATE att_schedule s JOIN att_shift sh ON sh.id = s.shift_id
        SET s.shift_start = TIMESTAMP(s.schedule_date, sh.start_time),
            s.shift_end = TIMESTAMP(
                IF(sh.cross_day = 1, DATE_ADD(s.schedule_date, INTERVAL 1 DAY), s.schedule_date),
                sh.end_time)
        WHERE s.shift_start IS NULL
    """))
    db.session.execute(text("""
        UPDATE ot_request
        SET actual_hours = COALESCE(actual_hours, hours),
            comp_hours = COALESCE(comp_hours, hours * CASE ot_type
                WHEN 'weekend' THEN 1.5 WHEN 'holiday' THEN 2 ELSE 1 END)
        WHERE actual_hours IS NULL
    """))
    db.session.commit()
    seed_calendar_cmd.callback(year=date.today().year)
    click.echo(
        f"[OK] v2 迁移完成：新增列 {changed} 个，时段明细回填 {backfilled} 条"
    )


@click.command("seed-calendar")
@click.option("--year", type=int, default=None, help="导入年份，默认今年")
@with_appcontext
def seed_calendar_cmd(year=None):
    """按周末生成工作日历基线；法定节假日与调休上班日可通过 API 覆盖。"""
    year = year or date.today().year
    day = date(year, 1, 1)
    rows = []
    while day.year == year:
        rows.append({"d": day.isoformat(), "t": "weekend" if day.weekday() >= 5 else "workday"})
        day = day + timedelta(days=1)
    with db.engine.connect() as conn:
        conn.execute(text(
            "INSERT IGNORE INTO work_calendar (cal_date, day_type) VALUES (:d, :t)"
        ), rows)
        conn.commit()
    click.echo(f"[OK] {year} 年工作日历已导入 {len(rows)} 天")


@click.command("recalc")
@click.option("--employee-id", type=int, help="指定员工 ID，默认全部")
@click.option("--start", help="起始日期 YYYY-MM-DD")
@click.option("--end", help="结束日期 YYYY-MM-DD")
@click.option("--month", help="重算月份 YYYY-MM")
@with_appcontext
def recalc_cmd(employee_id, start, end, month):
    """重算日报或月报。"""
    from app.domain.attendance import recalc_range
    from app.domain.report import recalc_month

    if month:
        value = parse_date(month + "-01")
        count = recalc_month(employee_id, value.year, value.month)
        db.session.commit()
        click.echo(f"[OK] 月报重算 {count} 条")
        return

    begin = parse_date(start) if start else date.today().replace(day=1)
    finish = parse_date(end) if end else date.today()
    count = recalc_range(employee_id, begin, finish)
    db.session.commit()
    click.echo(f"[OK] 日报重算 {count} 条")


@click.command("serve")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8080, show_default=True)
def serve_cmd(host, port):
    """生产启动：flask serve"""
    from waitress import serve

    from app import create_app as factory

    serve(factory(), host=host, port=port)
