/* 申请详情：按天提交明细 + 审批进度时间线（请假 / 加班共用）。 */
(function () {
  'use strict';

  const kind = window.REQUEST_DETAIL.kind;
  const requestId = window.REQUEST_DETAIL.requestId;
  const isLeave = kind === 'leave';
  const state = { types: [], employees: [], names: {} };

  function typeName(id) {
    const t = state.types.find(function (x) { return x.id === id; });
    return t ? t.name : ('#' + id);
  }
  function typeNames(ids) {
    return (ids || []).map(typeName).join('、') || '-';
  }
  function employeeName(id) {
    return state.names[id] || ('员工 #' + id);
  }
  function fmtDate(value) {
    return value ? String(value).slice(0, 10) : '-';
  }
  function fmtDateTime(value) {
    return value ? String(value).replace('T', ' ') : '-';
  }
  function yyyymmdd(value) {
    return value ? String(value).slice(0, 10).replace(/-/g, '') : '';
  }

  function renderSummary(data) {
    const docNo = data.request_no || ('#' + data.id);
    document.getElementById('detailTitle').textContent = isLeave
      ? ('请假申请 ' + docNo) : ('加班申请 ' + docNo);
    document.getElementById('detailSub').textContent = isLeave
      ? '假单详情 · 提交信息与审批进度' : '加班单详情 · 提交信息与审批进度';
    document.getElementById('backBtn').href = isLeave ? '/leave' : '/overtime';
    document.getElementById('statEmployee').textContent = data.employee_name || employeeName(data.employee_id);
    document.getElementById('statEmployeeNo').textContent = '申请单 ' + docNo;
    document.getElementById('statCreated').textContent = fmtDateTime(data.created_at);
    document.getElementById('statStatus').innerHTML = App.badge(data.status);
    document.getElementById('statApprover').textContent = data.approver_name
      ? ('审批人：' + data.approver_name) : '尚未审批';
    document.getElementById('statHours').textContent = App.hours(
      isLeave ? data.duration_hours : data.hours
    );
  }

  function renderDetails(data) {
    const days = (data.days || []).filter(function (d) { return d.status !== 'deleted'; });
    if (isLeave) {
      document.getElementById('detailHead').innerHTML = '<tr><th>假别</th><th>请假日期</th><th>时段</th><th>时长</th><th>事由</th><th>单天状态</th></tr>';
      document.getElementById('detailRows').innerHTML = days.length
        ? days.map(function (d) {
            return '<tr><td>' + App.escapeHtml(typeName(d.type_id)) + '</td>' +
              '<td class="mono">' + fmtDate(d.leave_date) + '</td>' +
              '<td>' + App.escapeHtml(d.period === 'full' ? '全天' : (d.period === 'am' ? '上午' : (d.period === 'pm' ? '下午' : '自定义'))) + '</td>' +
              '<td class="mono">' + App.hours(d.hours) + ' h</td>' +
              '<td>' + App.escapeHtml(d.reason || '-') + '</td>' +
              '<td>' + (d.approved_at ? App.badge('approved') : App.badge(d.status)) + '</td></tr>';
          }).join('')
        : '<tr><td colspan="6" class="table-empty">无有效明细</td></tr>';
      document.getElementById('detailHint').textContent = '共 ' + days.length + ' 个请假明细 · ' +
        fmtDate(data.start_date) + ' 至 ' + fmtDate(data.end_date);
    } else {
      document.getElementById('detailHead').innerHTML = '<tr><th>加班日期</th><th>起止时间</th><th>时长</th><th>类型</th><th>补偿</th><th>认定 / 调休</th><th>工作内容</th></tr>';
      document.getElementById('detailRows').innerHTML = days.length
        ? days.map(function (d) {
            return '<tr><td class="mono">' + fmtDate(d.work_date) + '</td>' +
              '<td class="mono">' + fmtDateTime(d.start_time).slice(11) + ' ~ ' + fmtDateTime(d.end_time).slice(11) + '</td>' +
              '<td class="mono">' + App.hours(d.hours) + ' h</td>' +
              '<td>' + App.badge(d.ot_type) + '</td>' +
              '<td>' + App.badge(d.compensation) + '</td>' +
              '<td class="mono">' + (d.actual_hours != null ? (App.hours(d.actual_hours) + ' / ' + App.hours(d.comp_hours) + ' h') : '-') + '</td>' +
              '<td>' + App.escapeHtml(d.work_content || d.reason || '-') + '</td></tr>';
          }).join('')
        : '<tr><td colspan="7" class="table-empty">无有效明细</td></tr>';
      document.getElementById('detailHint').textContent = '共 ' + days.length + ' 个加班明细 · ' +
        days.map(function (d) { return fmtDate(d.work_date); }).join('、');
    }
  }

  function renderTimeline(data) {
    const items = [];
    items.push({
      cls: 'done', title: '提交申请',
      time: data.created_at,
      note: data.employee_name + ' 发起' + (isLeave ? '请假' : '加班') + '申请' +
        (isLeave ? '（' + App.hours(data.duration_hours) + ' h）' : '（' + App.hours(data.hours) + ' h）'),
    });
    (data.approvals || []).forEach(function (a) {
      const approved = a.action === 'approve';
      items.push({
        cls: approved ? 'ok' : 'bad',
        title: approved ? '审批通过' : '审批驳回',
        time: a.acted_at,
        note: (a.approver_name || ('审批人 #' + a.approver_id)) + (a.comment ? (' · ' + a.comment) : ''),
      });
    });
    if (data.status === 'cancelled') {
      items.push({ cls: 'bad', title: '申请撤销', time: data.approved_at,
        note: '申请已撤销，冻结额度已释放' });
    } else if (data.status === 'pending') {
      items.push({ cls: '', title: '等待审批', time: null, note: '当前处于待审批状态' });
    }

    document.getElementById('timeline').innerHTML = items.map(function (item) {
      return '<div class="tl-item ' + item.cls + '">' +
        '<span class="tl-dot"></span>' +
        '<div class="tl-title">' + App.escapeHtml(item.title) +
          (item.time ? '<span class="tl-time">' + App.escapeHtml(fmtDateTime(item.time)) + '</span>' : '') +
        '</div>' +
        (item.note ? '<div class="tl-note">' + App.escapeHtml(item.note) + '</div>' : '') +
        '</div>';
    }).join('');
  }

  async function load() {
    const api = isLeave
      ? '/api/leave-requests/' + requestId
      : '/api/overtime-requests/' + requestId;
    const data = await App.get(api);
    renderSummary(data);
    renderDetails(data);
    renderTimeline(data);
  }

  window.Page = {
    async init() {
      const jobs = [App.get('/api/employees', { page_size: 200 })];
      if (isLeave) jobs.push(App.get('/api/leave-types'));
      const results = await Promise.all(jobs);
      state.employees = results[0].items || [];
      state.employees.forEach(function (e) { state.names[e.id] = e.name; });
      if (isLeave) state.types = results[1] || [];
      await load();
    }
  };
})();
