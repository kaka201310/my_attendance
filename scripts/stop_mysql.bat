@echo off
chcp 65001 >nul
call "%~dp0load_local_config.bat"
if errorlevel 1 exit /b 1
echo Stopping MySQL ...
"%MYSQL_HOME%\bin\mysqladmin.exe" -u root -p -P 3306 shutdown
echo Done.
