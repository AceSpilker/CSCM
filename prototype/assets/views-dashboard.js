/* ============================================================
   视图：仪表盘（系统概览 + 运行状态）
   布局：主体四行网格（Hero / 指标卡 / 图表行 / 状态行）铺满主区，
         图表与列表只在各自卡片内部滚动，内容区不滚动
   ============================================================ */
window.P = window.P || {};
(function (P) {
  'use strict';
  var D = P.DATA, icon = P.icon, pill = P.pill, M = P.M, $ = P.$, $$ = P.$$;

  P.route('/dashboard', {
    title: '仪表盘',
    render: function (el) {
      var certs = D.certs, byLevel = {};
      certs.forEach(function (c) { var l = P.level(c); byLevel[l] = (byLevel[l] || 0) + 1; });
      var online = D.servers.filter(function (s) { return s.ssh === 'ONLINE'; }).length;
      var expiring = certs.filter(function (c) { var l = P.level(c); return l === 'REMIND' || l === 'WARN' || l === 'CRITICAL'; }).length;
      var failedTasks = D.tasks.filter(function (t) { return t.status === 'FAILED'; });
      var openAlerts = D.alerts.filter(function (a) { return a.status !== 'RESOLVED'; });
      var okTasks = D.taskBars.reduce(function (a, b) { return a + b[0]; }, 0), badTasks = D.taskBars.reduce(function (a, b) { return a + b[1]; }, 0);
      var taskRate = Math.round(okTasks / (okTasks + badTasks) * 100);
      var dow = ['日', '一', '二', '三', '四', '五', '六'][P.NOW.getDay()];
      // 图表行高度随视口变化：按估算高度生成 SVG，保证 1:1 渲染不变形
      var frs = [1.3, 1, 1.05], ch = Math.max(110, Math.min(250, window.innerHeight - 742));

      /* --- Hero（第 1 行，固定高度） --- */
      var hero = '<div class="hero"><div class="hero-main"><div class="hero-eyebrow">系统概览 · 2026-11-30 周' + dow + '</div>' +
        '<div class="hero-title">平台运行正常 <span class="pill" style="background:rgba(255,209,102,.22);color:#ffe08a"><span class="dot" style="background:#ffd166"></span>' + openAlerts.length + ' 项待处理</span></div>' +
        '<div class="hero-sub">上次续期检查 今日 03:17 · 下次 15:17 · ' + D.servers.length + ' 台服务器 / ' + D.domains.length + ' 个域名 / ' + certs.length + ' 张证书</div></div>' +
        '<div class="hero-metrics">' +
        '<div class="hm" data-go="/servers"><b>' + online + '<span style="font-size:14px;opacity:.75">/' + D.servers.length + '</span></b><span>服务器在线</span></div>' +
        '<div class="hm" data-go="/certificates"><b>' + (byLevel.NORMAL || 0) + '<span style="font-size:14px;opacity:.75">/' + certs.length + '</span></b><span>证书正常</span></div>' +
        '<div class="hm" data-go="/monitoring/expiry"><b>' + expiring + '</b><span>30 天内到期</span></div>' +
        '<div class="hm" data-go="/monitoring/alerts"><b>' + openAlerts.length + '</b><span>未处理告警</span></div></div>' +
        '<div class="hero-right"><div style="text-align:center">' + P.ring(taskRate, { size: 96, label: taskRate + '%', sub: '任务成功率', c2: '#ffe6b8' }) + '</div>' +
        '<div class="hero-btns"><button class="btn btn-white" data-go="/certificates/apply">' + icon('award') + '申请证书</button><button class="btn btn-glass" data-go="/tasks?status=FAILED">' + icon('alert-triangle') + '查看失败任务</button></div></div></div>';

      /* --- 指标卡（第 2 行，横向紧凑布局） --- */
      var pct = function (n) { return Math.round(n / certs.length * 100) + '%'; };
      var stats = '<div class="stats stagger">' +
        P.stat({ icon: 'server', grad: 'g-blue', label: '服务器总数', value: D.servers.length, unit: '台', foot: '在线 <b style="color:var(--green-text)">' + online + '</b> · 离线 <b style="color:var(--red-text)">' + (D.servers.length - online) + '</b>', spark: D.sparks.servers, sparkColor: '#3d63f5', path: '/servers' }) +
        P.stat({ icon: 'globe', grad: 'g-cyan', label: '域名总数', value: D.domains.length, unit: '个', foot: '<b>' + D.providers.length + '</b> 家 DNS 服务商', spark: D.sparks.servers, sparkColor: '#0ea5e9', path: '/domains' }) +
        P.stat({ icon: 'shield-check', grad: 'g-green', label: '正常证书', value: byLevel.NORMAL || 0, unit: '张', foot: '占比 <b>' + pct(byLevel.NORMAL || 0) + '</b> · 续期 ' + certs.filter(function (c) { return c.autoRenew; }).length, spark: D.sparks.certs, sparkColor: '#12b76a', path: '/certificates?status=NORMAL' }) +
        P.stat({ icon: 'clock', grad: 'g-amber', label: '即将到期', value: expiring, unit: '张', foot: '严重 <b style="color:var(--red-text)">' + (byLevel.CRITICAL || 0) + '</b> · 警告 <b style="color:var(--orange-text)">' + (byLevel.WARN || 0) + '</b>', spark: D.sparks.expiring, sparkColor: '#f5a524', path: '/monitoring/expiry' }) +
        P.stat({ icon: 'alert-triangle', grad: 'g-red', label: '过期 / 异常', value: (byLevel.EXPIRED || 0) + (byLevel.ERROR || 0), unit: '张', foot: '过期 <b style="color:var(--rose-text)">' + (byLevel.EXPIRED || 0) + '</b> · 异常 <b style="color:var(--violet-text)">' + (byLevel.ERROR || 0) + '</b>', spark: D.sparks.tasks, sparkColor: '#ef4444', path: '/certificates?status=ERROR' }) +
        '</div>';

      /* --- 图表行（第 3 行，1.05fr） --- */
      var trend = D.trend.map(function (t, i) { return { x: t.w, y: t.n, hot: i < 2 }; });
      var donutSegs = [['NORMAL', '正常', 'green'], ['REMIND', '提醒', 'amber'], ['WARN', '警告', 'orange'], ['CRITICAL', '严重', 'red'], ['EXPIRED', '已过期', 'rose'], ['ERROR', '异常', 'violet'], ['PENDING', '申请中', 'blue']]
        .filter(function (s) { return byLevel[s[0]]; }).map(function (s) { return { name: s[1], value: byLevel[s[0]], color: P.COLORS[s[2]] }; });
      var legend = [['NORMAL', '正常', 'green'], ['REMIND', '提醒', 'amber'], ['WARN', '警告', 'orange'], ['CRITICAL', '严重警告', 'red'], ['EXPIRED', '已过期', 'rose'], ['ERROR', '异常', 'violet'], ['PENDING', '申请中', 'blue']].map(function (s) {
        var n = byLevel[s[0]] || 0;
        return '<div class="legend-row" data-go="/certificates?status=' + s[0] + '"><i style="background:' + P.COLORS[s[2]] + '"></i><span>' + s[1] + '</span><b>' + n + '</b><em>' + Math.round(n / certs.length * 100) + '%</em></div>';
      }).join('');

      var maxBar = Math.max.apply(null, D.taskBars.map(function (b) { return b[0] + b[1]; }));
      var bars = '<div class="bars">' + D.taskBars.map(function (b, i) {
        var d = new Date(P.NOW.getTime() - (13 - i) * 86400000), label = (d.getMonth() + 1) + '/' + d.getDate();
        return '<div class="bar-col"><div class="bar-tip">' + label + ' · 成功 ' + b[0] + ' / 失败 ' + b[1] + '</div><div class="bar-stack" style="height:' + Math.round((b[0] + b[1]) / maxBar * 100) + '%"><i style="flex:' + b[0] + ';background:linear-gradient(180deg,#8b6cff,#3d63f5)"></i><i style="flex:' + b[1] + ';background:#f9736b"></i></div><span>' + (i % 2 ? '' : label) + '</span></div>';
      }).join('') + '</div>';

      var charts = '<div class="grid dash-charts">' +
        P.card('证书到期趋势', P.barChart(trend, { w: P.colW(frs, 0) - 44, h: ch }) + '<div class="chart-legend"><span class="legend-item"><i style="background:linear-gradient(180deg,#7b61ff,#3d63f5)"></i>按周到期</span><span class="legend-item"><i style="background:#f97316"></i>14 天内</span><span class="legend-item" style="margin-left:auto;color:var(--t3)">未来 13 周共 <b style="color:var(--t1)">' + D.trend.reduce(function (a, t) { return a + t.n; }, 0) + ' 张</b></span></div>',
          { sub: '未来 13 周每周到期证书数量', icon: 'clock', link: { text: '到期监控', path: '/monitoring/expiry' } }) +
        P.card('证书状态分布', '<div class="donut-col donut-sm">' + P.donut(donutSegs, { center: certs.length, sub: '证书总数' }) + '<div class="legend-list">' + legend + '</div></div>',
          { sub: '按到期预警级别', icon: 'shield-check', link: { text: '证书列表', path: '/certificates' } }) +
        P.card('近 14 天任务执行', '<div class="bars-fill">' + bars + '</div>' + '<div class="chart-legend"><span class="legend-item"><i style="background:linear-gradient(180deg,#8b6cff,#3d63f5)"></i>成功 <b>' + okTasks + '</b></span><span class="legend-item"><i style="background:#f9736b"></i>失败 <b>' + badTasks + '</b></span><span class="legend-item" style="margin-left:auto">成功率 <b style="color:var(--green-text)">' + (okTasks / (okTasks + badTasks) * 100).toFixed(1) + '%</b></span></div>' +
          '<div style="display:flex;gap:6px;flex-wrap:wrap;padding-top:10px;border-top:1px solid var(--border);font-size:12px;color:var(--t2)">' +
          ['Beat 运行中', 'Certbot v5.10.0', 'Redis 已连接'].map(function (s) { return '<span class="tag" style="height:22px"><span class="dot dot-green pulse" style="width:6px;height:6px"></span>' + s + '</span>'; }).join('') + '</div>',
          { sub: '申请 / 续期 / 部署 / 检测', icon: 'list-checks', link: { text: '任务管理', path: '/tasks' }, bodyCls: 'grid-body' }) +
        '</div>';

      /* --- 状态行（第 4 行，1fr）：服务器 / 失败任务 / 最近动态，列表各自滚动 --- */
      var srvRows = D.servers.map(function (s) {
        var o = P.OS[s.osKind];
        var disk = s.disk ? '<div class="bar" style="width:70px" title="磁盘 ' + s.disk.used + 'G / ' + s.disk.total + 'G"><i style="width:' + Math.round(s.disk.used / s.disk.total * 100) + '%;background:' + (s.disk.used / s.disk.total > 0.8 ? 'var(--orange)' : 'var(--cyan)') + '"></i></div>' : '';
        return '<div class="li" data-go="/servers/' + s.id + '"><span class="ncell-ico" style="background:' + o[1] + ';color:' + o[3] + '">' + icon('box') + '</span><div class="li-body"><div class="li-title">' + s.name + '</div><div class="li-desc mono">' + s.host + ':' + s.port + ' · Nginx ' + s.nginxVer + '</div></div>' + disk + '<div style="display:flex;gap:6px">' + pill(M.SSH, s.ssh, s.latency != null ? ' ' + s.latency + 'ms' : '') + pill(M.NGINX, s.nginx) + '</div></div>';
      }).join('');
      var failedRows = failedTasks.map(function (t) {
        var tt = P.TTYPE[t.type];
        return '<div class="li" data-go="/tasks/' + t.id + '"><span class="ticon bg-' + tt[2] + '">' + icon(tt[0]) + '</span><div class="li-body"><div class="li-title"><span class="mono" style="font-weight:600">' + t.no + '</span>' + P.taskPill(t) + '</div><div class="li-desc">' + t.name + '</div><div class="li-desc" style="color:var(--red-text);white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical">' + P.esc(t.error) + '</div></div><div style="display:flex;flex-direction:column;align-items:flex-end;gap:8px"><span class="li-meta">' + t.endAt.slice(5) + '</span><button class="btn btn-xs btn-soft" data-retry="' + t.id + '">' + icon('refresh') + '重试</button></div></div>';
      }).join('');

      var issueTasks = D.tasks.filter(function (t) { return t.type === 'CERT_ISSUE'; }).slice(0, 5);
      var issueTable = P.table([
        { title: '证书 / 域名', render: function (t) { var c = P.cert(t.certId); return '<div class="ncell"><span class="ncell-ico bg-violet">' + icon('award') + '</span><div><b>' + (c ? P.esc(c.name) : t.name.replace('申请证书 ', '')) + '</b><span class="sub mono">' + t.no + '</span></div></div>'; } },
        { title: '环境', render: function (t) { var c = P.cert(t.certId); return '<span class="tag ' + (c && c.env === 'staging' ? 'tag-amber' : 'tag-green') + '">' + (c && c.env === 'staging' ? 'Staging' : 'Production') + '</span>'; } },
        { title: '触发', render: function (t) { return '<span class="muted" style="font-size:12.5px">' + t.trigger + ' · ' + t.by + '</span>'; } },
        { title: '状态', render: function (t) { return P.taskPill(t); } },
        { title: '时间', render: function (t) { return '<span class="mono" style="font-size:12px;color:var(--t2)">' + t.createdAt.slice(5) + '</span>'; } }
      ], issueTasks, { onRow: function (t) { P.go('/tasks/' + t.id); } });
      var depTl = D.deployments.slice(0, 6).map(function (d) {
        var c = P.cert(d.certId), s = P.server(d.serverId);
        var cls = d.status === 'SUCCESS' ? 'ok' : d.status === 'ROLLED_BACK' ? 'warn' : 'fail';
        return '<div class="tl-item ' + cls + '"><div class="tl-time">' + d.time + '</div><div class="tl-title">' + P.esc(c ? c.name : '-') + ' → ' + P.esc(s ? s.name : '-') + '</div><div class="tl-desc">' + pill(M.DEPLOY, d.status) + ' <span class="mono" style="font-size:11.5px">' + d.version + '</span>' + (d.rollbackTime ? ' · 回滚于 ' + d.rollbackTime : '') + '</div></div>';
      }).join('');
      var logRows = D.opLogs.slice(0, 8).map(function (l) {
        return '<div class="li" data-go="/logs/operations"><span class="avatar sm" style="background:' + (l.user === '系统' ? 'linear-gradient(135deg,#98a2b8,#bac2d2)' : 'linear-gradient(135deg,#3d63f5,#7b61ff)') + '">' + P.esc(l.user.charAt(0)) + '</span><div class="li-body"><div class="li-title">' + l.user + ' <span style="font-weight:500;color:var(--t2)">' + l.action + '</span> <span class="tag">' + l.module + '</span></div><div class="li-desc">' + P.esc(l.object) + ' · ' + P.esc(l.detail) + '</div></div><span class="li-meta">' + l.time.slice(5) + '</span></div>';
      }).join('');
      var FEED = [['deploy', '最近部署'], ['issue', '证书申请'], ['logs', '操作日志']];
      function feedBody(k) {
        if (k === 'issue') return issueTable;
        if (k === 'logs') return '<div class="list">' + logRows + '</div>';
        return '<div class="tl" style="padding:14px 18px 6px">' + depTl + '</div>';
      }
      var feedCard = P.tabsCard(P.tabsHtml(FEED, 'deploy'), feedBody('deploy'), {
        head: '<div class="card-head bordered"><div style="min-width:0"><h3 class="card-title">' + icon('activity') + '最近动态</h3></div><a class="card-link" href="#/tasks">全部记录' + icon('chevron-right') + '</a></div>' });

      var bottom = '<div class="grid dash-bottom">' +
        P.card('服务器运行状态', '<div class="list">' + srvRows + '</div>', { sub: '最近检测 10:28 · 每 5 分钟自动检测', icon: 'server', link: { text: '服务器管理', path: '/servers' }, flush: true }) +
        P.card('失败任务', '<div class="list">' + failedRows + '</div>', { sub: failedTasks.length + ' 个任务执行失败且尚未解决', icon: 'alert-triangle', link: { text: '全部', path: '/tasks?status=FAILED' }, flush: true }) +
        feedCard + '</div>';

      el.innerHTML = P.frame('', hero + stats + charts + bottom, 'lay-dash');
      $$('[data-retry]', el).forEach(function (b) { b.onclick = function (e) { e.stopPropagation(); P.taskToast('重试', P.task(Number(b.dataset.retry)).no); }; });
      var fc = $('.tab-card', el);
      $$('.tab', fc).forEach(function (t) { t.onclick = function () { $$('.tab', fc).forEach(function (x) { x.classList.toggle('active', x === t); }); $('.tab-scroll', fc).innerHTML = feedBody(t.dataset.tab); $$('.tab-scroll tr.clickable', fc).forEach(function (tr) { tr.onclick = function () { P.go('/tasks/' + tr.dataset.row); }; }); }; });
      $$('.tab-scroll tr.clickable', fc).forEach(function (tr) { tr.onclick = function () { P.go('/tasks/' + tr.dataset.row); }; });
    }
  });
})(window.P);
