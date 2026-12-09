"""运维命令：建表、建管理员、演示数据、重算、启动服务。"""

import os
from datetime import date, datetime, time, timedelta
from pathlib import Path
from secrets import token_urlsafe

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select, text

from app.common.utils import parse_date
from app.extensions import db


def register_cli(app):
    app.cli.add_command(init_db_cmd)
    app.cli.add_command(create_admin_cmd)
    app.cli.add_command(seed_demo_cmd)
    app.cli.add_command(create_demo_users_cmd)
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
@click.argument("password", required=False)
@click.option("--name", default="系统管理员", show_default=True)
@with_appcontext
def create_admin_cmd(username, password, name):
    """创建管理员账号：口令省略时从 .env 的 ADMIN_PASSWORD 读取。"""
    from app.models.auth import Role, User

    password_source = "显式参数"
    if not password:
        password = (os.getenv("ADMIN_PASSWORD") or "").strip()
        password_source = ".env / ADMIN_PASSWORD"
    if not password:
        raise click.ClickException("请在 .env 配置 ADMIN_PASSWORD，或显式传入口令参数")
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
    click.echo(f"[OK] 管理员 {username} 已创建（口令来源：{password_source}）")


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
        ("zhangsan", "张三", "employee", base, "DEMO_ZHANGSAN_PASSWORD"),
        ("manager", "李四", "manager", leader, "DEMO_MANAGER_PASSWORD"),
    )
    created_accounts = []
    synced_accounts = []
    for username, name, role_code, employee, env_key in accounts:
        env_password = (os.getenv(env_key) or "").strip()
        user = db.session.scalar(select(User).where(User.username == username))
        if user is None:
            password = env_password or token_urlsafe(18)
            role = db.session.scalar(select(Role).where(Role.code == role_code))
            user = User(username=username, real_name=name)
            user.set_password(password)
            user.roles.append(role)
            db.session.add(user)
            db.session.flush()
            created_accounts.append((username, password, env_key if env_password else "随机生成"))
        elif env_password and not user.check_password(env_password):
            # .env 是演示账号口令的唯一来源：改了 .env 再执行一次即可同步
            user.set_password(env_password)
            synced_accounts.append((username, env_key))
        employee.user_id = user.id
    db.session.commit()
    click.echo("[OK] 演示账号 zhangsan / manager 已创建并绑定员工档案")
    if synced_accounts:
        click.echo("已按 .env 重置以下演示账号口令：")
        for username, env_key in synced_accounts:
            click.echo(f"{username}: {env_key}")
    if created_accounts:
        from_env = [f"{u} ({src})" for u, _p, src in created_accounts if src != "随机生成"]
        if from_env:
            click.echo(f"已从 .env 读取口令：{', '.join(from_env)}")
        random_accounts = [(u, p) for u, p, src in created_accounts if src == "随机生成"]
        if random_accounts:
            click.echo("未在 .env 配置，随机生成口令（请立即保存，之后不会再次显示）：")
            for username, password in random_accounts:
                click.echo(f"{username}: {password}")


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
