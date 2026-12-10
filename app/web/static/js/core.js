/* 前端公共层：请求封装、提示、弹窗、格式化。页面脚本只需实现 window.Page.init。 */
(function (global) {
  'use strict';

  function query(params) {
    const usp = new URLSearchParams();
    Object.entries(params || {}).forEach(function (entry) {
      const key = entry[0], value = entry[1];
      if (value !== undefined && value !== null && value !== '') usp.set(key, value);
    });
    const str = usp.toString();
    return str ? '?' + str : '';
  }

  async function request(method, url, payload) {
    const options = { method: method, credentials: 'same-origin', headers: {} };
    if (payload !== undefined) {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(payload);
    }
    let res;
    try {
      res = await fetch(url, options);
    } catch (err) {
      throw new Error('网络连接失败，请检查服务是否已启动');
    }
    if (res.status === 401) {
      global.location.href = '/login?next=' + encodeURIComponent(global.location.pathname);
      throw new Error('登录已过期');
    }
    let body;
    try {
      body = await res.json();
    } catch (err) {
      throw new Error('服务返回格式异常（HTTP ' + res.status + '）');
    }
    if (!res.ok || body.code !== 0) throw new Error(body.message || '请求失败');
    return body.data;
  }

  function toast(message, type) {
    const root = document.getElementById('toast-root');
    if (!root) return;
    const node = document.createElement('div');
    node.className = 'toast' + (type ? ' ' + type : '');
    node.textContent = message;
    root.appendChild(node);
    setTimeout(function () { node.remove(); }, 3200);
  }

  function escapeHtml(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function dialog(config) {
    return new Promise(function (resolve) {
      const root = document.getElementById('modal-root');
      const mask = document.createElement('div');
      mask.className = 'modal-mask';
      mask.innerHTML =
        '<div class="modal" role="dialog" aria-modal="true">' +
          '<div class="modal-head"><h3>' + escapeHtml(config.title || '提示') + '</h3>' +
          '<button class="icon-btn" data-close aria-label="关闭">✕</button></div>' +
          '<div class="modal-body">' + (config.content || '') + '</div>' +
          '<div class="modal-foot">' +
            '<button class="btn" data-close>' + escapeHtml(config.cancelText || '取消') + '</button>' +
            '<button class="btn btn-primary" data-ok>' + escapeHtml(config.okText || '确定') + '</button>' +
          '</div>' +
        '</div>';
      root.appendChild(mask);
      const modal = mask.querySelector('.modal');
      if (config.width) modal.style.width = config.width;

      function close(value) {
        mask.remove();
        resolve(value);
      }
      mask.querySelectorAll('[data-close]').forEach(function (btn) {
        btn.addEventListener('click', function () { close(false); });
      });
      mask.addEventListener('click', function (e) { if (e.target === mask) close(false); });
      mask.querySelector('[data-ok]').addEventListener('click', async function (e) {
        const btn = e.currentTarget;
        btn.disabled = true;
        try {
          const result = config.onOk ? await config.onOk(modal) : true;
          if (result !== false) close(result === undefined ? true : result);
        } catch (err) {
          toast(err.message, 'err');
        } finally {
          btn.disabled = false;
        }
      });
      if (config.onOpen) config.onOpen(modal);
      const first = modal.querySelector('input, select, textarea');
      if (first) first.focus();
    });
  }

  function confirm(message, title) {
    return dialog({
      title: title || '请确认',
      content: '<p style="margin:0;line-height:1.8">' + escapeHtml(message) + '</p>',
      okText: '确认', cancelText: '取消'
    });
  }

  const STATUS = {
    pending: ['amber', '待审批'], approved: ['green', '已通过'],
    rejected: ['red', '已驳回'], cancelled: ['', '已撤销'], draft: ['', '草稿'],
    valid: ['green', '有效'], invalid: ['red', '无效'],
    normal: ['blue', '正常'], off: ['', '休息'],
    none: ['', '正常'], absent: ['red', '旷工'],
    early_leave: ['amber', '早退'], late: ['amber', '迟到'],
    generate: ['blue', '自动生成'], manual: ['', '手动'],
    swap: ['cyan', '调班'], correction: ['cyan', '补卡'],
    workday: ['blue', '工作日'], weekend: ['cyan', '周末'], holiday: ['amber', '法定节假日'],
    makeup_work: ['green', '调休上班'],
    compoff: ['green', '调休'], pay: ['blue', '计薪']
  };

  function badge(status) {
    const item = STATUS[status] || ['', status || '-'];
    return '<span class="badge ' + item[0] + '">' + escapeHtml(item[1]) + '</span>';
  }

  function pad(n) { return String(n).padStart(2, '0'); }
  function today() {
    const d = new Date();
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  }
  function month() { return today().slice(0, 7); }
  function nowText() { return new Date().toTimeString().slice(0, 8); }

  function hours(value) {
    const number = Number(value || 0);
    return Number.isInteger(number) ? String(number) : number.toFixed(2).replace(/0$/, '');
  }
  function minutes(value) { return (Number(value || 0) / 60).toFixed(1); }

  function fillSelect(select, items, valueKey, labelKey, placeholder) {
    if (!select) return;
    const previous = select.value;
    let html = placeholder ? '<option value="">' + escapeHtml(placeholder) + '</option>' : '';
    (items || []).forEach(function (item) {
      html += '<option value="' + escapeHtml(item[valueKey]) + '">' + escapeHtml(item[labelKey]) + '</option>';
    });
    select.innerHTML = html;
    if (previous) select.value = previous;
  }

  function renderPager(container, meta, onGo) {
    if (!container) return;
    const page = meta.page || 1, size = meta.page_size || 20, total = meta.total || 0;
    const pages = Math.max(1, Math.ceil(total / size));
    container.innerHTML =
      '<span>共 ' + total + ' 条 · 第 ' + page + ' / ' + pages + ' 页</span>' +
      '<button class="btn btn-sm" data-prev ' + (page <= 1 ? 'disabled' : '') + '>上一页</button>' +
      '<button class="btn btn-sm" data-next ' + (page >= pages ? 'disabled' : '') + '>下一页</button>';
    const prev = container.querySelector('[data-prev]');
    const next = container.querySelector('[data-next]');
    if (prev) prev.addEventListener('click', function () { if (page > 1) onGo(page - 1); });
    if (next) next.addEventListener('click', function () { if (page < pages) onGo(page + 1); });
  }

  let hoverCardEl = null;
  function ensureHoverCard() {
    if (!hoverCardEl) {
      hoverCardEl = document.createElement('div');
      hoverCardEl.className = 'hover-card';
      hoverCardEl.style.display = 'none';
      document.body.appendChild(hoverCardEl);
    }
    return hoverCardEl;
  }
  function hideHoverCard() {
    if (hoverCardEl) hoverCardEl.style.display = 'none';
  }
  function bindHoverCard(el, html) {
    el.addEventListener('mouseenter', function () {
      const card = ensureHoverCard();
      card.innerHTML = html;
      card.style.display = 'block';
      const anchor = el.getBoundingClientRect();
      const width = card.offsetWidth, height = card.offsetHeight;
      let left = anchor.left;
      let top = anchor.bottom + 6;
      if (left + width > window.innerWidth - 12) left = Math.max(12, window.innerWidth - width - 12);
      if (top + height > window.innerHeight - 12) top = Math.max(12, anchor.top - height - 6);
      card.style.left = left + 'px';
      card.style.top = top + 'px';
    });
    el.addEventListener('mouseleave', hideHoverCard);
  }

  function bindTabs(root) {
    root.querySelectorAll('.tab').forEach(function (tab) {
      tab.addEventListener('click', function () {
        root.querySelectorAll('.tab').forEach(function (t) { t.classList.remove('active'); });
        root.querySelectorAll('.pane').forEach(function (p) { p.classList.remove('active'); });
        tab.classList.add('active');
        const pane = root.querySelector('#' + tab.dataset.target);
        if (pane) pane.classList.add('active');
      });
    });
  }

  global.App = {
    get: function (url, params) { return request('GET', url + query(params)); },
    post: function (url, payload) { return request('POST', url, payload === undefined ? {} : payload); },
    put: function (url, payload) { return request('PUT', url, payload); },
    toast: toast,
    dialog: dialog,
    confirm: confirm,
    badge: badge,
    escapeHtml: escapeHtml,
    query: query,
    fillSelect: fillSelect,
    renderPager: renderPager,
    bindTabs: bindTabs,
    bindHoverCard: bindHoverCard,
    hideHoverCard: hideHoverCard,
    can: function (code) {
      return App.me.data_scope === 'all' || (App.me.permissions || []).indexOf(code) >= 0;
    },
    employeeParam: function (select) {
      return select && select.value ? { employee_id: select.value } : {};
    },
    today: today,
    month: month,
    nowText: nowText,
    hours: hours,
    minutes: minutes,
    me: global.APP_ME || {}
  };

  document.addEventListener('DOMContentLoaded', function () {
    const menuBtn = document.getElementById('menuBtn');
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('backdrop');
    if (menuBtn && sidebar && backdrop) {
      menuBtn.addEventListener('click', function () {
        sidebar.classList.toggle('open');
        backdrop.classList.toggle('show');
      });
      backdrop.addEventListener('click', function () {
        sidebar.classList.remove('open');
        backdrop.classList.remove('show');
      });
    }
    if (global.Page && typeof global.Page.init === 'function') {
      Promise.resolve(global.Page.init()).catch(function (err) { toast(err.message, 'err'); });
    }
  });
})(window);
