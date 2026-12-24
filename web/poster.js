/* 舞萌链路 - ability poster rendered on a Canvas 2D, no dependencies. */
(function (root) {
  'use strict';

  var W = 1200;
  var M = 48;
  var FONT = '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif';
  var C = {
    text: '#f4f6fb',
    muted: '#9aa4b8',
    faint: '#6f7990',
    pink: '#ff4f8b',
    green: '#67e0a4',
    amber: '#ffc66d',
    line: 'rgba(255, 255, 255, 0.09)',
    card: 'rgba(255, 255, 255, 0.035)',
    cardLine: 'rgba(255, 255, 255, 0.08)'
  };
  var GROUPS = ['交互', '楼梯', '双押', '滑键', '触摸', '节奏', '耐力', '手'];
  var GROUP_WORD = { '手': '手序' };

  function groupWord(name) {
    return GROUP_WORD[name] || name;
  }
  var HEADER_H = 220;
  var ABILITY_H = 610;
  var B50_H = 200;
  var GAP = 18;
  var RECS_MAX = 8;

  function font(weight, size) {
    return weight + ' ' + size + 'px ' + FONT;
  }

  function fmt(value, digits) {
    var n = Number(value);
    return Number.isFinite(n) ? n.toFixed(digits) : '—';
  }

  function signed(value, digits) {
    var n = Number(value);
    if (!Number.isFinite(n)) return '—';
    var text = n.toFixed(digits);
    return n >= 0 ? '+' + text : text;
  }

  function fmtRating(value) {
    var n = Number(value);
    return Number.isFinite(n) ? String(Math.round(n)) : '—';
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    var radius = Math.max(0, Math.min(r, w / 2, h / 2));
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.arcTo(x + w, y, x + w, y + h, radius);
    ctx.arcTo(x + w, y + h, x, y + h, radius);
    ctx.arcTo(x, y + h, x, y, radius);
    ctx.arcTo(x, y, x + w, y, radius);
    ctx.closePath();
  }

  function fillRoundRect(ctx, x, y, w, h, r, fill, stroke) {
    roundRectPath(ctx, x, y, w, h, r);
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = 1;
      ctx.stroke();
    }
  }

  function fitText(ctx, text, maxWidth) {
    var value = String(text === null || text === undefined ? '' : text);
    if (ctx.measureText(value).width <= maxWidth) return value;
    var chars = Array.from(value);
    while (chars.length > 0 && ctx.measureText(chars.join('') + '…').width > maxWidth) {
      chars.pop();
    }
    return chars.join('') + '…';
  }

  function drawText(ctx, value, x, y, options) {
    var opts = options || {};
    ctx.save();
    ctx.font = font(opts.weight || 600, opts.size || 14);
    ctx.fillStyle = opts.color || C.text;
    ctx.textAlign = opts.align || 'left';
    ctx.textBaseline = opts.baseline || 'top';
    var text = String(value === null || value === undefined ? '' : value);
    if (opts.maxWidth) text = fitText(ctx, text, opts.maxWidth);
    ctx.fillText(text, x, y);
    ctx.restore();
  }

  function wrapLines(ctx, text, maxWidth, maxLines) {
    var chars = Array.from(String(text || ''));
    var lines = [];
    var line = '';
    for (var i = 0; i < chars.length; i++) {
      var next = line + chars[i];
      if (line && ctx.measureText(next).width > maxWidth) {
        lines.push(line);
        line = chars[i];
      } else {
        line = next;
      }
    }
    if (line) lines.push(line);
    if (maxLines && lines.length > maxLines) {
      lines = lines.slice(0, maxLines);
      lines[maxLines - 1] = fitText(ctx, lines[maxLines - 1] + '…', maxWidth);
    }
    return lines;
  }

  function drawWrapped(ctx, text, x, y, options) {
    var opts = options || {};
    var size = opts.size || 14;
    var lineHeight = opts.lineHeight || Math.round(size * 1.65);
    ctx.save();
    ctx.font = font(opts.weight || 500, size);
    var lines = wrapLines(ctx, text, opts.maxWidth || 1000, opts.maxLines || 0);
    lines.forEach(function (line, index) {
      drawText(ctx, line, x, y + index * lineHeight, opts);
    });
    ctx.restore();
    return y + lines.length * lineHeight;
  }

  function tone(toneName) {
    if (toneName === 'weak') {
      return { fill: 'rgba(255, 79, 139, 0.12)', stroke: 'rgba(255, 79, 139, 0.30)', text: '#ffc0d2' };
    }
    if (toneName === 'strong') {
      return { fill: 'rgba(103, 224, 164, 0.10)', stroke: 'rgba(103, 224, 164, 0.25)', text: '#b9f0d3' };
    }
    return { fill: 'rgba(255, 255, 255, 0.045)', stroke: C.cardLine, text: '#d7deea' };
  }

  function drawChips(ctx, labels, x, y, maxWidth, toneName) {
    var colors = tone(toneName);
    var chipH = 28;
    var gap = 8;
    var cursorX = x;
    var cursorY = y;
    ctx.save();
    ctx.font = font(650, 12);
    (labels || []).forEach(function (label) {
      var width = ctx.measureText(label).width + 20;
      if (cursorX > x && cursorX + width > x + maxWidth) {
        cursorX = x;
        cursorY += chipH + gap;
      }
      fillRoundRect(ctx, cursorX, cursorY, width, chipH, 14, colors.fill, colors.stroke);
      drawText(ctx, label, cursorX + 10, cursorY + 7, { size: 12, weight: 650, color: colors.text });
      cursorX += width + gap;
    });
    ctx.restore();
    return cursorY + chipH;
  }

  function difficultyColor(name) {
    var key = String(name || '').toUpperCase();
    if (key.indexOf('BASIC') >= 0) return '#0284c7';
    if (key.indexOf('ADVANCED') >= 0) return '#d97706';
    if (key.indexOf('EXPERT') >= 0) return '#e11d48';
    if (key.indexOf('REMASTER') >= 0) return '#b45309';
    if (key.indexOf('MASTER') >= 0) return '#7c3aed';
    if (key.indexOf('宴') >= 0 || key.indexOf('UTAGE') >= 0) return '#be185d';
    return '#5b6478';
  }

  function drawDifficulty(ctx, name, x, y) {
    var label = String(name || '—');
    var height = 20;
    ctx.save();
    ctx.font = font(800, 10);
    var width = Math.max(34, ctx.measureText(label).width + 12);
    fillRoundRect(ctx, x, y, width, height, 5, difficultyColor(label), 'rgba(255, 255, 255, 0.14)');
    drawText(ctx, label, x + width / 2, y + height / 2, {
      size: 10, weight: 800, color: '#ffffff', align: 'center', baseline: 'middle'
    });
    ctx.restore();
    return width;
  }

  function drawCover(ctx, image, x, y, size, songId, title) {
    ctx.save();
    roundRectPath(ctx, x, y, size, size, size * 0.22);
    ctx.clip();
    if (image) {
      ctx.drawImage(image, x, y, size, size);
    } else {
      var gradient = ctx.createLinearGradient(x, y, x + size, y + size);
      gradient.addColorStop(0, '#ff7ab8');
      gradient.addColorStop(0.55, '#a78bfa');
      gradient.addColorStop(1, '#4c1d95');
      ctx.fillStyle = gradient;
      ctx.fillRect(x, y, size, size);
      var text = String(title || '♪').trim();
      drawText(ctx, Array.from(text)[0] || '♪', x + size / 2, y + size / 2, {
        size: size * 0.4, weight: 800, color: '#ffffff', align: 'center', baseline: 'middle'
      });
    }
    ctx.restore();
  }

  function loadImage(src) {
    return new Promise(function (resolve) {
      if (typeof Image === 'undefined') {
        resolve(null);
        return;
      }
      var image = new Image();
      image.onload = function () { resolve(image); };
      image.onerror = function () { resolve(null); };
      image.src = src;
    });
  }

  function collectCoverIds(data) {
    var seen = {};
    var ids = [];
    function add(value) {
      if (value === null || value === undefined || value === '') return;
      var key = String(value);
      if (seen[key]) return;
      seen[key] = true;
      ids.push(key);
    }
    (data.recommendations || []).slice(0, RECS_MAX).forEach(function (row) { add(row.song_id); });
    ((data.chains && data.chains.targets) || []).forEach(function (chain) { add(chain.song_id); });
    return ids;
  }

  function loadCovers(ids) {
    var images = {};
    return Promise.all(ids.map(function (id) {
      return loadImage('covers/' + encodeURIComponent(id) + '.webp').then(function (image) {
        if (image) images[id] = image;
      });
    })).then(function () { return images; });
  }

  function chainSteps(chain) {
    return (chain.steps || []).slice(0, 12);
  }

  function chainCardHeight(chain) {
    return 118 + chainSteps(chain).length * 27;
  }

  function chainRowsHeight(chains) {
    var total = 0;
    for (var i = 0; i < chains.length; i += 2) {
      var h1 = chainCardHeight(chains[i]);
      var h2 = i + 1 < chains.length ? chainCardHeight(chains[i + 1]) : 0;
      total += Math.max(h1, h2);
      if (i + 2 < chains.length) total += 14;
    }
    return total;
  }

  function recRows(data) {
    return (data.recommendations || []).slice(0, RECS_MAX);
  }

  function recPanelHeight(data) {
    return 74 + recRows(data).length * 68;
  }

  function computeLayout(data) {
    var chains = (data.chains && data.chains.targets) || [];
    var y = HEADER_H;
    var abilityTop = y;
    y += ABILITY_H + GAP;
    var b50Top = y;
    y += B50_H + GAP;
    var recTop = y;
    y += recPanelHeight(data) + GAP;
    var chainTop = y;
    y += 58 + chainRowsHeight(chains) + 20;
    var footerTop = y;
    return {
      height: footerTop + 64,
      abilityTop: abilityTop,
      b50Top: b50Top,
      recTop: recTop,
      chainTop: chainTop,
      footerTop: footerTop
    };
  }

  function drawBackground(ctx, height) {
    var gradient = ctx.createLinearGradient(0, 0, 0, height);
    gradient.addColorStop(0, '#0d1018');
    gradient.addColorStop(0.5, '#0b0d13');
    gradient.addColorStop(1, '#080a10');
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, W, height);

    var glow = ctx.createRadialGradient(1010, 60, 0, 1010, 60, 760);
    glow.addColorStop(0, 'rgba(255, 79, 139, 0.18)');
    glow.addColorStop(1, 'rgba(255, 79, 139, 0)');
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, W, height);

    glow = ctx.createRadialGradient(40, 520, 0, 40, 520, 680);
    glow.addColorStop(0, 'rgba(103, 201, 255, 0.10)');
    glow.addColorStop(1, 'rgba(103, 201, 255, 0)');
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, W, height);

    glow = ctx.createRadialGradient(700, height, 0, 700, height, 800);
    glow.addColorStop(0, 'rgba(126, 87, 255, 0.12)');
    glow.addColorStop(1, 'rgba(126, 87, 255, 0)');
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, W, height);
  }

  function drawHeader(ctx, data) {
    var rainbow = ctx.createLinearGradient(0, 0, W, 0);
    rainbow.addColorStop(0, '#ff7ab8');
    rainbow.addColorStop(0.25, '#ffd166');
    rainbow.addColorStop(0.5, '#7fe3ff');
    rainbow.addColorStop(0.75, '#a78bfa');
    rainbow.addColorStop(1, '#ff7ab8');
    ctx.fillStyle = rainbow;
    ctx.fillRect(0, 0, W, 6);

    var logo = ctx.createLinearGradient(M, 44, M + 22, 66);
    logo.addColorStop(0, '#ff7ab8');
    logo.addColorStop(1, '#8b5cf6');
    fillRoundRect(ctx, M, 44, 22, 22, 7, logo);
    drawText(ctx, '舞萌链路', M + 32, 41, { size: 24, weight: 800 });
    drawText(ctx, '能力画像', M + 32, 70, { size: 11, weight: 600, color: C.faint });

    fillRoundRect(ctx, W - 304, 44, 256, 32, 16, 'rgba(255, 255, 255, 0.045)', C.cardLine);
    drawText(ctx, 'MAIMAI LENS · PLAYER LENS', W - 176, 60, {
      size: 10.5, weight: 700, color: C.muted, align: 'center', baseline: 'middle'
    });

    drawText(ctx, '能力海报', M, 96, { size: 50, weight: 800 });
    var user = data.user || {};
    var profile = (user.name || '玩家') + ' · Rating ' + fmtRating(data.rating) +
      '（B35 ' + fmtRating(data.rating_b35) + ' + B15 ' + fmtRating(data.rating_b15) + '）' +
      ' · 纳入能力分析 ' + (data.stat_matched === undefined
        ? (data.matched === undefined ? '—' : data.matched)
        : data.stat_matched) + ' / ' +
      (data.total_scores === undefined ? '—' : data.total_scores) + ' 条成绩';
    drawText(ctx, profile, M, 160, { size: 17, weight: 600, color: C.muted, maxWidth: 1000 });
    var now = new Date();
    var dateText = now.getFullYear() + '-' +
      String(now.getMonth() + 1).padStart(2, '0') + '-' +
      String(now.getDate()).padStart(2, '0');
    drawText(ctx, dateText, W - M, 164, { size: 13, weight: 600, color: C.faint, align: 'right' });
  }

  function radarPoint(cx, cy, radius, index, count) {
    var angle = -Math.PI / 2 + index * Math.PI * 2 / count;
    return [cx + Math.cos(angle) * radius, cy + Math.sin(angle) * radius];
  }

  function drawRadar(ctx, groups, cx, cy, radius) {
    var values = GROUPS.map(function (name) {
      var value = Number((groups || {})[name]);
      return Number.isFinite(value) ? value : 0;
    });
    var maxAbs = 1;
    values.forEach(function (value) { maxAbs = Math.max(maxAbs, Math.abs(value)); });
    maxAbs = Math.ceil(maxAbs * 2) / 2;

    function ring(len) {
      ctx.beginPath();
      GROUPS.forEach(function (name, index) {
        var p = radarPoint(cx, cy, len, index, GROUPS.length);
        if (index === 0) ctx.moveTo(p[0], p[1]);
        else ctx.lineTo(p[0], p[1]);
      });
      ctx.closePath();
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    ring(radius);
    ctx.save();
    ctx.setLineDash([4, 5]);
    ring(radius * 0.5);
    ctx.restore();

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.06)';
    ctx.lineWidth = 1;
    GROUPS.forEach(function (name, index) {
      var p = radarPoint(cx, cy, radius, index, GROUPS.length);
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(p[0], p[1]);
      ctx.stroke();
    });

    var points = GROUPS.map(function (name, index) {
      var value = values[index];
      var mapped = Math.max(0.04, Math.min(1, 0.5 + 0.5 * value / maxAbs));
      return radarPoint(cx, cy, radius * mapped, index, GROUPS.length);
    });
    ctx.beginPath();
    points.forEach(function (p, index) {
      if (index === 0) ctx.moveTo(p[0], p[1]);
      else ctx.lineTo(p[0], p[1]);
    });
    ctx.closePath();
    ctx.fillStyle = 'rgba(255, 79, 139, 0.18)';
    ctx.fill();
    ctx.strokeStyle = C.pink;
    ctx.lineWidth = 2;
    ctx.stroke();

    points.forEach(function (p) {
      ctx.beginPath();
      ctx.arc(p[0], p[1], 3, 0, Math.PI * 2);
      ctx.fillStyle = '#ffb2c8';
      ctx.fill();
      ctx.strokeStyle = '#0b0d13';
      ctx.lineWidth = 1;
      ctx.stroke();
    });

    GROUPS.forEach(function (name, index) {
      var p = radarPoint(cx, cy, radius + 27, index, GROUPS.length);
      var angle = -Math.PI / 2 + index * Math.PI * 2 / GROUPS.length;
      var cos = Math.cos(angle);
      drawText(ctx, groupWord(name), p[0], p[1], {
        size: 13, weight: 600, color: C.muted,
        align: Math.abs(cos) < 0.2 ? 'center' : (cos > 0 ? 'left' : 'right'),
        baseline: 'middle'
      });
    });
  }

  function drawGroupBars(ctx, groups, x, y, width) {
    var values = GROUPS.map(function (name) {
      var value = Number((groups || {})[name]);
      return Number.isFinite(value) ? value : 0;
    });
    var maxAbs = 1;
    values.forEach(function (value) { maxAbs = Math.max(maxAbs, Math.abs(value)); });
    maxAbs = Math.ceil(maxAbs * 2) / 2;
    var rowHeight = 26;
    var labelWidth = 44;
    var valueWidth = 54;
    var trackX = x + labelWidth;
    var trackWidth = width - labelWidth - valueWidth;
    var center = trackX + trackWidth / 2;

    GROUPS.forEach(function (name, index) {
      var value = values[index];
      var rowTop = y + index * rowHeight;
      var centerY = rowTop + rowHeight / 2;
      drawText(ctx, groupWord(name), x, centerY, {
        size: 12.5, weight: 600, color: C.muted, baseline: 'middle'
      });
      fillRoundRect(ctx, trackX, centerY - 4, trackWidth, 8, 4, 'rgba(255, 255, 255, 0.06)');
      ctx.fillStyle = 'rgba(255, 255, 255, 0.20)';
      ctx.fillRect(center, centerY - 4, 1, 8);
      var length = Math.min(trackWidth / 2, Math.abs(value) / maxAbs * trackWidth / 2);
      if (length > 0.5) {
        var fill = ctx.createLinearGradient(
          value >= 0 ? center : center - length, 0,
          value >= 0 ? center + length : center, 0
        );
        if (value >= 0) {
          fill.addColorStop(0, 'rgba(103, 224, 164, 0.45)');
          fill.addColorStop(1, C.green);
          fillRoundRect(ctx, center, centerY - 4, length, 8, 4, fill);
        } else {
          fill.addColorStop(0, '#ff86ab');
          fill.addColorStop(1, 'rgba(255, 79, 139, 0.50)');
          fillRoundRect(ctx, center - length, centerY - 4, length, 8, 4, fill);
        }
      }
      drawText(ctx, signed(value, 2), x + width, centerY, {
        size: 12.5, weight: 750, color: value >= 0 ? C.green : '#ff9d9d',
        align: 'right', baseline: 'middle'
      });
    });
    return y + GROUPS.length * rowHeight;
  }

  function drawAbilityPanel(ctx, data, top) {
    fillRoundRect(ctx, M, top, W - 2 * M, ABILITY_H, 26, C.card, C.cardLine);
    drawText(ctx, '能力雷达', M + 24, top + 22, { size: 20, weight: 800 });
    drawText(ctx, '相对全服同谱平均的 8 维分组', M + 24, top + 50, { size: 11, color: C.faint });
    drawRadar(ctx, data.groups || {}, 290, top + 350, 165);

    var rightX = 520;
    var rightWidth = 610;
    drawText(ctx, '分组残差（百分点）', rightX, top + 58, { size: 12, weight: 600, color: C.faint });
    drawGroupBars(ctx, data.groups || {}, rightX, top + 84, rightWidth);

    var weak = (data.weak_tags || []).slice(0, 8).map(function (item) {
      return groupWord(item.tag) + ' ' + signed(item.res, 2);
    });
    var strong = (data.strong_tags || []).slice(0, 8).map(function (item) {
      return groupWord(item.tag) + ' ' + signed(item.res, 2);
    });
    drawText(ctx, '短板标签', rightX, top + 308, { size: 16, weight: 750, color: '#ffc0d2' });
    if (weak.length) drawChips(ctx, weak, rightX, top + 334, rightWidth, 'weak');
    else drawText(ctx, '没有明显的短板标签。', rightX, top + 334, { size: 12, color: C.faint });
    drawText(ctx, '强项标签', rightX, top + 424, { size: 16, weight: 750, color: '#b9f0d3' });
    if (strong.length) drawChips(ctx, strong, rightX, top + 450, rightWidth, 'strong');
    else drawText(ctx, '没有明显的强项标签。', rightX, top + 450, { size: 12, color: C.faint });
    drawText(ctx, '手序（旧称「手」）= 单手/跨手/反手/换手/跳跃', M + 24, top + 584, {
      size: 11, weight: 500, color: C.faint
    });
  }

  function b50Text(b50) {
    var rates = b50.rates || {};
    var parts = [];
    parts.push('B50 共 ' + (b50.count || 0) + ' 首：SSS+ ' + (rates['SSS+'] || 0) +
      ' / SSS ' + (rates['SSS'] || 0) + ' / SS+ ' + (rates['SS+'] || 0) + '。');
    if (b50.avg_ach !== null && b50.avg_ach !== undefined) {
      parts.push('平均达成率 ' + fmt(b50.avg_ach, 2) + '%，平均定数 ' + fmt(b50.avg_ds, 2) + '。');
    }
    if (b50.b35_avg_rating !== null && b50.b15_avg_rating !== null &&
        b50.b35_avg_rating !== undefined && b50.b15_avg_rating !== undefined) {
      var gap = Number(b50.b35_avg_rating) - Number(b50.b15_avg_rating);
      parts.push('B35 平均单曲 ' + fmt(b50.b35_avg_rating, 1) + '，B15 ' +
        fmt(b50.b15_avg_rating, 1) + '，' +
        (gap > 0.05 ? 'B15 低 ' + Math.abs(gap).toFixed(1) + '。' :
          (gap < -0.05 ? 'B15 高 ' + Math.abs(gap).toFixed(1) + '。' : '两边接近。')));
    }
    if (b50.high_144) {
      parts.push('14.4+ 共 ' + b50.high_144 + ' 首' +
        (b50.high_145 ? '（14.5+ ' + b50.high_145 + ' 首）' : '') + '。');
    }
    var high = (b50.ssplus || []).filter(function (entry) {
      return Number(entry.level) >= 14.4;
    }).slice(0, 5);
    if (high.length) {
      parts.push('14.4+ 的 SS+：' + high.map(function (entry) {
        return entry.title + ' ' + fmt(entry.ach, 2);
      }).join('、') + '。');
    }
    return parts.join('');
  }

  function drawB50Panel(ctx, data, top) {
    var b50 = data.b50 || {};
    fillRoundRect(ctx, M, top, W - 2 * M, B50_H, 26, C.card, C.cardLine);
    drawText(ctx, 'B50 评价', M + 24, top + 22, { size: 20, weight: 800 });
    drawText(ctx, '当前版本 B35 + B15', W - M - 24, top + 28, {
      size: 11, color: C.faint, align: 'right'
    });
    var rates = b50.rates || {};
    var labels = [
      'SSS+ ' + (rates['SSS+'] || 0),
      'SSS ' + (rates['SSS'] || 0),
      'SS+ ' + (rates['SS+'] || 0),
      '平均定数 ' + fmt(b50.avg_ds, 2),
      '14.4+ ' + (b50.high_144 || 0) + ' 首'
    ];
    drawChips(ctx, labels, M + 24, top + 58, W - 2 * M - 48, 'neutral');
    drawWrapped(ctx, b50Text(b50), M + 24, top + 102, {
      size: 14.5, weight: 500, color: C.muted, maxWidth: W - 2 * M - 48,
      lineHeight: 25, maxLines: 3
    });
  }

  function gainText(value) {
    var n = Number(value);
    if (!Number.isFinite(n)) return '—';
    return Math.abs(n - Math.round(n)) < 0.005 ? String(Math.round(n)) : n.toFixed(1);
  }

  function drawRecPanel(ctx, data, top) {
    var rows = recRows(data);
    fillRoundRect(ctx, M, top, W - 2 * M, recPanelHeight(data), 26, C.card, C.cardLine);
    drawText(ctx, '吃分推荐', M + 24, top + 22, { size: 20, weight: 800 });
    drawText(ctx, '按下一档 rating 增量排序 · Top ' + rows.length, W - M - 24, top + 28, {
      size: 11, color: C.faint, align: 'right'
    });
    if (!rows.length) {
      drawText(ctx, '当前没有可以通过下一档获得 rating 的曲目。', M + 24, top + 68, {
        size: 13, color: C.muted
      });
      return;
    }
    var images = data.__images || {};
    rows.forEach(function (row, index) {
      var rowTop = top + 64 + index * 68;
      var rowX = M + 16;
      var rowW = W - 2 * M - 32;
      fillRoundRect(ctx, rowX, rowTop, rowW, 60, 14, 'rgba(255, 255, 255, 0.035)', C.cardLine);
      drawText(ctx, String(index + 1), rowX + 22, rowTop + 20, {
        size: 13, weight: 750, color: C.faint, align: 'center'
      });
      drawCover(ctx, images[String(row.song_id)], rowX + 48, rowTop + 8, 44, row.song_id, row.title);
      drawText(ctx, row.title, rowX + 106, rowTop + 8, {
        size: 15, weight: 650, maxWidth: 690
      });
      var badgeWidth = drawDifficulty(ctx, row.difficulty_name, rowX + 106, rowTop + 34);
      var bucket = (row.bucket === 'b15' ? 'B15' : 'B35') + (row.inb ? ' 内' : ' 可进');
      drawText(ctx, fmt(row.ds, 1) + ' · 达成 ' + fmt(row.ach, 4) + '% → ' + fmt(row.next, 1) + '% · ' +
        bucket + ' · PC ' + (row.pc === null || row.pc === undefined ? '—' : row.pc),
        rowX + 106 + badgeWidth + 8, rowTop + 36, {
          size: 12, weight: 550, color: C.muted, maxWidth: rowW - 106 - badgeWidth - 150
        });
      drawText(ctx, '+' + gainText(row.gain), rowX + rowW - 22, rowTop + 8, {
        size: 20, weight: 800, color: C.green, align: 'right'
      });
      drawText(ctx, 'rating', rowX + rowW - 22, rowTop + 36, {
        size: 10.5, weight: 600, color: C.muted, align: 'right'
      });
    });
  }

  function drawChainCard(ctx, chain, images, x, y, width) {
    var steps = chainSteps(chain);
    var height = chainCardHeight(chain);
    fillRoundRect(ctx, x, y, width, height, 18, C.card, C.cardLine);
    drawCover(ctx, images[String(chain.song_id)], x + 18, y + 16, 52, chain.song_id, chain.title);
    drawText(ctx, chain.title, x + 82, y + 14, { size: 16, weight: 700, maxWidth: width - 104 });
    var badgeWidth = drawDifficulty(ctx, chain.difficulty_name, x + 82, y + 38);
    drawText(ctx, fmt(chain.level_num, 1) + ' · 达成 ' + fmt(chain.ach, 2) + '% · PC ' +
      (chain.pc === null || chain.pc === undefined ? '—' : chain.pc),
      x + 82 + badgeWidth + 8, y + 40, {
        size: 11.5, weight: 550, color: C.muted, maxWidth: width - 82 - badgeWidth - 110
      });
    drawText(ctx, '+' + gainText(chain.gain) + ' rating → ' + fmt(chain.next, 1) + '%',
      x + 82, y + 60, { size: 13, weight: 750, color: C.green });
    var bucket = (chain.bucket === 'b15' ? 'B15' : 'B35') + (chain.inb ? ' 内' : ' 可进');
    drawText(ctx, bucket, x + width - 18, y + 60, {
      size: 10.5, weight: 600, color: C.faint, align: 'right'
    });
    drawText(ctx, '从 ' + fmt(chain.floor, 1) + ' 到 ' + fmt(chain.level_num, 1),
      x + 18, y + 86, { size: 10.5, weight: 600, color: C.faint });
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.07)';
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(x + 18, y + 82);
    ctx.lineTo(x + width - 18, y + 82);
    ctx.stroke();
    ctx.setLineDash([]);

    steps.forEach(function (step, index) {
      var stepTop = y + 106 + index * 27;
      var centerY = stepTop + 12;
      ctx.beginPath();
      ctx.arc(x + 24, centerY, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = '#0b0d13';
      ctx.fill();
      ctx.strokeStyle = difficultyColor(step.difficulty_name);
      ctx.lineWidth = 2;
      ctx.stroke();
      var stepBadgeWidth = drawDifficulty(ctx, step.difficulty_name, x + 34, stepTop + 2);
      var titleX = x + 34 + stepBadgeWidth + 8;
      var rightPadding = 18;
      var achWidth = 70;
      var targetWidth = step.is_target ? 36 : 0;
      var titleMax = width - (titleX - x) - rightPadding - achWidth - targetWidth;
      drawText(ctx, step.title, titleX, stepTop + 3, {
        size: 11.5, weight: 600, maxWidth: Math.max(60, titleMax)
      });
      if (step.is_target) {
        fillRoundRect(ctx, x + width - rightPadding - achWidth - 34, stepTop + 3, 30, 17, 9, C.pink);
        drawText(ctx, '目标', x + width - rightPadding - achWidth - 19, stepTop + 11.5, {
          size: 8, weight: 800, color: '#ffffff', align: 'center', baseline: 'middle'
        });
      }
      drawText(ctx, step.ach === null || step.ach === undefined ? '未打' : fmt(step.ach, 2),
        x + width - rightPadding, stepTop + 3, {
          size: 10.5, weight: 550, color: C.muted, align: 'right'
        });
    });
  }

  function drawChainSection(ctx, data, top) {
    var chains = (data.chains && data.chains.targets) || [];
    var images = data.__images || {};
    var floor = data.chains ? data.chains.floor : null;
    drawText(ctx, '紫谱推荐 & 练习顺序', M, top, { size: 20, weight: 800 });
    drawText(ctx, '练习起点 ' + (floor === null || floor === undefined ? '—' : fmt(floor, 1)),
      W - M, top + 5, { size: 12, weight: 600, color: C.faint, align: 'right' });
    drawText(ctx, '目标取吃分推荐中的 Master 谱；从练习起点往上，每一步找最相似且定数更高的谱。',
      M, top + 28, { size: 11.5, weight: 500, color: C.faint, maxWidth: W - 2 * M });
    if (!chains.length) {
      drawText(ctx, '暂无可用的紫谱练习顺序。', M, top + 62, { size: 13, color: C.muted });
      return;
    }
    var cardGap = 16;
    var cardWidth = (W - 2 * M - cardGap) / 2;
    var y = top + 58;
    for (var i = 0; i < chains.length; i += 2) {
      var first = chains[i];
      var second = chains[i + 1];
      drawChainCard(ctx, first, images, M, y, cardWidth);
      if (second) drawChainCard(ctx, second, images, M + cardWidth + cardGap, y, cardWidth);
      var maxHeight = Math.max(chainCardHeight(first), second ? chainCardHeight(second) : 0);
      y += maxHeight + (i + 2 < chains.length ? 14 : 0);
    }
  }

  function drawFooter(ctx, top) {
    ctx.strokeStyle = C.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(M, top);
    ctx.lineTo(W - M, top);
    ctx.stroke();
    drawText(ctx, '数据来源：本地 QR 抓取 + 水鱼全服谱面统计 · 仅供个人使用',
      M, top + 14, { size: 11, weight: 500, color: C.faint });
    drawText(ctx, '舞萌链路 · MAIMAI LENS', W - M, top + 14, {
      size: 11, weight: 600, color: C.faint, align: 'right'
    });
  }

  function canvasToBlob(canvas) {
    return new Promise(function (resolve, reject) {
      if (typeof canvas.toBlob === 'function') {
        canvas.toBlob(function (blob) {
          if (blob) resolve(blob);
          else reject(new Error('海报导出失败'));
        }, 'image/png');
        return;
      }
      try {
        var dataUrl = canvas.toDataURL('image/png');
        var binary = atob(dataUrl.split(',')[1]);
        var bytes = new Uint8Array(binary.length);
        for (var i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
        resolve(new Blob([bytes], { type: 'image/png' }));
      } catch (err) {
        reject(err);
      }
    });
  }

  function render(data) {
    if (!data || data.ok === false) return Promise.reject(new Error('没有可用的能力数据'));
    var ids = collectCoverIds(data);
    return loadCovers(ids).then(function (images) {
      var payload = Object.assign({}, data, { __images: images });
      var layout = computeLayout(payload);
      var canvas = document.createElement('canvas');
      canvas.width = W;
      canvas.height = layout.height;
      var ctx = canvas.getContext('2d');
      if (!ctx) throw new Error('当前浏览器不支持 Canvas');
      drawBackground(ctx, layout.height);
      drawHeader(ctx, payload);
      drawAbilityPanel(ctx, payload, layout.abilityTop);
      drawB50Panel(ctx, payload, layout.b50Top);
      drawRecPanel(ctx, payload, layout.recTop);
      drawChainSection(ctx, payload, layout.chainTop);
      drawFooter(ctx, layout.footerTop);
      return canvasToBlob(canvas);
    });
  }

  root.MaimaiPoster = { render: render };
})(typeof globalThis !== 'undefined' ? globalThis : this);
