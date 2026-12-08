-- 首次初始化：请用 root 账号执行本脚本
-- 命令：mysql -u root -p < database/init.sql   （在项目根目录执行，mysql 来自本机 MySQL 的 bin 目录）
-- 执行前请将下方占位口令替换为强口令，并同步填写到 .env 的 DB_PASSWORD。

CREATE DATABASE IF NOT EXISTS attendance_system
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS 'att_app'@'localhost' IDENTIFIED BY 'REPLACE_WITH_A_STRONG_PASSWORD';
CREATE USER IF NOT EXISTS 'att_app'@'127.0.0.1' IDENTIFIED BY 'REPLACE_WITH_A_STRONG_PASSWORD';
GRANT ALL PRIVILEGES ON attendance_system.* TO 'att_app'@'localhost';
GRANT ALL PRIVILEGES ON attendance_system.* TO 'att_app'@'127.0.0.1';
FLUSH PRIVILEGES;
