/* 考勤报表：月报、日报明细、重算与导出。 */
(function () {
  'use strict';

  const state = { month: App.month(), page: 1, dailyPage: 1, names: {} };

  function employeeParam() {
    const select = document.getElementById('filterEmployee');
    return select && select.value ? { employee_id: select.value } : {};
  }
  function monthEnd(m) {
    const parts = m.split('-').map(Number);
    const d = new Date(parts[0], parts[1], 0);
    return m + '-' + String(d.getDate()).padStart(2, '0');
  }

  async function loadMonthly() {
    const data = await App.get('/api/monthly', Object.assign({}, employeeParam(), {
      month: state.month, page: state.page, page_size: 20
    }));
    document.getElementById('monthlyRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          return '<tr><td class="mono">' + row.employee_id + '</td><td class="mono">' + row.month + '</td><td class="mono">' + App.hours(row.work_days) + '</td><td class="mono">' + App.hours(row.actual_days) + '</td><td class="mono">' + row.late_times + '</td><td class="mono">' + row.early_times + '</td><td class="mono">' + App.hours(row.absent_days) + '</td><td class="mono">' + App.hours(row.leave_hours) + '</td><td class="mono">' + App.hours(row.overtime_hours) + '</td><td class="mono">' + App.hours(row.compoff_hours) + '</td></tr>';
        }).join('')
      : '<tr><td colspan="10" class="table-empty">该月份暂无月报数据，可在「重算考勤」后生成</td></tr>';
    App.renderPager(document.getElementById('monthlyPager'), data, function (page) { state.page = page; loadMonthly(); });

    const all = await App.get('/api/monthly', Object.assign({}, employeeParam(), { month: state.month, page_size: 200 }));
    const sum = function (key) { return (all.items || []).reduce(function (s, r) { return s + Number(r[key] || 0); }, 0); };
    document.getElementById('statWorkDays').textContent = App.hours(sum('work_days'));
    document.getElementById('statActualDays').textContent = App.hours(sum('actual_days'));
    document.getElementById('statAbnormal').textContent = sum('late_times') + ' / ' + sum('early_times');
    document.getElementById('statHours').textContent = App.hours(sum('leave_hours')) + ' / ' + App.hours(sum('overtime_hours'));
  }

  async function loadDaily() {
    const start = state.month + '-01', end = monthEnd(state.month);
    document.getElementById('dailyRange').textContent = start + ' 至 ' + end;
    const data = await App.get('/api/daily', Object.assign({}, employeeParam(), {
      start: start, end: end, page: state.dailyPage, page_size: 20
    }));
    document.getElementById('dailyRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          const absent = { none: '正常', absent: '旷工', early_leave: '早退', late: '迟到' }[row.absent_type] || row.absent_type;
          return '<tr><td class="mono">' + row.date + '</td><td class="mono">' + row.employee_id + '</td><td class="mono">' + (row.first_punch ? row.first_punch.slice(11) : '-') + '</td><td class="mono">' + (row.last_punch ? row.last_punch.slice(11) : '-') + '</td><td class="mono">' + row.late_minutes + '</td><td class="mono">' + row.early_minutes + '</td><td class="mono">' + App.minutes(row.work_minutes) + '</td><td class="mono">' + App.hours(row.leave_hours) + '</td><td class="mono">' + App.hours(row.overtime_hours) + '</td><td>' + App.escapeHtml(absent) + '</td></tr>';
        }).join('')
      : '<tr><td colspan="10" class="table-empty">该区间暂无日报数据</td></tr>';
    App.renderPager(document.getElementById('dailyPager'), data, function (page) { state.dailyPage = page; loadDaily(); });
  }

  async function loadAll() {
    document.getElementById('filterMonth').value = state.month;
    document.getElementById('exportBtn').href = '/api/reports/export?month=' + state.month;
    document.getElementById('reportHint').textContent = '数据范围：' + ({ self: '本人', dept: '本部门', all: '全公司' }[App.me.data_scope] || '本人');
    await Promise.all([loadMonthly(), loadDaily()]);
  }

  window.Page = {
    async init() {
      const employees = await App.get('/api/employees', { page_size: 200 });
      (employees.items || []).forEach(function (e) { state.names[e.id] = e.name; });
      const select = document.getElementById('filterEmployee');
      App.fillSelect(select, employees.items || [], 'id', 'name', '全部员工');
      select.value = App.me.employee_id && (employees.items || []).some(function (e) { return e.id === App.me.employee_id; }) ? App.me.employee_id : '';
      App.bindTabs(document.getElementById('reportTabs'));

      document.getElementById('filterMonth').addEventListener('change', function (e) {
        state.month = e.target.value || App.month();
        state.page = 1;
        state.dailyPage = 1;
        loadAll();
      });
      select.addEventListener('change', function () { state.page = 1; state.dailyPage = 1; loadAll(); });
      document.getElementById('searchBtn').addEventListener('click', function () { state.page = 1; state.dailyPage = 1; loadAll(); });
      document.getElementById('recalcBtn').addEventListener('click', function () {
        if (!App.can('punch:write')) {
          App.toast('当前账号无考勤重算权限', 'err');
          return;
        }
        App.dialog({
          title: '重算考勤',
          content: '<div class="form-grid">' +
            '<label class="field full"><span>重算方式</span><select id="recalcMode"><option value="month">按月份（日报 + 月报）</option><option value="range">按日期区间（仅日报）</option></select></label>' +
            '<label class="field"><span>月份</span><input type="month" id="recalcMonth" value="' + state.month + '"></label>' +
            '<label class="field"><span>开始日期</span><input type="date" id="recalcStart" value="' + state.month + '-01"></label>' +
            '<label class="field"><span>结束日期</span><input type="date" id="recalcEnd" value="' + monthEnd(state.month) + '"></label></div>' +
            '<p class="small muted" style="margin:14px 0 0">重算会覆盖所选范围内的日报与月报，请确认原始数据已修正。</p>',
          okText: '开始重算',
          onOk: async function (modal) {
            const mode = modal.querySelector('#recalcMode').value;
            const payload = mode === 'month'
              ? { month: modal.querySelector('#recalcMonth').value }
              : { start: modal.querySelector('#recalcStart').value, end: modal.querySelector('#recalcEnd').value };
            const emp = document.getElementById('filterEmployee').value;
            if (emp) payload.employee_id = Number(emp);
            await App.post('/api/daily/recalc', payload);
            App.toast('重算完成', 'ok');
            await loadAll();
          }
        });
      });
      await loadAll();
    }
  };
})();
