/* ============================================================
   视图：资源管理（服务器 / 域名 / DNS 服务商）
   布局：列表页 = 页头 + 铺满的列表卡；详情页 = 页头 + 左右分栏；
         服务商页 = 卡片区（内部滚动）+ 说明行。内容区均不滚动
   ============================================================ */
window.P = window.P || {};
(function (P) {
  'use strict';
  var D = P.DATA, icon = P.icon, pill = P.pill, M = P.M, $ = P.$, $$ = P.$$;

  /* ================= 服务器 ================= */
  function providerLogo(p, size) { return '<span class="ncell-ico" style="background:' + p.color + ';color:#fff;font-weight:800;font-size:11px;' + (size ? 'width:' + size + 'px;height:' + size + 'px' : '') + '">' + p.short + '</span>'; }
  P.providerLogo = providerLogo;

  function serverForm(s) {
    var isEdit = !!s;
    P.modal({
      width: 'w-lg', title: isEdit ? '编辑服务器：' + s.name : '新增服务器',
      sub: '业务服务器只负责接收证书和重载 Nginx，无需安装 Certbot，也不保存 DNS 凭证',
      body: '<div class="form-grid">' +
        P.field('服务器名称', P.input('name', '如 gateway-01', { value: s && s.name }), { req: true, full: true }) +
        P.field('主机地址', P.input('host', 'IP 或主机名', { value: s && s.host, cls: 'mono' }), { req: true }) +
        P.field('SSH 端口', P.input('port', '22', { value: s ? s.port : 22, type: 'number' })) +
        P.field('SSH 用户', P.input('user', '专用部署用户', { value: s && s.user }), { req: true, hint: '每台服务器使用独立部署账号，仅允许执行证书部署相关操作' }) +
        P.field('操作系统', P.select('os', [['ubuntu', 'Ubuntu'], ['debian', 'Debian'], ['centos', 'CentOS / RHEL'], ['other', '其他 Linux']], s && s.osKind)) +
        P.field('SSH 私钥', '<div class="dropzone has">' + icon('key') + '<div style="flex:1"><b>deploy_' + P.esc(s ? s.name : 'server') + '_ed25519</b><div style="font-size:11.5px;opacity:.85">ed25519 · 指纹 SHA256:9xQ2…k3Lm · 已加密存储</div></div><span class="link">更换</span></div>', { full: true, hint: '私钥经平台主密钥加密后入库，不会返回前端、不会写入日志' }) +
        P.field('Host Key 指纹', '<div class="input-group">' + P.input('fp', '首次连接时获取并要求确认', { value: s && 'SHA256:9xQ2…k3Lm', cls: 'mono' }) + '<span class="suffix"><span class="link" id="fetchFp">获取</span></span></div>', { full: true, hint: '必须核对并确认指纹，指纹变化时拒绝连接（不可关闭该校验）' }) +
        P.field('Nginx 可执行文件', P.input('nginx', '/usr/sbin/nginx', { value: s && s.nginxPath, cls: 'mono' })) +
        P.field('证书部署目录', P.input('ssl', '/etc/nginx/ssl', { value: s && s.sslPath, cls: 'mono' }), { hint: '按 域名/releases/版本号/ 结构存放，current 软链指向当前版本' }) +
        P.field('备注', '<textarea class="ftextarea" name="remark" placeholder="用途、负责人等">' + P.esc(s && s.remark || '') + '</textarea>', { full: true }) +
        '</div><div style="margin-top:16px">' + P.notice('warn', '安全约束', '平台仅允许在服务器上执行 <b>nginx -t</b>、<b>nginx -s reload</b> 及证书目录内的文件操作；不提供任意 Shell 命令入口。') + '</div>',
      foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>' + icon('check') + '保存并测试连接</button>',
      onOpen: function (w) {
        $('[data-close]', w).onclick = P.closeModal;
        $('#fetchFp', w).onclick = function () { var i = $('input[name=fp]', w); i.value = 'SHA256:9xQ2vK7LmPqR8sT3uV5wX6yZ0aB1cD2e'; i.style.color = 'var(--green-text)'; P.toast('success', '已获取 Host Key 指纹', 'SHA256:9xQ2vK7LmPqR8sT3uV5wX6yZ0aB1cD2e（ed25519），请与服务器管理员核对'); };
        $('[data-save]', w).onclick = function () {
          var name = $('input[name=name]', w).value.trim();
          if (!name) { P.toast('error', '请填写服务器名称'); return; }
          P.closeModal();
          testConnection({ name: name, host: $('input[name=host]', w).value || '192.168.10.0', osKind: $('select[name=os]', w).value, port: $('input[name=port]', w).value || 22 }, function (failed) { if (!failed) P.toast('success', isEdit ? '服务器已更新' : '服务器已添加', name + ' · SSH 与 Nginx 检测通过'); if (P.currentList) P.currentList.refresh(); });
        };
      }
    });
  }

  function testConnection(s, onDone) {
    var off = s.ssh === 'OFFLINE';
    P.simulate([
      { label: '解析主机并建立 TCP 连接', meta: s.host + ':' + s.port, failMeta: '连接超时（10s）' },
      { label: '校验 SSH Host Key 指纹', meta: 'SHA256:9xQ2…k3Lm 匹配' },
      { label: '公钥认证', meta: 'ed25519 · ' + (s.user || 'cscm-deploy') },
      { label: '检测 Nginx', meta: s.nginxVer ? 'nginx/' + s.nginxVer : 'nginx/1.24.0' },
      { label: '检查证书目录权限', meta: s.dirPerm === 'WARN' ? '属主不一致' : (s.sslPath || '/etc/nginx/ssl') + ' 可写' },
      { label: '检查磁盘空间', meta: s.disk ? s.disk.used + 'G / ' + s.disk.total + 'G' : '38G / 200G' }
    ], { title: '测试 SSH 连接', sub: s.name + ' · ' + s.host, failAt: off ? 0 : null, failText: 'SSH 无法连接：请检查服务器是否在线、端口与防火墙策略', doneText: 'SSH 连接正常，Nginx 运行中', interval: 480, onDone: onDone });
  }

  P.route('/servers', {
    title: '服务器管理',
    render: function (el, params, q) {
      P.listPage(el, {
        title: '服务器管理', desc: '统一管理需要部署证书的业务服务器；SSH 凭证加密存储，Host Key 严格校验',
        actions: '<button class="btn" data-batch>' + icon('activity') + '批量检测</button><button class="btn btn-primary" data-new>' + icon('plus') + '新增服务器</button>',
        tabs: [{ key: 'ALL', label: '全部' }, { key: 'ONLINE', label: '在线' }, { key: 'OFFLINE', label: '离线', cls: 'danger' }, { key: 'DISABLED', label: '已禁用' }],
        tab: q.tab,
        toolbar: function () { return P.searchInput('搜索名称、IP、用户') + '<span class="spacer"></span><span class="muted" style="font-size:12.5px">' + icon('clock') + ' 最近全量检测 10:28</span>'; },
        filter: function (s, st) {
          if (st.tab === 'ONLINE' && s.ssh !== 'ONLINE') return false;
          if (st.tab === 'OFFLINE' && s.ssh !== 'OFFLINE') return false;
          if (st.tab === 'DISABLED' && s.status !== 'DISABLED') return false;
          return !st.q || (s.name + s.host + s.user + s.os).toLowerCase().indexOf(st.q) >= 0;
        },
        rows: function () { return D.servers; },
        rowCls: function (s) { return s.ssh === 'OFFLINE' ? 'hl-red' : ''; },
        columns: function () { return [
          { title: '服务器', render: function (s) { var o = P.OS[s.osKind]; return '<div class="ncell"><span class="ncell-ico" style="background:' + o[1] + ';color:' + o[3] + '">' + icon('server') + '</span><div><b>' + s.name + '</b><span class="sub">' + o[0] + (s.remark ? ' · ' + P.esc(s.remark) : '') + '</span></div></div>'; } },
          { title: '地址', render: function (s) { return '<span class="mono num">' + s.host + ':' + s.port + '</span>'; } },
          { title: 'SSH 用户', pri: 'md', render: function (s) { return '<span class="mono">' + s.user + '</span>'; } },
          { title: 'Nginx', render: function (s) { return '<div>' + pill(M.NGINX, s.nginx) + '<div class="sub" style="margin-top:4px">' + (s.ssh === 'ONLINE' ? 'v' + s.nginxVer : '—') + '</div></div>'; } },
          { title: 'SSH 状态', render: function (s) { return '<div>' + pill(M.SSH, s.ssh) + (s.latency != null ? '<div class="sub mono" style="margin-top:4px">' + s.latency + ' ms</div>' : '') + '</div>'; } },
          { title: '关联', render: function (s) { return '<div class="chips" style="flex-wrap:nowrap"><span class="tag tag-blue">' + P.domainsOfServer(s.id).length + ' 域名</span><span class="tag tag-violet">' + P.certsOfServer(s.id).length + ' 证书</span></div>'; } },
          { title: '最近检测', pri: 'xl', render: function (s) { return '<span class="mono" style="font-size:12px;color:var(--t2)">' + s.lastCheck.slice(5) + '</span>'; } },
          { title: '状态', render: function (s) { return pill(M.SRV, s.status); } },
          { title: '', tdCls: 'r', render: function (s) { return P.rowActions([{ act: 'test', icon: 'activity', text: '测试', cls: 'btn-soft' }, { act: 'edit', icon: 'edit' }, { act: 'more', icon: 'more' }]); } }
        ]; },
        onRow: function (s) { P.go('/servers/' + s.id); },
        acts: {
          test: function (s) { testConnection(s); },
          edit: function (s) { serverForm(s); },
          more: function (s) {
            P.modal({ width: 'w-sm', title: '服务器操作', sub: s.name, body: '<div style="display:flex;flex-direction:column;gap:8px">' +
              '<button class="btn" style="justify-content:flex-start" data-x="nginx">' + icon('layers') + '检查 Nginx 状态</button>' +
              '<button class="btn" style="justify-content:flex-start" data-x="disk">' + icon('hard-drive') + '检查磁盘空间</button>' +
              '<button class="btn" style="justify-content:flex-start" data-x="perm">' + icon('lock') + '检查证书目录权限</button>' +
              '<button class="btn" style="justify-content:flex-start" data-x="toggle">' + icon('pause') + (s.status === 'DISABLED' ? '启用服务器' : '禁用服务器') + '</button>' +
              '<button class="btn btn-danger" style="justify-content:flex-start" data-x="del">' + icon('trash') + '删除服务器</button></div>',
              foot: '<button class="btn" data-close>关闭</button>', onOpen: function (w) {
                $('[data-close]', w).onclick = P.closeModal;
                $$('[data-x]', w).forEach(function (b) { b.onclick = function () {
                  var x = b.dataset.x; P.closeModal();
                  if (x === 'nginx') P.simulate([{ label: '执行 nginx -t', meta: 'syntax is ok' }, { label: '读取运行状态', meta: 'active (running)' }, { label: '检查证书文件引用', meta: '3 个站点均存在' }], { title: 'Nginx 状态检查', sub: s.name });
                  else if (x === 'disk') P.simulate([{ label: '读取磁盘使用', meta: s.disk ? s.disk.used + 'G / ' + s.disk.total + 'G' : '服务器离线' }], { title: '磁盘空间检查', sub: s.name, failAt: s.disk ? null : 0, failText: '服务器离线，无法读取' });
                  else if (x === 'perm') P.simulate([{ label: '检查 ' + s.sslPath, meta: s.dirPerm === 'WARN' ? '属主为 root，部署用户不可写' : '可写' }], { title: '证书目录权限', sub: s.name, failAt: s.dirPerm === 'WARN' ? 0 : null, failText: '目录属主不是部署用户，请执行 chown -R ' + s.user + ' ' + s.sslPath });
                  else if (x === 'toggle') P.toast('success', s.status === 'DISABLED' ? '服务器已启用' : '服务器已禁用', '禁用后不会向该服务器下发部署任务');
                  else delServer(s);
                }; });
              } });
          }
        },
        bind: function (root) {
          $('[data-new]', root).onclick = function () { serverForm(null); };
          $('[data-batch]', root).onclick = function () { P.taskToast('服务器连接检测', 'T-20261130-0032'); };
        }
      });
      if (q.new) { history.replaceState(null, '', location.pathname + location.search + '#/servers'); serverForm(null); }
    }
  });

  function delServer(s) {
    var nd = P.domainsOfServer(s.id).length, nc = P.certsOfServer(s.id).length, blocked = nd || nc;
    P.confirm({ title: '删除服务器', danger: true, okText: '确认删除', icon: 'trash',
      text: '删除前已执行关联检查：' + (blocked ? '' : '未发现关联数据，可安全删除。'),
      extra: (blocked ? P.notice('danger', '存在关联，无法删除', '该服务器关联 <b>' + nd + '</b> 个域名、<b>' + nc + '</b> 张证书。请先迁移或删除关联的证书与域名，再执行删除。') : '') + '<div class="mt">' + P.kv([['服务器', s.name], ['地址', s.host + ':' + s.port, 'mono']]) + '</div>',
      onOk: function () { if (blocked) { P.toast('error', '删除被阻止', '服务器存在关联证书或域名'); } else P.toast('success', '服务器已删除'); } });
  }

  /* 服务器详情：页头（标题 + 操作）+ 左右分栏；左侧标签页内容区滚动，右侧健康检查 / 最近部署 */
  P.route('/servers/:id', {
    title: function (p) { var s = P.server(p.id); return s ? s.name : '服务器详情'; }, menuKey: 'servers',
    render: function (el, params) {
      var s = P.server(params.id); if (!s) { el.innerHTML = P.frame('', P.empty('服务器不存在')); return; }
      var o = P.OS[s.osKind], tab = 'overview';
      var head = P.pageHead('<span class="detail-ico sm" style="background:' + o[1] + ';color:' + o[3] + '">' + icon('server') + '</span>' + s.name + ' ' + pill(M.SRV, s.status),
        '<span class="mono">' + s.host + ':' + s.port + '</span> · SSH 用户 <b>' + s.user + '</b> · ' + o[0] + ' · Nginx ' + s.nginxVer + ' · 最近检测 ' + s.lastCheck,
        '<button class="btn" data-x="nginx">' + icon('layers') + 'Nginx 检测</button><button class="btn btn-primary" data-x="test">' + icon('activity') + '测试连接</button><button class="btn btn-icon" data-x="edit" title="编辑">' + icon('edit') + '</button><button class="btn btn-icon" data-x="more" title="更多">' + icon('more') + '</button>',
        { back: '/servers', backText: '服务器列表' });
      var checks = [['SSH 连接', s.ssh === 'ONLINE' ? 'ok' : 'fail', s.latency != null ? s.latency + ' ms' : '超时'], ['Host Key 校验', s.ssh === 'ONLINE' ? 'ok' : 'na', s.ssh === 'ONLINE' ? '匹配' : '—'], ['Nginx 运行', s.nginx === 'RUNNING' ? 'ok' : 'na', s.nginx === 'RUNNING' ? 'active' : '—'], ['磁盘空间', s.disk ? (s.disk.used / s.disk.total > 0.8 ? 'warn' : 'ok') : 'na', s.disk ? s.disk.used + 'G / ' + s.disk.total + 'G' : '—'], ['证书目录权限', s.dirPerm === 'OK' ? 'ok' : s.dirPerm === 'WARN' ? 'warn' : 'na', s.dirPerm === 'OK' ? '可写' : s.dirPerm === 'WARN' ? '属主异常' : '—']];
      var ds = P.deploysOfServer(s.id).slice(0, 8);
      var right = '<div class="col hold head-auto">' +
        P.card('健康检查', '<div class="chk">' + checks.map(function (c) { return '<div class="chk-row ' + c[1] + '">' + icon(c[1] === 'ok' ? 'check-circle' : c[1] === 'fail' ? 'x-circle' : c[1] === 'warn' ? 'alert-triangle' : 'info') + '<b>' + c[0] + '</b><span class="meta">' + c[2] + '</span></div>'; }).join('') + '</div><div class="mt"><button class="btn btn-block" data-x="test">' + icon('activity') + '立即检测</button></div>', { sub: '最近检测 ' + s.lastCheck, icon: 'activity' }) +
        P.card('最近部署', ds.length ? '<div class="tl">' + ds.map(function (d) { return '<div class="tl-item ' + (d.status === 'SUCCESS' ? 'ok' : d.status === 'ROLLED_BACK' ? 'warn' : 'fail') + '"><div class="tl-time">' + d.time + '</div><div class="tl-title">' + P.esc(P.cert(d.certId).name) + '</div><div class="tl-desc">' + pill(M.DEPLOY, d.status) + '</div></div>'; }).join('') + '</div>' : '<div class="muted" style="padding:10px 0;font-size:13px">暂无部署记录</div>', { icon: 'layers', link: { text: '部署记录', path: '/deployments' } }) + '</div>';
      el.innerHTML = P.frame(head, '<div class="detail-grid wide"><section class="card tab-card" id="srvTabs"></section>' + right + '</div>');
      var card = $('#srvTabs', el);
      var TABS = [['overview', '概览'], ['domains', '关联域名', P.domainsOfServer(s.id).length], ['certs', '关联证书', P.certsOfServer(s.id).length], ['deploys', '部署历史', P.deploysOfServer(s.id).length], ['checks', '检测记录']];
      function paint() {
        var isTable = tab !== 'overview';
        card.innerHTML = '<div class="tabs">' + P.tabsHtml(TABS, tab) + '</div><div class="tab-scroll' + (isTable ? ' flush' : '') + '">' + tabHtml() + '</div>';
        $$('.tab', card).forEach(function (t) { t.onclick = function () { tab = t.dataset.tab; paint(); }; });
        $$('tr.clickable', card).forEach(function (tr) { tr.onclick = function () { var id = Number(tr.dataset.row); if (tab === 'domains') P.go('/domains'); else if (tab === 'certs') P.go('/certificates/' + id); else if (tab === 'deploys') P.go('/deployments'); else P.go('/tasks/' + id); }; });
      }
      function tabHtml() {
        if (tab === 'overview') return P.kv([
          ['SSH 地址', s.host + ':' + s.port, 'mono'], ['SSH 用户', s.user, 'mono'],
          ['认证方式', '私钥 · deploy_' + s.name + '_ed25519'], ['私钥指纹', 'SHA256:9xQ2…k3Lm（已加密存储）', 'mono'],
          ['Host Key 指纹', 'SHA256:9xQ2…k3Lm', 'mono'], ['操作系统', o[0]],
          ['Nginx 路径', s.nginxPath, 'mono'], ['Nginx 版本', s.ssh === 'ONLINE' ? s.nginxVer : '—'],
          ['证书部署目录', s.sslPath, 'mono'], ['目录权限', s.dirPerm === 'OK' ? '正常' : s.dirPerm === 'WARN' ? '属主异常' : '未知'],
          ['磁盘使用', s.disk ? s.disk.used + 'G / ' + s.disk.total + 'G（' + Math.round(s.disk.used / s.disk.total * 100) + '%）' : '—'], ['最近检测', s.lastCheck]
        ]) + '<div style="margin-top:18px"><div class="setting-title" style="margin-bottom:8px">' + icon('file-text') + '证书目录结构</div><div class="code">/etc/nginx/ssl/\n└── &lt;域名&gt;/\n    ├── .incoming/                 # 部署账号可写的暂存目录\n    ├── releases/\n    │   ├── 20261110031822/   fullchain.pem (644) · privkey.pem (600)\n    │   └── 20260812031740/\n    └── current -&gt; releases/20261110031822</div></div>' +
          (s.remark ? '<div class="mt">' + P.notice('info', '备注', P.esc(s.remark)) + '</div>' : '');
        if (tab === 'domains') return P.table([{ title: '域名', render: function (d) { return '<span class="mono" style="font-weight:600">' + d.name + '</span>'; } }, { title: 'DNS 服务商', render: function (d) { return P.provider(d.providerId).name; } }, { title: '解析', render: function (d) { return '<span class="tag tag-mono">' + d.recordType + '</span> <span class="mono" style="font-size:12px">' + d.recordValue + '</span>'; } }, { title: '解析状态', render: function (d) { return pill(M.DNS, d.dns); } }], P.domainsOfServer(s.id), { onRow: function () { return true; } });
        if (tab === 'certs') return P.table([{ title: '证书', render: function (c) { return P.certCell(c); } }, { title: '到期时间', render: function (c) { return P.daysCell(c); } }, { title: '状态', render: function (c) { return P.levelPill(c); } }, { title: '自动部署', render: function (c) { return c.autoDeploy ? '<span class="tag tag-green">开启</span>' : '<span class="tag">关闭</span>'; } }], P.certsOfServer(s.id), { onRow: function () { return true; } });
        if (tab === 'deploys') return P.table([{ title: '部署编号', render: function (d) { return '<span class="mono">' + d.no + '</span>'; } }, { title: '证书', render: function (d) { return P.esc(P.cert(d.certId).name); } }, { title: '版本', render: function (d) { return '<span class="mono" style="font-size:12px">' + d.version + '</span>'; } }, { title: '状态', render: function (d) { return pill(M.DEPLOY, d.status); } }, { title: 'Nginx / 健康检查', render: function (d) { return pill(M.CHK, d.nginx) + ' ' + pill(M.CHK, d.health); } }, { title: '部署时间', render: function (d) { return '<span class="mono" style="font-size:12px">' + d.time + '</span>'; } }], P.deploysOfServer(s.id), { onRow: function () { return true; } });
        return P.table([{ title: '时间', render: function (t) { return '<span class="mono" style="font-size:12px">' + t.createdAt + '</span>'; } }, { title: '检测类型', render: function (t) { return P.ttypeName(t.type); } }, { title: '任务编号', render: function (t) { return '<span class="mono">' + t.no + '</span>'; } }, { title: '结果', render: function (t) { return P.taskPill(t); } }, { title: '说明', render: function (t) { return '<span class="muted" style="font-size:12.5px">' + P.esc(t.error || 'SSH ' + (t.status === 'SUCCESS' ? '连接正常' : '连接失败')) + '</span>'; } }], P.tasksOfServer(s.id).filter(function (t) { return t.type === 'SERVER_CHECK' || t.type === 'NGINX_CHECK' || t.type === 'CERT_DEPLOY'; }), { onRow: function () { return true; } });
      }
      $$('[data-x]', el).forEach(function (b) { b.onclick = function () {
        var x = b.dataset.x;
        if (x === 'test') testConnection(s);
        else if (x === 'nginx') P.simulate([{ label: 'SSH 连接', meta: s.latency + ' ms' }, { label: 'nginx -t', meta: 'syntax is ok' }, { label: 'nginx -s reload（不执行）', meta: '仅检测' }], { title: 'Nginx 配置检测', sub: s.name });
        else if (x === 'edit') serverForm(s);
        else if (x === 'more') P.modal({ width: 'w-sm', title: '服务器操作', sub: s.name, body: '<div style="display:flex;flex-direction:column;gap:8px"><button class="btn" style="justify-content:flex-start" data-x="toggle">' + icon('pause') + (s.status === 'DISABLED' ? '启用服务器' : '禁用服务器') + '</button><button class="btn btn-danger" style="justify-content:flex-start" data-x="del">' + icon('trash') + '删除服务器</button></div>', foot: '<button class="btn" data-close>关闭</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-x=toggle]', w).onclick = function () { P.closeModal(); P.toast('success', s.status === 'DISABLED' ? '服务器已启用' : '服务器已禁用'); }; $('[data-x=del]', w).onclick = function () { P.closeModal(); delServer(s); }; } });
      }; });
      paint();
    }
  });

  /* ================= 域名 ================= */
  function domainForm(d) {
    var isEdit = !!d;
    P.modal({
      width: 'w-lg', title: isEdit ? '编辑域名' : '新增域名',
      sub: '域名与服务器为一对多归属关系；一个域名同一时间只能被一张证书覆盖',
      body: '<div class="form-grid">' +
        P.field('域名', P.input('name', '如 api.example.com', { value: d && d.name, cls: 'mono' }), { req: true, full: true, hint: '不支持通配符（V2.0 后续扩展）；保存时校验域名格式与唯一性' }) +
        P.field('所属服务器', P.select('server', D.servers.filter(function (s) { return s.status !== 'ERROR' || (d && d.serverId === s.id); }).map(function (s) { return [s.id, s.name + ' · ' + s.host]; }), d && d.serverId), { req: true, hint: '证书将部署到该服务器' }) +
        P.field('DNS 服务商', P.select('provider', D.providers.map(function (p) { return [p.id, p.name + ' · Zone ' + p.zone]; }), d && d.providerId), { req: true, hint: '根据域名后缀自动推荐' }) +
        P.field('验证方式', '<div class="radio-cards"><div class="rc active"><b>DNS-01</b><span>自动添加 / 清理 TXT 记录</span></div><div class="rc" style="opacity:.55;cursor:not-allowed"><b>HTTP-01</b><span>后续版本支持</span></div></div>', { full: true }) +
        P.field('备注', '<textarea class="ftextarea" name="remark" placeholder="用途等">' + P.esc(d && d.remark || '') + '</textarea>', { full: true }) +
        '</div><div class="mt">' + P.notice('info', '保存后将自动检测', '解析记录是否指向所属服务器、DNS 服务商凭证是否有效、是否已被其他证书覆盖。') + '</div>',
      foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>' + icon('check') + '保存并检测解析</button>',
      onOpen: function (w) {
        $('[data-close]', w).onclick = P.closeModal;
        $('[data-save]', w).onclick = function () {
          var name = $('input[name=name]', w).value.trim();
          if (!/^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$/i.test(name)) { P.toast('error', '域名格式不正确', '请输入完整域名，例如 api.example.com'); return; }
          var pid = Number($('select[name=provider]', w).value), p = P.provider(pid);
          P.closeModal();
          P.simulate([{ label: '校验域名格式与唯一性', meta: '通过' }, { label: '查询 A / CNAME 记录', meta: 'A 192.168.10.31' }, { label: '比对所属服务器地址', meta: '一致' }, { label: '校验 DNS 服务商凭证', meta: p.cred === 'VALID' ? p.name + ' · 有效' : '凭证已过期' }],
            { title: 'DNS 解析检测', sub: name, failAt: p.cred === 'EXPIRED' ? 3 : null, failText: 'DNS 服务商「' + p.name + '」凭证已过期，请先轮换凭证再申请证书', doneText: '解析正常，可用于 DNS-01 验证' });
        };
      }
    });
  }

  P.route('/domains', {
    title: '域名管理',
    render: function (el, params, q) {
      P.listPage(el, {
        title: '域名管理', desc: '管理需要签发 HTTPS 证书的域名；统一采用 DNS-01 验证，_acme-challenge 记录由平台自动维护',
        actions: '<button class="btn" data-batch>' + icon('globe') + '全量检测解析</button><button class="btn btn-primary" data-new>' + icon('plus') + '新增域名</button>',
        tabs: [{ key: 'ALL', label: '全部' }, { key: 'OK', label: '解析正常' }, { key: 'WARN', label: '解析异常', cls: 'warn' }, { key: 'COVERED', label: '已覆盖证书' }],
        toolbar: function () { return P.searchInput('搜索域名、解析地址') + P.select('provider', [['', '全部 DNS 服务商']].concat(D.providers.map(function (p) { return [p.id, p.name]; })), ''); },
        filter: function (d, st) {
          if (st.tab === 'OK' && d.dns !== 'OK' && d.dns !== 'CNAME') return false;
          if (st.tab === 'WARN' && d.dns !== 'WARN' && d.dns !== 'PENDING') return false;
          if (st.tab === 'COVERED' && !d.certId) return false;
          return !st.q || (d.name + d.recordValue).toLowerCase().indexOf(st.q) >= 0;
        },
        rows: function () { return D.domains; },
        rowCls: function (d) { return d.dns === 'WARN' ? 'hl-amber' : ''; },
        columns: function () { return [
          { title: '域名', render: function (d) { return '<div class="ncell"><span class="ncell-ico bg-cyan">' + icon('globe') + '</span><div><b class="mono">' + d.name + '</b>' + (d.remark ? '<span class="sub">' + P.esc(d.remark) + '</span>' : '') + '</div></div>'; } },
          { title: '所属服务器', render: function (d) { return P.serverCell(P.server(d.serverId)); } },
          { title: 'DNS 服务商', render: function (d) { var p = P.provider(d.providerId); return '<div class="ncell">' + providerLogo(p) + '<div><b style="font-size:13px">' + p.name + '</b></div></div>'; } },
          { title: '解析记录', pri: 'lg', render: function (d) { return '<span class="tag tag-mono">' + d.recordType + '</span> <span class="mono" style="font-size:12px">' + d.recordValue + '</span>'; } },
          { title: '关联证书', render: function (d) { var c = P.cert(d.certId); return c ? '<div class="nw" style="display:flex;align-items:center;gap:8px"><span style="font-weight:600">' + P.esc(c.name) + '</span>' + P.levelPill(c) + '</div>' : '<span class="muted">未关联</span>'; } },
          { title: 'DNS-01 解析', render: function (d) { return '<div class="nw">' + pill(M.DNS, d.dns) + '</div>'; } },
          { title: '创建时间', pri: 'xl', render: function (d) { return '<span class="mono nw" style="font-size:12px;color:var(--t2)">' + d.createdAt.slice(0, 10) + '</span>'; } },
          { title: '', tdCls: 'r', render: function () { return P.rowActions([{ act: 'check', icon: 'target', text: '检测', cls: 'btn-soft' }, { act: 'edit', icon: 'edit' }, { act: 'del', icon: 'trash', cls: 'link-danger', tip: '删除' }]); } }
        ]; },
        onRow: function (d) { var c = P.cert(d.certId); if (c) P.go('/certificates/' + c.id); },
        acts: {
          check: function (d) { var p = P.provider(d.providerId); P.simulate([{ label: '查询 A / CNAME 记录', meta: d.recordType + ' ' + d.recordValue }, { label: '比对所属服务器地址', meta: P.server(d.serverId).host }, { label: '检查权威 NS 上的 _acme-challenge', meta: d.dns === 'WARN' ? 'TTL 600s，传播较慢' : '无残留记录' }, { label: '校验 DNS 服务商凭证', meta: p.cred === 'VALID' ? '有效' : '已过期' }], { title: 'DNS 解析检测', sub: d.name, failAt: p.cred === 'EXPIRED' ? 3 : null, failText: 'DNS 服务商凭证已过期，请先轮换凭证' }); },
          edit: function (d) { domainForm(d); },
          del: function (d) {
            var c = P.cert(d.certId);
            P.confirm({ title: '删除域名', danger: true, okText: '确认删除', icon: 'trash', text: '确定删除域名 <b class="mono">' + d.name + '</b> 吗？', extra: c ? P.notice('danger', '存在关联证书', '该域名已被证书「' + P.esc(c.name) + '」覆盖，需先处理该证书后才能删除。') : '',
              onOk: function () { if (c) P.toast('error', '删除被阻止', '域名已被证书覆盖'); else P.toast('success', '域名已删除', d.name); } });
          }
        },
        bind: function (root) { $('[data-new]', root).onclick = function () { domainForm(null); }; $('[data-batch]', root).onclick = function () { P.taskToast('DNS 解析检测', 'T-20261130-0033'); }; }
      });
      if (q.new) domainForm(null);
    }
  });

  /* ================= DNS 服务商 ================= */
  function providerForm() {
    P.modal({
      width: 'w-lg', title: '添加 DNS 服务商', sub: '凭证仅在中央服务器加密保存，业务服务器不保存任何 DNS 凭证',
      body: '<div class="form-grid">' +
        P.field('服务商', '<div class="radio-cards" id="ptype">' + [['cloudflare', 'Cloudflare', 'CF', '#f6821f'], ['aliyun', '阿里云解析', '阿里', '#ff6a00'], ['dnspod', 'DNSPod / 腾讯云', 'DP', '#1a6dff'], ['huaweicloud', '华为云 DNS', 'HW', '#c7000b']].map(function (t, i) { return '<div class="rc' + (i === 0 ? ' active' : '') + '" data-v="' + t[0] + '"><b>' + t[1] + '</b><span>' + (i === 0 ? '官方插件 dns-cloudflare' : '内置适配器 · Hook 模式') + '</span></div>'; }).join('') + '</div>', { full: true }) +
        P.field('显示名称', P.input('name', '如 生产环境 Cloudflare', { value: '' }), { req: true }) +
        P.field('DNS Zone', P.input('zone', 'example.com', { cls: 'mono' }), { req: true, hint: 'Token 应限制为仅能操作该 Zone 的 DNS 记录' }) +
        P.field('认证方式', P.select('auth', [['token', 'API Token（推荐）'], ['aksk', 'AccessKey / SecretKey']], 'token')) +
        P.field('API Token', '<div class="input-group">' + P.input('token', '输入后加密存储', { cls: 'mono', type: 'password' }) + '<span class="suffix"><span class="link">显示</span></span></div>', { hint: '保存后仅显示末 4 位，不可再次查看明文' }) +
        P.field('传播等待时间', '<div class="input-group">' + P.input('prop', '', { value: 60, type: 'number' }) + '<span class="suffix">秒</span></div>', { hint: '添加 TXT 记录后等待传播的时间' }) +
        P.field('凭证有效期', P.input('exp', '可选，留空表示长期有效', { cls: 'mono' }), { hint: '到期前 7 天平台会提醒轮换' }) +
        P.field('备注', '<textarea class="ftextarea" name="remark"></textarea>', { full: true }) +
        '</div><div class="mt">' + P.notice('warn', '最小权限原则', '请创建仅具备目标 Zone「DNS 编辑」权限的专用 Token；平台日志不会输出完整 Token。') + '</div>',
      foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>' + icon('check') + '保存并测试凭证</button>',
      onOpen: function (w) {
        $('[data-close]', w).onclick = P.closeModal;
        $$('#ptype .rc', w).forEach(function (r) { r.onclick = function () { $$('#ptype .rc', w).forEach(function (x) { x.classList.remove('active'); }); r.classList.add('active'); }; });
        $('[data-save]', w).onclick = function () {
          var t = $('#ptype .rc.active', w).dataset.v;
          P.closeModal();
          P.simulate([{ label: '加密并保存凭证', meta: 'AES-GCM · v1' }, { label: '调用 API 读取 Zone', meta: 'example.com' }, { label: '权限检查', meta: 'Zone.DNS Edit' }, { label: '创建并删除测试 TXT 记录', meta: '_acme-challenge.probe' }],
            { title: '测试 DNS 凭证', sub: t, doneText: '凭证有效，可用于 DNS-01 自动验证' });
        };
      }
    });
  }

  /* 服务商页：卡片区（1fr，内部滚动）+ 策略说明行（auto） */
  P.route('/dns-providers', {
    title: 'DNS 服务商',
    render: function (el, params, q) {
      var cards = D.providers.map(function (p) {
        var n = P.domainsOfProvider(p.id).length;
        return '<div class="prov" style="--pc:' + p.color + '"><div class="prov-top">' + providerLogo(p) + '<div style="flex:1;min-width:0"><div class="prov-name" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">' + p.name + ' ' + pill(M.PROV, p.status) + '</div><div class="prov-meta"><span class="mono">' + p.zone + '</span><span>·</span><span>' + p.plugin + '</span></div></div></div>' +
          '<div class="prov-rows">' + P.kvRow('认证方式', p.auth + ' <span class="tag tag-green" style="margin-left:4px">' + (p.cred === 'VALID' ? '已加密 · v1' : '已过期') + '</span>') +
          P.kvRow('关联域名', '<b>' + n + '</b> 个') + P.kvRow('凭证轮换', '<span class="mono">' + p.rotated + '</span>') + (p.expires ? P.kvRow('凭证有效期', '<span class="mono" style="color:var(--red-text)">' + p.expires + '</span>') : P.kvRow('传播等待', p.prop + ' 秒')) + P.kvRow('最近检测', '<span class="mono">' + p.lastCheck.slice(5) + '</span>') + '</div>' +
          (p.remark ? '<div class="mt">' + P.notice(p.cred === 'EXPIRED' ? 'danger' : 'info', p.cred === 'EXPIRED' ? '需要处理' : '备注', p.remark) + '</div>' : '') +
          '<div class="prov-foot"><button class="btn btn-sm ' + (p.cred === 'EXPIRED' ? 'btn-danger' : 'btn-soft') + '" data-act="rotate" data-id="' + p.id + '">' + icon('key') + (p.cred === 'EXPIRED' ? '立即轮换' : '轮换凭证') + '</button><button class="btn btn-sm" data-act="test" data-id="' + p.id + '">' + icon('target') + '测试</button><button class="btn btn-sm btn-icon" data-act="edit" data-id="' + p.id + '" title="编辑">' + icon('edit') + '</button><button class="btn btn-sm ' + (p.status === 'ENABLED' ? '' : 'btn-soft') + '" style="margin-left:auto" data-act="toggle" data-id="' + p.id + '">' + icon(p.status === 'ENABLED' ? 'pause' : 'play') + (p.status === 'ENABLED' ? '禁用' : '启用') + '</button></div></div>';
      }).join('');
      el.innerHTML = P.frame(P.pageHead('DNS 服务商', '通过 DNS 服务商 API 自动创建和删除 _acme-challenge TXT 记录；凭证加密存储，仅保存在中央服务器',
        '<button class="btn" data-batch>' + icon('target') + '全量检测凭证</button><button class="btn btn-primary" data-new>' + icon('plus') + '添加服务商</button>'),
        '<div class="scroll-area"><div class="prov-grid">' + cards + '<div class="prov prov-add" data-new>' + icon('plus') + '<span>添加 DNS 服务商</span><span style="font-weight:400;font-size:12px;color:var(--t3)">Cloudflare · 阿里云 · DNSPod · 华为云 · RFC2136 …</span></div></div></div>' +
        '<div class="grid g-3">' +
        P.card('适配策略：官方插件 + 内置适配器', '<ul class="bullets"><li><b>官方插件</b>：Cloudflare、Route 53、Google Cloud DNS 等使用 Certbot 官方 DNS 插件</li><li><b>内置适配器</b>：阿里云、DNSPod、华为云等无官方插件的服务商，由平台 Hook 脚本自动增删 TXT 记录</li><li>两种策略对上层完全一致，新服务商只需实现一个适配器</li></ul>', { icon: 'plug' }) +
        P.card('令牌与凭证安全', '<ul class="bullets"><li>凭证使用平台主密钥加密后入库，API 仅返回末 4 位</li><li>支持修改、禁用与轮换；凭证到期前 7 天自动提醒</li><li>日志与任务输出中自动脱敏，不输出完整 Token</li></ul>', { icon: 'lock' }) +
        P.card('为什么用 DNS-01', '<ul class="bullets"><li>不同域名解析到不同业务服务器，HTTP-01 需要开放验证路径</li><li>DNS-01 不依赖业务服务器端口，由中央服务器统一完成验证</li><li>不允许把人工添加 TXT 记录作为自动续期方案</li></ul>', { icon: 'info' }) +
        '</div>', 'lay-1fr-auto');
      function acts(p, a) {
        if (a === 'test') P.simulate([{ label: '解密凭证', meta: p.auth }, { label: '调用 API 读取 Zone', meta: p.zone }, { label: '权限检查', meta: 'Zone.DNS Edit' }, { label: '创建并删除测试 TXT 记录', meta: '_acme-challenge.probe' }], { title: '测试 DNS 凭证', sub: p.name, failAt: p.cred === 'EXPIRED' ? 1 : null, failText: 'API 返回 401：Token 已过期，请轮换凭证' });
        else if (a === 'rotate') P.modal({ width: 'w-sm', title: '轮换凭证', sub: p.name + ' · ' + p.auth, body: '<div class="form-grid" style="grid-template-columns:1fr">' + P.field('新 ' + p.auth, P.input('nt', '粘贴新的凭证', { cls: 'mono', type: 'password' }), { req: true }) + P.field('凭证有效期', P.input('exp', '可选')) + '</div><div class="mt">' + P.notice('warn', '注意', '保存后旧凭证立即失效；使用该服务商的域名下次续期将使用新凭证。') + '</div>', foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>' + icon('check') + '保存并测试</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-save]', w).onclick = function () { P.closeModal(); P.toast('success', '凭证已轮换', p.name + ' · 新凭证已加密保存并验证通过'); } } });
        else if (a === 'edit') providerForm();
        else P.toast('success', p.status === 'ENABLED' ? '服务商已禁用' : '服务商已启用', p.status === 'ENABLED' ? '禁用期间不会用于新的证书申请与续期' : '');
      }
      $$('[data-act]', el).forEach(function (b) { b.onclick = function () { acts(P.provider(Number(b.dataset.id)), b.dataset.act); }; });
      $$('[data-new]', el).forEach(function (b) { b.onclick = providerForm; });
      $('[data-batch]', el).onclick = function () { P.taskToast('DNS 凭证检测', 'T-20261130-0034'); };
    }
  });
})(window.P);
