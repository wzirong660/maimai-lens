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


  // ---------------------------------------------------------------- full profile
  // The "complete" poster intentionally reuses this module's B50 layout,
  // light palette, card helpers and cover loader.  It combines the B50 payload,
  // the live /api/ability report and the analysis "stuck" list so every section
  // is generated from the current player's data.

  var GROUP_ORDER = ['交互', '楼梯', '双押', '滑键', '触摸', '节奏', '耐力', '手'];
  var GROUP_WORD = {
    '交互': '交互', '楼梯': '楼梯', '双押': '双押', '滑键': '滑键',
    '触摸': '触摸', '节奏': '节奏感', '耐力': '耐力', '手': '手序'
  };

  function groupWord(name) {
    return GROUP_WORD[name] || name;
  }
  var FULL_HEADER_H = 590;
  var FULL_HEADER_GAP = 16;
  var REC_CARD_H = 186;
  var REC_GAP = 14;
  var DETAIL_CARD_H = 238;
  var DETAIL_SUMMARY_H = 82;
  var FULL_EVAL_H = 196;
  var FULL_COLS = 4;
  var FULL_CARD_H = 124;
  var FULL_CARD_GAP = 10;
  var FULL_FOOTER_H = 56;
  var RATE_NEXT_STEPS = [94, 95, 96, 97, 98, 99, 99.5, 100, 100.5];

  function fixed(value, digits) {
    var n = Number(value);
    return Number.isFinite(n) ? n.toFixed(digits) : '—';
  }

  function fmtSigned(value, digits) {
    var n = Number(value);
    if (!Number.isFinite(n)) return '—';
    var text = n.toFixed(digits);
    return n >= 0 ? '+' + text : text;
  }

  function fmtDateTime(value) {
    if (!value) return '';
    var date = new Date(value);
    if (isNaN(date.getTime())) return String(value);
    function pad(n) { return n < 10 ? '0' + n : String(n); }
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate()) +
      ' ' + pad(date.getHours()) + ':' + pad(date.getMinutes());
  }

  function ratingTierLabel(rating) {
    var v = Number(rating);
    if (!Number.isFinite(v)) return '';
    if (v >= 15000) return '彩框';
    if (v >= 14500) return '铂金框';
    if (v >= 14000) return '金框';
    if (v >= 13000) return '银框';
    if (v >= 12000) return '铜框';
    if (v >= 10000) return '紫框';
    if (v >= 7000) return '红框';
    if (v >= 4000) return '黄框';
    if (v >= 2000) return '绿框';
    if (v >= 1000) return '蓝框';
    return '白框';
  }

  function previousRateStep(next) {
    var value = Number(next);
    var prev = RATE_NEXT_STEPS[0];
    RATE_NEXT_STEPS.forEach(function (step) {
      if (step < value) prev = step;
    });
    return prev;
  }

  function rateStepLabel(next) {
    return rateFor({ achievements: Number(next) }) || '下一档';
  }

  function topGroupEntries(groups) {
    var g = groups || {};
    return GROUP_ORDER.map(function (name) {
      return { name: name, word: GROUP_WORD[name] || name, value: Number(g[name]) || 0 };
    }).sort(function (a, b) { return b.value - a.value; });
  }

  function topWeakNames(ability, limit) {
    var tags = (ability.weak_tags || []).slice().sort(function (a, b) {
      return Number(a.res) - Number(b.res);
    });
    return tags.slice(0, limit || 3).map(function (tag) { return groupWord(tag.tag); });
  }

  function topStrongTags(ability, limit) {
    var tags = (ability.strong_tags || []).slice().sort(function (a, b) {
      return Number(b.res) - Number(a.res);
    });
    return tags.slice(0, limit || 5);
  }

  function topWeakTags(ability, limit) {
    var tags = (ability.weak_tags || []).slice().sort(function (a, b) {
      return Number(a.res) - Number(b.res);
    });
    return tags.slice(0, limit || 5);
  }

  function uniqueRecommendations(ability) {
    var seen = {};
    var out = [];
    (ability.recommendations || []).forEach(function (rec) {
      var key = rec.chart_id || (rec.song_id + '|' + rec.ds);
      if (seen[key]) return;
      seen[key] = true;
      out.push(rec);
    });
    return out.slice(0, 4);
  }

  function drawSparkle(ctx, x, y, size, color) {
    ctx.save();
    ctx.translate(x, y);
    ctx.fillStyle = color || 'rgba(223, 59, 118, 0.42)';
    ctx.beginPath();
    ctx.moveTo(0, -size);
    ctx.quadraticCurveTo(size * 0.12, -size * 0.12, size, 0);
    ctx.quadraticCurveTo(size * 0.12, size * 0.12, 0, size);
    ctx.quadraticCurveTo(-size * 0.12, size * 0.12, -size, 0);
    ctx.quadraticCurveTo(-size * 0.12, -size * 0.12, 0, -size);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  function drawAvatarPhoto(ctx, image, name, x, y, r) {
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.clip();
    if (image) {
      var scale = Math.max((r * 2) / image.width, (r * 2) / image.height);
      var sw = r * 2;
      var sh = r * 2;
      var sx = (image.width * scale - sw) / (2 * scale);
      var sy = (image.height * scale - sh) / (2 * scale);
      ctx.drawImage(image, sx, sy, sw / scale, sh / scale, x - r, y - r, sw, sh);
    } else {
      var gradient = ctx.createLinearGradient(x - r, y - r, x + r, y + r);
      gradient.addColorStop(0, '#ff9cc7');
      gradient.addColorStop(1, '#9f8cf5');
      ctx.fillStyle = gradient;
      ctx.fillRect(x - r, y - r, r * 2, r * 2);
      drawText(ctx, initialOf(name), x, y + 2, {
        size: r * 0.9, weight: 800, color: '#ffffff', align: 'center', baseline: 'middle'
      });
    }
    ctx.restore();
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.lineWidth = 4;
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.88)';
    ctx.stroke();
    ctx.restore();
  }

  function drawFullRadar(ctx, groups, cx, cy, radius) {
    var values = GROUP_ORDER.map(function (name) { return Number((groups || {})[name]) || 0; });
    var ringRatios = [0.25, 0.5, 0.75, 1.0];
    function point(index, ratio) {
      var angle = -Math.PI / 2 + index * Math.PI * 2 / GROUP_ORDER.length;
      return [cx + Math.cos(angle) * radius * ratio, cy + Math.sin(angle) * radius * ratio];
    }
    ctx.save();
    ctx.lineJoin = 'round';
    ringRatios.forEach(function (ratio) {
      ctx.beginPath();
      GROUP_ORDER.forEach(function (_, index) {
        var p = point(index, ratio);
        if (index === 0) ctx.moveTo(p[0], p[1]);
        else ctx.lineTo(p[0], p[1]);
      });
      ctx.closePath();
      ctx.strokeStyle = 'rgba(123, 92, 201, 0.16)';
      ctx.lineWidth = 1;
      ctx.stroke();
    });
    GROUP_ORDER.forEach(function (_, index) {
      var p = point(index, 1);
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(p[0], p[1]);
      ctx.strokeStyle = 'rgba(123, 92, 201, 0.14)';
      ctx.lineWidth = 1;
      ctx.stroke();
    });
    var ratios = values.map(function (value) {
      return Math.max(0.06, Math.min(1, (50 + value * 80) / 100));
    });
    ctx.beginPath();
    ratios.forEach(function (ratio, index) {
      var p = point(index, ratio);
      if (index === 0) ctx.moveTo(p[0], p[1]);
      else ctx.lineTo(p[0], p[1]);
    });
    ctx.closePath();
    var fill = ctx.createRadialGradient(cx, cy, 0, cx, cy, radius);
    fill.addColorStop(0, 'rgba(223, 59, 118, 0.21)');
    fill.addColorStop(1, 'rgba(123, 92, 201, 0.11)');
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.strokeStyle = '#df5b93';
    ctx.lineWidth = 2.2;
    ctx.stroke();
    ratios.forEach(function (ratio, index) {
      var p = point(index, ratio);
      ctx.beginPath();
      ctx.arc(p[0], p[1], 4.2, 0, Math.PI * 2);
      ctx.fillStyle = '#df3b76';
      ctx.fill();
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = '#ffffff';
      ctx.stroke();
    });
    GROUP_ORDER.forEach(function (name, index) {
      var angle = -Math.PI / 2 + index * Math.PI * 2 / GROUP_ORDER.length;
      var lx = cx + Math.cos(angle) * (radius + 27);
      var ly = cy + Math.sin(angle) * (radius + 27);
      var align = 'center';
      if (Math.cos(angle) > 0.25) align = 'left';
      else if (Math.cos(angle) < -0.25) align = 'right';
      var baseline = 'middle';
      if (Math.sin(angle) < -0.45) baseline = 'bottom';
      else if (Math.sin(angle) > 0.45) baseline = 'top';
      drawText(ctx, groupWord(name), lx, ly, {
        size: 14, weight: 700, color: '#4d3d6d', align: align, baseline: baseline
      });
    });
    ctx.restore();
  }

  function drawChipBox(ctx, x, y, w, h, title, labels, tone) {
    var strong = tone === 'strong';
    ctx.save();
    ctx.shadowColor = 'rgba(82, 62, 145, 0.10)';
    ctx.shadowBlur = 16;
    ctx.shadowOffsetY = 5;
    fillRoundRect(ctx, x, y, w, h, 15, 'rgba(255, 255, 255, 0.86)', C.cardLine);
    ctx.restore();
    fillRoundRect(ctx, x, y, w, h, 15, 'rgba(255, 255, 255, 0.86)', C.cardLine);
    drawText(ctx, title, x + 14, y + 14, {
      size: 12, weight: 800, color: strong ? '#1e8b67' : '#d43b76'
    });
    var chipFont = 11.5;
    var cursor = x + 56;
    (labels || []).forEach(function (label) {
      ctx.save();
      ctx.font = font(650, chipFont);
      var text = fitText(ctx, label, 62);
      var cw = ctx.measureText(text).width + 18;
      ctx.restore();
      if (cursor + cw > x + w - 8) return;
      fillRoundRect(ctx, cursor, y + 10, cw, 26, 13,
        strong ? 'rgba(103, 224, 164, 0.20)' : 'rgba(255, 79, 139, 0.14)',
        strong ? 'rgba(28, 153, 122, 0.24)' : 'rgba(223, 59, 118, 0.20)');
      drawText(ctx, text, cursor + 9, y + 18, {
        size: chipFont, weight: 650, color: strong ? '#167c5d' : '#c52d67', maxWidth: 64
      });
      cursor += cw + 6;
    });
  }

  function drawFullHeader(ctx, data, ability, avatarImage) {
    var user = data.user || {};
    var name = user.name || 'PLAYER';
    var rating = data.rating !== undefined ? data.rating : user.rating;
    var courseRank = Number(user.course_rank);
    var tier = Number.isFinite(courseRank) && RANK_NAMES[courseRank] ? RANK_NAMES[courseRank] : '';
    var scoreCount = data.score_count !== undefined ? data.score_count : (ability.total_scores !== undefined ? ability.total_scores : '—');
    var totalPc = data.total_pc !== undefined ? data.total_pc : '—';

    var rainbow = ctx.createLinearGradient(0, 0, W, 0);
    rainbow.addColorStop(0, '#f3a5c8');
    rainbow.addColorStop(0.28, '#f6d39d');
    rainbow.addColorStop(0.52, '#b8e8ee');
    rainbow.addColorStop(0.76, '#c7b3f2');
    rainbow.addColorStop(1, '#f1acd0');
    ctx.fillStyle = rainbow;
    ctx.fillRect(0, 0, W, 6);

    drawSparkle(ctx, 525, 137, 8, 'rgba(223, 59, 118, 0.33)');
    drawSparkle(ctx, 1143, 489, 10, 'rgba(224, 167, 91, 0.42)');
    drawSparkle(ctx, 1048, 592, 7, 'rgba(179, 143, 237, 0.36)');

    var logo = ctx.createLinearGradient(M, 30, M + 20, 50);
    logo.addColorStop(0, '#ff8abd');
    logo.addColorStop(1, '#9b7ae6');
    fillRoundRect(ctx, M, 29, 18, 18, 6, logo);
    drawText(ctx, '舞萌能力画像', M + 27, 26, { size: 14, weight: 800, color: '#35284e' });

    fillRoundRect(ctx, W - M - 268, 24, 268, 30, 15, 'rgba(255, 255, 255, 0.70)', 'rgba(223, 59, 118, 0.14)');
    drawText(ctx, '舞萌DX · KALEiDOSCOPE', W - M - 134, 34, {
      size: 11, weight: 700, color: '#cf3e75', align: 'center', baseline: 'middle'
    });

    drawText(ctx, '玩家能力与吃分点', M, 63, { size: 42, weight: 800, color: '#2b2444' });
    ctx.save();
    ctx.font = font(800, 42);
    var titleW = ctx.measureText('玩家能力与吃分点').width;
    ctx.restore();
    drawText(ctx, 'PLAYER PROFILE', M + titleW + 16, 81, {
      size: 12, weight: 600, color: C.faint
    });

    var avatarX = M + 66;
    var avatarY = 216;
    var avatarR = 62;
    drawAvatarPhoto(ctx, avatarImage, name, avatarX, avatarY, avatarR);

    var nameX = M + 150;
    var nameY = 151;
    ctx.save();
    ctx.font = font(800, 38);
    var fittedName = fitText(ctx, name, 500);
    var nameW = ctx.measureText(fittedName).width;
    ctx.restore();
    drawText(ctx, fittedName, nameX, nameY, { size: 38, weight: 800, color: '#2b2444' });
    if (tier) {
      ctx.save();
      ctx.font = font(700, 13);
      var tierW = ctx.measureText(tier).width + 28;
      ctx.restore();
      var tierX = nameX + nameW + 14;
      var tierGradient = ctx.createLinearGradient(tierX, 0, tierX + tierW, 0);
      tierGradient.addColorStop(0, '#f07aa3');
      tierGradient.addColorStop(1, '#af74d2');
      fillRoundRect(ctx, tierX, 164, tierW, 28, 14, tierGradient);
      drawText(ctx, tier, tierX + tierW / 2, 178, {
        size: 13, weight: 750, color: '#ffffff', align: 'center', baseline: 'middle'
      });
    }

    var metaParts = [];
    var rankPercent = data.national_top_percent;
    if (rankPercent !== null && rankPercent !== undefined && Number.isFinite(Number(rankPercent))) {
      metaParts.push('全国前 ' + fixed(rankPercent, 1) + '%');
    } else {
      var tierLabel = ratingTierLabel(rating);
      if (tierLabel) metaParts.push(tierLabel);
    }
    if (scoreCount !== null && scoreCount !== undefined) metaParts.push('全成绩 ' + scoreCount + ' 首');
    if (totalPc !== null && totalPc !== undefined) metaParts.push('PC ' + totalPc);
    drawText(ctx, metaParts.join(' · '), nameX, 198, {
      size: 14.5, weight: 600, color: C.muted, maxWidth: 500
    });

    drawText(ctx, 'RATING', M, 283, { size: 11.5, weight: 700, color: C.faint });
    ctx.save();
    ctx.font = font(800, 96);
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    var ratingGradient = ctx.createLinearGradient(0, 300, 0, 405);
    ratingGradient.addColorStop(0, '#e13a78');
    ratingGradient.addColorStop(1, '#7b5cc9');
    ctx.fillStyle = ratingGradient;
    ctx.fillText(fmtRating(rating), M - 4, 300);
    ctx.restore();
    drawText(ctx, 'B35 ' + fmtRating(data.rating_b35), M + 320, 336, {
      size: 15.5, weight: 700, color: '#594879'
    });
    drawText(ctx, 'B15 ' + fmtRating(data.rating_b15), M + 320, 361, {
      size: 15.5, weight: 700, color: '#594879'
    });

    drawFullRadar(ctx, ability.groups || {}, W - M - 205, 245, 148);

    var groups = topGroupEntries(ability.groups || {});
    var strengths = groups.filter(function (entry) { return entry.value > 0; }).slice(0, 3);
    var weakNames = topWeakNames(ability, 3);
    var strengthText = strengths.map(function (entry) { return entry.word; }).join('、');
    var weakText = weakNames.join('、');
    var prefix = strengthText ? '强在' : '当前优势不明显';
    var suffix = weakText ? '，' + weakText + '是失分点。' : '，当前没有明显短板。';
    var quoteSize = 30;
    var quoteX = M + 18;
    var quoteY = 442;
    var barGradient = ctx.createLinearGradient(0, 442, 0, 488);
    barGradient.addColorStop(0, '#e13a78');
    barGradient.addColorStop(1, '#b06bd5');
    fillRoundRect(ctx, M, 442, 6, 47, 3, barGradient);
    var qx = quoteX;
    drawText(ctx, prefix, qx, quoteY, { size: quoteSize, weight: 800, color: '#45345f' });
    ctx.save();
    ctx.font = font(800, quoteSize);
    qx += ctx.measureText(prefix).width;
    ctx.restore();
    if (strengthText) {
      ctx.save();
      ctx.font = font(800, quoteSize);
      var strengthGrad = ctx.createLinearGradient(qx, 0, qx + ctx.measureText(strengthText).width, 0);
      strengthGrad.addColorStop(0, '#e13a78');
      strengthGrad.addColorStop(1, '#9b6cdb');
      ctx.fillStyle = strengthGrad;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      ctx.fillText(strengthText, qx, quoteY);
      qx += ctx.measureText(strengthText).width;
      ctx.restore();
    }
    drawText(ctx, suffix, qx, quoteY, { size: quoteSize, weight: 800, color: '#45345f' });

    drawChipBox(ctx, M, 512, (W - 2 * M - 14) / 2, 48, '强项',
      topStrongTags(ability, 5).map(function (tag) { return groupWord(tag.tag); }), 'strong');
    drawChipBox(ctx, M + (W - 2 * M + 14) / 2, 512, (W - 2 * M - 14) / 2, 48, '短板',
      topWeakTags(ability, 5).map(function (tag) { return groupWord(tag.tag); }), 'weak');
  }

  function drawRecSection(ctx, recs, images, titleTop, cardsTop) {
    var topNext = recs.length ? Number(recs[0].next) : null;
    var title = topNext !== null ? '最接近 ' + rateStepLabel(topNext) + ' 的吃分点' : '吃分推荐';
    drawText(ctx, title, M, titleTop, { size: 21, weight: 800, color: '#2b2444' });
    if (topNext !== null) {
      drawText(ctx, '推到 ' + fixed(topNext, 1) + '% 的收益', M + 315, titleTop + 7, {
        size: 11.5, weight: 600, color: C.faint
      });
    }
    if (!recs.length) {
      drawText(ctx, '当前没有可以通过下一档获得 rating 的曲目。', M, cardsTop + 16, {
        size: 14, weight: 500, color: C.muted
      });
      return;
    }
    var cols = 4;
    var cardW = (W - 2 * M - REC_GAP * (cols - 1)) / cols;
    recs.forEach(function (rec, index) {
      var x = M + index * (cardW + REC_GAP);
      var y = cardsTop;
      ctx.save();
      ctx.shadowColor = 'rgba(82, 62, 145, 0.12)';
      ctx.shadowBlur = 18;
      ctx.shadowOffsetY = 6;
      fillRoundRect(ctx, x, y, cardW, REC_CARD_H, 18, 'rgba(255, 255, 255, 0.88)', C.cardLine);
      ctx.restore();
      fillRoundRect(ctx, x, y, cardW, REC_CARD_H, 18, 'rgba(255, 255, 255, 0.88)', C.cardLine);

      var pad = 10;
      var coverH = 100;
      var coverW = cardW - pad * 2;
      var image = images[String(rec.song_id)];
      ctx.save();
      roundRectPath(ctx, x + pad, y + pad, coverW, coverH, 12);
      ctx.clip();
      if (image) {
        var scale = Math.max(coverW / image.width, coverH / image.height);
        var sw = coverW / scale;
        var sh = coverH / scale;
        ctx.drawImage(image, (image.width - sw) / 2, (image.height - sh) / 2, sw, sh,
          x + pad, y + pad, coverW, coverH);
      } else {
        var hue = hashHue(rec.song_id || rec.title);
        var gradient = ctx.createLinearGradient(x, y, x + coverW, y + coverH);
        gradient.addColorStop(0, 'hsl(' + hue + ', 72%, 75%)');
        gradient.addColorStop(1, 'hsl(' + ((hue + 42) % 360) + ', 60%, 62%)');
        ctx.fillStyle = gradient;
        ctx.fillRect(x + pad, y + pad, coverW, coverH);
        drawText(ctx, initialOf(rec.title), x + cardW / 2, y + pad + coverH / 2 - 12, {
          size: 38, weight: 800, color: '#ffffff', align: 'center'
        });
      }
      ctx.restore();
      fillRoundRect(ctx, x + cardW - 68, y + coverH - 22, 50, 28, 10, 'rgba(223, 59, 118, 0.92)');
      drawText(ctx, '+' + (Math.abs(rec.gain - Math.round(rec.gain)) < 0.01 ? String(Math.round(rec.gain)) : fixed(rec.gain, 1)),
        x + cardW - 43, y + coverH - 8, {
          size: 14, weight: 800, color: '#ffffff', align: 'center', baseline: 'middle'
        });

      drawText(ctx, stripType(rec.title), x + pad + 2, y + 121, {
        size: 15, weight: 750, color: '#2b2444', maxWidth: cardW - 24
      });
      var label = rateStepLabel(rec.next);
      drawText(ctx, '定数 ' + fixed(rec.ds, 1) + ' · ' + label + ' 还差 ' +
        fixed(Math.max(0, Number(rec.next) - Number(rec.ach)), 2) + '%',
        x + pad + 2, y + 146, { size: 11.5, weight: 600, color: '#7d7294', maxWidth: cardW - 24 });
      var prev = previousRateStep(rec.next);
      var progress = Math.max(0, Math.min(1, (Number(rec.ach) - prev) / Math.max(0.001, Number(rec.next) - prev)));
      fillRoundRect(ctx, x + pad + 2, y + 171, cardW - pad * 2 - 4, 5, 2.5, 'rgba(223, 59, 118, 0.10)');
      var barGradient = ctx.createLinearGradient(x + pad, 0, x + cardW - pad, 0);
      barGradient.addColorStop(0, '#ee6ea0');
      barGradient.addColorStop(1, '#a789ef');
      fillRoundRect(ctx, x + pad + 2, y + 171, Math.max(4, (cardW - pad * 2 - 4) * progress), 5, 2.5, barGradient);
    });
  }

  function drawBar(ctx, label, value, x, y, barW, colorA, colorB) {
    drawText(ctx, label, x, y + 1, { size: 11.5, weight: 600, color: '#6b5a87', maxWidth: 38 });
    var trackX = x + 42;
    fillRoundRect(ctx, trackX, y + 5, barW, 7, 3.5, 'rgba(123, 92, 201, 0.10)');
    var pct = Math.max(4, Math.min(100, 50 + Number(value) * 80));
    var gradient = ctx.createLinearGradient(trackX, 0, trackX + barW, 0);
    gradient.addColorStop(0, colorA || '#f18ab4');
    gradient.addColorStop(1, colorB || '#9e86e6');
    fillRoundRect(ctx, trackX, y + 5, barW * pct / 100, 7, 3.5, gradient);
    drawText(ctx, fmtSigned(value, 2), trackX + barW + 10, y + 1, {
      size: 11, weight: 600, color: '#8d7ca7', align: 'right'
    });
  }

  function drawPillRows(ctx, items, x, y, maxWidth, tone) {
    var chipFont = 12;
    var chipH = 27;
    var cursorX = x;
    var cursorY = y;
    items.forEach(function (label) {
      ctx.save();
      ctx.font = font(700, chipFont);
      var cw = ctx.measureText(label).width + 18;
      ctx.restore();
      if (cursorX > x && cursorX + cw > x + maxWidth) {
        cursorX = x;
        cursorY += chipH + 7;
      }
      fillRoundRect(ctx, cursorX, cursorY, cw, chipH, 13.5,
        tone === 'weak' ? 'rgba(255, 79, 139, 0.12)' : 'rgba(103, 224, 164, 0.12)',
        tone === 'weak' ? 'rgba(255, 79, 139, 0.26)' : 'rgba(103, 224, 164, 0.25)');
      drawText(ctx, label, cursorX + 9, cursorY + 7, {
        size: chipFont, weight: 700, color: tone === 'weak' ? '#cf3b76' : '#1d8a67'
      });
      cursorX += cw + 7;
    });
    return cursorY + chipH;
  }

  function drawFullCard(ctx, entry, x, y, w, h, coverImage) {
    var pad = 8;
    var coverSize = 68;
    var infoX = x + pad + coverSize + 8;
    var infoW = w - (infoX - x) - 8;
    ctx.save();
    ctx.shadowColor = 'rgba(82, 62, 145, 0.10)';
    ctx.shadowBlur = 12;
    ctx.shadowOffsetY = 4;
    fillRoundRect(ctx, x, y, w, h, 15, C.card, C.cardLine);
    ctx.restore();
    fillRoundRect(ctx, x, y, w, h, 15, C.card, C.cardLine);
    drawCover(ctx, coverImage, entry, x + pad, y + pad, coverSize);

    // Fit the complete song title, shrinking only slightly instead of cutting it.
    var titleLines = [];
    var titleSize = 11.4;
    ctx.save();
    for (var size = 11.4; size >= 9.2; size -= 0.3) {
      ctx.font = font(700, size);
      var allLines = wrapLines(ctx, entry.title, infoW, 0);
      if (allLines.length <= 3) {
        titleSize = size;
        titleLines = allLines;
        break;
      }
    }
    if (!titleLines.length) {
      titleSize = 9.2;
      ctx.font = font(700, titleSize);
      titleLines = wrapLines(ctx, entry.title, infoW, 3);
    }
    ctx.fillStyle = C.text;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    var titleLineHeight = titleSize * 1.18;
    titleLines.forEach(function (line, index) {
      ctx.fillText(line, infoX, y + 7 + index * titleLineHeight);
    });
    ctx.restore();

    var achText = Number.isFinite(entry.achievement) ? entry.achievement.toFixed(4) + '%' : '—';
    drawText(ctx, achText, infoX, y + 50, { size: 15.5, weight: 800, maxWidth: infoW - 36 });
    if (entry.rate) {
      drawText(ctx, entry.rate, x + w - 8, y + 53, {
        size: 11, weight: 800, color: rateColor(entry.rate), align: 'right'
      });
    }
    var level = Number.isFinite(entry.levelValue) ? entry.levelValue.toFixed(1) : entry.levelFallback;
    var levelText = entry.levelIndex ? entry.levelIndex + ' ' + level : level;
    drawText(ctx, levelText, infoX, y + 71, { size: 9.8, weight: 600, color: C.muted, maxWidth: infoW });
    drawText(ctx, fmtRating(entry.rating), infoX, y + 88, { size: 15.5, weight: 800, color: C.purple });
    if (entry.playCount !== null && entry.playCount !== undefined && entry.playCount !== '') {
      drawText(ctx, 'PC ' + entry.playCount, x + w - 8, y + 91, {
        size: 9.5, weight: 600, color: C.faint, align: 'right'
      });
    }
  }

  function drawFullGrid(ctx, entries, top, images) {
    var rowH = FULL_CARD_H + FULL_CARD_GAP;
    var cardW = (W - 2 * M - FULL_CARD_GAP * (FULL_COLS - 1)) / FULL_COLS;
    entries.forEach(function (entry, index) {
      var col = index % FULL_COLS;
      var row = Math.floor(index / FULL_COLS);
      drawFullCard(ctx, entry, M + col * (cardW + FULL_CARD_GAP), top + row * rowH, cardW, FULL_CARD_H, images[entry.coverId]);
    });
    if (!entries.length) {
      drawText(ctx, '暂无成绩', M, top + 12, { size: 14, color: C.faint });
    }
  }

  function drawDetailSection(ctx, data, ability, analysis, top, stats) {
    var groups = topGroupEntries(ability.groups || {});
    var weakTags = topWeakTags(ability, 3);
    var stuck = (analysis && analysis.stuck ? analysis.stuck : []).slice(0, 4);
    var rating = data.rating !== undefined ? data.rating : (data.user || {}).rating;
    var scoreCount = data.score_count !== undefined ? data.score_count : '—';
    var totalPc = data.total_pc !== undefined ? data.total_pc : '—';
    var courseRank = Number((data.user || {}).course_rank);
    var tier = Number.isFinite(courseRank) && RANK_NAMES[courseRank] ? RANK_NAMES[courseRank] : '';

    drawText(ctx, '个人能力详情', M, top, { size: 24, weight: 800, color: '#2b2444' });
    drawText(ctx, '相对全服同谱平均（同难度、同谱面）', M + 184, top + 8, {
      size: 12, weight: 600, color: C.faint
    });

    var cardsTop = top + 42;
    var gap = 14;
    var cardW = (W - 2 * M - gap) / 2;
    [0, 1].forEach(function (index) {
      var x = M + index * (cardW + gap);
      ctx.save();
      ctx.shadowColor = 'rgba(82, 62, 145, 0.10)';
      ctx.shadowBlur = 18;
      ctx.shadowOffsetY = 6;
      fillRoundRect(ctx, x, cardsTop, cardW, DETAIL_CARD_H, 18, 'rgba(255, 255, 255, 0.90)', C.cardLine);
      ctx.restore();
      fillRoundRect(ctx, x, cardsTop, cardW, DETAIL_CARD_H, 18, 'rgba(255, 255, 255, 0.90)', C.cardLine);
    });

    var innerPad = 18;
    var leftX = M;
    var rightX = M + cardW + gap;
    drawText(ctx, '分组优势 / 短板', leftX + innerPad, cardsTop + 17, {
      size: 16, weight: 800, color: '#2b2444'
    });
    drawText(ctx, '残差 = 你的达成率 − 全服同谱平均（同难度、同谱面）', leftX + innerPad, cardsTop + 39, {
      size: 10.5, weight: 500, color: C.faint, maxWidth: cardW - innerPad * 2
    });
    var groupRowH = 22;
    groups.forEach(function (entry, index) {
      drawBar(ctx, entry.word, entry.value, leftX + innerPad, cardsTop + 61 + index * groupRowH,
        cardW - innerPad * 2 - 110);
    });

    drawText(ctx, '卡点（PC 高、仍低于同类平均）', rightX + innerPad, cardsTop + 17, {
      size: 16, weight: 800, color: '#2b2444', maxWidth: cardW - innerPad * 2
    });
    stuck.forEach(function (entry, index) {
      var rowY = cardsTop + 54 + index * 38;
      fillRoundRect(ctx, rightX + innerPad, rowY + 8, 5, 5, 2.5, '#df3b76');
      drawText(ctx, stripType(entry.title || ''), rightX + innerPad + 14, rowY, {
        size: 13.3, weight: 700, color: '#372b50', maxWidth: cardW - innerPad * 2 - 14
      });
      var sub = (entry.difficulty || 'Master') + ' ' + fixed(entry.level, 1) +
        ' · 达成 ' + fixed(entry.ach, 2) + ' · PC ' + (entry.pc === null || entry.pc === undefined ? '—' : entry.pc);
      drawText(ctx, sub, rightX + innerPad + 14, rowY + 19, {
        size: 11, weight: 500, color: '#9b8ab5', maxWidth: cardW - innerPad * 2 - 14
      });
    });
    if (!stuck.length) {
      drawText(ctx, '当前没有明显卡点。', rightX + innerPad, cardsTop + 58, {
        size: 13, weight: 500, color: C.faint
      });
    }
    drawWrapped(ctx, stuck.length ? '这些谱练得不少但还没到同难度平均线，先不急着推。' : '',
      rightX + innerPad, cardsTop + 199, {
        size: 11, weight: 500, color: '#a393bb', maxWidth: cardW - innerPad * 2,
        lineHeight: 17, maxLines: 2
      });

    var summaryTop = cardsTop + DETAIL_CARD_H + 14;
    fillRoundRect(ctx, M, summaryTop, W - 2 * M, DETAIL_SUMMARY_H, 18, 'rgba(255, 255, 255, 0.90)', C.cardLine);
    var strongNames = groups.filter(function (entry) { return entry.value > 0; }).slice(0, 3)
      .map(function (entry) { return entry.word; }).join('、');
    var weakNames = weakTags.map(function (tag) { return groupWord(tag.tag); }).join('、');
    var summary = '全成绩 ' + scoreCount + ' 首，总 PC ' + totalPc + ' 次；' +
      (tier || '—') + '，Rating ' + fmtRating(rating) + '。';
    if (strongNames) summary += '整体优势集中在' + strongNames + '；';
    summary += weakNames ? '短板集中在' + weakNames + '。' : '当前没有明显短板标签。';
    summary += '继续冲分时，优先补足短板配置比单纯堆高定数更直接。';
    drawWrapped(ctx, summary, M + 20, summaryTop + 15, {
      size: 13.2, weight: 550, color: '#4c3d69', maxWidth: W - 2 * M - 40,
      lineHeight: 22, maxLines: 3
    });
  }

  function drawFullEval(ctx, data, ability, stats, top) {
    fillRoundRect(ctx, M, top, W - 2 * M, FULL_EVAL_H, 20, 'rgba(255, 255, 255, 0.88)', C.cardLine);
    drawText(ctx, 'B50 评价', M + 24, top + 20, { size: 19, weight: 800, color: '#2b2444' });
    drawText(ctx, 'CURRENT B35 + B15', W - M - 24, top + 26, {
      size: 10.5, weight: 700, color: C.faint, align: 'right'
    });
    var labels = [
      'SSS+ ' + (stats.rates['SSS+'] || 0),
      'SSS ' + (stats.rates['SSS'] || 0),
      'SS+ ' + (stats.rates['SS+'] || 0),
      '平均定数 ' + fixed(stats.avgDs, 2),
      '14.4+ ' + stats.high144 + ' 首'
    ];
    drawChips(ctx, labels, M + 24, top + 51, W - 2 * M - 48);

    var b35Text = stats.b35Avg === null ? '—' : stats.b35Avg.toFixed(1);
    var b15Text = stats.b15Avg === null ? '—' : stats.b15Avg.toFixed(1);
    var gap = (stats.b35Avg !== null && stats.b15Avg !== null) ? stats.b35Avg - stats.b15Avg : null;
    var text = 'B50 平均达成率 ' + fixed(stats.avgAch, 2) + '%、平均定数 ' + fixed(stats.avgDs, 2) +
      '；B35 平均单曲 ' + b35Text + '，B15 ' + b15Text;
    if (gap !== null) text += '（B15 ' + (gap >= 0 ? '低 ' : '高 ') + Math.abs(gap).toFixed(1) + '）';
    text += '；14.4+ 共 ' + stats.high144 + ' 首' +
      (stats.high145 ? '（14.5+ ' + stats.high145 + ' 首）' : '') + '。';
    var ssplus = (ability.b50 && ability.b50.ssplus) ? ability.b50.ssplus : [];
    if (ssplus.length) {
      var high = ssplus.filter(function (entry) { return Number(entry.level) >= 14.4; }).length;
      text += ' ' + ssplus.length + ' 首 SS+ 中有 ' + high + ' 首在 14.4+，是当前 Rating 最直接的吃分点。';
    }
    drawWrapped(ctx, text, M + 24, top + 105, {
      size: 13.3, weight: 500, color: C.muted, lineHeight: 24, maxWidth: W - 2 * M - 48, maxLines: 3
    });
  }

  function drawFullFooter(ctx, y, meta) {
    ctx.strokeStyle = C.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(M, y);
    ctx.lineTo(W - M, y);
    ctx.stroke();
    var sync = meta && meta.last_updated_at ? fmtDateTime(meta.last_updated_at) : fmtDate(new Date());
    drawText(ctx, '数据完整同步 ' + sync + ' · 基线：水鱼 chart_stats 同谱全服平均', M, y + 15, {
      size: 10.5, weight: 500, color: C.faint
    });
    drawText(ctx, '舞萌链路 · MAIMAI LENS · 生成 ' + fmtDate(new Date()), W - M, y + 15, {
      size: 10.5, weight: 600, color: C.faint, align: 'right'
    });
    drawText(ctx, '能力组为相对全服同谱平均的差值；手序（旧称「手」）= 单手/跨手/反手/换手/跳跃', M, y + 32, {
      size: 10, weight: 500, color: C.faint
    });
  }

  function renderFull(data, charts, ability, analysis, options) {
    if (!data || data.ok === false) return Promise.reject(new Error('没有可用的 B50 数据'));
    if (!ability || ability.ok === false) return Promise.reject(new Error('没有可用的能力数据'));
    if (!analysis || analysis.ok === false) return Promise.reject(new Error('没有可用的分析数据'));
    var matcher = null;
    if (root.MaimaiB50 && root.MaimaiB50.createMatcher && Array.isArray(charts) && charts.length) {
      matcher = root.MaimaiB50.createMatcher(charts);
    }
    var b35 = sortScores(data.b35).map(function (score) { return decorate(score, matcher); });
    var b15 = sortScores(data.b15).map(function (score) { return decorate(score, matcher); });
    var recs = uniqueRecommendations(ability);
    var recEntries = recs.map(function (rec) {
      return { coverId: String(rec.song_id), title: stripType(rec.title) };
    });
    var allEntries = b35.concat(b15, recEntries);
    var stats = readStats(b35, b15);
    var opts = options || {};
    var avatarUrl = opts.avatarUrl || '/api/avatar';

    return Promise.all([loadCovers(allEntries), loadImage(avatarUrl)]).then(function (loaded) {
      var images = loaded[0] || {};
      var avatarImage = loaded[1];
      var b35H = b35.length ? Math.ceil(b35.length / FULL_COLS) * (FULL_CARD_H + FULL_CARD_GAP) - FULL_CARD_GAP : 0;
      var b15H = b15.length ? Math.ceil(b15.length / FULL_COLS) * (FULL_CARD_H + FULL_CARD_GAP) - FULL_CARD_GAP : 0;
      var evalTop = FULL_HEADER_H + 18;
      var recTitleTop = evalTop + FULL_EVAL_H + 26;
      var recCardsTop = recTitleTop + 42;
      var recBottom = recs.length ? recCardsTop + REC_CARD_H : recCardsTop + 34;
      var detailTop = recBottom + 28;
      var detailSummaryTop = detailTop + 42 + DETAIL_CARD_H + 14;
      var detailBottom = detailSummaryTop + DETAIL_SUMMARY_H;
      var b50TitleTop = detailBottom + 30;
      var b35HeadingTop = b50TitleTop + 48;
      var b35Top = b35HeadingTop + SECTION_HEAD_H;
      var b15HeadingTop = b35Top + b35H + 30;
      var b15Top = b15HeadingTop + SECTION_HEAD_H;
      var b50Bottom = b15Top + b15H;
      var footerTop = b50Bottom + 30;
      var height = footerTop + FULL_FOOTER_H;

      var canvas = document.createElement('canvas');
      canvas.width = W;
      canvas.height = height;
      var ctx = canvas.getContext('2d');
      if (!ctx) throw new Error('当前浏览器不支持 Canvas');
      drawBackground(ctx, height);
      drawFullHeader(ctx, data, ability, avatarImage);
      drawFullEval(ctx, data, ability, stats, evalTop);
      drawRecSection(ctx, recs, images, recTitleTop, recCardsTop);
      drawDetailSection(ctx, data, ability, analysis, detailTop, stats);

      drawText(ctx, 'Best 50', M, b50TitleTop, { size: 24, weight: 800, color: '#2b2444' });
      drawText(ctx, 'B35 ' + fmtRating(data.rating_b35) + ' + B15 ' + fmtRating(data.rating_b15) +
        ' = ' + fmtRating(data.rating), M + 120, b50TitleTop + 7, {
        size: 13.5, weight: 600, color: C.muted
      });
      drawSectionHeading(ctx, 'B35', b35, C.pink, b35HeadingTop);
      drawFullGrid(ctx, b35, b35Top, images);
      drawSectionHeading(ctx, 'B15', b15, C.purple, b15HeadingTop);
      drawFullGrid(ctx, b15, b15Top, images);

      drawFullFooter(ctx, footerTop, data.meta);
      if (opts && opts.dataUrl) {
        try {
          return Promise.resolve(canvas.toDataURL('image/png'));
        } catch (err) {
          return Promise.reject(err);
        }
      }
      return new Promise(function (resolve, reject) {
        if (typeof canvas.toBlob === 'function') {
          canvas.toBlob(function (blob) {
            if (blob) resolve(blob);
            else reject(new Error('完整版画像导出失败'));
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

  root.MaimaiB50Poster = { render: render, renderFull: renderFull };
})(typeof globalThis !== 'undefined' ? globalThis : this);
