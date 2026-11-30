/* ============================================================
   视图：自动化管理（任务 / 续期配置 / 定时任务）、监控告警、日志
   ============================================================ */
window.P = window.P || {};
(function (P) {
  'use strict';
  var D = P.DATA, icon = P.icon, pill = P.pill, M = P.M, $ = P.$, $$ = P.$$;

  /* ================= 任务：步骤与日志生成 ================= */
  var STEP_DEFS = {
    CERT_ISSUE: ['预检：域名 / 重复覆盖 / DNS 凭证 / ACME 账户', '创建 ACME 订单与密钥', '添加 _acme-challenge TXT 记录', '等待 DNS 传播并完成验证', "Let's Encrypt 签发证书", '解析证书元数据并入库', '创建证书部署任务'],
    CERT_RENEW: ['certbot renew 判断是否进入续期窗口', 'DNS-01 验证（TXT 记录）', '签发新证书', '触发 Deploy Hook', '创建证书部署任务'],
    SERVER_CHECK: ['建立 SSH 连接并校验 Host Key', '检测 Nginx 运行状态', '检查磁盘空间', '检查证书部署目录权限'],
    DNS_CHECK: ['读取域名列表', '查询 A / CNAME 解析记录', '比对解析地址与所属服务器', '检查 _acme-challenge 残留记录', '校验 DNS 服务商凭证'],
    CERT_VERIFY: ['读取 Certbot lineage', '解析证书（序列号 / 指纹 / 有效期）', '校验证书链', '证书与私钥匹配', '比对线上指纹'],
    HTTPS_CHECK: ['遍历已部署证书', 'TLS 握手（SNI）', '读取线上证书', '指纹比对', '记录检测结果'],
    NGINX_CHECK: ['建立 SSH 连接', 'nginx -t', '检查证书文件引用'],
    CERT_ROLLBACK: ['定位目标版本目录', '切换 current 软链', 'nginx -t', 'nginx -s reload', 'HTTPS 健康检查'],
    NOTIFICATION: ['渲染告警内容', '企业微信机器人', '邮件通知', '站内通知']
  };
  var QUEUE = { CERT_ISSUE: 'heavy', CERT_RENEW: 'heavy', CERT_DEPLOY: 'heavy', NOTIFICATION: 'io' };
  P.taskSteps = function (t) {
    var labels = t.type === 'CERT_DEPLOY' ? P.DEPLOY_STEPS : STEP_DEFS[t.type] || ['执行任务'];
    var active = t.status === 'FAILED' ? (t.failAt != null ? t.failAt : labels.length - 1) : t.status === 'RUNNING' ? (t.runAt != null ? t.runAt : 0) : null;
    return labels.map(function (label, i) { return { label: label, status: t.status === 'SUCCESS' ? 'ok' : t.status === 'FAILED' ? (i < active ? 'ok' : i === active ? 'fail' : 'wait') : t.status === 'RUNNING' ? (i < active ? 'ok' : i === active ? 'run' : 'wait') : 'wait' }; });
  };
  function secs(t) { if (!t.startAt || !t.endAt) return null; return Math.round((new Date(t.endAt.replace(' ', 'T') + ':00') - new Date(t.startAt.replace(' ', 'T') + ':00')) / 1000); }
  P.taskDuration = function (t) { var s = secs(t); if (s == null) return t.status === 'RUNNING' ? '进行中' : '—'; return s < 60 ? s + ' 秒' : Math.floor(s / 60) + ' 分 ' + (s % 60) + ' 秒'; };
  P.taskLog = function (t) {
    var date = t.createdAt.slice(0, 10), tm = (t.startAt || t.createdAt).slice(11);
    var ts = function (ms) { return '[' + date + ' ' + tm + '.' + String(ms).padStart(3, '0') + ']'; };
    var cid = 'cscm-' + String((0x9e3779b9 * t.id) >>> 0).padStart(8, '0') + String((0x85ebca6b * t.id) >>> 0).padStart(8, '0');
    var lines = [[ts(4), 'INFO', '任务 ' + t.no + ' 已创建 · 队列 cscm.' + (QUEUE[t.type] || 'io') + ' · 触发：' + t.trigger + '（' + t.by + '）']];
    if (t.status === 'PENDING') { lines.push([ts(5), 'INFO', '<span class="dim">等待 Worker 领取…</span>']); return lines; }
    if (t.status === 'CANCELLED') { lines.push([ts(5), 'WARN', '<span class="wr">任务已取消（未执行）</span>']); return lines; }
    if (t.status === 'SKIPPED') { lines.push([ts(210), 'INFO', 'certbot renew：所有证书均未进入续期窗口（剩余有效期 &gt; 1/3）'], [ts(211), 'SUCCESS', '任务结束：已跳过，无需续期']); return lines; }
    lines.push([ts(6), 'INFO', 'Worker 领取任务 · celery_id ' + cid]);
    P.taskSteps(t).forEach(function (s, i) {
      var at = ts(20 + (i + 1) * 1731 % 1000);
      if (s.status === 'ok') lines.push([at, 'STEP', '<span class="ok">✓</span> ' + s.label]);
      else if (s.status === 'fail') lines.push([at, 'ERROR', '<span class="err">✗ ' + s.label + '</span>'], [at, 'ERROR', '<span class="err">' + P.esc(t.error || '执行失败') + '</span>']);
      else if (s.status === 'run') lines.push([at, 'STEP', '<span class="wr">● ' + s.label + '…</span>（进度 ' + t.progress + '%）']);
      else lines.push([at, 'DEBUG', '<span class="dim">- ' + s.label + '</span>']);
    });
    if (t.status === 'FAILED' && t.retry >= t.maxRetry) lines.push([ts(990), 'ERROR', '已达最大重试次数 ' + t.maxRetry + '，停止重试并触发告警']);
    if (t.status === 'SUCCESS') lines.push([ts(990), 'SUCCESS', '任务结束：成功 · 耗时 ' + P.taskDuration(t)]);
    else if (t.status === 'FAILED') lines.push([ts(991), 'ERROR', '任务结束：失败（已重试 ' + t.retry + ' / ' + t.maxRetry + '）']);
    return lines;
  };
  P.openTask = function (id, asPage) {
    var t = P.task(id); if (!t) return;
    var tt = P.TTYPE[t.type], c = P.cert(t.certId), s = P.server(t.serverId), dm = P.domain(t.domainId);
    var stepsHtml = '<div class="chk">' + P.taskSteps(t).map(function (st, i) {
      var ico = st.status === 'ok' ? 'check-circle' : st.status === 'fail' ? 'x-circle' : st.status === 'run' ? 'refresh' : 'clock';
      return '<div class="chk-row ' + st.status + '">' + icon(ico, st.status === 'run' ? 'spin' : '') + '<b>' + st.label + '</b><span class="meta">' + (st.status === 'ok' ? (180 + i * 1371 % 2400) + ' ms' : st.status === 'fail' ? '失败' : st.status === 'run' ? '执行中 · ' + t.progress + '%' : '未执行') + '</span></div>';
    }).join('') + '</div>' + (t.status === 'RUNNING' ? '<div class="mt"><div style="display:flex;justify-content:space-between;font-size:12px;color:var(--t3);margin-bottom:6px"><span>整体进度</span><b style="color:var(--p-strong)">' + t.progress + '%</b></div><div class="bar" style="width:100%;height:8px"><i style="width:' + t.progress + '%;background:var(--p-grad)"></i></div></div>' : '');
    var info = P.kv([['关联证书', c ? '<a class="link mono" href="#/certificates/' + c.id + '">' + P.esc(c.name) + '</a>' : '—', 'mono'], ['关联服务器', s ? '<a class="link" href="#/servers/' + s.id + '">' + P.esc(s.name) + '</a>' : '—'], ['关联域名', dm ? '<span class="mono">' + dm.name + '</span>' : '—', 'mono'], ['任务类型', P.ttypeName(t.type)], ['触发方式', t.trigger + ' · ' + t.by], ['队列', 'cscm.' + (QUEUE[t.type] || 'io'), 'mono'], ['创建时间', t.createdAt, 'mono'], ['开始时间', t.startAt || '—', 'mono'], ['结束时间', t.endAt || '—', 'mono'], ['执行耗时', P.taskDuration(t)], ['重试次数', t.retry + ' / ' + t.maxRetry], ['任务编号', t.no, 'mono']]);
    var err = t.error ? P.notice('danger', '错误信息', P.esc(t.error)) : '';
    var acts = (t.status === 'FAILED' || t.status === 'CANCELLED' ? '<button class="btn btn-primary" data-x="retry">' + icon('refresh') + '重试任务</button>' : '') + (['PENDING', 'QUEUED'].indexOf(t.status) >= 0 ? '<button class="btn btn-danger" data-x="cancel">' + icon('x') + '取消任务</button>' : '') + '<button class="btn" data-x="copy">' + icon('copy') + '复制编号</button>';
    var logs = P.console(P.taskLog(t), 'celery@' + (QUEUE[t.type] || 'io') + '-worker1 · ' + t.no);
    var body = stepsHtml + '<div class="mt"><div class="setting-title" style="font-size:13px;margin-bottom:10px">' + icon('terminal') + '执行日志</div>' + logs + '</div>';
    var right = P.card('任务信息', info, { icon: 'hash' }) + (err ? '<div class="mt">' + err + '</div>' : '');
    var after = function (w) {
      $$('[data-x]', w).forEach(function (b) { b.onclick = function () {
        var x = b.dataset.x;
        if (x === 'retry') { P.closeDrawer(); P.taskToast('重试', t.no); }
        else if (x === 'cancel') { P.closeDrawer(); P.toast('info', '任务已取消', t.no); }
        else { try { navigator.clipboard.writeText(t.no); } catch (e) { /* file:// 下可能不可用 */ } P.toast('success', '已复制', t.no); }
      }; });
    };
    if (asPage) return {
      head: P.pageHead('<span class="detail-ico sm" style="background:linear-gradient(135deg,' + (tt[2] === 'green' ? '#12b76a,#4ade9a' : tt[2] === 'red' ? '#ef4444,#fb7f87' : tt[2] === 'violet' ? '#7b61ff,#b388ff' : '#3d63f5,#6f8bff') + ')">' + icon(tt[0]) + '</span><span class="mono" style="font-size:19px">' + t.no + '</span> ' + P.taskPill(t),
        t.name + ' · ' + t.trigger + ' · ' + t.by + ' · <span class="mono">' + t.createdAt + '</span>', acts, { back: '/tasks', backText: '任务列表' }),
      // 左列：执行步骤卡 + 日志卡（步骤区与日志台各自滚动）；右列：任务信息
      body: '<div class="detail-grid"><div class="col hold">' + P.card('执行步骤', stepsHtml, { icon: 'list-checks' }) +
        '<section class="card console-card"><div class="card-body">' + logs + '</div></section></div>' +
        '<div class="col">' + P.card('任务信息', info, { icon: 'hash' }) + (err ? '<div>' + err + '</div>' : '') + '</div></div>',
      bind: after };
    P.drawer({ width: 'w-lg', title: '<span class="mono">' + t.no + '</span> ' + P.taskPill(t), sub: t.name + ' · ' + t.trigger + ' · ' + t.by, body: body + '<div class="mt">' + P.card('任务信息', info + err, { icon: 'hash' }) + '</div>', foot: acts + '<button class="btn" data-close>关闭</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeDrawer; after(w); } });
  };

  P.route('/tasks', {
    title: '任务管理',
    render: function (el, params, q) {
      var tabMap = { FAILED: 'FAILED', RUNNING: 'ACTIVE', SUCCESS: 'SUCCESS' };
      P.listPage(el, {
        title: '任务管理', desc: '证书申请、续期、部署与检测均为异步任务；同任务编号可追溯完整执行步骤与日志',
        tab: tabMap[q.status] || 'ALL',
        actions: '<button class="btn" data-batch="retry">' + icon('refresh') + '重试全部失败任务</button><button class="btn btn-primary" data-batch="refresh">' + icon('check') + '刷新</button>',
        tabs: [{ key: 'ALL', label: '全部' }, { key: 'ACTIVE', label: '等待 / 执行中' }, { key: 'SUCCESS', label: '成功' }, { key: 'FAILED', label: '失败', cls: 'danger' }, { key: 'DONE', label: '取消 / 跳过' }],
        toolbar: function () { return P.searchInput('搜索任务编号、名称') + P.select('type', [['', '全部类型']].concat(Object.keys(P.TTYPE).map(function (k) { return [k, P.TTYPE[k][1]]; })), ''); },
        filter: function (t, st) {
          if (st.tab === 'ACTIVE' && ['PENDING', 'QUEUED', 'RUNNING', 'RETRYING'].indexOf(t.status) < 0) return false;
          if ((st.tab === 'SUCCESS' || st.tab === 'FAILED') && t.status !== st.tab) return false;
          if (st.tab === 'DONE' && ['CANCELLED', 'SKIPPED'].indexOf(t.status) < 0) return false;
          return !st.q || (t.no + t.name).toLowerCase().indexOf(st.q) >= 0;
        },
        rows: function () { return D.tasks; },
        rowCls: function (t) { return t.status === 'FAILED' ? 'hl-red' : ''; },
        columns: function () { return [
          { title: '任务编号', render: function (t) { return '<b class="mono" style="font-size:12.5px">' + t.no + '</b><div class="sub">' + t.trigger + ' · ' + t.by + '</div>'; } },
          { title: '类型', render: function (t) { var tt = P.TTYPE[t.type]; return '<div class="ncell">' + P.ttypeBadge(t.type) + '<span style="font-size:12.5px">' + tt[1] + '</span></div>'; } },
          { title: '任务名称', render: function (t) { return '<span style="font-weight:500">' + t.name + '</span>'; } },
          { title: '状态', render: function (t) { return '<div>' + P.taskPill(t) + (t.status === 'RUNNING' ? '<div class="bar" style="width:84px;margin-top:6px"><i style="width:' + t.progress + '%;background:var(--p-grad)"></i></div>' : '') + '</div>'; } },
          { title: '开始 / 结束', render: function (t) { return '<span class="mono" style="font-size:12px">' + (t.startAt || '—').slice(5) + '</span><div class="sub mono">' + (t.endAt ? t.endAt.slice(5) : '—') + ' · ' + P.taskDuration(t) + '</div>'; } },
          { title: '重试', render: function (t) { return '<span class="num" style="font-weight:600">' + t.retry + ' <span class="muted" style="font-weight:400">/ ' + t.maxRetry + '</span></span>'; } },
          { title: '', tdCls: 'r', render: function (t) { return P.rowActions([{ act: 'view', icon: 'eye', text: '详情', cls: 'btn-soft' }].concat(t.status === 'FAILED' ? [{ act: 'retry', icon: 'refresh', text: '重试' }] : []).concat(['PENDING', 'QUEUED'].indexOf(t.status) >= 0 ? [{ act: 'cancel', icon: 'x', text: '取消', cls: 'link-danger' }] : [])); } }
        ]; },
        onRow: function (t) { P.go('/tasks/' + t.id); },
        acts: { view: function (t) { P.go('/tasks/' + t.id); }, retry: function (t) { P.taskToast('重试', t.no); }, cancel: function (t) { P.toast('info', '任务已取消', t.no); } },
        bind: function (root) {
          $('[data-batch=retry]', root).onclick = function () { P.confirm({ title: '重试全部失败任务', text: '将对 <b>' + D.tasks.filter(function (t) { return t.status === 'FAILED'; }).length + '</b> 个失败任务重新入队。每个任务的重试计数将重置为 0（上限 ' + 3 + ' 次）。', okText: '全部重试', onOk: function () { P.toast('success', '已重新入队 4 个任务'); } }); };
          $('[data-batch=refresh]', root).onclick = function () { P.currentList.refresh(); P.toast('info', '已刷新'); };
        }
      });
    }
  });

  P.route('/tasks/:id', {
    title: '任务详情', menuKey: 'tasks',
    render: function (el, params) {
      var v = P.openTask(Number(params.id), true); if (!v) { el.innerHTML = P.frame('', P.empty('任务不存在')); return; }
      el.innerHTML = P.frame(v.head, v.body);
      v.bind(el);
    }
  });

  /* ================= 自动续期配置 ================= */
  P.route('/automation/renewal', {
    title: '自动续期配置', menuKey: 'renewal',
    render: function (el) {
      var rows = D.certs.filter(function (c) { return c.status !== 'PENDING'; });
      var body = '<div class="col">' +
        P.card('续期策略', '<div style="display:grid;gap:10px"><div class="switch-row"><div><b>全局自动续期</b><span>关闭后仅可手动续期，所有证书停止自动续期</span></div>' + P.switch(true) + '</div>' +
          P.field('续期检查计划（Cron）', '<div class="input-group">' + P.input('cron', '', { value: '17 3,15 * * *', cls: 'mono' }) + '<span class="suffix">Asia/Shanghai</span></div>', { hint: 'Certbot 官方建议每日运行两次，可更早发现网络或验证异常；分钟数随机避免整点拥堵' }) +
          P.field('续期窗口', P.input('win', '', { value: '由 Certbot 判断（约剩余 30 天）', cls: '' }), { hint: '不人为固定间隔重新申请，避免触发 Let\'s Encrypt 速率限制' }) + '</div>', { icon: 'refresh' }) +
        P.card('失败重试', '<div class="form-grid">' + P.field('最大自动重试', '<div class="input-group">' + P.input('mr', '', { value: 3, type: 'number' }) + '<span class="suffix">次</span></div>') + P.field('连续失败告警阈值', '<div class="input-group">' + P.input('fa', '', { value: 3, type: 'number' }) + '<span class="suffix">次</span></div>') + P.field('退避策略', P.select('bo', [['inc', '递增等待 5 分钟 → 15 分钟 → 60 分钟'], ['fixed', '固定间隔 15 分钟']])) + P.field('超过重试上限后', P.select('af', [['alert', '标记失败并告警'], ['alert_disable', '标记失败、告警并关闭自动续期']])) + '</div><div class="mt">' + P.notice('warn', '续期失败不影响其他证书', '续期失败时保留原有有效证书，仅对该证书停止重试并告警；其他证书的正常续期不受影响。') + '</div>', { icon: 'alert-triangle' }) +
        P.card('Deploy Hook', '<div style="display:grid;gap:10px"><div class="switch-row"><div><b>续期成功后自动部署</b><span>Hook 读取 $RENEWED_LINEAGE 并创建部署任务</span></div>' + P.switch(true) + '</div>' + P.field('Hook 脚本路径', P.input('hook', '', { value: '/opt/cscm/hooks/deploy-hook.sh', cls: 'mono' })) + '<div class="form-grid">' + P.field('并发部署任务上限', '<div class="input-group">' + P.input('mc', '', { value: 3, type: 'number' }) + '<span class="suffix">个</span></div>') + P.field('单服务器并发上限', '<div class="input-group">' + P.input('ps', '', { value: 1, type: 'number' }) + '<span class="suffix">个</span></div>') + '</div></div>', { icon: 'zap' }) +
        '</div>' +
        P.card('证书续期计划', '<div style="margin-bottom:12px" class="chips"><span class="tag tag-green">开启自动续期 ' + rows.filter(function (c) { return c.autoRenew; }).length + '</span><span class="tag tag-amber">即将进入续期窗口 ' + rows.filter(function (c) { return P.level(c) !== 'NORMAL' && c.status !== 'EXPIRED'; }).length + '</span><span class="tag tag-rose">已过期 ' + rows.filter(function (c) { return c.status === 'EXPIRED'; }).length + '</span></div>' +
          P.table([
            { title: '证书', render: function (c) { return '<div class="nw"><b style="font-weight:600">' + P.esc(c.name) + '</b><div class="sub mono">到期 ' + c.notAfter + '</div></div>'; } },
            { title: '预计续期窗口', render: function (c) { var d = new Date(new Date(c.notAfter + 'T00:00:00+08:00').getTime() - 30 * 86400000); return '<span class="mono" style="font-size:12px;color:var(--t2)">' + d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') + ' 起</span>'; } },
            { title: '自动续期', render: function (c) { return P.switch(c.autoRenew, 'sm'); } },
            { title: '自动部署', render: function (c) { return P.switch(c.autoDeploy, 'sm'); } }
          ], rows), { icon: 'calendar', sub: '全局开关优先于单个证书开关' });
      el.innerHTML = P.frame(P.pageHead('自动续期配置', '续期由 Certbot 判断（剩余有效期不足 1/3 时续期）；到期预警与自动续期是两个独立机制',
        '<button class="btn" data-x="run">' + icon('play') + '立即执行续期检查</button><button class="btn btn-primary" data-x="save">' + icon('check') + '保存配置</button>'), body, 'lay-2');
      $$('[data-x]', el).forEach(function (b) { b.onclick = function () { if (b.dataset.x === 'run') P.taskToast('续期检查', 'T-20261130-0040'); else P.toast('success', '配置已保存', '修改已记录到操作日志'); }; });
      $$('.switch', el).forEach(function (s) { s.onclick = function (e) { e.stopPropagation(); s.classList.toggle('on'); P.toast('success', '设置已保存'); }; });
    }
  });

  /* ================= 定时任务 ================= */
  P.route('/automation/schedules', {
    title: '定时任务', menuKey: 'schedules',
    render: function (el) {
      P.listPage(el, {
        title: '定时任务', desc: 'Celery Beat 调度计划（django-celery-beat，存储于 MySQL）；连续 3 次失败自动暂停并告警',
        actions: '<span class="tag tag-green" style="height:26px">' + icon('activity') + 'Beat 运行中 · Asia/Shanghai</span><button class="btn btn-primary" data-new>' + icon('plus') + '新增定时任务</button>',
        tabs: [{ key: 'ALL', label: '全部' }, { key: 'ON', label: '已启用' }, { key: 'OFF', label: '已暂停' }],
        toolbar: function () { return P.searchInput('搜索名称、任务、Cron'); },
        filter: function (s, st) { if (st.tab === 'ON' && !s.enabled) return false; if (st.tab === 'OFF' && s.enabled) return false; return !st.q || (s.name + s.task + s.crontab + s.desc).toLowerCase().indexOf(st.q) >= 0; },
        rows: function () { return D.schedules; },
        pageSize: 10,
        columns: function () { return [
          { title: '任务', render: function (s) { return '<div class="ncell"><span class="ticon ' + (s.enabled ? 'bg-violet' : 'bg-gray') + '">' + icon('calendar') + '</span><div><b style="font-size:13px">' + s.name + '</b><span class="sub mono">' + s.task + '</span></div></div>'; } },
          { title: 'Cron', render: function (s) { return '<span class="tag tag-mono">' + s.crontab + '</span>'; } },
          { title: '说明', render: function (s) { return '<span class="muted" style="font-size:12.5px">' + s.desc + '</span>'; } },
          { title: '上次执行', render: function (s) { return pill(M.RESULT, s.lastResult) + '<div class="sub mono">' + s.lastRun.slice(5) + '</div>'; } },
          { title: '下次执行', render: function (s) { return s.enabled ? '<span class="mono" style="font-size:12.5px">' + s.nextRun.slice(5) + '</span>' : '<span class="muted">—</span>'; } },
          { title: '状态', render: function (s) { return P.switch(s.enabled, 'sm'); } },
          { title: '', tdCls: 'r', render: function (s) { return P.rowActions([{ act: 'run', icon: 'play', text: '立即执行', cls: 'btn-soft' }, { act: 'edit', icon: 'edit' }, { act: 'logs', icon: 'terminal' }]); } }
        ]; },
        acts: {
          run: function (s) { P.taskToast('立即执行', 'T-20261130-004' + s.id); },
          edit: function (s) { P.modal({ width: 'w-sm', title: '编辑定时任务', sub: s.name, body: '<div class="form-grid" style="grid-template-columns:1fr">' + P.field('任务名称', P.input('n', '', { value: s.name })) + P.field('Cron 表达式', P.input('c', '', { value: s.crontab, cls: 'mono' }), { hint: '分 时 日 月 周，时区 Asia/Shanghai' }) + P.field('说明', '<textarea class="ftextarea">' + s.desc + '</textarea>') + '</div>', foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>保存</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-save]', w).onclick = function () { P.closeModal(); P.toast('success', '定时任务已更新', s.name); }; } }); },
          logs: function (s) { P.go('/logs/tasks'); }
        },
        bind: function (root) {
          $('[data-new]', root).onclick = function () { P.modal({ width: 'w-sm', title: '新增定时任务', body: '<div class="form-grid" style="grid-template-columns:1fr">' + P.field('任务名称', P.input('n', '如 cert-expiry-scan'), { req: true }) + P.field('目标任务', P.select('t', [['cscm.tasks.monitoring.scan_expiry', 'monitoring.scan_expiry'], ['cscm.tasks.certbot.renew_all', 'certbot.renew_all'], ['cscm.tasks.certificates.verify_all', 'certificates.verify_all'], ['cscm.tasks.system.backup', 'system.backup']]), { req: true, hint: '仅可选择平台已注册的 Celery 任务' }) + P.field('Cron 表达式', P.input('c', '0 2 * * *', { cls: 'mono' }), { req: true }) + P.field('说明', '<textarea class="ftextarea"></textarea>') + '</div>', foot: '<button class="btn" data-close>取消</button><button class="btn btn-primary" data-save>创建</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $('[data-save]', w).onclick = function () { P.closeModal(); P.toast('success', '定时任务已创建', '下次 Beat 心跳后生效'); }; } }); };
        }
      });
    }
  });

  /* ================= 监控：证书到期 ================= */
  P.route('/monitoring/expiry', {
    title: '证书到期监控', menuKey: 'expiry',
    render: function (el) {
      var lv = function (k) { return D.certs.filter(function (c) { return P.level(c) === k; }); };
      var buckets = [['REMIND', '15 – 30 天到期', '提醒', lv('REMIND').length, 'var(--amber)'], ['WARN', '7 – 14 天到期', '警告', lv('WARN').length, 'var(--orange)'], ['CRITICAL', '1 – 6 天到期', '严重警告', lv('CRITICAL').length, 'var(--red)'], ['EXPIRED', '已过期', '需立即处理', lv('EXPIRED').length, 'var(--rose)']];
      var soon = D.certs.filter(function (c) { return ['REMIND', 'WARN', 'CRITICAL', 'EXPIRED'].indexOf(P.level(c)) >= 0; }).sort(function (a, b) { return P.daysLeft(a.notAfter) - P.daysLeft(b.notAfter); });
      var trend = D.trend.map(function (t, i) { return { x: t.w, y: t.n, hot: i < 2 }; });
      var w = P.colW([1.6, 1], 0) - 44, ch = Math.max(90, Math.min(260, Math.round((window.innerHeight - 280) * 0.425 - 123)));
      el.innerHTML = P.frame(P.pageHead('证书到期监控', '每日 02:00 扫描全部证书；告警自动去重，恢复正常后发送恢复通知',
        '<button class="btn" data-x="scan">' + icon('refresh') + '立即扫描</button><button class="btn btn-primary" data-go="/monitoring/alerts">' + icon('bell') + '告警记录</button>'),
        '<div class="grid row-cards-5">' +
        '<div class="bucket" data-go="/certificates?status=NORMAL" style="--bc:var(--green)"><div class="bucket-head">' + icon('shield-check') + '正常（&gt;30 天）</div><div class="bucket-val" style="color:var(--green-text)">' + lv('NORMAL').length + '</div><div class="bucket-sub">暂无到期风险</div></div>' +
        buckets.map(function (b) { return '<div class="bucket" data-go="/certificates"><div class="bucket-head">' + icon('clock') + b[1] + '</div><div class="bucket-val">' + b[3] + '</div><div class="bucket-sub">' + b[2] + ' · 已通知</div></div>'; }).join('') +
        '</div>' +
        '<div class="grid g-16">' +
        P.card('未来 13 周到期分布', P.barChart(trend, { w: w, h: ch }) + '<div class="chart-legend"><span class="legend-item"><i style="background:linear-gradient(180deg,#7b61ff,#3d63f5)"></i>按周到期</span><span class="legend-item"><i style="background:#f97316"></i>14 天内需关注</span></div>', { sub: '按证书 notAfter 统计', icon: 'clock' }) +
        P.card('告警级别规则', '<table class="perm-matrix"><thead><tr><th>剩余有效期</th><th>状态</th><th>通知级别</th></tr></thead><tbody>' +
          [['> 30 天', '正常', '—'], ['15 – 30 天', '提醒', 'WARN'], ['7 – 14 天', '警告', 'WARN'], ['1 – 6 天', '严重警告', 'CRITICAL'], ['已过期', '已过期', 'CRITICAL']].map(function (r) { return '<tr><td class="mono" style="font-size:12px">' + r[0] + '</td><td style="text-align:center">' + pill(M.LEVEL, ['NORMAL', 'REMIND', 'WARN', 'CRITICAL', 'EXPIRED'][['> 30 天', '15 – 30 天', '7 – 14 天', '1 – 6 天', '已过期'].indexOf(r[0])]) + '</td><td style="text-align:center">' + (r[2] === '—' ? '<span class="muted">不通知</span>' : '<span class="tag ' + (r[2] === 'CRITICAL' ? 'tag-rose' : 'tag-amber') + '">' + r[2] + '</span>') + '</td></tr>'; }).join('') +
          '</tbody></table><div class="mt">' + P.notice('info', '独立机制', '进入预警区间不代表续期失败；续期状态以任务结果为准。') + '</div>', { icon: 'info' }) +
        '</div>' +
        P.card('', P.table([
          { title: '证书', render: function (c) { return P.certCell(c); } },
          { title: '目标服务器', render: function (c) { return P.serverCell(P.server(c.serverId)); } },
          { title: '到期时间', render: function (c) { return P.daysCell(c); } },
          { title: '级别', render: function (c) { return P.levelPill(c); } },
          { title: '自动续期', render: function (c) { return c.autoRenew ? '<span class="tag tag-green">开启</span>' : '<span class="tag">关闭</span>'; } },
          { title: '上次续期结果', render: function (c) { var t = P.tasksOfCert(c.id).filter(function (x) { return x.type === 'CERT_RENEW'; })[0]; return t ? P.taskPill(t) : '<span class="muted">—</span>'; } },
          { title: '', tdCls: 'r', render: function (c) { return P.rowActions([{ act: 'renew', icon: 'refresh', text: '立即续期', cls: 'btn-soft' }, { act: 'view', icon: 'eye' }]); } }
        ], soon, { rowCls: function (c) { return P.level(c) === 'EXPIRED' || P.level(c) === 'CRITICAL' ? 'hl-red' : ''; } }), { head: '<div class="card-head bordered"><div style="min-width:0"><h3 class="card-title">' + icon('alert-triangle') + '需关注的证书</h3><div class="card-sub">按剩余有效期升序</div></div></div>', flush: true }), 'lay-3flex');
      $('[data-x=scan]', el).onclick = function () { P.taskToast('证书到期扫描', 'T-20261130-0041'); };
      $$('[data-act]', el).forEach(function (b) { b.onclick = function () { var id = Number(b.closest('tr').dataset.row), c = P.cert(id); if (b.dataset.act === 'renew') P.taskToast('续期', 'T-20261130-0036'); else P.go('/certificates/' + c.id); }; });
    }
  });

  /* ================= 监控：服务器状态 ================= */
  P.route('/monitoring/servers', {
    title: '服务器状态监控', menuKey: 'server-mon',
    render: function (el) {
      var cards = D.servers.map(function (s) {
        var o = P.OS[s.osKind];
        var ck = function (ok, label, val, warn) { return '<div class="srv-check ' + (ok ? 'ok' : warn ? 'warn' : s.ssh === 'OFFLINE' ? 'na' : 'fail') + '">' + icon(ok ? 'check-circle' : warn ? 'alert-triangle' : s.ssh === 'OFFLINE' ? 'info' : 'x-circle') + label + '<b>' + val + '</b></div>'; };
        return '<div class="srv-card" data-go="/servers/' + s.id + '"><div class="srv-top"><span class="ncell-ico" style="background:' + o[1] + ';color:' + o[3] + ';width:40px;height:40px;border-radius:11px">' + icon('server') + '</span><div style="flex:1;min-width:0"><b style="font-size:14.5px">' + s.name + '</b><div class="muted mono" style="font-size:12px">' + s.host + ':' + s.port + '</div></div>' + pill(M.SRV, s.status) + '</div>' +
          '<div class="srv-checks">' + ck(s.ssh === 'ONLINE', 'SSH', s.latency != null ? s.latency + ' ms' : '超时') + ck(s.nginx === 'RUNNING', 'Nginx', s.nginx === 'RUNNING' ? 'v' + s.nginxVer : '未知') + ck(s.disk ? s.disk.used / s.disk.total < 0.8 : false, '磁盘', s.disk ? s.disk.used + 'G' : '—', s.disk && s.disk.used / s.disk.total >= 0.8) + ck(s.dirPerm === 'OK', '目录权限', s.dirPerm === 'OK' ? '正常' : s.dirPerm === 'WARN' ? '异常' : '—', s.dirPerm === 'WARN') + '</div>' +
          '<div style="display:flex;justify-content:space-between;align-items:center;margin-top:12px;font-size:11.5px;color:var(--t3)"><span>最近检测 ' + s.lastCheck.slice(11) + '</span><span>' + P.certsOfServer(s.id).length + ' 张证书 · ' + P.domainsOfServer(s.id).length + ' 个域名</span></div></div>';
      }).join('');
      var ch = Math.max(150, Math.min(300, window.innerHeight - 520));
      el.innerHTML = P.frame(P.pageHead('服务器状态监控', '每 5 分钟检测 SSH 连通性、Nginx 运行状态、磁盘空间与证书目录权限',
        '<span class="tag tag-green" style="height:26px">' + icon('clock') + '上次检测 10:28</span><button class="btn btn-primary" data-x="check">' + icon('activity') + '立即全量检测</button>'),
        '<div class="grid row-cards-5">' + cards + '</div>' +
        P.card('近 24 小时可用率', P.areaChart([{ x: '10:30', y: 100 }, { x: '12:30', y: 100 }, { x: '14:30', y: 80 }, { x: '16:30', y: 80 }, { x: '18:30', y: 80 }, { x: '20:30', y: 80 }, { x: '22:30', y: 80 }, { x: '00:30', y: 80 }, { x: '02:30', y: 80 }, { x: '04:30', y: 80 }, { x: '06:30', y: 80 }, { x: '08:30', y: 80 }, { x: '10:30', y: 80 }], { color: '#12b76a', w: P.colW([1], 0) - 44, h: ch }) + '<div class="chart-legend"><span class="legend-item"><i style="background:#12b76a"></i>在线率 80%（4 / 5）</span><span class="legend-item" style="color:var(--red-text)"><i style="background:#ef4444"></i>legacy-web-01 自 11-28 15:40 离线</span></div>', { sub: '按小时采样', icon: 'activity' }), 'lay-auto-1fr');
      $('[data-x=check]', el).onclick = function () { P.taskToast('服务器连接检测', 'T-20261130-0042'); };
    }
  });

  /* ================= 监控：HTTPS 健康检查 ================= */
  P.route('/monitoring/https', {
    title: 'HTTPS 健康检查', menuKey: 'https',
    render: function (el) {
      P.listPage(el, {
        title: 'HTTPS 健康检查', desc: '从中央服务器发起 TLS 握手，比对线上证书指纹与中央库是否一致；每 10 分钟自动执行',
        actions: '<button class="btn btn-primary" data-new>' + icon('play') + '立即全量检查</button>',
        tabs: [{ key: 'ALL', label: '全部' }, { key: 'PASS', label: '正常' }, { key: 'WARN', label: '警告', cls: 'warn' }, { key: 'FAIL', label: '失败', cls: 'danger' }],
        toolbar: function () { return P.searchInput('搜索域名') + '<span class="muted" style="font-size:12.5px">上次检查 2026-11-30 10:20</span>'; },
        filter: function (h, st) { if (st.tab !== 'ALL' && h.result !== st.tab) return false; return !st.q || h.domain.indexOf(st.q) >= 0; },
        rows: function () { return D.httpsChecks; },
        rowCls: function (h) { return h.result === 'FAIL' ? 'hl-red' : h.result === 'WARN' ? 'hl-amber' : ''; },
        columns: function () { return [
          { title: '域名', render: function (h) { return '<div class="ncell"><span class="ncell-ico ' + (h.result === 'PASS' ? 'bg-green' : h.result === 'FAIL' ? 'bg-red' : 'bg-amber') + '">' + icon('gauge') + '</span><div><b class="mono">' + h.domain + '</b><span class="sub">' + P.esc(h.note || 'TLS 1.3 · X25519') + '</span></div></div>'; } },
          { title: 'HTTP 状态', render: function (h) { return h.status ? '<span class="mono" style="font-weight:600">' + h.status + '</span>' : '<span class="muted">超时</span>'; } },
          { title: '握手耗时', render: function (h) { return h.handshake != null ? '<span class="num">' + h.handshake + ' ms</span>' : '—'; } },
          { title: '证书指纹', render: function (h) { return h.match ? '<span class="tag tag-green">与中央库一致</span>' : '<span class="tag tag-amber">不一致</span>'; } },
          { title: '证书链', render: function (h) { return h.chain ? '<span class="tag tag-green">完整</span>' : '<span class="tag">—</span>'; } },
          { title: '结果', render: function (h) { return pill(M.HTTP, h.result); } },
          { title: '检查时间', pri: 'lg', render: function (h) { return '<span class="mono" style="font-size:12px;color:var(--t2)">' + h.time + '</span>'; } },
          { title: '', tdCls: 'r', render: function () { return P.rowActions([{ act: 're', icon: 'refresh', text: '重新检查', cls: 'btn-soft' }, { act: 'view', icon: 'eye' }]); } }
        ]; },
        onRow: function (h) { P.go('/certificates/' + h.certId); },
        acts: { re: function (h) { P.taskToast('HTTPS 检查', 'T-20261130-0043'); }, view: function (h) { P.go('/certificates/' + h.certId); } },
        bind: function (root) { $('[data-new]', root).onclick = function () { P.taskToast('HTTPS 健康检查', 'T-20261130-0044'); }; }
      });
    }
  });

  /* ================= 监控：告警记录 ================= */
  var ALERT_TYPE = { CERT_EXPIRING: '证书即将到期', CERT_EXPIRED: '证书已过期', RENEW_FAILED: '续期失败', ISSUE_FAILED: '申请失败', SSH_FAILED: 'SSH 连接失败', DEPLOY_FAILED: '部署失败', NGINX_CHECK_FAILED: 'Nginx 检查失败', HTTPS_FAILED: 'HTTPS 检查失败', DNS_VERIFY_FAILED: 'DNS 验证失败', TASK_FAILED: '任务连续失败' };
  var CH = { EMAIL: ['mail', '邮件', 'blue'], WECOM: ['message', '企业微信', 'green'], DINGTALK: ['message', '钉钉', 'cyan'], TELEGRAM: ['send', 'Telegram', 'violet'], INAPP: ['bell', '站内', 'amber'] };
  function alertDetail(a) {
    P.modal({ width: 'w-sm', title: '告警详情', sub: a.time, body: '<div style="display:flex;gap:8px;align-items:center;margin-bottom:14px">' + pill(M.SEV, a.level) + pill(M.ALERT, a.status) + '</div><div style="font-size:14px;font-weight:650;margin-bottom:12px">' + P.esc(a.title) + '</div>' + P.kv([['告警类型', ALERT_TYPE[a.type]], ['对象', a.target, 'mono'], ['重复次数', a.repeat + ' 次'], ['首次发生', a.time, 'mono'], ['通知渠道', a.channels.map(function (c) { return CH[c][1]; }).join('、')]]) + '<div class="mt">' + P.notice('info', '恢复通知', '当对象状态恢复正常（如证书续期成功、服务器重新上线），告警将自动关闭并发送恢复通知。') + '</div>',
      foot: '<button class="btn" data-close>关闭</button>' + (a.status === 'OPEN' ? '<button class="btn btn-soft" data-a="ack">确认</button>' : '') + (a.status !== 'RESOLVED' ? '<button class="btn btn-primary" data-a="resolve">标为已恢复</button>' : ''),
      onOpen: function (w) { $('[data-close]', w).onclick = P.closeModal; $$('[data-a]', w).forEach(function (b) { b.onclick = function () { P.closeModal(); P.toast('success', b.dataset.a === 'ack' ? '告警已确认' : '告警已关闭', a.title); if (P.currentList) P.currentList.refresh(); }; }); } });
  }
  P.route('/monitoring/alerts', {
    title: '告警记录', menuKey: 'alerts',
    render: function (el) {
      P.listPage(el, {
        title: '告警记录', desc: '告警按「类型 + 对象」自动去重，重复出现只累加次数；状态恢复后自动关闭并发送恢复通知',
        actions: '<button class="btn" data-ack>' + icon('check') + '全部标为已确认</button><button class="btn btn-primary" data-go="/system/notifications">' + icon('message') + '通知配置</button>',
        tabs: [{ key: 'OPEN', label: '未处理', cls: 'danger' }, { key: 'ACK', label: '已确认', cls: 'warn' }, { key: 'RESOLVED', label: '已恢复' }, { key: 'ALL', label: '全部' }],
        toolbar: function () { return P.searchInput('搜索告警内容、对象') + P.select('sev', [['', '全部级别'], ['CRITICAL', '严重'], ['WARN', '警告'], ['INFO', '提示']], ''); },
        filter: function (a, st) { if (st.tab !== 'ALL' && a.status !== st.tab) return false; return !st.q || (a.title + a.target).toLowerCase().indexOf(st.q) >= 0; },
        rows: function () { return D.alerts; },
        rowCls: function (a) { return a.status === 'OPEN' && a.level === 'CRITICAL' ? 'hl-red' : ''; },
        columns: function () { return [
          { title: '级别', render: function (a) { return pill(M.SEV, a.level); } },
          { title: '告警内容', width: '30%', render: function (a) { return '<b style="font-weight:600">' + P.esc(a.title) + '</b><div class="sub">' + (ALERT_TYPE[a.type] || a.type) + ' · 去重键 ' + a.type.toLowerCase() + ':' + a.id + '</div>'; } },
          { title: '对象', render: function (a) { return '<span class="mono" style="font-size:12.5px">' + P.esc(a.target) + '</span>'; } },
          { title: '重复', pri: 'lg', render: function (a) { return a.repeat > 1 ? '<span class="tag tag-amber">' + a.repeat + ' 次</span>' : '<span class="tag">1 次</span>'; } },
          { title: '通知渠道', pri: 'md', render: function (a) { return '<div class="chips" style="flex-wrap:nowrap">' + a.channels.map(function (c) { return '<span class="tag">' + icon(CH[(c || '').toUpperCase()][0]) + CH[(c || '').toUpperCase()][1] + '</span>'; }).join('') + '</div>'; } },
          { title: '首次 / 最近', render: function (a) { return '<span class="mono" style="font-size:12px">' + a.time + '</span>'; } },
          { title: '状态', render: function (a) { return pill(M.ALERT, a.status); } },
          { title: '', tdCls: 'r', render: function (a) { return P.rowActions([{ act: 'view', icon: 'eye', text: '查看', cls: 'btn-soft' }].concat(a.status === 'OPEN' ? [{ act: 'ack', icon: 'check', text: '确认' }] : []).concat(a.status !== 'RESOLVED' ? [{ act: 'resolve', icon: 'check-circle', text: '恢复' }] : [])); } }
        ]; },
        onRow: alertDetail,
        acts: { view: alertDetail, ack: function (a) { P.toast('success', '告警已确认', a.title); }, resolve: function (a) { P.toast('success', '告警已关闭', a.title); } },
        bind: function (root) { $('[data-ack]', root).onclick = function () { P.toast('success', '已全部标为已确认', '未处理告警 0 条'); }; }
      });
    }
  });

  /* ================= 日志 ================= */
  function opDetail(l) {
    P.drawer({ width: 'w-lg', title: '操作日志详情', sub: '#' + String(l.id).padStart(6, '0') + ' · ' + l.time,
      body: P.kv([['操作人', l.user], ['模块', l.module], ['操作', l.action], ['对象', l.object], ['结果', pill(M.RESULT, l.result)], ['IP 地址', l.ip, 'mono'], ['User-Agent', 'Chrome 131 / macOS 15'], ['请求方法', 'POST'], ['请求路径', '/api/v1/' + (l.module === '证书管理' ? 'certificates/' : l.module === '服务器' ? 'servers/' : l.module === '域名管理' ? 'domains/' : 'system/') , 'mono'], ['耗时', (38 + l.id * 17 % 200) + ' ms'], ['Trace ID', '7f3a9c21e4b0d58a', 'mono']]) +
        '<div class="mt"><div class="setting-title" style="font-size:13px;margin-bottom:10px">' + icon('key') + '请求参数（敏感字段已脱敏）</div><div class="code">' + P.esc(JSON.stringify({ name: l.object, remark: l.detail, password: '***', token: '***' }, null, 2)) + '</div></div>' +
        '<div class="mt">' + P.notice('info', '审计说明', '所有写操作（POST / PUT / PATCH / DELETE）自动记录；密码、Token 等敏感字段以 *** 保存，日志保留 90 天。') + '</div>',
      foot: '<button class="btn" data-close>关闭</button>', onOpen: function (w) { $('[data-close]', w).onclick = P.closeDrawer; } });
  }
  P.route('/logs/operations', {
    title: '系统操作日志', menuKey: 'oplogs',
    render: function (el) {
      P.listPage(el, {
        title: '系统操作日志', desc: '记录登录、资源管理、证书申请 / 续期 / 部署、删除与系统配置变更；保留 90 天',
        actions: '<button class="btn" data-export>' + icon('file-text') + '导出</button>',
        toolbar: function () { return P.searchInput('搜索操作人、对象、操作') + P.select('mod', [['', '全部模块']].concat(['系统管理', '证书管理', '服务器', '域名管理', 'DNS 服务商', '监控告警'].map(function (m) { return [m, m]; })), '') + P.select('res', [['', '全部结果'], ['SUCCESS', '成功'], ['FAILED', '失败'], ['CANCELLED', '已取消']], ''); },
        filter: function (l, st) { return !st.q || (l.user + l.object + l.action + l.detail).toLowerCase().indexOf(st.q) >= 0; },
        rows: function () { return D.opLogs; },
        rowCls: function (l) { return l.result === 'FAILED' ? 'hl-red' : ''; },
        columns: function () { return [
          { title: '时间', render: function (l) { return '<span class="mono" style="font-size:12px">' + l.time + '</span>'; } },
          { title: '操作人', render: function (l) { return l.user === '系统' || l.user === 'unknown' ? '<span class="tag">' + l.user + '</span>' : P.avatarName(l.user); } },
          { title: '模块', render: function (l) { return '<span class="tag tag-blue">' + l.module + '</span>'; } },
          { title: '操作', render: function (l) { return '<b style="font-weight:600">' + l.action + '</b>'; } },
          { title: '对象', render: function (l) { return '<span style="font-weight:500">' + P.esc(l.object) + '</span><div class="sub ellipsis" style="max-width:260px">' + P.esc(l.detail) + '</div>'; } },
          { title: 'IP', render: function (l) { return '<span class="mono" style="font-size:12px;color:var(--t2)">' + l.ip + '</span>'; } },
          { title: '结果', render: function (l) { return pill(M.RESULT, l.result); } },
          { title: '', tdCls: 'r', render: function () { return P.rowActions([{ act: 'view', icon: 'eye' }]); } }
        ]; },
        onRow: opDetail, acts: { view: opDetail },
        bind: function (root) { $('[data-export]', root).onclick = function () { P.toast('success', '导出任务已创建'); }; }
      });
    }
  });

  P.route('/logs/tasks', {
    title: '任务执行日志', menuKey: 'tasklogs',
    render: function (el) {
      P.listPage(el, {
        title: '任务执行日志', desc: '每个任务的步骤输出与结构化日志；敏感信息（私钥、Token）已自动脱敏',
        actions: '<button class="btn" data-clean>' + icon('trash') + '清理 90 天前日志</button>',
        toolbar: function () { return P.searchInput('搜索任务编号、名称、日志内容'); },
        filter: function (t, st) { return !st.q || (t.no + t.name + (t.error || '')).toLowerCase().indexOf(st.q) >= 0; },
        rows: function () { return D.tasks; },
        rowCls: function (t) { return t.status === 'FAILED' ? 'hl-red' : ''; },
        columns: function () { return [
          { title: '任务', render: function (t) { return '<b class="mono" style="font-size:12.5px">' + t.no + '</b><div class="sub">' + t.name + '</div>'; } },
          { title: '类型', render: function (t) { return P.ttypeName(t.type); } },
          { title: '日志行数', render: function (t) { return '<span class="num">' + P.taskLog(t).length + ' 行</span>'; } },
          { title: '最后一条', render: function (t) { var l = P.taskLog(t).slice(-1)[0]; return '<span class="mono ellipsis" style="font-size:12px;max-width:300px;display:inline-block">' + l[0] + ' ' + l[2].replace(/<[^>]+>/g, '') + '</span>'; } },
          { title: '状态', render: function (t) { return P.taskPill(t); } },
          { title: '', tdCls: 'r', render: function () { return P.rowActions([{ act: 'view', icon: 'terminal', text: '查看日志', cls: 'btn-soft' }]); } }
        ]; },
        onRow: function (t) { P.openTask(t.id); }, acts: { view: function (t) { P.openTask(t.id); } },
        bind: function (root) { $('[data-clean]', root).onclick = function () { P.confirm({ title: '清理过期日志', text: '删除 90 天前的任务日志与部署步骤日志（任务记录本身保留）。', okText: '开始清理', onOk: function () { P.toast('success', '清理完成', '已删除 1,284 条过期日志'); } }); }; }
      });
    }
  });

  P.route('/logs/deployments', {
    title: '部署日志', menuKey: 'deploylogs',
    render: function (el) {
      P.listPage(el, {
        title: '部署日志', desc: '记录证书上传、文件校验、权限设置、Nginx 检查、Reload 与回滚等每个步骤的输出',
        actions: '<button class="btn" data-export>' + icon('file-text') + '导出</button>',
        toolbar: function () { return P.searchInput('搜索部署编号、证书、服务器'); },
        filter: function (d, st) { var c = P.cert(d.certId), s = P.server(d.serverId); return !st.q || (d.no + c.name + s.name + d.version).toLowerCase().indexOf(st.q) >= 0; },
        rows: function () { return D.deployments; },
        rowCls: function (d) { return d.status === 'FAILED' ? 'hl-red' : d.status === 'ROLLED_BACK' ? 'hl-amber' : ''; },
        columns: function () { return [
          { title: '部署编号', render: function (d) { return '<b class="mono" style="font-size:12.5px">' + d.no + '</b><div class="sub">' + d.time + '</div>'; } },
          { title: '证书 → 服务器', render: function (d) { return '<span style="font-weight:600">' + P.esc(P.cert(d.certId).name) + '</span> <span class="muted">→</span> <span>' + P.esc(P.server(d.serverId).name) + '</span>'; } },
          { title: '步骤', render: function (d) { var st = P.deploySteps(d); return '<span class="num">' + st.filter(function (x) { return x.status === 'ok'; }).length + ' / ' + st.length + ' 完成</span>' + (d.status !== 'SUCCESS' ? ' <span class="tag tag-rose">含回滚</span>' : ''); } },
          { title: '校验值', render: function (d) { return '<span class="mono" style="font-size:12px;color:var(--t2)">' + d.checksum + '</span>'; } },
          { title: '结果', render: function (d) { return pill(M.DEPLOY, d.status); } },
          { title: '', tdCls: 'r', render: function () { return P.rowActions([{ act: 'view', icon: 'terminal', text: '查看日志', cls: 'btn-soft' }]); } }
        ]; },
        onRow: function (d) { P.openDeployment(d.id); }, acts: { view: function (d) { P.openDeployment(d.id); } },
        bind: function (root) { $('[data-export]', root).onclick = function () { P.toast('success', '导出任务已创建'); }; }
      });
    }
  });
})(window.P);
