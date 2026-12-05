/* 工作台：聚合个人当日排班、打卡、待办审批与近期日报。 */
(function () {
  'use strict';

  const TODAY = App.today();
  const emp = App.me.employee_id ? { employee_id: App.me.employee_id } : {};

  function sevenDaysAgo() {
    const d = new Date();
    d.setDate(d.getDate() - 6);
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }

  function nameOf(map, id) { return map[id] || ('员工 #' + id); }

  // dialog 关闭时节点会被移除，使用 onOpen 捕获表单值
  async function handle(kind, id) {
    let action = 'approve', comment = '';
    const confirmed = await App.dialog({
      title: '处理单据 #' + id,
      content: '<div class="stack">' +
        '<label class="field"><span>处理结果</span><select id="dAction"><option value="approve">通过</option><option value="reject">驳回</option></select></label>' +
        '<label class="field"><span>审批意见</span><textarea id="dComment" placeholder="选填"></textarea></label></div>',
      okText: '提交',
      onOpen: function (modal) {
        modal.querySelector('#dAction').addEventListener('change', function (e) { action = e.target.value; });
        modal.querySelector('#dComment').addEventListener('input', function (e) { comment = e.target.value; });
      }
    });
    if (!confirmed) return;
    const paths = {
      leave: '/api/leave-requests/', overtime: '/api/overtime-requests/',
      correction: '/api/punch-corrections/', swap: '/api/shift-swaps/'
    };
    await App.post(paths[kind] + id + '/approve', { action: action, comment: comment });
    App.toast('已提交审批结果', 'ok');
    await Page.init();
  }

  window.Page = {
    async init() {
      const [punches, schedules, daily, monthly, compoffs, leaves, ots, corrections, swaps, shifts, employees] = await Promise.all([
        App.get('/api/punches', Object.assign({}, emp, { start: TODAY + ' 00:00:00', end: TODAY + ' 23:59:59', page_size: 100 })),
        App.get('/api/schedules', Object.assign({}, emp, { start: TODAY, end: TODAY, page_size: 20 })),
        App.get('/api/daily', Object.assign({}, emp, { start: sevenDaysAgo(), end: TODAY, page_size: 7 })),
        App.get('/api/monthly', Object.assign({}, emp, { month: App.month(), page_size: 200 })),
        App.get('/api/compoff', emp),
        App.get('/api/leave-requests', { status: 'pending', page_size: 50 }),
        App.get('/api/overtime-requests', { status: 'pending', page_size: 50 }),
        App.get('/api/punch-corrections', { status: 'pending', page_size: 50 }),
        App.get('/api/shift-swaps', { status: 'pending', page_size: 50 }),
        App.get('/api/shifts'),
        App.get('/api/employees', { page_size: 200 })
      ]);

      const names = {}, shiftMap = {};
      (employees.items || []).forEach(function (e) { names[e.id] = e.name; });
      (shifts || []).forEach(function (s) { shiftMap[s.id] = s; });

      document.getElementById('greeting').textContent =
        (App.me.real_name || App.me.username) + '，今天是 ' + TODAY + '，按时打卡，记录每一份努力';
      document.getElementById('todayDate').textContent = TODAY;

      const todayPunches = punches.items || [];
      const first = todayPunches[todayPunches.length - 1];
      const last = todayPunches[0];
      document.getElementById('statPunch').textContent = todayPunches.length + ' 次';
      document.getElementById('statPunchFoot').textContent =
        todayPunches.length ? ('上班 ' + (first ? first.punch_time.slice(11, 16) : '-') + ' · 下班 ' + (last ? last.punch_time.slice(11, 16) : '-')) : '暂无打卡记录';

      const actual = (monthly.items || []).reduce(function (sum, row) { return sum + Number(row.actual_days || 0); }, 0);
      document.getElementById('statDays').textContent = App.hours(actual);

      const todos = []
        .concat((leaves.items || []).map(function (r) { return { kind: 'leave', id: r.id, text: nameOf(names, r.employee_id) + ' · ' + App.hours(r.duration_hours) + 'h 请假' }; }))
        .concat((ots.items || []).map(function (r) { return { kind: 'overtime', id: r.id, text: nameOf(names, r.employee_id) + ' · ' + App.hours(r.hours) + 'h 加班' }; }))
        .concat((corrections.items || []).map(function (r) { return { kind: 'correction', id: r.id, text: nameOf(names, r.employee_id) + ' · ' + r.punch_type + ' 补卡' }; }))
        .concat((swaps.items || []).map(function (r) { return { kind: 'swap', id: r.id, text: nameOf(names, r.applicant_id) + ' · ' + r.date + ' 调班' }; }));
      document.getElementById('statTodo').textContent = todos.length;
      document.getElementById('todoBadge').textContent = todos.length + ' 项';

      const labels = { leave: '请假', overtime: '加班', correction: '补卡', swap: '调班' };
      const canApprove = { leave: App.can('leave:approve'), overtime: App.can('overtime:approve'), correction: App.can('punch:approve'), swap: App.can('schedule:approve') };
      document.getElementById('todoList').innerHTML = todos.length
        ? todos.slice(0, 6).map(function (item) {
            return '<tr><td><span class="badge blue">' + labels[item.kind] + '</span></td><td>' + App.escapeHtml(item.text) + '</td><td>' +
              (canApprove[item.kind] ? '<button class="btn btn-sm btn-primary" data-kind="' + item.kind + '" data-id="' + item.id + '">处理</button>' : '<a class="btn btn-sm" href="/' + (item.kind === 'leave' ? 'leave' : item.kind === 'overtime' ? 'overtime' : item.kind === 'swap' ? 'schedule' : 'punch') + '">查看</a>') +
              '</td></tr>';
          }).join('')
        : '<tr><td colspan="3" class="table-empty">暂无待办审批</td></tr>';

      const available = (compoffs || []).reduce(function (sum, row) { return sum + Number(row.total_hours || 0) - Number(row.used_hours || 0); }, 0);
      document.getElementById('statCompoff').textContent = App.hours(available);

      const todayRows = schedules.items || [];
      document.getElementById('todaySchedules').innerHTML = todayRows.length
        ? todayRows.slice(0, 8).map(function (row) {
            const shift = shiftMap[row.shift_id] || {};
            return '<tr><td>' + App.escapeHtml(nameOf(names, row.employee_id)) + '</td><td>' + App.escapeHtml(shift.name || ('班次 #' + row.shift_id)) + '</td><td class="mono">' + App.escapeHtml(shift.start_time || '-') + ' - ' + App.escapeHtml(shift.end_time || '-') + '</td><td>' + App.badge(row.status) + '</td></tr>';
          }).join('')
        : '<tr><td colspan="4" class="table-empty">今日暂无排班</td></tr>';

      document.getElementById('recentDaily').innerHTML = (daily.items || []).length
        ? (daily.items || []).map(function (row) {
            const absent = { none: '正常', absent: '旷工', early_leave: '早退', late: '迟到' }[row.absent_type] || row.absent_type;
            return '<tr><td class="mono">' + row.date + '</td><td class="mono">' + (row.first_punch ? row.first_punch.slice(11, 16) : '-') + '</td><td class="mono">' + (row.last_punch ? row.last_punch.slice(11, 16) : '-') + '</td><td class="mono">' + row.late_minutes + ' 分</td><td class="mono">' + row.early_minutes + ' 分</td><td class="mono">' + App.minutes(row.work_minutes) + ' h</td><td>' + App.escapeHtml(absent) + '</td></tr>';
          }).join('')
        : '<tr><td colspan="7" class="table-empty">近 7 日暂无日报数据</td></tr>';

      document.querySelectorAll('#todoList [data-kind]').forEach(function (btn) {
        btn.addEventListener('click', function () { handle(btn.dataset.kind, btn.dataset.id); });
      });
    }
  };
})();
