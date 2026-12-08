"""应用配置：环境变量优先，默认值仅用于本地开发。"""

import os
from pathlib import Path
from secrets import token_hex
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

database_url = os.getenv("DATABASE_URL")
if not database_url:
    db_user = quote_plus(os.getenv("DB_USER", "att_app"))
    db_password = quote_plus(os.getenv("DB_PASSWORD", ""))
    db_host = os.getenv("DB_HOST", "127.0.0.1")
    db_port = os.getenv("DB_PORT", "3306")
    db_name = os.getenv("DB_NAME", "attendance_system")
    database_url = (
        f"mysql+pymysql://{db_user}:{db_password}@{db_host}:{db_port}/"
        f"{db_name}?charset=utf8mb4"
    )

# 相对路径按项目根目录解析，避免依赖启动时的当前目录。
_upload_folder = Path(os.getenv("UPLOAD_FOLDER", "storage"))
if not _upload_folder.is_absolute():
    _upload_folder = (BASE_DIR / _upload_folder).resolve()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY") or token_hex(32)

    SQLALCHEMY_DATABASE_URI = database_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 3600}

    TZ = os.getenv("TZ", "Asia/Shanghai")
    UPLOAD_FOLDER = str(_upload_folder)
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024

    # 日报异步重算 worker：业务事务只登记待重算日期，由后台任务准实时消费
    RECALC_WORKER_ENABLED = os.getenv("RECALC_WORKER_ENABLED", "1").strip().lower() in (
        "1", "true", "yes"
    )
    RECALC_WORKER_INTERVAL_SECONDS = int(os.getenv("RECALC_WORKER_INTERVAL_SECONDS", "3"))

    # 业务参数：排班日报结算用
    PUNCH_WINDOW_BEFORE_HOURS = 2
    PUNCH_WINDOW_AFTER_HOURS = 4
    OVERTIME_MULTIPLIER = {"workday": 1.5, "weekend": 2.0, "holiday": 3.0}
