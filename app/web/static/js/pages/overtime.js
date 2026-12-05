/* 加班管理：申请、审批、调休入账查询。 */
(function () {
  'use strict';

  const state = { page: 1, approvalPage: 1, employees: [], items: [] };

  function asDateTime(value) {
    return value ? value.replace('T', ' ') + (value.length === 16 ? ':00' : '') : '';
  }
  function localNow() {
    const d = new Date();
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') + 'T' + d.toTimeString().slice(0, 5);
  }
  function employeeParam() {
    return App.me.employee_id ? { employee_id: App.me.employee_id } : {};
  }
  function employeeField() {
    if (App.me.employee_id) return '';
    return '<label class="field"><span>员工</span><select id="otEmployee">' +
      state.employees.map(function (e) { return '<option value="' + e.id + '">' + App.escapeHtml(e.name) + '</option>'; }).join('') + '</select></label>';
  }

  async function loadList() {
    const status = document.getElementById('otStatus').value;
    const data = await App.get('/api/overtime-requests', Object.assign({}, employeeParam(), {
      status: status, page: state.page, page_size: 20
    }));
    document.getElementById('otRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          return '<tr><td class="mono">#' + row.id + '</td><td class="mono">' + row.date + '</td><td class="mono">' + row.start_time.slice(11) + ' ~ ' + row.end_time.slice(11) + '</td><td class="mono">' + App.hours(row.hours) + ' h</td><td>' + App.badge(row.ot_type) + '</td><td>' + App.badge(row.compensation) + '</td><td>' + App.escapeHtml(row.reason || '-') + '</td><td>' + App.badge(row.status) + '</td></tr>';
        }).join('')
      : '<tr><td colspan="8" class="table-empty">暂无加班单</td></tr>';
    App.renderPager(document.getElementById('otPager'), data, function (page) { state.page = page; loadList(); });
  }

  async function loadCompoff() {
    const data = await App.get('/api/compoff', employeeParam());
    const total = (data || []).reduce(function (sum, r) { return sum + Number(r.total_hours || 0); }, 0);
    const used = (data || []).reduce(function (sum, r) { return sum + Number(r.used_hours || 0); }, 0);
    document.getElementById('statTotal').textContent = App.hours(total);
    document.getElementById('statAvailable').textContent = App.hours(total - used);
    document.getElementById('compoffRows').innerHTML = (data || []).length
      ? data.map(function (row) {
          return '<tr><td class="mono">' + row.year + '</td><td class="mono">' + App.hours(row.total_hours) + ' h</td><td class="mono">' + App.hours(row.used_hours) + ' h</td><td><strong>' + App.hours(Number(row.total_hours) - Number(row.used_hours)) + ' h</strong></td></tr>';
        }).join('')
      : '<tr><td colspan="4" class="table-empty">暂无调休余额</td></tr>';
  }

  async function loadApprovals() {
    const data = await App.get('/api/overtime-requests', { status: 'pending', page: state.approvalPage, page_size: 20 });
    state.items = data.items || [];
    document.getElementById('statPending').textContent = data.total;
    if (!App.can('overtime:approve')) {
      document.getElementById('approvalRows').innerHTML = '<tr><td colspan="7" class="table-empty">当前账号无加班审批权限</td></tr>';
      return;
    }
    document.getElementById('approvalRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          return '<tr><td class="mono">#' + row.id + '</td><td class="mono">' + row.date + '</td><td class="mono">' + App.hours(row.hours) + ' h</td><td>' + App.badge(row.ot_type) + '</td><td>' + App.badge(row.compensation) + '</td><td>' + App.escapeHtml(row.reason || '-') + '</td><td>' +
            '<button class="btn btn-sm btn-success" data-ot="' + row.id + '" data-action="approve">通过</button> ' +
            '<button class="btn btn-sm btn-danger" data-ot="' + row.id + '" data-action="reject">驳回</button></td></tr>';
        }).join('')
      : '<tr><td colspan="7" class="table-empty">暂无待审批加班单</td></tr>';
    App.renderPager(document.getElementById('approvalPager'), data, function (page) { state.approvalPage = page; loadApprovals(); });
    document.querySelectorAll('[data-ot]').forEach(function (btn) {
      btn.addEventListener('click', async function () {
        const approve = btn.dataset.action === 'approve';
        const row = state.items.find(function (item) { return item.id === Number(btn.dataset.ot); }) || {};
        const rate = { workday: 1, makeup_work: 1, weekend: 1.5, holiday: 2 }[row.ot_type] || 1;
        let actual = Number(row.hours || 0), comp = Number((Number(row.hours || 0) * rate).toFixed(2));
        let comment = '', workContent = row.work_content || '';

        const content = approve
          ? '<div class="form-grid">' +
              '<label class="field"><span>认定工时</span><input type="number" step="0.5" min="0" id="actualHours" value="' + actual + '"></label>' +
              '<label class="field"><span>折算调休工时</span><input type="number" step="0.5" min="0" id="compHours" value="' + comp + '"></label>' +
              '<label class="field full"><span>工作内容</span><textarea id="workContent" placeholder="可补充本次加班的工作内容">' + App.escapeHtml(row.work_content || '') + '</textarea></label>' +
              '<label class="field full"><span>审批意见</span><input id="approveComment" placeholder="选填"></label></div>' +
              '<p class="small muted" style="margin:12px 0 0">认定值将计入日报与月报；调休按认定值入账。</p>'
          : '<label class="field"><span>驳回意见</span><textarea id="rejectReason" placeholder="请填写驳回原因"></textarea></label>';

        const confirmed = await App.dialog({
          title: (approve ? '通过' : '驳回') + '加班单 #' + btn.dataset.ot,
          content: content,
          okText: approve ? '通过' : '驳回',
          onOpen: function (modal) {
            if (approve) {
              modal.querySelector('#actualHours').addEventListener('input', function (e) { actual = Number(e.target.value); });
              modal.querySelector('#compHours').addEventListener('input', function (e) { comp = Number(e.target.value); });
              modal.querySelector('#workContent').addEventListener('input', function (e) { workContent = e.target.value; });
              modal.querySelector('#approveComment').addEventListener('input', function (e) { comment = e.target.value; });
            } else {
              modal.querySelector('#rejectReason').addEventListener('input', function (e) { comment = e.target.value; });
            }
          }
        });
        if (!confirmed) return;
        const payload = { action: btn.dataset.action, comment: comment };
        if (approve) {
          payload.actual_hours = actual;
          payload.comp_hours = comp;
          payload.work_content = workContent;
        }
        await App.post('/api/overtime-requests/' + btn.dataset.ot + '/approve', payload);
        App.toast('已处理', 'ok');
        await loadAll();
      });
    });
  }

  async function loadMonthHours() {
    const data = await App.get('/api/overtime-requests', Object.assign({}, employeeParam(), { status: 'approved', page_size: 200 }));
    const total = (data.items || []).filter(function (r) { return r.date.slice(0, 7) === App.month(); })
      .reduce(function (sum, r) { return sum + Number(r.hours || 0); }, 0);
    document.getElementById('statMonth').textContent = App.hours(total);
  }

  async function loadAll() {
    await Promise.all([loadList(), loadCompoff(), loadApprovals(), loadMonthHours()]);
  }

  window.Page = {
    async init() {
      const employees = await App.get('/api/employees', { page_size: 200 });
      state.employees = employees.items || [];
      App.bindTabs(document.getElementById('overtimeTabs'));
      document.getElementById('otStatus').addEventListener('change', function () { state.page = 1; loadList(); });
      document.getElementById('applyBtn').addEventListener('click', function () {
        App.dialog({
          title: '发起加班',
          content: '<div class="form-grid">' + employeeField() +
            '<label class="field"><span>加班日期</span><input type="date" id="otDate" value="' + App.today() + '"></label>' +
            '<label class="field"><span>补偿方式</span><select id="otComp"><option value="compoff">调休</option><option value="pay">计薪</option></select></label>' +
            '<div class="field full"><span>加班类型</span><div class="small muted">由工作日历按加班日期自动判定（工作日 / 周末 / 法定节假日 / 调休上班）</div></div>' +
            '<label class="field"><span>开始时间</span><input type="datetime-local" id="otStart" value="' + localNow() + '"></label>' +
            '<label class="field"><span>结束时间</span><input type="datetime-local" id="otEnd"></label>' +
            '<label class="field full"><span>事由</span><textarea id="otReason" placeholder="请说明加班事由"></textarea></label></div>',
          okText: '提交',
          onOk: async function (modal) {
            const payload = {
              start_time: asDateTime(modal.querySelector('#otStart').value),
              end_time: asDateTime(modal.querySelector('#otEnd').value),
              compensation: modal.querySelector('#otComp').value,
              work_content: modal.querySelector('#otReason').value,
              reason: modal.querySelector('#otReason').value
            };
            const empSelect = modal.querySelector('#otEmployee');
            if (empSelect) payload.employee_id = Number(empSelect.value);
            await App.post('/api/overtime-requests', payload);
            App.toast('加班申请已提交', 'ok');
            await loadAll();
          }
        });
      });
      await loadAll();
    }
  };
})();
