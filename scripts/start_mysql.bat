@echo off
chcp 65001 >nul
set "MYSQL_HOME=D:\2026\mysql"
if not exist "%MYSQL_HOME%\bin\mysqld.exe" (
  echo [ERROR] MySQL not found at %MYSQL_HOME%
  exit /b 1
)
echo Starting MySQL 8.0.46 ...
start "MySQL-8.0.46" /MIN "%MYSQL_HOME%\bin\mysqld.exe" --defaults-file="%MYSQL_HOME%\my.ini"
echo Started. Run scripts\stop_mysql.bat to stop.
