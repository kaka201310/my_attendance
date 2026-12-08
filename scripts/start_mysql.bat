@echo off
chcp 65001 >nul
call "%~dp0load_local_config.bat"
if errorlevel 1 exit /b 1
if not exist "%MYSQL_HOME%\bin\mysqld.exe" (
  echo [ERROR] MySQL not found at %MYSQL_HOME%
  exit /b 1
)
echo Starting MySQL 8.0.46 ...
start "MySQL-8.0.46" /MIN "%MYSQL_HOME%\bin\mysqld.exe" --defaults-file="%MYSQL_HOME%\my.ini"
echo Started. Run scripts\stop_mysql.bat to stop.
