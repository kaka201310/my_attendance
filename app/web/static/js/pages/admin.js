/* 组织与班次：部门、员工、考勤组、班次、工作日历与排班模板配置。 */
(function () {
  'use strict';

  const state = { page: 1, shifts: [], departments: [], groups: [], templates: [] };
  const DAY_TYPES = [
    ['workday', '工作日'], ['weekend', '周末'],
    ['holiday', '法定节假日'], ['makeup_work', '调休上班'],
  ];

  function statusBadge(value) {
    return Number(value) === 1 ? '<span class="badge green">启用</span>' : '<span class="badge">停用</span>';
  }
  function parentName(id) {
    const row = state.departments.find(function (d) { return d.id === id; });
    return row ? row.name : '—';
  }
  function groupWorkday(type) {
    return { mon_fri: '周一至周五', custom: '自定义', shift: '轮班制' }[type] || type;
  }
  function dayTypeName(type) {
    const item = DAY_TYPES.find(function (x) { return x[0] === type; });
    return item ? item[1] : type;
  }

  async function loadEmployees() {
    const keyword = document.getElementById('employeeKeyword').value.trim();
    const data = await App.get('/api/employees', { keyword: keyword, page: state.page, page_size: 20 });
    state.employees = data.items || [];
    document.getElementById('employeeRows').innerHTML = state.employees.length
      ? state.employees.map(function (row) {
          const dept = state.departments.find(function (d) { return d.id === row.department_id; });
          const group = state.groups.find(function (g) { return g.id === row.group_id; });
          return '<tr><td class="mono">' + App.escapeHtml(row.employee_no) + '</td><td>' + App.escapeHtml(row.name) + '</td><td>' + App.escapeHtml(dept ? dept.name : '—') + '</td><td>' + App.escapeHtml(group ? group.name : '—') + '</td><td class="mono">' + (row.hire_date || '-') + '</td><td>' + statusBadge(row.status) + '</td></tr>';
        }).join('')
      : '<tr><td colspan="6" class="table-empty">暂无员工数据</td></tr>';
    App.renderPager(document.getElementById('employeePager'), data, function (page) { state.page = page; loadEmployees(); });
  }

  function renderGroups() {
    const editable = App.can('schedule:write');
    document.getElementById('groupRows').innerHTML = state.groups.length
      ? state.groups.map(function (row) {
          return '<tr><td class="mono">' + row.id + '</td><td>' + App.escapeHtml(row.name) + '</td><td>' + App.escapeHtml(groupWorkday(row.workday_type)) + '</td><td>' + App.escapeHtml(row.punch_methods) + '</td><td class="mono">' + row.radius_meters + ' m</td><td>' +
            (editable ? '<button class="btn btn-sm" data-group-edit="' + row.id + '">配置规则</button>' : '<span class="faint">—</span>') + '</td></tr>';
        }).join('')
      : '<tr><td colspan="6" class="table-empty">暂无考勤组数据</td></tr>';
    document.querySelectorAll('[data-group-edit]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const group = state.groups.find(function (g) { return g.id === Number(btn.dataset.groupEdit); });
        App.dialog({
          title: '配置考勤组规则 · ' + group.name,
          content: '<div class="form-grid">' +
            '<label class="field"><span>弹性分钟</span><input type="number" id="gFlexible" min="0" value="' + group.flexible_minutes + '"></label>' +
            '<label class="field"><span>迟到容忍（分钟）</span><input type="number" id="gLate" min="0" value="' + group.late_tolerance_minutes + '"></label>' +
            '<label class="field"><span>早退容忍（分钟）</span><input type="number" id="gEarly" min="0" value="' + group.early_tolerance_minutes + '"></label>' +
            '<label class="field"><span>旷工阈值（分钟）</span><input type="number" id="gAbsent" min="0" value="' + (group.absent_threshold_minutes || 240) + '"></label>' +
            '<label class="field"><span>加班起算（分钟）</span><input type="number" id="gMinOt" min="0" value="' + group.min_overtime_minutes + '"></label>' +
            '<label class="field"><span>单日加班上限（小时）</span><input type="number" step="0.5" id="gMaxOt" value="' + group.max_overtime_hours_day + '"></label>' +
            '</div><p class="small muted" style="margin:12px 0 0">组级配置覆盖班次默认值；月度上限保留 36 小时用于合规提醒。</p>',
          okText: '保存',
          onOk: async function (modal) {
            await App.put('/api/groups/' + group.id, {
              flexible_minutes: Number(modal.querySelector('#gFlexible').value),
              late_tolerance_minutes: Number(modal.querySelector('#gLate').value),
              early_tolerance_minutes: Number(modal.querySelector('#gEarly').value),
              absent_threshold_minutes: Number(modal.querySelector('#gAbsent').value),
              min_overtime_minutes: Number(modal.querySelector('#gMinOt').value),
              max_overtime_hours_day: Number(modal.querySelector('#gMaxOt').value),
            });
            App.toast('规则已保存', 'ok');
            await loadGroups();
          }
        });
      });
    });
  }

  async function loadGroups() {
    state.groups = await App.get('/api/groups');
    renderGroups();
  }

  async function loadShifts() {
    state.shifts = await App.get('/api/shifts');
    const editable = App.can('schedule:write');
    document.getElementById('shiftRows').innerHTML = state.shifts.length
      ? state.shifts.map(function (row) {
          return '<tr><td class="mono">' + row.id + '</td><td>' + App.escapeHtml(row.name) + '</td><td class="mono">' + row.start_time + ' - ' + row.end_time + '</td><td class="mono">' + row.work_minutes + ' 分</td><td class="mono">' + row.break_minutes + ' 分</td><td class="mono">' + row.flexible_minutes + ' 分</td><td>' + (row.cross_day ? '是' : '否') + '</td><td>' +
            (editable ? '<button class="btn btn-sm" data-shift-edit="' + row.id + '">编辑</button>' : '<span class="faint">—</span>') + '</td></tr>';
        }).join('')
      : '<tr><td colspan="8" class="table-empty">暂无班次数据</td></tr>';
    document.querySelectorAll('[data-shift-edit]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const id = Number(btn.dataset.shiftEdit);
        openShiftDialog(state.shifts.find(function (s) { return s.id === id; }));
      });
    });
  }

  function shiftForm(row) {
    const shift = row || { name: '', start_time: '09:00', end_time: '18:00', break_minutes: 60, work_minutes: 480, flexible_minutes: 5, color: '#409eff' };
    return '<div class="form-grid">' +
      '<label class="field"><span>名称</span><input id="shiftName" value="' + App.escapeHtml(shift.name) + '"></label>' +
      '<label class="field"><span>颜色</span><input type="color" id="shiftColor" value="' + App.escapeHtml(shift.color || '#409eff') + '"></label>' +
      '<label class="field"><span>开始时间</span><input type="time" id="shiftStart" value="' + shift.start_time + '"></label>' +
      '<label class="field"><span>结束时间</span><input type="time" id="shiftEnd" value="' + shift.end_time + '"></label>' +
      '<label class="field"><span>休息（分钟）</span><input type="number" id="shiftBreak" min="0" value="' + shift.break_minutes + '"></label>' +
      '<label class="field"><span>计薪工时（分钟）</span><input type="number" id="shiftWork" min="0" value="' + shift.work_minutes + '"></label>' +
      '<label class="field"><span>弹性（分钟）</span><input type="number" id="shiftFlexible" min="0" value="' + shift.flexible_minutes + '"></label>' +
      '</div>';
  }

  function openShiftDialog(row) {
    App.dialog({
      title: row ? '编辑班次' : '新增班次',
      content: shiftForm(row),
      okText: '保存',
      onOk: async function (modal) {
        const payload = {
          name: modal.querySelector('#shiftName').value.trim(),
          start_time: modal.querySelector('#shiftStart').value,
          end_time: modal.querySelector('#shiftEnd').value,
          break_minutes: Number(modal.querySelector('#shiftBreak').value),
          work_minutes: Number(modal.querySelector('#shiftWork').value),
          flexible_minutes: Number(modal.querySelector('#shiftFlexible').value),
          color: modal.querySelector('#shiftColor').value,
        };
        if (!payload.name) throw new Error('请填写班次名称');
        if (row) await App.put('/api/shifts/' + row.id, payload);
        else await App.post('/api/shifts', payload);
        App.toast(row ? '班次已更新' : '班次已创建', 'ok');
        await loadShifts();
      }
    });
  }

  async function loadCalendar() {
    const month = document.getElementById('calendarMonth').value || App.month();
    const parts = month.split('-').map(Number);
    const lastDay = new Date(parts[0], parts[1], 0).getDate();
    const rows = await App.get('/api/calendar', {
      start: month + '-01', end: month + '-' + String(lastDay).padStart(2, '0'),
    });
    document.getElementById('calendarRows').innerHTML = rows.length
      ? rows.map(function (row) {
          return '<tr><td class="mono">' + row.date + '</td><td>' + App.badge(row.day_type) + '</td><td>' + App.escapeHtml(row.holiday_name || '-') + '</td><td>' + App.escapeHtml(row.remark || '-') + '</td></tr>';
        }).join('')
      : '<tr><td colspan="4" class="table-empty">该月日历未维护，可点击「批量维护」导入</td></tr>';
  }

  function openCalendarDialog() {
    const month = document.getElementById('calendarMonth').value || App.month();
    App.dialog({
      title: '批量维护工作日历 · ' + month,
      content: '<p class="small muted" style="margin:0 0 12px">按行填写：日期,类型,节日(可选)。类型：workday / weekend / holiday / makeup_work。</p>' +
        '<label class="field"><span>日历内容（每行一条）</span><textarea id="calendarText" style="min-height:180px" placeholder="' + month + '-01,holiday,元旦"></textarea></label>',
      okText: '保存',
      onOk: async function (modal) {
        const items = modal.querySelector('#calendarText').value.split('\n').map(function (line) {
          const parts = line.split(',').map(function (p) { return p.trim(); }).filter(Boolean);
          if (!parts.length) return null;
          return { date: parts[0], day_type: parts[1], holiday_name: parts[2] || null };
        }).filter(Boolean);
        if (!items.length) throw new Error('请至少填写一条日期');
        const result = await App.post('/api/calendar', { items: items });
        App.toast('已更新 ' + result.changed + ' 天', 'ok');
        await loadCalendar();
      }
    });
  }

  async function loadTemplates() {
    state.templates = await App.get('/api/templates');
    document.getElementById('templateRows').innerHTML = state.templates.length
      ? state.templates.map(function (row) {
          const summary = (row.items || []).map(function (item) {
            return item.is_rest ? '休' : ('D' + item.day_index);
          }).join(' ');
          return '<tr><td class="mono">' + row.id + '</td><td>' + App.escapeHtml(row.name) + '</td><td class="mono">' + row.cycle_days + ' 天</td><td class="small">' + App.escapeHtml(summary) + '</td><td>' +
            (App.can('schedule:template') ? '<button class="btn btn-sm" data-template-edit="' + row.id + '">编辑明细</button>' : '<span class="faint">—</span>') + '</td></tr>';
        }).join('')
      : '<tr><td colspan="5" class="table-empty">暂无排班模板</td></tr>';
    document.querySelectorAll('[data-template-edit]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const template = state.templates.find(function (t) { return t.id === Number(btn.dataset.templateEdit); });
        openTemplateDialog(template);
      });
    });
  }

  function openTemplateDialog(row) {
    const cycle = row ? row.cycle_days : 7;
    const items = row ? row.items || [] : [];
    const lines = [];
    for (let i = 1; i <= cycle; i++) {
      const item = items.find(function (x) { return x.day_index === i; });
      lines.push(i + ',' + (item && !item.is_rest ? item.shift_id : '休'));
    }
    App.dialog({
      title: row ? '编辑模板明细 · ' + row.name : '新增排班模板',
      content: '<div class="form-grid">' +
        (row ? '' : '<label class="field full"><span>模板名称</span><input id="templateName" placeholder="如 早中晚轮转"></label>') +
        '<label class="field full"><span>周期天数</span><select id="templateCycle"><option value="7"' + (cycle === 7 ? ' selected' : '') + '>7 天</option><option value="14"' + (cycle === 14 ? ' selected' : '') + '>14 天</option><option value="30"' + (cycle === 30 ? ' selected' : '') + '>30 天</option></select></label>' +
        '<label class="field full"><span>每日班次（每行：天序号,班次ID 或 休）</span><textarea id="templateItems" style="min-height:160px">' + lines.join('\n') + '</textarea></label></div>',
      okText: '保存',
      onOk: async function (modal) {
        const parsed = modal.querySelector('#templateItems').value.split('\n').map(function (line) {
          const parts = line.split(',').map(function (p) { return p.trim(); });
          if (parts.length < 2) return null;
          return { day_index: Number(parts[0]), shift_id: parts[1] === '休' ? null : Number(parts[1]), is_rest: parts[1] === '休' };
        }).filter(Boolean);
        if (row) {
          await App.put('/api/templates/' + row.id + '/items', { items: parsed });
        } else {
          const name = modal.querySelector('#templateName').value.trim();
          if (!name) throw new Error('请填写模板名称');
          await App.post('/api/templates', { name: name, cycle_days: Number(modal.querySelector('#templateCycle').value), items: parsed });
        }
        App.toast('模板已保存', 'ok');
        await loadTemplates();
      }
    });
  }

  window.Page = {
    async init() {
      const departments = await App.get('/api/departments');
      await loadGroups();
      state.departments = departments || [];
      document.getElementById('departmentRows').innerHTML = state.departments.length
        ? state.departments.map(function (row) {
            return '<tr><td class="mono">' + row.id + '</td><td>' + App.escapeHtml(row.name) + '</td><td>' + App.escapeHtml(parentName(row.parent_id)) + '</td><td class="mono">' + row.sort + '</td><td>' + statusBadge(row.status) + '</td></tr>';
          }).join('')
        : '<tr><td colspan="5" class="table-empty">暂无部门数据</td></tr>';

      if (!App.can('schedule:write')) document.getElementById('addShiftBtn').classList.add('hidden');
      App.bindTabs(document.getElementById('adminTabs'));
      document.getElementById('addShiftBtn').addEventListener('click', function () { openShiftDialog(null); });
      document.getElementById('employeeKeyword').addEventListener('keydown', function (e) {
        if (e.key === 'Enter') { state.page = 1; loadEmployees(); }
      });
      document.getElementById('calendarMonth').value = App.month();
      document.getElementById('calendarReload').addEventListener('click', loadCalendar);
      document.getElementById('calendarMonth').addEventListener('change', loadCalendar);
      document.getElementById('calendarEdit').addEventListener('click', openCalendarDialog);
      document.getElementById('addTemplateBtn').addEventListener('click', function () { openTemplateDialog(null); });
      await Promise.all([loadEmployees(), loadShifts(), loadCalendar(), loadTemplates()]);
    }
  };
})();
