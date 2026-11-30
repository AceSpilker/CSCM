/* ============================================================
   视图：证书管理（证书列表 / 证书详情 / 申请向导 / 部署记录）
   ============================================================ */
window.P = window.P || {};
(function (P) {
  'use strict';
  var D = P.DATA, icon = P.icon, pill = P.pill, M = P.M, $ = P.$, $$ = P.$$;

  var LEVEL_COLOR = { NORMAL: 'var(--green)', REMIND: 'var(--amber)', WARN: 'var(--orange)', CRITICAL: 'var(--red)', EXPIRED: 'var(--rose)', ERROR: 'var(--violet)', PENDING: 'var(--p)' };

  function envTag(c) { return '<span class="tag ' + (c.env === 'staging' ? 'tag-amber' : 'tag-green') + '">' + (c.env === 'staging' ? 'Staging' : 'Production') + '</span>'; }
  function issuerCell(c) { return '<div class="nw"><b style="font-size:13px">Let\'s Encrypt</b><div style="margin-top:3px">' + envTag(c) + '</div></div>'; }
  function autoCell(c) { return '<div class="nw" style="display:flex;gap:10px;align-items:center"><span style="display:inline-flex;gap:6px;align-items:center;font-size:12px;color:var(--t2)">' + P.switch(c.autoRenew, 'sm') + '续期</span><span style="display:inline-flex;gap:6px;align-items:center;font-size:12px;color:var(--t2)">' + P.switch(c.autoDeploy, 'sm') + '部署</span></div>'; }

  function deployConfirm(c) {
    var s = P.server(c.serverId);
    P.confirm({ title: '部署证书', okText: '开始部署', icon: 'send',
      text: '将「<b>' + P.esc(c.name) + '</b>」的当前版本部署到 <b>' + P.esc(s.name) + '</b>（' + s.host + '）。',
      extra: '<div class="mt">' + P.notice('info', '部署流程', '上传临时文件 → SHA-256 校验 → 证书与私钥匹配检查 → 创建新版本目录 → 切换 current → <b>nginx -t</b> → reload → HTTPS 健康检查；任一步失败自动回滚。') + '</div>',
      onOk: function () { P.taskToast('部署', 'T-20261130-0035'); } });
  }
  function renewConfirm(c) {
    var force = false;
    P.confirm({ title: '手动续期', okText: '提交续期', icon: 'refresh',
      text: '对「<b>' + P.esc(c.name) + '</b>」执行 <b>certbot renew</b>。若证书未到续期窗口，任务将以「已跳过」结束，不会重复签发。',
      extra: '<div class="mt"><div class="switch-row"><div><b>强制续期</b><span>--force-renewal：忽略续期窗口。受 Let\'s Encrypt 速率限制（同一域名组合每周 5 张），请谨慎使用</span></div>' + P.switch(false) + '</div></div>',
      onOk: function () { P.taskToast('续期', force ? 'T-20261130-0036（强制）' : 'T-20261130-0036'); } });
    var sw = $('.modal .switch'); if (sw) sw.onclick = function () { sw.classList.toggle('on'); force = sw.classList.contains('on'); };
  }
  function checkCert(c) {
    P.simulate([
      { label: '读取 Certbot lineage', meta: c.lineageName || '/live/' + c.primary },
      { label: '解析证书（x509）', meta: 'SAN ' + (1 + c.sans.length) + ' 个 · ' + c.keyType },
      { label: '校验证书链与有效期', meta: c.notBefore + ' → ' + c.notAfter },
      { label: '证书与私钥公钥比对', meta: '匹配' },
      { label: '目标服务器文件指纹比对', meta: c.status === 'ACTIVE' ? '与中央库一致' : '未部署' },
      { label: 'HTTPS 在线检测', meta: 'SNI ' + c.primary }
    ], { title: '证书有效性检测', sub: c.name, doneText: '检测完成，结果已记录' });
  }

  /* ================= 证书列表 ================= */
  P.route('/certificates', {
    title: '证书列表',
    render: function (el, params, q) {
      var tabMap = { NORMAL: 'NORMAL', EXPIRING: 'EXPIRING', EXPIRED: 'EXPIRED', ERROR: 'ERROR', PENDING: 'PENDING' };
      P.listPage(el, {
        title: '证书列表', desc: '每张证书拥有独立私钥与独立 Certbot lineage；私钥仅保存在中央服务器，不提供查看与下载',
        tab: tabMap[q.status] || 'ALL',
        actions: '<button class="btn" data-batch>' + icon('shield-check') + '批量检测</button><button class="btn btn-primary" data-go="/certificates/apply">' + icon('plus') + '申请证书</button>',
        tabs: [{ key: 'ALL', label: '全部' }, { key: 'NORMAL', label: '正常' }, { key: 'EXPIRING', label: '即将到期', cls: 'warn' }, { key: 'EXPIRED', label: '已过期', cls: 'danger' }, { key: 'ERROR', label: '异常', cls: 'danger' }, { key: 'PENDING', label: '申请中' }],
        toolbar: function (st) { return P.searchInput('搜索证书名、域名、序列号') + P.select('server', [['', '全部服务器']].concat(D.servers.map(function (s) { return [s.id, s.name]; })), '') + P.select('env', [['', '全部环境'], ['production', 'Production'], ['staging', 'Staging']], ''); },
        filter: function (c, st) {
          var l = P.level(c);
          if (st.tab === 'EXPIRING' && ['REMIND', 'WARN', 'CRITICAL'].indexOf(l) < 0) return false;
          if (st.tab !== 'ALL' && st.tab !== 'EXPIRING' && l !== st.tab) return false;
          return !st.q || (c.name + c.primary + c.sans.join(' ') + (c.serial || '')).toLowerCase().indexOf(st.q) >= 0;
        },
        rows: function () { return D.certs; },
        rowCls: function (c) { var l = P.level(c); return l === 'CRITICAL' || l === 'EXPIRED' ? 'hl-red' : l === 'WARN' ? 'hl-amber' : ''; },
        columns: function () { return [
          { title: '证书', render: function (c) { return P.certCell(c); } },
          { title: '目标服务器', render: function (c) { return P.serverCell(P.server(c.serverId)); } },
          { title: '颁发机构 / 环境', pri: 'lg', render: function (c) { return c.status === 'PENDING' ? '<span class="muted">—</span>' : issuerCell(c); } },
          { title: '到期时间', render: function (c) { return P.daysCell(c); } },
          { title: '状态 / 最近部署', render: function (c) { return '<div>' + P.levelPill(c) + '</div>' + (c.lastDeploy ? '<div class="sub mono" style="margin-top:4px" title="最近部署时间">部署 ' + c.lastDeploy.slice(0, 10) + '</div>' : ''); } },
          { title: '自动化', render: function (c) { return autoCell(c); } },
          { title: '', tdCls: 'r', render: function (c) { return P.rowActions([{ act: 'deploy', icon: 'send', text: '部署', cls: 'btn-soft', tip: '手动部署' }, { act: 'renew', icon: 'refresh', tip: '手动续期' }, { act: 'check', icon: 'shield-check' }, { act: 'more', icon: 'more' }]); } }
        ]; },
        onRow: function (c) { P.go('/certificates/' + c.id); },
        acts: {
          deploy: function (c) { deployConfirm(c); },
          renew: function (c) { renewConfirm(c); },
          check: function (c) { checkCert(c); },
          more: function (c) {
            P.modal({ width: 'w-sm', title: '证书操作', sub: c.name, body: '<div style="display:flex;flex-direction:column;gap:8px">' +
              '<a class="btn" style="justify-content:flex-start" href="#/certificates/' + c.id + '">' + icon('eye') + '查看详情</a>' +
              '<button class="btn" style="justify-content:flex-start" data-x="https">' + icon('gauge') + 'HTTPS 连通性检测</button>' +
              '<button class="btn" style="justify-content:flex-start" data-x="toggle">' + icon('zap') + (c.autoDeploy ? '禁用自动部署' : '启用自动部署') + '</button>' +
              '<a class="btn" style="justify-content:flex-start" href="#/logs/operations">' + icon('file-text') + '查看操作日志</a>' +
              '<button class="btn btn-danger" style="justify-content:flex-start" data-x="del">' + icon('trash') + '删除证书</button></div>',
              foot: '<button class="btn" data-close>关闭</button>', onOpen: function (w) {
                $('[data-close]', w).onclick = P.closeModal;
                $('[data-x=https]', w).onclick = function () { P.closeModal(); P.simulate([{ label: 'TCP 443 连接', meta: c.primary }, { label: 'TLS 握手（SNI）', meta: 'TLSv1.3 · X25519' }, { label: '读取线上证书指纹', meta: P.fmtFp(c.fp) }, { label: '与中央库指纹比对', meta: '一致' }, { label: 'HTTP 响应', meta: '200 OK · 41ms' }], { title: 'HTTPS 连通性检测', sub: c.primary }); };
                $('[data-x=toggle]', w).onclick = function () { P.closeModal(); P.toast('success', c.autoDeploy ? '已禁用自动部署' : '已启用自动部署', c.name); };
                $('[data-x=del]', w).onclick = function () { P.closeModal(); P.confirm({ title: '删除证书', danger: true, okText: '确认删除', icon: 'trash', text: '删除后证书元数据与 Certbot lineage 将被归档（保留 ' + c.notAfter + ' 前的有效版本用于回滚），域名将解除关联并可用于重新申请。', extra: '<div class="mt">' + P.notice('warn', '不会立即失效', '已部署到业务服务器的证书文件不会被主动删除；如需下线请先在 Nginx 中移除对应站点配置。') + '</div>', onOk: function () { P.toast('success', '证书已归档', c.name); } }); };
              } });
          }
        },
        bind: function (root) { $('[data-batch]', root).onclick = function () { P.taskToast('证书有效性检测', 'T-20261130-0037'); }; }
      });
    }
  });

  /* ================= 证书详情 ================= */
  P.route('/certificates/:id', {
    title: '证书详情', menuKey: 'certs',
    render: function (el, params) {
      var c = P.cert(params.id); if (!c) { el.innerHTML = P.frame('', P.empty('证书不存在')); return; }
      var s = P.server(c.serverId), lv = P.level(c), col = LEVEL_COLOR[lv], tab = 'history';
      var pend = c.status === 'PENDING', days = P.daysLeft(c.notAfter);
      var TABS = [['history', '申请与续期历史'], ['deploys', '部署历史', P.deploysOfCert(c.id).length], ['checks', '检测结果'], ['logs', '操作日志']];
      var head = P.pageHead('<span class="detail-ico sm" style="background:' + col + '">' + icon(pend ? 'clock' : 'shield-check') + '</span>' + P.esc(c.name) + ' ' + P.levelPill(c) + ' ' + (pend ? '' : envTag(c)),
        '<span class="mono">' + c.primary + '</span> · 目标 <b>' + P.esc(s.name) + '</b> · ' + (pend ? '签发中' : '到期 <b>' + c.notAfter + '</b>'),
        (pend ? '<a class="btn btn-primary" href="#/tasks/31">' + icon('activity') + '查看申请任务</a>' : '<button class="btn" data-x="renew">' + icon('refresh') + '续期</button><button class="btn" data-x="check">' + icon('shield-check') + '检测</button><button class="btn btn-primary" data-x="deploy">' + icon('send') + '部署</button>') + '<button class="btn btn-icon" data-x="more" title="更多">' + icon('more') + '</button>',
        { back: '/certificates', backText: '证书列表' });
      function paint() {
        var info = P.card('证书基本信息', (pend ? P.notice('info', '证书申请中', '任务 T-20261130-0031 正在执行 DNS-01 验证，签发完成后自动解析并入库。') + '<div class="mt">' : '') + P.kv([
          ['主域名', c.primary, 'mono'], ['SAN 域名', c.sans.length ? '<span class="muted">' + c.sans.length + ' 个（见下方）</span>' : '无（单域名证书）'],
          ['颁发机构', pend ? '-' : "Let's Encrypt（ISRG Root X1）"], ['ACME 环境', pend ? 'Staging（首次建议）' : (c.env === 'staging' ? 'Staging' : 'Production')],
          ['证书序列号', pend ? '-' : P.fmtSerial(c.serial), 'mono'], ['SHA-256 指纹', pend ? '-' : P.fmtFp(c.fp), 'mono'],
          ['密钥类型', c.keyType], ['签名算法', pend ? '-' : 'ECDSA with SHA-256'],
          ['生效时间', c.notBefore ? c.notBefore + ' 08:00' : '-', 'mono'], ['到期时间', c.notAfter ? c.notAfter + ' 08:00' : '-', 'mono'],
          ['剩余有效期', days == null ? '-' : (days >= 0 ? days + ' 天' : '已过期 ' + (-days) + ' 天')], ['Certbot lineage', '/etc/letsencrypt/live/' + (c.primary), 'mono'],
          ['ACME 账户邮箱', c.email], ['部署路径', c.deployPath, 'mono']
        ]) + (pend ? '</div>' : '') +
          (c.sans.length ? '<div style="margin-top:14px"><div class="setting-title" style="margin-bottom:8px;font-size:13px">SAN 域名</div><div class="san-chips">' + c.sans.map(function (x) { return '<span class="san-chip">' + icon('globe') + x + '</span>'; }).join('') + '</div></div>' : '') +
          '<div style="margin-top:16px;display:grid;grid-template-columns:1fr 1fr;gap:10px"><div class="switch-row"><div><b>自动续期</b><span>每日由 certbot renew 判断</span></div>' + P.switch(c.autoRenew) + '</div><div class="switch-row"><div><b>自动部署</b><span>续期成功后自动下发</span></div>' + P.switch(c.autoDeploy) + '</div></div>' +
          '<div class="mt">' + P.notice('violet', '私钥受保护', '私钥 privkey.pem 仅保存在中央服务器 Certbot 目录（权限 0600），平台不提供私钥查看、下载，私钥内容不会出现在 API 响应与日志中。') + '</div>',
          { icon: 'award' });
        var tabs = P.tabsCard(P.tabsHtml(TABS, tab), tabHtml(), { flush: true });
        var ring = pend ? '<div style="text-align:center;padding:6px 0 2px">' + P.ring(62, { size: 132, label: '62%', sub: 'DNS-01 验证中', color: 'var(--p)', track: 'var(--p-soft)' }) + '</div>' :
          '<div style="text-align:center;padding:6px 0 2px">' + P.ring(P.leftPct(c), { size: 132, label: days + ' 天', sub: '剩余（90 天证书）', color: col, track: 'var(--surface-3)' }) + '</div>';
        var right = '<div class="col">' +
          P.card('有效期', ring + '<div class="mt" style="display:flex;justify-content:space-between;font-size:12px;color:var(--t3)"><span class="mono">' + (c.notBefore || '—') + '</span><span class="mono">' + (c.notAfter || '—') + '</span></div>', { icon: 'clock' }) +
          P.card('目标服务器', '<div class="ncell" style="margin-bottom:12px"><span class="ncell-ico bg-blue">' + icon('server') + '</span><div><b>' + P.esc(s.name) + '</b><span class="sub mono">' + s.host + ':' + s.port + '</span></div></div><div class="chips">' + pill(M.SSH, s.ssh) + pill(M.NGINX, s.nginx) + '</div><div style="margin-top:12px"><a class="link" href="#/servers/' + s.id + '">查看服务器 ' + icon('arrow-right') + '</a></div>', { icon: 'server' }) +
          P.card('Nginx 配置引用', '<div class="code" style="font-size:12px"><span class="c-c"># 业务服务器上只需引用 current 路径，续期无需修改配置</span>\nserver {\n    listen 443 ssl;\n    server_name <span class="c-s">' + c.primary + '</span>;\n\n    ssl_certificate      <span class="c-s">' + c.deployPath + '/current/fullchain.pem</span>;\n    ssl_certificate_key  <span class="c-s">' + c.deployPath + '/current/privkey.pem</span>;\n\n    location / {\n        proxy_pass <span class="c-s">http://127.0.0.1:8000</span>;\n    }\n}</div>', { icon: 'file-text' }) +
          P.card('最近检测', '<div class="chk">' + [['证书链有效', pend ? 'wait' : lv === 'EXPIRED' ? 'fail' : 'ok', pend ? '—' : lv === 'EXPIRED' ? '已过期' : '完整'], ['私钥匹配', pend ? 'wait' : 'ok', pend ? '—' : '一致'], ['线上指纹一致', function () { var h = D.httpsChecks.filter(function (x) { return x.certId === c.id; })[0]; return h ? (h.match ? 'ok' : h.result === 'FAIL' ? 'fail' : 'warn') : 'wait'; }(), function () { var h = D.httpsChecks.filter(function (x) { return x.certId === c.id; })[0]; return h ? (h.match ? '是' : '不一致') : '—'; }()], ['HTTPS 访问', function () { var h = D.httpsChecks.filter(function (x) { return x.certId === c.id; })[0]; return h ? (h.result === 'PASS' ? 'ok' : h.result === 'FAIL' ? 'fail' : 'warn') : 'wait'; }(), function () { var h = D.httpsChecks.filter(function (x) { return x.certId === c.id; })[0]; return h ? (h.status || '超时') : '—'; }()]].map(function (x) { return '<div class="chk-row ' + x[1] + '">' + icon(x[1] === 'ok' ? 'check-circle' : x[1] === 'fail' ? 'x-circle' : x[1] === 'warn' ? 'alert-triangle' : 'clock') + '<b>' + x[0] + '</b><span class="meta">' + x[2] + '</span></div>'; }).join('') + '</div><div style="margin-top:12px"><button class="btn btn-block" data-x="check">' + icon('shield-check') + '立即检测</button></div>', { icon: 'activity', sub: c.lastVerify ? '上次 ' + c.lastVerify : '' }) +
          '</div>';
        body.innerHTML = '<div class="col hold info-top">' + info + tabs + '</div>' + right;
        $$('.tab', body).forEach(function (t) { t.onclick = function () { tab = t.dataset.tab; paint(); }; });
        $$('[data-x]', body).forEach(function (b) { b.onclick = function () {
          var x = b.dataset.x;
          if (x === 'deploy') deployConfirm(c); else if (x === 'renew') renewConfirm(c); else if (x === 'check') checkCert(c);
          else if (x === 'more') P.modal({ width: 'w-sm', title: '证书操作', sub: c.name, body: '<div style="display:flex;flex-direction:column;gap:8px"><button class="btn" style="justify-content:flex-start" data-y="https">' + icon('gauge') + 'HTTPS 连通性检测</button><button class="btn" style="justify-content:flex-start" data-y="edit">' + icon('edit') + '编辑自动化配置</button><a class="btn" style="justify-content:flex-start" href="#/logs/operations">' + icon('file-text') + '查看操作日志</a><button class="btn btn-danger" style="justify-content:flex-start" data-y="del">' + icon('trash') + '删除证书</button></div>', foot: '<button class="btn" data-close>关闭</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-y=https]', w).onclick = function () { P.closeModal(); P.simulate([{ label: 'TLS 握手（SNI）', meta: c.primary }, { label: '线上证书指纹', meta: P.fmtFp(c.fp) }, { label: '与中央库比对', meta: '一致' }], { title: 'HTTPS 连通性检测', sub: c.primary }); }; $('[data-y=edit]', w).onclick = function () { P.closeModal(); P.toast('info', '自动化配置', '可在此页直接切换自动续期 / 自动部署开关'); }; $('[data-y=del]', w).onclick = function () { P.closeModal(); P.toast('success', '证书已归档', c.name); }; } });
        }; });
        $$('.switch', body).forEach(function (sw) { sw.onclick = function () { sw.classList.toggle('on'); P.toast('success', '设置已保存', c.name); }; });
        $$('.tab-scroll tr.clickable', body).forEach(function (tr) { tr.onclick = function () { var id = Number(tr.dataset.row); if (tab === 'history') P.go('/tasks/' + id); else if (tab === 'deploys') P.openDeployment(id); }; });
      }
      function tabHtml() {
        if (tab === 'history') return P.table([{ title: '时间', render: function (t) { return '<span class="mono" style="font-size:12px">' + t.createdAt + '</span>'; } }, { title: '操作', render: function (t) { return P.ttypeName(t.type); } }, { title: '触发', render: function (t) { return t.trigger + ' · ' + t.by; } }, { title: '任务编号', render: function (t) { return '<span class="mono">' + t.no + '</span>'; } }, { title: '结果', render: function (t) { return P.taskPill(t); } }, { title: '说明', render: function (t) { return '<span class="muted" style="font-size:12.5px">' + P.esc(t.error || (t.type === 'CERT_ISSUE' ? '签发成功，证书已入库' : '执行完成')) + '</span>'; } }], P.tasksOfCert(c.id).filter(function (t) { return t.type === 'CERT_ISSUE' || t.type === 'CERT_RENEW'; }), { onRow: function (t) { P.go('/tasks/' + t.id); }, empty: '暂无申请与续期记录' });
        if (tab === 'deploys') return P.table([{ title: '部署时间', render: function (d) { return '<span class="mono" style="font-size:12px">' + d.time + '</span>'; } }, { title: '版本', render: function (d) { return '<span class="mono" style="font-size:12px">' + d.version + '</span>'; } }, { title: '状态', render: function (d) { return pill(M.DEPLOY, d.status); } }, { title: 'Nginx / 健康', render: function (d) { return pill(M.CHK, d.nginx) + ' ' + pill(M.CHK, d.health); } }, { title: '回滚时间', render: function (d) { return d.rollbackTime ? '<span class="mono" style="font-size:12px;color:var(--amber-text)">' + d.rollbackTime + '</span>' : '<span class="muted">—</span>'; } }], P.deploysOfCert(c.id), { onRow: function (d) { P.openDeployment(d.id); }, empty: '暂无部署记录' });
        if (tab === 'checks') { var hs = D.httpsChecks.filter(function (x) { return x.certId === c.id; }); return P.table([{ title: '检测时间', render: function (h) { return '<span class="mono" style="font-size:12px">' + h.time + '</span>'; } }, { title: '检测项', render: function () { return 'HTTPS 健康检查'; } }, { title: 'HTTP', render: function (h) { return '<span class="mono">' + (h.status || '超时') + '</span>'; } }, { title: '指纹比对', render: function (h) { return h.match ? '<span class="tag tag-green">一致</span>' : '<span class="tag tag-amber">不一致</span>'; } }, { title: '握手', render: function (h) { return h.handshake != null ? h.handshake + ' ms' : '—'; } }, { title: '结果', render: function (h) { return pill(M.HTTP, h.result); } }, { title: '说明', render: function (h) { return '<span class="muted" style="font-size:12.5px">' + P.esc(h.note) + '</span>'; } }], hs, { empty: '暂无检测记录' }); }
        return P.table([{ title: '时间', render: function (l) { return '<span class="mono" style="font-size:12px">' + l.time + '</span>'; } }, { title: '操作人', render: function (l) { return P.avatarName(l.user); } }, { title: '操作', render: function (l) { return l.action; } }, { title: '结果', render: function (l) { return pill(M.RESULT, l.result); } }, { title: '详情', render: function (l) { return '<span class="muted" style="font-size:12.5px">' + P.esc(l.detail) + '</span>'; } }], D.opLogs.filter(function (l) { return (l.object + ' ' + l.detail).toLowerCase().indexOf(c.primary.toLowerCase()) >= 0 || l.object === c.name; }), { empty: '暂无操作日志' });
      }
      el.innerHTML = P.frame(head, '<div class="detail-grid" id="cBody"></div>');
      var body = $('#cBody', el);
      paint();
    }
  });

  /* ================= 申请向导 ================= */
  P.route('/certificates/apply', {
    title: '申请证书', menuKey: 'issue',
    render: function (el) {
      var step = 1, sans = [], wiz = {};
      el.innerHTML = P.frame(P.pageHead('申请证书', '通过 Certbot 以 DNS-01 方式申请 Let\'s Encrypt 证书，签发后自动创建部署任务'), '<div class="detail-grid" id="wz"></div>');
      var wz = $('#wz', el);
      function stepsHtml() { return [1, 2, 3].map(function (i) { return (i > 1 ? '<div class="step-line' + (step >= i ? ' done' : '') + '"></div>' : '') + '<div class="step' + (step === i ? ' active' : step > i ? ' done' : '') + '"><i>' + (step > i ? P.icon('check') : i) + '</i>' + ['基本信息', '验证与部署', '确认并提交'][i - 1] + '</div>'; }).join(''); }
      function flow() {
        return [['解析域名', '格式、唯一性、归属'], ['DNS-01 验证', '自动添加 TXT 记录'], ['签发证书', 'Let\'s Encrypt'], ['解析入库', '序列号 / 指纹 / 有效期'], ['创建部署任务', 'SSH 安全分发'], ['Nginx 检查与 Reload', '失败自动回滚'], ['HTTPS 健康检查', '更新部署状态']].map(function (f, i) { return '<div class="tl-item ' + (i < 3 ? 'info' : '') + '"><div class="tl-title" style="font-size:13px">' + f[0] + '</div><div class="tl-desc">' + f[1] + '</div></div>'; }).join('');
      }
      function sanTags() { return '<div class="tag-input" id="sanBox">' + sans.map(function (x, i) { return '<span class="tag">' + x + '<span class="link" data-rm="' + i + '" style="margin-left:4px;color:inherit;opacity:.7">×</span></span>'; }).join('') + '<input id="sanInput" placeholder="输入域名后回车添加，可添加多个"></div>'; }
      function paint() {
        var form = '';
        if (step === 1) form = '<div class="form-grid">' +
          P.field('主域名', '<div class="input-group">' + P.input('primary', '如 api.example.com', { cls: 'mono' }) + '<span class="suffix"><select class="fselect" id="pickDomain" style="border:0;height:26px;font-size:12px;padding:0 22px 0 6px;background-position:right 2px center"><option value="">从域名库选择</option>' + D.domains.filter(function (d) { return !d.certId || P.cert(d.certId).status === 'PENDING'; }).map(function (d) { return '<option value="' + d.name + '">' + d.name + '</option>'; }).join('') + '</select></span></div>', { req: true, full: true, hint: '证书的主域名（CN）；需已在「域名管理」中登记且未被其他证书覆盖' }) +
          P.field('SAN 域名', sanTags(), { full: true, hint: '可留空。同一证书内的所有域名必须属于同一台服务器，保证每台服务器私钥独立' }) +
          P.field('证书名称', P.input('name', '留空则自动使用主域名'), { full: true }) +
          P.field('ACME 环境', '<div class="radio-cards" id="envP"><div class="rc" data-v="production"><b>Production</b><span>正式证书，受速率限制保护</span></div><div class="rc active" data-v="staging"><b>Staging</b><span>测试证书，不受信任但不受限额影响，首次建议使用</span></div></div>', { full: true }) +
          P.field('ACME 账户邮箱', P.input('email', 'ops@example.com', { value: 'ops@example.com' }), { hint: '用于接收 Let\'s Encrypt 到期提醒与账户通知' }) +
          '</div>';
        else if (step === 2) form = '<div class="form-grid">' +
          P.field('目标服务器', P.select('server', D.servers.filter(function (s) { return s.status !== 'ERROR'; }).map(function (s) { return [s.id, s.name + ' · ' + s.host + (s.ssh === 'ONLINE' ? ' · 在线' : ' · 离线')]; })), { req: true, hint: '证书私钥仅分发到该服务器' }) +
          P.field('DNS 服务商', P.select('provider', D.providers.filter(function (p) { return p.status === 'ENABLED'; }).map(function (p) { return [p.id, p.name + ' · Zone ' + p.zone]; })), { req: true, hint: '根据域名后缀自动匹配；用于创建 _acme-challenge TXT 记录' }) +
          '<div class="full" style="display:grid;grid-template-columns:1fr 1fr;gap:10px"><div class="switch-row"><div><b>自动续期</b><span>每日由 certbot renew 自动判断</span></div>' + P.switch(true) + '</div><div class="switch-row"><div><b>自动部署</b><span>签发 / 续期成功后自动下发并 reload</span></div>' + P.switch(true) + '</div></div>' +
          '<div class="full">' + P.notice('info', '续期与到期预警是两个独立机制', '进入预警区间不代表续期失败；平台每天执行续期检查，证书在剩余有效期不足 1/3 时由 Certbot 自动续期。') + '</div>' +
          '</div>';
        else {
          var primary = wiz.primary || '';
          form = P.kv([
            ['主域名', '<span class="mono">' + P.esc(primary) + '</span>'], ['SAN 域名', sans.length ? '<span class="mono">' + P.esc(sans.join(', ')) + '</span>' : '无'],
            ['ACME 环境', wiz.env === 'production' ? 'Production' : 'Staging'], ['目标服务器', wiz.serverName || '-'],
            ['DNS 服务商', wiz.provName || '-'], ['自动化', '自动续期 · 自动部署'],
            ['私钥类型', 'ECDSA P-256（Certbot 默认）'], ['部署目录', (wiz.sslPath || '/etc/nginx/ssl') + '/' + (primary || '<域名>')]
          ]) + '<div class="mt"><div class="setting-title" style="font-size:13px;margin-bottom:8px">' + icon('target') + '提交前预检</div><div class="chk">' + [
            ['域名格式校验', 'ok', '通过'], ['域名未被其他证书覆盖', 'ok', '通过'], ['DNS 服务商凭证', wiz.provCred === 'VALID' ? 'ok' : 'fail', wiz.provCred === 'VALID' ? '有效' : '已过期'],
            ['目标服务器 SSH', wiz.ssh === 'ONLINE' ? 'ok' : 'fail', wiz.ssh === 'ONLINE' ? '连接正常' : '离线'], ['ACME 账户', 'ok', '已注册'], ['速率限制', 'ok', wiz.env === 'production' ? '本周 1 / 5' : 'Staging 不受限']
          ].map(function (x) { return '<div class="chk-row ' + x[1] + '">' + icon(x[1] === 'ok' ? 'check-circle' : 'x-circle') + '<b>' + x[0] + '</b><span class="meta">' + x[2] + '</span></div>'; }).join('') + '</div></div>';
        }
        /* 左：向导卡（步骤头 / 表单体滚动 / 底部按钮固定）；右：流程说明列（内部滚动） */
        wz.innerHTML = '<section class="card wizard-card"><div class="card-head"><div class="steps">' + stepsHtml() + '</div></div><div class="card-body"><div id="wzForm">' + form + '</div></div>' +
          '<div class="card-foot"><button class="btn" data-x="cancel">取消</button><span class="spacer"></span>' +
          (step > 1 ? '<button class="btn" data-x="prev">' + icon('arrow-left') + '上一步</button>' : '') +
          (step < 3 ? '<button class="btn btn-primary" data-x="next">下一步' + icon('arrow-right') + '</button>' : '<button class="btn btn-lg btn-primary" data-x="submit">' + icon('send') + '提交申请</button>') + '</div></section>' +
          '<div class="col">' + P.card('申请流程', '<div class="tl">' + flow() + '</div>', { icon: 'list-checks' }) +
          P.card('Let\'s Encrypt 速率限制', '<ul class="bullets"><li>同一组域名每周最多 <b>5</b> 张重复证书</li><li>每个注册域名每周最多 <b>50</b> 张</li><li>每个账户每小时最多 <b>10</b> 次验证失败</li><li>开发测试请使用 <b>Staging</b> 环境</li></ul>', { icon: 'info' }) + '</div>';
        bind();
      }
      function bind() {
        $$('[data-x]', wz).forEach(function (b) { b.onclick = function () {
          var x = b.dataset.x;
          if (x === 'cancel') P.go('/certificates');
          else if (x === 'prev') { step--; paint(); }
          else if (x === 'next') {
            if (step === 1) {
              var primary = $('input[name=primary]', wz).value.trim();
              if (!/^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$/i.test(primary)) { P.toast('error', '主域名格式不正确', '请输入完整域名，例如 api.example.com'); return; }
              var envEl = $('#envP .rc.active', wz);
              wiz = { primary: primary, env: envEl ? envEl.dataset.v : 'staging' };
              var cand = D.providers.filter(function (p) { return primary.indexOf(p.zone) >= 0; });
              wiz.provCred = cand.length ? cand[0].cred : 'VALID';
              if (cand.length) { var sel = $('select[name=provider]', wz); if (sel) sel.value = cand[0].id; }
              step = 2; paint();
              if (cand.length) { var s2 = $('select[name=provider]', wz); if (s2) s2.value = cand[0].id; }
              var hint = $('#provHint', wz); if (hint) hint.innerHTML = cand.length ? '已根据 <b class="mono">' + P.esc(cand[0].zone) + '</b> 自动匹配「' + P.esc(cand[0].name) + '」' : '<span style="color:var(--amber-text)">未找到匹配的 DNS Zone，请手动选择</span>';
            } else {
              var sv = P.server(Number($('select[name=server]', wz).value)), pv = P.provider(Number($('select[name=provider]', wz).value));
              if (!sv || !pv) { P.toast('error', '请选择目标服务器与 DNS 服务商'); return; }
              wiz.serverName = sv.name; wiz.provName = pv.name; wiz.provCred = pv.cred; wiz.ssh = sv.ssh; wiz.sslPath = sv.sslPath;
              step = 3; paint();
            }
          } else if (x === 'submit') {
            P.simulate([{ label: '校验域名与关联配置', meta: wiz.primary }, { label: '检查 DNS 服务商凭证', meta: wiz.provName }, { label: '检查 ACME 账户', meta: wiz.env === 'production' ? 'Production' : 'Staging' }, { label: '创建证书申请任务', meta: 'T-20261130-0031' }],
              { title: '正在提交申请', sub: wiz.primary, failAt: (wiz.provCred === 'VALID' && wiz.ssh === 'ONLINE') ? null : 1, failText: '预检未通过，请返回上一步修正配置', doneText: '任务已进入队列，签发后将自动部署', onDone: function (failed) { if (!failed) setTimeout(function () { P.go('/tasks/31'); }, 900); } });
          }
        }; });
        var tag = $('#sanInput', wz);
        if (tag) {
          tag.onkeydown = function (e) {
            if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); var v = tag.value.trim().replace(/,$/, '').toLowerCase(); if (v && sans.indexOf(v) < 0) { sans.push(v); paint(); } }
            else if (e.key === 'Backspace' && !tag.value && sans.length) { sans.pop(); paint(); }
          };
          $$('[data-rm]', wz).forEach(function (r) { r.onclick = function () { sans.splice(Number(r.dataset.rm), 1); paint(); }; });
          var pick = $('#pickDomain', wz); if (pick) pick.onchange = function () { if (pick.value) { $('input[name=primary]', wz).value = pick.value; } };
          $$('#envP .rc', wz).forEach(function (r) { r.onclick = function () { $$('#envP .rc', wz).forEach(function (x) { x.classList.remove('active'); }); r.classList.add('active'); }; });
        }
      }
      paint();
    }
  });

  /* ================= 部署记录 ================= */
  P.DEPLOY_STEPS = ['建立 SSH 连接', '上传临时证书文件', 'SHA-256 完整性校验', '证书与私钥匹配检查', '设置权限（644 / 600）', '创建新版本目录 releases/', '切换 current 软链', 'nginx -t 配置检查', 'nginx -s reload', 'HTTPS 健康检查'];
  P.deploySteps = function (d) {
    var failAt = { CONNECT: 0, UPLOAD: 1, VERIFY: 2, MATCH: 3, NGINX: 7, HEALTH: 9 }[d.failCode || (d.status === 'FAILED' ? (d.error && d.error.indexOf('SSH') >= 0 ? 'CONNECT' : 'HEALTH') : d.status === 'ROLLED_BACK' ? 'NGINX' : null)];
    var steps = P.DEPLOY_STEPS.map(function (label, i) { return { label: label, status: failAt == null ? 'ok' : i < failAt ? 'ok' : i === failAt ? 'fail' : 'wait' }; });
    if (failAt != null) steps.push({ label: '回滚到上一版本 ' + (d.prev !== '-' ? d.prev : ''), status: d.status === 'ROLLED_BACK' ? 'ok' : d.status === 'FAILED' ? 'ok' : 'wait' });
    return steps;
  };
  P.deployLog = function (d) {
    var c = P.cert(d.certId), s = P.server(d.serverId), date = d.time.slice(0, 10), t = d.time.slice(11);
    var ts = function (ms) { return '[' + date + ' ' + t + '.' + String(ms).padStart(3, '0') + ']'; };
    var metas = ['（' + s.host + ':' + s.port + ' · ' + (s.latency || 9) + 'ms）', '（.incoming/' + d.no.slice(-4) + '/ · 2 个文件）', '（' + d.checksum + ' 一致）', '（公钥指纹一致）', '（privkey 600 / fullchain 644）', '（releases/' + d.version + '/）', '（current -> releases/' + d.version + '）', '（syntax is ok / test is successful）', '（reload 信号已发送）', '（200 OK · 线上指纹一致）'];
    var lines = [[ts(12), 'STEP', '任务开始：' + d.no + ' · 证书 ' + c.name + ' → ' + s.name]];
    P.deploySteps(d).forEach(function (st, i) {
      var at = ts(12 + (i + 1) * 837 % 1000), meta = metas[i] || '';
      if (st.status === 'ok') lines.push([at, 'INFO', '<span class="ok">✓</span> ' + st.label + meta]);
      else if (st.status === 'fail') lines.push([at, 'ERROR', '<span class="err">✗ ' + st.label + ' 失败</span>'], [at, 'ERROR', '<span class="err">' + P.esc(d.error || (d.status === 'ROLLED_BACK' ? 'nginx: [emerg] SSL_CTX_use_PrivateKey_file(.../privkey.pem) failed (key values mismatch)' : '健康检查未通过')) + '</span>']);
      else lines.push([at, 'DEBUG', '<span class="dim">- ' + st.label + '（未执行）</span>']);
    });
    lines.push([ts(988), 'SUCCESS', '任务结束：' + (d.status === 'SUCCESS' ? '部署成功' : d.status === 'ROLLED_BACK' ? '部署失败（已回滚）' : '部署失败')]);
    return lines;
  };
  P.openDeployment = function (id) {
    var d = P.deployment(id); if (!d) return;
    var c = P.cert(d.certId), s = P.server(d.serverId), steps = P.deploySteps(d);
    P.drawer({ width: 'w-lg', title: '<span class="mono">' + d.no + '</span> ' + pill(M.DEPLOY, d.status), sub: c.name + ' → ' + s.name + ' · ' + d.time,
      body: P.kv([['证书', c.name], ['目标服务器', s.name + ' · ' + s.host, 'mono'], ['版本', 'releases/' + d.version, 'mono'], ['上一版本', d.prev === '-' ? '—（首次部署）' : 'releases/' + d.prev, 'mono'], ['SHA-256 校验值', d.checksum, 'mono'], ['触发方式', d.by + (d.taskId ? ' · 任务 ' + P.task(d.taskId).no : '')]]) +
        (d.error ? '<div class="mt">' + P.notice('danger', '失败原因', P.esc(d.error)) + '</div>' : '') +
        '<div class="mt"><div class="setting-title" style="font-size:13px;margin-bottom:10px">' + icon('layers') + '执行步骤</div><div class="chk">' + steps.map(function (st, i) { return '<div class="chk-row ' + st.status + '">' + icon(st.status === 'ok' ? 'check-circle' : st.status === 'fail' ? 'x-circle' : 'clock') + '<b>' + String(i + 1).padStart(2, '0') + ' · ' + st.label + '</b><span class="meta">' + (st.status === 'ok' ? (120 + i * 837 % 900) + ' ms' : st.status === 'fail' ? '失败' : '未执行') + '</span></div>'; }).join('') + '</div></div>' +
        '<div class="mt"><div class="setting-title" style="font-size:13px;margin-bottom:10px">' + icon('terminal') + '执行日志</div>' + P.console(P.deployLog(d), 'deploy ' + d.no + ' · ' + s.user + '@' + s.host) + '</div>',
      foot: (d.status === 'SUCCESS' && d.id !== D.deployments.filter(function (x) { return x.certId === d.certId && x.status === 'SUCCESS'; })[0].id ? '<button class="btn btn-danger" data-x="rollback">' + icon('rollback') + '回滚到此版本</button>' : '') + (d.status !== 'SUCCESS' ? '<button class="btn btn-primary" data-x="redeploy">' + icon('send') + '重新部署</button>' : '') + '<button class="btn" data-close>关闭</button>',
      onOpen: function (w) { $('[data-close]', w).onclick = P.closeDrawer; var rb = $('[data-x=rollback]', w); if (rb) rb.onclick = function () { P.closeDrawer(); P.confirm({ title: '回滚证书版本', danger: true, okText: '确认回滚', icon: 'rollback', text: '将 <b>' + P.esc(s.name) + '</b> 上的 current 软链指回 <b class="mono">releases/' + d.version + '</b>，随后执行 nginx -t 与 reload。', onOk: function () { P.taskToast('回滚', 'T-20261130-0038'); } }); }; var rd = $('[data-x=redeploy]', w); if (rd) rd.onclick = function () { P.closeDrawer(); P.taskToast('重新部署', 'T-20261130-0039'); }; } });
  };

  P.route('/deployments', {
    title: '部署记录',
    render: function (el, params, q) {
      P.listPage(el, {
        title: '证书部署记录', desc: '每次部署生成独立的版本目录并原子切换 current；检查失败自动回滚，历史版本可用于回滚',
        tab: q.status || 'ALL',
        actions: '<button class="btn" data-export>' + icon('file-text') + '导出记录</button>',
        tabs: [{ key: 'ALL', label: '全部' }, { key: 'SUCCESS', label: '成功' }, { key: 'ROLLED_BACK', label: '已回滚', cls: 'warn' }, { key: 'FAILED', label: '失败', cls: 'danger' }],
        toolbar: function () { return P.searchInput('搜索证书、服务器、版本号') + P.select('server', [['', '全部服务器']].concat(D.servers.map(function (s) { return [s.id, s.name]; })), ''); },
        filter: function (d, st) { if (st.tab !== 'ALL' && d.status !== st.tab) return false; var c = P.cert(d.certId), s = P.server(d.serverId); return !st.q || (d.no + c.name + s.name + d.version).toLowerCase().indexOf(st.q) >= 0; },
        rows: function () { return D.deployments; },
        rowCls: function (d) { return d.status === 'FAILED' ? 'hl-red' : d.status === 'ROLLED_BACK' ? 'hl-amber' : ''; },
        columns: function () { return [
          { title: '部署编号', render: function (d) { return '<span class="mono nw" style="font-weight:600;font-size:12.5px">' + d.no + '</span>'; } },
          { title: '证书', render: function (d) { return P.certCell(P.cert(d.certId)); } },
          { title: '目标服务器', render: function (d) { return P.serverCell(P.server(d.serverId)); } },
          { title: '版本', pri: 'lg', render: function (d) { return '<span class="mono" style="font-size:12px;color:var(--t2)">' + d.version + '</span>'; } },
          { title: '校验值', pri: 'xl', render: function (d) { return '<span class="mono" style="font-size:12px;color:var(--t2)">' + d.checksum + '</span>'; } },
          { title: '状态', render: function (d) { return pill(M.DEPLOY, d.status); } },
          { title: 'Nginx / 健康', render: function (d) { return '<div class="nw">' + pill(M.CHK, d.nginx) + ' ' + pill(M.CHK, d.health) + '</div>'; } },
          { title: '部署时间', render: function (d) { return '<div class="nw"><span class="mono" style="font-size:12px">' + d.time.slice(0, 10) + ' ' + d.time.slice(11) + '</span><div class="sub">' + d.by + '</div>'; } },
          { title: '', tdCls: 'r', render: function (d) { return P.rowActions([{ act: 'log', icon: 'terminal', text: '日志', cls: 'btn-soft' }, { act: 'rollback', icon: 'rollback', tip: '回滚到此版本' }].filter(function (a) { return !(a.act === 'rollback' && d.status !== 'SUCCESS'); })); } }
        ]; },
        onRow: function (d) { P.openDeployment(d.id); },
        acts: { log: function (d) { P.openDeployment(d.id); }, rollback: function (d) { P.openDeployment(d.id); } },
        bind: function (root) { $('[data-export]', root).onclick = function () { P.toast('success', '导出任务已创建', '导出完成后可在通知中心下载'); }; }
      });
    }
  });
})(window.P);
