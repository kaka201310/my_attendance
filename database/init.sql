-- 首次初始化：请用 root 账号执行本脚本
-- 命令：D:\2026\mysql\bin\mysql.exe -u root -p < D:\2026\attendance-system\database\init.sql
-- 执行前请将下方占位口令替换为强口令，并同步填写到 .env 的 DB_PASSWORD。

CREATE DATABASE IF NOT EXISTS attendance_system
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS 'att_app'@'localhost' IDENTIFIED BY 'REPLACE_WITH_A_STRONG_PASSWORD';
CREATE USER IF NOT EXISTS 'att_app'@'127.0.0.1' IDENTIFIED BY 'REPLACE_WITH_A_STRONG_PASSWORD';
GRANT ALL PRIVILEGES ON attendance_system.* TO 'att_app'@'localhost';
GRANT ALL PRIVILEGES ON attendance_system.* TO 'att_app'@'127.0.0.1';
FLUSH PRIVILEGES;
