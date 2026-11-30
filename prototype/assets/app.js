/* ============================================================
   CSCM 原型核心：工具函数、状态映射、路由、菜单、通用组件、交互容器
   ============================================================ */
window.P = window.P || {};
(function (P) {
  'use strict';
  var D = P.DATA;

  /* ---------- 基础工具 ---------- */
  var $ = P.$ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = P.$$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  P.icon = function (n, cls) { return '<svg class="ico ' + (cls || '') + '" aria-hidden="true"><use href="#i-' + n + '"/></svg>'; };
  P.esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  P.fmtFp = function (fp) { return fp ? fp.slice(0, 20).toUpperCase().replace(/(.{2})/g, '$1:').replace(/:$/, '') + '…' : '-'; };
  P.fmtSerial = function (s) { return s ? s.toUpperCase().replace(/(.{2})/g, '$1:').slice(0, 35) + '…' : '-'; };
  P.daysLeft = function (dateStr) { if (!dateStr) return null; var d = new Date(dateStr + 'T00:00:00+08:00'); return Math.round((d - P.NOW) / 86400000); };
  P.level = function (c) {
    if (c.status === 'PENDING') return 'PENDING';
    if (c.status === 'ERROR') return 'ERROR';
    var d = P.daysLeft(c.notAfter);
    if (d <= 0) return 'EXPIRED';
    if (d <= 6) return 'CRITICAL';
    if (d <= 14) return 'WARN';
    if (d <= 30) return 'REMIND';
    return 'NORMAL';
  };
  // 90 天证书：剩余比例（用于进度条）
  P.leftPct = function (c) { var d = P.daysLeft(c.notAfter); return Math.max(0, Math.min(100, Math.round((d || 0) / 90 * 100))); };

  /* ---------- 数据查找 ---------- */
  function find(list, id) { for (var i = 0; i < list.length; i++) if (list[i].id === Number(id)) return list[i]; return null; }
  P.server = function (id) { return find(D.servers, id); };
  P.cert = function (id) { return find(D.certs, id); };
  P.domain = function (id) { return find(D.domains, id); };
  P.provider = function (id) { return find(D.providers, id); };
  P.task = function (id) { return find(D.tasks, id); };
  P.deployment = function (id) { return find(D.deployments, id); };
  P.userByName = function (n) { for (var i = 0; i < D.users.length; i++) if (D.users[i].name === n) return D.users[i]; return null; };
  P.certsOfServer = function (sid) { return D.certs.filter(function (c) { return c.serverId === sid; }); };
  P.domainsOfServer = function (sid) { return D.domains.filter(function (c) { return c.serverId === sid; }); };
  P.domainsOfCert = function (cid) { return D.domains.filter(function (d) { return d.certId === cid; }); };
  P.certsOfDomain = function (did) { return D.certs.filter(function (c) { return D.domains.some(function (d) { return d.id === did && d.certId === c.id; }) || (c.sans || []).some(function (s) { return s === (P.domain(did) || {}).name; }); }); };
  P.domainsOfProvider = function (pid) { return D.domains.filter(function (d) { return d.providerId === pid; }); };
  P.tasksOfCert = function (cid) { return D.tasks.filter(function (t) { return t.certId === cid; }); };
  P.tasksOfServer = function (sid) { return D.tasks.filter(function (t) { return t.serverId === sid; }); };
  P.deploysOfCert = function (cid) { return D.deployments.filter(function (d) { return d.certId === cid; }); };
  P.deploysOfServer = function (sid) { return D.deployments.filter(function (d) { return d.serverId === sid; }); };

  /* ---------- 状态映射 [色, 文案] ---------- */
  P.M = {
    SSH: { ONLINE: ['green', '在线'], OFFLINE: ['red', '离线'], UNKNOWN: ['gray', '未知'] },
    NGINX: { RUNNING: ['green', '运行中'], STOPPED: ['red', '已停止'], UNKNOWN: ['gray', '未知'] },
    SRV: { ENABLED: ['green', '启用'], DISABLED: ['gray', '已禁用'], ERROR: ['red', '异常'] },
    LEVEL: { NORMAL: ['green', '正常'], REMIND: ['amber', '提醒'], WARN: ['orange', '警告'], CRITICAL: ['red', '严重警告'], EXPIRED: ['rose', '已过期'], ERROR: ['violet', '异常'], PENDING: ['blue', '申请中'] },
    TASK: { PENDING: ['gray', '等待执行'], QUEUED: ['blue', '已入队'], RUNNING: ['blue', '执行中'], SUCCESS: ['green', '成功'], FAILED: ['red', '失败'], RETRYING: ['amber', '等待重试'], CANCELLED: ['gray', '已取消'], SKIPPED: ['gray', '已跳过'] },
    DEPLOY: { SUCCESS: ['green', '部署成功'], FAILED: ['red', '部署失败'], ROLLED_BACK: ['amber', '已回滚'], RUNNING: ['blue', '部署中'], PENDING: ['gray', '等待'] },
    CHK: { PASS: ['green', '通过'], FAIL: ['red', '失败'], WARN: ['amber', '警告'], '-': ['gray', '—'] },
    DNS: { OK: ['green', '解析正常'], WARN: ['amber', '异常'], PENDING: ['blue', '检测中'], CNAME: ['cyan', 'CNAME'], FAIL: ['red', '解析失败'] },
    CRED: { VALID: ['green', '有效'], EXPIRED: ['red', '已过期'], UNKNOWN: ['gray', '未检测'] },
    PROV: { ENABLED: ['green', '启用'], DISABLED: ['gray', '已禁用'], ERROR: ['red', '异常'] },
    USER: { ENABLED: ['green', '启用'], DISABLED: ['gray', '已禁用'] },
    ALERT: { OPEN: ['red', '未处理'], ACK: ['amber', '已确认'], RESOLVED: ['green', '已恢复'] },
    SEV: { CRITICAL: ['red', '严重'], WARN: ['amber', '警告'], INFO: ['blue', '提示'] },
    RESULT: { SUCCESS: ['green', '成功'], FAILED: ['red', '失败'], CANCELLED: ['gray', '已取消'], WARN: ['amber', '部分异常'] },
    HTTP: { PASS: ['green', '正常'], WARN: ['amber', '警告'], FAIL: ['red', '失败'] },
    DIRPERM: { OK: ['green', '正常'], WARN: ['amber', '属主异常'], UNKNOWN: ['gray', '未知'] }
  };
  P.TTYPE = {
    SERVER_CHECK: ['server', '服务器检测', 'blue'], DNS_CHECK: ['globe', 'DNS 解析检测', 'cyan'], CERT_ISSUE: ['award', '证书申请', 'violet'],
    CERT_RENEW: ['refresh', '证书续期', 'violet'], CERT_DEPLOY: ['send', '证书部署', 'green'], CERT_VERIFY: ['shield-check', '证书检测', 'blue'],
    NGINX_CHECK: ['layers', 'Nginx 检测', 'amber'], HTTPS_CHECK: ['gauge', 'HTTPS 检查', 'cyan'], CERT_ROLLBACK: ['rollback', '证书回滚', 'orange'], NOTIFICATION: ['message', '通知发送', 'pink']
  };
  P.OS = { ubuntu: ['Ubuntu', '#fff0e9', '#c2410c', '#e95420'], debian: ['Debian', '#fdeff1', '#be123c', '#a81d33'], centos: ['CentOS', '#faedf6', '#86198f', '#932279'] };
  P.pill = function (map, key, extra) { var m = map[key] || ['gray', key]; return '<span class="pill pill-' + m[0] + '"><span class="dot"></span>' + m[1] + (extra || '') + '</span>'; };
  P.levelPill = function (c) { return P.pill(P.M.LEVEL, P.level(c)); };
  P.taskPill = function (t) { return P.pill(P.M.TASK, t.status); };
  P.ttypeBadge = function (type) { var t = P.TTYPE[type] || ['hash', type, 'gray']; return '<span class="ticon bg-' + t[2] + '">' + P.icon(t[0]) + '</span>'; };
  P.ttypeName = function (type) { return (P.TTYPE[type] || ['', type])[1]; };
  P.osBadge = function (kind) { var o = P.OS[kind] || ['Linux', '#f1f4fa', '#596683', '#596683']; return '<span class="ncell-ico" style="background:' + o[1] + ';color:' + o[3] + '">' + P.icon('box') + '</span><span class="tag" style="background:' + o[1] + ';color:' + o[2] + '">' + o[0] + '</span>'; };
  P.certCell = function (c) { var lv = P.level(c); return '<div class="ncell"><span class="ncell-ico ' + (lv === 'NORMAL' ? 'bg-green' : 'bg-blue') + '">' + P.icon('shield-check') + '</span><div style="min-width:0"><b class="ellipsis" style="max-width:172px">' + P.esc(c.name) + '</b><span class="sub mono ellipsis" style="max-width:172px">' + P.esc(c.primary) + (c.sans.length ? ' + ' + c.sans.length : '') + '</span></div></div>'; };
  P.serverCell = function (s) { if (!s) return '<span class="muted">-</span>'; return '<div class="ncell"><span class="ncell-ico bg-blue">' + P.icon('server') + '</span><div><b>' + P.esc(s.name) + '</b><span class="sub mono">' + P.esc(s.host) + '</span></div></div>'; };
  P.daysCell = function (c) {
    var d = P.daysLeft(c.notAfter), lv = P.level(c), col = { NORMAL: 'var(--green)', REMIND: 'var(--amber)', WARN: 'var(--orange)', CRITICAL: 'var(--red)', EXPIRED: 'var(--rose)', ERROR: 'var(--violet)' }[lv] || 'var(--t4)';
    if (d == null) return '<span class="muted">签发中</span>';
    return '<div class="nw"><div class="num" style="font-weight:600">' + c.notAfter + '</div><div class="days sub" style="white-space:nowrap"><span class="bar"><i style="width:' + P.leftPct(c) + '%;background:' + col + '"></i></span><span style="color:' + col + ';font-weight:600">' + (d >= 0 ? '剩 ' + d + ' 天' : '已过期 ' + (-d) + ' 天') + '</span></div></div>';
  };
  P.at = function (u) { return '<span class="avatar sm" style="background:linear-gradient(135deg,#' + '3d63f5,#7b61ff);margin-right:0">' + P.esc(u.charAt(0)) + '</span>'; };
  P.avatarName = function (name, sub) { return '<div class="ncell">' + P.at(name) + '<div><b>' + P.esc(name) + '</b>' + (sub ? '<span class="sub">' + P.esc(sub) + '</span>' : '') + '</div></div>'; };

  /* ---------- 通用片段 ---------- */
  P.pageHead = function (title, desc, actions, opts) {
    opts = opts || {};
    return (opts.back ? '<div class="back-link" data-go="' + opts.back + '">' + P.icon('arrow-left') + '返回' + P.esc(opts.backText || '列表') + '</div>' : '') +
      '<div class="page-head"><div><h1 class="page-title">' + title + '</h1>' + (desc ? '<p class="page-desc">' + desc + '</p>' : '') + '</div>' +
      (actions ? '<div class="page-actions">' + actions + '</div>' : '') + '</div>';
  };
  /* ---------- 页面骨架（全部 CSS Grid，内容区不滚动） ---------- */
  /* 页面骨架：页头（auto 行）+ 主体网格（1fr 行，铺满剩余宽高，自身不滚动）。
     layout 为 .pg-body 的布局类：lay-1 / lay-2 / lay-21 / lay-nav / lay-detail / lay-3flex / lay-dash …，
     各行轨道一律写成 minmax(0, …)，内容再长也只在卡片体 / 表格区 / 日志台内部滚动 */
  P.frame = function (head, body, layout) {
    return (head ? '<div class="pg-head">' + head + '</div>' : '') + '<div class="pg-body ' + (layout || 'lay-1') + '">' + body + '</div>';
  };
  /* 估算主体内多列布局某一列的像素宽度（frs 为各列 fr 值），用于按实际宽度生成图表，避免 SVG 缩放变形 */
  P.colW = function (frs, i) {
    var cw = (page.clientWidth || window.innerWidth) - 48, total = frs.reduce(function (a, b) { return a + b; }, 0);
    return Math.max(220, Math.floor((cw - (frs.length - 1) * 16) * frs[i] / total));
  };
  P.card = function (title, body, opts) {
    opts = opts || {};
    var head = opts.head != null ? opts.head : (title ? '<div class="card-head' + (opts.borderedHead ? ' bordered' : '') + '"><div style="min-width:0"><h3 class="card-title">' + (opts.icon ? P.icon(opts.icon) : '') + title + '</h3>' + (opts.sub ? '<div class="card-sub">' + opts.sub + '</div>' : '') + '</div>' + (opts.link ? '<span class="card-link" data-go="' + opts.link.path + '">' + opts.link.text + P.icon('chevron-right') + '</span>' : '') + (opts.tools ? '<div style="margin-left:auto;display:flex;gap:6px;align-items:center">' + opts.tools + '</div>' : '') + '</div>' : '');
    /* 卡片 = 两行网格（头 auto / 体 1fr），卡片体 overflow:auto，是卡片内唯一的滚动区域 */
    return '<section class="card ' + (opts.foot ? 'has-foot ' : '') + (opts.cls || '') + '">' + head +
      '<div class="card-body' + (opts.flush ? ' flush' : '') + (opts.bodyCls ? ' ' + opts.bodyCls : '') + '">' + body + '</div>' +
      (opts.foot ? '<div class="card-foot">' + opts.foot + '</div>' : '') + '</section>';
  };
  /* 标签页卡：标签行固定，内容区（.tab-scroll）内部滚动 */
  P.tabsHtml = function (items, active) {
    return items.map(function (t) { return '<div class="tab' + (t[0] === active ? ' active' : '') + '" data-tab="' + t[0] + '">' + t[1] + (t[2] != null ? '<span class="cnt' + (t.cls ? ' ' + t.cls : '') + '">' + t[2] + '</span>' : '') + '</div>'; }).join('');
  };
  P.tabsCard = function (tabs, body, opts) {
    opts = opts || {};
    return '<section class="card tab-card ' + (opts.cls || '') + '">' + (opts.head || '') + '<div class="tabs">' + tabs + '</div><div class="tab-scroll' + (opts.flush ? ' flush' : '') + '">' + body + '</div></section>';
  };
  P.table = function (cols, rows, opts) {
    opts = opts || {};
    // pri：列优先级（xl / lg / md），窄容器下按优先级隐藏，见样式表「列优先级」
    var pri = function (c) { return c.pri ? ' col-' + c.pri : ''; };
    var head = '<thead><tr>' + cols.map(function (c) { return '<th class="' + (c.cls || '') + pri(c) + '"' + (c.width ? ' style="width:' + c.width + '"' : '') + '>' + c.title + '</th>'; }).join('') + '</tr></thead>';
    if (!rows.length) return '<div class="tbl-empty">' + P.icon('inbox') + '<div>' + (opts.empty || '暂无数据') + '</div></div>';
    var body = rows.map(function (r, i) {
      return '<tr class="' + (opts.rowCls ? opts.rowCls(r) : '') + (opts.onRow ? ' clickable' : '') + '" data-row="' + (r.id != null ? r.id : i) + '">' +
        cols.map(function (c) { return '<td class="' + (c.tdCls || '') + pri(c) + '">' + (c.render ? c.render(r, i) : P.esc(r[c.key])) + '</td>'; }).join('') + '</tr>';
    }).join('');
    return '<div class="tbl-wrap"><table class="tbl">' + head + '<tbody>' + body + '</tbody></table></div>';
  };
  P.rowActions = function (items) { return '<div class="actions">' + items.map(function (it) { return '<button class="btn btn-xs ' + (it.cls || 'btn-ghost') + '" data-act="' + it.act + '"' + (it.tip ? ' title="' + P.esc(it.tip) + '"' : '') + '>' + (it.icon ? P.icon(it.icon) : '') + (it.text || '') + '</button>'; }).join('') + '</div>'; };
  P.pager = function (total, page, pages, size) {
    size = size || 10;
    var nums = [];
    for (var i = 1; i <= pages; i++) if (pages <= 7 || i === 1 || i === pages || Math.abs(i - page) <= 1) nums.push(i);
    return '<div class="pager"><span>共 ' + total + ' 条 · 每页 ' + size + ' 条</span><span class="spacer"></span>' +
      '<button class="pg' + (page === 1 ? ' dis' : '') + '" data-page="' + (page - 1) + '">' + P.icon('chevron-left') + '</button>' +
      nums.map(function (n) { return '<button class="pg' + (n === page ? ' active' : '') + '" data-page="' + n + '">' + n + '</button>'; }).join('') +
      '<button class="pg' + (page === pages ? ' dis' : '') + '" data-page="' + (page + 1) + '">' + P.icon('chevron-right') + '</button></div>';
  };
  P.empty = function (title, desc, icon) { return '<div class="card"><div class="empty">' + P.icon(icon || 'inbox') + '<b>' + title + '</b><div>' + (desc || '') + '</div></div></div>'; };
  P.notice = function (type, title, html) { return '<div class="notice ' + type + '">' + P.icon(type === 'danger' ? 'alert-circle' : type === 'warn' ? 'alert-triangle' : type === 'success' ? 'check-circle' : 'info') + '<div><b>' + title + '</b>' + (html ? '<div>' + html + '</div>' : '') + '</div></div>'; };
  P.kv = function (items, cols) { return '<div class="kv' + (cols === 3 ? ' cols-3' : '') + '">' + items.map(function (it) { return '<div class="kv-item"><span>' + it[0] + '</span><b class="' + (it[2] || '') + '">' + (it[1] == null || it[1] === '' ? '-' : it[1]) + '</b></div>'; }).join('') + '</div>'; };
  P.stat = function (o) {
    return '<div class="stat' + (o.spark ? ' has-spark' : '') + '" data-go="' + (o.path || '#') + '"><div class="stat-top"><span class="stat-ico ' + (o.grad || 'g-blue') + '">' + P.icon(o.icon) + '</span><span class="stat-label">' + o.label + '</span></div>' +
      '<div class="stat-val">' + o.value + (o.unit ? '<small>' + o.unit + '</small>' : '') + '</div><div class="stat-foot">' + (o.foot || '') + '</div>' + (o.spark ? P.spark(o.spark, o.sparkColor || '#3d63f5') : '') + '</div>';
  };
  P.console = function (lines, title) {
    var body = lines.map(function (l, i) {
      var parts = Array.isArray(l) ? l : ['INFO', l];
      var ts = parts.length === 3 ? parts[0] : null, lv = parts.length === 3 ? parts[1] : parts[0], msg = parts[parts.length - 1];
      return '<div class="ln' + (ts ? ' has-ts' : '') + '"><span class="no">' + (i + 1) + '</span>' + (ts ? '<span class="ts">' + ts + '</span>' : '') + '<span class="lv lv-' + lv + '">' + lv + '</span><span>' + msg + '</span></div>';
    }).join('');
    return (title ? '<div class="console-head"><span class="dots"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i></span>' + title + '</div>' : '') + '<pre class="console' + (title ? ' has-head' : '') + '">' + body + '</pre>';
  };
  P.kvRow = function (label, value, mono) { return '<div class="prov-row"><span>' + label + '</span><b class="' + (mono ? 'mono' : '') + '">' + value + '</b></div>'; };

  /* ---------- 交互容器：Toast / Modal / Drawer / Popover ---------- */
  var overlay = $('#overlay'), drawer = $('#drawer'), modalWrap = $('#modalWrap'), pop = $('#pop'), toasts = $('#toasts');
  var stack = []; // 打开中的层：'drawer' | 'modal'

  function syncOverlay() {
    var open = stack.length > 0;
    overlay.hidden = !open;
    if (!open) stack = [];
  }
  function pushLayer(name) { if (stack.indexOf(name) < 0) stack.push(name); syncOverlay(); }
  function popLayer(name) { stack = stack.filter(function (n) { return n !== name; }); syncOverlay(); }

  P.toast = function (type, title, text) {
    var el = document.createElement('div');
    el.className = 'toast ' + (type || 'success');
    el.innerHTML = P.icon(type === 'error' ? 'x-circle' : type === 'warn' ? 'alert-triangle' : type === 'info' ? 'info' : 'check-circle') +
      '<div style="flex:1"><b>' + title + '</b>' + (text ? '<span>' + text + '</span>' : '') + '</div><button class="x-btn">' + P.icon('x', '') + '</button>';
    toasts.appendChild(el);
    var close = function () { el.style.opacity = '0'; el.style.transform = 'translateX(20px)'; el.style.transition = '.2s'; setTimeout(function () { el.remove(); }, 200); };
    el.querySelector('.x-btn').onclick = close;
    setTimeout(close, 4600);
  };
  P.taskToast = function (action, no) {
    P.toast('info', action + '任务已创建', no + ' · 已进入后台队列，可在任务管理中查看进度');
  };

  P.modal = function (o) {
    modalWrap.innerHTML = '<div class="modal ' + (o.width || '') + '"><div class="modal-head"><div style="flex:1;min-width:0">' + (o.steps ? '<div class="steps" style="margin-bottom:18px">' + o.steps + '</div>' : '') +
      '<div class="modal-title">' + (o.title || '') + '</div>' + (o.sub ? '<div class="modal-sub">' + o.sub + '</div>' : '') + '</div><button class="x-btn" data-close>' + P.icon('x') + '</button></div>' +
      '<div class="modal-body">' + o.body + '</div>' + (o.foot != null ? '<div class="modal-foot">' + o.foot + '</div>' : '') + '</div>';
    modalWrap.hidden = false;
    pushLayer('modal');
    $('[data-close]', modalWrap).onclick = P.closeModal;
    modalWrap.onmousedown = function (e) { if (e.target === modalWrap) P.closeModal(); };
    if (o.onOpen) o.onOpen(modalWrap);
    var f = $('input:not([type=hidden]), textarea', modalWrap); if (f && o.autofocus !== false) setTimeout(function () { f.focus(); }, 60);
  };
  P.closeModal = function () { modalWrap.hidden = true; modalWrap.innerHTML = ''; popLayer('modal'); };

  P.drawerEl = function () { return drawer; };
  P.drawer = function (o) {
    drawer.className = 'drawer ' + (o.width || '');
    drawer.innerHTML = '<div class="drawer-head"><div style="flex:1;min-width:0"><div class="drawer-title">' + (o.title || '') + '</div>' + (o.sub ? '<div class="drawer-sub">' + o.sub + '</div>' : '') + '</div><button class="x-btn" data-close>' + P.icon('x') + '</button></div>' +
      '<div class="drawer-body">' + o.body + '</div>' + (o.foot ? '<div class="drawer-foot">' + o.foot + '</div>' : '');
    drawer.hidden = false;
    pushLayer('drawer');
    $('[data-close]', drawer).onclick = P.closeDrawer;
    if (o.onOpen) o.onOpen(drawer);
  };
  P.closeDrawer = function () { drawer.hidden = true; drawer.innerHTML = ''; popLayer('drawer'); };
  overlay.onclick = function () { P.closeModal(); P.closeDrawer(); };

  P.closePop = function () { pop.hidden = true; pop.innerHTML = ''; $('#bellBtn').classList.remove('active'); $('#createBtn').classList.remove('active'); $('#globalSearch').classList.remove('open'); };
  P.popover = function (anchor, html, opts) {
    opts = opts || {};
    pop.className = 'pop ' + (opts.width || '');
    pop.innerHTML = html;
    pop.hidden = false;
    var r = anchor.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
    var left = Math.max(8, opts.align === 'left' ? r.left : r.right - pw);
    if (left + pw > window.innerWidth - 8) left = window.innerWidth - pw - 8;
    pop.style.left = left + 'px';
    pop.style.top = Math.min(r.bottom + 6, window.innerHeight - ph - 8) + 'px';
    if (opts.onOpen) opts.onOpen(pop);
  };

  P.confirm = function (o) {
    P.modal({
      width: 'w-sm', title: o.title || '确认操作', body: '<div style="display:flex;gap:14px;align-items:flex-start;padding:4px 0">' +
        '<span class="ticon" style="width:40px;height:40px;border-radius:12px" ><span class="ticon bg-' + (o.danger ? 'red' : o.blue || 'blue') + '" style="width:40px;height:40px;border-radius:12px">' + P.icon(o.icon || (o.danger ? 'alert-triangle' : 'info')) + '</span></span>' +
        '<div style="font-size:13.5px;line-height:1.65;color:var(--t2)">' + o.text + '</div></div>' + (o.extra || ''),
      foot: '<button class="btn" data-close>取消</button><button class="btn ' + (o.danger ? 'btn-danger' : 'btn-primary') + '" data-ok>' + (o.okText || '确定') + '</button>',
      onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-ok]', w).onclick = function () { P.closeModal(); if (o.onOk) o.onOk(); }; }
    });
  };

  /* ---------- 模拟执行：带步骤的进度弹窗 ---------- */
  // steps: [{label, meta}] ；opts: {title, sub, failAt, onDone(resultEl)}
  P.simulate = function (steps, opts) {
    opts = opts || {};
    var i = 0;
    var rows = function (state) { return '<div class="chk">' + steps.map(function (s, idx) {
      var st = idx < i ? (opts.failAt === idx ? 'fail' : 'ok') : idx === i ? (state === 'running' ? 'run' : 'ok') : 'wait';
      if (state === 'done' && opts.failAt != null && idx === opts.failAt) st = 'fail';
      var ico = st === 'ok' ? 'check-circle' : st === 'fail' ? 'x-circle' : st === 'run' ? 'refresh' : 'clock';
      return '<div class="chk-row ' + st + '">' + P.icon(ico, st === 'run' ? 'spin' : '') + '<b>' + s.label + '</b>' + (st === 'run' ? '<span class="meta">执行中…</span>' : (st !== 'wait' && s.meta) ? '<span class="meta">' + s.meta + '</span>' : st === 'fail' && s.failMeta ? '<span class="meta" style="color:var(--red-text)">' + s.failMeta + '</span>' : '') + '</div>';
    }).join('') + '</div>'; };
    P.modal({
      width: 'w-sm', title: opts.title || '正在执行', sub: opts.sub || '', autofocus: false,
      body: rows('running'),
      foot: '<button class="btn" data-close>关闭</button>',
      onOpen: function (w) {
        $('[data-close]', w).onclick = P.closeModal;
        var body = $('.modal-body', w);
        var timer = setInterval(function () {
          i++;
          var finished = i >= steps.length;
          var failed = opts.failAt != null && i > opts.failAt;
          if (finished || failed) {
            clearInterval(timer);
            body.innerHTML = rows('done') + (failed ? P.notice('danger', '执行失败', opts.failText || '') : P.notice('success', '执行完成', opts.doneText || ''));
            $('.modal-foot', w).innerHTML = '<button class="btn btn-primary" data-close>知道了</button>';
            $('[data-close]', w).onclick = P.closeModal;
            if (opts.onDone) opts.onDone(failed);
          } else body.innerHTML = rows('running');
        }, opts.interval || 550);
      }
    });
  };

  /* ---------- 列表页工厂：页头 + 标签页 + 工具栏 + 表格区（局部滚动）+ 分页 ---------- */
  // cfg: {title, desc, actions, tabs:[{key,label,cls}], tab, toolbar(st), filter(r,st), rows(st), columns(st), onRow(r,e), acts:{name:(r,e)=>}, rowCls, pageSize, empty, below, bind}
  // 结构：#page → 页头（auto）+ 一张铺满的列表卡；列表卡 = 标签页 / 工具栏 / 表格区 / 分页器 四行网格，
  //       只有表格区（.list-scroll）滚动，表头吸顶、操作列吸右、分页器始终可见。
  P.listPage = function (el, cfg) {
    var st = { tab: cfg.tab || (cfg.tabs ? cfg.tabs[0].key : 'ALL'), q: cfg.q || '', page: 1, sort: '' };
    var size = cfg.pageSize || 10;
    var below = cfg.below ? '<div class="card"><div class="card-body">' + cfg.below(st) + '</div></div>' : '';
    el.innerHTML = P.frame(P.pageHead(cfg.title, cfg.desc, typeof cfg.actions === 'function' ? cfg.actions(st) : cfg.actions) + (cfg.top ? '<div>' + cfg.top(st) + '</div>' : ''),
      '<section class="card list-card"></section>' + below, below ? 'lay-1fr-auto' : 'lay-1');
    var card = $('section.list-card', el);
    function liveRows(key) { return (cfg.rows({ tab: key, q: '' }) || []).filter(function (r) { return cfg.filter ? cfg.filter(r, { tab: key }) : true; }); }
    function tabsHtml() {
      if (!cfg.tabs) return '';
      return '<div class="tabs">' + P.tabsHtml(cfg.tabs.map(function (t) { return [t.key, t.label, liveRows(t.key).length, t.cls]; }), st.tab) + '</div>';
    }
    function paint(keepScroll) {
      var rows = (cfg.rows(st) || []).filter(function (r) { return cfg.filter ? cfg.filter(r, st) : true; });
      var total = rows.length, pages = Math.max(1, Math.ceil(total / size));
      if (st.page > pages) st.page = pages;
      var slice = rows.slice((st.page - 1) * size, st.page * size);
      var ae = document.activeElement, qFocus = !!(ae && ae.classList && ae.classList.contains('js-q')), sc = $('.list-scroll', card), top = keepScroll && sc ? sc.scrollTop : 0;
      card.innerHTML = tabsHtml() + (cfg.toolbar ? '<div class="toolbar bordered">' + cfg.toolbar(st) + '</div>' : '') +
        '<div class="list-scroll">' + P.table(cfg.columns(st), slice, { onRow: cfg.onRow, rowCls: cfg.rowCls, empty: cfg.empty }) + '</div>' +
        (total ? P.pager(total, st.page, pages, size) : '');
      bind();
      sc = $('.list-scroll', card);
      if (sc) sc.scrollTop = top;
      var q = $('.js-q', card);
      if (q) {
        q.value = st.q;
        if (qFocus) { q.focus(); try { q.setSelectionRange(q.value.length, q.value.length); } catch (e) { /* type=number 等不支持选区 */ } }
        var t;
        q.oninput = function () { clearTimeout(t); t = setTimeout(function () { st.q = q.value.trim().toLowerCase(); st.page = 1; paint(true); }, 180); };
        q.onkeydown = function (e) { if (e.key === 'Enter') { st.q = q.value.trim().toLowerCase(); paint(true); } if (e.key === 'Escape') { q.value = ''; st.q = ''; paint(true); } };
      }
    }
    function bind() {
      $$('.tab', card).forEach(function (t) { t.onclick = function () { st.tab = t.dataset.tab; st.page = 1; paint(); }; });
      $$('.pg', card).forEach(function (b) { b.onclick = function () { st.page = Number(b.dataset.page); paint(); }; });
      $$('[data-act]', card).forEach(function (b) { b.onclick = function (e) { e.stopPropagation(); var tr = b.closest('tr[data-row]'); var id = tr ? Number(tr.dataset.row) : b.dataset.id; var r = (cfg.rows(st) || []).filter(function (x) { return cfg.filter ? cfg.filter(x, st) : true; }).find(function (x) { return x.id === id; }); if (cfg.acts && cfg.acts[b.dataset.act]) cfg.acts[b.dataset.act](r, e, b); }; });
      if (cfg.onRow) $$('tr.clickable', card).forEach(function (tr) { tr.onclick = function (e) { if (e.target.closest('button, a, .switch, .cbx')) return; var id = Number(tr.dataset.row); var r = (cfg.rows(st) || []).find(function (x) { return x.id === id; }); cfg.onRow(r, e); }; });
      $$('[data-sort]', card).forEach(function (th) { th.onclick = function () { st.sort = th.dataset.sort; paint(); }; });
      $$('.switch', card).forEach(function (s) { s.onclick = function (e) { e.stopPropagation(); s.classList.toggle('on'); if (cfg.onSwitch) cfg.onSwitch(s); else P.toast('success', '设置已保存'); }; });
    }
    if (cfg.bind) cfg.bind(el, st, paint);
    P.currentList = { refresh: function () { paint(true); }, state: st };
    paint();
  };

  /* ---------- 表单片段 ---------- */
  P.field = function (label, input, opts) {
    opts = opts || {};
    return '<div class="field ' + (opts.full ? 'full' : '') + '"><label>' + label + (opts.req ? '<span class="req">*</span>' : '') + '</label>' + input + (opts.hint ? '<div class="hint">' + opts.hint + '</div>' : '') + '</div>';
  };
  P.input = function (name, placeholder, opts) {
    opts = opts || {};
    return '<input class="finput ' + (opts.cls || '') + '" name="' + name + '" placeholder="' + (placeholder || '') + '" value="' + P.esc(opts.value || '') + '"' + (opts.type ? ' type="' + opts.type + '"' : '') + '>';
  };
  P.select = function (name, options, selected) {
    return '<select class="fselect" name="' + name + '">' + options.map(function (o) { return '<option value="' + P.esc(o[0]) + '"' + (String(o[0]) === String(selected) ? ' selected' : '') + '>' + P.esc(o[1]) + '</option>'; }).join('') + '</select>';
  };
  P.switch = function (on, cls) { return '<button class="switch ' + (cls || '') + (on ? ' on' : '') + '" type="button"></button>'; };
  P.searchInput = function (placeholder, w) { return '<div class="input ' + (w || 'w-sm') + '">' + P.icon('search') + '<input class="js-q" placeholder="' + placeholder + '"></div>'; };

  /* ---------- 菜单 / 路由 ---------- */
  P.MENU = [
    { label: '概览', items: [{ key: 'dashboard', title: '仪表盘', icon: 'dashboard', path: '/dashboard' }] },
    { label: '资源管理', items: [
      { key: 'servers', title: '服务器管理', icon: 'server', path: '/servers' },
      { key: 'domains', title: '域名管理', icon: 'globe', path: '/domains' },
      { key: 'dns', title: 'DNS 服务商', icon: 'cloud', path: '/dns-providers' }] },
    { label: '证书管理', items: [
      { key: 'certs', title: '证书列表', icon: 'shield', path: '/certificates' },
      { key: 'issue', title: '证书申请', icon: 'award', path: '/certificates/apply' },
      { key: 'deployments', title: '部署记录', icon: 'layers', path: '/deployments' }] },
    { label: '自动化管理', items: [
      { key: 'tasks', title: '任务管理', icon: 'list-checks', path: '/tasks' },
      { key: 'renewal', title: '自动续期配置', icon: 'refresh', path: '/automation/renewal' },
      { key: 'schedules', title: '定时任务', icon: 'calendar', path: '/automation/schedules' },
      { key: 'failed', title: '失败任务', icon: 'alert-triangle', path: '/tasks?status=FAILED', badge: 4 }] },
    { label: '监控告警', items: [
      { key: 'expiry', title: '证书到期监控', icon: 'clock', path: '/monitoring/expiry' },
      { key: 'server-mon', title: '服务器状态监控', icon: 'activity', path: '/monitoring/servers' },
      { key: 'https', title: 'HTTPS 健康检查', icon: 'gauge', path: '/monitoring/https' },
      { key: 'alerts', title: '告警记录', icon: 'bell', path: '/monitoring/alerts' }] },
    { label: '日志管理', items: [
      { key: 'oplogs', title: '系统操作日志', icon: 'file-text', path: '/logs/operations' },
      { key: 'tasklogs', title: '任务执行日志', icon: 'terminal', path: '/logs/tasks' },
      { key: 'deploylogs', title: '部署日志', icon: 'layers', path: '/logs/deployments' }] },
    { label: '系统管理', items: [
      { key: 'users', title: '用户管理', icon: 'users', path: '/system/users' },
      { key: 'roles', title: '角色管理', icon: 'id-card', path: '/system/roles' },
      { key: 'perms', title: '权限管理', icon: 'sitemap', path: '/system/permissions' },
      { key: 'settings', title: '系统配置', icon: 'settings', path: '/system/settings' },
      { key: 'notify', title: '通知配置', icon: 'message', path: '/system/notifications' }] }
  ];
  P.menuItem = function (key) { for (var i = 0; i < P.MENU.length; i++) for (var j = 0; j < P.MENU[i].items.length; j++) if (P.MENU[i].items[j].key === key) return P.MENU[i].items[j]; return null; };

  P.routes = {};
  P.route = function (pattern, cfg) { P.routes[pattern] = cfg; };
  function match(path) {
    var parts = path.split('/').filter(Boolean), best = null;
    for (var pat in P.routes) {
      var pp = pat.split('/').filter(Boolean);
      if (pp.length !== parts.length) continue;
      var params = {}, ok = true, dyn = 0;
      pp.forEach(function (seg, i) {
        if (seg.charAt(0) === ':') { params[seg.slice(1)] = decodeURIComponent(parts[i]); dyn++; }
        else if (seg !== parts[i]) ok = false;
      });
      // 静态段越多的模式优先级越高，避免 /certificates/apply 被 /certificates/:id 抢占
      if (ok && (!best || dyn < best.dyn)) best = { cfg: P.routes[pat], params: params, dyn: dyn };
    }
    return best;
  }
  P.go = function (path) { if (location.hash === '#' + path) P.render(); else location.hash = path; };

  var page = $('#page'), crumbs = $('#crumbs');
  P.render = function () {
    var h = location.hash.replace(/^#/, '') || '/dashboard';
    var path = h.split('?')[0], q = {};
    (h.split('?')[1] || '').split('&').forEach(function (kv) { if (!kv) return; var p = kv.split('='); q[decodeURIComponent(p[0])] = decodeURIComponent(p[1] || ''); });
    P.closePop(); P.closeModal(); P.closeDrawer();
    document.body.classList.toggle('login-mode', path === '/login');
    var m = match(path), cfg = m && m.cfg;
    if (!cfg) { page.innerHTML = P.frame('', P.empty('页面不存在', path)); return; }
    var item = P.menuItem(cfg.menuKey) || (function () { for (var i = 0; i < P.MENU.length; i++) for (var j = 0; j < P.MENU[i].items.length; j++) if (P.MENU[i].items[j].path === path) return P.MENU[i].items[j]; return null; })();
    var group = '';
    P.MENU.forEach(function (g) { if (g.items.indexOf(item) >= 0) group = g.label; });
    $$('.mi').forEach(function (mi) { mi.classList.toggle('active', !!item && mi.dataset.key === item.key); });
    var title = typeof cfg.title === 'function' ? cfg.title(m.params) : cfg.title;
    crumbs.innerHTML = '<span>' + (group || 'CSCM') + '</span><span class="sep">/</span><b>' + title + '</b>';
    document.title = title + ' · CSCM 证书集中管理平台';
    page.innerHTML = '';
    cfg.render(page, m.params, q);
    // 无页头的页面（如仪表盘）：主体独占整个主区
    page.classList.toggle('no-head', !page.querySelector(':scope > .pg-head'));
  };

  /* ---------- 外壳初始化 ---------- */
  function shell() {
    var menu = $('#menu'), html = '';
    P.MENU.forEach(function (g) {
      html += '<div class="menu-label">' + g.label + '</div>' + g.items.map(function (it) {
        return '<a class="mi" data-key="' + it.key + '" data-path="' + it.path + '" href="#' + it.path + '" title="' + it.title + '">' + P.icon(it.icon) + '<span>' + it.title + '</span>' + (it.badge ? '<span class="mi-badge">' + it.badge + '</span>' : '') + '</a>';
      }).join('');
    });
    menu.innerHTML = html;
    $('#sideFoot').innerHTML = '<div class="side-status"><div class="ss-head"><span class="dot dot-green pulse"></span>调度服务正常</div><div class="ss-row"><span>Celery 队列</span><b>3 / 3 在线</b></div><div class="ss-row"><span>上次续期检查</span><b>今日 03:17</b></div><div class="ss-row"><span>Certbot</span><b>v5.10.0</b></div></div>';

    $('#collapseBtn').onclick = function () { $('#app').classList.toggle('mini'); };
    $('#helpBtn').onclick = function (e) { e.stopPropagation(); P.modal({ width: 'w-sm', title: '关于本原型', body:
      '<div style="display:flex;gap:14px;align-items:center;margin-bottom:14px"><div class="brand-logo" style="width:48px;height:48px;font-size:15px">CS</div><div><div style="font-weight:750;font-size:16px">CSCM 高保真原型 V2.0</div><div class="muted" style="font-size:12.5px">多服务器 SSL/TLS 证书集中管理平台</div></div></div>' +
      P.notice('info', '说明', '本原型为纯静态演示，所有数据均为虚构（example.com 等保留域名），操作结果为模拟效果，用于确认信息架构、页面布局与视觉风格。设计说明见 <b>docs/</b> 文档中心。') +
      '<div style="margin-top:14px;font-size:12.5px;color:var(--t2);line-height:1.8">· 左侧菜单覆盖设计文档全部 7 个分组 23 个页面<br>· 仪表盘、证书详情、申请向导、任务详情为主要评审页面<br>· 演示时间冻结在 2026-11-30 10:30，保证状态稳定</div>', foot: '<button class="btn btn-primary" data-close>知道了</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; } }); };
    $('#bellBtn').onclick = function (e) { e.stopPropagation(); var open = !pop.hidden; P.closePop(); if (open) return; this.classList.add('active'); P.popover(this, bellHtml(), { width: 'w-xl', onOpen: bellBind }); };
    $('#createBtn').onclick = function (e) { e.stopPropagation(); var open = !pop.hidden; P.closePop(); if (open) return; this.classList.add('active');
      P.popover(this, '<div class="pop-head">新建</div>' + [['addServer', 'server', '服务器', '/servers?new=1'], ['addDomain', 'globe', '域名', '/domains?new=1'], ['addDns', 'cloud', 'DNS 服务商', '/dns-providers?new=1'], ['issue', 'award', '申请证书', '/certificates/apply']].map(function (a) { return '<a class="pop-item" href="#' + a[3] + '">' + P.icon(a[1]) + a[2] + '</a>'; }).join(''), { width: 'w' }); };
    $('#userBtn').onclick = function (e) { e.stopPropagation(); var open = !pop.hidden; P.closePop(); if (open) return;
      P.popover(this, '<div style="padding:10px 11px 8px;display:flex;gap:10px;align-items:center;border-bottom:1px solid var(--border);margin-bottom:5px"><div class="avatar">林</div><div><div style="font-weight:700;font-size:13.5px">林晓</div><div style="font-size:12px;color:var(--t3)">超级管理员 · linxiao@example.com</div></div></div>' +
        [['个人资料', 'user', null], ['修改密码', 'key', null], ['退出登录', 'logout', 'danger']].map(function (a) { return '<div class="pop-item ' + (a[2] || '') + '" data-u="' + a[0] + '">' + P.icon(a[1]) + a[0] + '</div>'; }).join(''), { width: 'w', onOpen: function (p) { $$('[data-u]', p).forEach(function (el) { el.onclick = function () { P.closePop(); if (el.dataset.u === '退出登录') P.go('/login'); else P.toast('info', el.dataset.u, '原型中未实现，正式版沿用框架的用户中心'); }; }); } }); };

    var search = $('#globalSearch');
    search.onclick = function (e) { e.stopPropagation(); var open = pop.hidden ? false : pop.dataset.kind === 'search'; P.closePop(); if (open) return;
      search.classList.add('open'); pop.dataset.kind = 'search';
      P.popover(search, '<div class="input" style="margin:6px;width:340px">' + P.icon('search') + '<input id="gsInput" placeholder="搜索服务器、域名、证书、任务编号…"><kbd>Esc</kbd></div><div id="gsResult" style="max-height:360px;overflow:auto;min-height:60px"></div>', { align: 'left', width: 'w-xl', onOpen: function (p) {
        var inp = $('#gsInput', p), res = $('#gsResult', p);
        function run() {
          var v = inp.value.trim().toLowerCase(), out = '';
          var push = function (title, rows) { if (!rows.length) return; out += '<div class="pop-head">' + title + '</div>' + rows.map(function (r) { return '<a class="pop-item" href="#' + r[0] + '"><span class="ticon bg-' + r[3] + '">' + P.icon(r[2]) + '</span><span style="flex:1;min-width:0"><div class="ellipsis" style="font-weight:600">' + P.esc(r[1]) + '</div><div class="ellipsis muted" style="font-size:11.5px">' + P.esc(r[4] || '') + '</div></span></a>'; }).join(''); };
          if (!v) out = '<div style="padding:22px;text-align:center;color:var(--t3);font-size:12.5px">输入关键词，例如 <b>api</b>、<b>example.cn</b>、<b>T-20261130</b></div>';
          else {
            push('服务器', D.servers.filter(function (s) { return (s.name + s.host + s.user).toLowerCase().indexOf(v) >= 0; }).map(function (s) { return ['/servers/' + s.id, s.name, 'server', 'blue', s.host]; }));
            push('域名', D.domains.filter(function (d) { return d.name.toLowerCase().indexOf(v) >= 0; }).map(function (d) { return ['/domains', d.name, 'globe', 'cyan', '解析 ' + d.recordValue]; }));
            push('证书', D.certs.filter(function (c) { return (c.name + c.primary + c.sans.join(' ')).toLowerCase().indexOf(v) >= 0; }).map(function (c) { return ['/certificates/' + c.id, c.name, 'shield-check', 'violet', c.primary]; }));
            push('任务', D.tasks.filter(function (t) { return (t.no + t.name).toLowerCase().indexOf(v) >= 0; }).slice(0, 5).map(function (t) { return ['/tasks/' + t.id, t.no, 'hash', 'gray', t.name]; }));
            if (!out) out = '<div style="padding:22px;text-align:center;color:var(--t3);font-size:12.5px">没有匹配的结果</div>';
          }
          res.innerHTML = out;
        }
        inp.oninput = run; inp.onkeydown = function (e) { if (e.key === 'Escape') P.closePop(); }; run(); setTimeout(function () { inp.focus(); }, 30);
      } });
    };
    document.addEventListener('click', function (e) { if (!e.target.closest('#pop') && !e.target.closest('#bellBtn') && !e.target.closest('#createBtn') && !e.target.closest('#userBtn') && !e.target.closest('#globalSearch')) P.closePop(); });
    document.addEventListener('keydown', function (e) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); $('#globalSearch').click(); }
      if (e.key === 'Escape') { if (!pop.hidden) P.closePop(); else if (!modalWrap.hidden) P.closeModal(); else if (!drawer.hidden) P.closeDrawer(); }
    });
    // 页面内所有 [data-go] 统一走事件委托：点击即跳转（内部按钮 / 开关 / 行操作不触发）
    page.addEventListener('click', function (e) {
      var g = e.target.closest('[data-go]');
      if (!g || !page.contains(g)) return;
      if (e.target.closest('[data-act],[data-x],[data-retry],[data-tab],.switch,.cbx,button:not([data-go]),a[href],input,select,textarea')) return;
      P.go(g.dataset.go);
    });
    window.addEventListener('hashchange', P.render);
    // 视口尺寸变化：页面按固定高度铺满，重绘一次以重新计算图表宽度与行轨道（弹层打开时不动）
    var rt; window.addEventListener('resize', function () { clearTimeout(rt); rt = setTimeout(function () { if (modalWrap.hidden && drawer.hidden) P.render(); }, 160); });
    P.render();
  }

  function bellHtml() {
    var open = D.alerts.filter(function (a) { return a.status !== 'RESOLVED'; });
    return '<div class="pop-head"><span>告警通知 <span class="tag tag-rose">' + open.length + ' 条未处理</span></span><a class="link" href="#/monitoring/alerts" style="font-weight:600;font-size:12px">查看全部</a></div>' +
      open.slice(0, 5).map(function (a) { return '<a class="pop-item" href="#/monitoring/alerts" style="align-items:flex-start"><span class="ticon bg-' + (a.level === 'CRITICAL' ? 'red' : 'amber') + '">' + P.icon('alert-triangle') + '</span><span style="flex:1;min-width:0"><span class="ellipsis" style="display:block;font-weight:600">' + P.esc(a.title) + '</span><span style="font-size:11.5px;color:var(--t3)">' + a.time + ' · ' + P.esc(a.target) + '</span></span></a>'; }).join('') +
      '<div class="pop-sep"></div><a class="pop-item" href="#/monitoring/alerts">' + P.icon('check-circle') + '全部标为已读</a>';
  }
  function bellBind(p) { var last = $$('.pop-item', p).pop(); if (last) last.onclick = function (e) { e.preventDefault(); P.closePop(); P.toast('success', '已全部标为已读'); }; }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', shell); else shell();
})(window.P);
