@echo off
chcp 65001 >nul
call "%~dp0load_local_config.bat"
if errorlevel 1 exit /b 1
if not defined BACKUP_DIR (
  echo [ERROR] 本地配置缺少 BACKUP_DIR，请在 .env 中填写备份目录。
  exit /b 1
)
if not exist "%BACKUP_DIR%" mkdir "%BACKUP_DIR%"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set STAMP=%%i
"%MYSQL_HOME%\bin\mysqldump.exe" -u root -p -P 3306 --single-transaction --routines --triggers attendance_system > "%BACKUP_DIR%\attendance_system_%STAMP%.sql"
echo Backup saved to %BACKUP_DIR%\attendance_system_%STAMP%.sql
