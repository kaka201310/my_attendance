# 考勤管理系统

项目根目录即 Git 仓库根目录；以下路径均为相对路径。本机目录与密钥只写入 `.env`（已忽略，不入库）。

唯一设计文档：[`docs/考勤管理系统-整体架构设计文档.md`](docs/考勤管理系统-整体架构设计文档.md)。可执行建表依据：`database/schema.sql`（当前 30 表模型）；本文负责运行、命令与验证说明。

技术栈：Python 3.13 + Flask 3 + SQLAlchemy 2 + MySQL 8.0.46；前端为 Jinja2 + 原生 CSS/JS，无构建步骤。
分层：页面（Jinja2/JS） → REST API（Blueprint） → 模块 Service → 领域层（规则引擎/审批状态机/事件派发/统计） → SQLAlchemy 模型。

## 目录说明

项目内：

| 路径 | 内容 |
| --- | --- |
| `app/` | 应用代码：`__init__.py` 工厂、`config.py`、`extensions.py`、`cli.py` |
| `app/common/` | 统一响应、异常、权限、工具 |
| `app/models/` | 30 张表的 SQLAlchemy 模型 |
| `app/domain/` | 考勤规则引擎、审批状态机、领域事件派发、月报聚合（额度重放在 `app/modules/leave/balance.py`） |
| `app/modules/` | auth / schedule / punch / leave / overtime / support 六个模块 |
| `app/web/` | 页面路由、Jinja2 模板、`static/css` 与 `static/js` 前端资源 |
| `docs/` | 唯一设计文档：整体架构设计 |
| `database/` | `schema.sql`（建表与基础数据）、`init.sql`（MySQL 账号与库初始化） |
| `scripts/` | MySQL 启停、备份、备用初始化脚本；`load_local_config.bat` 读取本地配置 |
| `tests/` | 领域单测与端到端冒烟测试 |
| `.vscode/` | 工作区配置（解释器使用 `${workspaceFolder}/../venv` 相对路径） |
| `.env` | 本机配置：密钥、数据库口令、MySQL/备份目录；不入库 |

## 本地配置（首次必做）

```bat
copy .env.example .env
```

编辑 `.env`，填写 `SECRET_KEY`、`DB_PASSWORD`、各账号口令，以及运维脚本所需的本机目录：

```dotenv
MYSQL_HOME=<本机 MySQL 便携版目录>
BACKUP_DIR=<本机备份目录>
```

`scripts/start_mysql.bat`、`scripts/stop_mysql.bat`、`scripts/backup.bat` 通过 `scripts/load_local_config.bat` 读取这两项；仓库中的脚本不含任何绝对路径。`.env` 已在 `.gitignore` 中，不会上传 Git。
VS Code 解释器默认指向 `${workspaceFolder}/../venv/Scripts/python.exe`；若本机虚拟环境不在该位置，请在 VS Code 中选择本机解释器（该选择保存在本地工作区状态，不入库）。

## 快速开始

```bat
:: 1. 启动数据库（重启机器后需执行）
scripts\start_mysql.bat

:: 2. 进入项目根目录（以下命令均在此目录执行）
cd /d <项目根目录>

:: 3. 安装依赖（先激活本机虚拟环境）
python -m pip install -r requirements.txt

:: 4. 首次部署：建表 + 基础数据 + 管理员 + 演示数据
set FLASK_APP=app
python -m flask init-db
python -m flask create-admin admin --name 管理员
python -m flask seed-demo
python -m flask create-demo-users
python -m flask recalc

:: 5. 开发启动（浏览器打开 http://127.0.0.1:8080）
python -m flask run --port 8080

:: 6. 生产启动（Waitress）
python -m flask serve --port 8080

:: 7. 运行测试
python -m pytest tests -q
```

所有测试/演示账号口令统一放在 `.env`：`ADMIN_PASSWORD`（`create-admin` 省略口令时读取）、
`TEST_ADMIN_PASSWORD`（pytest 登录测试库 admin）、`DEMO_ZHANGSAN_PASSWORD` 与
`DEMO_MANAGER_PASSWORD`（`create-demo-users` 读取）。改完 `.env` 后重跑对应初始化命令即可
把已有账号的口令同步过去；未配置演示账号口令时才会随机生成并只显示一次。
运行端到端冒烟测试时请使用专用测试数据库，并确保 `TEST_ADMIN_PASSWORD` 与测试库
admin 账号的口令一致。

全新机器还需先用 root 执行 `database/init.sql` 创建库与开发账号。执行前请将脚本中的数据库口令占位符替换为强口令，并同步配置 `.env` 中的 `DB_PASSWORD`；脚本不会修改 root 口令。项目仅支持按当前 30 表模型全新安装，不提供旧库迁移；已有旧结构数据库请重建后再执行初始化流程。

演示账号：

| 账号 | 密码 | 角色 | 用途 |
| --- | --- | --- | --- |
| `admin` | 创建时由管理员设置 | 管理员/HR | 全公司数据、排班维护、各类审批、报表导出 |
| `manager` | 首次创建时随机生成并输出一次 | 主管 | 本部门数据、审批 |
| `zhangsan` | 首次创建时随机生成并输出一次 | 员工 | 本人数据、移动打卡、发起申请 |

首次运行前，请在 `.env` 中为 `SECRET_KEY` 和 `DB_PASSWORD` 设置随机强值。演示账号密码仅在首次创建时显示，请妥善保存。

## 页面入口

