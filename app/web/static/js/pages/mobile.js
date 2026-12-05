/* 移动端 H5 打卡：定位采集 + 一键上下班打卡。 */
(function () {
  'use strict';

  let position = null;

  function pad(n) { return String(n).padStart(2, '0'); }

  function tick() {
    const d = new Date();
    document.getElementById('clock').textContent = pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
    const week = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()];
    document.getElementById('today').textContent =
      d.getFullYear() + ' 年 ' + (d.getMonth() + 1) + ' 月 ' + d.getDate() + ' 日 · 星期' + week;
  }

  function localNow() {
    const d = new Date();
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' +
      pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
  }

  function locate() {
    const hint = document.getElementById('locationHint');
    if (!navigator.geolocation) {
      hint.textContent = '设备不支持定位，将以人工方式打卡';
      return;
    }
    navigator.geolocation.getCurrentPosition(function (pos) {
      position = { latitude: pos.coords.latitude, longitude: pos.coords.longitude };
      hint.textContent = '已获取位置 · ' + Number(pos.coords.latitude).toFixed(5) + ', ' + Number(pos.coords.longitude).toFixed(5);
    }, function () {
      hint.textContent = '未获取定位权限，将以人工方式打卡';
    }, { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 });
  }

  async function loadToday() {
    const data = await App.get('/api/punches', Object.assign(
      App.me.employee_id ? { employee_id: App.me.employee_id } : {},
      { start: App.today() + ' 00:00:00', end: App.today() + ' 23:59:59', page_size: 50 }
    ));
    const items = data.items || [];
    document.getElementById('punchCount').textContent = items.length + ' 次';
    const btn = document.getElementById('punchBtn');
    const last = items[0];
    const next = last && last.punch_type === 'in' ? 'out' : 'in';
    btn.textContent = next === 'in' ? '上班打卡' : '下班打卡';
    btn.classList.toggle('out', next === 'out');
    document.getElementById('todayPunches').innerHTML = items.length
      ? items.map(function (row) {
          return '<div class="pm-row"><span>' + (row.punch_type === 'in' ? '上班' : '下班') + ' · ' + row.punch_time.slice(11, 16) + '</span>' + App.badge(row.status) + '</div>';
        }).join('')
      : '<div class="muted small center">暂无记录</div>';
  }

  async function punch() {
    const btn = document.getElementById('punchBtn');
    btn.disabled = true;
    const payload = {
      punch_time: localNow(),
      punch_type: btn.classList.contains('out') ? 'out' : 'in',
      method: position ? 'gps' : 'manual'
    };
    if (position) Object.assign(payload, position);
    try {
      const result = await App.post('/api/punches', payload);
      App.toast(result.status === 'valid' ? '打卡成功' : '打卡已记录，但位置校验未通过', result.status === 'valid' ? 'ok' : 'err');
      await loadToday();
    } catch (err) {
      App.toast(err.message, 'err');
    } finally {
      btn.disabled = false;
    }
  }

  tick();
  setInterval(tick, 1000);
  locate();
  document.getElementById('punchBtn').addEventListener('click', punch);
  loadToday().catch(function (err) { App.toast(err.message, 'err'); });
})();
