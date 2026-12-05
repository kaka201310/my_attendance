/* 打卡管理：流水查询、代打卡、补卡申请与审批。 */
(function () {
  'use strict';

  const state = { page: 1, correctionPage: 1, approvalPage: 1, names: {}, employees: [] };

  function asDateTime(value) {
    if (!value) return '';
    return value.replace('T', ' ') + (value.length === 16 ? ':00' : '');
  }
  function localNow() {
    const d = new Date();
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') + 'T' + d.toTimeString().slice(0, 5);
  }
  function employeeName(id) { return state.names[id] || ('员工 #' + id); }
  function employeeParam() {
    const select = document.getElementById('filterEmployee');
    return select && select.value ? { employee_id: select.value } : {};
  }
  function employeeField() {
    if (App.me.employee_id) return '';
    return '<label class="field"><span>员工</span><select id="punchEmployee">' +
      state.employees.map(function (e) { return '<option value="' + e.id + '">' + App.escapeHtml(e.name) + '</option>'; }).join('') + '</select></label>';
  }
  function withEmployee(payload, modal) {
    const select = modal.querySelector('#punchEmployee');
    if (select) payload.employee_id = Number(select.value);
    return payload;
  }

  async function loadPunches() {
    const params = Object.assign({}, employeeParam(), {
      start: document.getElementById('filterStart').value + ' 00:00:00',
      end: document.getElementById('filterEnd').value + ' 23:59:59',
      page: state.page, page_size: 20
    });
    const data = await App.get('/api/punches', params);
    document.getElementById('statPunches').textContent = data.total;
    document.getElementById('statValid').textContent = (data.items || []).filter(function (r) { return r.status === 'valid'; }).length;
    document.getElementById('punchRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          return '<tr><td class="mono">' + row.punch_time + '</td><td>' + App.escapeHtml(employeeName(row.employee_id)) + '</td><td>' + App.badge(row.punch_type) + '</td><td>' + App.escapeHtml(row.method) + '</td><td>' + App.badge(row.source) + '</td><td>' + App.escapeHtml(row.location_name || '-') + '</td><td>' + App.badge(row.status) + '</td></tr>';
        }).join('')
      : '<tr><td colspan="7" class="table-empty">该区间暂无打卡记录</td></tr>';
    App.renderPager(document.getElementById('punchPager'), data, function (page) { state.page = page; loadPunches(); });
  }

  async function loadCorrections() {
    const data = await App.get('/api/punch-corrections', Object.assign({}, employeeParam(), {
      page: state.correctionPage, page_size: 20
    }));
    document.getElementById('statCorrections').textContent = data.total;
    document.getElementById('correctionRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          return '<tr><td class="mono">#' + row.id + '</td><td class="mono">' + row.date + '</td><td>' + App.badge(row.punch_type) + '</td><td class="mono">' + row.correct_time + '</td><td>' + App.escapeHtml(row.reason || '-') + '</td><td>' + App.badge(row.status) + '</td><td><span class="faint">—</span></td></tr>';
        }).join('')
      : '<tr><td colspan="7" class="table-empty">暂无补卡申请</td></tr>';
    App.renderPager(document.getElementById('correctionPager'), data, function (page) { state.correctionPage = page; loadCorrections(); });
  }

  async function loadApprovals() {
    const data = await App.get('/api/punch-corrections', { status: 'pending', page: state.approvalPage, page_size: 20 });
    document.getElementById('approvalRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          return '<tr><td class="mono">#' + row.id + '</td><td class="mono">' + row.date + '</td><td>' + App.badge(row.punch_type) + '</td><td class="mono">' + row.correct_time + '</td><td>' + App.escapeHtml(row.reason || '-') + '</td><td>' +
            '<button class="btn btn-sm btn-success" data-approve="' + row.id + '" data-action="approve">通过</button> ' +
            '<button class="btn btn-sm btn-danger" data-approve="' + row.id + '" data-action="reject">驳回</button></td></tr>';
        }).join('')
      : '<tr><td colspan="6" class="table-empty">暂无待审批补卡单</td></tr>';
    App.renderPager(document.getElementById('approvalPager'), data, function (page) { state.approvalPage = page; loadApprovals(); });
    document.querySelectorAll('[data-approve]').forEach(function (btn) {
      btn.addEventListener('click', async function () {
        if (btn.dataset.action === 'approve' || await App.confirm('确认驳回该补卡申请？')) {
          await App.post('/api/punch-corrections/' + btn.dataset.approve + '/approve', { action: btn.dataset.action });
          App.toast('已处理', 'ok');
          await Promise.all([loadCorrections(), loadApprovals(), loadPunches()]);
        }
      });
    });
  }

  async function loadYesterday() {
    const d = new Date();
    d.setDate(d.getDate() - 1);
    const yesterday = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
    const data = await App.get('/api/daily', Object.assign({}, employeeParam(), { start: yesterday, end: yesterday, page_size: 20 }));
    const total = (data.items || []).reduce(function (sum, row) { return sum + Number(row.work_minutes || 0); }, 0);
    document.getElementById('statHours').textContent = App.minutes(total);
  }

  async function loadAll() {
    await Promise.all([loadPunches(), loadCorrections(), loadYesterday()]);
    if (App.can('punch:approve')) await loadApprovals();
    else document.getElementById('approvalRows').innerHTML = '<tr><td colspan="6" class="table-empty">当前账号无补卡审批权限</td></tr>';
  }

  window.Page = {
    async init() {
      const employees = await App.get('/api/employees', { page_size: 200 });
      state.employees = employees.items || [];
      state.employees.forEach(function (e) { state.names[e.id] = e.name; });
      const select = document.getElementById('filterEmployee');
      App.fillSelect(select, state.employees, 'id', 'name', '全部员工');
      select.value = App.me.employee_id && state.employees.some(function (e) { return e.id === App.me.employee_id; }) ? App.me.employee_id : '';
      document.getElementById('filterStart').value = App.month() + '-01';
      document.getElementById('filterEnd').value = App.today();
      App.bindTabs(document.getElementById('punchTabs'));

      document.getElementById('searchBtn').addEventListener('click', function () { state.page = 1; loadAll(); });
      document.getElementById('resetBtn').addEventListener('click', function () {
        select.value = '';
        document.getElementById('filterStart').value = App.month() + '-01';
        document.getElementById('filterEnd').value = App.today();
        state.page = 1;
        loadAll();
      });
      document.getElementById('manualPunchBtn').addEventListener('click', function () {
        App.dialog({
          title: '代打卡',
          content: '<div class="form-grid">' + employeeField() +
            '<label class="field"><span>类型</span><select id="punchType"><option value="in">上班卡</option><option value="out">下班卡</option></select></label>' +
            '<label class="field full"><span>打卡时间</span><input type="datetime-local" id="punchTime" value="' + localNow() + '"></label></div>',
          okText: '提交',
          onOk: async function (modal) {
            const payload = withEmployee({
              punch_type: modal.querySelector('#punchType').value,
              punch_time: asDateTime(modal.querySelector('#punchTime').value),
              method: 'manual', location_name: '管理员代打卡'
            }, modal);
            await App.post('/api/punches', payload);
            App.toast('打卡已记录', 'ok');
            await loadAll();
          }
        });
      });
      document.getElementById('applyCorrectionBtn').addEventListener('click', function () {
        App.dialog({
          title: '申请补卡',
          content: '<div class="form-grid">' + employeeField() +
            '<label class="field"><span>日期</span><input type="date" id="correctDate" value="' + App.today() + '"></label>' +
            '<label class="field"><span>类型</span><select id="correctType"><option value="in">上班卡</option><option value="out">下班卡</option></select></label>' +
            '<label class="field full"><span>补卡时间</span><input type="datetime-local" id="correctTime" value="' + localNow() + '"></label>' +
            '<label class="field full"><span>事由</span><textarea id="correctReason" placeholder="请说明补卡原因"></textarea></label></div>',
          okText: '提交',
          onOk: async function (modal) {
            const payload = withEmployee({
              date: modal.querySelector('#correctDate').value,
              punch_type: modal.querySelector('#correctType').value,
              correct_time: asDateTime(modal.querySelector('#correctTime').value),
              reason: modal.querySelector('#correctReason').value
            }, modal);
            await App.post('/api/punch-corrections', payload);
            App.toast('补卡申请已提交', 'ok');
            await loadCorrections();
          }
        });
      });
      await loadAll();
    }
  };
})();
