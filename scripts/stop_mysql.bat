@echo off
chcp 65001 >nul
set "MYSQL_HOME=D:\2026\mysql"
echo Stopping MySQL ...
"%MYSQL_HOME%\bin\mysqladmin.exe" -u root -p -P 3306 shutdown
echo Done.
