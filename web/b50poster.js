/* 舞萌链路 - B50 share poster, rendered locally with Canvas 2D. */
(function (root) {
  'use strict';

  var W = 1200;
  var M = 44;
  var COLS = 5;
  var CARD_H = 108;
  var CARD_GAP = 12;
  var HEADER_TOP = 72;
  var HEADER_H = 216;
  var SECTION_TOP = 322;
  var SECTION_HEAD_H = 40;
  var STATS_H = 198;
  var FONT = '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif';
  var RANK_NAMES = ['初心者', '初段', '二段', '三段', '四段', '五段', '六段', '七段', '八段', '九段', '十段', '皆传'];
  var C = {
    text: '#2b2444',
    muted: '#6b637d',
    faint: '#948aa5',
    line: 'rgba(73, 60, 108, 0.14)',
    pink: '#df3b76',
    pinkSoft: '#fbe7f1',
    purple: '#7b5cc9',
    purpleSoft: '#eee9ff',
    blue: '#2f7fc6',
    green: '#1c997a',
    amber: '#c47a17',
    white: '#ffffff',
    card: 'rgba(255, 255, 255, 0.86)',
    cardLine: 'rgba(223, 59, 118, 0.13)'
  };
  var RATE_COLORS = {
    'SSS+': '#d92f70',
    'SSS': '#8a56c7',
    'SS+': '#357fc1',
    'SS': '#1c927a',
    'S+': '#b77a21',
    'S': '#a16d26',
    'AAA': '#8a7da2',
    'AA': '#8a7da2',
    'A': '#8a7da2'
  };

  function font(weight, size) {
    return weight + ' ' + size + 'px ' + FONT;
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

  function wrapLines(ctx, text, maxWidth, maxLines) {
    var value = String(text === null || text === undefined ? '' : text);
    var chars = Array.from(value);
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

  function drawText(ctx, text, x, y, options) {
    var opts = options || {};
    ctx.save();
    ctx.font = font(opts.weight || 600, opts.size || 14);
    ctx.fillStyle = opts.color || C.text;
    ctx.textAlign = opts.align || 'left';
    ctx.textBaseline = opts.baseline || 'top';
    var value = String(text === null || text === undefined ? '' : text);
    if (opts.maxWidth) value = fitText(ctx, value, opts.maxWidth);
    ctx.fillText(value, x, y);
    ctx.restore();
  }

  function drawWrapped(ctx, text, x, y, options) {
    var opts = options || {};
    var size = opts.size || 14;
    var lineHeight = opts.lineHeight || Math.round(size * 1.6);
    ctx.save();
    ctx.font = font(opts.weight || 500, size);
    var lines = wrapLines(ctx, text, opts.maxWidth || 1000, opts.maxLines || 0);
    lines.forEach(function (line, index) {
      ctx.fillStyle = opts.color || C.muted;
      ctx.textAlign = opts.align || 'left';
      ctx.textBaseline = 'top';
      ctx.fillText(line, x, y + index * lineHeight);
    });
    ctx.restore();
    return y + lines.length * lineHeight;
  }

  function fmtRating(value) {
    var n = Number(value);
    return Number.isFinite(n) ? String(Math.round(n)) : '—';
  }

  function fmtDate(value) {
    var date = value ? new Date(value) : new Date();
    if (isNaN(date.getTime())) date = new Date();
    function pad(n) { return n < 10 ? '0' + n : String(n); }
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate());
  }

  function initialOf(value) {
    var chars = Array.from(String(value || '').trim());
    for (var i = 0; i < chars.length; i++) {
      if (!/[\s\[\]（）()·]/.test(chars[i])) return chars[i];
    }
    return '♪';
  }

  function hashHue(seed) {
    var text = String(seed || '');
    var hash = 0;
    for (var i = 0; i < text.length; i++) {
      hash = ((hash << 5) - hash + text.charCodeAt(i)) | 0;
    }
    return Math.abs(hash) % 360;
  }

  function stripType(title) {
    return String(title === null || title === undefined ? '' : title).replace(/\s*\[(?:dx|sd|宴)\]\s*$/i, '');
  }

  function rateFor(score) {
    if (score && score.rate) return String(score.rate);
    var ach = Number(score && score.achievements);
    if (!Number.isFinite(ach)) return '';
    if (ach >= 100.5) return 'SSS+';
    if (ach >= 100) return 'SSS';
    if (ach >= 99.5) return 'SS+';
    if (ach >= 99) return 'SS';
    if (ach >= 98) return 'S+';
    if (ach >= 97) return 'S';
    if (ach >= 96) return 'AAA';
    if (ach >= 95) return 'AA';
    if (ach >= 94) return 'A';
    return '';
  }

  function rateColor(label) {
    return RATE_COLORS[label] || C.faint;
  }

  function shortDifficulty(levelIndex) {
    var value = String(levelIndex || '').trim();
    if (!value) return '';
    if (/remaster/i.test(value)) return 'Re:Master';
    if (/master/i.test(value)) return 'Master';
    if (/expert/i.test(value)) return 'Expert';
    if (/advanced/i.test(value)) return 'Advanced';
    if (/basic/i.test(value)) return 'Basic';
    return value;
  }

  function typeLabel(score) {
    var type = String((score && score.type) || '').toUpperCase();
    if (type === 'STANDARD' || type === 'SD') return 'SD';
    if (type === 'DX') return 'DX';
    return '';
  }

  function coverIdFor(score, matcher) {
    if (matcher) {
      var matched = matcher(score);
      if (matched && matched.song_id !== null && matched.song_id !== undefined) return String(matched.song_id);
    }
    return score && score.id !== null && score.id !== undefined ? String(score.id) : '';
  }

  function decorate(score, matcher) {
    return {
      score: score,
      title: stripType(score && score.title),
      fullTitle: String((score && score.title) || ''),
      coverId: coverIdFor(score, matcher),
      rate: rateFor(score),
      type: typeLabel(score),
      levelIndex: shortDifficulty(score && score.level_index),
      levelValue: Number(score && score.level_value),
      levelFallback: String((score && score.level) || ''),
      achievement: Number(score && score.achievements),
      rating: Number(score && score.dx_rating),
      dxScore: score && score.dx_score,
      playCount: score && score.play_count
    };
  }

  function sortScores(scores) {
    return (scores || []).slice().sort(function (a, b) {
      return Number(b.dx_rating || 0) - Number(a.dx_rating || 0);
    });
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
      image.decoding = 'async';
      image.src = src;
    });
  }

  function loadCovers(entries) {
    var seen = {};
    var ids = [];
    entries.forEach(function (entry) {
      if (!entry.coverId || seen[entry.coverId]) return;
      seen[entry.coverId] = true;
      ids.push(entry.coverId);
    });
    var images = {};
    return Promise.all(ids.map(function (id) {
      return loadImage('covers/' + encodeURIComponent(id) + '.webp').then(function (image) {
        if (image) images[id] = image;
      });
    })).then(function () { return images; });
  }

  function drawCover(ctx, image, entry, x, y, size) {
    var hue = hashHue(entry.coverId || entry.title);
    ctx.save();
    fillRoundRect(ctx, x, y, size, size, size * 0.24, '#f3eefc');
    roundRectPath(ctx, x, y, size, size, size * 0.24);
    ctx.clip();
    if (image) {
      ctx.drawImage(image, x, y, size, size);
    } else {
      var gradient = ctx.createLinearGradient(x, y, x + size, y + size);
      gradient.addColorStop(0, 'hsl(' + hue + ', 78%, 76%)');
      gradient.addColorStop(1, 'hsl(' + ((hue + 46) % 360) + ', 64%, 62%)');
      ctx.fillStyle = gradient;
      ctx.fillRect(x, y, size, size);
      drawText(ctx, initialOf(entry.title), x + size / 2, y + size / 2, {
        size: size * 0.38, weight: 800, color: '#ffffff', align: 'center', baseline: 'middle'
      });
    }
    ctx.restore();
    if (entry.type) {
      var badgeW = 22;
      fillRoundRect(ctx, x + 4, y + 4, badgeW, 15, 5, 'rgba(38, 33, 58, 0.78)');
      drawText(ctx, entry.type, x + 4 + badgeW / 2, y + 6.2, {
        size: 8.5, weight: 800, color: '#ffffff', align: 'center'
      });
    }
  }

  function drawBackground(ctx, height) {
    var gradient = ctx.createLinearGradient(0, 0, 0, height);
    gradient.addColorStop(0, '#fffafd');
    gradient.addColorStop(0.52, '#fbf8ff');
    gradient.addColorStop(1, '#f2f9ff');
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, W, height);

    function blob(x, y, r, color) {
      var g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, color);
      g.addColorStop(1, 'rgba(255, 255, 255, 0)');
      ctx.fillStyle = g;
      ctx.fillRect(x - r, y - r, r * 2, r * 2);
    }
    blob(110, 30, 520, 'rgba(255, 176, 211, 0.36)');
    blob(1130, 165, 480, 'rgba(179, 211, 255, 0.30)');
    blob(720, height - 80, 520, 'rgba(211, 190, 255, 0.24)');

    ctx.save();
    ctx.fillStyle = 'rgba(111, 90, 166, 0.065)';
    for (var y = 22; y < height; y += 34) {
      for (var x = 22; x < W; x += 34) {
        ctx.beginPath();
        ctx.arc(x, y, 1.05, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.restore();
  }

  function drawAvatar(ctx, name, x, y, r) {
    var gradient = ctx.createLinearGradient(x - r, y - r, x + r, y + r);
    gradient.addColorStop(0, '#ff9cc7');
    gradient.addColorStop(1, '#9f8cf5');
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = gradient;
    ctx.fill();
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.82)';
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.restore();
    drawText(ctx, initialOf(name), x, y + 2, {
      size: r * 0.9, weight: 800, color: '#ffffff', align: 'center', baseline: 'middle'
    });
  }

  function drawHeader(ctx, data) {
    var user = data.user || {};
    var name = user.name || 'PLAYER';
    var rating = data.rating !== undefined ? data.rating : user.rating;
    var courseRank = Number(user.course_rank);
    var tier = Number.isFinite(courseRank) && RANK_NAMES[courseRank] ? RANK_NAMES[courseRank] : '';

    drawText(ctx, '舞萌链路', M, 30, { size: 14, weight: 800 });
    drawText(ctx, 'MAIMAI LENS', M + 64, 35, { size: 9.5, weight: 700, color: C.faint });
    drawText(ctx, 'BEST 50', W - M, 30, { size: 13, weight: 800, color: C.pink, align: 'right' });

    var x = M;
    var y = HEADER_TOP;
    var w = W - 2 * M;
    ctx.save();
    ctx.shadowColor = 'rgba(82, 62, 145, 0.14)';
    ctx.shadowBlur = 30;
    ctx.shadowOffsetY = 12;
    fillRoundRect(ctx, x, y, w, HEADER_H, 28, C.card, C.cardLine);
    ctx.restore();
    fillRoundRect(ctx, x, y, w, HEADER_H, 28, C.card, C.cardLine);

    // soft rating halo + avatar
    var halo = ctx.createRadialGradient(1028, y + 110, 0, 1028, y + 110, 118);
    halo.addColorStop(0, 'rgba(223, 59, 118, 0.14)');
    halo.addColorStop(1, 'rgba(223, 59, 118, 0)');
    ctx.fillStyle = halo;
    ctx.fillRect(900, y, 220, HEADER_H);
    drawAvatar(ctx, name, x + 70, y + 108, 50);

    drawText(ctx, 'BEST 50 · 个人成绩', x + 146, y + 30, { size: 11, weight: 700, color: C.faint });
    drawText(ctx, name, x + 146, y + 50, { size: 32, weight: 800, maxWidth: 610 });

    var meta = [];
    if (data.score_count !== null && data.score_count !== undefined) meta.push('全成绩 ' + data.score_count + ' 首');
    if (data.total_pc !== null && data.total_pc !== undefined) meta.push('PC ' + data.total_pc);
    if (tier) meta.push(tier);
    if (meta.length) {
      drawText(ctx, meta.join(' · '), x + 146, y + 100, { size: 12.5, weight: 600, color: C.muted, maxWidth: 600 });
    }
    var b35 = fmtRating(data.rating_b35);
    var b15 = fmtRating(data.rating_b15);
    drawText(ctx, 'B35 ' + b35 + '   +   B15 ' + b15, x + 146, y + 128, {
      size: 15, weight: 750, color: '#594879', maxWidth: 600
    });

    drawText(ctx, 'RATING', W - M - 24, y + 33, {
      size: 11.5, weight: 700, color: C.faint, align: 'right'
    });
    ctx.save();
    ctx.font = font(800, 76);
    ctx.textAlign = 'right';
    ctx.textBaseline = 'top';
    var ratingGradient = ctx.createLinearGradient(0, y + 50, 0, y + 142);
    ratingGradient.addColorStop(0, '#e13a78');
    ratingGradient.addColorStop(1, '#7b5cc9');
    ctx.fillStyle = ratingGradient;
    ctx.fillText(fmtRating(rating), W - M - 24, y + 50);
    ctx.restore();
  }

  function average(values) {
    if (!values.length) return null;
    var total = 0;
    values.forEach(function (value) { total += Number(value) || 0; });
    return total / values.length;
  }

  function drawSectionHeading(ctx, label, entries, accent, y) {
    fillRoundRect(ctx, M, y + 3, 5, 26, 2.5, accent);
    drawText(ctx, label, M + 15, y, { size: 24, weight: 800 });
    var avg = average(entries.map(function (entry) { return entry.rating; }));
    var right = entries.length + ' 首';
    if (avg !== null) right += ' · 平均单曲 ' + avg.toFixed(1);
    drawText(ctx, right, W - M, y + 10, {
      size: 11.5, weight: 600, color: C.muted, align: 'right', maxWidth: 660
    });
  }

  function drawCard(ctx, entry, x, y, w, h, coverImage) {
    var pad = 10;
    var coverSize = 64;
    var infoX = x + 84;
    var infoW = w - 94;
    ctx.save();
    ctx.shadowColor = 'rgba(82, 62, 145, 0.11)';
    ctx.shadowBlur = 12;
    ctx.shadowOffsetY = 4;
    fillRoundRect(ctx, x, y, w, h, 15, C.card, C.cardLine);
    ctx.restore();
    fillRoundRect(ctx, x, y, w, h, 15, C.card, C.cardLine);
    drawCover(ctx, coverImage, entry, x + pad, y + pad, coverSize);

    ctx.save();
    ctx.font = font(700, 11.5);
    var lines = wrapLines(ctx, entry.title, infoW, 2);
    lines.forEach(function (line, index) {
      ctx.fillStyle = C.text;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      ctx.fillText(line, infoX, y + 8 + index * 14);
    });
    ctx.restore();

    var achText = Number.isFinite(entry.achievement) ? entry.achievement.toFixed(4) + '%' : '—';
    drawText(ctx, achText, infoX, y + 40, { size: 14, weight: 800, maxWidth: infoW - 36 });
    if (entry.rate) {
      drawText(ctx, entry.rate, x + w - 10, y + 43, {
        size: 10.5, weight: 800, color: rateColor(entry.rate), align: 'right'
      });
    }

    var level = Number.isFinite(entry.levelValue) ? entry.levelValue.toFixed(1) : entry.levelFallback;
    var levelText = entry.levelIndex ? entry.levelIndex + ' ' + level : level;
    drawText(ctx, levelText, infoX, y + 62, { size: 9.5, weight: 600, color: C.muted, maxWidth: infoW });

    drawText(ctx, fmtRating(entry.rating), infoX, y + 79, { size: 14, weight: 800, color: C.purple });
    if (entry.playCount !== null && entry.playCount !== undefined && entry.playCount !== '') {
      drawText(ctx, 'PC ' + entry.playCount, x + w - 10, y + 82, {
        size: 9.5, weight: 600, color: C.faint, align: 'right'
      });
    }
  }

  function drawGrid(ctx, entries, top, images) {
    var rowH = CARD_H + CARD_GAP;
    var gridW = W - 2 * M;
    var cardW = (gridW - CARD_GAP * (COLS - 1)) / COLS;
    entries.forEach(function (entry, index) {
      var col = index % COLS;
      var row = Math.floor(index / COLS);
      drawCard(ctx, entry, M + col * (cardW + CARD_GAP), top + row * rowH, cardW, CARD_H, images[entry.coverId]);
    });
    if (!entries.length) {
      drawText(ctx, '暂无成绩', M, top + 12, { size: 14, color: C.faint });
    }
  }

  function drawChips(ctx, labels, x, y, maxWidth) {
    var chipH = 28;
    var chipGap = 8;
    var cursorX = x;
    var cursorY = y;
    var bottom = y;
    ctx.save();
    ctx.font = font(650, 12);
    labels.forEach(function (label) {
      var width = ctx.measureText(label).width + 22;
      if (cursorX > x && cursorX + width > x + maxWidth) {
        cursorX = x;
        cursorY += chipH + chipGap;
      }
      fillRoundRect(ctx, cursorX, cursorY, width, chipH, 14, 'rgba(255, 255, 255, 0.72)', C.cardLine);
      drawText(ctx, label, cursorX + 11, cursorY + 7, { size: 12, weight: 650, color: '#5e4d82' });
      cursorX += width + chipGap;
      bottom = cursorY + chipH;
    });
    ctx.restore();
    return bottom;
  }

  function readStats(b35, b15) {
    var all = b35.concat(b15);
    var rates = {};
    all.forEach(function (entry) {
      if (entry.rate) rates[entry.rate] = (rates[entry.rate] || 0) + 1;
    });
    var achValues = all.map(function (entry) { return entry.achievement; }).filter(Number.isFinite);
    var dsValues = all.map(function (entry) { return entry.levelValue; }).filter(Number.isFinite);
    var b35Avg = average(b35.map(function (entry) { return entry.rating; }));
    var b15Avg = average(b15.map(function (entry) { return entry.rating; }));
    var high144 = all.filter(function (entry) { return Number.isFinite(entry.levelValue) && entry.levelValue >= 14.4; }).length;
    var high145 = all.filter(function (entry) { return Number.isFinite(entry.levelValue) && entry.levelValue >= 14.5; }).length;
    return {
      count: all.length,
      rates: rates,
      avgAch: average(achValues),
      avgDs: average(dsValues),
      b35Avg: b35Avg,
      b15Avg: b15Avg,
      high144: high144,
      high145: high145
    };
  }

  function drawStats(ctx, stats, y) {
    var x = M;
    var w = W - 2 * M;
    fillRoundRect(ctx, x, y, w, STATS_H, 22, C.card, C.cardLine);
    drawText(ctx, 'B50 评价', x + 24, y + 20, { size: 19, weight: 800 });
    drawText(ctx, 'CURRENT B35 + B15', W - M - 24, y + 26, {
      size: 10.5, weight: 700, color: C.faint, align: 'right'
    });
    var labels = [
      'SSS+ ' + (stats.rates['SSS+'] || 0),
      'SSS ' + (stats.rates['SSS'] || 0),
      'SS+ ' + (stats.rates['SS+'] || 0),
      '平均达成率 ' + (stats.avgAch === null ? '—' : stats.avgAch.toFixed(2)),
      '平均定数 ' + (stats.avgDs === null ? '—' : stats.avgDs.toFixed(2)),
      '14.4+ ' + stats.high144 + ' 首'
    ];
    drawChips(ctx, labels, x + 24, y + 52, w - 48);
    var lines = [];
    if (stats.b35Avg !== null || stats.b15Avg !== null) {
      var b35Text = stats.b35Avg === null ? '—' : stats.b35Avg.toFixed(1);
      var b15Text = stats.b15Avg === null ? '—' : stats.b15Avg.toFixed(1);
      var gap = (stats.b35Avg !== null && stats.b15Avg !== null) ? stats.b35Avg - stats.b15Avg : null;
      lines.push('B35 平均单曲 ' + b35Text + '，B15 平均单曲 ' + b15Text +
        (gap === null ? '。' : '，相差 ' + Math.abs(gap).toFixed(1) + (gap >= 0 ? '（B35 更高）。' : '（B15 更高）。')));
    }
    lines.push('B50 平均达成率 ' + (stats.avgAch === null ? '—' : stats.avgAch.toFixed(2) + '%') +
      '，平均定数 ' + (stats.avgDs === null ? '—' : stats.avgDs.toFixed(2)) +
      '；14.4+ 共 ' + stats.high144 + ' 首' +
      (stats.high145 ? '（14.5+ ' + stats.high145 + ' 首）' : '') + '。');
    drawWrapped(ctx, lines.join(''), x + 24, y + 102, {
      size: 13.5, weight: 500, color: C.muted, lineHeight: 24, maxWidth: w - 48, maxLines: 3
    });
  }

  function drawFooter(ctx, y, meta) {
    ctx.strokeStyle = C.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(M, y);
    ctx.lineTo(W - M, y);
    ctx.stroke();
    var sync = meta && meta.last_updated_at ? fmtDate(meta.last_updated_at) : fmtDate(new Date());
    drawText(ctx, '数据同步 ' + sync + ' · 仅供个人学习研究', M, y + 14, {
      size: 10.5, weight: 500, color: C.faint
    });
    drawText(ctx, '舞萌链路 · MAIMAI LENS', W - M, y + 14, {
      size: 10.5, weight: 700, color: C.faint, align: 'right'
    });
  }

  function render(data, charts) {
    if (!data || data.ok === false) return Promise.reject(new Error('没有可用的 B50 数据'));
    var matcher = null;
    if (root.MaimaiB50 && root.MaimaiB50.createMatcher && Array.isArray(charts) && charts.length) {
      matcher = root.MaimaiB50.createMatcher(charts);
    }
    var b35 = sortScores(data.b35).map(function (score) { return decorate(score, matcher); });
    var b15 = sortScores(data.b15).map(function (score) { return decorate(score, matcher); });
    var entries = b35.concat(b15);
    var b35Rows = Math.ceil(b35.length / COLS);
    var b15Rows = Math.ceil(b15.length / COLS);
    var b35Top = SECTION_TOP + SECTION_HEAD_H;
    var b35H = b35Rows ? b35Rows * CARD_H + Math.max(0, b35Rows - 1) * CARD_GAP : 0;
    var b15HeadingTop = b35Top + b35H + 34;
    var b15Top = b15HeadingTop + SECTION_HEAD_H;
    var b15H = b15Rows ? b15Rows * CARD_H + Math.max(0, b15Rows - 1) * CARD_GAP : 0;
    var statsTop = b15Top + b15H + 30;
    var footerTop = statsTop + STATS_H + 34;
    var height = footerTop + 54;

    return loadCovers(entries).then(function (images) {
      var canvas = document.createElement('canvas');
      canvas.width = W;
      canvas.height = height;
      var ctx = canvas.getContext('2d');
      if (!ctx) throw new Error('当前浏览器不支持 Canvas');
      drawBackground(ctx, height);
      drawHeader(ctx, data);
      drawSectionHeading(ctx, 'B35', b35, C.pink, SECTION_TOP);
      drawGrid(ctx, b35, b35Top, images);
      drawSectionHeading(ctx, 'B15', b15, C.purple, b15HeadingTop);
      drawGrid(ctx, b15, b15Top, images);
      drawStats(ctx, readStats(b35, b15), statsTop);
      drawFooter(ctx, footerTop, data.meta);
      return new Promise(function (resolve, reject) {
        if (typeof canvas.toBlob === 'function') {
          canvas.toBlob(function (blob) {
            if (blob) resolve(blob);
            else reject(new Error('B50 图片导出失败'));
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
    });
  }

  root.MaimaiB50Poster = { render: render };
})(typeof globalThis !== 'undefined' ? globalThis : this);
