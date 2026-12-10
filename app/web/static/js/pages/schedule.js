/* 排班管理：月历视图、批量生成、排班调整与调班审批。 */
(function () {
  'use strict';

  const state = { month: App.month(), page: 1, swapPage: 1, shifts: [], employees: [], groups: [], templates: [], names: {} };

  function monthEnd(m) {
    const parts = m.split('-').map(Number);
    const d = new Date(parts[0], parts[1], 0);
    return m + '-' + String(d.getDate()).padStart(2, '0');
  }
  function shiftName(id) {
    const s = state.shifts.find(function (x) { return x.id === id; });
    return s ? s.name : ('班次 #' + id);
  }
  function employeeName(id) { return state.names[id] || ('员工 #' + id); }
  function employeeParam() {
    const select = document.getElementById('filterEmployee');
    return select && select.value ? { employee_id: select.value } : {};
  }
  function inMonth(iso, m) { return iso && iso.slice(0, 7) === m; }
  function hhmm(value) { return value ? String(value).slice(11, 16) : ''; }
  function periodText(day) {
    const start = hhmm(day.start_time), end = hhmm(day.end_time);
    return start && end ? (start + '-' + end) : '';
  }
  function eventChip(day, cssClass, name, hours) {
    const period = periodText(day);
    const label = name + ' ' + App.hours(hours) + 'h' + (period ? ' ' + period : '');
    return '<span class="cal-chip ' + cssClass + '" title="' + App.escapeHtml(label) + '">' + App.escapeHtml(label) + '</span>';
  }

  function renderCalendar(schedules, leaves, ots) {
    const parts = state.month.split('-').map(Number);
    const first = new Date(parts[0], parts[1] - 1, 1);
    const offset = (first.getDay() + 6) % 7;
    const start = new Date(parts[0], parts[1] - 1, 1 - offset);
    const byDate = {};
    schedules.items.forEach(function (row) {
      (byDate[row.date] = byDate[row.date] || []).push(row);
    });
    const leaveByDate = {}, otByDate = {};
    leaves.items.forEach(function (row) {
      (row.days || []).forEach(function (day) {
        if (day.status === 'deleted') return;
        const date = day.leave_date;
        if (date && inMonth(date, state.month)) (leaveByDate[date] = leaveByDate[date] || []).push(day);
      });
    });
    ots.items.forEach(function (row) {
      (row.days || []).forEach(function (day) {
        if (day.status === 'deleted') return;
        const date = day.work_date;
        if (date && inMonth(date, state.month)) (otByDate[date] = otByDate[date] || []).push(day);
      });
    });

    const names = ['一', '二', '三', '四', '五', '六', '日'];
    let html = names.map(function (n) { return '<div class="wd">周' + n + '</div>'; }).join('');
    for (let i = 0; i < 42; i++) {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      const iso = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
      const out = d.getMonth() + 1 !== parts[1];
      let chips = '';
      (byDate[iso] || []).forEach(function (row) {
        const shift = state.shifts.find(function (s) { return s.id === row.shift_id; }) || {};
        const label = document.getElementById('filterEmployee').value ? shiftName(row.shift_id) : employeeName(row.employee_id) + ' · ' + shiftName(row.shift_id);
        const time = shift.start_time && shift.end_time ? (' ' + shift.start_time.slice(0, 5) + '-' + shift.end_time.slice(0, 5)) : '';
        chips += '<span class="cal-chip" title="' + App.escapeHtml(label + time) + '" style="background:' + (shift.color || '#eff6ff') + '22">' + App.escapeHtml(label + time) + '</span>';
      });
      (leaveByDate[iso] || []).forEach(function (day) {
        chips += eventChip(day, 'leave', '请假', day.hours);
      });
      (otByDate[iso] || []).forEach(function (day) {
        chips += eventChip(day, 'ot', '加班', day.hours);
      });
      if (!chips && (d.getDay() === 0 || d.getDay() === 6)) chips = '<span class="cal-chip rest">周末</span>';
      html += '<div class="cal-cell' + (out ? ' out' : '') + (iso === App.today() ? ' today' : '') + '">' +
        '<div class="cal-day"><span>' + d.getDate() + '</span></div>' + chips + '</div>';
    }
    document.getElementById('calendar').innerHTML = html;
    document.getElementById('calendarTitle').textContent = state.month.replace('-', ' 年 ') + ' 月排班日历';
  }

  function renderRecords(data) {
    const rows = data.items || [];
    document.getElementById('recordCount').textContent = '共 ' + data.total + ' 条';
    document.getElementById('scheduleRows').innerHTML = rows.length
      ? rows.map(function (row) {
          const editable = App.can('schedule:write');
          return '<tr><td class="mono">' + row.date + '</td><td>' + App.escapeHtml(employeeName(row.employee_id)) + '</td><td>' + App.escapeHtml(shiftName(row.shift_id)) + '</td><td>' + App.badge(row.source) + '</td><td>' + App.badge(row.status) + '</td><td>' +
            (editable ? '<button class="btn btn-sm" data-schedule="' + row.id + '" data-shift="' + row.shift_id + '">调整班次</button>' : '<span class="faint">—</span>') + '</td></tr>';
        }).join('')
      : '<tr><td colspan="6" class="table-empty">该区间暂无排班，可点击「批量生成排班」</td></tr>';
    App.renderPager(document.getElementById('schedulePager'), data, function (page) { state.page = page; loadRecords(); });

    document.querySelectorAll('[data-schedule]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        App.dialog({
          title: '调整班次',
          content: '<label class="field"><span>班次</span><select id="editShift">' + state.shifts.map(function (s) {
            return '<option value="' + s.id + '"' + (s.id === Number(btn.dataset.shift) ? ' selected' : '') + '>' + App.escapeHtml(s.name) + ' ' + s.start_time + '-' + s.end_time + '</option>';
          }).join('') + '</select></label>',
          okText: '保存',
          onOk: async function (modal) {
            await App.put('/api/schedules/' + btn.dataset.schedule, { shift_id: Number(modal.querySelector('#editShift').value) });
            App.toast('排班已更新，日报已重算', 'ok');
            await loadAll();
          }
        });
      });
    });
  }

  function renderSwaps(data) {
    document.getElementById('swapRows').innerHTML = (data.items || []).length
      ? data.items.map(function (row) {
          const canApprove = App.can('schedule:approve');
          return '<tr><td class="mono">#' + row.id + '</td><td>' + App.escapeHtml(employeeName(row.applicant_id)) + '</td><td class="mono">' + row.date + '</td><td>' + App.escapeHtml(shiftName(row.to_shift_id)) + '</td><td>' + App.escapeHtml(row.reason || '-') + '</td><td>' + App.badge(row.status) + '</td><td>' +
            (row.status === 'pending' && canApprove
              ? '<button class="btn btn-sm btn-success" data-swap="' + row.id + '" data-action="approve">通过</button> <button class="btn btn-sm btn-danger" data-swap="' + row.id + '" data-action="reject">驳回</button>'
              : '<span class="faint">—</span>') + '</td></tr>';
        }).join('')
      : '<tr><td colspan="7" class="table-empty">暂无调班单</td></tr>';
    App.renderPager(document.getElementById('swapPager'), data, function (page) { state.swapPage = page; loadSwaps(); });
    document.querySelectorAll('[data-swap]').forEach(function (btn) {
      btn.addEventListener('click', async function () {
        if (btn.dataset.action === 'approve' || await App.confirm('确认驳回该调班申请？')) {
          await App.post('/api/shift-swaps/' + btn.dataset.swap + '/approve', { action: btn.dataset.action });
          App.toast('已处理', 'ok');
          await loadSwaps();
        }
      });
    });
  }

  async function loadRecords() {
    renderRecords(await App.get('/api/schedules', Object.assign({}, employeeParam(), {
      start: state.month + '-01', end: monthEnd(state.month), page: state.page, page_size: 20
    })));
  }
  async function loadSwaps() {
    const status = document.getElementById('swapStatus').value;
    renderSwaps(await App.get('/api/shift-swaps', Object.assign({}, employeeParam(), {
      status: status, page: state.swapPage, page_size: 20
    })));
  }
  async function loadAll() {
    document.getElementById('filterMonth').value = state.month;
    const params = Object.assign({}, employeeParam(), { start: state.month + '-01', end: monthEnd(state.month), page_size: 200 });
    const [schedules, leaves, ots] = await Promise.all([
      App.get('/api/schedules', params),
      App.get('/api/leave-requests', { status: 'approved', page_size: 200 }),
      App.get('/api/overtime-requests', { status: 'approved', page_size: 200 })
    ]);
    renderCalendar(schedules, leaves, ots);
    await Promise.all([loadRecords(), loadSwaps()]);
  }

  window.Page = {
    async init() {
      const [shifts, employees, groups, templates] = await Promise.all([
        App.get('/api/shifts'), App.get('/api/employees', { page_size: 200 }),
        App.get('/api/groups'), App.get('/api/templates')
      ]);
      state.shifts = shifts;
      state.employees = employees.items || [];
      state.groups = groups;
      state.templates = templates || [];
      employees.items.forEach(function (e) { state.names[e.id] = e.name; });
      const select = document.getElementById('filterEmployee');
      App.fillSelect(select, state.employees, 'id', 'name', '全部员工');
      select.value = App.me.employee_id && state.employees.some(function (e) { return e.id === App.me.employee_id; }) ? App.me.employee_id : '';
      document.getElementById('filterMonth').value = state.month;
      App.bindTabs(document.getElementById('scheduleTabs'));

      document.getElementById('prevMonth').addEventListener('click', function () { shiftMonth(-1); });
      document.getElementById('nextMonth').addEventListener('click', function () { shiftMonth(1); });
      document.getElementById('filterMonth').addEventListener('change', function (e) { state.month = e.target.value || App.month(); state.page = 1; loadAll(); });
      select.addEventListener('change', function () { state.page = 1; loadAll(); });
      document.getElementById('reloadBtn').addEventListener('click', loadAll);
      document.getElementById('swapStatus').addEventListener('change', function () { state.swapPage = 1; loadSwaps(); });
      document.getElementById('generateBtn').addEventListener('click', openGenerate);
      document.getElementById('swapBtn').addEventListener('click', openSwap);
      await loadAll();
    }
  };

  function shiftMonth(delta) {
    const parts = state.month.split('-').map(Number);
    const d = new Date(parts[0], parts[1] - 1 + delta, 1);
    state.month = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0');
    state.page = 1;
    loadAll();
  }

  function dateField(label, id, value) {
    return '<label class="field"><span>' + label + '</span><input type="date" id="' + id + '" value="' + value + '"></label>';
  }

  function openGenerate() {
    App.dialog({
      title: '批量生成排班',
      content: '<div class="form-grid">' +
        '<label class="field full"><span>生成方式</span><select id="genMode"><option value="group">按考勤组工作日历</option><option value="template">按排班模板套用</option></select></label>' +
        '<label class="field full"><span>考勤组</span><select id="genGroup">' + state.groups.map(function (g) { return '<option value="' + g.id + '">' + App.escapeHtml(g.name) + '</option>'; }).join('') + '</select></label>' +
        '<label class="field full" id="genShiftField"><span>默认班次</span><select id="genShift">' + state.shifts.map(function (s) { return '<option value="' + s.id + '">' + App.escapeHtml(s.name) + '</option>'; }).join('') + '</select></label>' +
        '<label class="field full hidden" id="genTemplateField"><span>排班模板</span><select id="genTemplate">' + state.templates.map(function (t) {
          return '<option value="' + t.id + '">' + App.escapeHtml(t.name) + '（' + t.cycle_days + ' 天周期）</option>';
        }).join('') + '</select></label>' +
        dateField('开始日期', 'genStart', state.month + '-01') +
        dateField('结束日期', 'genEnd', monthEnd(state.month)) +
        '</div><p class="small muted" style="margin:14px 0 0">按模板生成时，周期从开始日期起算；已存在的排班自动跳过。</p>',
      okText: '生成',
      onOpen: function (modal) {
        modal.querySelector('#genMode').addEventListener('change', function (e) {
          const byTemplate = e.target.value === 'template';
          modal.querySelector('#genShiftField').classList.toggle('hidden', byTemplate);
          modal.querySelector('#genTemplateField').classList.toggle('hidden', !byTemplate);
        });
      },
      onOk: async function (modal) {
        const byTemplate = modal.querySelector('#genMode').value === 'template';
        const payload = {
          group_id: Number(modal.querySelector('#genGroup').value),
          start: modal.querySelector('#genStart').value,
          end: modal.querySelector('#genEnd').value
        };
        if (byTemplate) payload.template_id = Number(modal.querySelector('#genTemplate').value);
        else payload.shift_id = Number(modal.querySelector('#genShift').value);
        const result = await App.post('/api/schedules/generate', payload);
        App.toast('已生成 ' + result.created + ' 条排班', 'ok');
        await loadAll();
      }
    });
  }

  function openSwap() {
    const employeeSelect = App.me.employee_id ? '' :
      '<label class="field full"><span>申请人</span><select id="swapEmployee">' + state.employees.map(function (e) { return '<option value="' + e.id + '">' + App.escapeHtml(e.name) + '</option>'; }).join('') + '</select></label>';
    App.dialog({
      title: '发起调班',
      content: '<div class="form-grid">' + employeeSelect +
        dateField('调班日期', 'swapDate', App.today()) +
        '<label class="field"><span>目标班次</span><select id="swapShift">' + state.shifts.map(function (s) { return '<option value="' + s.id + '">' + App.escapeHtml(s.name) + '</option>'; }).join('') + '</select></label>' +
        '<label class="field full"><span>事由</span><textarea id="swapReason" placeholder="请说明调班原因"></textarea></label></div>',
      okText: '提交',
      onOk: async function (modal) {
        const payload = {
          date: modal.querySelector('#swapDate').value,
          to_shift_id: Number(modal.querySelector('#swapShift').value),
          reason: modal.querySelector('#swapReason').value
        };
        const empSelect = modal.querySelector('#swapEmployee');
        if (empSelect) payload.employee_id = Number(empSelect.value);
        await App.post('/api/shift-swaps', payload);
        App.toast('调班申请已提交', 'ok');
        await loadSwaps();
      }
    });
  }
})();
