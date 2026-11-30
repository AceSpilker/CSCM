/* ============================================================
   CSCM 原型图表组件（纯 SVG，无外部依赖，file:// 直接可用）
   ============================================================ */
window.P = window.P || {};
(function (P) {
  'use strict';
  var uidCounter = 0;
  function uid(prefix) { return (prefix || 'g') + (++uidCounter); }

  /* 平滑曲线（Catmull-Rom → 三次贝塞尔），张力 0.16 避免过冲 */
  function smooth(p) {
    if (p.length < 2) return '';
    var d = 'M' + p[0][0].toFixed(1) + ' ' + p[0][1].toFixed(1);
    for (var i = 0; i < p.length - 1; i++) {
      var p0 = p[i - 1] || p[i], p1 = p[i], p2 = p[i + 1], p3 = p[i + 2] || p2;
      var c1x = p1[0] + (p2[0] - p0[0]) * 0.16, c1y = p1[1] + (p2[1] - p0[1]) * 0.16;
      var c2x = p2[0] - (p3[0] - p1[0]) * 0.16, c2y = p2[1] - (p3[1] - p1[1]) * 0.16;
      d += 'C' + c1x.toFixed(1) + ' ' + c1y.toFixed(1) + ' ' + c2x.toFixed(1) + ' ' + c2y.toFixed(1) + ' ' + p2[0].toFixed(1) + ' ' + p2[1].toFixed(1);
    }
    return d;
  }
  P.smoothPath = smooth;

  /* 环形进度：value 0-100 */
  P.ring = function (value, opts) {
    opts = opts || {};
    var size = opts.size || 112, sw = opts.stroke || 10, r = (size - sw) / 2, c = 2 * Math.PI * r;
    var id = uid('rg'), cx = size / 2;
    var stroke = opts.color || ('url(#' + id + ')');
    var defs = opts.color ? '' :
      '<defs><linearGradient id="' + id + '" x1="0" y1="0" x2="1" y2="1">' +
      '<stop offset="0" stop-color="' + (opts.c1 || '#ffffff') + '"/><stop offset="1" stop-color="' + (opts.c2 || '#dfe6ff') + '"/>' +
      '</linearGradient></defs>';
    return '<div class="ring-wrap" style="width:' + size + 'px;height:' + size + 'px">' +
      '<svg viewBox="0 0 ' + size + ' ' + size + '">' + defs +
      '<circle cx="' + cx + '" cy="' + cx + '" r="' + r + '" fill="none" stroke="' + (opts.track || 'rgba(255,255,255,.22)') + '" stroke-width="' + sw + '"/>' +
      '<circle cx="' + cx + '" cy="' + cx + '" r="' + r + '" fill="none" stroke="' + stroke + '" stroke-width="' + sw + '" stroke-linecap="round" stroke-dasharray="' + (c * value / 100).toFixed(2) + ' ' + c.toFixed(2) + '"/>' +
      '</svg><div class="ring-center"><b>' + (opts.label != null ? opts.label : value + '%') + '</b><span>' + (opts.sub || '') + '</span></div></div>';
  };

  /* 环形分布：segments [{value, color, name}] */
  P.donut = function (segments, opts) {
    opts = opts || {};
    var total = segments.reduce(function (a, s) { return a + s.value; }, 0) || 1;
    var r = 60, c = 2 * Math.PI * r, offset = 0;
    var circles = segments.filter(function (s) { return s.value > 0; }).map(function (s) {
      var len = c * s.value / total, gap = Math.min(3, len * 0.4);
      var el = '<circle cx="84" cy="84" r="' + r + '" fill="none" stroke="' + s.color + '" stroke-width="19" stroke-dasharray="' + (len - gap).toFixed(2) + ' ' + (c - len + gap).toFixed(2) + '" stroke-dashoffset="' + (-offset).toFixed(2) + '" stroke-linecap="round"><title>' + s.name + '：' + s.value + '</title></circle>';
      offset += len;
      return el;
    }).join('');
    return '<div class="donut"><svg viewBox="0 0 168 168"><circle cx="84" cy="84" r="' + r + '" fill="none" stroke="#f1f4fa" stroke-width="19"/>' + circles + '</svg>' +
      '<div class="donut-center"><b>' + opts.center + '</b><span>' + (opts.sub || '') + '</span></div></div>';
  };

  /* 柱状图：data [{x, y, hot}]；opts.w / opts.h 为视口尺寸，按容器实际宽度生成（P.colW），避免缩放变形 */
  P.barChart = function (data, opts) {
    opts = opts || {};
    var w = opts.w || 640, h = opts.h || opts.height || 210, pad = { l: 28, r: 10, t: 20, b: 26 };
    var max = Math.max(1, Math.max.apply(null, data.map(function (d) { return d.y; })));
    var iw = w - pad.l - pad.r, ih = h - pad.t - pad.b, n = data.length;
    var bw = Math.min(28, iw / n * 0.58), id = uid('bg');
    var hotColor = opts.hotColor || '#f97316';
    var bars = data.map(function (d, i) {
      var cx = pad.l + iw * (i + 0.5) / n, bh = d.y / max * ih, by = pad.t + ih - bh;
      return '<rect class="grow" style="animation-delay:' + (i * 30) + 'ms" x="' + (cx - bw / 2).toFixed(1) + '" y="' + by.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="' + Math.min(6, bw / 3).toFixed(1) + '" fill="' + (d.hot ? hotColor : 'url(#' + id + ')') + '"><title>' + d.x + '：' + d.y + ' 张</title></rect>' +
        (d.y ? '<text x="' + cx.toFixed(1) + '" y="' + (by - 6).toFixed(1) + '" text-anchor="middle" font-size="10.5" font-weight="700" fill="' + (d.hot ? hotColor : '#596683') + '">' + d.y + '</text>' : '');
    }).join('');
    var grid = '', axis = '';
    for (var g = 0; g <= 2; g++) {
      var gy = pad.t + ih * g / 2;
      grid += '<line x1="' + pad.l + '" x2="' + (w - pad.r) + '" y1="' + gy + '" y2="' + gy + '" stroke="#eef1f7"/>';
      axis += '<text x="' + (pad.l - 8) + '" y="' + (gy + 4) + '" text-anchor="end" font-size="10" fill="#98a2b8">' + Math.round(max * (2 - g) / 2) + '</text>';
    }
    // 横轴标签按可用宽度抽稀（每个标签至少占 36px），避免窄容器下重叠
    var step = Math.max(1, Math.ceil(n * 36 / iw));
    var labels = data.map(function (d, i) {
      var cx = pad.l + iw * (i + 0.5) / n;
      return '<text x="' + cx.toFixed(1) + '" y="' + (h - 7) + '" text-anchor="middle" font-size="10" fill="' + (d.hot ? hotColor : '#98a2b8') + '" font-weight="' + (d.hot ? 700 : 400) + '">' + (i % step ? '' : d.x) + '</text>';
    }).join('');
    return '<svg class="chart" viewBox="0 0 ' + w + ' ' + h + '"><defs><linearGradient id="' + id + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="' + (opts.c1 || '#7b61ff') + '"/><stop offset="1" stop-color="' + (opts.c2 || '#3d63f5') + '"/></linearGradient></defs>' + grid + axis + bars + labels + '</svg>';
  };

  /* 面积折线图：data [{x, y}]；opts.w / opts.h 同柱状图 */
  P.areaChart = function (data, opts) {
    opts = opts || {};
    var w = opts.w || 640, h = opts.h || opts.height || 200, pad = { l: 30, r: 12, t: 14, b: 26 };
    var max = Math.max(1, Math.max.apply(null, data.map(function (d) { return d.y; })));
    var iw = w - pad.l - pad.r, ih = h - pad.t - pad.b, n = data.length;
    var pts = data.map(function (d, i) { return [pad.l + (n > 1 ? i * iw / (n - 1) : iw / 2), pad.t + ih - d.y / max * ih]; });
    var path = smooth(pts), id = uid('ag'), color = opts.color || '#3d63f5';
    var area = path + 'L' + pts[n - 1][0].toFixed(1) + ' ' + (pad.t + ih) + 'L' + pts[0][0].toFixed(1) + ' ' + (pad.t + ih) + 'Z';
    var grid = '', axis = '';
    for (var g = 0; g <= 3; g++) {
      var gy = pad.t + ih * g / 3;
      grid += '<line x1="' + pad.l + '" x2="' + (w - pad.r) + '" y1="' + gy + '" y2="' + gy + '" stroke="#eef1f7"/>';
      axis += '<text x="' + (pad.l - 8) + '" y="' + (gy + 4) + '" text-anchor="end" font-size="10" fill="#98a2b8">' + Math.round(max * (3 - g) / 3) + '</text>';
    }
    var astep = Math.max(1, Math.ceil(n * 36 / iw));
    var labels = opts.hideLabels ? '' : data.map(function (d, i) {
      return '<text x="' + pts[i][0].toFixed(1) + '" y="' + (h - 7) + '" text-anchor="middle" font-size="10" fill="#98a2b8">' + (i % astep ? '' : d.x) + '</text>';
    }).join('');
    var dots = pts.map(function (p, i) { return '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="3.2" fill="#fff" stroke="' + color + '" stroke-width="2"><title>' + data[i].x + '：' + data[i].y + '</title></circle>'; }).join('');
    return '<svg class="chart" viewBox="0 0 ' + w + ' ' + h + '"><defs><linearGradient id="' + id + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="' + color + '" stop-opacity=".26"/><stop offset="1" stop-color="' + color + '" stop-opacity="0"/></linearGradient></defs>' + grid + axis +
      '<path d="' + area + '" fill="url(#' + id + ')"/><path d="' + path + '" fill="none" stroke="' + color + '" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>' + dots + labels + '</svg>';
  };

  /* 迷你趋势线（统计卡角标） */
  P.spark = function (values, color) {
    var w = 88, h = 32, max = Math.max.apply(null, values), min = Math.min.apply(null, values);
    var pts = values.map(function (v, i) { return [i * w / (values.length - 1), h - 3 - (v - min) / ((max - min) || 1) * (h - 8)]; });
    var path = smooth(pts);
    return '<svg class="stat-spark" viewBox="0 0 ' + w + ' ' + h + '"><path d="' + path + 'L' + w + ' ' + h + 'L0 ' + h + 'Z" fill="' + color + '22"/><path d="' + path + '" fill="none" stroke="' + color + '" stroke-width="1.8" stroke-linecap="round"/></svg>';
  };

  /* 状态色取值（与 CSS 变量保持一致） */
  P.COLORS = {
    green: '#12b76a', amber: '#f5a524', orange: '#f97316', red: '#ef4444', rose: '#e11d48',
    violet: '#8b5cf6', blue: '#3d63f5', cyan: '#0ea5e9', gray: '#bac2d2', teal: '#14b8a6', pink: '#ec4899'
  };
  P.varColor = function (name) { return 'var(--' + name + ')'; };
})(window.P);
