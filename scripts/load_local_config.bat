@echo off
rem 从项目根目录的 .env 读取本机配置；该文件不入库。
rem 这里只用相对路径定位 .env，换机器/换目录无需修改脚本。
set "LOCAL_ENV=%~dp0..\.env"
if not exist "%LOCAL_ENV%" (
  echo [ERROR] 未找到本地配置: %LOCAL_ENV%
  echo 请先复制 .env.example 为 .env，并填写本机路径与密钥。
  exit /b 1
)
for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%LOCAL_ENV%") do set "%%A=%%B"
if not defined MYSQL_HOME (
  echo [ERROR] 本地配置缺少 MYSQL_HOME，请在 .env 中填写 MySQL 目录。
  exit /b 1
)
exit /b 0
