/* 舞萌链路 - multi-chain tree poster, rendered locally with Canvas 2D. */
(function (root) {
  'use strict';

  var FONT = '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif';
  var W_MIN = 1800;
  var M = 64;
  var TOPBAR_Y = 58;
  var TITLE_TOP = 112;
  var TITLE_SIZE = 42;
  var TITLE_LINE = 52;
  var TARGET_R = 88;
  var C = {
    text: '#2b2444',
    muted: '#6b637d',
    faint: '#948aa5',
    line: 'rgba(73, 60, 108, 0.14)',
    pink: '#df3b76',
    amber: '#d68120',
    blue: '#2f7fc6',
    white: '#ffffff',
    bgTop: '#fbf9ff',
    bgBottom: '#f2f8ff'
  };
  var BRANCH_COLORS = [
    { main: '#d33876', tint: '#ffe6f0' },
    { main: '#6d55c8', tint: '#eeeaff' },
    { main: '#2d7fc4', tint: '#e6f3ff' },
    { main: '#1c997a', tint: '#e3f8f1' },
    { main: '#c47a17', tint: '#fff3dc' },
    { main: '#ad4a98', tint: '#fbe7f7' },
    { main: '#4d7f2c', tint: '#e9f6dd' },
    { main: '#8d5c2a', tint: '#f7ebdd' }
  ];

  var measureCtx = null;

  function getMeasureCtx() {
    if (!measureCtx) {
      var canvas = document.createElement('canvas');
      measureCtx = canvas.getContext('2d');
    }
    return measureCtx;
  }

  function font(weight, size) {
    return weight + ' ' + size + 'px ' + FONT;
  }

  function clamp(value, low, high) {
    return Math.max(low, Math.min(high, value));
  }

  function hexToRgba(hex, alpha) {
    var value = String(hex || '').replace('#', '');
    if (value.length === 3) {
      value = value[0] + value[0] + value[1] + value[1] + value[2] + value[2];
    }
    if (value.length !== 6) return 'rgba(223, 59, 118, ' + alpha + ')';
    return 'rgba(' + parseInt(value.slice(0, 2), 16) + ', ' +
      parseInt(value.slice(2, 4), 16) + ', ' +
      parseInt(value.slice(4, 6), 16) + ', ' + alpha + ')';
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

  function measureLines(ctx, fontString, text, maxWidth, maxLines) {
    ctx.save();
    ctx.font = fontString;
    var lines = wrapLines(ctx, text, maxWidth, maxLines);
    ctx.restore();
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

  function drawLines(ctx, lines, x, y, lineHeight, options) {
    var opts = options || {};
    ctx.save();
    ctx.font = font(opts.weight || 600, opts.size || 12);
    ctx.fillStyle = opts.color || C.text;
    ctx.textAlign = opts.align || 'center';
    ctx.textBaseline = opts.baseline || 'top';
    lines.forEach(function (line, index) {
      ctx.fillText(line, x, y + index * lineHeight);
    });
    ctx.restore();
  }

  function initialOf(title) {
    var chars = Array.from(String(title || '').trim());
    for (var i = 0; i < chars.length; i++) {
      if (!/[\[\]（）()·\s]/.test(chars[i])) return chars[i];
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

  function levelText(chart) {
    var number = Number(chart && chart.level_num);
    var text = Number.isFinite(number) ? number.toFixed(1) : String((chart && chart.level) || '?');
    if (String((chart && chart.level) || '').indexOf('?') >= 0) text += '?';
    return text;
  }

  function timeRange(t0, t1) {
    var a = Number(t0);
    var b = Number(t1);
    if (!Number.isFinite(a) || !Number.isFinite(b)) return '';
    return Math.round(a) + '–' + Math.round(b) + 's';
  }

  function fmtSim(value) {
    var n = Number(value);
    return Number.isFinite(n) ? n.toFixed(3) : '—';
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

  function collectSongIds(target, chains) {
    var seen = {};
    var ids = [];
    function add(value) {
      if (value === null || value === undefined || value === '') return;
      var key = String(value);
      if (seen[key]) return;
      seen[key] = true;
      ids.push(key);
    }
    add(target && target.song_id);
    (chains || []).forEach(function (chain) {
      (chain.path || []).forEach(function (step) { add(step.song_id); });
    });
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

  function canvasToBlob(canvas) {
    return new Promise(function (resolve, reject) {
      if (typeof canvas.toBlob === 'function') {
        canvas.toBlob(function (blob) {
          if (blob) resolve(blob);
          else reject(new Error('图片导出失败'));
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

  function mergeTarget(target, chains) {
    var out = Object.assign({}, target || {});
    var fallback = null;
    (chains || []).some(function (chain) {
      var path = chain.path || [];
      for (var i = path.length - 1; i >= 0; i--) {
        if (path[i].is_target) {
          fallback = path[i];
          return true;
        }
      }
      return false;
    });
    if (fallback) {
      Object.keys(fallback).forEach(function (key) {
        if (out[key] === undefined || out[key] === null || out[key] === '') {
          out[key] = fallback[key];
        }
      });
    }
    return out;
  }

  function branchColor(index) {
    return BRANCH_COLORS[index % BRANCH_COLORS.length];
  }

  function computeLayout(ctx, target, chains) {
    var count = chains.length;
    var width = Math.max(W_MIN, 2 * M + count * 300);
    var laneWidth = (width - 2 * M) / count;
    var centers = [];
    for (var i = 0; i < count; i++) centers.push(M + laneWidth * (i + 0.5));

    var titleLines = measureLines(ctx, font(800, TITLE_SIZE), target.title || '训练树', width - 320, 2);
    var afterTitle = TITLE_TOP + titleLines.length * TITLE_LINE;

    var badgeLabels = [
      String(target.difficulty_name || '谱面'),
      levelText(target),
      '目标'
    ];
    ctx.save();
    ctx.font = font(700, 14);
    var badgeWidths = badgeLabels.map(function (label) {
      return Math.ceil(ctx.measureText(label).width) + 28;
    });
    ctx.restore();
    var badgeGap = 10;
    var badgeTotal = badgeWidths.reduce(function (sum, widthValue) { return sum + widthValue; }, 0) +
      badgeGap * (badgeLabels.length - 1);
    var badgeStart = (width - badgeTotal) / 2;
    var badges = badgeLabels.map(function (label, index) {
      var x = badgeStart;
      for (var j = 0; j < index; j++) x += badgeWidths[j] + badgeGap;
      return { label: label, x: x, width: badgeWidths[index], target: index === 2 };
    });
    var badgeTop = afterTitle + 6;
    var badgeHeight = 30;
    var badgeBottom = badgeTop + badgeHeight;
    var rootY = badgeBottom + 36 + TARGET_R;
    var rootBottom = rootY + TARGET_R;
    var trunkY = rootBottom + 40;
    var labelTop = trunkY + 30;
    var labelWidth = laneWidth - 20;
    var labelFont = font(700, 15);
    var labelHeightBase = 12 + 14 + 4 + 20 + 12;
    var branches = chains.map(function (chain, index) {
      var color = branchColor(index);
      var labelLines = measureLines(ctx, labelFont, chain.label || '配置', labelWidth - 28, 2);
      var rep = chain.representative || {};
      var smallText = '配置 ' + (index + 1) +
        (rep.t0 !== undefined && rep.t1 !== undefined ? ' · ' + timeRange(rep.t0, rep.t1) : '');
      return {
        chain: chain,
        color: color,
        labelLines: labelLines,
        smallText: smallText,
        labelHeight: labelHeightBase + (labelLines.length - 1) * 20,
        nodes: [],
        bottom: 0
      };
    });
    var maxLabelHeight = branches.reduce(function (maxHeight, branch) {
      return Math.max(maxHeight, branch.labelHeight);
    }, 0);
    var nodeStartTop = labelTop + maxLabelHeight + 32;

    var candidatesByChain = chains.map(function (chain) {
      return (chain.path || []).filter(function (step) { return !step.is_target; }).reverse();
    });
    var allLevels = [];
    candidatesByChain.forEach(function (steps) {
      steps.forEach(function (step) {
        var level = Number(step.level_num);
        if (Number.isFinite(level)) allLevels.push(level);
      });
    });
    var minLevel = allLevels.length ? Math.min.apply(null, allLevels) : null;
    var targetLevel = Number(target.level_num);
    var maxLevel = Number.isFinite(targetLevel) ? targetLevel : (allLevels.length ? Math.max.apply(null, allLevels) : 1);

    branches.forEach(function (branch, index) {
      var nodes = candidatesByChain[index];
      var y = nodeStartTop;
      branch.nodes = nodes.map(function (step) {
        var similarity = clamp(Number(step.similarity) || 0, 0, 1);
        var level = Number(step.level_num);
        var progress = 0.5;
        if (Number.isFinite(level) && minLevel !== null && maxLevel > minLevel) {
          progress = clamp((level - minLevel) / (maxLevel - minLevel), 0, 1);
        }
        var importance = clamp(similarity * (0.55 + 0.45 * progress), 0, 1);
        var radius = 18 + 28 * Math.pow(importance, 1.35);
        var titleSize = 12.3 + 2.7 * importance;
        var titleWeight = importance >= 0.80 ? 700 : 600;
        var titleLineHeight = Math.round(titleSize * 1.32);
        var maxTitleWidth = laneWidth - 38;
        var titleLines = measureLines(ctx, font(titleWeight, titleSize), step.title || '', maxTitleWidth, 2);
        var subText = (step.difficulty_name || '—') + ' ' + levelText(step) + ' · ' + fmtSim(step.similarity);
        var node = {
          step: step,
          importance: importance,
          radius: radius,
          titleSize: titleSize,
          titleWeight: titleWeight,
          titleLines: titleLines,
          titleLineHeight: titleLineHeight,
          subText: subText,
          circleTop: y,
          centerY: y + radius
        };
        node.titleTop = node.centerY + radius + 10;
        node.subTop = node.titleTop + titleLines.length * titleLineHeight + 4;
        node.blockBottom = node.subTop + 14;
        y = node.blockBottom + 26;
        return node;
      });
      branch.bottom = branch.nodes.length ? branch.nodes[branch.nodes.length - 1].blockBottom :
        labelTop + maxLabelHeight;
    });

    var footerTop = branches.reduce(function (maxBottom, branch) {
      return Math.max(maxBottom, branch.bottom);
    }, 0) + 58;
    var height = footerTop + 118;
    return {
      width: width,
      height: height,
      laneWidth: laneWidth,
      centers: centers,
      titleLines: titleLines,
      titleLineHeight: TITLE_LINE,
      titleTop: TITLE_TOP,
      badges: badges,
      badgeTop: badgeTop,
      badgeHeight: badgeHeight,
      rootX: width / 2,
      rootY: rootY,
      rootRadius: TARGET_R,
      rootBottom: rootBottom,
      trunkY: trunkY,
      labelTop: labelTop,
      labelWidth: labelWidth,
      labelHeight: maxLabelHeight,
      nodeStartTop: nodeStartTop,
      branches: branches,
      footerTop: footerTop
    };
  }

  function drawBackground(ctx, layout) {
    var gradient = ctx.createLinearGradient(0, 0, 0, layout.height);
    gradient.addColorStop(0, C.bgTop);
    gradient.addColorStop(1, C.bgBottom);
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, layout.width, layout.height);

    function blob(cx, cy, radius, color) {
      var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, radius);
      g.addColorStop(0, color);
      g.addColorStop(1, color.replace(/[\d.]+\)$/, '0)'));
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, layout.width, layout.height);
    }
    blob(layout.width * 0.12, 0, layout.width * 0.55, 'rgba(255, 190, 219, 0.44)');
    blob(layout.width * 0.90, layout.height * 0.08, layout.width * 0.52, 'rgba(184, 219, 255, 0.42)');
    blob(layout.width * 0.55, layout.height, layout.width * 0.7, 'rgba(255, 230, 190, 0.30)');
  }

  function drawTopBar(ctx, layout, target) {
    ctx.save();
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    ctx.font = font(800, 22);
    var first = '舞萌';
    var second = '链路';
    ctx.fillStyle = C.text;
    ctx.fillText(first, M, TOPBAR_Y);
    var firstWidth = ctx.measureText(first).width;
    ctx.fillStyle = C.pink;
    ctx.fillText(second, M + firstWidth, TOPBAR_Y);
    var secondWidth = ctx.measureText(second).width;
    ctx.font = font(600, 11);
    ctx.fillStyle = C.faint;
    ctx.fillText('MAIMAI LENS', M + firstWidth + secondWidth + 14, TOPBAR_Y + 2);
    ctx.textAlign = 'right';
    ctx.fillText('多链训练树 · MULTI-CHAIN TRAINING TREE', layout.width - M, TOPBAR_Y - 1);
    ctx.fillText((target.chart_id ? 'CHART ' + target.chart_id + ' · ' : '') +
      layout.branches.length + ' CONFIGS', layout.width - M, TOPBAR_Y + 16);
    ctx.restore();

    ctx.strokeStyle = C.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(M, 88);
    ctx.lineTo(layout.width - M, 88);
    ctx.stroke();
  }

  function drawCoverCircle(ctx, image, x, y, radius, title, color, ringGradient) {
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.closePath();
    ctx.clip();
    if (image && image.width > 0 && image.height > 0) {
      var side = Math.min(image.width, image.height);
      var sx = (image.width - side) / 2;
      var sy = (image.height - side) / 2;
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(image, sx, sy, side, side, x - radius, y - radius, radius * 2, radius * 2);
    } else {
      var hue = hashHue(String(title || ''));
      var fallback = ctx.createLinearGradient(x - radius, y - radius, x + radius, y + radius);
      fallback.addColorStop(0, color.tint);
      fallback.addColorStop(1, 'hsl(' + hue + ', 68%, 72%)');
      ctx.fillStyle = fallback;
      ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
      ctx.fillStyle = 'rgba(255, 255, 255, 0.94)';
      ctx.font = font(800, Math.round(radius * 0.72));
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(initialOf(title), x, y + 2);
    }
    ctx.restore();
    ctx.save();
    ctx.lineWidth = Math.max(2, radius * 0.035);
    if (ringGradient) {
      ctx.strokeStyle = ringGradient;
    } else {
      ctx.strokeStyle = hexToRgba(color.main, 0.52);
    }
    ctx.beginPath();
    ctx.arc(x, y, radius + 3, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }

  function drawBadge(ctx, badge, y, height, target) {
    var fill = target ? 'rgba(255, 232, 241, 0.92)' : 'rgba(255, 255, 255, 0.84)';
    var border = target ? 'rgba(223, 59, 118, 0.30)' : 'rgba(73, 60, 108, 0.14)';
    fillRoundRect(ctx, badge.x, y, badge.width, height, 15, fill, border);
    drawText(ctx, badge.label, badge.x + badge.width / 2, y + height / 2 - 1, {
      size: 14,
      weight: 700,
      color: target ? C.pink : C.text,
      align: 'center',
      baseline: 'middle'
    });
  }

  function drawTarget(ctx, layout, target, images) {
    drawLines(ctx, layout.titleLines, layout.width / 2, layout.titleTop, layout.titleLineHeight, {
      size: TITLE_SIZE,
      weight: 800,
      color: C.text,
      align: 'center'
    });
    layout.badges.forEach(function (badge) {
      drawBadge(ctx, badge, layout.badgeTop, layout.badgeHeight, badge.target);
    });

    // Soft halo behind the target node.
    var halo = ctx.createRadialGradient(layout.rootX, layout.rootY, layout.rootRadius * 0.6,
      layout.rootX, layout.rootY, layout.rootRadius * 1.55);
    halo.addColorStop(0, 'rgba(223, 59, 118, 0.11)');
    halo.addColorStop(1, 'rgba(223, 59, 118, 0)');
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(layout.rootX, layout.rootY, layout.rootRadius * 1.55, 0, Math.PI * 2);
    ctx.fill();

    var ring = ctx.createLinearGradient(layout.rootX - TARGET_R, layout.rootY - TARGET_R,
      layout.rootX + TARGET_R, layout.rootY + TARGET_R);
    ring.addColorStop(0, C.pink);
    ring.addColorStop(1, '#ef9b35');
    drawCoverCircle(ctx, images[String(target.song_id)], layout.rootX, layout.rootY,
      layout.rootRadius, target.title, { main: C.pink, tint: '#ffdbe9' }, ring);
  }

  function drawTreeEdges(ctx, layout) {
    ctx.save();
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.strokeStyle = 'rgba(98, 84, 135, 0.25)';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(layout.rootX, layout.rootBottom + 4);
    ctx.lineTo(layout.rootX, layout.trunkY);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(layout.centers[0], layout.trunkY);
    ctx.lineTo(layout.centers[layout.centers.length - 1], layout.trunkY);
    ctx.stroke();

    layout.branches.forEach(function (branch, index) {
      var color = branch.color.main;
      var centerX = layout.centers[index];
      ctx.strokeStyle = hexToRgba(color, 0.38);
      ctx.lineWidth = 2.3;
      ctx.beginPath();
      ctx.moveTo(centerX, layout.trunkY);
      ctx.lineTo(centerX, layout.labelTop);
      ctx.stroke();

      if (!branch.nodes.length) return;
      var first = branch.nodes[0];
      ctx.beginPath();
      ctx.moveTo(centerX, layout.labelTop + layout.labelHeight);
      ctx.lineTo(centerX, first.circleTop);
      ctx.stroke();
      for (var i = 1; i < branch.nodes.length; i++) {
        var previous = branch.nodes[i - 1];
        var node = branch.nodes[i];
        ctx.beginPath();
        ctx.moveTo(centerX, previous.blockBottom);
        ctx.lineTo(centerX, node.circleTop);
        ctx.stroke();
      }
    });
    ctx.restore();
  }

  function drawBranchLabels(ctx, layout) {
    layout.branches.forEach(function (branch, index) {
      var x = layout.centers[index] - layout.labelWidth / 2;
      var y = layout.labelTop;
      var color = branch.color;
      fillRoundRect(ctx, x, y, layout.labelWidth, layout.labelHeight, 16,
        'rgba(255, 255, 255, 0.88)', hexToRgba(color.main, 0.28));
      ctx.save();
      ctx.beginPath();
      roundRectPath(ctx, x, y, layout.labelWidth, layout.labelHeight, 16);
      ctx.clip();
      ctx.fillStyle = hexToRgba(color.main, 0.10);
      ctx.fillRect(x, y, layout.labelWidth, 4);
      ctx.restore();
      drawText(ctx, branch.smallText, layout.centers[index], y + 10, {
        size: 11,
        weight: 700,
        color: color.main,
        align: 'center'
      });
      drawLines(ctx, branch.labelLines, layout.centers[index], y + 29, 20, {
        size: 15,
        weight: 700,
        color: C.text,
        align: 'center'
      });
    });
  }

  function drawBranch(ctx, branch, layout, images) {
    var index = layout.branches.indexOf(branch);
    branch.centerX = layout.centers[index];
    branch.nodes.forEach(function (node) {
      var step = node.step;
      drawCoverCircle(ctx, images[String(step.song_id)], branch.centerX, node.centerY,
        node.radius, step.title, branch.color, null);
      drawLines(ctx, node.titleLines, branch.centerX, node.titleTop, node.titleLineHeight, {
        size: node.titleSize,
        weight: node.titleWeight,
        color: C.text,
        align: 'center'
      });
      drawText(ctx, node.subText, branch.centerX, node.subTop, {
        size: 11,
        weight: 600,
        color: C.muted,
        align: 'center'
      });
    });
  }

  function drawFooter(ctx, layout) {
    var y = layout.footerTop;
    ctx.save();
    ctx.strokeStyle = C.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(M, y);
    ctx.lineTo(layout.width - M, y);
    ctx.stroke();
    ctx.restore();
    drawText(ctx, '练习方向：从下往上 → 目标', M, y + 20, {
      size: 13,
      weight: 650,
      color: C.muted
    });
    drawText(ctx, '节点越大 = 越靠近目标 / 局部配置相似度越高', layout.width / 2, y + 20, {
      size: 13,
      weight: 650,
      color: C.muted,
      align: 'center'
    });
    var date = new Date();
    var dateText = date.getFullYear() + '-' +
      String(date.getMonth() + 1).padStart(2, '0') + '-' +
      String(date.getDate()).padStart(2, '0');
    drawText(ctx, '生成于 ' + dateText, layout.width - M, y + 20, {
      size: 13,
      weight: 600,
      color: C.faint,
      align: 'right'
    });
    drawText(ctx, '数据：本地 features + 分段索引 · 谱面与音乐版权归 SEGA 所有 · 仅供个人学习',
      M, y + 52, {
        size: 11.5,
        weight: 500,
        color: C.faint
      });
    drawText(ctx, '舞萌链路 · MAIMAI LENS', layout.width - M, y + 52, {
      size: 11.5,
      weight: 600,
      color: C.faint,
      align: 'right'
    });
  }

  function render(targetInput, data) {
    if (!data || !Array.isArray(data.chains) || !data.chains.length) {
      return Promise.reject(new Error('没有可用的多链数据'));
    }
    var target = mergeTarget(targetInput, data.chains);
    if (!target || !target.title) {
      return Promise.reject(new Error('缺少目标谱信息'));
    }
    var chains = data.chains;
    var ids = collectSongIds(target, chains);
    return loadCovers(ids).then(function (images) {
      var ctx = getMeasureCtx();
      if (!ctx) throw new Error('当前浏览器不支持 Canvas');
      var layout = computeLayout(ctx, target, chains);
      var canvas = document.createElement('canvas');
      canvas.width = layout.width;
      canvas.height = layout.height;
      var draw = canvas.getContext('2d');
      if (!draw) throw new Error('当前浏览器不支持 Canvas');
      drawBackground(draw, layout);
      drawTopBar(draw, layout, target);
      drawTarget(draw, layout, target, images);
      drawTreeEdges(draw, layout);
      drawBranchLabels(draw, layout);
      layout.branches.forEach(function (branch, index) {
        branch.centerX = layout.centers[index];
        drawBranch(draw, branch, layout, images);
      });
      drawFooter(draw, layout);
      return canvasToBlob(canvas);
    });
  }

  root.MaimaiChainTree = { render: render };
})(typeof globalThis !== 'undefined' ? globalThis : this);
