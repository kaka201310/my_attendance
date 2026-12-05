"""初始化考勤系统数据库结构（备用脚本）。

推荐命令：flask init-db（加载 schema.sql 并导入当年工作日历）。
本脚本仅执行 schema.sql，不导入工作日历。

用法：
    D:\\2026\\venv\\Scripts\\python.exe D:\\2026\\attendance-system\\scripts\\init_db.py

前提：MySQL 已启动，且 database/init.sql 已用 root 执行过。
"""

import os
import sys
from pathlib import Path

import pymysql
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

HOST = os.getenv("DB_HOST", "127.0.0.1")
PORT = int(os.getenv("DB_PORT", "3306"))
USER = os.getenv("DB_USER", "att_app")
PASSWORD = os.getenv("DB_PASSWORD", "")

schema_file = ROOT / "database" / "schema.sql"
if not schema_file.exists():
    sys.exit(f"[ERROR] 找不到建表脚本: {schema_file}")

sql = schema_file.read_text(encoding="utf-8")

conn = pymysql.connect(
    host=HOST,
    port=PORT,
    user=USER,
    password=PASSWORD,
    charset="utf8mb4",
    autocommit=True,
)

try:
    with conn.cursor() as cursor:
        executed = 0
        for statement in sql.split(";"):
            statement = statement.strip()
            if not statement:
                continue
            cursor.execute(statement)
            executed += 1
    print(f"[OK] 数据库初始化完成，共执行 {executed} 条语句。")
finally:
    conn.close()
