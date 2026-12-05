@echo off
chcp 65001 >nul
set "MYSQL_HOME=D:\2026\mysql"
set "BACKUP_DIR=D:\2026\backup"
if not exist "%BACKUP_DIR%" mkdir "%BACKUP_DIR%"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set STAMP=%%i
"%MYSQL_HOME%\bin\mysqldump.exe" -u root -p -P 3306 --single-transaction --routines --triggers attendance_system > "%BACKUP_DIR%\attendance_system_%STAMP%.sql"
echo Backup saved to %BACKUP_DIR%\attendance_system_%STAMP%.sql