| 页面 | 路径 | 主要能力 |
| --- | --- | --- |
| 工作台 | `/dashboard` | 当日排班/打卡、待办审批、近 7 日日报、调休余额 |
| 排班管理 | `/schedule` | 月历视图、按考勤组/模板生成、班次调整、调班审批 |
| 打卡管理 | `/punch` | 打卡流水、代打卡、补卡申请与审批 |
| 请假管理 | `/leave` | 选择假别申请、余额、撤销、审批；列表待审批置顶，以业务编号 `LO261210-00001` 展示 ID，详情列显示「假类列表，N天，总计X小时」并可点击/hover 跳转，hover 按 `lv_request_day` 展开请假日期/假类/起止时间/事由 |
| 加班管理 | `/overtime` | 选择加班类型申请、认定工时审批、调休余额；列表待审批置顶，以业务编号 `OT261210-00001` 展示 ID，详情列显示「加班类型列表，N天，总计X小时」并可点击/hover 跳转，hover 按 `ot_request_day` 展开加班日期/加班类型/起止时间/事由 |
| 请假申请详情 | `/leave-requests/<id>` | 按天提交明细、审批进度时间线 |
| 加班申请详情 | `/overtime-requests/<id>` | 按天提交明细、审批进度时间线 |
| 考勤报表 | `/report` | 日报/月报、重算、Excel 导出 |
| 组织与班次 | `/admin` | 员工、部门、考勤组规则、班次、工作日历、排班模板 |
| 移动打卡 | `/m/punch` | 手机端定位打卡与当日流水 |

页面模板由服务端渲染，数据交互均走 `/api`；业务规则集中在 Service 与领域层，按钮按角色权限码显隐。

## 常用运维命令

```bat
flask recalc --start 2026-12-01 --end 2026-12-31    :: 重算日报
flask recalc --month 2026-12                        :: 重算月报
flask seed-calendar --year 2026                     :: 导入年度周末基线
```

## 接口示例

```http
POST /api/auth/login        {"username":"admin","password":"管理员设置的口令"}
POST /api/punches           {"employee_id":1,"punch_type":"in","punch_time":"2026-12-04 09:05:00"}
POST /api/leave-requests    {"days":[{"type_id":2,"leave_date":"2026-12-04","hours":2}]}
POST /api/overtime-requests {"days":[{"start_time":"2026-12-04 18:00:00","end_time":"2026-12-04 20:00:00","compensation":"compoff","ot_type":"auto"}]}
GET  /api/leave-types                      :: 假别选项
GET  /api/overtime-types                   :: 加班类型选项（auto/workday/makeup_work/weekend/holiday）
GET  /api/leave-requests/<id>              :: 请假申请详情（业务编号 + 按天明细 + 审批进度）
GET  /api/overtime-requests/<id>           :: 加班申请详情（业务编号 + 按天明细 + 审批进度）
GET  /api/daily?employee_id=1
GET  /api/monthly?month=2026-12
GET  /api/reports/export?month=2026-12
```

完整接口清单见架构文档第 5.2 节。统一响应格式：`{"code":0,"message":"ok","data":{...},"trace_id":"..."}`。

## 实现状态

排班、打卡、请假、加班四个模块及认证、组织、审批、报表均已实现；`tests/` 下 **11 项测试全部通过**，覆盖登录、排班、打卡、请假审批、加班认定与调休入账、调班审批、补卡审批、工作日历、模板排班、日报月报与 Excel 导出，以及重算任务的去重与消费。

数据模型为当前新建模的 **30 张表**：工作日历驱动加班类型与工作日判定，排班支持模板套用与跨天时间点冗余，`att_schedule_segment` 在生成排班时物化工时/休息段，规则下沉到考勤组，加班审批支持认定工时。

假期额度改为**批次 + 按天重放**模型：`lv_grant` 只记授予（顺延/新授/加班折算）与有效期，`lv_request` 是审批容器（支持一次混提多个假别），`lv_request_day` 是实际按天假单实体（含按天删除状态与留痕）。加班同构：`ot_request` 为审批容器，`ot_request_day` 为按天实体，支持混提与单天删除。余额不存可变汇总列，按 `leave_date` 升序 + FEFO 重放推导；取消或删天只改单据状态，额度自动归位。加班审批通过事件追加一条 `compoff` 授予批次。

提交校验：同一员工待审批/已通过的同类单据（请假与请假、加班与加班）其按天明细时间段不得重叠（`app/domain/overlap.py`，半开区间相交即拒绝、首尾相接允许，员工行锁防并发）；撤销、驳回或删除明细后释放占用。

日报为异步准实时：业务操作只在同事务内向 `att_recalc_task` 登记待重算日期，后台 worker 每 3 秒去重消费并调用唯一实现 `calculate_daily`；月报保持手动触发（`flask recalc --month` 或 `/api/daily/recalc`）。加班审批的调休入账同样改为领域事件：只写 `att_domain_event`，由请假与额度模块消费入账，加班模块不再直接写入额度表。失败事件保留在表中，`.env` 中 `RECALC_WORKER_ENABLED=0` 可关闭 worker。

Web 页面与移动 H5 打卡页已按架构文档实现，8 个页面经无头浏览器逐页验证：数据正常加载、无 JS 运行时错误；并跑通「请假申请 → 审批」「移动端打卡」「日历维护」「模板生成排班」「加班认定审批」交互闭环。

法定节假日需每年在工作日历页维护一次（`flask seed-calendar` 仅导入周末基线）；设备台账 `attendance_device` 仍为后续扩展项。
