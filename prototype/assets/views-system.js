/* ============================================================
   视图：系统管理（用户 / 角色 / 权限 / 系统配置 / 通知）与登录页
   ============================================================ */
window.P = window.P || {};
(function (P) {
  'use strict';
  var D = P.DATA, icon = P.icon, pill = P.pill, M = P.M, $ = P.$, $$ = P.$$;

  /* ================= 用户 ================= */
  function userForm(u) {
    var isEdit = !!u;
    P.modal({
      width: 'w-lg', title: isEdit ? '编辑用户' : '新增用户', sub: '密码使用 Django 密码哈希算法存储，不支持找回明文',
      body: '<div class="form-grid">' +
        P.field('用户名', P.input('username', '登录账号', { value: u && u.username }), { req: true }) +
        P.field('姓名', P.input('name', '真实姓名', { value: u && u.name }), { req: true }) +
        P.field('邮箱', P.input('email', '用于接收通知', { value: u && u.email, type: 'email' })) +
        P.field('手机', P.input('phone', '可选')) +
        P.field('角色', '<div class="chips">' + D.roles.map(function (r, i) { return '<span class="chip' + (u && u.role === r.name || (!u && i === 3) ? ' active' : '') + '">' + r.name + '</span>'; }).join('') + '</div>', { full: true, req: true, hint: '可分配多个角色，权限取并集；超级管理员拥有全部权限' }) +
        P.field('初始密码', '<div class="input-group">' + P.input('pwd', '', { value: isEdit ? '' : 'Cscm@2026!x9', cls: 'mono', type: 'password' }) + '<span class="suffix"><span class="link">随机生成</span></span></div>', { hint: isEdit ? '留空表示不修改密码' : '至少 10 位，包含大小写字母、数字与符号' }) +
        P.field('状态', '<div class="radio-cards" id="ust"><div class="rc active"><b>启用</b><span>可正常登录</span></div><div class="rc"><b>禁用</b><span>禁止登录，保留记录</span></div></div>') +
        '</div>',
      foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>' + icon('check') + '保存</button>',
      onOpen: function (w) {
        $('[data-close]', w).onclick = P.closeModal;
        $$('.chip', w).forEach(function (c) { c.onclick = function () { c.classList.toggle('active'); }; });
        $$('#ust .rc', w).forEach(function (r) { r.onclick = function () { $$('#ust .rc', w).forEach(function (x) { x.classList.remove('active'); }); r.classList.add('active'); }; });
        $('[data-save]', w).onclick = function () { P.closeModal(); P.toast('success', isEdit ? '用户已更新' : '用户已创建', '密码已使用 Argon2 哈希存储'); if (P.currentList) P.currentList.refresh(); };
      }
    });
  }

  P.route('/system/users', {
    title: '用户管理', menuKey: 'users',
    render: function (el) {
      P.listPage(el, {
        title: '用户管理', desc: '多用户登录与权限管理；登录连续失败 5 次锁定 15 分钟，支持记录登录 IP',
        actions: '<a class="btn" href="#/logs/operations">' + icon('history') + '登录记录</a><button class="btn btn-primary" data-new>' + icon('plus') + '新增用户</button>',
        tabs: [{ key: 'ALL', label: '全部' }, { key: 'ENABLED', label: '启用' }, { key: 'DISABLED', label: '已禁用' }],
        toolbar: function () { return P.searchInput('搜索姓名、用户名、邮箱') + P.select('role', [['', '全部角色']].concat(D.roles.map(function (r) { return [r.name, r.name]; })), ''); },
        filter: function (u, st) { if (st.tab !== 'ALL' && u.status !== st.tab) return false; return !st.q || (u.name + u.username + u.email).toLowerCase().indexOf(st.q) >= 0; },
        rows: function () { return D.users; },
        columns: function () { return [
          { title: '用户', render: function (u) { return P.avatarName(u.name, '@' + u.username); } },
          { title: '角色', render: function (u) { return '<span class="tag ' + (u.role === '超级管理员' ? 'tag-rose' : u.role === '普通查看用户' ? 'tag-green' : 'tag-blue') + '">' + u.role + '</span>'; } },
          { title: '邮箱', render: function (u) { return '<span class="mono" style="font-size:12.5px;color:var(--t2)">' + u.email + '</span>'; } },
          { title: '状态', render: function (u) { return pill(M.USER, u.status); } },
          { title: '最后登录', render: function (u) { return '<span class="mono" style="font-size:12px">' + u.lastLogin + '</span><div class="sub mono">' + u.ip + '</div>'; } },
          { title: '创建时间', render: function (u) { return '<span class="mono" style="font-size:12px;color:var(--t2)">' + u.createdAt.slice(0, 10) + '</span>'; } },
          { title: '', tdCls: 'r', render: function (u) { return P.rowActions([{ act: 'edit', icon: 'edit', text: '编辑', cls: 'btn-soft' }, { act: 'reset', icon: 'key', tip: '重置密码' }, { act: 'more', icon: 'more' }]); } }
        ]; },
        onRow: function (u) { userForm(u); },
        acts: {
          edit: function (u) { userForm(u); },
          reset: function (u) { P.modal({ width: 'w-sm', title: '重置密码', sub: u.name + ' · ' + u.username, body: '<div class="mt">' + P.notice('warn', '敏感操作', '重置后原密码立即失效，该用户的登录会话将被强制退出。此操作会记录到操作日志。') + '</div><div class="mt">' + P.field('新密码', '<div class="input-group">' + P.input('np', '', { value: 'Qw7#mK2pZx', cls: 'mono' }) + '<span class="suffix"><span class="link">随机生成</span></span></div>') + '</div>', foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-ok>' + icon('check') + '确认重置</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-ok]', w).onclick = function () { P.closeModal(); P.toast('success', '密码已重置', u.name + ' 的登录会话已失效'); }; } }); },
          more: function (u) { P.modal({ width: 'w-sm', title: '用户操作', sub: u.name, body: '<div style="display:flex;flex-direction:column;gap:8px"><a class="btn" style="justify-content:flex-start" href="#/logs/operations">' + icon('file-text') + '查看操作记录</a><a class="btn" style="justify-content:flex-start" href="#/logs/operations">' + icon('history') + '查看登录记录</a><button class="btn" style="justify-content:flex-start" data-x="toggle">' + icon('pause') + (u.status === 'ENABLED' ? '禁用用户' : '启用用户') + '</button><button class="btn btn-danger" style="justify-content:flex-start" data-x="del">' + icon('trash') + '删除用户</button></div>', foot: '<button class="btn" data-close>关闭</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-x=toggle]', w).onclick = function () { P.closeModal(); P.toast('success', u.status === 'ENABLED' ? '用户已禁用' : '用户已启用', u.name); }; $('[data-x=del]', w).onclick = function () { P.closeModal(); P.confirm({ title: '删除用户', danger: true, okText: '确认删除', icon: 'trash', text: '将软删除用户 <b>' + u.name + '</b>（' + u.username + '），其操作日志予以保留。', onOk: function () { P.toast('success', '用户已删除', u.name); } }); }; } }); }
        },
        bind: function (root) { $('[data-new]', root).onclick = function () { userForm(null); }; }
      });
    }
  });

  /* ================= 角色 ================= */
  var ROLE_ICON = { super_admin: 'shield-check', sys_admin: 'settings', cert_admin: 'award', ops: 'server', viewer: 'eye' };
  function matrix(rid, compact) {
    var codes = D.rolePerms[rid] === 'all' ? null : D.rolePerms[rid];
    var head = '<thead><tr><th>模块 / 权限项</th><th style="width:64px;text-align:center">' + (compact ? '授权' : '允许') + '</th></tr></thead>';
    var body = D.permModules.map(function (m) {
      var rows = m.perms.map(function (p) {
        var on = codes ? codes.indexOf(p[0]) >= 0 : true;
        return '<tr><td style="padding-left:38px"><span class="mono" style="font-size:12px;color:var(--t2)">' + p[0] + '</span> <span style="margin-left:8px">' + p[1] + '</span></td><td><span class="cbx' + (on ? ' on' : '') + '"' + (rid === 'super_admin' ? ' data-lock="1"' : '') + '>' + icon('check') + '</span></td></tr>';
      }).join('');
      var allOn = m.perms.every(function (p) { return on(p[0]); });
      function on(code) { return codes ? codes.indexOf(code) >= 0 : true; }
      return '<tr class="group"><td>' + m.name + ' <span class="muted" style="font-weight:400;font-size:12px">· ' + m.perms.length + ' 项</span></td><td><span class="cbx' + (allOn ? ' on' : '') + '"' + (rid === 'super_admin' ? ' data-lock="1"' : '') + '>' + icon('check') + '</span></td></tr>' + rows;
    }).join('');
    return '<table class="perm-matrix">' + head + '<tbody>' + body + '</tbody></table>';
  }
  function rolePerms(r) {
    P.drawer({ width: 'w-lg', title: '<span class="tag" style="background:' + r.color + '22);color:' + r.color + '">' + r.code + '</span> ' + r.name + ' · 权限配置', sub: r.desc,
      body: (r.builtin ? P.notice('info', '内置角色', r.code === 'super_admin' ? '超级管理员始终拥有全部权限，不可修改' : '内置角色不可删除，但可以调整权限') : '') + '<div class="mt">' + matrix(r.code) + '</div>',
      foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>' + icon('check') + '保存</button>',
      onOpen: function (w) {
        $('[data-close]', w).onclick = P.closeDrawer;
        $('[data-save]', w).onclick = function () { P.closeDrawer(); P.toast('success', '角色权限已保存', r.name + ' · 变更已记录到操作日志'); };
        $$('.cbx:not([data-lock])', w).forEach(function (c) { c.onclick = function () { c.classList.toggle('on'); }; });
      } });
  }

  P.route('/system/roles', {
    title: '角色管理', menuKey: 'roles',
    render: function (el) {
      var cards = D.roles.map(function (r) {
        return '<div class="role-card" style="--rc:' + r.color + '33"><div class="role-top"><span class="role-ico" style="background:linear-gradient(135deg,' + r.color + ',' + r.color + 'bb)">' + icon(ROLE_ICON[r.code] || 'id-card') + '</span><div><div style="font-weight:750;font-size:15px;display:flex;gap:8px;align-items:center">' + r.name + (r.builtin ? '<span class="tag">内置</span>' : '') + '</div><div class="mono muted" style="font-size:12px">' + r.code + '</div></div></div>' +
          '<div class="role-desc">' + r.desc + '</div><div class="role-stats"><div><b>' + r.users + '</b><span>用户</span></div><div><b>' + r.perms + '</b><span>权限项</span></div></div>' +
          '<div style="display:flex;gap:6px"><button class="btn btn-sm btn-soft" data-act="perm" data-id="' + r.id + '">' + icon('sitemap') + '配置权限</button><button class="btn btn-sm" data-act="edit" data-id="' + r.id + '" ' + (r.builtin ? 'disabled' : '') + '>' + icon('edit') + '编辑</button></div></div>';
      }).join('');
      el.innerHTML = P.frame(P.pageHead('角色管理', '角色 → 权限（菜单 / API / 按钮共用同一权限串）；用户可拥有多个角色，权限取并集',
        '<button class="btn btn-primary" data-new>' + icon('plus') + '新增角色</button>'),
        '<div class="grid row-cards-5">' + cards + '</div>' +
        P.card('权限矩阵（全部角色）', (function () {
          var head = '<thead><tr><th>权限项</th>' + D.roles.map(function (r) { return '<th style="text-align:center;padding:0 8px"><span style="display:inline-flex;align-items:center;gap:5px;white-space:nowrap"><span class="dot" style="width:7px;height:7px;background:' + r.color + '"></span>' + r.name.slice(0, 4) + '</span></th>'; }).join('') + '</tr></thead>';
          var body = D.permModules.map(function (m) { return '<tr class="group"><td>' + m.name + '</td>' + D.roles.map(function () { return '<td></td>'; }).join('') + '</tr>' + m.perms.map(function (p) { return '<tr><td style="padding-left:38px"><span class="mono" style="font-size:12px;color:var(--t2)">' + p[0] + '</span> <span style="margin-left:8px">' + p[1] + '</span></td>' + D.roles.map(function (r) { var codes = D.rolePerms[r.code]; var on = codes === 'all' || codes.indexOf(p[0]) >= 0; return '<td><span class="cbx' + (on ? ' on' : '') + '"' + (r.code === 'super_admin' ? ' data-lock="1"' : '') + '>' + icon('check') + '</span></td>'; }).join('') + '</tr>'; }).join(''); }).join('');
          return '<div class="tbl-wrap"><table class="perm-matrix">' + head + '<tbody>' + body + '</tbody></table></div><div class="mt">' + P.notice('info', '权限标识规则', '采用 <b>app:resource:action</b> 三段式，例如 <b>cert:certificate:issue</b>；菜单、API 与页面按钮共用同一权限串，前端按钮与后端接口同时校验。') + '</div>';
        })(), { icon: 'sitemap', sub: '矩阵区内部滚动，表头吸顶' }), 'lay-auto-1fr');
      $$('[data-act]', el).forEach(function (b) { b.onclick = function () { var r = D.roles.filter(function (x) { return x.id === Number(b.dataset.id); })[0]; if (b.dataset.act === 'perm') rolePerms(r); else P.toast('info', '编辑角色', r.name); }; });
      $$('.cbx:not([data-lock])', el).forEach(function (c) { c.onclick = function () { c.classList.toggle('on'); P.toast('success', '权限已更新', '变更立即生效并记录到操作日志'); }; });
      $('[data-new]', el).onclick = function () { P.modal({ width: 'w-sm', title: '新增角色', body: '<div class="form-grid" style="grid-template-columns:1fr">' + P.field('角色名称', P.input('n', '如 发布管理员'), { req: true }) + P.field('角色编码', P.input('c', '如 release_admin（唯一）', { cls: 'mono' }), { req: true }) + P.field('描述', '<textarea class="ftextarea" placeholder="角色职责说明"></textarea>') + '</div>', foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>创建并配置权限</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-save]', w).onclick = function () { P.closeModal(); P.toast('success', '角色已创建', '请继续配置权限'); }; } }); };
    }
  });

  /* ================= 权限 ================= */
  P.route('/system/permissions', {
    title: '权限管理', menuKey: 'perms',
    render: function (el) {
      var mod = 0;
      el.innerHTML = P.frame(P.pageHead('权限管理', '菜单、API 与操作按钮统一登记为权限项；新增功能时先登记权限，再分配给角色',
        '<button class="btn" data-x="sync">' + icon('refresh') + '从代码同步</button><button class="btn btn-primary" data-new>' + icon('plus') + '新增权限</button>'),
        '<div class="settings-nav" id="modNav">' +
        D.permModules.map(function (m, i) { return '<div class="settings-nav item' + (i === 0 ? ' active' : '') + '" data-m="' + i + '"><span style="width:16px;text-align:center">' + icon(m.name === '仪表盘' ? 'dashboard' : m.name === '服务器' ? 'server' : m.name === '域名' ? 'globe' : m.name.indexOf('DNS') === 0 ? 'cloud' : m.name === '证书' ? 'shield' : m.name === '任务' ? 'list-checks' : m.name.indexOf('监控') === 0 ? 'activity' : m.name === '日志' ? 'file-text' : 'settings') + '</span>' + m.name + '<span class="tag" style="margin-left:auto">' + m.perms.length + '</span></div>'; }).join('') + '</div>' +
        '<section class="card" id="permTable"></section>', 'lay-nav');
      function paint() {
        var m = D.permModules[mod];
        $('#permTable', el).innerHTML = '<div class="card-head bordered"><div style="min-width:0"><h3 class="card-title">' + m.name + ' · 权限项</h3><div class="card-sub">共 ' + m.perms.length + ' 项 · 权限串前缀 app:resource:action</div></div></div><div class="card-body flush">' +
          P.table([
            { title: '权限标识', render: function (p) { return '<span class="tag tag-mono">' + p[0].replace(/:/g, ':<wbr>') + '</span>'; } },
            { title: '名称', render: function (p) { return '<b style="font-weight:600">' + p[1] + '</b>'; } },
            { title: '类型', render: function (p) { return p[0].indexOf('view') >= 0 ? '<span class="tag tag-blue">菜单 / 只读</span>' : p[0].indexOf('manage') >= 0 || p[0].indexOf('config') >= 0 ? '<span class="tag tag-violet">配置</span>' : '<span class="tag tag-amber">操作</span>'; } },
            { title: '已授权角色', render: function (p) { return '<div class="chips" style="flex-wrap:nowrap">' + D.roles.filter(function (r) { var c = D.rolePerms[r.code]; return c === 'all' || c.indexOf(p[0]) >= 0; }).map(function (r) { return '<span class="tag">' + r.name.slice(0, 4) + '</span>'; }).join('') + '</div>'; } },
            { title: '状态', render: function () { return '<span class="tag tag-green">启用</span>'; } },
            { title: '', tdCls: 'r', render: function () { return P.rowActions([{ act: 'edit', icon: 'edit' }]); } }
          ], m.perms.map(function (p, i) { return { id: i, 0: p[0], 1: p[1] }; }), { onRow: function () { P.toast('info', '编辑权限', '权限标识创建后不可修改，可调整名称与说明'); } }) + '</div>';
        $$('#permTable tr.clickable', el).forEach(function (tr) { tr.onclick = function () { P.toast('info', '编辑权限', '权限标识创建后不可修改，可调整名称与说明'); }; });
      }
      $$('#modNav .item', el).forEach(function (it) { it.onclick = function () { $$('#modNav .item', el).forEach(function (x) { x.classList.remove('active'); }); it.classList.add('active'); mod = Number(it.dataset.m); paint(); }; });
      $('[data-new]', el).onclick = function () { P.modal({ width: 'w-sm', title: '新增权限', body: '<div class="form-grid" style="grid-template-columns:1fr">' + P.field('所属模块', P.select('m', D.permModules.map(function (m) { return [m.name, m.name]; }))) + P.field('权限标识', P.input('code', 'cert:certificate:export', { cls: 'mono' }), { req: true, hint: '创建后不可修改；需与后端 rbac_permissions 声明一致' }) + P.field('名称', P.input('n', '导出证书'), { req: true }) + '</div>', foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>创建</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-save]', w).onclick = function () { P.closeModal(); P.toast('success', '权限已创建', '请在角色管理中授权'); }; } }); };
      $('[data-x=sync]', el).onclick = function () { P.toast('success', '已从代码同步', '扫描 views 中声明的 rbac_permissions，未发现新增权限'); };
      paint();
    }
  });

  /* ================= 系统配置 ================= */
  var SECTIONS = [
    { key: 'general', icon: 'settings', title: '基本设置', desc: '平台名称、时区与展示偏好', fields: [['平台名称', 'platformName'], ['时区', 'timezone'], ['每页条数', 'itemsPerPage'], ['会话超时（分钟）', 'sessionTimeout'], ['到期预警阈值（天）', 'alertBeforeDays']] },
    { key: 'acme', icon: 'award', title: 'ACME 与证书', desc: "Let's Encrypt 环境、账户与密钥参数", fields: [['默认 ACME 环境', 'environment'], ['ACME 账户邮箱', 'email'], ['私钥类型', 'keyType'], ['DNS 传播等待（秒）', 'propagation'], ['Staging 账户', 'stagingAccount'], ['Production 账户', 'prodAccount']] },
    { key: 'storage', icon: 'database', title: '存储与备份', desc: 'Certbot 目录、版本保留与备份位置', fields: [['Certbot 配置目录', 'configDir'], ['工作目录', 'workDir'], ['日志目录', 'logsDir'], ['保留历史版本数', 'keepReleases'], ['备份目录', 'backupDir']] },
    { key: 'deploy', icon: 'send', title: '部署策略', desc: '并发、健康检查与回滚策略', fields: [['并发部署任务上限', 'maxConcurrent'], ['单服务器并发上限', 'perServer'], ['健康检查重试次数', 'healthRetries'], ['健康检查间隔（秒）', 'healthInterval'], ['失败自动回滚', 'autoRollback'], ['上传后校验 SHA-256', 'verifyChecksum']] },
    { key: 'ssh', icon: 'key', title: 'SSH 连接', desc: '连接超时、Host Key 策略与认证方式', fields: [['连接超时（秒）', 'connectTimeout'], ['命令超时（秒）', 'commandTimeout'], ['Host Key 策略', 'hostKeyPolicy'], ['认证方式', 'authMethod']] },
    { key: 'security', icon: 'lock', title: '安全与审计', desc: '登录保护、密码策略与日志保留', fields: [['登录失败锁定次数', 'loginMaxFailed'], ['锁定时长（分钟）', 'lockMinutes'], ['密码最小长度', 'passwordMinLen'], ['日志保留天数', 'logRetention'], ['操作审计', 'auditEnabled']] }
  ];
  P.route('/system/settings', {
    title: '系统配置', menuKey: 'settings',
    render: function (el) {
      var cur = 0;
      el.innerHTML = P.frame(P.pageHead('系统配置', '敏感配置项加密存储；修改需二次确认并记录操作日志', '<button class="btn btn-primary" data-x="save">' + icon('check') + '保存修改</button>'),
        '<div class="settings-nav" id="setNav">' + SECTIONS.map(function (s, i) { return '<div class="item' + (i === 0 ? ' active' : '') + '" data-i="' + i + '">' + icon(s.icon) + s.title + '</div>'; }).join('') + '</div><section class="card" id="setBody"></section>', 'lay-nav');
      function field(label, key, val) {
        var bool = typeof val === 'boolean';
        if (bool) return '<div class="switch-row"><div><b>' + label + '</b><span>' + (val ? '已开启' : '已关闭') + '</span></div>' + P.switch(val) + '</div>';
        var isPath = /^\/|^[a-z]+:\/\//.test(String(val)) || key.indexOf('Dir') >= 0;
        var sensitive = /Account/.test(label);
        return P.field(label, P.input(key, '', { value: val, cls: (isPath || sensitive) ? 'mono' : '' }), sensitive ? { hint: '账户信息不包含私钥；ACME 账户私钥保存在 Certbot 配置目录' } : {});
      }
      function paint() {
        var s = SECTIONS[cur], cfg = D.settings[s.key];
        $('#setBody', el).innerHTML = '<div class="card-body"><div class="setting-section"><div class="setting-title">' + icon(s.icon) + s.title + '</div><div class="setting-desc">' + s.desc + '</div><div class="form-grid">' + s.fields.map(function (f, i) { return field(f[0], f[1], cfg[f[1]]); }).join('') + '</div></div>' +
          '<div class="setting-section">' + P.notice('warn', '敏感配置修改需二次确认', 'ACME 环境、Host Key 策略、审计开关等配置在保存时需要二次确认，并自动记录操作人与变更前后值。') + '</div></div>';
        $$('.switch', el).forEach(function (sw) { sw.onclick = function (e) { e.stopPropagation(); sw.classList.toggle('on'); }; });
      }
      $$('#setNav .item', el).forEach(function (it) { it.onclick = function () { $$('#setNav .item', el).forEach(function (x) { x.classList.remove('active'); }); it.classList.add('active'); cur = Number(it.dataset.i); paint(); }; });
      $('[data-x=save]', el).onclick = function () { P.confirm({ title: '确认保存配置', text: '即将保存「' + SECTIONS[cur].title + '」的修改，变更将记录到操作日志。', okText: '确认保存', onOk: function () { P.toast('success', '配置已保存', SECTIONS[cur].title + ' 已更新'); } }); };
      paint();
    }
  });

  /* ================= 通知配置 ================= */
  var CH_META = { EMAIL: ['mail', 'SMTP 邮件', '#3d63f5', 'blue'], WECOM: ['message', '企业微信机器人', '#12b76a', 'green'], DINGTALK: ['message', '钉钉机器人', '#0ea5e9', 'cyan'], TELEGRAM: ['send', 'Telegram Bot', '#8b5cf6', 'violet'], INAPP: ['bell', '站内通知', '#f5a524', 'amber'] };
  P.route('/system/notifications', {
    title: '通知配置', menuKey: 'notify',
    render: function (el) {
      var cards = D.channels.map(function (c) {
        var m = CH_META[c.type];
        return '<div class="prov" style="--pc:' + m[2] + '"><div class="prov-top"><span class="prov-logo" style="background:' + m[2] + '">' + icon(m[0]) + '</span><div style="flex:1;min-width:0"><div class="prov-name" style="display:flex;align-items:center;gap:8px">' + c.name + ' <span class="pill pill-' + (c.enabled ? 'green' : 'gray') + '"><span class="dot"></span>' + (c.enabled ? '已启用' : '已停用') + '</span></div><div class="prov-meta"><span class="mono">' + c.type + '</span></div></div>' + P.switch(c.enabled) + '</div>' +
          '<div class="prov-rows">' + P.kvRow('配置', '<span class="mono">' + c.config + '</span>') + P.kvRow('接收人', c.to) + P.kvRow('最低通知级别', '<span class="tag ' + (c.minLevel === 'CRITICAL' ? 'tag-rose' : c.minLevel === 'WARN' ? 'tag-amber' : 'tag-blue') + '">' + c.minLevel + '</span>') + P.kvRow('最近发送', c.lastSent === '-' ? '—' : '<span class="mono">' + c.lastSent.slice(5) + '</span> ' + pill(M.RESULT, c.lastResult)) + '</div>' +
          '<div class="prov-foot"><button class="btn btn-sm btn-soft" data-act="test" data-id="' + c.id + '">' + icon('send') + '发送测试</button><button class="btn btn-sm" data-act="edit" data-id="' + c.id + '">' + icon('edit') + '编辑</button><button class="btn btn-sm" style="margin-left:auto" data-act="log" data-id="' + c.id + '">' + icon('history') + '记录</button></div></div>';
      }).join('');
      el.innerHTML = P.frame(P.pageHead('通知配置', '告警按级别路由到已启用的渠道；通知失败自动重试 3 次，站内通知始终可用',
        '<button class="btn" data-x="digest">' + icon('file-text') + '发送每日汇总</button><button class="btn btn-primary" data-new>' + icon('plus') + '新增渠道</button>'),
        '<div class="scroll-area"><div class="prov-grid">' + cards + '</div></div>' +
        '<div class="grid g-2">' +
        P.card('告警路由规则', P.table([
          { title: '告警级别', render: function (r) { return pill(M.SEV, r[0]); } },
          { title: '通知渠道', render: function (r) { return '<div class="chips" style="flex-wrap:nowrap">' + r[1].map(function (c) { return '<span class="tag">' + icon(CH_META[c][0]) + CH_META[c][1].replace('机器人', '') + '</span>'; }).join('') + '</div>'; } },
          { title: '静默 / 去重', render: function (r) { return '<span class="muted" style="font-size:12.5px">' + r[2] + '</span>'; } }
        ], [['CRITICAL', ['INAPP', 'WECOM', 'EMAIL'], '同一对象 1 小时内合并'], ['WARN', ['INAPP', 'WECOM'], '同一对象 4 小时内合并'], ['INFO', ['INAPP'], '仅站内，不推送']].map(function (r, i) { return { id: i, 0: r[0], 1: r[1], 2: r[2] }; }), { onRow: null }), { icon: 'sitemap', sub: '恢复通知：对象恢复正常时按原渠道发送一次', flush: true }) +
        P.card('最近通知记录', '<div class="list">' + [['10:29', '告警通知：pay.example.com 严重警告', '企业微信 · 邮件 · 站内', 'SUCCESS'], ['10:29', '告警通知：mail.example.com 续期失败', '企业微信 · 邮件 · 站内', 'SUCCESS'], ['09:00', '每日告警汇总（3 条未处理）', '邮件', 'SUCCESS'], ['03:19', '告警通知：docs.example.com 部署失败', '企业微信 · 站内', 'SUCCESS']].map(function (l) { return '<div class="li" style="cursor:default"><span class="ticon bg-' + (l[3] === 'SUCCESS' ? 'green' : 'red') + '">' + icon(l[3] === 'SUCCESS' ? 'check-circle' : 'x-circle') + '</span><div class="li-body"><div class="li-title">' + l[1] + '</div><div class="li-desc">' + l[2] + '</div></div><span class="li-meta">' + l[0] + '</span></div>'; }).join('') + '</div>', { icon: 'history', flush: true }) +
        '</div>', 'lay-1fr-auto');
      $$('[data-act]', el).forEach(function (b) { b.onclick = function () {
        var c = D.channels.filter(function (x) { return x.id === Number(b.dataset.id); })[0];
        if (b.dataset.act === 'test') P.simulate([{ label: '渲染测试消息', meta: c.name }, { label: c.enabled ? '发送到 ' + c.to.split('，')[0].slice(0, 22) : '渠道已停用', failMeta: '渠道未启用' }, { label: '确认送达', failMeta: '超时' }], { title: '发送测试通知', sub: c.name, failAt: c.enabled ? null : 1, failText: '请先启用该渠道并完成配置', doneText: '测试消息已发送，请查收' });
        else if (b.dataset.act === 'edit') P.modal({ width: 'w-sm', title: '编辑通知渠道', sub: c.name, body: '<div class="form-grid" style="grid-template-columns:1fr">' + P.field('渠道名称', P.input('n', '', { value: c.name })) + P.field('配置', P.input('cfg', '', { value: c.config.replace(/\*{4}\w+/, '****'), cls: 'mono' }), { hint: 'Webhook / SMTP 密码等敏感信息加密存储' }) + P.field('接收人', P.input('to', '', { value: c.to })) + P.field('最低通知级别', P.select('lv', [['INFO', '提示及以上'], ['WARN', '警告及以上'], ['CRITICAL', '仅严重']], c.minLevel)) + '</div>', foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>保存</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-save]', w).onclick = function () { P.closeModal(); P.toast('success', '渠道已更新', c.name); }; } });
        else P.modal({ width: 'w-sm', title: '通知记录', sub: c.name, body: P.table([{ title: '时间', render: function (r) { return '<span class="mono" style="font-size:12px">' + r[0] + '</span>'; } }, { title: '内容', render: function (r) { return r[1]; } }, { title: '结果', render: function (r) { return pill(M.RESULT, r[2]); } }], [['2026-11-30 10:29', 'pay.example.com 严重警告', 'SUCCESS'], ['2026-11-29 03:41', 'mail.example.com 续期失败', 'SUCCESS'], ['2026-11-29 03:19', 'docs.example.com 部署失败', 'SUCCESS']].map(function (r, i) { return { id: i, 0: r[0], 1: r[1], 2: r[2] }; })), foot: '<button class="btn" data-close>关闭</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; } });
      }; });
      $$('.switch', el).forEach(function (s) { s.onclick = function (e) { e.stopPropagation(); s.classList.toggle('on'); P.toast('success', '渠道状态已更新'); }; });
      $('[data-new]', el).onclick = function () { P.modal({ width: 'w-sm', title: '新增通知渠道', body: '<div class="form-grid" style="grid-template-columns:1fr">' + P.field('渠道类型', P.select('t', Object.keys(CH_META).map(function (k) { return [k, CH_META[k][1]]; }))) + P.field('渠道名称', P.input('n', ''), { req: true }) + P.field('配置', '<textarea class="ftextarea mono" placeholder="Webhook 地址 / SMTP 参数"></textarea>', { req: true }) + '</div>', foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>创建</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-save]', w).onclick = function () { P.closeModal(); P.toast('success', '渠道已创建', '请发送测试消息验证配置'); }; } }); };
      $('[data-x=digest]', el).onclick = function () { P.taskToast('每日告警汇总', 'T-20261130-0045'); };
    }
  });

  /* ================= 登录页 ================= */
  P.route('/login', {
    title: '登录',
    render: function (el) {
      el.innerHTML = '<div class="login"><div class="login-brand"><div class="login-logo"><div class="brand-logo">CS</div>CSCM</div>' +
        '<div class="login-slogan">一个平台，管好每台服务器上的<br><span>每一张 HTTPS 证书</span></div>' +
        '<div class="login-feats">' + [['shield-check', '自动申请 · Let\'s Encrypt'], ['refresh', '自动续期 · Certbot'], ['send', '安全分发 · SSH'], ['activity', '到期监控 · 异常告警']].map(function (f) { return '<div class="login-feat">' + icon(f[0]) + f[1] + '</div>'; }).join('') + '</div>' +
        '<div class="login-foot-brand">V2.0 · Centralized SSL Certificate Management</div></div>' +
        '<div class="login-form-side"><div class="login-card"><h1>欢迎回来</h1><p class="lead">登录 CSCM 证书集中管理平台</p>' +
        '<form onsubmit="return false"><div class="form-grid" style="grid-template-columns:1fr;gap:14px">' +
        P.field('用户名', P.input('u', '请输入用户名', { value: 'linxiao' }), { req: true }) +
        P.field('密码', '<div class="input-group">' + P.input('p', '请输入密码', { type: 'password', value: '••••••••••' }) + '<span class="suffix"><span class="link">显示</span></span></div>', { req: true }) +
        P.field('验证码', '<div style="display:grid;grid-template-columns:1fr 110px;gap:8px">' + P.input('c', '请输入右侧字符') + '<div style="height:38px;border-radius:9px;background:linear-gradient(135deg,#edf1ff,#f3efff);display:flex;align-items:center;justify-content:center;font-family:var(--mono);font-weight:700;letter-spacing:3px;color:var(--p-strong);font-size:15px;user-select:none">7 K 4 M</div></div>') +
        '</div><div class="login-row" style="margin-top:14px"><label style="display:flex;align-items:center;gap:7px;cursor:pointer">' + P.switch(true, 'sm') + '记住我</label><a class="link">忘记密码？</a></div>' +
        '<button class="btn btn-lg btn-primary btn-block" data-login>' + icon('logout') + '登 录</button>' +
        '<div class="login-demo">' + P.notice('info', '原型演示', '任意账号密码均可进入，点击「登录」查看仪表盘。') + '</div></form>' +
        '<div class="login-foot">生产环境请使用 HTTPS 访问 · 连续 5 次登录失败将锁定 15 分钟</div></div></div></div>';
      $('[data-login]', el).onclick = function () { P.go('/dashboard'); P.toast('success', '登录成功', '欢迎回来，林晓 · 上次登录 2026-11-30 09:01 · 192.168.5.20'); };
    }
  });
})(window.P);
