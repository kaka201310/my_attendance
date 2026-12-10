-- 考勤管理系统 数据库结构
-- MySQL 8.0.46 / InnoDB / utf8mb4
-- 创建日期：2026-12-04

CREATE DATABASE IF NOT EXISTS attendance_system
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE attendance_system;

-- ============================================================
-- 1. 权限体系
-- ============================================================
CREATE TABLE IF NOT EXISTS sys_user (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL COMMENT '登录名',
  password_hash VARCHAR(255) NOT NULL COMMENT 'PBKDF2 加盐哈希',
  real_name VARCHAR(64) NOT NULL DEFAULT '',
  phone VARCHAR(20) DEFAULT NULL,
  email VARCHAR(128) DEFAULT NULL,
  status TINYINT NOT NULL DEFAULT 1 COMMENT '1启用 0停用',
  last_login_at DATETIME DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='系统用户';

CREATE TABLE IF NOT EXISTS sys_role (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  code VARCHAR(32) NOT NULL COMMENT 'employee/manager/hr/admin',
  name VARCHAR(64) NOT NULL,
  data_scope VARCHAR(16) NOT NULL DEFAULT 'self' COMMENT 'self/dept/all',
  description VARCHAR(255) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='角色';

CREATE TABLE IF NOT EXISTS sys_permission (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  code VARCHAR(64) NOT NULL COMMENT '如 schedule:write',
  name VARCHAR(64) NOT NULL,
  module VARCHAR(32) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='权限点';

CREATE TABLE IF NOT EXISTS sys_user_role (
  user_id BIGINT UNSIGNED NOT NULL,
  role_id BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY (user_id, role_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='用户角色关联';

CREATE TABLE IF NOT EXISTS sys_role_permission (
  role_id BIGINT UNSIGNED NOT NULL,
  permission_id BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY (role_id, permission_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='角色权限关联';

-- ============================================================
-- 2. 组织与员工
-- ============================================================
CREATE TABLE IF NOT EXISTS org_department (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(128) NOT NULL,
  parent_id BIGINT UNSIGNED DEFAULT NULL,
  leader_id BIGINT UNSIGNED DEFAULT NULL,
  sort INT NOT NULL DEFAULT 0,
  status TINYINT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_parent (parent_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='部门';

CREATE TABLE IF NOT EXISTS hr_employee (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_no VARCHAR(32) NOT NULL COMMENT '工号',
  user_id BIGINT UNSIGNED DEFAULT NULL,
  name VARCHAR(64) NOT NULL,
  department_id BIGINT UNSIGNED DEFAULT NULL,
  group_id BIGINT UNSIGNED DEFAULT NULL COMMENT '考勤组',
  hire_date DATE DEFAULT NULL,
  leave_date DATE DEFAULT NULL,
  status TINYINT NOT NULL DEFAULT 1 COMMENT '1在职 0离职',
  phone VARCHAR(20) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_employee_no (employee_no),
  UNIQUE KEY uk_user (user_id),
  KEY idx_dept (department_id),
  KEY idx_group (group_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='员工档案';

CREATE TABLE IF NOT EXISTS work_calendar (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  cal_date DATE NOT NULL COMMENT '日期',
  day_type VARCHAR(16) NOT NULL DEFAULT 'workday' COMMENT 'workday/weekend/holiday/makeup_work',
  holiday_name VARCHAR(64) DEFAULT NULL COMMENT '节日名称，如 春节',
  remark VARCHAR(255) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_cal_date (cal_date),
  KEY idx_day_type (day_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='工作日历（加班类型与工作日判定依据）';

-- ============================================================
-- 3. 排班模块
-- ============================================================
CREATE TABLE IF NOT EXISTS att_group (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(128) NOT NULL,
  department_id BIGINT UNSIGNED DEFAULT NULL,
  workday_type VARCHAR(32) NOT NULL DEFAULT 'mon_fri' COMMENT 'mon_fri/shift/custom',
  workdays VARCHAR(32) DEFAULT NULL COMMENT '自定义工作日 如 1,2,3,4,5',
  location_name VARCHAR(128) DEFAULT NULL,
  latitude DECIMAL(10,7) DEFAULT NULL,
  longitude DECIMAL(10,7) DEFAULT NULL,
  radius_meters INT NOT NULL DEFAULT 0 COMMENT 'GPS 允许半径，0 表示不校验',
  wifi_ssid VARCHAR(128) DEFAULT NULL,
  punch_methods VARCHAR(128) NOT NULL DEFAULT 'gps,wifi,qr' COMMENT '允许的打卡方式',
  need_photo TINYINT NOT NULL DEFAULT 0,
  flexible_minutes INT NOT NULL DEFAULT 5 COMMENT '组级弹性分钟，覆盖班次默认',
  late_tolerance_minutes INT NOT NULL DEFAULT 0 COMMENT '组级迟到容忍分钟',
  early_tolerance_minutes INT NOT NULL DEFAULT 0 COMMENT '组级早退容忍分钟',
  absent_threshold_minutes INT NOT NULL DEFAULT 240 COMMENT '缺卡超过该分钟数计旷工',
  min_overtime_minutes INT NOT NULL DEFAULT 30 COMMENT '加班最小起算分钟',
  max_overtime_hours_day DECIMAL(4,2) NOT NULL DEFAULT 4.00 COMMENT '单日加班认定上限',
  max_overtime_hours_month DECIMAL(5,2) NOT NULL DEFAULT 36.00 COMMENT '月度加班提醒上限',
  status TINYINT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_dept (department_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='考勤组（规则已下沉，优先级 组>班次>默认）';

CREATE TABLE IF NOT EXISTS att_shift (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(64) NOT NULL,
  start_time TIME NOT NULL,
  end_time TIME NOT NULL,
  cross_day TINYINT NOT NULL DEFAULT 0,
  break_minutes INT NOT NULL DEFAULT 0,
  work_minutes INT NOT NULL DEFAULT 480,
  flexible_minutes INT NOT NULL DEFAULT 0 COMMENT '弹性时间',
  late_tolerance_minutes INT NOT NULL DEFAULT 0 COMMENT '迟到容忍分钟',
  early_tolerance_minutes INT NOT NULL DEFAULT 0 COMMENT '早退容忍分钟',
  color VARCHAR(16) DEFAULT '#409eff',
  status TINYINT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='班次';

CREATE TABLE IF NOT EXISTS att_schedule (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  schedule_date DATE NOT NULL,
  shift_id BIGINT UNSIGNED DEFAULT NULL COMMENT 'NULL=休息',
  shift_start DATETIME DEFAULT NULL COMMENT '班次展开后的完整上班时间点',
  shift_end DATETIME DEFAULT NULL COMMENT '班次展开后的完整下班时间点（跨天顺延）',
  group_id BIGINT UNSIGNED DEFAULT NULL,
  source VARCHAR(16) NOT NULL DEFAULT 'generate' COMMENT 'generate/manual/swap',
  status VARCHAR(16) NOT NULL DEFAULT 'normal' COMMENT 'normal/swapped/cancelled',
  remark VARCHAR(255) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_emp_date (employee_id, schedule_date),
  KEY idx_group_date (group_id, schedule_date),
  KEY idx_date (schedule_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='排班表';

-- 排班时段明细：生成排班时从班次物化，休息段显式记录；日报仍读 att_schedule 冗余字段
CREATE TABLE IF NOT EXISTS att_schedule_segment (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  schedule_id BIGINT UNSIGNED NOT NULL COMMENT '关联 att_schedule.id',
  employee_id BIGINT UNSIGNED NOT NULL,
  schedule_date DATE NOT NULL,
  group_id BIGINT UNSIGNED DEFAULT NULL COMMENT '冗余考勤组，便于按日期+组查询',
  segment_no SMALLINT NOT NULL COMMENT '当日第几段，从 1 开始',
  segment_type VARCHAR(16) NOT NULL COMMENT 'work/break/ot/rest_day',
  plan_start DATETIME NOT NULL COMMENT '计划开始，跨天已顺延到次日',
  plan_end DATETIME NOT NULL COMMENT '计划结束，跨天已顺延到次日',
  plan_minutes INT NOT NULL DEFAULT 0 COMMENT '本段计划分钟数',
  is_paid TINYINT NOT NULL DEFAULT 1 COMMENT '是否计薪/计入工时；break=0',
  source VARCHAR(16) NOT NULL DEFAULT 'generate' COMMENT 'generate/template/manual/swap',
  status VARCHAR(16) NOT NULL DEFAULT 'normal' COMMENT 'normal/cancelled',
  remark VARCHAR(255) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_schedule_seg (schedule_id, segment_no),
  KEY idx_emp_date (employee_id, schedule_date, segment_no),
  KEY idx_date_group (schedule_date, group_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='排班时段明细（物化快照，休息段显式记录）';

CREATE TABLE IF NOT EXISTS schedule_template (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(64) NOT NULL,
  cycle_days INT NOT NULL DEFAULT 7 COMMENT '周期天数：7/14/30',
  status TINYINT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='排班模板';

CREATE TABLE IF NOT EXISTS schedule_template_item (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  template_id BIGINT UNSIGNED NOT NULL,
  day_index INT NOT NULL COMMENT '周期内第几天，从 1 开始',
  shift_id BIGINT UNSIGNED DEFAULT NULL COMMENT 'NULL 表示休息',
  is_rest TINYINT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_template_day (template_id, day_index)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='排班模板明细';

CREATE TABLE IF NOT EXISTS att_shift_swap (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  applicant_id BIGINT UNSIGNED NOT NULL,
  target_employee_id BIGINT UNSIGNED DEFAULT NULL,
  swap_date DATE NOT NULL,
  from_shift_id BIGINT UNSIGNED DEFAULT NULL,
  to_shift_id BIGINT UNSIGNED DEFAULT NULL,
  reason VARCHAR(500) DEFAULT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'draft/pending/approved/rejected/cancelled',
  approver_id BIGINT UNSIGNED DEFAULT NULL,
  approved_at DATETIME DEFAULT NULL,
  approve_comment VARCHAR(500) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_applicant (applicant_id, swap_date),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='调班申请';

-- ============================================================
-- 4. 打卡模块
-- ============================================================
CREATE TABLE IF NOT EXISTS att_punch (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  punch_time DATETIME NOT NULL,
  punch_type VARCHAR(16) NOT NULL COMMENT 'in/out',
  method VARCHAR(16) NOT NULL DEFAULT 'gps' COMMENT 'gps/wifi/qr/manual/device',
  latitude DECIMAL(10,7) DEFAULT NULL,
  longitude DECIMAL(10,7) DEFAULT NULL,
  location_name VARCHAR(128) DEFAULT NULL,
  wifi_ssid VARCHAR(128) DEFAULT NULL,
  device_id VARCHAR(64) DEFAULT NULL,
  photo_url VARCHAR(255) DEFAULT NULL,
  source VARCHAR(16) NOT NULL DEFAULT 'normal' COMMENT 'normal/correction',
  status VARCHAR(16) NOT NULL DEFAULT 'valid' COMMENT 'valid/invalid',
  remark VARCHAR(255) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_emp_time (employee_id, punch_time),
  KEY idx_time (punch_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='打卡记录';

CREATE TABLE IF NOT EXISTS att_punch_correct (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  punch_date DATE NOT NULL,
  punch_type VARCHAR(16) NOT NULL COMMENT 'in/out',
  correct_time DATETIME NOT NULL,
  reason VARCHAR(500) DEFAULT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending',
  approver_id BIGINT UNSIGNED DEFAULT NULL,
  approved_at DATETIME DEFAULT NULL,
  approve_comment VARCHAR(500) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_emp_date (employee_id, punch_date),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='补卡申请';

CREATE TABLE IF NOT EXISTS att_daily (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  stat_date DATE NOT NULL,
  shift_id BIGINT UNSIGNED DEFAULT NULL,
  first_punch DATETIME DEFAULT NULL,
  last_punch DATETIME DEFAULT NULL,
  late_minutes INT NOT NULL DEFAULT 0,
  early_minutes INT NOT NULL DEFAULT 0,
  work_minutes INT NOT NULL DEFAULT 0,
  absent_type VARCHAR(16) NOT NULL DEFAULT 'none' COMMENT 'none/late/early/missing/absent',
  leave_hours DECIMAL(6,2) NOT NULL DEFAULT 0.00,
  overtime_hours DECIMAL(6,2) NOT NULL DEFAULT 0.00,
  recalc_at DATETIME DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_emp_date (employee_id, stat_date),
  KEY idx_date (stat_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='考勤日报';

CREATE TABLE IF NOT EXISTS att_recalc_task (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  stat_date DATE NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/failed',
  attempts INT NOT NULL DEFAULT 0,
  last_error VARCHAR(500) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_emp_date (employee_id, stat_date),
  KEY idx_status_id (status, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='日报异步重算任务';

CREATE TABLE IF NOT EXISTS att_domain_event (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  event_type VARCHAR(32) NOT NULL,
  employee_id BIGINT UNSIGNED NOT NULL,
  ref_id BIGINT UNSIGNED NOT NULL COMMENT '业务单据 ID',
  payload JSON DEFAULT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/failed',
  attempts INT NOT NULL DEFAULT 0,
  last_error VARCHAR(500) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_type_ref (event_type, ref_id),
  KEY idx_status_id (status, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='领域事件表';

CREATE TABLE IF NOT EXISTS att_monthly (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  stat_month CHAR(7) NOT NULL COMMENT 'YYYY-MM',
  work_days DECIMAL(6,2) NOT NULL DEFAULT 0.00,
  actual_days DECIMAL(6,2) NOT NULL DEFAULT 0.00,
  late_times INT NOT NULL DEFAULT 0,
  early_times INT NOT NULL DEFAULT 0,
  absent_days DECIMAL(6,2) NOT NULL DEFAULT 0.00,
  leave_hours DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  overtime_hours DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  compoff_hours DECIMAL(8,2) NOT NULL DEFAULT 0.00,
  remark VARCHAR(500) DEFAULT NULL,
  recalc_at DATETIME DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_emp_month (employee_id, stat_month),
  KEY idx_month (stat_month)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='考勤月报';

-- ============================================================
-- 5. 请假模块
-- ============================================================
CREATE TABLE IF NOT EXISTS lv_type (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  code VARCHAR(32) NOT NULL,
  name VARCHAR(64) NOT NULL,
  paid TINYINT NOT NULL DEFAULT 0 COMMENT '是否带薪',
  need_balance TINYINT NOT NULL DEFAULT 1 COMMENT '是否扣余额',
  unit VARCHAR(16) NOT NULL DEFAULT 'hour' COMMENT 'hour/day',
  max_hours DECIMAL(8,2) DEFAULT NULL COMMENT '单次上限',
  color VARCHAR(16) DEFAULT '#67c23a',
  status TINYINT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='假期类型';

CREATE TABLE IF NOT EXISTS lv_grant (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  type_id BIGINT UNSIGNED NOT NULL,
  source VARCHAR(16) NOT NULL DEFAULT 'annual' COMMENT 'annual新授/carryover顺延/compoff加班折算',
  source_year SMALLINT UNSIGNED NOT NULL COMMENT '来源年度',
  granted_hours DECIMAL(8,2) NOT NULL COMMENT '本批授予时长，写入后不修改',
  valid_from DATE NOT NULL COMMENT '有效期起',
  valid_to DATE NOT NULL COMMENT '有效期止（含）',
  status VARCHAR(16) NOT NULL DEFAULT 'active' COMMENT 'active/expired，过期由查询过滤不物理删除',
  remark VARCHAR(200) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_emp_type_valid (employee_id, type_id, valid_to),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='假期额度授予批次';

CREATE TABLE IF NOT EXISTS lv_request (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  request_no VARCHAR(20) DEFAULT NULL COMMENT '业务编号 LO + yyMMdd + - + 5 位序号，如 LO261210-00001',
  employee_id BIGINT UNSIGNED NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'draft/pending/approved/rejected/cancelled',
  approver_id BIGINT UNSIGNED DEFAULT NULL,
  approved_at DATETIME DEFAULT NULL,
  approve_comment VARCHAR(500) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_request_no (request_no),
  KEY idx_emp (employee_id),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='请假审批容器（混提：一个申请含多个假别的 lv_request_day）';

CREATE TABLE IF NOT EXISTS lv_request_day (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  request_id BIGINT UNSIGNED NOT NULL COMMENT '所属请假申请',
  employee_id BIGINT UNSIGNED NOT NULL,
  type_id BIGINT UNSIGNED NOT NULL,
  leave_date DATE NOT NULL COMMENT '请假日期，重放主排序键',
  start_time DATETIME DEFAULT NULL COMMENT '请假起止时间（展示用，按 leave_date + hours 计算）',
  end_time DATETIME DEFAULT NULL COMMENT '请假起止时间（展示用）',
  hours DECIMAL(6,2) NOT NULL COMMENT '当天时长',
  period VARCHAR(16) NOT NULL DEFAULT 'full' COMMENT 'full/morning/afternoon/custom',
  reason VARCHAR(500) DEFAULT NULL,
  attachment_ids VARCHAR(512) DEFAULT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'active' COMMENT 'active/deleted，单天删除只改此状态',
  approved_at DATETIME DEFAULT NULL COMMENT '审批通过时打标，删除后保留用于审计',
  deleted_at DATETIME DEFAULT NULL,
  deleted_by BIGINT UNSIGNED DEFAULT NULL,
  delete_reason VARCHAR(200) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_request_date_type (request_id, leave_date, type_id),
  KEY idx_replay (employee_id, type_id, leave_date, status, request_id, id),
  KEY idx_request (request_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='请假按天假单（业务实体，额度重放的唯一来源）';

-- ============================================================
-- 6. 加班模块
-- ============================================================
CREATE TABLE IF NOT EXISTS ot_request (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  request_no VARCHAR(20) DEFAULT NULL COMMENT '业务编号 OT + yyMMdd + - + 5 位序号，如 OT261210-00001',
  employee_id BIGINT UNSIGNED NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'draft/pending/approved/rejected/cancelled',
  approver_id BIGINT UNSIGNED DEFAULT NULL,
  approved_at DATETIME DEFAULT NULL,
  approve_comment VARCHAR(500) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_request_no (request_no),
  KEY idx_emp (employee_id),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='加班审批容器（混提：一个提交含多天的 ot_request_day）';

CREATE TABLE IF NOT EXISTS ot_request_day (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  request_id BIGINT UNSIGNED NOT NULL COMMENT '所属加班申请',
  employee_id BIGINT UNSIGNED NOT NULL,
  work_date DATE NOT NULL COMMENT '加班日期，日历判定与重算键',
  start_time DATETIME NOT NULL,
  end_time DATETIME NOT NULL,
  hours DECIMAL(6,2) NOT NULL COMMENT '申请时长',
  ot_type VARCHAR(16) NOT NULL COMMENT 'workday/weekend/holiday/makeup_work，由工作日历判定',
  compensation VARCHAR(16) NOT NULL DEFAULT 'compoff' COMMENT 'pay/compoff',
  actual_hours DECIMAL(6,2) DEFAULT NULL COMMENT '审批认定工时',
  comp_hours DECIMAL(6,2) DEFAULT NULL COMMENT '审批认定调休工时',
  work_content VARCHAR(500) DEFAULT NULL COMMENT '加班工作内容',
  attachment_ids TEXT DEFAULT NULL COMMENT '附件 ID 列表（JSON 数组）',
  reason VARCHAR(500) DEFAULT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'active' COMMENT 'active/deleted，单天删除只改此状态',
  approved_at DATETIME DEFAULT NULL COMMENT '审批通过时打标，删除后保留用于审计',
  deleted_at DATETIME DEFAULT NULL,
  deleted_by BIGINT UNSIGNED DEFAULT NULL,
  delete_reason VARCHAR(200) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_emp_date (employee_id, work_date),
  KEY idx_request (request_id),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='加班按天实体（业务实体，日报与调休折算的来源）';

-- 调休入账走领域事件，由请假域写 lv_grant 授予批次。

-- ============================================================
-- 7. 通用支撑
-- ============================================================
CREATE TABLE IF NOT EXISTS wf_approval (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  biz_type VARCHAR(32) NOT NULL COMMENT 'leave/overtime/punch_correct/shift_swap',
  biz_id BIGINT UNSIGNED NOT NULL,
  node INT NOT NULL DEFAULT 1,
  approver_id BIGINT UNSIGNED NOT NULL,
  action VARCHAR(16) NOT NULL COMMENT 'approve/reject',
  comment VARCHAR(500) DEFAULT NULL,
  acted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_biz (biz_type, biz_id),
  KEY idx_approver (approver_id, acted_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='审批记录';

CREATE TABLE IF NOT EXISTS sys_notice (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  title VARCHAR(128) NOT NULL,
  content VARCHAR(1000) DEFAULT NULL,
  is_read TINYINT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_user_read (user_id, is_read)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='站内通知';

CREATE TABLE IF NOT EXISTS sys_audit_log (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED DEFAULT NULL,
  module VARCHAR(32) NOT NULL,
  action VARCHAR(64) NOT NULL,
  target_id BIGINT UNSIGNED DEFAULT NULL,
  detail TEXT DEFAULT NULL,
  ip VARCHAR(64) DEFAULT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_module_time (module, created_at),
  KEY idx_user_time (user_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='审计日志';

-- ============================================================
-- 8. 初始化基础数据
-- ============================================================
INSERT IGNORE INTO sys_role (id, code, name, data_scope, description) VALUES
  (1, 'employee', '员工', 'self', '查看本人考勤、发起申请'),
  (2, 'manager',  '主管', 'dept', '审批本部门申请'),
  (3, 'hr',       'HR',   'all',  '排班、异常处理、报表'),
  (4, 'admin',    '管理员', 'all', '全部权限');

INSERT IGNORE INTO att_shift (id, name, start_time, end_time, cross_day, break_minutes, work_minutes, flexible_minutes, late_tolerance_minutes, early_tolerance_minutes, color) VALUES
  (1, '行政班', '09:00:00', '18:00:00', 0, 60, 480, 5, 0, 0, '#409eff'),
  (2, '早班',   '08:00:00', '17:00:00', 0, 60, 480, 5, 0, 0, '#67c23a'),
  (3, '晚班',   '14:00:00', '23:00:00', 0, 60, 480, 5, 0, 0, '#e6a23c');

INSERT IGNORE INTO lv_type (id, code, name, paid, need_balance, unit, max_hours, color) VALUES
  (1, 'annual',   '年假', 1, 1, 'hour', 40.00, '#409eff'),
  (2, 'personal', '事假', 0, 0, 'hour', NULL,  '#e6a23c'),
  (3, 'sick',     '病假', 1, 0, 'hour', NULL,  '#f56c6c'),
  (4, 'compoff',  '调休', 1, 1, 'hour', NULL,  '#67c23a');

INSERT IGNORE INTO sys_permission (id, code, name, module) VALUES
  (1, 'schedule:write',   '排班维护', 'schedule'),
  (2, 'schedule:approve', '调班审批', 'schedule'),
  (3, 'punch:write',      '考勤重算', 'punch'),
  (4, 'punch:approve',    '补卡审批', 'punch'),
  (5, 'leave:approve',    '请假审批', 'leave'),
  (6, 'overtime:approve', '加班审批', 'overtime'),
  (7, 'schedule:calendar','工作日历维护', 'schedule'),
  (8, 'schedule:template', '排班模板维护', 'schedule');

INSERT IGNORE INTO sys_role_permission (role_id, permission_id) VALUES
  (3, 1), (3, 2), (3, 3), (3, 4), (3, 5), (3, 6), (3, 7), (3, 8),
  (4, 1), (4, 2), (4, 3), (4, 4), (4, 5), (4, 6), (4, 7), (4, 8);

INSERT IGNORE INTO schedule_template (id, name, cycle_days, status) VALUES
  (1, '行政班周模板', 7, 1);

INSERT IGNORE INTO schedule_template_item (id, template_id, day_index, shift_id, is_rest) VALUES
  (1, 1, 1, 1, 0), (2, 1, 2, 1, 0), (3, 1, 3, 1, 0), (4, 1, 4, 1, 0),
  (5, 1, 5, 1, 0), (6, 1, 6, NULL, 1), (7, 1, 7, NULL, 1);
