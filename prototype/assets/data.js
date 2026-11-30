/* ============================================================
   CSCM 原型演示数据
   - 全部为虚构数据；example.com / .cn / .net / .org 为文档保留域名
   - 演示时间冻结在 2026-11-30 10:30 (UTC+8)，保证各页面状态稳定
   ============================================================ */
window.P = window.P || {};
(function (P) {
  'use strict';
  P.NOW = new Date('2026-11-30T10:30:00+08:00');
  var D = P.DATA = {};

  D.currentUser = { name: '林晓', role: '超级管理员', initials: '林' };

  /* ---------- 服务器 ---------- */
  D.servers = [
    { id: 1, name: 'gateway-01', host: '192.168.10.11', port: 22, user: 'cscm-deploy', os: 'Ubuntu 22.04.3 LTS', osKind: 'ubuntu',
      nginx: 'RUNNING', nginxVer: '1.24.0', nginxPath: '/usr/sbin/nginx', sslPath: '/etc/nginx/ssl', ssh: 'ONLINE', latency: 12,
      disk: { used: 38, total: 200 }, dirPerm: 'OK', status: 'ENABLED', lastCheck: '2026-11-30 10:28', group: '华东机房', remark: '统一入口网关' },
    { id: 2, name: 'app-node-01', host: '192.168.10.21', port: 22, user: 'cscm-deploy', os: 'Ubuntu 22.04.4 LTS', osKind: 'ubuntu',
      nginx: 'RUNNING', nginxVer: '1.18.0', nginxPath: '/usr/sbin/nginx', sslPath: '/etc/nginx/ssl', ssh: 'ONLINE', latency: 9,
      disk: { used: 96, total: 200 }, dirPerm: 'OK', status: 'ENABLED', lastCheck: '2026-11-30 10:28', group: '华东机房', remark: '应用节点' },
    { id: 3, name: 'app-node-02', host: '192.168.10.22', port: 2222, user: 'deploy', os: 'Debian 12 (bookworm)', osKind: 'debian',
      nginx: 'RUNNING', nginxVer: '1.22.1', nginxPath: '/usr/sbin/nginx', sslPath: '/etc/nginx/ssl', ssh: 'ONLINE', latency: 11,
      disk: { used: 120, total: 200 }, dirPerm: 'OK', status: 'ENABLED', lastCheck: '2026-11-30 10:28', group: '华东机房', remark: '' },
    { id: 4, name: 'api-node-01', host: '192.168.10.31', port: 22, user: 'cscm-deploy', os: 'Ubuntu 20.04.6 LTS', osKind: 'ubuntu',
      nginx: 'RUNNING', nginxVer: '1.24.0', nginxPath: '/usr/sbin/nginx', sslPath: '/etc/nginx/ssl', ssh: 'ONLINE', latency: 8,
      disk: { used: 52, total: 100 }, dirPerm: 'WARN', status: 'ENABLED', lastCheck: '2026-11-30 10:28', group: '华南机房', remark: 'API 节点；证书目录属主待修正' },
    { id: 5, name: 'legacy-web-01', host: '192.168.10.41', port: 22, user: 'deploy', os: 'CentOS 7.9.2009', osKind: 'centos',
      nginx: 'UNKNOWN', nginxVer: '1.20.1', nginxPath: '/usr/sbin/nginx', sslPath: '/etc/nginx/ssl', ssh: 'OFFLINE', latency: null,
      disk: null, dirPerm: 'UNKNOWN', status: 'ERROR', lastCheck: '2026-11-30 10:28', group: '华南机房', remark: '旧版 Web，计划下线' }
  ];

  /* ---------- DNS 服务商 ---------- */
  D.providers = [
    { id: 1, code: 'cf', name: 'Cloudflare', short: 'CF', color: '#f6821f', type: 'cloudflare', zone: 'example.com', auth: 'API Token',
      cred: 'VALID', rotated: '2026-10-12', expires: null, status: 'ENABLED', plugin: '官方插件 dns-cloudflare', prop: 30, lastCheck: '2026-11-30 02:30', remark: '主域名' },
    { id: 2, code: 'ali', name: '阿里云解析 DNS', short: '阿里', color: '#ff6a00', type: 'aliyun', zone: 'example.cn', auth: 'AccessKey',
      cred: 'VALID', rotated: '2026-09-20', expires: null, status: 'ENABLED', plugin: '内置适配器 · Hook 模式', prop: 60, lastCheck: '2026-11-30 02:30', remark: '' },
    { id: 3, code: 'dp', name: 'DNSPod（腾讯云）', short: 'DP', color: '#1a6dff', type: 'dnspod', zone: 'example.net', auth: 'API Token',
      cred: 'EXPIRED', rotated: '2026-06-01', expires: '2026-11-25', status: 'ERROR', plugin: '内置适配器 · Hook 模式', prop: 60, lastCheck: '2026-11-30 02:30', remark: 'Token 已过期，续期会失败' },
    { id: 4, code: 'hw', name: '华为云 DNS', short: 'HW', color: '#c7000b', type: 'huaweicloud', zone: 'example.org', auth: 'AccessKey',
      cred: 'VALID', rotated: '2026-11-02', expires: null, status: 'DISABLED', plugin: '内置适配器 · Hook 模式', prop: 60, lastCheck: '2026-11-28 02:30', remark: '备用，暂不启用' }
  ];

  /* ---------- 域名 ---------- */
  D.domains = [
    { id: 1,  name: 'api.example.com',     serverId: 4, providerId: 1, recordType: 'A',     recordValue: '192.168.10.31', dns: 'OK',       certId: 1,  status: 'ACTIVE',   createdAt: '2026-08-02 10:12', remark: '开放 API' },
    { id: 2,  name: 'www.example.com',     serverId: 1, providerId: 1, recordType: 'A',     recordValue: '192.168.10.11', dns: 'OK',       certId: 2,  status: 'ACTIVE',   createdAt: '2026-08-02 10:15', remark: '主站' },
    { id: 3,  name: 'example.com',         serverId: 1, providerId: 1, recordType: 'A',     recordValue: '192.168.10.11', dns: 'OK',       certId: 2,  status: 'ACTIVE',   createdAt: '2026-08-02 10:16', remark: '裸域，跳转 www' },
    { id: 4,  name: 'static.example.com',  serverId: 1, providerId: 1, recordType: 'A',     recordValue: '192.168.10.11', dns: 'OK',       certId: 2,  status: 'ACTIVE',   createdAt: '2026-08-02 10:17', remark: '' },
    { id: 5,  name: 'admin.example.com',   serverId: 2, providerId: 1, recordType: 'A',     recordValue: '192.168.10.21', dns: 'OK',       certId: 3,  status: 'ACTIVE',   createdAt: '2026-08-20 14:02', remark: '后台' },
    { id: 6,  name: 'app.example.com',     serverId: 2, providerId: 1, recordType: 'A',     recordValue: '192.168.10.21', dns: 'OK',       certId: 4,  status: 'ACTIVE',   createdAt: '2026-08-20 14:05', remark: '' },
    { id: 7,  name: 'pay.example.com',     serverId: 3, providerId: 1, recordType: 'A',     recordValue: '192.168.10.22', dns: 'OK',       certId: 5,  status: 'ACTIVE',   createdAt: '2026-09-05 09:40', remark: '支付回调域名' },
    { id: 8,  name: 'docs.example.com',    serverId: 5, providerId: 1, recordType: 'A',     recordValue: '192.168.10.41', dns: 'OK',       certId: 6,  status: 'ACTIVE',   createdAt: '2026-08-20 11:30', remark: '' },
    { id: 9,  name: 'mail.example.com',    serverId: 3, providerId: 1, recordType: 'A',     recordValue: '192.168.10.22', dns: 'WARN',     certId: 7,  status: 'ACTIVE',   createdAt: '2026-09-04 16:20', remark: 'TXT 传播较慢' },
    { id: 10, name: 'm.example.com',       serverId: 1, providerId: 1, recordType: 'A',     recordValue: '192.168.10.11', dns: 'OK',       certId: 8,  status: 'ACTIVE',   createdAt: '2026-10-07 10:00', remark: '' },
    { id: 11, name: 'cdn.example.com',     serverId: 1, providerId: 1, recordType: 'CNAME', recordValue: 'cdn.example.net.edge', dns: 'CNAME', certId: 9,  status: 'ACTIVE',   createdAt: '2026-11-22 10:00', remark: '回源证书' },
    { id: 12, name: 'wiki.example.cn',     serverId: 2, providerId: 2, recordType: 'A',     recordValue: '192.168.10.21', dns: 'OK',       certId: 10, status: 'ACTIVE',   createdAt: '2026-09-29 15:10', remark: '' },
    { id: 13, name: 'portal.example.net',  serverId: 3, providerId: 3, recordType: 'A',     recordValue: '192.168.10.22', dns: 'WARN',     certId: 11, status: 'ACTIVE',   createdAt: '2026-10-14 09:00', remark: '' },
    { id: 14, name: 'dev.example.com',     serverId: 4, providerId: 1, recordType: 'A',     recordValue: '192.168.10.31', dns: 'OK',       certId: 12, status: 'ACTIVE',   createdAt: '2026-11-01 10:00', remark: 'Staging 环境联调' },
    { id: 15, name: 'test.example.com',    serverId: 4, providerId: 1, recordType: 'A',     recordValue: '192.168.10.31', dns: 'PENDING',  certId: 13, status: 'ACTIVE',   createdAt: '2026-11-30 10:26', remark: '申请中' },
    { id: 16, name: 'shop.example.org',    serverId: 2, providerId: 4, recordType: 'A',     recordValue: '192.168.10.21', dns: 'OK',       certId: 14, status: 'ACTIVE',   createdAt: '2026-11-26 11:00', remark: '' }
  ];

  /* ---------- 证书 ---------- */
  D.certs = [
    { id: 1,  name: 'api.example.com',      primary: 'api.example.com',     sans: [],                                              serverId: 4, env: 'production', serial: '0471a9f3c2e8b1d45a6f0c7e9b2d3a18', fp: '9f3a7c21e4b0d58a1c6f2e9b7d4a035c8e1f6b2d9a47035e8c1f2b6d4a09c17', notBefore: '2026-11-10', notAfter: '2027-02-08', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-11-10 03:17', lastDeploy: '2026-11-10 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/api.example.com' },
    { id: 2,  name: 'www 主站证书',         primary: 'www.example.com',     sans: ['example.com', 'static.example.com'],           serverId: 1, env: 'production', serial: '03b2c8d14e5f6a7b8c9d0e1f2a3b4c5d', fp: 'b81d0f6a3c9e2d47b5a8f1c0d3e6a942c7b5e8d1f0a3c6e9b2d5f8a1c4e7b0d3', notBefore: '2026-10-23', notAfter: '2027-01-21', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-10-23 03:17', lastDeploy: '2026-11-27 15:40', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/www.example.com' },
    { id: 3,  name: 'admin.example.com',    primary: 'admin.example.com',   sans: [],                                              serverId: 2, env: 'production', serial: '02c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7', fp: 'a02e8d7c6b5a4938271605f4e3d2c1b0a9988776655443311efddcc22bbaa019', notBefore: '2026-09-25', notAfter: '2026-12-24', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-09-25 03:17', lastDeploy: '2026-09-25 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/admin.example.com' },
    { id: 4,  name: 'app.example.com',      primary: 'app.example.com',     sans: [],                                              serverId: 2, env: 'production', serial: '01d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8', fp: 'c13f9e8d7c6b5a4938271605f4e3d2c1b0a98877665544332211ffeeddcc001', notBefore: '2026-09-11', notAfter: '2026-12-10', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-09-11 03:17', lastDeploy: '2026-09-11 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/app.example.com' },
    { id: 5,  name: 'pay.example.com',      primary: 'pay.example.com',     sans: [],                                              serverId: 3, env: 'production', serial: '05e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9', fp: 'd24a0f9e8d7c6b5a4938271605f4e3d2c1b0a9887766554433221100ffeedd002', notBefore: '2026-09-05', notAfter: '2026-12-04', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-09-05 03:17', lastDeploy: '2026-09-05 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/pay.example.com' },
    { id: 6,  name: 'docs.example.com',     primary: 'docs.example.com',    sans: [],                                              serverId: 5, env: 'production', serial: '06f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0', fp: 'e35b1a0f9e8d7c6b5a4938271605f4e3d2c1b0a9887766554433221100ffeedd113', notBefore: '2026-08-20', notAfter: '2026-11-18', status: 'EXPIRED', autoRenew: true,  autoDeploy: true,  lastRenew: '2026-08-20 03:17', lastDeploy: '2026-08-20 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/docs.example.com' },
    { id: 7,  name: 'mail.example.com',     primary: 'mail.example.com',    sans: [],                                              serverId: 3, env: 'production', serial: '07a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1', fp: 'f46c2b1a0f9e8d7c6b5a4938271605f4e3d2c1b0a9887766554433221100ffeedd224', notBefore: '2026-09-04', notAfter: '2026-12-03', status: 'ERROR',   autoRenew: true,  autoDeploy: true,  lastRenew: '2026-09-04 03:17', lastDeploy: '2026-09-04 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/mail.example.com', error: '续期失败：DNS 验证超时，_acme-challenge TXT 记录在 300s 内未完成传播（已重试 3 次）' },
    { id: 8,  name: 'm.example.com',        primary: 'm.example.com',       sans: [],                                              serverId: 1, env: 'production', serial: '08b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2', fp: '057d3c2b1a0f9e8d7c6b5a4938271605f4e3d2c1b0a9887766554433221100ffeedd335', notBefore: '2026-10-07', notAfter: '2027-01-05', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-10-07 03:17', lastDeploy: '2026-10-07 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/m.example.com' },
    { id: 9,  name: 'cdn.example.com',      primary: 'cdn.example.com',     sans: [],                                              serverId: 1, env: 'production', serial: '09c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f', fp: '168e4d3c2b1a0f9e8d7c6b5a4938271605f4e3d2c1b0a9887766554433221100ffeedd446', notBefore: '2026-11-22', notAfter: '2027-02-20', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-11-22 03:17', lastDeploy: '2026-11-22 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/cdn.example.com' },
    { id: 10, name: 'wiki.example.cn',      primary: 'wiki.example.cn',     sans: [],                                              serverId: 2, env: 'production', serial: '0ad0e1f2a3b4c5d6e7f8a9b0c1d2e3f4', fp: '279f5e4d3c2b1a0f9e8d7c6b5a4938271605f4e3d2c1b0a9887766554433221100ffeedd557', notBefore: '2026-09-29', notAfter: '2026-12-28', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-09-29 03:17', lastDeploy: '2026-09-29 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/wiki.example.cn' },
    { id: 11, name: 'portal.example.net',   primary: 'portal.example.net',  sans: [],                                              serverId: 3, env: 'production', serial: '0be1f2a3b4c5d6e7f8a9b0c1d2e3f4a5', fp: '38a06f5e4d3c2b1a0f9e8d7c6b5a4938271605f4e3d2c1b0a9887766554433221100ffeedd668', notBefore: '2026-10-14', notAfter: '2027-01-12', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-10-14 03:17', lastDeploy: '2026-10-14 03:18', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/portal.example.net' },
    { id: 12, name: 'dev.example.com',      primary: 'dev.example.com',     sans: [],                                              serverId: 4, env: 'staging',    serial: '0cf2a3b4c5d6e7f8a9b0c1d2e3f4a5b6', fp: '49b17a6f5e4d3c2b1a0f9e8d7c6b5a4938271605f4e3d2c1b0a9887766554433221100ffeedd779', notBefore: '2026-11-01', notAfter: '2027-01-30', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-11-01 10:22', lastDeploy: '2026-11-01 10:23', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'dev@example.com',  deployPath: '/etc/nginx/ssl/dev.example.com' },
    { id: 13, name: 'test.example.com',     primary: 'test.example.com',    sans: [],                                              serverId: 4, env: 'staging',    serial: null, fp: null,                         notBefore: null,     notAfter: null,      status: 'PENDING', autoRenew: true,  autoDeploy: true,  lastRenew: null,               lastDeploy: null,               lastVerify: null,              keyType: 'ECDSA P-256', email: 'dev@example.com',  deployPath: '/etc/nginx/ssl/test.example.com' },
    { id: 14, name: 'shop.example.org',     primary: 'shop.example.org',    sans: [],                                              serverId: 2, env: 'production', serial: '0da3b4c5d6e7f8a9b0c1d2e3f4a5b6c7', fp: '5ac28b7a6f5e4d3c2b1a0f9e8d7c6b5a4938271605f4e3d2c1b0a9887766554433221100ffeedd881', notBefore: '2026-11-26', notAfter: '2027-02-24', status: 'ACTIVE',  autoRenew: true,  autoDeploy: true,  lastRenew: '2026-11-26 11:12', lastDeploy: '2026-11-26 11:12', lastVerify: '2026-11-30 02:15', keyType: 'ECDSA P-256', email: 'ops@example.com',  deployPath: '/etc/nginx/ssl/shop.example.org' }
  ];

  /* ---------- 任务 ---------- */
  D.tasks = [
    { id: 31, no: 'T-20261130-0031', type: 'CERT_ISSUE',   name: '申请证书 test.example.com',                    certId: 13, serverId: 4, domainId: 15, status: 'RUNNING',   trigger: '手动', by: '林晓',     createdAt: '2026-11-30 10:26', startAt: '2026-11-30 10:26', endAt: null,               retry: 0, maxRetry: 3, progress: 62, step: 'DNS-01 验证', runAt: 3 },
    { id: 30, no: 'T-20261130-0030', type: 'SERVER_CHECK', name: '全量服务器连接检测',                          serverId: null,                 status: 'SUCCESS',   trigger: '定时', by: '系统',     createdAt: '2026-11-30 10:25', startAt: '2026-11-30 10:25', endAt: '2026-11-30 10:28', retry: 0, maxRetry: 1, progress: 100 },
    { id: 29, no: 'T-20261130-0029', type: 'NOTIFICATION', name: '告警通知：pay.example.com 严重警告',          certId: 5,  domainId: 7,          status: 'PENDING',   trigger: '系统', by: '系统',     createdAt: '2026-11-30 10:29', startAt: null,               endAt: null,               retry: 0, maxRetry: 3, progress: 0 },
    { id: 28, no: 'T-20261130-0028', type: 'HTTPS_CHECK',  name: 'HTTPS 健康检查：全量已部署证书',              serverId: null,                 status: 'RUNNING',   trigger: '定时', by: '系统',     createdAt: '2026-11-30 10:29', startAt: '2026-11-30 10:29', endAt: null,               retry: 0, maxRetry: 1, progress: 38, step: '检查 pay.example.com', runAt: 5 },
    { id: 27, no: 'T-20261129-0095', type: 'CERT_RENEW',   name: '续期证书 mail.example.com',                   certId: 7,  serverId: 3, domainId: 9, status: 'FAILED',    trigger: '定时', by: '系统',     createdAt: '2026-11-29 03:17', startAt: '2026-11-29 03:17', endAt: '2026-11-29 03:41', retry: 3, maxRetry: 3, progress: 100, failAt: 2,
      error: 'DNS 验证超时：_acme-challenge.mail.example.com TXT 记录在 300s 内未在权威 NS 上可见（已重试 3 次，已停止）' },
    { id: 26, no: 'T-20261129-0094', type: 'CERT_DEPLOY',  name: '部署证书 docs.example.com → legacy-web-01',   certId: 6,  serverId: 5, domainId: 8, status: 'FAILED',    trigger: '补偿', by: '系统',     createdAt: '2026-11-29 03:18', startAt: '2026-11-29 03:18', endAt: '2026-11-29 03:19', retry: 3, maxRetry: 3, progress: 100, failAt: 0,
      error: 'SSH 连接超时：192.168.10.41:22 在 10s 内无响应（服务器离线，等待恢复后补偿部署）' },
    { id: 25, no: 'T-20261129-0093', type: 'CERT_VERIFY',  name: '证书有效性检测：全量',                        serverId: null,                 status: 'SUCCESS',   trigger: '定时', by: '系统',     createdAt: '2026-11-29 02:15', startAt: '2026-11-29 02:15', endAt: '2026-11-29 02:16', retry: 0, maxRetry: 1, progress: 100 },
    { id: 24, no: 'T-20261129-0092', type: 'DNS_CHECK',    name: 'DNS 解析检测：全量域名',                      serverId: null,                 status: 'SUCCESS',   trigger: '定时', by: '系统',     createdAt: '2026-11-29 02:30', startAt: '2026-11-29 02:30', endAt: '2026-11-29 02:33', retry: 0, maxRetry: 1, progress: 100 },
    { id: 23, no: 'T-20261128-0091', type: 'CERT_RENEW',   name: '续期证书 docs.example.com',                   certId: 6,  serverId: 5, domainId: 8, status: 'FAILED',    trigger: '定时', by: '系统',     createdAt: '2026-11-28 03:17', startAt: '2026-11-28 03:17', endAt: '2026-11-28 03:19', retry: 3, maxRetry: 3, progress: 100, failAt: 1,
      error: 'ACME 拒绝：Domain not found / DNS problem: NXDOMAIN looking up TXT for _acme-challenge.docs.example.com' },
    { id: 22, no: 'T-20261128-0090', type: 'CERT_DEPLOY',  name: '部署证书 api.example.com → api-node-01',      certId: 1,  serverId: 4, domainId: 1, status: 'SUCCESS',   trigger: 'Hook', by: '系统',     createdAt: '2026-11-28 03:17', startAt: '2026-11-28 03:17', endAt: '2026-11-28 03:18', retry: 0, maxRetry: 3, progress: 100 },
    { id: 21, no: 'T-20261128-0089', type: 'CERT_RENEW',   name: '续期检查（certbot renew）',                   serverId: null,                 status: 'SUCCESS',   trigger: '定时', by: '系统',     createdAt: '2026-11-28 03:17', startAt: '2026-11-28 03:17', endAt: '2026-11-28 03:17', retry: 0, maxRetry: 1, progress: 100 },
    { id: 20, no: 'T-20261127-0088', type: 'CERT_ROLLBACK', name: '回滚证书 www 主站证书 → 20261023031742',      certId: 2,  serverId: 1, domainId: 2, status: 'SUCCESS',   trigger: '手动', by: '张伟',     createdAt: '2026-11-27 15:12', startAt: '2026-11-27 15:12', endAt: '2026-11-27 15:13', retry: 0, maxRetry: 0, progress: 100 },
    { id: 19, no: 'T-20261127-0087', type: 'CERT_DEPLOY',  name: '部署证书 www 主站证书 → gateway-01',          certId: 2,  serverId: 1, domainId: 2, status: 'FAILED',    trigger: '手动', by: '张伟',     createdAt: '2026-11-27 15:10', startAt: '2026-11-27 15:10', endAt: '2026-11-27 15:12', retry: 0, maxRetry: 3, progress: 100, failAt: 6,
      error: 'nginx -t 失败：nginx: [emerg] SSL_CTX_use_PrivateKey_file(.../privkey.pem) failed (SSL: error:0B080074:x509 certificate routines:key values mismatch)，已自动回滚' },
    { id: 18, no: 'T-20261126-0086', type: 'NGINX_CHECK',  name: 'Nginx 配置检测：gateway-01',                  serverId: 1,                    status: 'SUCCESS',   trigger: '手动', by: '王强',     createdAt: '2026-11-26 16:40', startAt: '2026-11-26 16:40', endAt: '2026-11-26 16:40', retry: 0, maxRetry: 0, progress: 100 },
    { id: 17, no: 'T-20261126-0085', type: 'CERT_DEPLOY',  name: '部署证书 shop.example.org → app-node-01',     certId: 14, serverId: 2, domainId: 16, status: 'SUCCESS',   trigger: '自动', by: '系统',     createdAt: '2026-11-26 11:12', startAt: '2026-11-26 11:12', endAt: '2026-11-26 11:13', retry: 0, maxRetry: 3, progress: 100 },
    { id: 16, no: 'T-20261126-0084', type: 'CERT_ISSUE',   name: '申请证书 shop.example.org',                   certId: 14, serverId: 2, domainId: 16, status: 'SUCCESS',   trigger: '手动', by: '林晓',     createdAt: '2026-11-26 11:10', startAt: '2026-11-26 11:10', endAt: '2026-11-26 11:12', retry: 0, maxRetry: 3, progress: 100 },
    { id: 15, no: 'T-20261125-0083', type: 'HTTPS_CHECK',  name: 'HTTPS 健康检查：mail.example.com',            certId: 7,  serverId: 3, domainId: 9, status: 'FAILED',    trigger: '定时', by: '系统',     createdAt: '2026-11-25 10:30', startAt: '2026-11-25 10:30', endAt: '2026-11-25 10:30', retry: 1, maxRetry: 2, progress: 100, failAt: 2,
      error: 'TLS 握手失败：certificate has expired（目标仍提供旧证书）' },
    { id: 14, no: 'T-20261125-0082', type: 'CERT_ISSUE',   name: '申请证书 test.example.com（历史）',           certId: null, serverId: 4, domainId: 15, status: 'CANCELLED', trigger: '手动', by: '李思',     createdAt: '2026-11-25 17:02', startAt: null, endAt: '2026-11-25 17:03', retry: 0, maxRetry: 3, progress: 0 },
    { id: 13, no: 'T-20261124-0081', type: 'CERT_RENEW',   name: '续期检查（certbot renew）',                   serverId: null,                 status: 'SKIPPED',   trigger: '定时', by: '系统',     createdAt: '2026-11-24 15:17', startAt: '2026-11-24 15:17', endAt: '2026-11-24 15:17', retry: 0, maxRetry: 1, progress: 100 },
    { id: 12, no: 'T-20261124-0080', type: 'SERVER_CHECK', name: '全量服务器连接检测',                          serverId: null,                 status: 'SUCCESS',   trigger: '定时', by: '系统',     createdAt: '2026-11-24 10:25', startAt: '2026-11-24 10:25', endAt: '2026-11-24 10:27', retry: 0, maxRetry: 1, progress: 100 }
  ];

  /* ---------- 部署记录 ---------- */
  D.deployments = [
    { id: 12, no: 'D-20261127-0012', certId: 2,  serverId: 1, version: '20261127154012', prev: '20261023031742', checksum: '3c9e…a7d2', status: 'SUCCESS',     nginx: 'PASS', health: 'PASS', time: '2026-11-27 15:40', rollbackTime: null,              taskId: null, by: '张伟' },
    { id: 11, no: 'D-20261127-0011', certId: 2,  serverId: 1, version: '20261127151008', prev: '20261023031742', checksum: 'e41f…b0c3', status: 'ROLLED_BACK', nginx: 'FAIL', health: '-',    time: '2026-11-27 15:10', rollbackTime: '2026-11-27 15:12', taskId: 19,   by: '张伟' },
    { id: 10, no: 'D-20261126-0010', certId: 14, serverId: 2, version: '20261126111230', prev: '-',            checksum: '8b2d…f19e', status: 'SUCCESS',     nginx: 'PASS', health: 'PASS', time: '2026-11-26 11:12', rollbackTime: null,              taskId: 17,   by: '系统' },
    { id: 9,  no: 'D-20261122-0009', certId: 9,  serverId: 1, version: '20261122031805', prev: '-',            checksum: '5a7c…d3e1', status: 'SUCCESS',     nginx: 'PASS', health: 'PASS', time: '2026-11-22 03:18', rollbackTime: null,              taskId: null, by: '系统' },
    { id: 8,  no: 'D-20261110-0008', certId: 1,  serverId: 4, version: '20261110031822', prev: '20260812031740', checksum: '9f3a…c21e', status: 'SUCCESS',     nginx: 'PASS', health: 'PASS', time: '2026-11-10 03:18', rollbackTime: null,              taskId: null, by: '系统' },
    { id: 7,  no: 'D-20261108-0007', certId: 6,  serverId: 5, version: '20261108031810', prev: '20260820031833', checksum: 'e35b…1a0f', status: 'FAILED',      nginx: '-',    health: '-',    time: '2026-11-08 03:18', rollbackTime: null,              taskId: null, by: '系统', error: 'SSH 连接超时（重试 3 次后标记失败）' },
    { id: 6,  no: 'D-20261101-0006', certId: 12, serverId: 4, version: '20261101102311', prev: '-',            checksum: '49b1…7a6f', status: 'SUCCESS',     nginx: 'PASS', health: 'PASS', time: '2026-11-01 10:23', rollbackTime: null,              taskId: null, by: '林晓' },
    { id: 5,  no: 'D-20261023-0005', certId: 2,  serverId: 1, version: '20261023031742', prev: '20260725031719', checksum: 'b81d…0f6a', status: 'ROLLED_BACK', nginx: 'PASS', health: 'PASS', time: '2026-10-23 03:17', rollbackTime: '2026-11-27 15:12', taskId: null, by: '系统' },
    { id: 4,  no: 'D-20261014-0004', certId: 11, serverId: 3, version: '20261014031807', prev: '20260715031750', checksum: '38a0…6f5e', status: 'SUCCESS',     nginx: 'PASS', health: 'PASS', time: '2026-10-14 03:18', rollbackTime: null,              taskId: null, by: '系统' },
    { id: 3,  no: 'D-20261007-0003', certId: 8,  serverId: 1, version: '20261007031844', prev: '-',            checksum: '057d…3c2b', status: 'SUCCESS',     nginx: 'PASS', health: 'PASS', time: '2026-10-07 03:18', rollbackTime: null,              taskId: null, by: '系统' },
    { id: 2,  no: 'D-20260929-0002', certId: 10, serverId: 2, version: '20260929031821', prev: '-',            checksum: '279f…5e4d', status: 'SUCCESS',     nginx: 'PASS', health: 'PASS', time: '2026-09-29 03:18', rollbackTime: null,              taskId: null, by: '系统' },
    { id: 1,  no: 'D-20260925-0001', certId: 3,  serverId: 2, version: '20260925031809', prev: '-',            checksum: 'a02e…8d7c', status: 'SUCCESS',     nginx: 'PASS', health: 'PASS', time: '2026-09-25 03:18', rollbackTime: null,              taskId: null, by: '系统' }
  ];

  /* ---------- 告警 ---------- */
  D.alerts = [
    { id: 8, type: 'CERT_EXPIRING',  level: 'CRITICAL', title: 'pay.example.com 将在 4 天后到期',        target: 'pay.example.com',    time: '2026-11-30 02:00', status: 'OPEN',      repeat: 1, channels: ['wecom', 'email', 'inapp'] },
    { id: 7, type: 'RENEW_FAILED',   level: 'CRITICAL', title: 'mail.example.com 续期失败（已重试 3 次）', target: 'mail.example.com',  time: '2026-11-29 03:41', status: 'OPEN',      repeat: 3, channels: ['wecom', 'email', 'inapp'] },
    { id: 6, type: 'SSH_FAILED',     level: 'WARN',     title: 'legacy-web-01 SSH 连接失败',              target: 'legacy-web-01',      time: '2026-11-29 10:25', status: 'ACK',       repeat: 12, channels: ['inapp'] },
    { id: 5, type: 'DEPLOY_FAILED',  level: 'CRITICAL', title: 'docs.example.com 部署失败：服务器离线',    target: 'docs.example.com',   time: '2026-11-29 03:19', status: 'OPEN',      repeat: 3, channels: ['wecom', 'inapp'] },
    { id: 4, type: 'CERT_EXPIRED',   level: 'CRITICAL', title: 'docs.example.com 证书已过期 12 天',        target: 'docs.example.com',   time: '2026-11-19 02:00', status: 'OPEN',      repeat: 12, channels: ['wecom', 'email', 'inapp'] },
    { id: 3, type: 'DNS_VERIFY_FAILED', level: 'WARN',  title: 'mail.example.com DNS 验证超时',            target: 'mail.example.com',   time: '2026-11-28 03:19', status: 'RESOLVED',  repeat: 1, channels: ['inapp'] },
    { id: 2, type: 'NGINX_CHECK_FAILED', level: 'WARN', title: 'gateway-01 Nginx 配置检查失败（已回滚）',   target: 'gateway-01',         time: '2026-11-27 15:12', status: 'RESOLVED',  repeat: 1, channels: ['wecom', 'inapp'] },
    { id: 1, type: 'HTTPS_FAILED',   level: 'WARN',     title: 'mail.example.com HTTPS 健康检查失败',       target: 'mail.example.com',   time: '2026-11-25 10:30', status: 'RESOLVED',  repeat: 2, channels: ['inapp'] }
  ];

  /* ---------- 定时任务（Celery Beat） ---------- */
  D.schedules = [
    { id: 1, name: 'certbot-renew-check',     task: 'cscm.tasks.certbot.renew_all',        crontab: '17 3,15 * * *', desc: '续期检查（certbot renew + Deploy Hook）', lastRun: '2026-11-30 03:17', lastResult: 'SUCCESS', nextRun: '2026-11-30 15:17', enabled: true },
    { id: 2, name: 'cert-expiry-scan',        task: 'cscm.tasks.monitoring.scan_expiry',   crontab: '0 2 * * *',      desc: '证书到期扫描与告警去重',                 lastRun: '2026-11-30 02:00', lastResult: 'SUCCESS', nextRun: '2026-12-01 02:00', enabled: true },
    { id: 3, name: 'server-health-check',     task: 'cscm.tasks.monitoring.check_servers', crontab: '*/5 * * * *',    desc: '服务器 SSH / Nginx / 磁盘 / 目录权限检测', lastRun: '2026-11-30 10:25', lastResult: 'SUCCESS', nextRun: '2026-11-30 10:30', enabled: true },
    { id: 4, name: 'https-health-check',      task: 'cscm.tasks.monitoring.check_https',   crontab: '*/10 * * * *',   desc: '已部署证书的 HTTPS 健康检查',            lastRun: '2026-11-30 10:20', lastResult: 'SUCCESS', nextRun: '2026-11-30 10:30', enabled: true },
    { id: 5, name: 'cert-verify-daily',        task: 'cscm.tasks.certificates.verify_all',  crontab: '15 2 * * *',     desc: '证书有效性 / 链 / 指纹比对',             lastRun: '2026-11-30 02:15', lastResult: 'SUCCESS', nextRun: '2026-12-01 02:15', enabled: true },
    { id: 6, name: 'dns-check-daily',          task: 'cscm.tasks.monitoring.check_dns',     crontab: '30 2 * * *',     desc: '域名解析与 DNS 凭证检测',                lastRun: '2026-11-30 02:30', lastResult: 'WARN',    nextRun: '2026-12-01 02:30', enabled: true },
    { id: 7, name: 'offline-redeploy',         task: 'cscm.tasks.deployments.compensate',   crontab: '*/30 * * * *',   desc: '服务器离线后的补偿部署',                 lastRun: '2026-11-30 10:00', lastResult: 'SUCCESS', nextRun: '2026-11-30 10:30', enabled: true },
    { id: 8, name: 'retention-clean',          task: 'cscm.tasks.system.clean_retention',   crontab: '0 4 * * 0',      desc: '清理过期任务日志与旧证书版本',           lastRun: '2026-11-24 04:00', lastResult: 'SUCCESS', nextRun: '2026-12-07 04:00', enabled: true },
    { id: 9, name: 'backup-daily',             task: 'cscm.tasks.system.backup',            crontab: '30 1 * * *',     desc: '数据库与 Certbot 数据加密备份',          lastRun: '2026-11-30 01:30', lastResult: 'SUCCESS', nextRun: '2026-12-01 01:30', enabled: true },
    { id: 10, name: 'alert-digest',            task: 'cscm.tasks.notifications.digest',     crontab: '0 9 * * *',      desc: '每日告警汇总（邮件）',                   lastRun: '2026-11-30 09:00', lastResult: 'SUCCESS', nextRun: '2026-12-01 09:00', enabled: false }
  ];

  /* ---------- 操作日志 ---------- */
  D.opLogs = [
    { id: 20, user: '林晓',   module: '证书管理', action: '申请证书',   object: 'test.example.com',  detail: 'Staging · 目标 api-node-01',   ip: '192.168.5.20', result: 'SUCCESS', time: '2026-11-30 10:26:31' },
    { id: 19, user: '系统',   module: '监控告警', action: '触发告警',   object: 'pay.example.com',    detail: '严重警告：4 天后到期',          ip: '-',           result: 'SUCCESS', time: '2026-11-30 10:29:02' },
    { id: 18, user: '林晓',   module: '证书管理', action: '修改配置',   object: 'cdn.example.com',    detail: '开启自动部署',                  ip: '192.168.5.20', result: 'SUCCESS', time: '2026-11-30 09:52:10' },
    { id: 17, user: '王强',   module: '服务器',   action: '测试连接',   object: 'api-node-01',        detail: 'SSH 8ms · Nginx 运行中',        ip: '192.168.5.33', result: 'SUCCESS', time: '2026-11-30 09:40:05' },
    { id: 16, user: '张伟',   module: 'DNS 服务商', action: '更新凭证', object: 'DNSPod（腾讯云）',  detail: '凭证已过期，待轮换',            ip: '192.168.5.21', result: 'FAILED',  time: '2026-11-30 09:12:44' },
    { id: 15, user: '张伟',   module: '证书管理', action: '回滚部署',   object: 'www 主站证书',       detail: 'gateway-01 → 20261023031742',  ip: '192.168.5.21', result: 'SUCCESS', time: '2026-11-27 15:12:09' },
    { id: 14, user: '张伟',   module: '证书管理', action: '手动部署',   object: 'www 主站证书',       detail: 'gateway-01',                    ip: '192.168.5.21', result: 'SUCCESS', time: '2026-11-27 15:10:02' },
    { id: 13, user: '李思',   module: '域名管理', action: '新增域名',   object: 'shop.example.org',   detail: 'app-node-01 · 华为云 DNS',     ip: '192.168.5.22', result: 'SUCCESS', time: '2026-11-26 11:00:18' },
    { id: 12, user: '李思',   module: '证书管理', action: '申请证书',   object: 'shop.example.org',   detail: 'Production',                    ip: '192.168.5.22', result: 'SUCCESS', time: '2026-11-26 11:10:00' },
    { id: 11, user: '李思',   module: '证书管理', action: '申请证书',   object: 'test.example.com',   detail: '被取消：域名配置有误',         ip: '192.168.5.22', result: 'CANCELLED', time: '2026-11-25 17:02:40' },
    { id: 10, user: '林晓',   module: '系统管理', action: '禁用用户',   object: '陈六',               detail: '离职',                          ip: '192.168.5.20', result: 'SUCCESS', time: '2026-11-25 11:30:00' },
    { id: 9,  user: '林晓',   module: '系统管理', action: '修改系统配置', object: '并发部署任务数',   detail: '2 → 3',                         ip: '192.168.5.20', result: 'SUCCESS', time: '2026-11-24 16:08:12' },
    { id: 8,  user: '王强',   module: '服务器',   action: '测试连接',   object: 'gateway-01',         detail: 'SSH 12ms · Nginx 运行中',       ip: '192.168.5.33', result: 'SUCCESS', time: '2026-11-24 15:20:41' },
    { id: 7,  user: '林晓',   module: '系统管理', action: '登录',       object: '林晓',               detail: 'Chrome / macOS',                ip: '192.168.5.20', result: 'SUCCESS', time: '2026-11-24 09:01:02' },
    { id: 6,  user: 'unknown', module: '系统管理', action: '登录',       object: 'unknown',            detail: '密码错误（第 3 次）',           ip: '10.8.0.5',     result: 'FAILED',  time: '2026-11-24 08:57:30' },
    { id: 5,  user: '王强',   module: '服务器',   action: '编辑服务器', object: 'api-node-01',        detail: '修改证书部署目录',              ip: '192.168.5.33', result: 'SUCCESS', time: '2026-11-22 10:15:00' },
    { id: 4,  user: '张伟',   module: '域名管理', action: '检测解析',   object: 'cdn.example.com',    detail: 'CNAME → cdn.example.net.edge', ip: '192.168.5.21', result: 'SUCCESS', time: '2026-11-22 10:00:00' },
    { id: 3,  user: '李思',   module: 'DNS 服务商', action: '新增服务商', object: '华为云 DNS',        detail: 'Zone example.org',              ip: '192.168.5.22', result: 'SUCCESS', time: '2026-11-02 14:20:00' },
    { id: 2,  user: '林晓',   module: '系统管理', action: '新增用户',   object: '陈六',               detail: '角色：普通查看用户',            ip: '192.168.5.20', result: 'SUCCESS', time: '2026-10-30 10:00:00' },
    { id: 1,  user: '林晓',   module: '系统管理', action: '初始化',     object: '系统',               detail: '初始管理员账号创建',            ip: '127.0.0.1',    result: 'SUCCESS', time: '2026-10-12 09:00:00' }
  ];

  /* ---------- 用户 / 角色 ---------- */
  D.users = [
    { id: 1, name: '林晓', username: 'linxiao',  email: 'linxiao@example.com',  role: '超级管理员',   status: 'ENABLED',  lastLogin: '2026-11-30 09:01', ip: '192.168.5.20', createdAt: '2026-10-12 09:00' },
    { id: 2, name: '张伟', username: 'zhangwei', email: 'zhangwei@example.com', role: '系统管理员',   status: 'ENABLED',  lastLogin: '2026-11-30 08:40', ip: '192.168.5.21', createdAt: '2026-10-12 09:30' },
    { id: 3, name: '李思', username: 'lisi',     email: 'lisi@example.com',     role: '证书管理员',   status: 'ENABLED',  lastLogin: '2026-11-29 17:02', ip: '192.168.5.22', createdAt: '2026-10-15 11:00' },
    { id: 4, name: '王强', username: 'wangqiang', email: 'wangqiang@example.com', role: '运维人员',   status: 'ENABLED',  lastLogin: '2026-11-30 09:40', ip: '192.168.5.33', createdAt: '2026-10-18 14:20' },
    { id: 5, name: '陈六', username: 'chenliu',  email: 'chenliu@example.com',  role: '普通查看用户', status: 'DISABLED', lastLogin: '2026-11-20 18:10', ip: '192.168.5.44', createdAt: '2026-10-30 10:00' }
  ];
  D.roles = [
    { id: 1, name: '超级管理员',   code: 'super_admin',  desc: '拥有全部功能权限，可管理用户、角色与系统配置，内置角色不可删除。', builtin: true,  users: 1, perms: 46, color: '#e11d48' },
    { id: 2, name: '系统管理员',   code: 'sys_admin',    desc: '管理服务器、域名、DNS 服务商、证书及系统配置，不可管理角色。',     builtin: true,  users: 1, perms: 38, color: '#3d63f5' },
    { id: 3, name: '证书管理员',   code: 'cert_admin',   desc: '证书申请、续期、部署、回滚与检测，可维护域名。',                     builtin: true,  users: 1, perms: 24, color: '#8b5cf6' },
    { id: 4, name: '运维人员',     code: 'ops',          desc: '服务器连接检测、Nginx 检测、证书检测与部署执行。',                   builtin: true,  users: 1, perms: 16, color: '#0ea5e9' },
    { id: 5, name: '普通查看用户', code: 'viewer',       desc: '只读：查看服务器、证书、任务与监控状态。',                           builtin: true,  users: 0, perms: 9,  color: '#12b76a' }
  ];
  D.permModules = [
    { name: '仪表盘',   perms: [['dashboard:overview:view', '查看概览']] },
    { name: '服务器',   perms: [['resource:server:view', '查看'], ['resource:server:create', '新增'], ['resource:server:update', '编辑'], ['resource:server:delete', '删除'], ['resource:server:check', '测试连接 / 检测']] },
    { name: '域名',     perms: [['resource:domain:view', '查看'], ['resource:domain:create', '新增'], ['resource:domain:update', '编辑'], ['resource:domain:delete', '删除'], ['resource:domain:check', '检测解析']] },
    { name: 'DNS 服务商', perms: [['resource:dnsProvider:view', '查看'], ['resource:dnsProvider:create', '新增'], ['resource:dnsProvider:update', '编辑'], ['resource:dnsProvider:delete', '删除'], ['resource:dnsProvider:rotate', '轮换凭证']] },
    { name: '证书',     perms: [['cert:certificate:view', '查看'], ['cert:certificate:issue', '申请'], ['cert:certificate:renew', '续期'], ['cert:certificate:deploy', '部署'], ['cert:certificate:rollback', '回滚'], ['cert:certificate:verify', '检测'], ['cert:certificate:update', '编辑 / 自动化开关'], ['cert:deployment:view', '部署记录'], ['cert:deployment:rollback', '按版本回滚']] },
    { name: '任务',     perms: [['ops:task:view', '查看'], ['ops:task:retry', '重试'], ['ops:task:cancel', '取消'], ['monitor:task:manage', '定时任务配置']] },
    { name: '监控告警', perms: [['monitor:alert:view', '查看'], ['monitor:alert:ack', '确认 / 关闭告警'], ['monitor:check:run', '手动触发检测']] },
    { name: '日志',     perms: [['log:operation:view', '操作日志'], ['log:task:view', '任务日志'], ['log:deployment:view', '部署日志']] },
    { name: '系统',     perms: [['system:user:manage', '用户管理'], ['system:role:manage', '角色权限'], ['system:menu:manage', '菜单权限'], ['system:config:manage', '系统配置'], ['notify:channel:manage', '通知渠道']] }
  ];
  function allCodes() { return D.permModules.reduce(function (a, m) { return a.concat(m.perms.map(function (x) { return x[0]; })); }, []); }
  function except(list, remove) { return allCodes().filter(function (c) { return list.indexOf(c) >= 0 && remove.indexOf(c) < 0; }); }
  D.rolePerms = {
    super_admin: 'all',
    sys_admin: except(allCodes(), ['system:role:manage', 'system:menu:manage']),
    cert_admin: ['dashboard:overview:view', 'resource:server:view', 'resource:domain:view', 'resource:domain:create', 'resource:domain:update', 'resource:domain:delete', 'resource:domain:check', 'resource:dnsProvider:view',
      'cert:certificate:view', 'cert:certificate:issue', 'cert:certificate:renew', 'cert:certificate:deploy', 'cert:certificate:rollback', 'cert:certificate:verify', 'cert:certificate:update', 'cert:deployment:view', 'cert:deployment:rollback',
      'ops:task:view', 'ops:task:retry', 'ops:task:cancel', 'monitor:alert:view', 'monitor:alert:ack', 'log:operation:view', 'log:task:view', 'log:deployment:view'],
    ops: ['dashboard:overview:view', 'resource:server:view', 'resource:server:check', 'resource:domain:view', 'resource:domain:check', 'resource:dnsProvider:view',
      'cert:certificate:view', 'cert:certificate:deploy', 'cert:certificate:verify', 'cert:deployment:view', 'cert:deployment:rollback',
      'ops:task:view', 'ops:task:retry', 'monitor:alert:view', 'monitor:alert:ack', 'monitor:check:run', 'log:task:view', 'log:deployment:view'],
    viewer: ['dashboard:overview:view', 'resource:server:view', 'resource:domain:view', 'resource:dnsProvider:view', 'cert:certificate:view', 'cert:deployment:view', 'ops:task:view', 'monitor:alert:view']
  };
  D.roles.forEach(function (r) { r.perms = D.rolePerms[r.code] === 'all' ? allCodes().length : D.rolePerms[r.code].length; });

  /* ---------- 通知渠道 ---------- */
  D.channels = [
    { id: 1, type: 'EMAIL',    name: '邮件通知',      icon: 'mail',    color: '#3d63f5', enabled: true,  config: 'SMTP smtp.example.com:465 · 发件人 cscm-notify@example.com', to: 'ops@example.com, sec@example.com', minLevel: 'WARN',     lastSent: '2026-11-30 02:00', lastResult: 'SUCCESS' },
    { id: 2, type: 'WECOM',    name: '企业微信机器人', icon: 'message', color: '#12b76a', enabled: true,  config: 'Webhook https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=****c3d9', to: '群：运维告警（12 人）', minLevel: 'WARN', lastSent: '2026-11-30 10:29', lastResult: 'SUCCESS' },
    { id: 3, type: 'DINGTALK', name: '钉钉机器人',    icon: 'message', color: '#0ea5e9', enabled: false, config: '未配置', to: '-', minLevel: 'CRITICAL', lastSent: '-', lastResult: '-' },
    { id: 4, type: 'TELEGRAM', name: 'Telegram Bot',  icon: 'send',    color: '#8b5cf6', enabled: false, config: '未配置', to: '-', minLevel: 'CRITICAL', lastSent: '-', lastResult: '-' },
    { id: 5, type: 'INAPP',    name: '站内通知',      icon: 'bell',    color: '#f5a524', enabled: true,  config: 'Web 后台通知中心', to: '按角色：超级管理员 / 系统管理员', minLevel: 'INFO', lastSent: '2026-11-30 10:29', lastResult: 'SUCCESS' }
  ];

  /* ---------- HTTPS 健康检查记录 ---------- */
  D.httpsChecks = [
    { id: 1, domain: 'pay.example.com',    certId: 5,  time: '2026-11-30 10:20', status: 200, tls: true, match: false, chain: true, handshake: 38,  result: 'WARN',  note: '证书指纹与中央库不一致（疑似中间有代理终止 TLS）' },
    { id: 2, domain: 'api.example.com',    certId: 1,  time: '2026-11-30 10:20', status: 200, tls: true, match: true,  chain: true, handshake: 41,  result: 'PASS',  note: '' },
    { id: 3, domain: 'www.example.com',    certId: 2,  time: '2026-11-30 10:20', status: 200, tls: true, match: true,  chain: true, handshake: 45,  result: 'PASS',  note: '' },
    { id: 4, domain: 'admin.example.com',  certId: 3,  time: '2026-11-30 10:20', status: 200, tls: true, match: true,  chain: true, handshake: 52,  result: 'PASS',  note: '' },
    { id: 5, domain: 'app.example.com',    certId: 4,  time: '2026-11-30 10:20', status: 200, tls: true, match: true,  chain: true, handshake: 47,  result: 'PASS',  note: '' },
    { id: 6, domain: 'docs.example.com',   certId: 6,  time: '2026-11-30 10:20', status: 0,   tls: false, match: false, chain: false, handshake: null, result: 'FAIL',  note: '连接超时（服务器离线）' },
    { id: 7, domain: 'mail.example.com',   certId: 7,  time: '2026-11-30 10:20', status: 200, tls: true, match: true,  chain: true, handshake: 49,  result: 'PASS',  note: '' },
    { id: 8, domain: 'm.example.com',      certId: 8,  time: '2026-11-30 10:20', status: 200, tls: true, match: true,  chain: true, handshake: 39,  result: 'PASS',  note: '' },
    { id: 9, domain: 'cdn.example.com',    certId: 9,  time: '2026-11-30 10:20', status: 200, tls: true, match: false, chain: true, handshake: 30,  result: 'WARN',  note: '边缘节点证书（CDN 托管），与源站证书不同' },
    { id: 10, domain: 'wiki.example.cn',   certId: 10, time: '2026-11-30 10:20', status: 200, tls: true, match: true,  chain: true, handshake: 63,  result: 'PASS',  note: '' },
    { id: 11, domain: 'portal.example.net', certId: 11, time: '2026-11-30 10:20', status: 200, tls: true, match: true, chain: true, handshake: 58,  result: 'PASS',  note: '' },
    { id: 12, domain: 'dev.example.com',   certId: 12, time: '2026-11-30 10:20', status: 200, tls: true, match: true,  chain: true, handshake: 44,  result: 'PASS',  note: '' },
    { id: 13, domain: 'shop.example.org',  certId: 14, time: '2026-11-30 10:20', status: 200, tls: true, match: true,  chain: true, handshake: 61,  result: 'PASS',  note: '' }
  ];

  /* ---------- 系统配置 ---------- */
  D.settings = {
    general: { platformName: 'CSCM 证书集中管理平台', timezone: 'Asia/Shanghai (UTC+8)', itemsPerPage: 20, sessionTimeout: 120, alertBeforeDays: '30, 15, 7, 1' },
    acme: { environment: 'production', email: 'ops@example.com', keyType: 'ecdsa', propagation: 60, stagingAccount: 'acct_stg_7f3a…c21e（已注册）', prodAccount: 'acct_prd_9b1d…44e0（已注册）' },
    storage: { configDir: '/var/lib/cscm/letsencrypt', workDir: '/var/lib/cscm/letsencrypt-work', logsDir: '/var/log/cscm/letsencrypt', keepReleases: 5, backupDir: '/backup/cscm' },
    deploy: { maxConcurrent: 3, perServer: 1, healthRetries: 5, healthInterval: 3, autoRollback: true, verifyChecksum: true },
    ssh: { connectTimeout: 10, commandTimeout: 60, hostKeyPolicy: 'strict', authMethod: 'key' },
    security: { loginMaxFailed: 5, lockMinutes: 15, passwordMinLen: 10, logRetention: 90, auditEnabled: true }
  };

  /* ---------- 仪表盘图表数据 ---------- */
  D.trend = [ // 未来 13 周每周到期数量
    { w: '11/30', n: 2 }, { w: '12/07', n: 1 }, { w: '12/14', n: 0 }, { w: '12/21', n: 1 }, { w: '12/28', n: 1 },
    { w: '01/04', n: 1 }, { w: '01/11', n: 1 }, { w: '01/18', n: 1 }, { w: '01/25', n: 1 }, { w: '02/01', n: 1 },
    { w: '02/08', n: 1 }, { w: '02/15', n: 1 }, { w: '02/22', n: 1 }
  ];
  D.taskBars = [ // 近 14 天任务执行 [成功, 失败]
    [22, 1], [19, 0], [24, 2], [21, 1], [27, 3], [25, 0], [23, 1], [21, 2], [29, 1], [26, 3], [24, 0], [30, 4], [27, 2], [31, 3]
  ];
  D.sparks = { servers: [4, 4, 5, 5, 4, 5, 5, 5], certs: [10, 11, 11, 12, 12, 13, 13, 14], expiring: [1, 1, 2, 2, 3, 3, 4, 4], tasks: [20, 24, 19, 28, 22, 26, 25, 31] };
})(window.P);
