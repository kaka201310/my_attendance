/* 请假管理：申请、余额查询、撤销与审批处理。 */
(function () {
  'use strict';

  const state = { page: 1, approvalPage: 1, types: [], names: {}, employees: [], detailHtml: {} };

  function asDateTime(value) {
    return value ? value.replace('T', ' ') + (value.length === 16 ? ':00' : '') : '';
  }
  function localNow() {
    const d = new Date();
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') + 'T' + d.toTimeString().slice(0, 5);
  }
  function typeName(id) {
    const t = state.types.find(function (x) { return x.id === id; });
    return t ? t.name : ('假别 #' + id);
  }
  function typeNames(ids) {
    return (ids || []).map(typeName).join('、') || '-';
  }
  function employeeName(id) { return state.names[id] || ('员工 #' + id); }
  function yyyymmdd(value) { return value ? String(value).slice(0, 10).replace(/-/g, '') : ''; }
  function requestLink(row, label) {
    return '<a class="link-btn" href="/leave-requests/' + row.id + '">' +
      App.escapeHtml(label) + '</a>';
  }
  function subject(row) {
    const date = yyyymmdd(row.start_date) || yyyymmdd(row.created_at);
    return employeeName(row.employee_id) + '在' + (date || '未知日期') + '的请假申请';
  }
  function requestId(row) { return row.request_no || ('#' + row.id); }
  function timePart(value) { return value ? String(value).slice(11, 16) : '-'; }
  function dayRange(day) {
    if (day.start_time && day.end_time) {
      return timePart(day.start_time) + ' ~ ' + timePart(day.end_time);
    }
    const period = { full: '全天', morning: '上午', afternoon: '下午', am: '上午', pm: '下午' }[day.period] || '自定义';
    return period + ' · ' + App.hours(day.hours) + ' h';
  }
  function detailHtml(row) {
    const days = row.days || [];
    const rows = days.length
      ? days.map(function (d) {
          return '<tr><td class="mono">' + App.escapeHtml(d.leave_date) + '</td>' +
            '<td>' + App.escapeHtml(typeName(d.type_id)) + '</td>' +
            '<td class="mono">' + App.escapeHtml(dayRange(d)) + '</td>' +
            '<td>' + App.escapeHtml(d.reason || '-') + '</td></tr>';
        }).join('')
      : '<tr><td class="empty" colspan="4">无按天明细</td></tr>';
    state.detailHtml[row.id] = '<h4>' + App.escapeHtml(requestId(row)) + ' · ' +
      App.escapeHtml(subject(row)) + '</h4>' +
      '<table><thead><tr><th>请假日期</th><th>假类</th><th>起止时间</th><th>事由</th></tr></thead>' +
      '<tbody>' + rows + '</tbody></table>';
    const activeDays = days.filter(function (d) { return d.status !== 'deleted'; });
    const types = [];
    activeDays.forEach(function (d) {
      const name = typeName(d.type_id);
      if (types.indexOf(name) < 0) types.push(name);
    });
    const label = (types.length ? types.join('、') : '-') +
      '，' + activeDays.length + '天，总计' + App.hours(row.duration_hours) + '小时';
    return '<a class="link-btn" href="/leave-requests/' + row.id + '" data-detail="' + row.id + '">' +
      App.escapeHtml(label) + '</a>';
  }
  function bindDetails() {
    document.querySelectorAll('[data-detail]').forEach(function (el) {
      App.bindHoverCard(el, state.detailHtml[el.dataset.detail] || '');
    });
  }
  function employeeParam() {
    const id = App.me.employee_id;
    return id ? { employee_id: id } : {};
  }
  function employeeField() {
    if (App.me.employee_id) return '';
    return '<label class="field"><span>员工</span><select id="leaveEmployee">' +
      state.employees.map(function (e) { return '<option value="' + e.id + '">' + App.escapeHtml(e.name) + '</option>'; }).join('') + '</select></label>';
  }

  async function loadList() {
    const status = document.getElementById('leaveStatus').value;
    const data = await App.get('/api/leave-requests', Object.assign({}, employeeParam(), {
      status: status, page: state.page, page_size: 20
    }));
    document.getElementById('leaveRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          const canCancel = row.status === 'pending' && App.me.employee_id === row.employee_id;
          return '<tr><td class="mono">' + App.escapeHtml(requestId(row)) + '</td><td>' + requestLink(row, subject(row)) + '</td><td>' + detailHtml(row) + '</td><td>' + App.badge(row.status) +
            (canCancel ? ' <button class="btn btn-sm btn-danger" data-cancel="' + row.id + '">撤销</button>' : '') + '</td></tr>';
        }).join('')
      : '<tr><td colspan="4" class="table-empty">暂无请假单</td></tr>';
    bindDetails();
    App.renderPager(document.getElementById('leavePager'), data, function (page) { state.page = page; loadList(); });
    document.querySelectorAll('[data-cancel]').forEach(function (btn) {
      btn.addEventListener('click', async function () {
        if (await App.confirm('确认撤销该请假申请？撤销后将释放冻结额度。')) {
          await App.post('/api/leave-requests/' + btn.dataset.cancel + '/cancel', {});
          App.toast('已撤销', 'ok');
          await loadAll();
        }
      });
    });
  }

  async function loadBalances() {
    const [balances, compoffs] = await Promise.all([
      App.get('/api/leave-balances', employeeParam()),
      App.get('/api/compoff', employeeParam())
    ]);
    const annual = (balances || []).filter(function (r) { return r.type_name === '年假'; })
      .reduce(function (sum, r) { return sum + Number(r.remaining_hours || 0); }, 0);
    const compoff = (compoffs || []).reduce(function (sum, r) { return sum + Number(r.total_hours || 0) - Number(r.used_hours || 0); }, 0);
    document.getElementById('statAnnual').textContent = App.hours(annual);
    document.getElementById('statCompoff').textContent = App.hours(compoff);
    document.getElementById('balanceRows').innerHTML = (balances || []).length
      ? balances.map(function (row) {
          return '<tr><td class="mono">' + row.year + '</td><td>' + App.escapeHtml(row.type_name) + '</td><td class="mono">' + App.hours(row.total_hours) + '</td><td class="mono">' + App.hours(row.used_hours) + '</td><td class="mono">' + App.hours(row.frozen_hours) + '</td><td><strong>' + App.hours(row.remaining_hours) + '</strong> h</td></tr>';
        }).join('')
      : '<tr><td colspan="6" class="table-empty">暂无余额记录，可在请假申请后自动生成</td></tr>';
  }

  async function loadApprovals() {
    const data = await App.get('/api/leave-requests', { status: 'pending', page: state.approvalPage, page_size: 20 });
    document.getElementById('statPending').textContent = data.total;
    if (!App.can('leave:approve')) {
      document.getElementById('approvalRows').innerHTML = '<tr><td colspan="6" class="table-empty">当前账号无请假审批权限</td></tr>';
      return;
    }
    document.getElementById('approvalRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          return '<tr><td class="mono">' + App.escapeHtml(requestId(row)) + '</td><td>' + requestLink(row, subject(row)) + '</td><td>' + detailHtml(row) + '</td><td class="mono">' + App.hours(row.duration_hours) + ' h</td><td>' + App.badge(row.status) + '</td><td>' +
            '<button class="btn btn-sm btn-success" data-leave="' + row.id + '" data-action="approve">通过</button> ' +
            '<button class="btn btn-sm btn-danger" data-leave="' + row.id + '" data-action="reject">驳回</button></td></tr>';
        }).join('')
      : '<tr><td colspan="6" class="table-empty">暂无待审批请假单</td></tr>';
    bindDetails();
    App.renderPager(document.getElementById('approvalPager'), data, function (page) { state.approvalPage = page; loadApprovals(); });
    document.querySelectorAll('[data-leave]').forEach(function (btn) {
      btn.addEventListener('click', async function () {
        let comment = '';
        if (btn.dataset.action === 'reject') {
          const confirmed = await App.dialog({
            title: '驳回请假申请',
            content: '<label class="field"><span>驳回意见</span><textarea id="rejectReason" placeholder="请填写驳回原因"></textarea></label>',
            okText: '驳回',
            onOpen: function (modal) {
              modal.querySelector('#rejectReason').addEventListener('input', function (e) { comment = e.target.value; });
            }
          });
          if (!confirmed) return;
        }
        await App.post('/api/leave-requests/' + btn.dataset.leave + '/approve', { action: btn.dataset.action, comment: comment });
        App.toast('已处理', 'ok');
        await loadAll();
      });
    });
  }

  async function loadMonthHours() {
    const data = await App.get('/api/leave-requests', Object.assign({}, employeeParam(), { status: 'approved', page_size: 200 }));
    const total = (data.items || []).filter(function (r) { return (r.start_date || '').slice(0, 7) === App.month(); })
      .reduce(function (sum, r) { return sum + Number(r.duration_hours || 0); }, 0);
    document.getElementById('statMonth').textContent = App.hours(total);
  }

  async function loadAll() {
    await Promise.all([loadList(), loadBalances(), loadApprovals(), loadMonthHours()]);
  }

  window.Page = {
    async init() {
      const [types, employees] = await Promise.all([
        App.get('/api/leave-types'), App.get('/api/employees', { page_size: 200 })
      ]);
      state.types = types;
      state.employees = employees.items || [];
      state.employees.forEach(function (e) { state.names[e.id] = e.name; });
      App.bindTabs(document.getElementById('leaveTabs'));
      document.getElementById('leaveStatus').addEventListener('change', function () { state.page = 1; loadList(); });
      document.getElementById('applyBtn').addEventListener('click', function () {
        App.dialog({
          title: '发起请假',
          content: '<div class="form-grid">' + employeeField() +
            '<label class="field"><span>假别</span><select id="leaveType">' + state.types.map(function (t) {
              return '<option value="' + t.id + '">' + App.escapeHtml(t.name) + (t.need_balance ? '（扣额度）' : '') + '</option>';
            }).join('') + '</select></label>' +
            '<label class="field"><span>开始时间</span><input type="datetime-local" id="leaveStart" value="' + localNow() + '"></label>' +
            '<label class="field"><span>结束时间</span><input type="datetime-local" id="leaveEnd"></label>' +
            '<label class="field full"><span>事由</span><textarea id="leaveReason" placeholder="请说明请假原因"></textarea></label></div>',
          okText: '提交',
          onOk: async function (modal) {
            const payload = {
              type_id: Number(modal.querySelector('#leaveType').value),
              start_time: asDateTime(modal.querySelector('#leaveStart').value),
              end_time: asDateTime(modal.querySelector('#leaveEnd').value),
              reason: modal.querySelector('#leaveReason').value
            };
            const empSelect = modal.querySelector('#leaveEmployee');
            if (empSelect) payload.employee_id = Number(empSelect.value);
            await App.post('/api/leave-requests', payload);
            App.toast('请假申请已提交', 'ok');
            await loadAll();
          }
        });
      });
      await loadAll();
    }
  };
})();
