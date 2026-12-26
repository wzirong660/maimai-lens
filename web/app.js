/* 舞萌链路 - UI + routing.  Pure static, no framework, no CDN. */
(function () {
  'use strict';

  var appEl = document.getElementById('app');
  var badgeEl = document.getElementById('offlineBadge');
  var toastEl = document.getElementById('toast');

  var engine = null;
  var charts = [];
  var aliases = {};
  var b50Lib = window.MaimaiB50 || null;
  var b50Matcher = null;
  var b50RequestSeq = 0;
  var analysisRequestSeq = 0;
  var breakdownRequestSeq = 0;
  var focusRequestSeq = 0;
  var abilityRequestSeq = 0;
  var abilityData = null;
  var ABILITY_GROUP_WORD = { '手': '手序' };
  var ABILITY_TERMS = [
    { key: '交互', label: '交互', desc: '连续左右交替点按。常见：单交互、双交互、交互带双押、顺/逆时针交互。' },
    { key: '楼梯', label: '楼梯', desc: '键位一路向上、向下或折返。比如上楼梯、下楼梯、折返楼梯、换手。' },
    { key: '双押', label: '双押', desc: '同一拍按两个或更多键。比如单双押、双押带滑、纵连。' },
    { key: '滑键', label: '滑键', desc: '要按住或划动的滑条。比如短滑、长滑、折线、画圈、双向、蛇形、扫。' },
    { key: '触摸', label: '触摸', desc: '在触摸屏上点按。比如触摸单点、触摸双点、触摸+滑。' },
    { key: '节奏', label: '节奏', desc: '节奏有变化。比如变速、24 分、32 分、16 分连打、Swing、BPM 突变。' },
    { key: '耐力', label: '耐力', desc: '谱子长、密度高，或要长时间按住。比如峰值密度、持续时间、长条耐力。' },
    { key: '手', label: '手序', old: '手', desc: '手怎么安排：单手、跨手、反手、换手、跳跃等。页面显示「手序」；旧名「手」，分数和统计都没变。' }
  ];
  var ABILITY_TERMS_NOTE = '这些是玩家向解释，不是官方定义。分数是「你的达成率 − 同谱面全服平均」，按这个难点在谱里的强度加权；只改叫法，数值和排序不变。';
  var ANALYSIS_TERMS = [
    { key: 'quadrants', label: '成绩分类', desc: '按达成率和游玩次数（PC）把谱面分成四类。参考线是同一谱面的全服平均达成率：达成低、PC 高 = 真卡点；达成低、PC 低 = 没练；达成高、PC 低 = 强项；达成高、PC 高 = 已掌握。' },
    { key: 'quadrant_true', label: '真卡点', desc: '打得多，但达成率还低于同谱面全服平均。' },
    { key: 'quadrant_nopractice', label: '没练', desc: '达成率低于同谱面全服平均，游玩次数也少：还没练熟。' },
    { key: 'quadrant_strong', label: '强项', desc: '达成率高于同谱面全服平均，却没打几次：少练就高。' },
    { key: 'quadrant_mastered', label: '已掌握', desc: '达成率高于同谱面全服平均，玩得也多：已经稳了。' },
    { key: 'lower_practice', label: '下位练习', desc: '比目标低约 0.5–1.5 定数、难点相近的国服谱面。按当前练法优先挑，不保证涨分。', note: '只推国服谱面；不会把 100.5% 以上的成绩当练习，也不写回 B50。' },
    { key: 'weak', label: '弱项标签', desc: '在这类难点上，你的达成率低于同谱面全服平均。默认只看定数达到所选下限的谱面；能力页看全部成绩。' },
    { key: 'strong', label: '强项标签', desc: '在这类难点上，你的达成率高于同谱面全服平均。' },
    { key: 'tag_table', label: '强弱项、平均和权重怎么算', desc: '看的是你的达成率和同谱面全服平均的差：负值偏低，正值偏高，不是原始最低分或最高分。平均是当前范围内按强度加权的平均达成率。权重表示这个难点在谱里有多强、多常见（标签强度 × 样本权重），不是游玩次数；少于 5 首的标签不参与排序。', note: '强弱项的范围可以在上面切：默认和成绩分类一样（定数达到下限），也可以切到全成绩；切换不会改成绩分类。能力页统一看全成绩。' },
    { key: 'avg', label: '平均（avg）', desc: '当前范围内，带这个难点的谱面按强度加权的平均达成率；不是简单平均。' },
    { key: 'weight', label: '权重（weight）', desc: '难点强度 × 样本权重，表示这个难点有多明显、多常见，不是游玩次数。' },
    { key: 'sample', label: '样本数', desc: '参与这个难点统计的谱面首数；少于 5 首不参与排序。' },
    { key: 'pc', label: 'PC', desc: '游玩次数，用来表示投入；不是 Rating，也不是这次分析的分数。' },
    { key: 'level_min', label: '只看定数', desc: '成绩分类只统计定数达到这个值的谱面；全成绩总数不会因此变少。' },
    { key: 'tag_scope', label: '强弱项范围', desc: '强弱项统计哪些谱面。默认和成绩分类一样（定数达到下限），也可以切到全成绩；切换只影响强弱项，不影响成绩分类。' }
  ];
  var ANALYSIS_TERMS_NOTE = '这些是玩家向说明，不是官方定义；成绩分类、强弱项和明细都按现在的算法计算，数值不变。';

  var abilityHelpState = { popover: null, button: null, term: null, pinned: false, timer: null };
  var abilityTermsOverlay = null;
  var abilityTermsPreviousFocus = null;
  var accessPromise = null;
  var chartIdIndex = new Map();
  var songDiffIndex = new Map();
  var renderedRoute = null;
  var chartsScrollY = 0;
  var searchTimer = null;
  var toastTimer = null;
  var audioPreview = null;

  var PAGE_SIZE = 80;
  var DIFF_NAMES = ['Basic', 'Advanced', 'Expert', 'Master', 'Re:MASTER', '宴'];
  var DIFF_CLASS = {
    'Basic': 'basic',
    'Advanced': 'advanced',
    'Expert': 'expert',
    'Master': 'master',
    'Re:MASTER': 'remaster',
    '宴': 'utage'
  };
  var REGION_ORDER = ['cn', 'jp', 'intl', 'us'];
  var REGION_LABELS = { cn: '国服', jp: '日服', intl: '国际服', us: '美服' };
  var REGION_MODE_LABELS = { cn: '国服', jp: '日服', intl: '国际服', us: '美服', all: '全部' };
  var REGION_FILTER_MODES = ['cn', 'jp', 'all'];

  var chartsReturnHash = '#/charts';
  var state = {
    region: 'cn',
    stamina: 'standard',
    lockMinLevel: false,
    charts: { query: '', difficulty: '', page: 0, bpmMin: '', bpmMax: '', artist: '', charter: '', version: '', category: '', levelMin: '', levelMax: '' },
    chartsAdvancedOpen: false,
    pathSettings: { steps: 10, minLevel: 0, minGap: 0.45, maxGap: 1.10 },
    pathSimpleSettings: { steps: 10, minLevel: 0, minGap: 0.45, maxGap: 1.10 },
    analysis: { level: '14', scope: 'filtered' },
    ability: { floor: '' },
    scores: { view: 'all', query: '', difficulty: '', rank: '', combo: '', sync: '', sort: 'rating', levelMin: '', levelMax: '', page: 1, table: { query: '', difficulty: '', levelMin: '', levelMax: '', combo: '', sync: '', rank: '', page: 1 } },
    guess: null
  };


  var CHAIN_DEFAULT_SETTINGS = { steps: 10, minLevel: 0, minGap: 0.45, maxGap: 1.10 };
  var CHAIN_DEFAULT_SETTINGS_API = { steps: 10, min_level: 0, min_gap: 0.45, max_gap: 1.10 };

  function chainSettingsToApi(settings) {
    return {
      steps: Number(settings.steps),
      min_level: Number(settings.minLevel),
      min_gap: Number(settings.minGap),
      max_gap: Number(settings.maxGap)
    };
  }

  function chainSettingsFromApi(api) {
    return {
      steps: Number(api.steps),
      minLevel: Number(api.min_level),
      minGap: Number(api.min_gap),
      maxGap: Number(api.max_gap)
    };
  }

  function chainRecommendedApi() {
    return {
      steps: CHAIN_DEFAULT_SETTINGS_API.steps,
      min_level: CHAIN_DEFAULT_SETTINGS_API.min_level,
      min_gap: CHAIN_DEFAULT_SETTINGS_API.min_gap,
      max_gap: CHAIN_DEFAULT_SETTINGS_API.max_gap
    };
  }

  function chainSuggestionApi(settings) {
    var api = chainSettingsToApi(settings);
    return {
      steps: api.steps,
      min_level: api.min_level,
      min_gap: Math.round(Math.min(api.min_gap, 0.45) * 100) / 100,
      max_gap: Math.round(Math.max(api.max_gap, 1.10) * 100) / 100
    };
  }

  function chainFeedbackHtml(data, options) {
    options = options || {};
    var requested = data && data.requested ? data.requested : {};
    var requestedSteps = Number(requested.steps || 0);
    var actualSteps = options.actualSteps !== undefined
      ? Number(options.actualSteps)
      : Number(data && data.actual && data.actual.steps || 0);
    var relaxed = data && Array.isArray(data.relaxed) ? data.relaxed : [];
    var fallback = !!(data && data.fallback);
    var shortfall = requestedSteps > 0 && actualSteps > 0 && actualSteps < requestedSteps;
    if (!shortfall && !relaxed.length && !fallback) return '';
    var reason = String((data && data.reason) || '').trim();
    if (options.simple) {
      reason = reason.replace(/相邻步长/g, '每首之间的难度跨度')
        .replace(/整谱单链/g, '整首练法')
        .replace(/多链/g, '分段练法')
        .replace(/能力带/g, '推荐难度范围');
    }
    if (!reason) {
      reason = shortfall
        ? '条件太严，只能排到 ' + actualSteps + ' 首（含目标）。'
        : '已自动调整条件。';
    }
    var actions = [];
    if (shortfall) {
      actions.push('<button type="button" class="ghost-btn compact" data-chain-action="relax">一键放宽到建议设置重试</button>');
      actions.push('<button type="button" class="ghost-btn compact" data-chain-action="accept">就按 ' + actualSteps + ' 首练</button>');
    }
    if (shortfall && data && data.manual_lower_floor !== null && data.manual_lower_floor !== undefined) {
      actions.push('<button type="button" class="ghost-btn compact" data-chain-action="lower-floor" ' +
        'data-chain-min-level="' + esc(data.manual_lower_floor) + '">降低起点到 ' +
        fmtFixed(data.manual_lower_floor, 1) + ' 重试</button>');
    }
    actions.push('<button type="button" class="ghost-btn compact" data-chain-action="restore">恢复推荐设置</button>');
    if (data && data.region_limited && data.region && data.region !== 'all') {
      REGION_FILTER_MODES.forEach(function (code) {
        if (code === data.region) return;
        actions.push('<button type="button" class="ghost-btn compact region-switch-inline" ' +
          'data-region-action="' + code + '">切到' + esc(REGION_MODE_LABELS[code]) + '</button>');
      });
    }
    return '<div class="chain-feedback ' + ((shortfall || fallback) ? 'is-warn' : 'is-info') + '">' +
      '<p>' + esc(reason) + '</p>' +
      '<div class="chain-feedback-actions">' + actions.join('') + '</div>' +
    '</div>';
  }

  function simpleLengthControlHtml(settings, actualSteps) {
    var steps = Number(settings.steps) || 0;
    var actual = Number(actualSteps) || steps;
    var label = actual < steps
      ? '目标 ' + esc(steps) + ' 首 · 当前最多 ' + esc(actual) + ' 首（含目标）'
      : '共 ' + esc(steps) + ' 首（含目标）';
    return '<div class="simple-length-controls" aria-label="练习首数控制">' +
      '<span class="simple-length-label" id="simpleTargetCount">' + label + '</span>' +
      '<button type="button" class="mini-action" data-chain-action="shorter"' +
        (steps <= 2 ? ' disabled' : '') + '>短一点</button>' +
      '<button type="button" class="mini-action" data-chain-action="longer"' +
        (steps >= 14 ? ' disabled' : '') + '>长一点</button>' +
      '<button type="button" class="mini-action" data-chain-action="restore">恢复推荐设置</button>' +
    '</div>';
  }

  function esc(value) {
    return String(value === null || value === undefined ? '' : value).replace(
      /[&<>"']/g,
      function (ch) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
      }
    );
  }

  function regionMode() {
    return state.region || 'cn';
  }
  var STAMINA_MODES = [
    { code: 'light', label: '轻' },
    { code: 'standard', label: '标准' },
    { code: 'heavy', label: '重' }
  ];

  function staminaMode() {
    return state.stamina || 'standard';
  }

  function staminaSwitchHtml() {
    var mode = staminaMode();
    return '<span class="region-switch stamina-switch" role="group" aria-label="今天体力">' +
      STAMINA_MODES.map(function (item) {
        return '<button type="button" class="region-switch-btn' +
          (item.code === mode ? ' is-active' : '') + '" data-stamina-action="' + item.code + '" ' +
          'aria-pressed="' + (item.code === mode ? 'true' : 'false') + '">' +
          esc(item.label) + '</button>';
      }).join('') +
    '</span>';
  }

  function staminaLabel(code) {
    for (var i = 0; i < STAMINA_MODES.length; i++) {
      if (STAMINA_MODES[i].code === code) return STAMINA_MODES[i].label;
    }
    return '标准';
  }

  function regionLabels(regions) {
    var out = [];
    REGION_ORDER.forEach(function (key) {
      if (Array.isArray(regions) && regions.indexOf(key) >= 0) out.push(REGION_LABELS[key]);
    });
    return out;
  }

  function regionChipsHtml(regions, extraClass) {
    var labels = regionLabels(regions).map(function (label) {
      var key = 'unknown';
      REGION_ORDER.forEach(function (code) {
        if (REGION_LABELS[code] === label) key = code;
      });
      return { key: key, label: label };
    });
    if (!labels.length) labels = [{ key: 'unknown', label: '未收录/旧谱' }];
    return '<span class="region-chips' + (extraClass ? ' ' + extraClass : '') + '">' +
      labels.map(function (item) {
        return '<span class="region-chip region-' + item.key + '">' + esc(item.label) + '</span>';
      }).join('') +
    '</span>';
  }

  function regionChartAvailable(chart, mode) {
    mode = mode || regionMode();
    if (mode === 'all') return true;
    var regions = chart && Array.isArray(chart.regions) ? chart.regions : [];
    return regions.indexOf(mode) >= 0;
  }

  function regionFilteredCharts(mode) {
    mode = mode || regionMode();
    if (mode === 'all') return charts.slice();
    return charts.filter(function (chart) { return regionChartAvailable(chart, mode); });
  }

  function regionUnavailableReason(chart, mode) {
    mode = mode || regionMode();
    var labels = regionLabels(chart && chart.regions);
    if (!labels.length) return '这首歌没有区域记录（未收录/旧谱）';
    if (labels.indexOf(REGION_MODE_LABELS[mode]) >= 0) return '';
    if (mode === 'cn' && labels.indexOf('日服') >= 0) return '这首歌国服没有（日服可用）';
    return '这首歌' + (REGION_MODE_LABELS[mode] || mode) + '没有（' + labels.join('、') + '可用）';
  }

  function regionSwitchHtml(mode) {
    mode = mode || regionMode();
    return '<span class="region-switch" role="group" aria-label="区域">' +
      REGION_FILTER_MODES.map(function (code) {
        return '<button type="button" class="region-switch-btn' +
          (code === mode ? ' is-active' : '') + '" data-region-action="' + code + '" ' +
          'aria-pressed="' + (code === mode ? 'true' : 'false') + '">' +
          esc(REGION_MODE_LABELS[code]) + '</button>';
      }).join('') +
    '</span>';
  }

  function regionWarningHtml(chart, mode) {
    mode = mode || regionMode();
    if (regionChartAvailable(chart, mode)) return '';
    var reason = regionUnavailableReason(chart, mode);
    return '<div class="region-warning" role="status">' +
      '<p><b>当前区域：' + esc(REGION_MODE_LABELS[mode]) + '。</b>' + esc(reason) + '。</p>' +
      '<div class="region-warning-actions"><span class="region-switch-label">切换区域：</span>' +
        regionSwitchHtml(mode) + '</div>' +
    '</div>';
  }

  function regionSelectHtml(mode) {
    mode = mode || regionMode();
    return REGION_FILTER_MODES.map(function (code) {
      return '<option value="' + code + '"' + (code === mode ? ' selected' : '') + '>' +
        esc(REGION_MODE_LABELS[code]) + (code === 'cn' ? '（默认）' : '') + '</option>';
    }).join('');
  }

  function mdEscape(value) {
    return String(value).replace(/\|/g, '\\|');
  }

  function isFiniteNumber(value) {
    return typeof value === 'number' && Number.isFinite(value);
  }

  function fmtFixed(value, digits) {
    if (!isFiniteNumber(Number(value))) return '—';
    return Number(value).toFixed(digits);
  }

  function fmtBpm(value) {
    var n = Number(value);
    if (!Number.isFinite(n)) return '—';
    return Number.isInteger(n) ? String(n) : n.toFixed(1);
  }

  function fmtDuration(value) {
    var n = Number(value);
    if (!Number.isFinite(n)) return '—';
    var total = Math.max(0, Math.round(n));
    var minutes = Math.floor(total / 60);
    var seconds = total % 60;
    return minutes + ':' + (seconds < 10 ? '0' : '') + seconds;
  }

  function levelText(chart) {
    var n = Number(chart.level_num);
    var text = Number.isFinite(n) ? n.toFixed(1) : String(chart.level || '?');
    if (String(chart.level || '').indexOf('?') >= 0) text += '?';
    return text;
  }

  function signedFixed(value, digits) {
    var n = Number(value);
    if (!Number.isFinite(n)) return '—';
    var text = n.toFixed(digits);
    return n >= 0 ? '+' + text : text;
  }

  function diffClass(name) {
    return DIFF_CLASS[name] || 'other';
  }

  function badgeHtml(chart) {
    return '<span class="badge diff-' + diffClass(chart.difficulty_name) + '">' +
      esc(chart.difficulty_name) + '</span>';
  }

  function coverInitial(title) {
    var text = String(title === null || title === undefined ? '' : title).trim();
    if (!text) return '♪';
    var chars = Array.from(text);
    return chars[0] || '♪';
  }

  function coverHue(seed) {
    var text = String(seed === null || seed === undefined ? '' : seed);
    var hash = 0;
    for (var i = 0; i < text.length; i++) {
      hash = ((hash << 5) - hash + text.charCodeAt(i)) | 0;
    }
    return Math.abs(hash) % 360;
  }

  // Prefer the local cover; the generic pages then try two external sources
  // before the CSS/initial placeholder.  Chain pages pass localOnly so a
  // missing local file becomes an immediate placeholder instead of a network
  // dependency while generating or viewing a chain.
  function coverHtml(songId, title, sizeClass, localOnly) {
    var id = songId === null || songId === undefined ? '' : String(songId);
    var hue = coverHue(id || title);
    var initial = esc(coverInitial(title));
    if (!id) {
      return '<span class="cover ' + sizeClass + '" style="--cover-hue:' + hue + '" aria-hidden="true">' +
        '<span class="cover-fallback">' + initial + '</span>' +
      '</span>';
    }
    var encoded = encodeURIComponent(id);
    var local = 'covers/' + encoded + '.webp';
    var primary = local;
    var fallback = 'https://www.diving-fish.com/covers/' + encoded + '.png';
    var fallback2 = 'https://assets.lxns.net/maimai/jacket/' + encoded + '.png';
    var remoteFallback = localOnly ? '' :
      'data-cover-fallback="' + esc(fallback) + '" data-cover-fallback2="' + esc(fallback2) + '" ';
    return '<span class="cover ' + sizeClass + '" style="--cover-hue:' + hue + '" aria-hidden="true">' +
      '<span class="cover-fallback">' + initial + '</span>' +
      '<img class="cover-img" src="' + esc(primary) + '" ' +
        remoteFallback +
        'alt="" loading="lazy" decoding="async" ' +
        'referrerpolicy="no-referrer" onerror="window.__maimaiCoverError(this)">' +
    '</span>';
  }

  window.__maimaiCoverError = function (img) {
    if (!img) return;
    var fallback = img.getAttribute('data-cover-fallback');
    if (fallback) {
      img.removeAttribute('data-cover-fallback');
      img.style.visibility = 'hidden';
      img.onload = function () {
        img.style.visibility = '';
        img.onload = null;
      };
      img.src = fallback;
      return;
    }
    var fallback2 = img.getAttribute('data-cover-fallback2');
    if (fallback2) {
      img.removeAttribute('data-cover-fallback2');
      img.style.visibility = 'hidden';
      img.onload = function () {
        img.style.visibility = '';
        img.onload = null;
      };
      img.src = fallback2;
      return;
    }
    if (img.closest) {
      var wrapper = img.closest('.cover');
      if (wrapper) wrapper.classList.add('cover-failed');
    }
    img.style.display = 'none';
    img.removeAttribute('onerror');
    img.onload = null;
  };

  function setTitle(prefix) {
    document.title = prefix ? prefix + ' · 舞萌链路' : '舞萌链路';
  }

  function readApiJson(response) {
    return response.text().then(function (text) {
      if (!text) return null;
      try {
        return JSON.parse(text);
      } catch (err) {
        return null;
      }
    });
  }

  function fmtRating(value) {
    var n = Number(value);
    return Number.isFinite(n) ? String(Math.round(n)) : '—';
  }

  function fmtDateTime(value) {
    if (!value) return '—';
    var date = new Date(value);
    if (isNaN(date.getTime())) return String(value);
    function pad(n) { return n < 10 ? '0' + n : String(n); }
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate()) +
      ' ' + pad(date.getHours()) + ':' + pad(date.getMinutes());
  }

  function dataMetaText(meta) {
    if (!meta) return '';
    var parts = [];
    if (meta.pc_stale) {
      parts.push('达成率 / B50 自动更新于 ' + fmtDateTime(meta.last_updated_at));
      if (meta.full_scan_at) {
        parts.push('PC / FC / FS 来自 ' + fmtDateTime(meta.full_scan_at) + ' 的扫码同步');
      }
      if (meta.pc_unknown) {
        parts.push('还有 ' + meta.pc_unknown + ' 首新成绩的 PC 还没同步');
      }
    } else if (meta.last_updated_at) {
      parts.push('扫码同步于 ' + fmtDateTime(meta.last_updated_at));
    }
    if (meta.auto_refresh_available === false) {
      parts.push('自动更新暂不可用');
    } else if (meta.auto_refresh_last_error) {
      parts.push('自动更新失效，请重新启用');
    } else if (meta.auto_refresh_enabled === true) {
      parts.push('自动更新已启用');
    } else if (meta.auto_refresh_enabled === false) {
      parts.push('自动更新暂未启用');
    }
    return parts.join(' · ');
  }

  function autoRefreshFallbackHtml(meta) {
    if (!meta || meta.auto_refresh_available === false) return '';
    if (meta.auto_refresh_last_error) {
      return '<p class="b50-notice error">自动更新失效了。请到 B50 页点「重新启用自动更新」，用一张新码重试；已有成绩和 B50 不会丢。</p>';
    }
    if (meta.auto_refresh_enabled !== true) {
      return '<p class="b50-notice">自动更新还没开启。到 B50 页点「启用自动更新」，再扫一张新码；' +
        '之后更新达成率和 B50 就不用再扫码了。</p>';
    }
    return '';
  }

  function bindingAutoRefreshToast(meta, rebind) {
    var prefix = rebind ? '扫码同步完成' : '绑定成功';
    var later = '正在后台安全退出登录，完成前别重复绑定';
    if (!meta) return prefix + '；' + later + '。';
    if (meta.auto_refresh_available === false) {
      return prefix + '；自动更新暂不可用；' + later + '。';
    }
    if (meta.auto_refresh_last_error) {
      return prefix + '；自动更新失效，请到 B50 页重新启用；' + later + '。';
    }
    if (meta.auto_refresh_enabled === true) {
      return prefix + '；自动更新已开启；' + later + '。';
    }
    return prefix + '；自动更新还没开启，可在 B50 页用一张新码开启；' + later + '。';
  }

  function dashValue(value) {
    return value === null || value === undefined || value === '' ? '—' : String(value);
  }

  function fetchJsonApi(url) {
    return fetch(url, {
      cache: 'no-store',
      headers: { 'Accept': 'application/json' }
    }).then(function (response) {
      return readApiJson(response).then(function (data) {
        return { response: response, data: data };
      });
    });
  }

  function setAccessGate(bound) {
    document.body.classList.toggle('access-gated', !bound);
  }

  function checkAccess() {
    if (accessPromise) return accessPromise;
    accessPromise = fetchJsonApi('/api/me').then(function (result) {
      var data = result.data;
      if (result.response.ok && data && data.ok === true && data.user) {
        setAccessGate(true);
        return result;
      }
      if (result.response.status === 404) {
        setAccessGate(false);
      }
      return result;
    }).catch(function () {
      accessPromise = null;
      return null;
    });
    return accessPromise;
  }

  function markAccessBound() {
    accessPromise = null;
    setAccessGate(true);
  }

  function localServiceCardHtml() {
    return '<div class="service-need-card">' +
      '<p class="eyebrow">LOCAL SERVICE</p>' +
      '<h2>需要启动本机服务</h2>' +
      '<p class="muted">这个功能要读取你的成绩，必须连接本机服务；只打开静态网页（比如 GitHub Pages）用不了。</p>' +
      '<p class="muted">自己部署的话，确认服务在运行，再刷新页面：</p>' +
      '<pre class="b50-command">python3 web/api_server.py 8765</pre>' +
    '</div>';
  }

  function buildChartLookups() {
    chartIdIndex = new Map();
    songDiffIndex = new Map();
    for (var i = 0; i < charts.length; i++) {
      var chart = charts[i];
      var id = String(chart.chart_id);
      if (!chartIdIndex.has(id)) chartIdIndex.set(id, chart);
      var diffKey = b50Lib ? b50Lib.normalizeDifficulty(chart.difficulty_name) :
        String(chart.difficulty_name).toUpperCase();
      var songKey = String(chart.song_id) + '|' + diffKey;
      if (!songDiffIndex.has(songKey)) songDiffIndex.set(songKey, chart);
    }
  }

  function chartFromApiRef(ref) {
    if (!ref) return null;
    if (ref.chart_id !== null && ref.chart_id !== undefined && ref.chart_id !== '') {
      var byId = chartIdIndex.get(String(ref.chart_id));
      if (byId) return byId;
    }
    var difficulty = ref.difficulty_name !== undefined ? ref.difficulty_name : ref.difficulty;
    if (ref.song_id !== null && ref.song_id !== undefined && difficulty !== undefined) {
      var diffKey = b50Lib ? b50Lib.normalizeDifficulty(difficulty) :
        String(difficulty).toUpperCase();
      var bySong = songDiffIndex.get(String(ref.song_id) + '|' + diffKey);
      if (bySong) return bySong;
    }
    return null;
  }

  function chartFromRowElement(row) {
    if (!row) return null;
    return chartFromApiRef({
      chart_id: row.getAttribute('data-chart-id'),
      song_id: row.getAttribute('data-song-id'),
      difficulty: row.getAttribute('data-difficulty')
    });
  }

  function difficultyBadgeHtml(rawDifficulty) {
    var name = b50Lib ? b50Lib.difficultyName(rawDifficulty) : String(rawDifficulty || '—');
    return '<span class="badge diff-' + diffClass(name) + '">' + esc(name) + '</span>';
  }

  function showToast(message) {
    toastEl.textContent = message;
    toastEl.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      toastEl.classList.remove('show');
    }, 2200);
  }

  function parseRoute() {
    var raw = location.hash.replace(/^#\/?/, '');
    if (!raw) return { name: 'home' };
    var queryAt = raw.indexOf('?');
    var queryString = queryAt >= 0 ? raw.slice(queryAt + 1) : '';
    if (queryAt >= 0) raw = raw.slice(0, queryAt);
    var parts = raw.split('/');
    if (parts[0] === 'charts') return { name: 'charts', query: queryString };
    if (parts[0] === 'b50') return { name: 'b50' };
    if (parts[0] === 'scores') return { name: 'scores' };
    if (parts[0] === 'review') return { name: 'review' };
    if (parts[0] === 'analysis') return { name: 'analysis' };
    if (parts[0] === 'ability') return { name: 'ability' };
    if (parts[0] === 'arcades') return { name: 'arcades', query: queryString };
    if ((parts[0] === 'chart' || parts[0] === 'path') && /^\d+$/.test(parts[1] || '')) {
      return { name: parts[0], index: Number(parts[1]) };
    }
    return { name: 'home' };
  }

  function chartLink(index) {
    return '#/chart/' + index;
  }

  var CHART_ADVANCED_FIELD_IDS = {
    bpmMin: 'chartBpmMin', bpmMax: 'chartBpmMax', artist: 'chartArtist',
    charter: 'chartCharter', version: 'chartVersion', category: 'chartCategory',
    levelMin: 'chartLevelMin', levelMax: 'chartLevelMax'
  };

  function chartAdvancedChipList() {
    var c = state.charts;
    var chips = [];
    function push(key, label) {
      chips.push({ key: key, label: label });
    }
    var bpmMin = String(c.bpmMin || '').trim();
    var bpmMax = String(c.bpmMax || '').trim();
    var artist = String(c.artist || '').trim();
    var charter = String(c.charter || '').trim();
    var version = String(c.version || '').trim();
    var category = String(c.category || '').trim();
    var levelMin = String(c.levelMin || '').trim();
    var levelMax = String(c.levelMax || '').trim();
    if (bpmMin !== '') push('bpmMin', 'BPM ≥ ' + bpmMin);
    if (bpmMax !== '') push('bpmMax', 'BPM ≤ ' + bpmMax);
    if (artist !== '') push('artist', '曲师：' + artist);
    if (charter !== '') push('charter', '谱师：' + charter);
    if (version !== '') push('version', '版本：' + version);
    if (category !== '') push('category', '类别：' + category);
    if (levelMin !== '') push('levelMin', '定数 ≥ ' + levelMin);
    if (levelMax !== '') push('levelMax', '定数 ≤ ' + levelMax);
    return chips;
  }

  function renderChartsAdvancedMeta() {
    var chips = chartAdvancedChipList();
    var count = chips.length;
    var countEl = document.getElementById('chartsAdvancedCount');
    if (countEl) countEl.textContent = '已选 ' + count + ' 项';
    var active = document.getElementById('chartsAdvancedActive');
    if (active) active.hidden = !count;
    var chipsEl = document.getElementById('chartsAdvancedChips');
    if (chipsEl) {
      chipsEl.innerHTML = chips.map(function (chip) {
        return '<button type="button" class="charts-advanced-chip" data-chart-advanced-remove="' +
          esc(chip.key) + '" aria-label="移除 ' + esc(chip.label) + '">' + esc(chip.label) +
          '<span aria-hidden="true">×</span></button>';
      }).join('');
    }
    var clear = document.getElementById('chartsAdvancedClear');
    if (clear) clear.hidden = !count;
  }

  function closeChartsAdvancedPanel(options) {
    var panel = document.getElementById('chartsAdvancedPanel');
    var toggle = document.getElementById('chartsAdvancedToggle');
    if (!panel || panel.hidden) return false;
    panel.hidden = true;
    state.chartsAdvancedOpen = false;
    if (toggle) {
      toggle.setAttribute('aria-expanded', 'false');
      if (options && options.focus) toggle.focus();
    }
    return true;
  }

  function closePathAdvancedOptions(options) {
    var details = document.getElementById('pathAdvancedOptions');
    var toggle = document.getElementById('pathAdvancedToggle');
    if (!details || !details.open) {
      if (toggle) toggle.setAttribute('aria-expanded', 'false');
      return false;
    }
    details.open = false;
    if (toggle) {
      toggle.setAttribute('aria-expanded', 'false');
      if (options && options.focus) toggle.focus();
    }
    return true;
  }

  function applyChartsQuery(queryString) {
    var params = new URLSearchParams(queryString || '');
    var region = params.get('region');
    state.region = REGION_FILTER_MODES.indexOf(region) >= 0 ? region : 'cn';
    state.charts.query = params.get('q') || '';
    state.charts.difficulty = params.get('difficulty') || '';
    state.charts.bpmMin = params.get('bpm_min') || '';
    state.charts.bpmMax = params.get('bpm_max') || '';
    state.charts.artist = params.get('artist') || '';
    state.charts.charter = params.get('charter') || '';
    state.charts.version = params.get('version') || '';
    state.charts.category = params.get('category') || '';
    state.charts.levelMin = params.get('level_min') || '';
    state.charts.levelMax = params.get('level_max') || '';
    var page = parseInt(params.get('page') || '1', 10);
    state.charts.page = Number.isFinite(page) && page > 1 ? page - 1 : 0;
  }

  function chartsUrlParams() {
    var params = new URLSearchParams();
    if (state.charts.query.trim()) params.set('q', state.charts.query.trim());
    if (state.charts.difficulty) params.set('difficulty', state.charts.difficulty);
    if (state.charts.bpmMin !== '') params.set('bpm_min', state.charts.bpmMin);
    if (state.charts.bpmMax !== '') params.set('bpm_max', state.charts.bpmMax);
    if (state.charts.artist.trim()) params.set('artist', state.charts.artist.trim());
    if (state.charts.charter.trim()) params.set('charter', state.charts.charter.trim());
    if (state.charts.version) params.set('version', state.charts.version);
    if (state.charts.category) params.set('category', state.charts.category);
    if (state.charts.levelMin !== '') params.set('level_min', state.charts.levelMin);
    if (state.charts.levelMax !== '') params.set('level_max', state.charts.levelMax);
    if (state.charts.page > 0) params.set('page', String(state.charts.page + 1));
    if (state.region && state.region !== 'cn') params.set('region', state.region);
    return params;
  }

  function syncChartsUrl() {
    var params = chartsUrlParams();
    var target = '#/charts' + (params.toString() ? '?' + params.toString() : '');
    chartsReturnHash = target;
    if (location.hash.indexOf('#/charts') === 0 && location.hash !== target) {
      history.replaceState(null, '', target);
    }
  }

  function chartsBackHref() {
    return chartsReturnHash || '#/charts';
  }


  // ---------------------------------------------------------------- home

  function filteredCharts() {
    var q = state.charts.query.trim().toLowerCase();
    var diff = state.charts.difficulty;
    var out = [];
    for (var i = 0; i < charts.length; i++) {
      var c = charts[i];
      if (!regionChartAvailable(c, regionMode())) continue;
      if (diff && c.difficulty_name !== diff) continue;
      if (q) {
        var als = aliases[String(c.song_id)] || [];
        var hay = (String(c.title) + '\n' + String(c.song_id) + '\n' + String(c.chart_id) + '\n' + als.join('\n')).toLowerCase();
        if (hay.indexOf(q) < 0) continue;
      }
      out.push(c);
    }
    return out;
  }

  function chartCardHtml(chart, statsMissing) {
    return '<a class="chart-card" href="' + chartLink(chart.index) + '">' +
      coverHtml(chart.song_id, chart.title, 'cover-list') +
      '<span class="card-main">' +
        '<span class="card-title">' + esc(chart.title) + '</span>' +
        '<span class="card-sub">' +
          regionChipsHtml(chart.regions, 'region-chips-inline') +
          '物量 ' + esc(chart.total_notes) +
          ' · 曲 ID ' + esc(chart.song_id) +
          (aliases[String(chart.song_id)] ? ' · 别名 ' + esc(aliases[String(chart.song_id)].slice(0,3).join('、')) : '') + '</span>' +
        '<span class="card-meta">曲师 ' + esc(chart.artist || '未收录') +
          ' · 谱师 ' + esc(chart.charter || '未收录') +
          ' · 版本 ' + esc(chart.version || '未收录') +
          ' · BPM ' + esc(chart.bpm_max || chart.bpm || '未收录') + (statsMissing ? ' · 暂无全服平均' : '') + '</span>' +
      '</span>' +
      '<span class="card-side">' +
        badgeHtml(chart) +
        '<span class="card-level">' + esc(levelText(chart)) + '</span>' +
      '</span>' +
    '</a>';
  }

  var chartsSearchSeq = 0;

  function chartFacetValues(field) {
    var seen = {};
    var out = [];
    for (var i = 0; i < charts.length; i++) {
      var value = String(charts[i][field] || '').trim();
      if (!value || seen[value]) continue;
      seen[value] = true;
      out.push(value);
    }
    out.sort(function (a, b) { return a.localeCompare(b, 'zh-国服'); });
    return out;
  }

  function facetOptionsHtml(field, current) {
    var values = chartFacetValues(field);
    if (current && values.indexOf(current) < 0) values.unshift(current);
    return '<option value="">全部</option>' + values.map(function (value) {
      return '<option value="' + esc(value) + '"' + (value === current ? ' selected' : '') + '>' +
        esc(value) + '</option>';
    }).join('');
  }

  function chartsApiUrl() {
    var params = chartsUrlParams();
    params.set('page_size', '80');
    return '/api/charts?' + params.toString();
  }

  function missingChartCardHtml(item) {
    var levels = (item.level_labels || []).join(' / ');
    return '<div class="chart-card chart-card-missing">' +
      coverHtml(String(item.song_id || ''), item.title, 'cover-list') +
      '<span class="card-main">' +
        '<span class="card-title">' + esc(item.title) + '</span>' +
        '<span class="card-sub">曲师 ' + esc(item.artist || '未收录') +
          (levels ? ' · 国服曲库等级 ' + esc(levels) : '') + '</span>' +
        '<span class="card-meta">谱面资料未收录：定数、BPM、物量、谱师未知，只能按标题、曲师、版本和类别搜。</span>' +
      '</span>' +
      '<span class="card-side"><span class="badge badge-missing">未收录</span>' +
        '<span class="card-level">无定数</span></span>' +
    '</div>';
  }

  function chartResultCardHtml(item) {
    if (!item) return '';
    if (item.kind === 'missing') return missingChartCardHtml(item);
    var chart = chartFromApiRef({ chart_id: item.chart_id });
    if (chart) return chartCardHtml(chart, item.stats_missing);
    return missingChartCardHtml(item);
  }

  function updateChartsList() {
    var seq = ++chartsSearchSeq;
    var countEl = document.getElementById('resultCount');
    var listEl = document.getElementById('chartList');
    var pagerEl = document.getElementById('pager');
    var hintEl = document.getElementById('searchModeHint');
    if (hintEl) hintEl.textContent = '按条件筛选 · 查不到的资料会标注';
    if (countEl) countEl.textContent = '正在搜索…';
    if (listEl) listEl.innerHTML = '<div class="loading-inline"><span class="spinner"></span>正在找符合条件的谱面…</div>';
    fetchJsonApi(chartsApiUrl()).then(function (result) {
      if (seq !== chartsSearchSeq || !pageAlive(listEl)) return;
      var data = result.data;
      if (!result.response.ok || !data || data.ok !== true) {
        updateChartsListLocal(data && data.error);
        return;
      }
      var total = Number(data.total) || 0;
      var pages = Math.max(1, Number(data.pages) || 1);
      state.charts.page = Math.max(0, (Number(data.page) || 1) - 1);
      if (countEl) {
        if (!total) countEl.textContent = '没有符合条件的谱面';
        else {
          var detail = data.missing ? '（' + fmtInt(data.charts) + ' 谱面 + ' + fmtInt(data.missing) + ' 未收录曲目）' : '';
          countEl.textContent = '共 ' + fmtInt(total) + ' 条' + detail + ' · 第 ' +
            (state.charts.page + 1) + ' / ' + pages + ' 页';
        }
      }
      if (listEl) {
        listEl.innerHTML = data.items.length
          ? data.items.map(chartResultCardHtml).join('')
          : '<div class="empty-state"><div class="empty-icon">空</div><p>换个关键词或筛选条件；也可以切到日服/全部区域再试。</p></div>';
      }
      if (pagerEl) {
        if (total <= 80) {
          pagerEl.innerHTML = '';
          pagerEl.hidden = true;
        } else {
          pagerEl.hidden = false;
          pagerEl.innerHTML =
            '<button type="button" class="pager-btn" data-page="prev"' +
              (state.charts.page === 0 ? ' disabled' : '') + '>← 上一页</button>' +
            '<span class="pager-status">' + (state.charts.page + 1) + ' / ' + pages + '</span>' +
            '<button type="button" class="pager-btn" data-page="next"' +
              (state.charts.page >= pages - 1 ? ' disabled' : '') + '>下一页 →</button>';
        }
      }
    }).catch(function () {
      if (seq !== chartsSearchSeq) return;
      updateChartsListLocal('连不上搜索服务');
    });
  }

  function updateChartsListLocal(why) {
    var filtered = filteredCharts();
    var total = filtered.length;
    var pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (state.charts.page >= pages) state.charts.page = pages - 1;
    if (state.charts.page < 0) state.charts.page = 0;
    var page = state.charts.page;
    var start = page * PAGE_SIZE;
    var slice = filtered.slice(start, start + PAGE_SIZE);
    var countEl = document.getElementById('resultCount');
    var listEl = document.getElementById('chartList');
    var pagerEl = document.getElementById('pager');
    var hintEl = document.getElementById('searchModeHint');
    if (hintEl) hintEl.textContent = '本机备用筛选：只按标题、难度和区域' + (why ? '（' + why + '）' : '');
    if (countEl) {
      if (!total) countEl.textContent = '没有符合条件的谱面';
      else countEl.textContent = '共 ' + total + ' 张谱面 · 第 ' + (page + 1) + ' / ' + pages + ' 页';
    }
    if (listEl) {
      listEl.innerHTML = slice.length
        ? slice.map(function (chart) { return chartCardHtml(chart, false); }).join('')
        : '<div class="empty-state"><div class="empty-icon">空</div><p>换个关键词或难度；也可以切到日服/全部区域再试。</p></div>';
    }
    if (pagerEl) {
      if (total <= PAGE_SIZE) {
        pagerEl.innerHTML = '';
        pagerEl.hidden = true;
      } else {
        pagerEl.hidden = false;
        pagerEl.innerHTML =
          '<button type="button" class="pager-btn" data-page="prev"' +
            (page === 0 ? ' disabled' : '') + '>← 上一页</button>' +
          '<span class="pager-status">' + (page + 1) + ' / ' + pages + '</span>' +
          '<button type="button" class="pager-btn" data-page="next"' +
            (page >= pages - 1 ? ' disabled' : '') + '>下一页 →</button>';
      }
    }
  }

  function renderHome() {
    setTitle('');
    appEl.innerHTML =
      '<section class="home-page" id="homePage">' +
        '<header class="hero">' +
          '<p class="eyebrow">MAIMAI LENS</p>' +
          '<h1>找到下一首<span>该练的谱</span></h1>' +
          '<p class="hero-sub">先绑定 B50，再看哪里能涨分、下一首该练什么。</p>' +
        '</header>' +
        '<div class="home-actions">' +
          '<a class="primary-btn" id="homePrimary" href="#/b50">查我的 B50 →</a>' +
        '</div>' +
        '<p class="home-privacy">不用注册 · 成绩只存在这个浏览器里 · 换设备要重新绑定</p>' +
      '</section>';

    var page = document.getElementById('homePage');
    checkAccess().then(function (result) {
      if (!result || !pageAlive(page)) return;
      var data = result.data;
      if (result.response.ok && data && data.ok === true && data.user) {
        var primary = page.querySelector('#homePrimary');
        if (primary) {
          primary.href = '#/ability';
          primary.textContent = '查看我的能力 →';
        }
        var heroSub = page.querySelector('.hero-sub');
        if (heroSub) {
          heroSub.textContent = '已绑定 · ' + (data.user.name || '玩家') + ' · Rating ' +
            fmtRating(data.user.rating) + '。点下面按钮，看你的能力、吃分推荐和练习顺序。';
        }
      }
    }).catch(function () {});
  }


  // ------------------------------------------------ entertainment / helpers

  function dayKey() {
    var d = new Date();
    function pad(n) { return String(n).padStart(2, '0'); }
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  }

  function hashText(text) {
    var h = 2166136261;
    var s = String(text || '');
    for (var i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return Math.abs(h);
  }

  var FORTUNES = [
    { name: '大吉', tone: '适合冲分', line: '手感在线，先热身再挑一首目标曲。' },
    { name: '中吉', tone: '适合稳练', line: '把舒适带练顺，比硬冲高段更划算。' },
    { name: '小吉', tone: '适合补弱项', line: '挑两首弱项难点，慢一点也能涨。' },
    { name: '吉', tone: '适合轻练', line: '今天不必贪多，把节奏和准度找回来。' },
    { name: '平', tone: '适合休息', line: '听歌、看谱面也可以，明天再上强度。' }
  ];

  function fortuneFor(seed) {
    var h = hashText(dayKey() + '|' + (seed || 'guest'));
    var item = FORTUNES[h % FORTUNES.length];
    var colors = ['粉', '蓝', '绿', '紫', '橙'];
    return {
      name: item.name,
      tone: item.tone,
      line: item.line,
      lucky: colors[Math.floor(h / 7) % colors.length],
      note: '仅供娱乐，不代表官方或真实概率。'
    };
  }

  function fortuneCardHtml(seed, name) {
    var f = fortuneFor(seed);
    return '<div class="fortune-card" title="今日签 · 仅供娱乐">' +
      '<span class="fortune-mark">' + esc(f.name) + '</span>' +
      '<span class="fortune-copy"><strong>' + esc(name || '今日签') + ' · ' + esc(f.tone) + '</strong>' +
        '<span>' + esc(f.line) + ' · 幸运色 ' + esc(f.lucky) + '</span><br>' +
        '<small>今日签 · ' + esc(f.note) + '</small></span>' +
    '</div>';
  }

  function uniqueTitles(pool) {
    var seen = {};
    var out = [];
    (pool || []).forEach(function (chart) {
      var key = String(chart.title || '');
      if (!key || seen[key]) return;
      seen[key] = true;
      out.push(chart);
    });
    return out;
  }

  function shuffleList(list) {
    var out = list.slice();
    for (var i = out.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var tmp = out[i]; out[i] = out[j]; out[j] = tmp;
    }
    return out;
  }

  function guessNormalize(text) {
    return String(text || '').toLowerCase().replace(/[\s\u3000·・:：()（）\[\]【】'"“”‘’!！?？.,，、-]/g, '');
  }

  function guessPickChart() {
    var pool = regionFilteredCharts();
    if (!pool.length) return null;
    var current = state.guess && state.guess.target ? String(state.guess.target.chart_id) : '';
    var candidates = pool.filter(function (chart) { return String(chart.chart_id) !== current; });
    if (!candidates.length) candidates = pool;
    return candidates[Math.floor(Math.random() * candidates.length)];
  }

  function newGuess(mode) {
    var target = guessPickChart();
    if (!target) {
      state.guess = null;
      return false;
    }
    var titlePool = uniqueTitles(regionFilteredCharts()).filter(function (chart) {
      return chart.title !== target.title;
    });
    var wrong = shuffleList(titlePool).slice(0, 3);
    var options = shuffleList([target.title].concat(wrong.map(function (c) { return c.title; })));
    var chars = Array.from(String(target.title || ''));
    var visible = {};
    var candidates = [];
    chars.forEach(function (ch, idx) {
      if (/\s/.test(ch)) visible[idx] = true;
      else candidates.push(idx);
    });
    var initial = Math.max(1, Math.floor(candidates.length * 0.28));
    shuffleList(candidates).slice(0, initial).forEach(function (idx) { visible[idx] = true; });
    state.guess = {
      mode: mode || 'choice', target: target, options: options, wrongOptions: {},
      visible: visible, revealed: initial, answered: false, feedback: '', feedbackKind: ''
    };
    return true;
  }

  function guessClueText(chart) {
    var tags = (chart.top_fine_tags || []).slice(0, 3).join('、') || '无具体难点';
    return '难度 ' + chart.difficulty_name + ' · 定数 ' + fmtFixed(chart.level_num, 1) +
      ' · BPM ' + fmtBpm(chart.bpm_max) + ' · 主要难点：' + tags;
  }

  function guessMask(chart) {
    var chars = Array.from(String(chart.title || ''));
    return chars.map(function (ch, idx) {
      if (/\s/.test(ch)) return ' ';
      if (idx !== undefined && state.guess && state.guess.visible[idx]) return ch;
      return '＿';
    }).join('');
  }

  function guessReveal() {
    if (!state.guess || state.guess.answered) return;
    var chars = Array.from(String(state.guess.target.title || ''));
    var hidden = [];
    chars.forEach(function (ch, idx) {
      if (!/\s/.test(ch) && !state.guess.visible[idx]) hidden.push(idx);
    });
    if (!hidden.length) {
      state.guess.feedback = '已经全部开出，可以直接输入完整曲名。';
      state.guess.feedbackKind = 'bad';
      return;
    }
    state.guess.visible[hidden[Math.floor(Math.random() * hidden.length)]] = true;
    state.guess.revealed += 1;
    state.guess.feedback = '又开出一个字。';
    state.guess.feedbackKind = '';
  }

  function guessBodyHtml() {
    var g = state.guess;
    if (!g) return '<div class="arcade-empty"><strong>曲库没有可猜的曲目</strong><p>切换区域或稍后再试。</p></div>';
    var header = '<div class="guess-panel-head"><div><h2>猜歌 / 开字母</h2>' +
      '<p class="muted" style="margin:2px 0 0;font-size:11px">无音频，按谱面线索玩；不计入 B50。</p></div>' +
      '<div class="guess-tabs"><button type="button" class="ghost-btn compact' + (g.mode === 'choice' ? ' active' : '') + '" data-guess-mode="choice">猜歌</button>' +
      '<button type="button" class="ghost-btn compact' + (g.mode === 'letters' ? ' active' : '') + '" data-guess-mode="letters">开字母</button>' +
      '<button type="button" class="ghost-btn compact" data-guess-close>收起</button></div></div>';
    var feedback = g.feedback ? '<p class="guess-feedback ' + esc(g.feedbackKind || '') + '">' + esc(g.feedback) + '</p>' : '<p class="guess-feedback"></p>';
    var next = g.answered ? '<button type="button" class="primary-btn compact" data-guess-next>下一局</button>' : '';
    if (g.mode === 'choice') {
      var options = g.options.map(function (title, idx) {
        var cls = 'guess-option';
        if (g.answered && title === g.target.title) cls += ' correct';
        if (g.wrongOptions[idx]) cls += ' wrong';
        return '<button type="button" class="' + cls + '" data-guess-option="' + idx + '"' +
          (g.answered ? ' disabled' : '') + '>' + esc(title) + '</button>';
      }).join('');
      return header + '<div class="guess-clues"><b>线索：</b>' + esc(guessClueText(g.target)) + '</div>' +
        '<div class="guess-options">' + options + '</div>' + feedback + next;
    }
    return header + '<div class="guess-clues"><b>线索：</b>' + esc(guessClueText(g.target)) + '</div>' +
      '<div class="guess-mask" aria-label="被遮住的曲名">' + esc(guessMask(g.target)) + '</div>' +
      '<form class="guess-input-row" id="guessForm"><input id="guessInput" type="text" autocomplete="off" placeholder="输入完整曲名"' +
        (g.answered ? ' disabled' : '') + '><button type="submit" class="primary-btn compact"' + (g.answered ? ' disabled' : '') + '>猜</button>' +
        '<button type="button" class="ghost-btn compact" data-guess-reveal' + (g.answered ? ' disabled' : '') + '>再开一个字</button></form>' +
      feedback + (g.answered ? '<p class="guess-feedback ok">答案：' + esc(g.target.title) + '</p>' : '') + next;
  }

  function renderGuessPanel() {
    var panel = document.getElementById('guessPanel');
    if (!panel) return;
    panel.innerHTML = guessBodyHtml();
  }

  function openGuessPanel() {
    var panel = document.getElementById('guessPanel');
    if (!panel) return;
    if (!state.guess) newGuess('choice');
    panel.hidden = false;
    renderGuessPanel();
    var btn = document.getElementById('guessOpen');
    if (btn) btn.textContent = '收起小游戏';
  }

  function closeGuessPanel() {
    var panel = document.getElementById('guessPanel');
    if (panel) panel.hidden = true;
    var btn = document.getElementById('guessOpen');
    if (btn) btn.textContent = '猜歌 / 开字母';
  }

  function bindGuessEvents() {
    var open = document.getElementById('guessOpen');
    var panel = document.getElementById('guessPanel');
    if (!open || !panel) return;
    open.addEventListener('click', function () {
      if (panel.hidden) openGuessPanel(); else closeGuessPanel();
    });
    panel.addEventListener('click', function (event) {
      var modeBtn = event.target.closest ? event.target.closest('[data-guess-mode]') : null;
      if (modeBtn) {
        var mode = modeBtn.getAttribute('data-guess-mode');
        if (state.guess && state.guess.mode === mode) return;
        newGuess(mode);
        renderGuessPanel();
        return;
      }
      if (event.target.closest && event.target.closest('[data-guess-close]')) {
        closeGuessPanel();
        return;
      }
      if (event.target.closest && event.target.closest('[data-guess-next]')) {
        newGuess(state.guess ? state.guess.mode : 'choice');
        renderGuessPanel();
        return;
      }
      if (event.target.closest && event.target.closest('[data-guess-reveal]')) {
        guessReveal();
        renderGuessPanel();
        return;
      }
      var option = event.target.closest ? event.target.closest('[data-guess-option]') : null;
      if (option && state.guess && !state.guess.answered) {
        var idx = Number(option.getAttribute('data-guess-option'));
        if (state.guess.options[idx] === state.guess.target.title) {
          state.guess.answered = true;
          state.guess.feedback = '答对了！';
          state.guess.feedbackKind = 'ok';
        } else {
          state.guess.wrongOptions[idx] = true;
          state.guess.feedback = '不是这首，再看一眼线索。';
          state.guess.feedbackKind = 'bad';
        }
        renderGuessPanel();
      }
    });
    panel.addEventListener('submit', function (event) {
      if (event.target && event.target.id === 'guessForm') {
        event.preventDefault();
        var input = document.getElementById('guessInput');
        if (!state.guess || !input || state.guess.answered) return;
        if (guessNormalize(input.value) === guessNormalize(state.guess.target.title)) {
          state.guess.answered = true;
          state.guess.feedback = '答对了！';
          state.guess.feedbackKind = 'ok';
        } else {
          state.guess.feedback = '还不对，继续开字或修改答案。';
          state.guess.feedbackKind = 'bad';
        }
        renderGuessPanel();
      }
    });
  }

  function fetchRecommendation() {
    return fetchJsonApi('/api/recommend').then(function (result) {
      var data = result.data;
      if (!result.response.ok || !data || data.ok !== true) {
        throw new Error((data && data.error) || '随机推分暂时不可用');
      }
      if (data.empty || !data.recommendation) {
        throw new Error(data.message || '当前没有同时满足强项 + 吃分的推荐');
      }
      return data;
    });
  }

  function recommendationIndex(rec) {
    if (rec && rec.index !== null && rec.index !== undefined) return rec.index;
    var chart = chartFromApiRef(rec || {});
    return chart ? chart.index : null;
  }

  function openRecommendationModal(data, kind) {
    var rec = data.recommendation;
    var existing = document.querySelector('.recommend-overlay');
    if (existing) existing.remove();
    var previousFocus = document.activeElement;
    var badge = rec.mode === 'unplayed' ? '没打过 · 预估' :
      (rec.mode === 'b50' ? '已在 B50' : '还没进 B50');
    var why = String(rec.reason || '')      .replace(/按当前 B50 表现 \+ 强项匹配预估/g, '按你现在的 B50 水平和强项估算')
      .replace(/当前在 B50 外/g, '现在还没进 B50')
      .replace(/当前在 B50/g, '现在就在 B50')
      .replace(/首次游玩，非已知成绩/g, '还没打过，只是预估')
      .replace(/高于 (\S+) 末位 /g, '比 $1 进榜线 ')
      .replace(/，可进 B50/g, '，能进 B50');
    var strong = (rec.strong_hits || []).map(function (item) { return item.tag; }).join('、') || '—';
    var groups = (rec.group_hits || []).map(function (item) {
      return abilityGroupLabel(item.group) + '（' + (Number(item.residual) > 0 ? '+' : '') + Number(item.residual).toFixed(2) + '）';
    }).join('、');
    var weak = (rec.weak_hits || []).map(function (item) { return item.tag; }).join('、');
    var index = recommendationIndex(rec);
    var goLabel = kind === 'detail' ? '查看谱面' : '开始练法';
    var overlay = document.createElement('div');
    overlay.className = 'recommend-overlay';
    overlay.innerHTML =
      '<div class="recommend-modal" role="dialog" aria-modal="true" aria-labelledby="recommendTitle">' +
        '<div class="recommend-head">' +
          '<div><p class="eyebrow">RANDOM PUSH</p><h2 id="recommendTitle">随机推分</h2>' +
            '<p class="recommend-sub">从全部国服谱面里挑一首现在最能涨分的</p></div>' +
          '<button type="button" class="ghost-btn compact" data-rec-close>关闭</button>' +
        '</div>' +
        '<div class="recommend-body">' +
          '<div class="recommend-badges">' +
            '<span class="recommend-badge">' + esc(badge) + '</span>' +
            '<span class="recommend-badge subtle">' + esc(rec.bucket_label || 'B50') +
              ' 进榜线 ' + esc(rec.floor) + '</span>' +
            (rec.estimated ? '<span class="recommend-badge subtle">分数是估的</span>' : '') +
          '</div>' +
          '<h3>' + esc(rec.title || '—') + '</h3>' +
          '<p class="recommend-meta">' + esc(rec.difficulty_name || '难度未知') +
            ' · 定数 ' + esc(rec.level_num) + '</p>' +
          '<p class="recommend-fit"><b>用到的强项</b> ' + esc(strong) + '</p>' +
          (groups ? '<p class="recommend-fit"><b>相关能力</b> ' + esc(groups) + '</p>' : '') +
          (weak ? '<p class="recommend-weak"><b>会拖后腿的弱项</b> ' + esc(weak) + '（推荐时已降权）</p>' : '') +
          '<p class="recommend-why"><b>为什么推荐它</b> ' + esc(why) + '</p>' +
          '<details class="recommend-definition"><summary>怎么选出来的？</summary>' +
            '<ul><li>只从全部国服、非宴谱面里选，不限于已经在 B50 的谱。</li>' +
            '<li>只看下一档：当前低于 100.5%，且下一档 Rating 高于现在或 B35/B15 的进榜线才会推荐；100.5% 以上不推。</li>' +
            '<li>没打过的，会用现在的 B50 表现和强项估一个分，并标「预估」；估不准的不推。</li></ul></details>' +
        '</div>' +
        '<div class="recommend-actions">' +
          '<button type="button" class="ghost-btn compact" data-rec-again>再抽一首</button>' +
          '<button type="button" class="primary-btn compact" data-rec-go' +
            (index === null ? ' disabled' : '') + '>' + esc(goLabel) + '</button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(overlay);
    document.body.classList.add('recommend-open');
    document.addEventListener('keydown', onKey);
    function closeModal() {
      document.removeEventListener('keydown', onKey);
      document.body.classList.remove('recommend-open');
      if (overlay && overlay.parentNode) overlay.parentNode.removeChild(overlay);
      if (previousFocus && typeof previousFocus.focus === 'function') {
        try { previousFocus.focus(); } catch (err) { /* ignore */ }
      }
    }
    function onKey(event) {
      if (event.key === 'Escape') closeModal();
    }
    overlay.addEventListener('click', function (event) {
      if (event.target === overlay || (event.target.closest && event.target.closest('[data-rec-close]'))) {
        closeModal();
        return;
      }
      var again = event.target.closest ? event.target.closest('[data-rec-again]') : null;
      if (again) {
        again.disabled = true;
        again.textContent = '正在再抽…';
        fetchRecommendation().then(function (next) {
          closeModal();
          openRecommendationModal(next, kind);
        }).catch(function (err) {
          again.disabled = false;
          again.textContent = '再抽一首';
          showToast((err && err.message) || '再抽失败');
        });
        return;
      }
      var go = event.target.closest ? event.target.closest('[data-rec-go]') : null;
      if (go) {
        if (index === null) {
          showToast('暂时找不到这张谱');
          return;
        }
        closeModal();
        location.hash = kind === 'detail' ? chartLink(index) : ('#/path/' + index);
      }
    });
    var closeButton = overlay.querySelector('[data-rec-close]');
    if (closeButton) setTimeout(function () { closeButton.focus(); }, 0);
  }

  function randomBoundTarget(kind) {
    fetchRecommendation().then(function (data) {
      openRecommendationModal(data, kind);
    }).catch(function (err) {
      showToast((err && err.message) || '绑定 B50 后才能随机推分');
    });
  }

  function renderCharts() {
    setTitle('谱面库');
    var options = '<option value="">全部难度</option>';
    DIFF_NAMES.forEach(function (name) {
      options += '<option value="' + esc(name) + '">' + esc(name) + '</option>';
    });
    var regionName = REGION_MODE_LABELS[regionMode()] || regionMode();
    var regionSub = '当前区域：' + regionName + '。搜索会匹配歌名、别名、曲师和谱师等资料；查不到的资料会标成「未收录」，不会乱填。';
    var artistOptions = chartFacetValues('artist').map(function (value) {
      return '<option value="' + esc(value) + '"></option>';
    }).join('');
    var charterOptions = chartFacetValues('charter').map(function (value) {
      return '<option value="' + esc(value) + '"></option>';
    }).join('');
    var chartsAdvancedOpen = !!state.chartsAdvancedOpen;
    appEl.innerHTML =
      '<header class="library-head">' +
        '<p class="eyebrow">CHART LIBRARY</p>' +
        '<h1 class="library-title">谱面库</h1>' +
        '<p class="library-sub" id="libraryRegionSub">' + esc(regionSub) + '</p>' +
        '<div class="library-random-row">' +
          '<button type="button" class="ghost-btn compact" id="libraryRandom">随机抽一首</button>' +
          '<button type="button" class="ghost-btn compact" id="libraryToday">今天练什么</button>' +
          '<span class="muted">绑定 B50 后，从所有国服谱面里挑适合现在练的：有成绩的看还能涨多少分，没打过的给预估；已到 100.5% 以上的不推荐。先看理由，再决定练不练。</span>' +
        '</div>' +
      '</header>' +
      '<section class="toolbar" id="toolbar">' +
        '<label class="field search-field">' +
          '<span class="field-label">搜索曲名 / 曲目 ID / 谱面 ID</span>' +
          '<input id="searchInput" type="search" inputmode="search" autocomplete="off" ' +
            'autocapitalize="off" spellcheck="false" enterkeyhint="search" ' +
            'placeholder="例如 raputa、11662、11662-5">' +
        '</label>' +
        '<label class="field diff-field">' +
          '<span class="field-label">难度</span>' +
          '<select id="difficultySelect">' + options + '</select>' +
        '</label>' +
        '<label class="field region-field">' +
          '<span class="field-label">区域</span>' +
          '<select id="regionSelect">' + regionSelectHtml(regionMode()) + '</select>' +
        '</label>' +
      '</section>' +
      '<section class="charts-advanced-wrap" id="chartsAdvancedWrap">' +
        '<div class="advanced-entry-row">' +
          '<button type="button" class="advanced-entry-toggle charts-advanced-toggle" id="chartsAdvancedToggle" ' +
            'aria-controls="chartsAdvancedPanel" aria-expanded="' + (chartsAdvancedOpen ? 'true' : 'false') + '">' +
            '<span class="advanced-entry-icon" aria-hidden="true">⚙</span>' +
            '<span class="advanced-entry-main">' +
              '<span class="advanced-entry-title">高级筛选</span>' +
              '<span class="advanced-entry-sub">BPM / 曲师 / 谱师 / 版本 / 类别 / 定数</span>' +
            '</span>' +
            '<span class="advanced-entry-count" id="chartsAdvancedCount" aria-live="polite">已选 0 项</span>' +
            '<span class="advanced-entry-arrow" aria-hidden="true">▾</span>' +
          '</button>' +
        '</div>' +
        '<div class="charts-advanced-active" id="chartsAdvancedActive" hidden>' +
          '<div class="charts-advanced-chips" id="chartsAdvancedChips"></div>' +
          '<button type="button" class="charts-advanced-clear" id="chartsAdvancedClear">清空高级条件</button>' +
        '</div>' +
        '<div class="charts-advanced-panel charts-advanced-body" id="chartsAdvancedPanel"' + (chartsAdvancedOpen ? '' : ' hidden') + '>' +
          '<div class="charts-advanced-grid">' +
            '<label class="field"><span class="field-label">BPM ≥</span><input id="chartBpmMin" type="number" step="0.1" inputmode="decimal" placeholder="例如 180" value="' + esc(state.charts.bpmMin) + '"></label>' +
            '<label class="field"><span class="field-label">BPM ≤</span><input id="chartBpmMax" type="number" step="0.1" inputmode="decimal" placeholder="例如 200" value="' + esc(state.charts.bpmMax) + '"></label>' +
            '<label class="field"><span class="field-label">曲师（填完整名称）</span><input id="chartArtist" type="text" list="chartArtistList" autocomplete="off" placeholder="例如 Kai、igel" value="' + esc(state.charts.artist) + '"></label>' +
            '<label class="field"><span class="field-label">谱师（填完整名称）</span><input id="chartCharter" type="text" list="chartCharterList" autocomplete="off" placeholder="例如 譜面-100号" value="' + esc(state.charts.charter) + '"></label>' +
            '<label class="field"><span class="field-label">版本</span><select id="chartVersion">' + facetOptionsHtml('version', state.charts.version) + '</select></label>' +
            '<label class="field"><span class="field-label">类别</span><select id="chartCategory">' + facetOptionsHtml('category', state.charts.category) + '</select></label>' +
            '<label class="field"><span class="field-label">定数/等级 ≥</span><input id="chartLevelMin" type="number" step="0.1" inputmode="decimal" placeholder="例如 14.0" value="' + esc(state.charts.levelMin) + '"></label>' +
            '<label class="field"><span class="field-label">定数/等级 ≤</span><input id="chartLevelMax" type="number" step="0.1" inputmode="decimal" placeholder="例如 14.5" value="' + esc(state.charts.levelMax) + '"></label>' +
          '</div>' +
          '<datalist id="chartArtistList">' + artistOptions + '</datalist>' +
          '<datalist id="chartCharterList">' + charterOptions + '</datalist>' +
          '<div class="charts-advanced-foot"><p class="form-hint">曲师、谱师、版本和类别要填完整名称才会匹配；BPM 会按变速区间判断；缺 BPM 或定数的谱面不会误算。12025 这类谱面资料缺失的曲目，仍能按标题、曲师或类别搜到，但定数和 BPM 会显示未知。</p>' +
            '<button type="button" class="ghost-btn compact" id="chartsReset">清空全部筛选</button></div>' +
        '</div>' +
      '</section>' +
      '<div class="guess-entry-row">' +
        '<p>小游戏：看线索猜歌名。不用听音频，不影响查谱和成绩。</p>' +
        '<button type="button" class="ghost-btn compact" id="guessOpen">猜歌 / 开字母</button>' +
      '</div>' +
      '<section id="guessPanel" class="guess-panel" hidden aria-label="猜歌小游戏"></section>' +
      '<div class="results-head">' +
        '<span id="resultCount" class="result-count"></span>' +
        '<span class="result-hint" id="searchModeHint">按条件筛选 · 查不到的资料会标注</span>' +
      '</div>' +
      '<div id="chartList" class="chart-list"></div>' +
      '<nav id="pager" class="pager" aria-label="分页"></nav>';

    var searchInput = document.getElementById('searchInput');
    var difficultySelect = document.getElementById('difficultySelect');
    var regionSelect = document.getElementById('regionSelect');
    var pagerEl = document.getElementById('pager');
    var listEl = document.getElementById('chartList');
    var chartsAdvancedToggle = document.getElementById('chartsAdvancedToggle');
    var chartsAdvancedPanel = document.getElementById('chartsAdvancedPanel');
    var chartsAdvancedChips = document.getElementById('chartsAdvancedChips');
    var chartsAdvancedClear = document.getElementById('chartsAdvancedClear');

    searchInput.value = state.charts.query;
    difficultySelect.value = state.charts.difficulty;
    if (regionSelect) regionSelect.value = regionMode();
    renderChartsAdvancedMeta();

    var advancedFields = {
      chartBpmMin: 'bpmMin', chartBpmMax: 'bpmMax', chartArtist: 'artist',
      chartCharter: 'charter', chartVersion: 'version', chartCategory: 'category',
      chartLevelMin: 'levelMin', chartLevelMax: 'levelMax'
    };
    function reloadCharts(resetPage) {
      if (resetPage !== false) state.charts.page = 0;
      syncChartsUrl();
      updateChartsList();
    }
    function clearChartsAdvancedFields() {
      Object.keys(CHART_ADVANCED_FIELD_IDS).forEach(function (key) {
        state.charts[key] = '';
        var input = document.getElementById(CHART_ADVANCED_FIELD_IDS[key]);
        if (input) input.value = '';
      });
      state.charts.page = 0;
      syncChartsUrl();
      renderChartsAdvancedMeta();
      updateChartsList();
    }
    function removeChartsAdvancedField(key) {
      if (!Object.prototype.hasOwnProperty.call(CHART_ADVANCED_FIELD_IDS, key)) return;
      state.charts[key] = '';
      var input = document.getElementById(CHART_ADVANCED_FIELD_IDS[key]);
      if (input) input.value = '';
      state.charts.page = 0;
      syncChartsUrl();
      renderChartsAdvancedMeta();
      updateChartsList();
    }
    if (chartsAdvancedToggle && chartsAdvancedPanel) {
      chartsAdvancedToggle.addEventListener('click', function () {
        var willOpen = chartsAdvancedPanel.hidden;
        chartsAdvancedPanel.hidden = !willOpen;
        chartsAdvancedToggle.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
        state.chartsAdvancedOpen = willOpen;
        if (willOpen) {
          var first = chartsAdvancedPanel.querySelector('input, select');
          if (first) {
            try { first.focus({ preventScroll: true }); } catch (err) { first.focus(); }
          }
        } else {
          chartsAdvancedToggle.focus();
        }
      });
    }
    if (chartsAdvancedChips) {
      chartsAdvancedChips.addEventListener('click', function (event) {
        var chip = event.target && event.target.closest
          ? event.target.closest('[data-chart-advanced-remove]') : null;
        if (chip) removeChartsAdvancedField(chip.getAttribute('data-chart-advanced-remove'));
      });
    }
    if (chartsAdvancedClear) {
      chartsAdvancedClear.addEventListener('click', clearChartsAdvancedFields);
    }
    function scheduleChartsReload() {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(function () { reloadCharts(); }, 120);
    }
    searchInput.addEventListener('input', function () {
      state.charts.query = searchInput.value;
      scheduleChartsReload();
    });
    difficultySelect.addEventListener('change', function () {
      state.charts.difficulty = difficultySelect.value;
      reloadCharts();
    });
    if (regionSelect) {
      regionSelect.addEventListener('change', function () {
        state.region = regionSelect.value;
        state.charts.page = 0;
        syncChartsUrl();
        handleRoute();
      });
    }
    Object.keys(advancedFields).forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      var key = advancedFields[id];
      var eventName = (id === 'chartVersion' || id === 'chartCategory') ? 'change' : 'input';
      el.addEventListener(eventName, function () {
        state.charts[key] = el.value;
        renderChartsAdvancedMeta();
        scheduleChartsReload();
      });
    });
    var chartsReset = document.getElementById('chartsReset');
    if (chartsReset) chartsReset.addEventListener('click', function () {
      state.region = 'cn';
      state.chartsAdvancedOpen = false;
      state.charts = { query: '', difficulty: '', page: 0, bpmMin: '', bpmMax: '', artist: '',
        charter: '', version: '', category: '', levelMin: '', levelMax: '' };
      syncChartsUrl();
      renderCharts();
    });

    var randomBtn = document.getElementById('libraryRandom');
    if (randomBtn) randomBtn.addEventListener('click', function () { randomBoundTarget('detail'); });
    var todayBtn = document.getElementById('libraryToday');
    if (todayBtn) todayBtn.addEventListener('click', function () { randomBoundTarget('target'); });
    bindGuessEvents();
    pagerEl.addEventListener('click', function (event) {
      var btn = event.target.closest('button[data-page]');
      if (!btn || btn.disabled) return;
      var page = state.charts.page + (btn.getAttribute('data-page') === 'next' ? 1 : -1);
      state.charts.page = Math.max(0, page);
      syncChartsUrl();
      updateChartsList();
      var toolbar = document.getElementById('toolbar');
      if (toolbar) toolbar.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });

    syncChartsUrl();
    updateChartsList();
  }

  // -------------------------------------------------------------- detail audio

  function audioSourceForChart(chart) {
    if (!chart || !window.MaimaiAudio ||
        typeof window.MaimaiAudio.sourceForChart !== 'function') return null;
    return window.MaimaiAudio.sourceForChart(chart);
  }

  function stopAudioPreview() {
    if (!audioPreview) return;
    var session = audioPreview;
    audioPreview = null;
    try {
      session.audio.pause();
      session.audio.removeAttribute('src');
      session.audio.load();
    } catch (err) {
      /* the element may already be detached */
    }
  }

  function setupDetailAudio(chart, source) {
    if (!source) return;
    var button = document.querySelector('[data-listen-toggle]');
    var status = document.querySelector('[data-listen-status]');
    var audio = document.querySelector('[data-listen-audio]');
    if (!button || !status || !audio) return;
    var session = {
      audio: audio,
      button: button,
      status: status,
      source: source,
      state: 'idle',
      chartId: chart && chart.chart_id
    };
    audioPreview = session;
    audio.preload = 'none';
    audio.playsInline = true;
    try { audio.referrerPolicy = 'no-referrer'; } catch (err) {}

    function active() { return audioPreview === session; }
    function setButton(label, pressed, disabled) {
      if (!active()) return;
      button.textContent = label;
      button.setAttribute('aria-pressed', pressed ? 'true' : 'false');
      button.disabled = !!disabled;
    }
    function setStatus(text, state) {
      if (!active()) return;
      status.textContent = text;
      status.className = 'listen-status' + (state ? ' is-' + state : '');
    }
    function setLoading() {
      session.state = 'loading';
      setButton('加载中…', false, true);
      setStatus('正在加载 LXNS 落雪咖啡屋公开音源…', 'loading');
    }
    function setPlaying() {
      session.state = 'playing';
      setButton('暂停', true, false);
      setStatus('正在播放 · LXNS 落雪咖啡屋公开音源（在线播放，不存储音频）', 'playing');
    }
    function setPaused() {
      session.state = 'paused';
      setButton('继续试听', false, false);
      setStatus('已暂停 · 在线播放，不存储音频', '');
    }
    function setEnded() {
      session.state = 'ended';
      setButton('重播', false, false);
      setStatus('播放结束 · 可重播或关闭页面', '');
    }
    function setError() {
      session.state = 'error';
      setButton('重试', false, false);
      setStatus('试听暂不可用：LXNS 公开音源加载失败（不伪造、不换源）；可点去源站打开。', 'error');
    }
    function loadAndPlay(force) {
      if (!active()) return;
      try {
        if (force || !audio.getAttribute('src')) {
          audio.pause();
          if (force) {
            audio.removeAttribute('src');
            audio.load();
          }
          audio.src = source.url;
          audio.load();
        }
      } catch (err) {
        setError();
        return;
      }
      setLoading();
      var promise = null;
      try {
        promise = audio.play();
      } catch (err) {
        setError();
        return;
      }
      if (promise && typeof promise.catch === 'function') {
        promise.catch(function (err) {
          if (!active()) return;
          if (err && err.name === 'NotAllowedError') {
            setPaused();
            setStatus('请再点一次试听（浏览器需要用户手势）', 'error');
            return;
          }
          if (audio.error) {
            setError();
            return;
          }
          if (session.state === 'loading') {
            session.state = 'error';
            setButton('重试', false, false);
            setStatus('试听暂不可用：LXNS 公开音源加载失败（不伪造、不换源）；可点去源站打开。', 'error');
          }
        });
      }
    }

    audio.addEventListener('loadstart', function () {
      if (active() && session.state !== 'error') setLoading();
    });
    audio.addEventListener('waiting', function () {
      if (active() && session.state === 'playing') {
        setStatus('正在缓冲 LXNS 公开音源…', 'loading');
      }
    });
    audio.addEventListener('playing', function () {
      if (active()) setPlaying();
    });
    audio.addEventListener('pause', function () {
      if (!active()) return;
      if (audio.ended || session.state === 'error' || session.state === 'loading') return;
      if (audio.currentTime > 0) setPaused();
    });
    audio.addEventListener('ended', function () {
      if (active()) setEnded();
    });
    audio.addEventListener('stalled', function () {
      if (active() && session.state === 'playing') {
        setStatus('音源响应较慢，正在等待…', 'loading');
      }
    });
    audio.addEventListener('error', function () {
      if (active()) setError();
    });
    button.addEventListener('click', function () {
      if (!active()) return;
      if (session.state === 'loading') return;
      if (session.state === 'playing') {
        audio.pause();
        setPaused();
        return;
      }
      if (session.state === 'error') {
        loadAndPlay(true);
        return;
      }
      if (session.state === 'ended') {
        try { audio.currentTime = 0; } catch (err) {}
        loadAndPlay(false);
        return;
      }
      loadAndPlay(false);
    });
  }

  function listenButtonHtml(source) {
    if (source) {
      return '<button type="button" class="ghost-btn compact listen-toggle" data-listen-toggle ' +
        'aria-pressed="false" title="在线试听（LXNS 落雪咖啡屋公开音源）">试听</button>';
    }
    return '<button type="button" class="ghost-btn compact" disabled ' +
      'title="这首歌暂时没有可听音源">试听暂不可用</button>';
  }

  function listenBoxHtml(source) {
    if (!source) {
      return '<p class="simple-listen-unavailable">试听暂不可用：缺少音源编号或曲目资料。不会用其他音源代替。</p>';
    }
    var attribution = (window.MaimaiAudio && window.MaimaiAudio.ATTRIBUTION) || 'LXNS 落雪咖啡屋公开音源';
    return '<div class="listen-box" data-listen-box>' +
      '<p class="listen-source">' + esc(attribution) +
        ' · 非盈利社区工具，只在线播放，不保存音频</p>' +
      '<p class="listen-status" data-listen-status role="status">点「试听」后会在线加载，不用下载。</p>' +
      '<div class="listen-links">' +
        '<a class="listen-external" href="' + esc(source.url) + '" target="_blank" ' +
          'rel="noopener noreferrer">去源站打开</a>' +
        '<span>音频编号 ' + esc(source.cueId) + '</span>' +
      '</div>' +
      '<audio class="listen-audio" data-listen-audio preload="none" playsinline ' +
        'referrerpolicy="no-referrer"></audio>' +
    '</div>';
  }

  // -------------------------------------------------------------- detail

  function renderDetail(chart) {
    stopAudioPreview();
    setTitle(chart.title);
    var tags = engine.topFineTags(chart, 15);
    var tagHtml = tags.length
      ? tags.map(function (entry) {
          var width = Math.max(2, Math.min(100, entry.value * 100));
          return '<div class="tag-bar">' +
            '<div class="tag-bar-head"><span>' + esc(entry.name) + '</span>' +
            '<span class="tag-value">' + fmtFixed(entry.value, 3) + '</span></div>' +
            '<div class="bar-track"><span style="width:' + width.toFixed(1) + '%"></span></div>' +
          '</div>';
        }).join('')
      : '<p class="muted">这张谱还没有具体难点资料。</p>';

    var sameSong = charts.filter(function (c) {
      return c.song_id === chart.song_id && c.index !== chart.index;
    }).sort(function (a, b) {
      if (a.level_num !== b.level_num) return a.level_num - b.level_num;
      return a.chart_id < b.chart_id ? -1 : (a.chart_id > b.chart_id ? 1 : 0);
    });
    var regionNow = regionMode();
    var regionAvailable = regionChartAvailable(chart, regionNow);
    var regionNotice = regionWarningHtml(chart, regionNow);
    var regionFilterBar = !regionNotice
      ? '<div class="region-bar"><span class="region-filter-label">区域</span>' +
          regionSwitchHtml(regionNow) + '</div>'
      : '';
    var breakdownHidden = regionAvailable ? '' : ' hidden';
    var sameSongHtml = sameSong.length
      ? '<section class="panel">' +
          '<h2 class="panel-title">同一首歌的其他难度</h2>' +
          '<div class="same-song-list">' +
            sameSong.map(function (c) {
              return '<a class="same-song" href="' + chartLink(c.index) + '">' +
                '<span>' + badgeHtml(c) + '</span>' +
                '<span class="same-song-level">' + esc(levelText(c)) + '</span>' +
                regionChipsHtml(c.regions, 'region-chips-inline') +
              '</a>';
            }).join('') +
          '</div>' +
        '</section>'
      : '';
    var listenSource = audioSourceForChart(chart);

    appEl.innerHTML =
      '<article class="detail">' +
        '<a class="back-link" href="' + chartsBackHref() + '">← 返回列表</a>' +
        regionNotice + regionFilterBar +
        '<header class="detail-head detail-head-cover">' +
          '<div class="detail-cover">' + coverHtml(chart.song_id, chart.title, 'cover-lg', true) + '</div>' +
          '<div class="detail-head-main">' +
            '<h1 class="detail-title">' + esc(chart.title) + '</h1>' +
            (aliases[String(chart.song_id)] ? '<div class="detail-aliases">别名：' + esc(aliases[String(chart.song_id)].join(' / ')) + '</div>' : '') +
            '<div class="detail-badges">' + badgeHtml(chart) +
              '<span class="level-big">' + esc(levelText(chart)) + '</span>' +
              '<span class="chart-id">' + esc(chart.chart_id) + '</span>' +
              regionChipsHtml(chart.regions, 'region-chips-detail') +
            '</div>' +
          '</div>' +
        '</header>' +
        '<div class="actions detail-primary-action">' +
          '<a class="primary-btn wide" href="#/path/' + chart.index + '">这首歌难在哪 / 给我一条练法</a>' +
          listenButtonHtml(listenSource) +
        '</div>' +
        listenBoxHtml(listenSource) +
        '<section class="panel my-score-panel" id="myScorePanel">' +
          '<div class="review-section-head"><h2>我的成绩</h2>' +
            '<span class="review-section-meta">当前账号</span></div>' +
          '<div id="myScoreBody" class="my-score-body"><div class="loading-inline"><span class="spinner"></span>正在读取我的成绩…</div></div>' +
        '</section>' +
        '<div class="stat-grid">' +
          '<div class="stat"><span class="stat-label">BPM</span>' +
            '<b class="stat-value">' + fmtBpm(chart.bpm_max) + '</b>' +
            '<span class="stat-sub">' + ((chart.bpm_changes || 0) > 0 ? '变速 ' + esc(chart.bpm_changes) + ' 次' : '恒定') + '</span></div>' +
          '<div class="stat"><span class="stat-label">物量</span>' +
            '<b class="stat-value">' + esc(chart.total_notes) + '</b>' +
            '<span class="stat-sub">总音符数</span></div>' +
          '<div class="stat"><span class="stat-label">时长</span>' +
            '<b class="stat-value">' + fmtDuration(chart.duration) + '</b>' +
            '<span class="stat-sub">' + fmtFixed(chart.duration, 1) + ' 秒</span></div>' +
        '</div>' +
        '<div class="note-grid">' +
          '<div class="note-item"><span>tap</span><b>' + esc(chart.tap) + '</b></div>' +
          '<div class="note-item"><span>hold</span><b>' + esc(chart.hold) + '</b></div>' +
          '<div class="note-item"><span>slide</span><b>' + esc(chart.slide) + '</b></div>' +
          '<div class="note-item"><span>touch</span><b>' + esc(chart.touch) + '</b></div>' +
          '<div class="note-item"><span>break</span><b>' + esc(chart.break) + '</b></div>' +
        '</div>' +
        sameSongHtml +
        '<details class="advanced detail-advanced" id="detailAdvancedData">' +
          '<summary>更多谱面数据</summary>' +
          '<div class="advanced-data-panel">' +
            '<div class="stat-grid">' +
              '<div class="stat"><span class="stat-label">每秒音符数（NPS）</span>' +
                '<b class="stat-value">' + fmtFixed(chart.notes_per_sec, 2) + '</b>' +
                '<span class="stat-sub">每秒音符数</span></div>' +
              '<div class="stat"><span class="stat-label">2 秒最多音符数</span>' +
                '<b class="stat-value">' + esc(chart.peak_density_2s) + '</b>' +
                '<span class="stat-sub">2 秒内最多音符</span></div>' +
              '<div class="stat"><span class="stat-label">大致类型</span>' +
                '<b class="stat-value stat-value-small">' + esc(chart.coarse_class) + '</b>' +
                '<span class="stat-sub">谱面大类</span></div>' +
            '</div>' +
            '<h3 class="advanced-data-title">难点标签</h3>' +
            '<div class="tag-bars">' + tagHtml + '</div>' +
          '</div>' +
        '</details>' +
        '<details class="advanced focus-details" id="breakdownPanel"' + breakdownHidden + '>' +
          '<summary>只练一个难点</summary>' +
          '<div class="focus-details-body">' +
            '<div class="breakdown-head">' +
              '<div>' +
                '<p class="breakdown-sub">把这首歌切成 8 段。选你想练的难点，只看这一段。</p>' +
              '</div>' +
              '<button type="button" class="ghost-btn" id="breakdownBtn">看各段难点</button>' +
            '</div>' +
            '<div id="breakdownResult" class="breakdown-result"></div>' +
          '</div>' +
        '</details>' +
      '</article>';

    var breakdownButton = document.getElementById('breakdownBtn');
    if (breakdownButton) {
      breakdownButton.addEventListener('click', function () { loadBreakdown(chart); });
    }
    setupDetailAudio(chart, listenSource);
    loadMyScore(chart);
  }

  // ---------------------------------------------------------------- path

  function pathChainUrl(chart, settings) {
    return '/api/chains?chart_id=' + encodeURIComponent(chart.chart_id) +
      '&steps=' + encodeURIComponent(settings.steps) +
      '&min_level=' + encodeURIComponent(settings.minLevel) +
      '&min_gap=' + encodeURIComponent(settings.minGap) +
      '&max_gap=' + encodeURIComponent(settings.maxGap) +
      '&region=' + encodeURIComponent(regionMode()) +
      '&stamina=' + encodeURIComponent(staminaMode()) +
      '&lock_min_level=' + (state.lockMinLevel ? '1' : '0') +
      '&model=v2';
  }

  function readPathSettings(prefix, errorEl, quiet) {
    var stepsEl = document.getElementById(prefix + 'Steps');
    var minLevelEl = document.getElementById(prefix + 'MinLevel');
    var minGapEl = document.getElementById(prefix + 'MinGap');
    var maxGapEl = document.getElementById(prefix + 'MaxGap');
    if (!stepsEl || !minLevelEl || !minGapEl || !maxGapEl) return null;
    function fail(message, element) {
      if (quiet) return null;
      if (errorEl) errorEl.textContent = message;
      if (element && typeof element.focus === 'function') element.focus();
      return null;
    }
    var steps = Number(stepsEl.value);
    if (!Number.isInteger(steps) || steps < 2 || steps > 14) {
      return fail('练几首必须是 2–14 的整数。', stepsEl);
    }
    var minLevel = minLevelEl.value.trim() === '' ? 0 : Number(minLevelEl.value);
    if (!Number.isFinite(minLevel) || minLevel < 0) {
      return fail('从什么难度开始必须是 0 或更大的数字。', minLevelEl);
    }
    var minGap = minGapEl.value.trim() === '' ? 0.45 : Number(minGapEl.value);
    var maxGap = maxGapEl.value.trim() === '' ? 1.10 : Number(maxGapEl.value);
    if (!Number.isFinite(minGap) || !Number.isFinite(maxGap) || minGap <= 0 || maxGap < minGap) {
      return fail('每首的难度升幅要满足：每首至少高多少 < 每首最多高多少。', maxGapEl);
    }
    if (errorEl) errorEl.textContent = '';
    return { steps: steps, minLevel: minLevel, minGap: minGap, maxGap: maxGap };
  }

  function pickRecommendedChain(chains) {
    if (!Array.isArray(chains) || !chains.length) return null;
    return chains.slice().sort(function (a, b) {
      var as = Number(a && a.average_similarity);
      var bs = Number(b && b.average_similarity);
      if (Number.isFinite(as) && Number.isFinite(bs) && bs !== as) return bs - as;
      var al = a && Array.isArray(a.path) ? a.path.length : 999;
      var bl = b && Array.isArray(b.path) ? b.path.length : 999;
      return al - bl;
    })[0];
  }

  function fallbackSimpleChain(chart, settings, fallback) {
    var topTags = engine.topFineTags(chart, 8).map(function (entry) { return entry.name; });
    var tags = topTags.map(function (name) { return { name: name, value: 1 }; });
    var path = fallback.path.map(function (entry) {
      var isTarget = String(entry.chart_id) === String(chart.chart_id);
      return {
        chart_id: entry.chart_id,
        song_id: entry.song_id,
        title: entry.title,
        difficulty_name: entry.difficulty_name,
        level: entry.level,
        level_num: entry.level_num,
        index: entry.index,
        regions: Array.isArray(entry.regions) ? entry.regions.slice() : [],
        is_target: isTarget,
        similarity: isTarget ? 1.0 : (entry._sim || 0),
        match_segment: null
      };
    });
    return {
      label: topTags.slice(0, 4).join(' · '),
      tags: tags,
      representative: null,
      path: path,
      average_similarity: fallback.averageSimilarity,
      segments: []
    };
  }

  function simplePathModelFor(chart, chain) {
    if (!window.MaimaiPathSimple || typeof window.MaimaiPathSimple.buildModel !== 'function') {
      throw new Error('练法数据没加载好，刷新页面再试');
    }
    var fallbackTags = engine.topFineTags(chart, 8).map(function (entry) { return entry.name; });
    var model = window.MaimaiPathSimple.buildModel(chart, chain, {
      chartForStep: chartFromApiRef,
      tagNames: engine.tagNames,
      fallbackTags: fallbackTags
    });
    if (chain && chain.stamina_load !== undefined) {
      model.plan = {
        totalDuration: Number(chain.total_duration || 0),
        totalNotes: Number(chain.total_notes || 0),
        staminaLoad: Number(chain.stamina_load || 0),
        loadCapacity: Number(chain.load_capacity || 0),
        sessionCount: Number(chain.session_count || 1),
        sessions: Array.isArray(chain.sessions) ? chain.sessions.slice() : [],
        averageHit: Number(chain.average_hit || 0),
        abilityBand: chain.ability_band || null,
        comfortCount: Number(chain.comfort_count || 0),
        challengeCount: Number(chain.challenge_count || 0),
        distribution: chain.distribution || null,
        minLevelMode: chain.min_level_mode || '',
        suggestionFallback: !!chain.suggestion_fallback,
        today: staminaMode()
      };
    }
    return model;
  }

  function buildSimplePathText(model) {
    var lines = [];
    lines.push(model.target.title + ' · ' + model.target.difficultyName + ' ' + model.target.level);
    if (model.mainTagsText) lines.push('主要难在：' + model.mainTagsText);
    if (model.conclusion) lines.push(model.conclusion);
    lines.push('');
    lines.push('练习顺序：');
    model.practice.forEach(function (step) {
      lines.push((step.order) + '. ' + step.title + '（' + step.difficultyName + ' ' + step.level + '）');
      if (step.focusText) lines.push('   练什么：' + step.focusText);
      if (step.segmentText) lines.push('   练的是：' + step.segmentText);
      if (step.why) lines.push('   为什么：' + step.why);
    });
    var target = model.targetStep;
    lines.push((model.practice.length + 1) + '. ' + target.title + '（' + target.difficultyName + ' ' + target.level + '）—— 最后回到目标');
    lines.push('');
    lines.push('按顺序练，遇到卡住就多打几遍。');
    return lines.join('\n');
  }

  function simpleLoadSummaryHtml(model) {
    var plan = model && model.plan;
    if (!plan) return '';
    var minutes = Math.max(1, Math.round(Number(plan.totalDuration || 0) / 60));
    var split = plan.sessionCount > 1
      ? '建议拆 ' + plan.sessionCount + ' 次练'
      : '可一次练完';
    var band = plan.abilityBand || {};
    var bandNote = '';
    if (band.comfort_low !== undefined && band.comfort_high !== undefined) {
      var mode = plan.minLevelMode === 'locked'
        ? '已锁定最低难度'
        : (plan.minLevelMode === 'suggested' ? '按你设的起点优先' : '按你的水平自动排');
      bandNote = '<p class="simple-band-note">' + esc(mode) + ' · 推荐难度 ' +
        fmtFixed(band.comfort_low, 1) + '–' + fmtFixed(band.comfort_high, 1) +
        ' · 轻松 ' + esc(plan.comfortCount) + ' 首 / 挑战 ' + esc(plan.challengeCount) +
        ' 首（含目标）</p>';
    }
    return '<div class="simple-load-summary" role="status">' +
      '<div class="simple-load-item"><span>预计时长</span><b>约 ' + esc(minutes) + ' 分钟</b></div>' +
      '<div class="simple-load-item"><span>总物量</span><b>' + esc(plan.totalNotes) + '</b></div>' +
      '<div class="simple-load-item"><span>体力消耗</span><b>' + fmtFixed(plan.staminaLoad, 1) +
        (plan.loadCapacity ? ' / ' + fmtFixed(plan.loadCapacity, 1) : '') + '</b></div>' +
      '<div class="simple-load-item simple-load-split"><span>今天体力</span><b>' + esc(staminaLabel(plan.today)) +
        ' · ' + esc(split) + '</b></div>' +
    '</div>' + bandNote;
  }

  function simplePathHtml(chart, model, settings) {
    var mainTags = (model.mainTags || []).map(function (tag) {
      return '<span class="simple-chip">' + esc(tag) + '</span>';
    }).join('');
    var tagsRow = mainTags
      ? '<div class="simple-main-tags"><span class="simple-mini-label">主要难在</span>' +
          '<div class="simple-chip-row">' + mainTags + '</div></div>'
      : '';
    var practice = model.practice || [];
    var stepsHtml = practice.map(function (step) {
      var cover = coverHtml(step.songId, step.fullTitle, 'cover-path-step', true);
      var title = step.index !== undefined && step.index !== null
        ? '<a class="simple-step-title" href="' + chartLink(step.index) + '">' + esc(step.title) + '</a>'
        : '<span class="simple-step-title">' + esc(step.title) + '</span>';
      var focus = (step.focusTags || []).map(function (tag) {
        return '<span class="simple-chip">' + esc(tag) + '</span>';
      }).join('');
      return '<li class="simple-step">' +
        '<div class="simple-step-rail"><span class="simple-step-number">' + esc(step.order) + '</span></div>' +
        '<article class="simple-step-card">' +
          '<div class="simple-step-cover">' + cover + '</div>' +
          '<div class="simple-step-body">' +
            '<div class="simple-step-head">' +
              title +
              '<span class="simple-step-meta">' + esc(step.difficultyName) + ' ' + esc(step.level) +
                regionChipsHtml(step.regions, 'region-chips-step') + '</span>' +
            '</div>' +
            '<div class="simple-step-focus">' +
              '<span class="simple-mini-label">练什么</span>' +
              '<div class="simple-chip-row">' + focus + '</div>' +
            '</div>' +
            (step.segmentText ? '<p class="simple-step-segment">练的是 ' + esc(step.segmentText) + ' 这一段</p>' : '') +
            (step.staminaCost !== undefined
              ? '<p class="simple-step-stamina"><span class="simple-mini-label">体力消耗</span>' +
                  esc(step.staminaBand || '—') + '（' + fmtFixed(Number(step.staminaCost), 2) + '）' +
                  (step.role ? ' · ' + esc(step.role) : '') + '</p>'
              : '') +
            '<p class="simple-step-why"><span class="simple-mini-label">为什么选它</span>' + esc(step.why) + '</p>' +
          '</div>' +
        '</article>' +
      '</li>';
    }).join('');
    var targetLink = '<a class="simple-step-title" href="' + chartLink(chart.index) + '">' +
      esc(model.target.title) + '</a>';
    var targetStep = '<li class="simple-step simple-step-target">' +
        '<div class="simple-step-rail"><span class="simple-step-number">终</span></div>' +
        '<article class="simple-target-card">' +
          '<div class="simple-step-cover">' + coverHtml(chart.song_id, chart.title, 'cover-path-step', true) + '</div>' +
          '<div class="simple-step-body">' +
            '<p class="simple-target-label">最后回到目标</p>' +
            '<div class="simple-step-head">' +
              targetLink +
              '<span class="simple-step-meta">' + esc(model.target.difficultyName) + ' ' + esc(model.target.level) +
                regionChipsHtml(model.target.regions, 'region-chips-step') + '</span>' +
            '</div>' +
            '<p class="simple-step-why">把上面练顺的动作带回原速，最后再打这首。</p>' +
          '</div>' +
        '</article>' +
      '</li>';
    var routeSub = model.plan ? '先热身/缓冲，主练和缓冲交替，最后回到目标。' : '从易到难，最后回到目标。';
    var routeHead = practice.length
      ? '<div class="simple-route-head"><div><h2>先从这 ' + practice.length + ' 首开始</h2>' +
          '<p>' + esc(routeSub) + '</p></div>' +
          simpleLengthControlHtml(settings || state.pathSimpleSettings, practice.length + 1) + '</div>'
      : '<div class="simple-route-head"><div><h2>直接回到目标</h2>' +
          '<p>先看目标，再决定从哪首开始。</p></div>' +
          simpleLengthControlHtml(settings || state.pathSimpleSettings, practice.length + 1) + '</div>';
    var overview = '';
    if (practice.length) {
      var overviewItems = practice.map(function (step) {
        return '<span class="simple-overview-item"><b>' + esc(step.order) + '</b>' +
          esc(step.title) + '</span>';
      });
      overviewItems.push('<span class="simple-overview-item is-target"><b>终</b>' +
        esc(model.target.title) + '</span>');
      var overviewSeparator = practice.length > 5 ? '' :
        '<span class="simple-overview-arrow" aria-hidden="true">→</span>';
      overview = '<div class="simple-route-overview" aria-label="练习顺序">' +
        overviewItems.join(overviewSeparator) +
      '</div>';
    }
    return '<section class="simple-plan">' +
      '<div class="simple-hero">' +
        '<div class="simple-hero-cover">' + coverHtml(chart.song_id, chart.title, 'cover-path-target', true) + '</div>' +
        '<div class="simple-hero-main">' +
          '<p class="eyebrow">推荐练法</p>' +
          '<div class="simple-hero-head">' +
            '<h1 class="simple-hero-title">' + targetLink + '</h1>' +
            '<div class="simple-hero-meta">' + badgeHtml(chart) +
              '<span class="level-big">' + esc(levelText(chart)) + '</span>' +
              regionChipsHtml(chart.regions) + '</div>' +
          '</div>' +
        '</div>' +
        '<div class="simple-hero-detail">' +
          tagsRow +
          '<p class="simple-conclusion">' + esc(model.conclusion) + '</p>' +
          simpleLoadSummaryHtml(model) +
          overview +
          '<div class="simple-actions">' +
            '<button type="button" class="primary-btn" id="simpleShareBtn">生成练习分享图</button>' +
            '<button type="button" class="ghost-btn" id="simpleCopyBtn">复制练法</button>' +
          '</div>' +
        '</div>' +
      '</div>' +
      '<div class="simple-route">' + routeHead +
        '<ol class="simple-steps">' + stepsHtml + targetStep + '</ol>' +
      '</div>' +
    '</section>';
  }

  function bindSimplePathActions(chart, model) {
    var shareBtn = document.getElementById('simpleShareBtn');
    var copyBtn = document.getElementById('simpleCopyBtn');
    if (copyBtn) {
      copyBtn.addEventListener('click', function () {
        copyText(buildSimplePathText(model)).then(function (ok) {
          showToast(ok ? '已复制练法' : '复制失败，请长按选择文本');
        });
      });
    }
    if (shareBtn) {
      var busy = false;
      shareBtn.addEventListener('click', function () {
        if (busy) return;
        var tree = window.MaimaiChainTree;
        if (!tree || typeof tree.renderSimple !== 'function') {
          showToast('图片组件没加载，刷新页面再试');
          return;
        }
        busy = true;
        shareBtn.disabled = true;
        shareBtn.textContent = '生成中…';
        tree.renderSimple(model).then(function (blob) {
          showImagePreview(blob, 'maimai-practice-' + chart.chart_id + '.png', '练习分享图已生成');
        }).catch(function (err) {
          showToast('分享图生成失败：' + ((err && err.message) || err));
        }).then(function () {
          busy = false;
          shareBtn.disabled = false;
          shareBtn.textContent = '生成练习分享图';
        });
      });
    }
  }

  function renderSimplePathPlan(chart, model, feedbackHtml, settings) {
    var resultEl = document.getElementById('pathSimpleResult');
    if (!resultEl) return;
    resultEl.innerHTML = (feedbackHtml || '') + simplePathHtml(chart, model, settings);
    bindSimplePathActions(chart, model);
  }

  function renderPath(chart) {
    setTitle('练习顺序 · ' + chart.title);
    var regionNow = regionMode();
    if (!regionChartAvailable(chart, regionNow)) {
      appEl.innerHTML =
        '<section class="path-page path-simple-page">' +
          '<div class="path-top-actions"><a class="back-link" href="' + chartLink(chart.index) + '">← 目标详情</a>' +
          '<button type="button" class="ghost-btn compact" id="randomTargetBtn">随机选目标</button></div>' +
          regionWarningHtml(chart, regionNow) +
          '<div class="simple-hero region-blocked-hero">' +
            '<div class="simple-hero-cover">' + coverHtml(chart.song_id, chart.title, 'cover-path-target', true) + '</div>' +
            '<div class="simple-hero-main">' +
              '<p class="eyebrow">推荐练法</p>' +
              '<div class="simple-hero-head">' +
                '<h1 class="simple-hero-title"><a class="simple-step-title" href="' + chartLink(chart.index) + '">' +
                  esc(chart.title) + '</a></h1>' +
                '<div class="simple-hero-meta">' + badgeHtml(chart) +
                  '<span class="level-big">' + esc(levelText(chart)) + '</span>' +
                  regionChipsHtml(chart.regions) + '</div>' +
              '</div>' +
              '<p class="simple-conclusion">当前区域不出链。切换到可用区域后会自动重新生成。</p>' +
            '</div>' +
          '</div>' +
        '</section>';
      return;
    }
    var sSimple = state.pathSimpleSettings;
    var sFull = state.pathSettings;
    var loadingHtml = '<div class="simple-loading">' +
        '<p class="eyebrow">推荐练法</p>' +
        '<h1 class="simple-loading-title">' + esc(chart.title) + '</h1>' +
        '<div class="detail-badges">' + badgeHtml(chart) +
          '<span class="level-big">' + esc(levelText(chart)) + '</span>' +
          regionChipsHtml(chart.regions) + '</div>' +
        '<div class="loading-inline"><span class="spinner"></span>正在找一条适合你的练法…</div>' +
      '</div>';
    appEl.innerHTML =
      '<section class="path-page path-simple-page">' +
        '<div class="path-top-actions"><a class="back-link" href="' + chartLink(chart.index) + '">← 目标详情</a>' +
          '<button type="button" class="ghost-btn compact" id="randomTargetBtn">随机选目标</button></div>' +
        '<div class="region-bar"><span class="region-filter-label">区域</span>' +
          regionSwitchHtml(regionNow) + '</div>' +
        '<div class="region-bar stamina-bar"><span class="region-filter-label">今天体力</span>' +
          staminaSwitchHtml() +
          '<label class="stamina-lock"><input type="checkbox" id="lockMinLevel"' +
            (state.lockMinLevel ? ' checked' : '') + '>锁定最低难度</label>' +
        '</div>' +
        '<div class="advanced-entry-row path-advanced-entry">' +
          '<button type="button" class="advanced-entry-toggle path-advanced-toggle" id="pathAdvancedToggle" ' +
            'aria-controls="pathAdvancedOptions" aria-expanded="false">' +
            '<span class="advanced-entry-icon" aria-hidden="true">⚙</span>' +
            '<span class="advanced-entry-main">' +
              '<span class="advanced-entry-title">高级选项 / 换个练法</span>' +
              '<span class="advanced-entry-sub">调整步数、起点、难度差；默认仍是简单推荐</span>' +
            '</span>' +
            '<span class="advanced-entry-arrow" aria-hidden="true">▾</span>' +
          '</button>' +
        '</div>' +
        '<div id="pathSimpleResult" class="path-result simple-result">' + loadingHtml + '</div>' +
        '<details class="advanced path-advanced" id="pathAdvancedOptions">' +
          '<summary>高级选项</summary>' +
          '<div class="path-advanced-body">' +
            '<form class="advanced-form" id="simplePathForm" novalidate>' +
              '<div class="advanced-form-head">' +
                '<h3 class="advanced-form-title">换个练法</h3>' +
                '<p class="form-hint">平时直接用上面的推荐就行。起点填 0，会按你的水平自动选；填数字就按你设的起点建议。默认不会硬卡，只有勾选「锁定最低难度」才会限制。</p>' +
              '</div>' +
              '<div class="form-grid">' +
                '<label class="field">' +
                  '<span class="field-label">练几首（含目标）</span>' +
                  '<input id="simplePathSteps" type="number" min="2" max="14" step="1" inputmode="numeric" value="' + esc(sSimple.steps) + '">' +
                '</label>' +
                '<label class="field">' +
                  '<span class="field-label">建议起点（0=自动）</span>' +
                  '<input id="simplePathMinLevel" type="number" min="0" step="0.1" inputmode="decimal" placeholder="例如 12.5" value="' + esc(sSimple.minLevel) + '">' +
                '</label>' +
                '<label class="field">' +
                  '<span class="field-label">每首至少高多少</span>' +
                  '<input id="simplePathMinGap" type="number" min="0.05" step="0.05" inputmode="decimal" value="' + esc(sSimple.minGap) + '">' +
                '</label>' +
                '<label class="field">' +
                  '<span class="field-label">每首最多高多少</span>' +
                  '<input id="simplePathMaxGap" type="number" min="0.05" step="0.05" inputmode="decimal" value="' + esc(sSimple.maxGap) + '">' +
                '</label>' +
              '</div>' +
              '<div class="chain-feasibility" id="simplePathFeasibility" role="status"></div>' +
              '<div class="form-error" id="simplePathError" role="alert"></div>' +
              '<button class="primary-btn compact" id="generateSimple" type="submit">更新推荐练法</button>' +
            '</form>' +
            '<form class="advanced-form" id="fullPathForm" novalidate>' +
              '<div class="advanced-form-head">' +
                '<h3 class="advanced-form-title">全部难点顺序</h3>' +
                '<p class="form-hint">把每个难点段都单独排一条顺序，默认每条 10 首（含目标）。起点 0 会按你的水平自动选；填数字是建议起点，勾选锁定才会硬卡。</p>' +
              '</div>' +
              '<div class="form-grid">' +
                '<label class="field">' +
                  '<span class="field-label">练几首（含目标）</span>' +
                  '<input id="pathSteps" type="number" min="2" max="14" step="1" inputmode="numeric" value="' + esc(sFull.steps) + '">' +
                '</label>' +
                '<label class="field">' +
                  '<span class="field-label">建议起点（0=自动）</span>' +
                  '<input id="pathMinLevel" type="number" min="0" step="0.1" inputmode="decimal" placeholder="例如 13.7" value="' + esc(sFull.minLevel) + '">' +
                '</label>' +
                '<label class="field">' +
                  '<span class="field-label">每首至少高多少</span>' +
                  '<input id="pathMinGap" type="number" min="0.05" step="0.05" inputmode="decimal" value="' + esc(sFull.minGap) + '">' +
                '</label>' +
                '<label class="field">' +
                  '<span class="field-label">每首最多高多少</span>' +
                  '<input id="pathMaxGap" type="number" min="0.05" step="0.05" inputmode="decimal" value="' + esc(sFull.maxGap) + '">' +
                '</label>' +
              '</div>' +
              '<div class="chain-feasibility" id="pathFeasibility" role="status"></div>' +
              '<div class="form-error" id="pathError" role="alert"></div>' +
              '<button class="ghost-btn" id="generatePath" type="submit">查看所有难点顺序 / 详细分析</button>' +
            '</form>' +
          '</div>' +
        '</details>' +
        '<section class="path-advanced-result" id="pathAdvancedSection" hidden>' +
          '<div id="pathResult" class="path-result"></div>' +
        '</section>' +
      '</section>';

    var simpleResultEl = document.getElementById('pathSimpleResult');
    var simpleForm = document.getElementById('simplePathForm');
    var simpleErrorEl = document.getElementById('simplePathError');
    var simpleButton = document.getElementById('generateSimple');
    var fullForm = document.getElementById('fullPathForm');
    var fullErrorEl = document.getElementById('pathError');
    var fullButton = document.getElementById('generatePath');
    var advancedSection = document.getElementById('pathAdvancedSection');
    var advancedResultEl = document.getElementById('pathResult');
    var advancedDetails = document.getElementById('pathAdvancedOptions');
    var pathAdvancedToggle = document.getElementById('pathAdvancedToggle');
    var simpleFeasibilityEl = document.getElementById('simplePathFeasibility');
    var fullFeasibilityEl = document.getElementById('pathFeasibility');
    var simpleToken = 0;
    var fullToken = 0;
    var lastSimpleData = null;
    var lastFullData = null;

    function syncPathForm(prefix, settings) {
      var pairs = [['Steps', 'steps'], ['MinLevel', 'minLevel'], ['MinGap', 'minGap'], ['MaxGap', 'maxGap']];
      pairs.forEach(function (pair) {
        var el = document.getElementById(prefix + pair[0]);
        if (el) el.value = settings[pair[1]];
      });
      if (prefix === 'simplePath') {
        scheduleFeasibility('simplePath', simpleFeasibilityEl);
      } else if (prefix === 'path') {
        scheduleFeasibility('path', fullFeasibilityEl);
      }
    }

    function applySimpleApiSettings(api) {
      state.pathSimpleSettings = chainSettingsFromApi(api);
      syncPathForm('simplePath', state.pathSimpleSettings);
    }

    function applyFullApiSettings(api) {
      state.pathSettings = chainSettingsFromApi(api);
      syncPathForm('path', state.pathSettings);
    }

    function recommendedFor(data) {
      return data && data.recommended ? data.recommended : chainRecommendedApi();
    }

    function suggestedFor(data, mode) {
      if (data && data.suggested) return data.suggested;
      return chainSuggestionApi(mode === 'simple' ? state.pathSimpleSettings : state.pathSettings);
    }

    function updateSimpleLengthLabel(steps) {
      var label = document.getElementById('simpleTargetCount');
      if (label) label.textContent = '共 ' + steps + ' 首（含目标）';
      var shorter = document.querySelector('#pathSimpleResult [data-chain-action="shorter"]');
      var longer = document.querySelector('#pathSimpleResult [data-chain-action="longer"]');
      if (shorter) shorter.disabled = steps <= 2;
      if (longer) longer.disabled = steps >= 14;
    }

    function removeFeedback(container) {
      if (!container) return;
      Array.prototype.forEach.call(container.querySelectorAll('.chain-feedback'), function (node) {
        node.remove();
      });
    }

    function acceptShortfall(mode) {
      var data = mode === 'simple' ? lastSimpleData : lastFullData;
      var actual = data && data.actual ? Number(data.actual.steps) : 0;
      if (!actual) return;
      if (mode === 'simple') {
        state.pathSimpleSettings.steps = actual;
        syncPathForm('simplePath', state.pathSimpleSettings);
        updateSimpleLengthLabel(actual);
        removeFeedback(simpleResultEl);
      } else {
        state.pathSettings.steps = actual;
        syncPathForm('path', state.pathSettings);
        removeFeedback(advancedResultEl);
      }
      showToast('已按 ' + actual + ' 首练');
    }

    function handleSimpleAction(action, event) {
      if (!action) return;
      if (action === 'shorter' || action === 'longer') {
        var current = Number(state.pathSimpleSettings.steps) || 10;
        var next = Math.max(2, Math.min(14, current + (action === 'longer' ? 1 : -1)));
        if (next === current) return;
        state.pathSimpleSettings.steps = next;
        syncPathForm('simplePath', state.pathSimpleSettings);
        generateSimple(false);
        return;
      }
      if (action === 'restore' || action === 'relax') {
        var api = action === 'restore'
          ? recommendedFor(lastSimpleData)
          : suggestedFor(lastSimpleData, 'simple');
        applySimpleApiSettings(api);
        generateSimple(false);
        return;
      }
      if (action === 'lower-floor') {
        var floor = chainFloorFromEvent(event);
        if (floor === null) return;
        state.pathSimpleSettings.minLevel = floor;
        syncPathForm('simplePath', state.pathSimpleSettings);
        generateSimple(false);
        return;
      }
      if (action === 'accept') acceptShortfall('simple');
    }

    function handleFullAction(action, event) {
      if (!action) return;
      if (action === 'restore' || action === 'relax') {
        var api = action === 'restore'
          ? recommendedFor(lastFullData)
          : suggestedFor(lastFullData, 'full');
        applyFullApiSettings(api);
        generateFull();
        return;
      }
      if (action === 'lower-floor') {
        var floor = chainFloorFromEvent(event);
        if (floor === null) return;
        state.pathSettings.minLevel = floor;
        syncPathForm('path', state.pathSettings);
        generateFull();
        return;
      }
      if (action === 'accept') acceptShortfall('full');
    }

    var probeTimers = { simplePath: 0, path: 0 };
    var probeSeq = { simplePath: 0, path: 0 };

    function feasibilitySuggestion(requested, suggested) {
      if (!suggested) return '';
      var bits = [];
      if (Math.abs(Number(suggested.min_level) - Number(requested.min_level)) > 0.001) {
        bits.push('起点 ' + fmtFixed(suggested.min_level, 1));
      }
      if (Math.abs(Number(suggested.min_gap) - Number(requested.min_gap)) > 0.001 ||
          Math.abs(Number(suggested.max_gap) - Number(requested.max_gap)) > 0.001) {
        bits.push('每首难度升幅 ' + fmtFixed(suggested.min_gap, 2) + '–' + fmtFixed(suggested.max_gap, 2));
      }
      if (Number(suggested.steps) !== Number(requested.steps)) {
        bits.push('目标 ' + suggested.steps + ' 首');
      }
      return bits.length ? ' 建议：' + bits.join('、') + '。' : '';
    }

    function checkFeasibility(prefix, hintEl) {
      if (!hintEl) return;
      var settings = readPathSettings(prefix, null, true);
      if (!settings) {
        hintEl.className = 'chain-feasibility';
        hintEl.textContent = '先填好合法的练几首、起点和难度升幅，再检查当前条件。';
        return;
      }
      var seq = ++probeSeq[prefix];
      hintEl.className = 'chain-feasibility is-checking';
      hintEl.textContent = '正在检查当前条件…';
      fetchJsonApi(pathChainUrl(chart, settings) + '&probe=1').then(function (result) {
        if (seq !== probeSeq[prefix] || !pageAlive(hintEl)) return;
        var data = result.data;
        if (!result.response.ok || !data || data.ok !== true) {
          throw new Error('probe failed');
        }
        var feasibility = data.feasibility || {};
        var feasible = feasibility.feasible === true;
        var actual = data.actual;
        var requested = data.requested || chainSettingsToApi(settings);
        var short = feasible && actual && Number(actual.steps) < Number(requested.steps);
        hintEl.className = 'chain-feasibility ' + (feasible && !short ? 'is-ok' : 'is-warn');
        hintEl.textContent = (data.reason || feasibility.reason || '当前条件无法预检。') +
          feasibilitySuggestion(requested, data.suggested || chainSuggestionApi(settings));
      }).catch(function () {
        if (seq !== probeSeq[prefix] || !pageAlive(hintEl)) return;
        hintEl.className = 'chain-feasibility is-warn';
        hintEl.textContent = '暂时无法预检当前条件；生成时会再尝试放宽。';
      });
    }

    function scheduleFeasibility(prefix, hintEl) {
      if (!advancedDetails || !advancedDetails.open) return;
      if (probeTimers[prefix]) clearTimeout(probeTimers[prefix]);
      probeTimers[prefix] = setTimeout(function () {
        checkFeasibility(prefix, hintEl);
      }, 300);
    }

    function chainActionFromEvent(event) {
      var el = event.target && event.target.closest
        ? event.target.closest('[data-chain-action]') : null;
      return el ? el.getAttribute('data-chain-action') : null;
    }

    function chainFloorFromEvent(event) {
      var el = event.target && event.target.closest
        ? event.target.closest('[data-chain-min-level]') : null;
      if (!el) return null;
      var value = Number(el.getAttribute('data-chain-min-level'));
      return Number.isFinite(value) ? value : null;
    }

    function localFallbackData(settings, actualSteps, message) {
      var requested = chainSettingsToApi(settings);
      var short = actualSteps < requested.steps;
      return {
        requested: requested,
        actual: { steps: actualSteps },
        relaxed: short ? [{ field: 'steps', from: requested.steps, to: actualSteps }] : [],
        reason: message + (short
          ? '条件太严，只能排到 ' + actualSteps + ' 首（含目标）。'
          : ''),
        fallback: 'whole_path',
        suggested: chainSuggestionApi(settings),
        recommended: chainRecommendedApi()
      };
    }

    function publishSimpleFallback(token, settings, isAuto) {
      if (token !== simpleToken || !pageAlive(simpleResultEl)) return;
      if (!regionChartAvailable(chart, regionMode())) {
        simpleResultEl.innerHTML = '<div class="simple-empty region-empty">' +
          regionWarningHtml(chart, regionMode()) +
          '<p>当前区域不会用本地备用算法绕过区域过滤。</p>' +
        '</div>';
        return;
      }
      try {
        var fallback = engine.findPath(chart, regionFilteredCharts(), settings);
        if (token !== simpleToken || !pageAlive(simpleResultEl)) return;
        var chain = fallbackSimpleChain(chart, settings, fallback);
        var model = simplePathModelFor(chart, chain);
        var feedback = localFallbackData(settings, model.practice.length + 1,
          '本地分段练法服务暂时不可用，已用备用方式给你一条整首练法。');
        lastSimpleData = feedback;
        renderSimplePathPlan(chart, model,
          chainFeedbackHtml(feedback, { simple: true, actualSteps: model.practice.length + 1 }), settings);
        if (!isAuto) simpleResultEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
      } catch (err) {
        if (token !== simpleToken || !pageAlive(simpleResultEl)) return;
        lastSimpleData = null;
        simpleResultEl.innerHTML = '<div class="simple-empty">' +
          '<p class="eyebrow">推荐练法</p>' +
          '<h2>暂时没找到合适的练法</h2>' +
          '<p>可以放宽条件、换一个目标，或用推荐设置重试。</p>' +
          '<div class="chain-empty-actions">' +
            '<button type="button" class="ghost-btn compact" data-chain-action="relax">放宽条件</button>' +
            '<button type="button" class="primary-btn compact" data-chain-action="restore">用推荐设置重试</button>' +
            '<a class="ghost-btn compact" href="' + chartsBackHref() + '">换一个目标</a>' +
          '</div>' +
        '</div>';
      }
    }

    function generateSimple(isAuto) {
      var settings = state.pathSimpleSettings;
      var token = ++simpleToken;
      lastSimpleData = null;
      if (simpleButton) {
        simpleButton.disabled = true;
        simpleButton.textContent = '正在找…';
      }
      if (pageAlive(simpleResultEl) && !isAuto) {
        simpleResultEl.innerHTML = '<div class="simple-loading">' +
          '<p class="eyebrow">推荐练法</p>' +
          '<h1 class="simple-loading-title">' + esc(chart.title) + '</h1>' +
          '<div class="loading-inline"><span class="spinner"></span>正在找一条适合你的练法…</div>' +
        '</div>';
      }
      fetchJsonApi(pathChainUrl(chart, settings)).then(function (result) {
        if (token !== simpleToken || !pageAlive(simpleResultEl)) return;
        var response = result.response;
        var data = result.data;
        if (data && data.code === 'region_unavailable') {
          simpleResultEl.innerHTML = '<div class="simple-empty region-empty">' +
            regionWarningHtml(chart, regionMode()) +
            '<p>' + esc(data.error || '这首歌在当前区域没有可用谱面。') + '</p>' +
          '</div>';
          return;
        }
        if (response.status === 429 || (data && data.code === 'rate_limited')) {
          simpleResultEl.innerHTML = '<div class="simple-empty"><div class="empty-icon">停</div>' +
            '<p>' + esc((data && data.error) || '请求太频繁，请稍后再试。') + '</p></div>';
          return;
        }
        if (response.ok && data && data.ok === true && Array.isArray(data.chains) && data.chains.length) {
          var chain = pickRecommendedChain(data.chains);
          if (!chain) {
            publishSimpleFallback(token, settings, isAuto);
          } else {
            var model = simplePathModelFor(chart, chain);
            var possible = Number(chain.path && chain.path.length) ||
              (model.practice.length + 1);
            lastSimpleData = data;
            renderSimplePathPlan(chart, model,
              chainFeedbackHtml(data, { simple: true, actualSteps: possible }), settings);
            if (!isAuto) simpleResultEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }
          return;
        }
        publishSimpleFallback(token, settings, isAuto);
      }).catch(function () {
        publishSimpleFallback(token, settings, isAuto);
      }).then(function () {
        if (token === simpleToken && simpleButton) {
          simpleButton.disabled = false;
          simpleButton.textContent = '更新推荐练法';
        }
      });
    }

    function fullFallback(token, settings) {
      if (token !== fullToken || !pageAlive(advancedResultEl)) return;
      if (!regionChartAvailable(chart, regionMode())) {
        advancedResultEl.innerHTML = '<div class="simple-empty region-empty">' +
          regionWarningHtml(chart, regionMode()) +
          '<p>当前区域不会用本地备用算法绕过区域过滤。</p>' +
        '</div>';
        return;
      }
      try {
        var fallback = engine.findPath(chart, regionFilteredCharts(), settings);
        if (token !== fullToken || !pageAlive(advancedResultEl)) return;
        var actualSteps = fallback.path.length;
        var feedback = localFallbackData(settings, actualSteps,
          '分段练法服务暂时不可用，已用备用整首练法。');
        lastFullData = feedback;
        renderPathResult(chart, fallback, settings);
        advancedResultEl.insertAdjacentHTML('afterbegin',
          chainFeedbackHtml(feedback, { actualSteps: actualSteps }));
      } catch (err) {
        if (token !== fullToken || !pageAlive(advancedResultEl)) return;
        lastFullData = null;
        advancedResultEl.innerHTML = '<div class="simple-empty">' +
          '<h2>暂时没法打开全部难点顺序</h2>' +
          '<p>可以放宽条件、换一个目标，或用推荐设置重试。</p>' +
          '<div class="chain-empty-actions">' +
            '<button type="button" class="ghost-btn compact" data-chain-action="relax">放宽条件</button>' +
            '<button type="button" class="primary-btn compact" data-chain-action="restore">用推荐设置重试</button>' +
            '<a class="ghost-btn compact" href="' + chartsBackHref() + '">换一个目标</a>' +
          '</div>' +
        '</div>';
      }
    }

    function generateFull() {
      if (!advancedSection || !advancedResultEl) return;
      var settings = state.pathSettings;
      var token = ++fullToken;
      lastFullData = null;
      advancedSection.hidden = false;
      advancedResultEl.innerHTML = '<div class="loading-inline"><span class="spinner"></span>正在整理全部难点顺序…</div>';
      if (fullButton) {
        fullButton.disabled = true;
        fullButton.textContent = '正在整理…';
      }
      fetchJsonApi(pathChainUrl(chart, settings)).then(function (result) {
        if (token !== fullToken || !pageAlive(advancedResultEl)) return;
        var response = result.response;
        var data = result.data;
        if (data && data.code === 'region_unavailable') {
          advancedResultEl.innerHTML = '<div class="simple-empty region-empty">' +
            regionWarningHtml(chart, regionMode()) +
            '<p>' + esc(data.error || '这首歌在当前区域没有可用谱面。') + '</p>' +
          '</div>';
          return;
        }
        if (response.status === 429 || (data && data.code === 'rate_limited')) {
          advancedResultEl.innerHTML = '<div class="simple-empty"><div class="empty-icon">停</div>' +
            '<p>' + esc((data && data.error) || '请求太频繁，请稍后再试。') + '</p></div>';
          return;
        }
        if (response.ok && data && data.ok === true && Array.isArray(data.chains) && data.chains.length) {
          lastFullData = data;
          renderMultiChainResult(chart, data, settings);
        } else {
          fullFallback(token, settings);
        }
      }).catch(function () {
        fullFallback(token, settings);
      }).then(function () {
        if (token === fullToken && fullButton) {
          fullButton.disabled = false;
          fullButton.textContent = '查看所有难点顺序 / 详细分析';
        }
        if (token === fullToken && advancedSection && pageAlive(advancedResultEl)) {
          advancedSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      });
    }

    var randomTargetBtn = document.getElementById('randomTargetBtn');
    if (randomTargetBtn) randomTargetBtn.addEventListener('click', function () { randomBoundTarget('target'); });
    if (simpleForm) {
      simpleForm.addEventListener('submit', function (event) {
        event.preventDefault();
        var settings = readPathSettings('simplePath', simpleErrorEl);
        if (!settings) return;
        state.pathSimpleSettings = settings;
        generateSimple(false);
      });
    }
    if (fullForm) {
      fullForm.addEventListener('submit', function (event) {
        event.preventDefault();
        var settings = readPathSettings('path', fullErrorEl);
        if (!settings) return;
        state.pathSettings = settings;
        generateFull();
      });
    }

    if (simpleResultEl) {
      simpleResultEl.addEventListener('click', function (event) {
        handleSimpleAction(chainActionFromEvent(event), event);
      });
    }
    if (advancedResultEl) {
      advancedResultEl.addEventListener('click', function (event) {
        handleFullAction(chainActionFromEvent(event), event);
      });
    }
    if (simpleForm) {
      simpleForm.addEventListener('input', function () {
        scheduleFeasibility('simplePath', simpleFeasibilityEl);
      });
    }
    if (fullForm) {
      fullForm.addEventListener('input', function () {
        scheduleFeasibility('path', fullFeasibilityEl);
      });
    }
    if (pathAdvancedToggle && advancedDetails) {
      pathAdvancedToggle.addEventListener('click', function () {
        var willOpen = !advancedDetails.open;
        advancedDetails.open = willOpen;
        pathAdvancedToggle.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
        if (willOpen) {
          setTimeout(function () {
            advancedDetails.scrollIntoView({ behavior: 'smooth', block: 'start' });
            var first = advancedDetails.querySelector('.advanced-form input, .advanced-form select');
            if (first) {
              try { first.focus({ preventScroll: true }); } catch (err) { first.focus(); }
            }
          }, 0);
        } else {
          pathAdvancedToggle.focus();
        }
      });
    }
    if (advancedDetails) {
      advancedDetails.addEventListener('toggle', function () {
        if (pathAdvancedToggle) {
          pathAdvancedToggle.setAttribute('aria-expanded', advancedDetails.open ? 'true' : 'false');
        }
        if (advancedDetails.open) {
          scheduleFeasibility('simplePath', simpleFeasibilityEl);
          scheduleFeasibility('path', fullFeasibilityEl);
        }
      });
    }

    generateSimple(true);
  }

  function tagChipsHtml(tags, emptyText, kind) {
    if (!tags.length) return '<span class="tag-empty">' + esc(emptyText) + '</span>';
    return tags.map(function (name) {
      return '<span class="tag-chip ' + kind + '">' + esc(name) + '</span>';
    }).join('');
  }

  function renderPathResult(target, result, settings) {
    var rows = result.path.map(function (chart, i) {
      var prev = i > 0 ? result.path[i - 1] : null;
      var isTarget = chart === target;
      var deltaPrev = prev ? signedFixed(chart.level_num - prev.level_num, 2) : '—';
      var deltaTarget = signedFixed(target.level_num - chart.level_num, 2);
      var sim = isTarget ? 1.0 : (chart._sim || 0);
      var relation = isTarget ? '目标' :
        (chart.coarse_class === target.coarse_class ? '同大致类型' : '有相同难点');
      return '<tr' + (isTarget ? ' class="is-target"' : '') + '>' +
        '<td class="num">' + (i + 1) + '</td>' +
        '<td class="title-cell"><span class="title-with-cover">' +
          coverHtml(chart.song_id, chart.title, 'cover-chain', true) +
          '<a href="' + chartLink(chart.index) + '">' + esc(chart.title) + '</a>' +
        '</span></td>' +
        '<td class="nowrap">' + esc(chart.difficulty_name) + ' / ' + esc(levelText(chart)) + '</td>' +
        '<td class="nowrap">' + regionChipsHtml(chart.regions, 'region-chips-table') + '</td>' +
        '<td class="num">' + deltaPrev + '</td>' +
        '<td class="num">' + deltaTarget + '</td>' +
        '<td class="num">' + fmtFixed(sim, 3) + '</td>' +
        '<td class="nowrap">' + relation + '</td>' +
      '</tr>';
    }).join('');

    var stepCards = result.path.map(function (chart, i) {
      var tags = engine.stepTags(target, chart);
      var isTarget = chart === target;
      var sim = isTarget ? 1.0 : (chart._sim || 0);
      return '<section class="step-card' + (isTarget ? ' target-step' : '') + '">' +
        '<div class="step-head">' +
          coverHtml(chart.song_id, chart.title, 'cover-chain', true) +
          '<span class="step-num">' + (i + 1) + '</span>' +
          '<a class="step-title" href="' + chartLink(chart.index) + '">' + esc(chart.title) + '</a>' +
          '<span class="step-meta">' + badgeHtml(chart) + ' ' + esc(levelText(chart)) +
            regionChipsHtml(chart.regions, 'region-chips-step') + '</span>' +
        '</div>' +
        '<div class="step-sub">' +
          (isTarget ? '最后的目标谱' : '和目标相似程度 ' + fmtFixed(sim, 3)) +
          ' · ' + (chart.coarse_class === target.coarse_class ? '和目标同一大类' : '大类不同，但有相同难点') +
        '</div>' +
        '<div class="tag-line">' +
          '<span class="tag-line-label">common</span>' +
          '<div class="tag-chips">' + tagChipsHtml(tags.common, '无', '共同难点') + '</div>' +
        '</div>' +
        '<div class="tag-line">' +
          '<span class="tag-line-label">较弱或缺少</span>' +
          '<div class="tag-chips">' + tagChipsHtml(tags.missing, '无', 'missing') + '</div>' +
        '</div>' +
      '</section>';
    }).join('');

    var requestedNote = result.steps !== settings.steps
      ? '（目标 ' + settings.steps + ' 首，实际 ' + result.steps + ' 首）'
      : '';

    var resultEl = document.getElementById('pathResult');
    resultEl.innerHTML =
      '<div class="result-head">' +
        '<div>' +
          '<h2 class="section-title">练习顺序</h2>' +
          '<p class="result-summary">' + result.path.length + ' 首' + requestedNote +
            ' · ' + esc(result.tierLabel) +
            ' · 平均相似程度 ' + fmtFixed(result.averageSimilarity, 3) +
            ' · 难度跨度 ' + fmtFixed(result.minGap, 2) + '–' + fmtFixed(result.maxGap, 2) +
          '</p>' +
        '</div>' +
        '<div class="result-actions">' +
          '<button type="button" class="ghost-btn" id="copyPathBtn">复制文本</button>' +
          '<button type="button" class="ghost-btn" id="downloadPathBtn">导出 .md</button>' +
        '</div>' +
      '</div>' +
      '<p class="table-hint">表格可以左右滑动，查看难度差和相似程度；点曲名打开谱面详情。</p>' +
      '<div class="table-wrap">' +
        '<table class="path-table">' +
          '<thead><tr>' +
            '<th>#</th><th>曲名</th><th>难度 / 定数</th><th>区域</th>' +
            '<th>比上一首</th><th>比目标</th><th>相似程度</th><th>为什么选它</th>' +
          '</tr></thead>' +
          '<tbody>' + rows + '</tbody>' +
        '</table>' +
      '</div>' +
      '<h2 class="section-title step-list-title">每首练什么</h2>' +
      '<div class="step-cards">' + stepCards + '</div>';

    var text = buildPathText(target, result, settings);
    var copyBtn = document.getElementById('copyPathBtn');
    var downloadBtn = document.getElementById('downloadPathBtn');

    copyBtn.addEventListener('click', function () {
      copyText(text).then(function (ok) {
        showToast(ok ? '已复制练法' : '复制失败，请长按选择文本');
      });
    });
    downloadBtn.addEventListener('click', function () {
      var blob = new Blob([text], { type: 'text/markdown;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url;
      a.download = 'maimai-path-' + target.chart_id + '-' + result.path.length + 'steps.md';
      document.body.appendChild(a);
      a.click();
      setTimeout(function () {
        URL.revokeObjectURL(url);
        a.remove();
      }, 1500);
      showToast('已导出 Markdown');
    });
  }

  function fmtSegRange(t0, t1) {
    var a = Number(t0);
    var b = Number(t1);
    if (!Number.isFinite(a) || !Number.isFinite(b)) return '—';
    return Math.round(a) + '–' + Math.round(b) + 's';
  }

  function chainStepIndex(step, target) {
    if (step.is_target) return target.index;
    var chart = chartFromApiRef(step);
    if (chart) return chart.index;
    return step.index;
  }

  function chainRowHtml(step, index, prevStep, target) {
    var isTarget = !!step.is_target;
    var levelNum = Number(step.level_num);
    var prevLevel = prevStep ? Number(prevStep.level_num) : NaN;
    var deltaPrev = prevStep && Number.isFinite(prevLevel) && Number.isFinite(levelNum)
      ? signedFixed(levelNum - prevLevel, 2) : '—';
    var targetLevel = Number(target.level_num);
    var deltaTarget = Number.isFinite(levelNum) && Number.isFinite(targetLevel)
      ? signedFixed(targetLevel - levelNum, 2) : '—';
    var similarity = isTarget ? '—' : fmtFixed(step.similarity, 3);
    var matched = '—';
    if (isTarget) matched = '目标';
    else if (step.match_segment) matched = fmtSegRange(step.match_segment.t0, step.match_segment.t1);
    var stepIndex = chainStepIndex(step, target);
    var title = esc(step.title || '');
    var titleHtml = '<span class="title-text">' + title + '</span>';
    if (stepIndex !== undefined && stepIndex !== null) {
      titleHtml = '<a href="' + chartLink(stepIndex) + '">' + title + '</a>';
    }
    return '<tr' + (isTarget ? ' class="is-target"' : '') + '>' +
      '<td class="num">' + (index + 1) + '</td>' +
      '<td class="title-cell"><span class="title-with-cover">' +
        coverHtml(step.song_id, step.title, 'cover-chain', true) + titleHtml +
      '</span></td>' +
      '<td class="nowrap">' + esc(step.difficulty_name || '—') + ' / ' + esc(levelText(step)) + '</td>' +
      '<td class="nowrap">' + regionChipsHtml(step.regions, 'region-chips-table') + '</td>' +
      '<td class="num">' + deltaPrev + '</td>' +
      '<td class="num">' + deltaTarget + '</td>' +
      '<td class="num">' + similarity + '</td>' +
      '<td class="nowrap">' + esc(matched) + '</td>' +
    '</tr>';
  }

  function renderMultiChainResult(target, data, settings) {
    var chains = Array.isArray(data.chains) ? data.chains : [];
    var resultEl = document.getElementById('pathResult');
    if (!resultEl || !chains.length) return;
    var isFallback = data.fallback === 'whole_path';
    var cards = chains.map(function (chain, ci) {
      var path = Array.isArray(chain.path) ? chain.path : [];
      var rows = path.map(function (step, i) {
        return chainRowHtml(step, i, i > 0 ? path[i - 1] : null, target);
      }).join('');
      var ranges = (chain.segments || []).map(function (seg) {
        return fmtSegRange(seg.t0, seg.t1);
      }).join(' / ');
      var rep = chain.representative || {};
      var actualSteps = Number(chain.steps || path.length);
      var requestedSteps = Number(chain.requested_steps || actualSteps);
      var stepLabel = requestedSteps && requestedSteps !== actualSteps
        ? '只能排到 ' + actualSteps + ' 首（含目标）'
        : actualSteps + ' 首（含目标）';
      var advanced = [];
      if (rep && rep.nps !== undefined) advanced.push('每秒音符数 ' + fmtFixed(rep.nps, 2));
      if (rep && rep.peak !== undefined) advanced.push('2 秒最多音符数 ' + esc(rep.peak));
      if (rep && rep.t0 !== undefined) advanced.push('代表片段 ' + fmtSegRange(rep.t0, rep.t1));
      return '<article class="chain-card">' +
        '<header class="chain-head">' +
          '<div class="chain-head-main">' +
            '<p class="eyebrow">' + (isFallback ? '整首练法' : '难点段 ' + (ci + 1) + ' / ' + chains.length) + '</p>' +
            '<h2 class="chain-title">' + esc(chain.label || (isFallback ? '整首练法' : '主要难点')) + '</h2>' +
            (isFallback ? '' :
              '<details class="advanced-data chain-advanced-data">' +
                '<summary>更多谱面数据</summary>' +
                '<p class="chain-meta">' + advanced.join(' · ') + '</p>' +
                '<p class="chain-meta chain-ranges">对应的目标段落：' + esc(ranges || '—') + '</p>' +
              '</details>') +
          '</div>' +
          '<div class="chain-stats">' +
            '<span class="chain-badge">' + esc(stepLabel) + '</span>' +
            '<span class="chain-avg">平均相似程度 ' + fmtFixed(chain.average_similarity, 3) + '</span>' +
            (data.model === 'v2' && chain.stamina_load !== undefined
              ? '<span class="chain-avg">匹配 ' + fmtFixed(chain.average_hit, 3) +
                  ' · 体力 ' + fmtFixed(chain.stamina_load, 1) +
                  ' · 拆 ' + esc(chain.session_count || 1) + ' 次</span>'
              : '') +
          '</div>' +
        '</header>' +
        '<div class="table-wrap">' +
          '<table class="path-table chain-table">' +
            '<thead><tr>' +
              '<th>顺序</th><th>曲名</th><th>难度 / 定数</th><th>区域</th>' +
              '<th>比上一首难多少</th><th>离目标差多少</th><th>相似程度</th><th>练的是哪一段</th>' +
            '</tr></thead>' +
            '<tbody>' + rows + '</tbody>' +
          '</table>' +
        '</div>' +
      '</article>';
    }).join('');
    var skipped = Array.isArray(data.skipped) ? data.skipped.length : 0;
    var requested = Number(data.requested && data.requested.steps || data.settings && data.settings.steps);
    var summary = isFallback
      ? (data.model === 'v2'
        ? '新的分段练法暂时用不了，已改用整首练法；按匹配和体力排序，最后回到目标。'
        : '按难点分段的条件太严，已改用整首练法；仍然从易到难，最后回到目标。')
      : (data.model === 'v2'
        ? '共 ' + chains.length + ' 条难点段练习顺序 · 按匹配和体力安排，最后回到目标。' +
          ((data.actual && data.actual.short_chains && data.actual.short_chains.length)
            ? ' · ' + data.actual.short_chains.length + ' 条匹配较低的路线只留更少首数' : '') +
          (skipped ? ' · ' + skipped + ' 条没有足够合适的候选' : '')
        : '共 ' + chains.length + ' 条难点段练习顺序 · 每条都从易到难，最后回到目标。' +
          (skipped ? ' · ' + skipped + ' 条没有找到可行顺序' : ''));
    var feedback = chainFeedbackHtml(data);
    var treeActions = isFallback ? '' :
      '<button type="button" class="ghost-btn" id="chainTreeBtn">难点树图</button>';
    var posterCta = isFallback ? '' :
      '<div class="chain-poster-cta">' +
        '<div class="chain-poster-copy">' +
          '<p class="eyebrow">高级版</p>' +
          '<h3>全部难点树图</h3>' +
          '<p>把全部难点段画成树。节点越大，说明和目标越接近；平时分享用页面顶部的简单练法图就好。</p>' +
        '</div>' +
        '<button type="button" class="primary-btn" id="chainTreeBtnBottom">生成难点树图 →</button>' +
      '</div>';
    resultEl.innerHTML = feedback +
      '<div class="result-head">' +
        '<div>' +
          '<p class="eyebrow">' + (isFallback ? '备用练法' : '详细分析') + '</p>' +
          '<h2 class="section-title">' + (isFallback ? '整首练法' : '全部难点顺序') + '</h2>' +
          '<p class="result-summary">' + summary + '</p>' +
        '</div>' +
        '<div class="result-actions">' +
          '<button type="button" class="ghost-btn" data-chain-action="restore">恢复推荐设置</button>' +
          treeActions +
          '<button type="button" class="ghost-btn" id="copyChainsBtn">复制全部练法</button>' +
          '<button type="button" class="ghost-btn" id="downloadChainsBtn">导出 .md</button>' +
          '<button type="button" class="ghost-btn" id="downloadRawBtn">下载原始数据</button>' +
        '</div>' +
      '</div>' +
      '<div class="chain-list">' + cards + '</div>' +
      '<details class="advanced-data method-details">' +
        '<summary>高级数据与算法说明</summary>' +
        '<p class="table-hint">匹配程度来自目标难点段与候选谱各段中最佳一段的局部比较；不是整首歌的相似程度。表格中的“练的是哪一段”就是候选谱里被选中的那一小段。</p>' +
        '<p class="path-method-note">每条顺序只约束定数递增和相邻难度升幅，不因为整首的每秒音符数（NPS）更低就排除局部相似段；所以一首难谱可以拆成多条不同难点段的练习顺序。' +
        (requested ? ' 本次目标：' + requested + ' 首（含目标）。' : '') + '</p>' +
      '</details>' + posterCta;

    var text = buildMultiChainText(target, data, settings);
    var copyBtn = document.getElementById('copyChainsBtn');
    var downloadBtn = document.getElementById('downloadChainsBtn');
    var rawBtn = document.getElementById('downloadRawBtn');
    if (copyBtn) {
      copyBtn.addEventListener('click', function () {
        copyText(text).then(function (ok) {
          showToast(ok ? '已复制全部难点顺序' : '复制失败，请长按选择文本');
        });
      });
    }
    if (downloadBtn) {
      downloadBtn.addEventListener('click', function () {
        downloadTextFile('maimai-chains-' + target.chart_id + '-' + chains.length + '.md', text);
      });
    }
    if (rawBtn) {
      rawBtn.addEventListener('click', function () {
        downloadBlobFile('maimai-chains-' + target.chart_id + '.json',
          new Blob([JSON.stringify(data, null, 2)], { type: 'application/json;charset=utf-8' }),
          '已下载原始数据');
      });
    }
    var treeBtn = document.getElementById('chainTreeBtn');
    var treeBtnBottom = document.getElementById('chainTreeBtnBottom');
    var treeBusy = false;
    function generateTreeImage() {
      if (treeBusy) return;
      if (!window.MaimaiChainTree || typeof window.MaimaiChainTree.render !== 'function') {
        showToast('图片组件没加载，刷新页面再试');
        return;
      }
      treeBusy = true;
      var buttons = [treeBtn, treeBtnBottom].filter(function (button) { return !!button; });
      var labels = buttons.map(function (button) { return button.textContent; });
      buttons.forEach(function (button) {
        button.disabled = true;
        button.textContent = '生成中…';
      });
      window.MaimaiChainTree.render(target, data).then(function (blob) {
        showImagePreview(blob, 'maimai-chain-tree-' + target.chart_id + '.png', '难点树图已生成');
      }).catch(function (err) {
        showToast('难点树图生成失败：' + ((err && err.message) || err));
      }).then(function () {
        treeBusy = false;
        buttons.forEach(function (button, index) {
          button.disabled = false;
          button.textContent = labels[index];
        });
      });
    }
    if (treeBtn) treeBtn.addEventListener('click', generateTreeImage);
    if (treeBtnBottom) treeBtnBottom.addEventListener('click', generateTreeImage);
  }

  function downloadBlobFile(filename, blob, message) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 30000);
    showToast(message || '已下载');
  }

  function fileDateStamp() {
    var now = new Date();
    function pad(n) { return n < 10 ? '0' + n : String(n); }
    return now.getFullYear() + pad(now.getMonth() + 1) + pad(now.getDate());
  }

  function safeFilePart(value, fallback) {
    var text = String(value === null || value === undefined ? '' : value)
      .replace(/[\\/:*?"<>|\s]+/g, '_')
      .replace(/^_+|_+$/g, '');
    return text.slice(0, 32) || fallback;
  }

  function showImagePreview(blob, filename, title) {
    var previousFocus = document.activeElement;
    var url = URL.createObjectURL(blob);
    var existing = document.querySelector('.image-preview-overlay');
    if (existing) existing.remove();
    var overlay = document.createElement('div');
    overlay.className = 'image-preview-overlay';
    overlay.innerHTML =
      '<div class="image-preview" role="dialog" aria-modal="true" aria-label="' + esc(title) + '">' +
        '<div class="image-preview-head">' +
          '<div>' +
            '<p class="eyebrow">LOCAL EXPORT</p>' +
            '<h3>' + esc(title) + '</h3>' +
          '</div>' +
          '<button type="button" class="ghost-btn" data-image-preview-close>关闭</button>' +
        '</div>' +
        '<div class="image-preview-body">' +
          '<img alt="' + esc(title) + '">' +
        '</div>' +
        '<div class="image-preview-foot">' +
          '<span>图片只在本机生成，不上传。手机上可长按图片保存。</span>' +
          '<div class="image-preview-actions">' +
            '<a class="primary-btn compact" id="imagePreviewSave">保存到本机</a>' +
            '<button type="button" class="ghost-btn" data-image-preview-close>关闭</button>' +
          '</div>' +
        '</div>' +
      '</div>';
    document.body.appendChild(overlay);
    document.body.classList.add('image-preview-open');
    var image = overlay.querySelector('img');
    if (image) image.src = url;
    var save = overlay.querySelector('#imagePreviewSave');
    if (save) {
      save.href = url;
      save.download = filename;
    }
    function closePreview() {
      document.removeEventListener('keydown', onKey);
      document.body.classList.remove('image-preview-open');
      if (url) URL.revokeObjectURL(url);
      overlay.remove();
      if (previousFocus && typeof previousFocus.focus === 'function') {
        try { previousFocus.focus(); } catch (err) { /* ignore */ }
      }
    }
    function onKey(event) {
      if (event.key === 'Escape') closePreview();
    }
    overlay.addEventListener('click', function (event) {
      if (event.target === overlay || (event.target.closest && event.target.closest('[data-image-preview-close]'))) {
        closePreview();
      }
    });
    document.addEventListener('keydown', onKey);
    var closeButton = overlay.querySelector('[data-image-preview-close]');
    if (closeButton) setTimeout(function () { closeButton.focus(); }, 0);
  }

  function downloadTextFile(filename, text) {
    downloadBlobFile(filename, new Blob([text], { type: 'text/markdown;charset=utf-8' }), '已导出 Markdown');
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(
        function () { return true; },
        function () { return fallbackCopy(text); }
      );
    }
    return Promise.resolve(fallbackCopy(text));
  }

  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.top = '0';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (err) { ok = false; }
    ta.remove();
    return ok;
  }

  function buildPathText(target, result, settings) {
    var lines = [];
    lines.push('# 训练路径：' + mdEscape(target.title));
    lines.push('');
    lines.push('> 目标：`' + target.title + '`，' + target.difficulty_name + ' ' +
      levelText(target) + '，chart_id `' + target.chart_id + '`。');
    lines.push('> 路径为**从简单到难**，最后一步是目标曲；由舞萌链路的本地算法生成。');
    lines.push('');
    lines.push('## 1. 目标诊断');
    lines.push('');
    lines.push('| 项目 | 值 |');
    lines.push('|---|---|');
    lines.push('| 曲名 | ' + mdEscape(target.title) + ' |');
    lines.push('| song_id / chart_id | ' + target.song_id + ' / ' + target.chart_id + ' |');
    lines.push('| 难度 | ' + target.difficulty_name + '（难度 ' + target.difficulty +
      '，定数 ' + levelText(target) + '） |');
    lines.push('| BPM | ' + fmtBpm(target.bpm_max) + ' |');
    lines.push('| 物量 | ' + target.total_notes + ' |');
    lines.push('| 时长 / notes/sec | ' + fmtFixed(target.duration, 1) + ' 秒 / ' +
      fmtFixed(target.notes_per_sec, 2) + ' |');
    lines.push('| 2 秒内最多音符 | ' + target.peak_density_2s + ' |');
    lines.push('| 大致类型 | ' + target.coarse_class + ' |');
    lines.push('| tap/hold/slide/touch/break | ' + target.tap + ' / ' + target.hold +
      ' / ' + target.slide + ' / ' + target.touch + ' / ' + target.break + ' |');
    lines.push('');
    lines.push('### 具体难点 Top 15');
    lines.push('');
    lines.push('| 具体难点 | 强度 |');
    lines.push('|---|---:|');
    engine.topFineTags(target, 15).forEach(function (entry) {
      lines.push('| ' + mdEscape(entry.name) + ' | ' + fmtFixed(entry.value, 3) + ' |');
    });
    lines.push('');
    lines.push('## 2. 从简到难训练序列（' + result.path.length + ' 步）');
    lines.push('');
    lines.push('| # | 曲名 | 难度 / 定数 | 与上一步 Δ定数 | 与目标 Δ定数 | 相似度 | 关联方式 |');
    lines.push('|---:|---|---|---:|---:|---:|---|');
    result.path.forEach(function (chart, i) {
      var prev = i > 0 ? result.path[i - 1] : null;
      var isTarget = chart === target;
      var sim = isTarget ? 1.0 : (chart._sim || 0);
      var relation = isTarget ? '目标' :
        (chart.coarse_class === target.coarse_class ? '同大致类型' : '有相同难点');
      lines.push('| ' + (i + 1) + ' | ' + mdEscape(chart.title) + ' | ' +
        chart.difficulty_name + ' / ' + levelText(chart) + ' | ' +
        (prev ? signedFixed(chart.level_num - prev.level_num, 2) : '—') + ' | ' +
        signedFixed(target.level_num - chart.level_num, 2) + ' | ' +
        fmtFixed(sim, 3) + ' | ' + relation + ' |');
    });
    lines.push('');
    lines.push('> 候选约束：' + result.tierLabel + '。相似度 = 0.85 × 加权余弦 + 0.15 × ' +
      'active_tags Jaccard；强度惩罚与 step gap 规则均与 maimai_lens/chain.py 一致。');
    lines.push('> 实际步长约束：' + fmtFixed(result.minGap, 2) + '–' + fmtFixed(result.maxGap, 2) +
      '；平均相似度（不含目标）：' + fmtFixed(result.averageSimilarity, 3) + '。');
    lines.push('');
    lines.push('## 3. 每一步练什么');
    lines.push('');
    result.path.forEach(function (chart, i) {
      var tags = engine.stepTags(target, chart);
      var isTarget = chart === target;
      lines.push('### 第 ' + (i + 1) + ' 步' + (isTarget ? '（目标）' : '') + '：' + chart.title +
        '（' + chart.difficulty_name + ' ' + levelText(chart) + '）');
      lines.push('');
      if (!isTarget) {
        lines.push('- 与目标相似度：' + fmtFixed(chart._sim || 0, 3) + '；与目标 Δ定数：' +
          signedFixed(target.level_num - chart.level_num, 2) + '。');
      } else {
        lines.push('- 这是目标谱，前面各步的主要难点都围绕它。');
      }
      lines.push('- common tags：' + (tags.common.length ? tags.common.join('、') : '—'));
      lines.push('- 缺失/较弱 tags：' + (tags.missing.length ? tags.missing.join('、') : '—'));
      lines.push('- 大致类型：' + chart.coarse_class + '；和目标同一大类：' +
        (chart.coarse_class === target.coarse_class ? '是' : '否（靠具体难点关联）'));
      lines.push('');
    });
    lines.push('## 4. 说明');
    lines.push('');
    lines.push('- 练几首：' + settings.steps + ' 首，实际 ' + result.steps + ' 首（含目标）。');
    lines.push('- 最低定数：' + settings.minLevel + '。');
    lines.push('- 数据来源：本地谱面数据；谱面与音乐版权归 SEGA 所有，本工具仅供个人学习。');
    lines.push('');
    return lines.join('\n');
  }

  function buildMultiChainText(target, data, settings) {
    var chains = Array.isArray(data.chains) ? data.chains : [];
    var lines = [];
    lines.push('# 拆难点分段练法：' + mdEscape(target.title));
    lines.push('');
    lines.push('> 目标：`' + target.title + '`，' + target.difficulty_name + ' ' +
      levelText(target) + '，chart_id `' + target.chart_id + '`。');
    lines.push('> 先把目标拆成不相近难点段，再到更简单的谱面里匹配局部相似段；每条链都从简到难，最后回到目标。');
    lines.push('');
    chains.forEach(function (chain, ci) {
      var path = Array.isArray(chain.path) ? chain.path : [];
      var rep = chain.representative || {};
      var ranges = (chain.segments || []).map(function (seg) {
        return fmtSegRange(seg.t0, seg.t1);
      }).join(' / ');
      lines.push('## 难点 ' + (ci + 1) + '：' + mdEscape(chain.label || '难点'));
      lines.push('');
      if (chain.tags && chain.tags.length) {
        lines.push('- 难点：' + chain.tags.map(function (tag) {
          return mdEscape(tag.name) + ' ' + fmtFixed(tag.value, 2);
        }).join('、'));
      }
      lines.push('- 代表片段：' + fmtSegRange(rep.t0, rep.t1) +
        (rep.nps !== undefined ? '，每秒音符数（NPS）' + fmtFixed(rep.nps, 2) : '') +
        (rep.peak !== undefined ? '，2s 峰值 ' + rep.peak : ''));
      lines.push('- 相近难点目标段：' + (ranges || '—'));
      lines.push('- 实际首数：' + (chain.steps || path.length) + '（含目标）；相似程度：' +
        fmtFixed(chain.average_similarity, 3));
      lines.push('');
      lines.push('| # | 曲名 | 难度 / 定数 | 与上一步 Δ定数 | 与目标 Δ定数 | 相似程度 | 匹配段 |');
      lines.push('|---:|---|---|---:|---:|---:|---|');
      path.forEach(function (step, i) {
        var prev = i > 0 ? path[i - 1] : null;
        var isTarget = !!step.is_target;
        var sim = isTarget ? '—' : fmtFixed(step.similarity, 3);
        var match = isTarget ? '目标' : (step.match_segment
          ? fmtSegRange(step.match_segment.t0, step.match_segment.t1) : '—');
        lines.push('| ' + (i + 1) + ' | ' + mdEscape(step.title || '') + ' | ' +
          (step.difficulty_name || '—') + ' / ' + levelText(step) + ' | ' +
          (prev ? signedFixed(Number(step.level_num) - Number(prev.level_num), 2) : '—') + ' | ' +
          signedFixed(Number(target.level_num) - Number(step.level_num), 2) + ' | ' +
          sim + ' | ' + match + ' |');
      });
      lines.push('');
    });
    lines.push('## 说明');
    lines.push('');
    lines.push('- 相似度：目标难点段和候选谱 8 个等分段里最像的一段，按具体难点的强度加权计算；' +
      '它不是整首的相似度。');
    lines.push('- 每条链只约束定数递增和相邻 gap，不因为候选谱整首的 BPM / 每秒音符数更低就剔除局部相似段。');
    lines.push('- 生成参数：练几首 ' + (settings && settings.steps) + '，最低定数 ' +
      (settings && settings.minLevel) + '，gap ' + (settings && settings.minGap) + '–' +
      (settings && settings.maxGap) + '。');
    lines.push('- 数据来源：本地谱面数据和分段索引；谱面与音乐版权归 SEGA 所有，仅供个人学习。');
    lines.push('');
    return lines.join('\n');
  }

  // ---------------------------------------------------------- breakdown

  function defaultFocusTags(segments) {
    var best = new Map();
    segments.forEach(function (seg, si) {
      (seg.tags || []).forEach(function (tag, ti) {
        if (!tag || !tag.tag) return;
        var strength = Number(tag.strength) || 0;
        var current = best.get(tag.tag);
        if (!current) {
          best.set(tag.tag, { tag: tag.tag, strength: strength, first: si * 100 + ti });
        } else if (strength > current.strength) {
          current.strength = strength;
        }
      });
    });
    var list = [];
    best.forEach(function (entry) { list.push(entry); });
    list.sort(function (a, b) {
      if (b.strength !== a.strength) return b.strength - a.strength;
      return a.first - b.first;
    });
    return list.slice(0, 3).map(function (entry) { return entry.tag; });
  }

  function segmentTableHtml(segments, selected) {
    var rows = segments.map(function (seg) {
      var chips = (seg.tags || []).map(function (tag) {
        var on = selected.has(tag.tag);
        return '<button type="button" class="segment-chip' + (on ? ' selected' : '') + '" ' +
          'data-tag="' + esc(tag.tag) + '" aria-pressed="' + (on ? 'true' : 'false') + '" ' +
          'title="strength ' + fmtFixed(tag.strength, 2) + '">' + esc(tag.tag) + '</button>';
      }).join('');
      return '<tr>' +
        '<td class="seg-time">' + fmtFixed(seg.t0, 1) + '–' + fmtFixed(seg.t1, 1) + 's</td>' +
        '<td class="seg-nps">' + fmtFixed(seg.nps, 2) + '</td>' +
        '<td class="seg-peak">' + esc(dashValue(seg.peak)) + '</td>' +
        '<td class="seg-tags"><div class="segment-tags">' +
          (chips || '<span class="tag-empty">—</span>') +
        '</div></td>' +
      '</tr>';
    }).join('');
    return '<div class="segment-table-wrap">' +
      '<table class="segment-table">' +
        '<thead><tr>' +
          '<th>时间</th><th class="seg-nps">每秒音符数</th><th class="seg-peak">2 秒最多音符</th>' +
          '<th>Top 标签</th>' +
        '</tr></thead>' +
        '<tbody>' + rows + '</tbody>' +
      '</table>' +
    '</div>';
  }

  function focusChainHtml(chart, data) {
    var steps = Array.isArray(data.steps) ? data.steps : [];
    var regionNote = data.region_limited
      ? '<div class="region-limit-note">' + esc(data.reason || '当前区域可用谱面不足。') +
          '<span class="region-limit-actions">' + (data.region && data.region !== 'all'
            ? REGION_FILTER_MODES.filter(function (code) { return code !== data.region; }).map(function (code) {
                return '<button type="button" class="ghost-btn compact" data-region-action="' + code + '">切到' +
                  esc(REGION_MODE_LABELS[code]) + '</button>';
              }).join('')
            : '') + '</span></div>'
      : '';
    if (!steps.length) {
      return regionNote + '<p class="muted">没有找到合适的难点顺序，可以换一个难度起点或换几个难点再试。</p>';
    }
    var rows = steps.map(function (step) {
      var isTarget = String(step.chart_id) === String(chart.chart_id);
      var ach = step.ach === null || step.ach === undefined ? null : fmtFixed(step.ach, 4) + '%';
      var pc = step.pc === null || step.pc === undefined ? null : 'PC ' + step.pc;
      var achPc = [ach, pc].filter(Boolean).join(' · ') || '—';
      return '<tr class="focus-row' + (isTarget ? ' is-target' : '') + '" tabindex="0" role="link" ' +
        'data-chart-id="' + esc(step.chart_id) + '" ' +
        'data-song-id="' + esc(step.song_id) + '" ' +
        'data-difficulty="' + esc(step.difficulty_name) + '">' +
        '<td class="focus-title-cell"><span class="title-with-cover">' +
          coverHtml(step.song_id, step.title, 'cover-chain', true) +
          '<span class="focus-title-text">' +
            '<span class="focus-title">' + esc(step.title) + '</span>' +
            difficultyBadgeHtml(step.difficulty_name) +
            regionChipsHtml(step.regions, 'region-chips-inline') +
          '</span>' +
        '</span></td>' +
        '<td class="num">' + fmtFixed(step.level, 1) + '</td>' +
        '<td class="num">' + fmtFixed(step.sim, 3) + '</td>' +
        '<td class="num focus-ach">' + esc(achPc) + '</td>' +
      '</tr>';
    }).join('');
    return regionNote +
      '<div class="focus-result-head">' +
        '<h3 class="focus-heading">只练这些难点的顺序</h3>' +
        '<span class="analysis-count">' + steps.length + ' 首 · 从易到难</span>' +
      '</div>' +
      '<div class="focus-table-wrap">' +
        '<table class="focus-table">' +
          '<thead><tr>' +
            '<th>谱名</th><th class="num">定数</th><th class="num">像不像</th>' +
            '<th class="num">你的达成率 / PC</th>' +
          '</tr></thead>' +
          '<tbody>' + rows + '</tbody>' +
        '</table>' +
      '</div>' +
      '<p class="table-hint">点击任意一行查看谱面详情。</p>';
  }

  function focusFloorValues(chart) {
    var level = Number(chart && chart.level_num);
    if (!Number.isFinite(level) || level <= 0) level = 14;
    var base = Math.max(1, Math.min(13, Math.round((level - 1) * 10) / 10));
    var values = [base, Math.min(13.5, base + 0.5), Math.max(1, base - 0.5)];
    var out = [];
    values.forEach(function (v) {
      var text = v.toFixed(1);
      if (out.indexOf(text) < 0) out.push(text);
    });
    return out;
  }

  function renderBreakdown(chart, data) {
    var resultEl = document.getElementById('breakdownResult');
    if (!resultEl) return;
    var segments = Array.isArray(data.segments) ? data.segments : [];
    if (!segments.length) {
      resultEl.innerHTML = '<p class="muted">没有分段数据。</p>';
      return;
    }
    var selected = new Set(defaultFocusTags(segments));
    var selectedText = selected.size
      ? '已选难点：' + Array.from(selected).join('、')
      : '至少选一个难点';
    var floors = focusFloorValues(chart);
    var floorOptions = floors.map(function (v, index) {
      return '<option value="' + v + '"' + (index === 0 ? ' selected' : '') + '>' + v + '</option>';
    }).join('');
    var maxDropOptions = ['0.6', '0.8', '1.0'].map(function (v) {
      return '<option value="' + v + '"' + (v === '0.8' ? ' selected' : '') + '>' + v + '</option>';
    }).join('');
    resultEl.innerHTML =
      '<p class="breakdown-summary">把这首歌拆成 ' + segments.length +
        ' 段，默认选了最突出的 ' + selected.size + ' 个难点，点一下可以取消或换别的。</p>' +
      segmentTableHtml(segments, selected) +
      '<div class="focus-controls">' +
        '<p class="focus-selected" id="focusSelected">' + esc(selectedText) + '</p>' +
        '<div class="focus-control-fields">' +
          '<label class="field"><span class="field-label">建议起点（0=自动）</span>' +
            '<select id="focusFloor">' + floorOptions + '</select></label>' +
          '<label class="field"><span class="field-label">每首最多高多少</span>' +
            '<select id="focusMaxDrop">' + maxDropOptions + '</select></label>' +
        '</div>' +
        '<button type="button" class="primary-btn wide" id="focusBtn"' +
          (selected.size === 0 ? ' disabled' : '') + '>只练这些难点</button>' +
      '</div>' +
      '<div id="focusResult" class="focus-result"></div>';

    var focusBtn = resultEl.querySelector('#focusBtn');
    var focusSelected = resultEl.querySelector('#focusSelected');
    var focusResult = resultEl.querySelector('#focusResult');
    var floorSelect = resultEl.querySelector('#focusFloor');
    var maxDropSelect = resultEl.querySelector('#focusMaxDrop');

    function clearFocusResult() {
      focusRequestSeq++;
      if (focusResult) focusResult.innerHTML = '';
    }

    function syncSelectionUi() {
      var chips = resultEl.querySelectorAll('.segment-chip');
      for (var i = 0; i < chips.length; i++) {
        var on = selected.has(chips[i].getAttribute('data-tag'));
        chips[i].classList.toggle('selected', on);
        chips[i].setAttribute('aria-pressed', on ? 'true' : 'false');
      }
      if (focusSelected) {
        focusSelected.textContent = selected.size
          ? '已选难点：' + Array.from(selected).join('、')
          : '至少选一个难点';
      }
      if (focusBtn) focusBtn.disabled = selected.size === 0;
    }

    resultEl.onclick = function (event) {
      var chip = event.target.closest('.segment-chip');
      if (chip) {
        var tag = chip.getAttribute('data-tag');
        if (selected.has(tag)) selected.delete(tag);
        else selected.add(tag);
        syncSelectionUi();
        clearFocusResult();
        return;
      }
      var row = event.target.closest('tr.focus-row');
      if (row) {
        var chartForRow = chartFromRowElement(row);
        if (!chartForRow) {
          showToast('谱面库里找不到');
          return;
        }
        location.hash = chartLink(chartForRow.index);
      }
    };
    resultEl.onkeydown = function (event) {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      var row = event.target.closest('tr.focus-row');
      if (!row) return;
      event.preventDefault();
      var chartForRow = chartFromRowElement(row);
      if (!chartForRow) {
        showToast('谱面库里找不到');
        return;
      }
      location.hash = chartLink(chartForRow.index);
    };
    if (focusBtn) {
      focusBtn.addEventListener('click', function () {
        requestFocus(chart, resultEl, selected);
      });
    }
    [floorSelect, maxDropSelect].forEach(function (select) {
      if (select) select.addEventListener('change', clearFocusResult);
    });
  }

  function requestFocus(chart, resultEl, selected) {
    var focusResult = resultEl.querySelector('#focusResult');
    var floorSelect = resultEl.querySelector('#focusFloor');
    var maxDropSelect = resultEl.querySelector('#focusMaxDrop');
    if (!focusResult || !floorSelect || !maxDropSelect || selected.size === 0) return;
    var seq = ++focusRequestSeq;
    focusResult.innerHTML =
      '<div class="loading-inline"><span class="spinner"></span>正在找只练这个难点的顺序…</div>';
    var url = '/api/focus?chart_id=' + encodeURIComponent(chart.chart_id) +
      '&region=' + encodeURIComponent(regionMode()) +
      '&focus_tags=' + encodeURIComponent(Array.from(selected).join(',')) +
      '&floor=' + encodeURIComponent(floorSelect.value) +
      '&max_drop=' + encodeURIComponent(maxDropSelect.value) +
      '&min_focus=0.3&beta=0.3&max_steps=12';
    fetchJsonApi(url).then(function (result) {
      if (!pageAlive(focusResult) || seq !== focusRequestSeq) return;
      var response = result.response;
      var data = result.data;
      if (response.ok && data && data.ok === true) {
        focusResult.innerHTML = focusChainHtml(chart, data);
        return;
      }
      if (data && data.ok === false) {
        focusResult.innerHTML = apiErrorCardHtml(data.error || ('HTTP ' + response.status));
        return;
      }
      focusResult.innerHTML = localServiceCardHtml();
    }).catch(function () {
      if (!pageAlive(focusResult) || seq !== focusRequestSeq) return;
      focusResult.innerHTML = localServiceCardHtml();
    });
  }

  function loadBreakdown(chart) {
    var button = document.getElementById('breakdownBtn');
    var resultEl = document.getElementById('breakdownResult');
    if (!resultEl) return;
    var seq = ++breakdownRequestSeq;
    focusRequestSeq++;
    if (button) {
      button.disabled = true;
      button.textContent = '正在看各段…';
    }
    resultEl.innerHTML =
      '<div class="loading-inline"><span class="spinner"></span>正在看各段难点…</div>';
    var url = '/api/breakdown?chart_id=' + encodeURIComponent(chart.chart_id) +
      '&region=' + encodeURIComponent(regionMode()) + '&segments=8';
    fetchJsonApi(url).then(function (result) {
      if (!pageAlive(resultEl) || seq !== breakdownRequestSeq) return;
      var response = result.response;
      var data = result.data;
      if (response.ok && data && data.ok === true) {
        renderBreakdown(chart, data);
      } else if (data && data.ok === false) {
        resultEl.innerHTML = apiErrorCardHtml(data.error || ('HTTP ' + response.status));
      } else {
        resultEl.innerHTML = localServiceCardHtml();
      }
      if (pageAlive(button)) {
        button.disabled = false;
        button.textContent = '查看各段难点';
      }
    }).catch(function () {
      if (!pageAlive(resultEl) || seq !== breakdownRequestSeq) return;
      resultEl.innerHTML = localServiceCardHtml();
      if (pageAlive(button)) {
        button.disabled = false;
        button.textContent = '查看各段难点';
      }
    });
  }

  // ------------------------------------------------------------- analysis

  function apiErrorCardHtml(message) {
    return '<div class="service-need-card">' +
      '<h2>读取失败</h2>' +
      '<p class="b50-notice error">' + esc(message) + '</p>' +
    '</div>';
  }

  function analysisEmptyCardHtml(message) {
    return '<div class="analysis-account-row">' +
        '<span class="analysis-account-badge">当前账号</span>' +
        '<span class="analysis-player-name missing">暂无玩家数据</span>' +
      '</div>' +
      '<div class="service-need-card">' +
      '<h2>暂无分析数据</h2>' +
      '<p class="b50-notice">' + esc(message) + '</p>' +
      '<p class="muted">先到 B50 页扫码绑定，再回来看分析。</p>' +
      '<p><a class="ghost-btn compact" href="#/b50">去绑定 B50</a></p>' +
    '</div>';
  }

  function analysisTagEmptyText(data, kind) {
    var scopeCount = Number(data.tag_scope_count) || 0;
    var eligible = Number(data.tag_eligible) || 0;
    var minSamples = Number(data.tag_min_samples) || 5;
    if (!scopeCount) return '这个筛选里没有可统计的谱面。';
    if (!eligible) return '这个筛选里，没有哪个难点达到 ' + fmtInt(minSamples) + ' 首成绩。';
    if (kind === 'weak') return '这个筛选里没有明显弱项；每个难点都不低于同谱面全服平均。';
    return '这个筛选里没有明显强项；每个难点都不高于同谱面全服平均。';
  }

  function analysisTagRowHtml(item) {
    var res = Number(item.res);
    var tone = res < 0 ? 'negative' : res > 0 ? 'positive' : '';
    var avgText = item.avg === null || item.avg === undefined ? '—' : fmtFixed(item.avg, 2) + '%';
    return '<div class="tag-stat-row">' +
      '<div class="tag-stat-head">' +
        '<span class="tag-stat-name">' + esc(item.tag) + '</span>' +
        '<span class="tag-stat-res ' + tone + '">差值 ' + signedFixed(item.res, 2) + '</span>' +
      '</div>' +
      '<div class="tag-stat-detail">' +
        '<span>平均 ' + esc(avgText) + '</span>' +
        '<span>影响力 ' + fmtFixed(item.weight, 1) + '</span>' +
        '<span>首数 ' + fmtInt(item.count) + '</span>' +
      '</div>' +
    '</div>';
  }

  function analysisTagListHtml(list) {
    if (!list || !list.length) return '';
    var top = list.slice(0, 8);
    var rest = list.slice(8);
    var html = '<div class="tag-stat-list">' + top.map(analysisTagRowHtml).join('') + '</div>';
    if (rest.length) {
      html += '<details class="analysis-tag-more"><summary>展开其余 ' + fmtInt(rest.length) + ' 个难点</summary>' +
        '<div class="tag-stat-list">' + rest.map(analysisTagRowHtml).join('') + '</div></details>';
    }
    return html;
  }

  function analysisScopeLabel(data) {
    return data.tag_scope === 'all' ? '全成绩' : '定数 ≥' + fmtFixed(data.level_min, 1);
  }

  function analysisAccountHtml(data) {
    var name = data.user && data.user.name ? String(data.user.name) : '';
    return '<div class="analysis-account-row">' +
      '<span class="analysis-account-badge">当前账号</span>' +
      (name
        ? '<strong class="analysis-player-name">' + esc(name) + '</strong>'
        : '<span class="analysis-player-name missing">还没读到玩家名</span>') +
      '<span class="analysis-account-note">只统计当前账号</span>' +
    '</div>';
  }

  function analysisScopeHtml(data) {
    var total = data.count_total !== undefined ? data.count_total : data.count;
    var filtered = Number(data.count_filtered) || 0;
    var level = fmtFixed(data.level_min, 1);
    var tagScope = data.tag_scope === 'all' ? 'all' : 'filtered';
    var tagCount = Number(data.tag_scope_count) || 0;
    var minSamples = Number(data.tag_min_samples) || 5;
    var lowSample = Number(data.tag_low_sample) || 0;
    var lowText = lowSample ? '；这次有 ' + fmtInt(lowSample) + ' 个难点不够 ' + fmtInt(minSamples) + ' 首，没参与排名' : '';
    return '<div class="analysis-scope-grid">' +
      '<div class="analysis-scope-card">' +
        '<span class="analysis-scope-kicker">全部成绩</span>' +
        '<b>' + fmtInt(total) + ' 条</b>' +
        '<small>未按定数筛选</small>' +
      '</div>' +
      '<div class="analysis-scope-card">' +
        '<span class="analysis-scope-kicker">定数 ≥' + esc(level) + '</span>' +
        '<b>' + fmtInt(filtered) + ' 条</b>' +
        '<small>用于成绩分类</small>' +
      '</div>' +
      '<div class="analysis-scope-card analysis-scope-card-switch">' +
        '<span class="analysis-scope-kicker">强弱项范围 ' +
          '<button type="button" class="analysis-term-help" data-analysis-term="tag_scope" ' +
            'aria-label="解释：强弱项范围" aria-haspopup="dialog" aria-expanded="false">?</button></span>' +
        '<div class="analysis-scope-toggle" role="group" aria-label="弱项和强项的统计范围">' +
          '<button type="button" class="analysis-scope-btn' + (tagScope === 'filtered' ? ' active' : '') +
            '" data-analysis-tag-scope="filtered" aria-pressed="' + (tagScope === 'filtered' ? 'true' : 'false') +
            '">和成绩分类一致</button>' +
          '<button type="button" class="analysis-scope-btn' + (tagScope === 'all' ? ' active' : '') +
            '" data-analysis-tag-scope="all" aria-pressed="' + (tagScope === 'all' ? 'true' : 'false') +
            '">全成绩</button>' +
        '</div>' +
        '<small>弱项/强项当前：' + esc(analysisScopeLabel(data)) + ' · ' + fmtInt(tagCount) + ' 首</small>' +
      '</div>' +
    '</div>' +
    '<div class="analysis-scope-note">' +
      '<span>每个难点至少 ' + fmtInt(minSamples) + ' 首成绩才参与排名' + esc(lowText) + '。</span>' +
      '<button type="button" class="ghost-btn compact analysis-terms-btn" data-analysis-terms ' +
        'aria-haspopup="dialog">这些词是什么意思？</button>' +
    '</div>';
  }

  function analysisStuckRowHtml(row) {
    var chart = chartFromApiRef({
      chart_id: row.chart_id,
      song_id: row.song_id,
      difficulty: row.difficulty
    });
    var coverId = chart ? chart.song_id : row.song_id;
    var achText = row.ach === null || row.ach === undefined ? '—' :
      fmtFixed(row.ach, 4) + '%';
    var relText = row.rel_ach === null || row.rel_ach === undefined ? '—' :
      signedFixed(row.rel_ach, 2);
    var relClass = Number(row.rel_ach) < 0 ? ' negative' : '';
    return '<button type="button" class="stuck-row" ' +
      'data-chart-id="' + esc(row.chart_id) + '" ' +
      'data-song-id="' + esc(row.song_id) + '" ' +
      'data-difficulty="' + esc(row.difficulty) + '">' +
      coverHtml(coverId, row.title, 'cover-list') +
      '<span class="stuck-main">' +
        '<span class="stuck-title">' + esc(row.title) + '</span>' +
        '<span class="stuck-meta">' +
          difficultyBadgeHtml(row.difficulty) +
          '<span class="stuck-level">' + fmtFixed(row.level, 1) + '</span>' +
        '</span>' +
        '<span class="stuck-metrics">' +
          '<span class="stuck-metric">达成 <b>' + esc(achText) + '</b></span>' +
          '<span class="stuck-metric' + relClass + '">比全服平均 <b>' + esc(relText) + '</b></span>' +
          '<span class="stuck-metric">PC <b>' + esc(dashValue(row.pc)) + '</b></span>' +
        '</span>' +
      '</span>' +
    '</button>';
  }

  function analysisPracticeLinksHtml(chart) {
    if (!chart) return '';
    return '<a class="practice-link" href="' + chartLink(chart.index) + '">谱面</a>' +
      '<a class="practice-link" href="#/path/' + chart.index + '">练法</a>';
  }

  function analysisPracticeChartHtml(item, mode) {
    var chart = chartFromApiRef({
      chart_id: item.chart_id,
      song_id: item.song_id,
      difficulty_name: item.difficulty_name,
      difficulty: item.difficulty
    });
    var title = chart
      ? '<a href="' + chartLink(chart.index) + '">' + esc(item.title) + '</a>'
      : esc(item.title);
    var shared = Array.isArray(item.shared_tags) ? item.shared_tags : [];
    var sharedText = shared.length ? shared.slice(0, 3).join(' / ') : '相近难点';
    var reason = (mode === 'config' ? '匹配难点：' : '相近难点：') + sharedText;
    if (mode !== 'config' && item.level_gap !== undefined && item.level_gap !== null) {
      reason += '；低 ' + fmtFixed(item.level_gap, 1) + ' 定数';
    }
    var links = analysisPracticeLinksHtml(chart);
    return '<div class="practice-chart-row">' +
      '<div class="practice-chart-main">' +
        '<div class="practice-chart-title">' + title + '</div>' +
        '<div class="practice-chart-meta">' +
          difficultyBadgeHtml(item.difficulty_name || item.difficulty) +
          '<span class="stuck-level">' + fmtFixed(item.level_num !== undefined ? item.level_num : item.level, 1) + '</span>' +
          '<span class="practice-why">' + esc(reason) + '</span>' +
        '</div>' +
      '</div>' +
      (links ? '<div class="practice-chart-links">' + links + '</div>' : '') +
    '</div>';
  }

  function analysisTargetGuideCardHtml(row) {
    var chart = chartFromApiRef({
      chart_id: row.chart_id,
      song_id: row.song_id,
      difficulty: row.difficulty
    });
    var title = chart
      ? '<a href="' + chartLink(chart.index) + '">' + esc(row.title) + '</a>'
      : esc(row.title);
    var topTags = Array.isArray(row.top_tags) ? row.top_tags.slice(0, 5) : [];
    var practice = Array.isArray(row.practice) ? row.practice : [];
    var practiceHtml = practice.map(function (item) {
      return analysisPracticeChartHtml(item, 'target');
    }).join('');
    var note = row.practice_note || (practice.length ? '' : '暂时没有合适的下位谱');
    var achText = row.ach === null || row.ach === undefined ? '—' : fmtFixed(row.ach, 2) + '%';
    var relText = row.rel_ach === null || row.rel_ach === undefined ? '—' : signedFixed(row.rel_ach, 2);
    return '<article class="practice-target-card">' +
      '<div class="practice-target-head">' +
        '<div class="practice-target-title-wrap">' +
          '<strong class="practice-target-title">' + title + '</strong>' +
          '<div class="practice-target-meta">' +
            difficultyBadgeHtml(row.difficulty) +
            '<span class="stuck-level">' + fmtFixed(row.level, 1) + '</span>' +
          '</div>' +
        '</div>' +
        '<div class="practice-target-metrics">达成 ' + esc(achText) +
          ' · 比全服平均 ' + esc(relText) + ' · PC ' + esc(dashValue(row.pc)) + '</div>' +
      '</div>' +
      (topTags.length
        ? '<div class="practice-target-config"><span>目标主要难点</span>' +
            topTags.map(function (tag) { return '<em>' + esc(tag) + '</em>'; }).join('') +
          '</div>'
        : '') +
      (practiceHtml ? '<div class="practice-target-list">' + practiceHtml + '</div>' : '') +
      (note ? '<p class="practice-note">' + esc(note) + '</p>' : '') +
    '</article>';
  }

  function analysisPracticeSectionHtml(kind, rows, totalCount) {
    var list = Array.isArray(rows) ? rows : [];
    var top = list.slice(0, 5);
    var rest = list.slice(5);
    var total = Number(totalCount) || 0;
    var title = kind === 'true' ? '真卡点 · 下位练习' : '没练 · 下位练习';
    var anchor = kind === 'true' ? 'analysisGuideTrue' : 'analysisGuideNoPractice';
    var subtitle = kind === 'true'
      ? '达成率低于同谱面全服平均，PC 也比全服平均高。先补目标主要难点相近、低一档的国服谱面；按推荐练法挑的，不保证涨分。'
      : '达成和 PC 都低于同谱面全服平均。先用难点相近、低一档的国服谱面找手感；按推荐练法挑的，不保证涨分。';
    var countText = '共 ' + fmtInt(total) + ' 首';
    if (list.length > 5) countText += ' · 先看 5 首';
    if (total > list.length) countText += ' · 先显示前 ' + fmtInt(list.length) + ' 首';
    var cards = top.map(analysisTargetGuideCardHtml).join('');
    var restCards = rest.map(analysisTargetGuideCardHtml).join('');
    var details = '';
    if (rest.length) {
      var summary = list.length < total
        ? '再看 ' + fmtInt(rest.length) + ' 首（共 ' + fmtInt(total) + ' 首，先显示 ' + fmtInt(list.length) + ' 首）'
        : '查看全部 ' + fmtInt(list.length) + ' 首';
      details = '<details class="analysis-guide-more"><summary>' + esc(summary) + '</summary>' +
        '<div class="analysis-guide-grid">' + restCards + '</div></details>';
    }
    return '<section class="panel analysis-panel analysis-guide-section" id="' + anchor + '">' +
      '<div class="analysis-section-head analysis-guide-head">' +
        '<div class="analysis-panel-title">' +
          '<h2 class="section-title">' + title + '</h2>' +
          '<button type="button" class="analysis-term-help" data-analysis-term="lower_practice" ' +
            'aria-label="解释：下位练习" aria-haspopup="dialog" aria-expanded="false">?</button>' +
        '</div>' +
        '<span class="analysis-count">' + esc(countText) + '</span>' +
      '</div>' +
      '<p class="analysis-panel-sub">' + esc(subtitle) + '</p>' +
      (cards ? '<div class="analysis-guide-grid">' + cards + '</div>' : '<p class="muted analysis-empty">当前没有' +
        (kind === 'true' ? '真卡点' : '没练') + '。</p>') +
      details +
    '</section>';
  }

  function analysisWeakConfigCardHtml(config) {
    var practice = Array.isArray(config.practice) ? config.practice : [];
    var tags = Array.isArray(config.tags) ? config.tags.slice(0, 4) : [];
    var practiceHtml = practice.map(function (item) {
      return analysisPracticeChartHtml(item, 'config');
    }).join('');
    return '<article class="weak-config-card">' +
      '<div class="weak-config-head">' +
        '<div class="weak-config-title">' +
          '<span class="weak-config-label">' + esc(config.label) + '</span>' +
          '<span class="weak-config-group">' + esc(config.group) + '</span>' +
        '</div>' +
        '<span class="weak-config-res">差值 ' + signedFixed(config.res, 2) + '</span>' +
      '</div>' +
      '<p class="weak-config-summary">' + esc(config.summary || '') + '</p>' +
      (tags.length
        ? '<div class="weak-config-tags">' + tags.map(function (item) {
            return '<span>' + esc(item.tag) + ' <b>' + signedFixed(item.res, 2) + '</b></span>';
          }).join('') + '</div>'
        : '') +
      '<div class="weak-config-practice-title">对应练习</div>' +
      (practiceHtml || '<p class="practice-empty">' + esc(config.practice_note || '暂无合适练习谱面') + '</p>') +
      (practiceHtml && config.practice_note
        ? '<p class="practice-note">' + esc(config.practice_note) + '</p>' : '') +
    '</article>';
  }

  function analysisWeakConfigsHtml(data) {
    var configs = Array.isArray(data.weak_configs) ? data.weak_configs : [];
    var scopeLabel = analysisScopeLabel(data);
    var tagCount = Number(data.tag_scope_count) || 0;
    var body = '';
    if (configs.length) {
      body = '<div class="analysis-weak-grid">' + configs.map(analysisWeakConfigCardHtml).join('') + '</div>';
    } else {
      var empty = analysisTagEmptyText(data, 'weak');
      if (empty.indexOf('没有相对偏低') >= 0) {
        empty = '这个范围没有明显弱项；可以切到全成绩对照，或先练上面的真卡点/没练。';
      }
      body = '<p class="muted analysis-empty">' + esc(empty) + '</p>';
    }
    return '<section class="panel analysis-panel analysis-weak-panel">' +
      '<div class="analysis-section-head">' +
        '<div class="analysis-panel-title">' +
          '<h2 class="section-title">弱项类型</h2>' +
          '<button type="button" class="analysis-term-help" data-analysis-term="tag_table" ' +
            'aria-label="解释：弱项/强项、平均和权重" aria-haspopup="dialog" aria-expanded="false">?</button>' +
        '</div>' +
        '<span class="analysis-count">' + esc(scopeLabel) + ' · ' + fmtInt(tagCount) + ' 首</span>' +
      '</div>' +
      '<p class="analysis-panel-sub">把低于同谱面全服平均的难点合并成最多 3 组。</p>' +
      body +
    '</section>';
  }

  function analysisTagFullListHtml(list, emptyText) {
    if (!list || !list.length) return '<p class="muted analysis-empty">' + esc(emptyText) + '</p>';
    return '<div class="tag-stat-list">' + list.map(analysisTagRowHtml).join('') + '</div>';
  }

  function analysisAllTagsHtml(data) {
    var weak = Array.isArray(data.weak) ? data.weak : [];
    var strong = Array.isArray(data.strong) ? data.strong : [];
    var emptyWeak = analysisTagEmptyText(data, 'weak');
    var emptyStrong = analysisTagEmptyText(data, 'strong');
    return '<section class="panel analysis-panel analysis-all-tags-panel">' +
      '<details class="analysis-all-tags">' +
        '<summary><span>查看全部标签</span><span class="analysis-count">弱项 ' +
          fmtInt(weak.length) + ' / 强项 ' + fmtInt(strong.length) + '</span></summary>' +
        '<div class="analysis-columns">' +
          '<section class="analysis-tag-detail">' +
            '<h3>弱项标签</h3>' + analysisTagFullListHtml(weak, emptyWeak) +
          '</section>' +
          '<section class="analysis-tag-detail">' +
            '<h3>强项标签</h3>' + analysisTagFullListHtml(strong, emptyStrong) +
          '</section>' +
        '</div>' +
      '</details>' +
    '</section>';
  }

  function analysisHtml(data) {
    if (!Number(data.count_total) && !Number(data.count)) {
      return analysisAccountHtml(data) + analysisScopeHtml(data) +
        analysisEmptyCardHtml('这个账号还没有可分析的成绩。');
    }
    var quadrantDefs = [
      ['真卡点', 'quadrant-true', '低达成 · 高PC', 'quadrant_true'],
      ['没练', 'quadrant-nopractice', '低达成 · 低PC', 'quadrant_nopractice'],
      ['强项', 'quadrant-strong', '高达成 · 低PC', 'quadrant_strong'],
      ['已掌握', 'quadrant-mastered', '高达成 · 高PC', 'quadrant_mastered']
    ];
    var quadrants = data.quadrants || {};
    var quadrantTotal = data.quadrants_total !== undefined
      ? data.quadrants_total
      : quadrantDefs.reduce(function (sum, def) { return sum + (Number(quadrants[def[0]]) || 0); }, 0);
    var quadrantHtml = quadrantDefs.map(function (def) {
      var count = Number(quadrants[def[0]]) || 0;
      var guide = '';
      if ((def[0] === '真卡点' || def[0] === '没练') && count > 0) {
        guide = '<button type="button" class="quadrant-guide-link" data-guide-jump="' +
          (def[0] === '真卡点' ? 'true' : 'no_practice') + '">看下位练习 ↓</button>';
      }
      return '<div class="quadrant-card ' + def[1] + '">' +
        '<div class="quadrant-head">' +
          '<span class="quadrant-label">' + def[0] + '</span>' +
          '<button type="button" class="analysis-term-help" data-analysis-term="' + def[3] + '" ' +
            'aria-label="解释：' + def[0] + '" aria-haspopup="dialog" aria-expanded="false">?</button>' +
        '</div>' +
        '<b class="quadrant-value">' + esc(dashValue(quadrants[def[0]])) + '</b>' +
        '<span class="quadrant-sub">' + def[2] + '</span>' +
        guide +
      '</div>';
    }).join('');
    return analysisAccountHtml(data) +
      analysisScopeHtml(data) +
      '<div class="analysis-section-head analysis-quadrant-head">' +
        '<div class="analysis-panel-title">' +
          '<h2 class="section-title">成绩分类</h2>' +
          '<button type="button" class="analysis-term-help" data-analysis-term="quadrants" ' +
            'aria-label="解释：成绩分类" aria-haspopup="dialog" aria-expanded="false">?</button>' +
        '</div>' +
        '<span class="analysis-count">定数 ≥' + fmtFixed(data.level_min, 1) +
          ' · 合计 ' + fmtInt(quadrantTotal) + ' 首</span>' +
      '</div>' +
      '<div class="quadrant-grid">' + quadrantHtml + '</div>' +
      analysisPracticeSectionHtml('true', data.stuck, quadrants['真卡点']) +
      analysisPracticeSectionHtml('no_practice', data.no_practice, quadrants['没练']) +
      analysisWeakConfigsHtml(data) +
      analysisAllTagsHtml(data);
  }

  function handleAnalysisGet(body, result) {
    var response = result.response;
    var data = result.data;
    if (response.ok && data && data.ok === true) {
      body.innerHTML = analysisHtml(data);
      return;
    }
    if (data && data.ok === false) {
      var message = data.error || ('HTTP ' + response.status);
      if (message.indexOf('未绑定') >= 0 || message.indexOf('找不到玩家数据') >= 0 ||
          message.indexOf('暂无') >= 0) {
        body.innerHTML = analysisEmptyCardHtml(message);
        return;
      }
      body.innerHTML = apiErrorCardHtml(message);
      return;
    }
    body.innerHTML = localServiceCardHtml();
  }

  function loadAnalysis(page) {
    if (!pageAlive(page)) return;
    var body = page.querySelector('#analysisBody');
    if (!body) return;
    var seq = ++analysisRequestSeq;
    body.innerHTML = '<div class="loading-inline"><span class="spinner"></span>正在读取分析…</div>';
    var level = state.analysis.level;
    var scope = state.analysis.scope === 'all' ? 'all' : 'filtered';
    fetchJsonApi('/api/analysis?level_min=' + encodeURIComponent(level) +
        '&tag_scope=' + encodeURIComponent(scope))
      .then(function (result) {
        if (!pageAlive(page) || seq !== analysisRequestSeq) return;
        handleAnalysisGet(body, result);
      })
      .catch(function () {
        if (!pageAlive(page) || seq !== analysisRequestSeq) return;
        body.innerHTML = localServiceCardHtml();
      });
  }

  function renderAnalysis() {
    setTitle('分析');
    var levels = [['13', '13.0'], ['13.5', '13.5'], ['14', '14.0'], ['14.4', '14.4']];
    var options = levels.map(function (item) {
      return '<option value="' + item[0] + '"' +
        (state.analysis.level === item[0] ? ' selected' : '') + '>' + item[1] + '</option>';
    }).join('');
    appEl.innerHTML =
      '<section class="analysis-page" id="analysisPage">' +
        '<header class="analysis-head">' +
          '<p class="eyebrow">PLAYER LENS</p>' +
          '<div class="analysis-head-row">' +
            '<div>' +
              '<h1 class="analysis-title">分析</h1>' +
              '<p class="analysis-sub">用全部成绩，找出打了很多却没涨的、还没怎么练的，以及已经会打的谱。</p>' +
            '</div>' +
            '<div class="analysis-level">' +
              '<span class="field-label analysis-field-label" id="analysisLevelLabel">只看定数 ' +
                '<button type="button" class="analysis-term-help" data-analysis-term="level_min" ' +
                  'aria-label="解释：只看定数" aria-haspopup="dialog" aria-expanded="false">?</button></span>' +
              '<select id="analysisLevel" aria-labelledby="analysisLevelLabel">' + options + '</select>' +
            '</div>' +
          '</div>' +
        '</header>' +
        '<div id="analysisBody" class="analysis-body"></div>' +
      '</section>';

    var page = document.getElementById('analysisPage');
    var select = page.querySelector('#analysisLevel');
    var body = page.querySelector('#analysisBody');
    select.addEventListener('change', function () {
      state.analysis.level = select.value;
      loadAnalysis(page);
    });
    page.addEventListener('click', function (event) {
      var helpButton = event.target.closest ? event.target.closest('.analysis-term-help') : null;
      if (helpButton) {
        event.preventDefault();
        toggleAnalysisHelp(helpButton);
        return;
      }
      var termsButton = event.target.closest ? event.target.closest('[data-analysis-terms]') : null;
      if (termsButton) {
        event.preventDefault();
        openAnalysisTermsModal();
        return;
      }
      var scopeButton = event.target.closest ? event.target.closest('[data-analysis-tag-scope]') : null;
      if (scopeButton) {
        var nextScope = scopeButton.getAttribute('data-analysis-tag-scope');
        if (nextScope && nextScope !== state.analysis.scope) {
          state.analysis.scope = nextScope;
          loadAnalysis(page);
        }
        return;
      }
      var jumpButton = event.target.closest ? event.target.closest('[data-guide-jump]') : null;
      if (jumpButton) {
        var anchor = jumpButton.getAttribute('data-guide-jump') === 'true'
          ? 'analysisGuideTrue' : 'analysisGuideNoPractice';
        var target = document.getElementById(anchor);
        if (target) target.scrollIntoView({ block: 'start' });
        return;
      }
    });
    page.addEventListener('mouseover', function (event) {
      if (abilityHelpState.pinned) return;
      var button = event.target.closest ? event.target.closest('.analysis-term-help') : null;
      if (!button) return;
      showAnalysisHelp(button.getAttribute('data-analysis-term'), button, false);
    });
    page.addEventListener('mouseout', function (event) {
      var button = event.target.closest ? event.target.closest('.analysis-term-help') : null;
      if (!button) return;
      if (event.relatedTarget && button.contains(event.relatedTarget)) return;
      if (abilityHelpState.pinned) return;
      scheduleAbilityHelpHide();
    });
    page.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      var button = event.target.closest ? event.target.closest('.analysis-term-help') : null;
      if (!button || event.repeat) return;
      event.preventDefault();
      toggleAnalysisHelp(button);
    });
    body.addEventListener('click', function (event) {
      var row = event.target.closest('button.stuck-row');
      if (!row) return;
      var chart = chartFromRowElement(row);
      if (!chart) {
        showToast('谱面库里找不到');
        return;
      }
      location.hash = chartLink(chart.index);
    });
    loadAnalysis(page);
  }

  // ------------------------------------------------------------- ability

  function abilityGroupLabel(name) {
    return ABILITY_GROUP_WORD[name] || name;
  }

  function abilityTerm(key) {
    for (var i = 0; i < ABILITY_TERMS.length; i++) {
      if (ABILITY_TERMS[i].key === key) return ABILITY_TERMS[i];
    }
    return null;
  }

  function analysisTerm(key) {
    for (var i = 0; i < ANALYSIS_TERMS.length; i++) {
      if (ANALYSIS_TERMS[i].key === key) return ANALYSIS_TERMS[i];
    }
    return null;
  }

  function abilityHelpPopover() {
    if (abilityHelpState.popover && document.body.contains(abilityHelpState.popover)) {
      return abilityHelpState.popover;
    }
    var pop = document.createElement('div');
    pop.id = 'abilityHelpPopover';
    pop.className = 'ability-help-popover';
    pop.setAttribute('role', 'tooltip');
    pop.setAttribute('aria-live', 'polite');
    pop.hidden = true;
    document.body.appendChild(pop);
    abilityHelpState.popover = pop;
    return pop;
  }

  function positionAbilityHelp(button, pop) {
    var rect = button.getBoundingClientRect();
    var margin = 8;
    var width = pop.offsetWidth;
    var height = pop.offsetHeight;
    var left = rect.left + rect.width / 2 - width / 2;
    left = Math.max(margin, Math.min(window.innerWidth - width - margin, left));
    var top = rect.top - height - 10;
    if (top < margin) top = rect.bottom + 10;
    if (top + height > window.innerHeight - margin) {
      top = Math.max(margin, window.innerHeight - height - margin);
    }
    top = Math.max(margin, top);
    pop.style.left = Math.round(left) + 'px';
    pop.style.top = Math.round(top) + 'px';
  }

  function termHelpText(term) {
    var old = term.old ? ' <small>旧称：' + esc(term.old) + '</small>' : '';
    var noteText = term.note || (term.key === '手' ? '旧名「手」只在页面上改叫「手序」，分数和统计都没变。' : '');
    var note = noteText ? '<p class="ability-help-key">' + esc(noteText) + '</p>' : '';
    return '<h3>' + esc(term.label) + old + '</h3><p>' + esc(term.desc) + '</p>' + note;
  }

  function showTermHelp(term, key, button, pinned) {
    if (!term || !button) return;
    if (abilityHelpState.pinned && !pinned) return;
    clearTimeout(abilityHelpState.timer);
    var pop = abilityHelpPopover();
    if (abilityHelpState.button && abilityHelpState.button !== button) {
      abilityHelpState.button.setAttribute('aria-expanded', 'false');
    }
    abilityHelpState.button = button;
    abilityHelpState.term = key;
    abilityHelpState.pinned = !!pinned;
    button.setAttribute('aria-expanded', 'true');
    pop.innerHTML = termHelpText(term);
    pop.hidden = false;
    pop.style.visibility = 'hidden';
    positionAbilityHelp(button, pop);
    pop.style.visibility = '';
  }

  function showAbilityHelp(key, button, pinned) {
    showTermHelp(abilityTerm(key), key, button, pinned);
  }

  function showAnalysisHelp(key, button, pinned) {
    showTermHelp(analysisTerm(key), key, button, pinned);
  }

  function hideAbilityHelp() {
    clearTimeout(abilityHelpState.timer);
    abilityHelpState.timer = null;
    if (abilityHelpState.button) abilityHelpState.button.setAttribute('aria-expanded', 'false');
    if (abilityHelpState.popover) abilityHelpState.popover.hidden = true;
    abilityHelpState.button = null;
    abilityHelpState.term = null;
    abilityHelpState.pinned = false;
  }

  function scheduleAbilityHelpHide() {
    clearTimeout(abilityHelpState.timer);
    abilityHelpState.timer = setTimeout(function () {
      if (!abilityHelpState.pinned) hideAbilityHelp();
    }, 180);
  }

  function toggleAbilityHelp(button) {
    var key = button.getAttribute('data-ability-term');
    if (abilityHelpState.pinned && abilityHelpState.button === button) {
      hideAbilityHelp();
      return;
    }
    showAbilityHelp(key, button, true);
  }

  function toggleAnalysisHelp(button) {
    var key = button.getAttribute('data-analysis-term');
    if (abilityHelpState.pinned && abilityHelpState.button === button) {
      hideAbilityHelp();
      return;
    }
    showAnalysisHelp(key, button, true);
  }

  function closeAbilityTermsModal() {
    if (!abilityTermsOverlay) return;
    abilityTermsOverlay.remove();
    abilityTermsOverlay = null;
    document.body.classList.remove('ability-terms-open');
    if (abilityTermsPreviousFocus && typeof abilityTermsPreviousFocus.focus === 'function') {
      try { abilityTermsPreviousFocus.focus(); } catch (err) { /* ignore */ }
    }
    abilityTermsPreviousFocus = null;
  }

  function openTermListModal(terms, title, subtitle, eyebrow, noteText) {
    hideAbilityHelp();
    if (abilityTermsOverlay) return;
    abilityTermsPreviousFocus = document.activeElement;
    var rows = terms.map(function (term) {
      var old = term.old ? ' <small>旧称：' + esc(term.old) + '</small>' : '';
      var note = term.note ? '<p class="ability-term-key">' + esc(term.note) + '</p>' : '';
      if (!note && term.key === '手') {
        note = '<p class="ability-term-key">旧名「手」只在页面上改叫「手序」，分数和统计都没变。</p>';
      }
      return '<article class="ability-term-card">' +
        '<h3>' + esc(term.label) + old + '</h3>' +
        '<p>' + esc(term.desc) + '</p>' + note +
      '</article>';
    }).join('');
    abilityTermsOverlay = document.createElement('div');
    abilityTermsOverlay.className = 'ability-terms-overlay';
    abilityTermsOverlay.innerHTML = '<div class="ability-terms-modal" role="dialog" aria-modal="true" aria-labelledby="abilityTermsTitle">' +
      '<div class="ability-terms-head">' +
        '<div><p class="eyebrow">' + esc(eyebrow) + '</p><h2 id="abilityTermsTitle">' + esc(title) + '</h2>' +
          '<p class="ability-terms-sub">' + esc(subtitle) + '</p></div>' +
        '<button type="button" class="ghost-btn compact" data-ability-terms-close data-term-list-close>关闭</button>' +
      '</div>' +
      '<div class="ability-terms-list">' + rows + '</div>' +
      '<p class="ability-terms-note">' + esc(noteText) + '</p>' +
    '</div>';
    document.body.appendChild(abilityTermsOverlay);
    document.body.classList.add('ability-terms-open');
    abilityTermsOverlay.addEventListener('click', function (event) {
      if (event.target === abilityTermsOverlay ||
          (event.target.closest && event.target.closest('[data-term-list-close]'))) {
        closeAbilityTermsModal();
      }
    });
    var closeButton = abilityTermsOverlay.querySelector('[data-term-list-close]');
    if (closeButton) setTimeout(function () { closeButton.focus(); }, 0);
  }

  function openAbilityTermsModal() {
    openTermListModal(ABILITY_TERMS, '这些词是什么意思？',
      '8 个能力组，马上看懂是什么意思。', 'ABILITY TERMS', ABILITY_TERMS_NOTE);
  }

  function openAnalysisTermsModal() {
    openTermListModal(ANALYSIS_TERMS, '这些词是什么意思？',
      '看懂成绩分类、强弱项和这些数字怎么算。', 'ANALYSIS TERMS', ANALYSIS_TERMS_NOTE);
  }

  function abilityRadarSvg(groups) {
    var names = ABILITY_TERMS.map(function (term) { return term.key; });
    var values = names.map(function (name) {
      var value = Number((groups || {})[name]);
      return Number.isFinite(value) ? value : 0;
    });
    var maxAbs = 1;
    for (var i = 0; i < values.length; i++) maxAbs = Math.max(maxAbs, Math.abs(values[i]));
    maxAbs = Math.ceil(maxAbs * 2) / 2;
    var cx = 170;
    var cy = 158;
    var radius = 104;

    function point(index, len) {
      var angle = -Math.PI / 2 + index * Math.PI * 2 / names.length;
      return [cx + Math.cos(angle) * len, cy + Math.sin(angle) * len];
    }

    function polygon(len) {
      var parts = [];
      for (var j = 0; j < names.length; j++) {
        var p = point(j, len);
        parts.push(p[0].toFixed(1) + ',' + p[1].toFixed(1));
      }
      return parts.join(' ');
    }

    var grid = '<polygon class="radar-ring" points="' + polygon(radius) + '"/>' +
      '<polygon class="radar-ring radar-zero" points="' + polygon(radius * 0.5) + '"/>';
    var spokes = '';
    names.forEach(function (name, idx) {
      var p = point(idx, radius);
      spokes += '<line class="radar-spoke" x1="' + cx + '" y1="' + cy + '" x2="' +
        p[0].toFixed(1) + '" y2="' + p[1].toFixed(1) + '"/>';
    });
    var shape = [];
    var dots = '';
    names.forEach(function (name, idx) {
      var value = values[idx];
      var mapped = Math.max(0.04, Math.min(1, 0.5 + 0.5 * value / maxAbs));
      var p = point(idx, radius * mapped);
      shape.push(p[0].toFixed(1) + ',' + p[1].toFixed(1));
      dots += '<circle class="radar-dot" cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="3"/>';
    });
    var labels = '';
    names.forEach(function (name, idx) {
      var p = point(idx, radius + 24);
      var angle = -Math.PI / 2 + idx * Math.PI * 2 / names.length;
      var cos = Math.cos(angle);
      var anchor = Math.abs(cos) < 0.2 ? 'middle' : (cos > 0 ? 'start' : 'end');
      labels += '<text class="radar-label" x="' + p[0].toFixed(1) + '" y="' + (p[1] + 3).toFixed(1) +
        '" text-anchor="' + anchor + '">' + esc(abilityGroupLabel(name)) + '</text>';
    });
    var aria = names.map(function (name, idx) {
      return abilityGroupLabel(name) + ' ' + signedFixed(values[idx], 2);
    }).join('，');
    return '<svg class="ability-radar" viewBox="0 0 340 310" role="img" aria-label="能力雷达：' + esc(aria) + '">' +
      grid + spokes +
      '<polygon class="radar-shape" points="' + shape.join(' ') + '"/>' +
      dots + labels +
    '</svg>';
  }

  function abilityGroupBarsHtml(groups) {
    var names = ABILITY_TERMS.map(function (term) { return term.key; });
    var values = names.map(function (name) {
      var value = Number((groups || {})[name]);
      return Number.isFinite(value) ? value : 0;
    });
    var maxAbs = 1;
    for (var i = 0; i < values.length; i++) maxAbs = Math.max(maxAbs, Math.abs(values[i]));
    maxAbs = Math.ceil(maxAbs * 2) / 2;
    var rows = names.map(function (name, idx) {
      var value = values[idx];
      var width = Math.min(50, Math.abs(value) / maxAbs * 50);
      var left = value >= 0 ? 50 : 50 - width;
      var tone = value >= 0 ? 'positive' : 'negative';
      var label = abilityGroupLabel(name);
      var old = name === '手' ? '（旧称：手）' : '';
      return '<div class="ability-group-row">' +
        '<span class="ability-group-label">' +
          '<span class="ability-group-name">' + esc(label) + '</span>' +
          '<button type="button" class="ability-term-help" data-ability-term="' + esc(name) + '" ' +
            'aria-label="解释：' + esc(label) + esc(old) + '" aria-haspopup="dialog" ' +
            'aria-expanded="false">?</button>' +
        '</span>' +
        '<span class="ability-group-track"><i class="' + tone + '" style="left:' +
          left.toFixed(1) + '%;width:' + width.toFixed(1) + '%"></i></span>' +
        '<span class="ability-group-value ' + tone + '">' + signedFixed(value, 2) + '</span>' +
      '</div>';
    }).join('');
    return '<div class="ability-group-bars">' + rows + '</div>';
  }

  function abilityTagChipsHtml(list, tone, emptyText) {
    if (!list || !list.length) return '<p class="muted">' + esc(emptyText || '暂无足够数据。') + '</p>';
    return '<div class="ability-chip-row">' + list.slice(0, 8).map(function (item) {
      return '<span class="ability-chip ' + tone + '" title="影响力 ' +
        fmtFixed(item.weight, 1) + '">' + esc(abilityGroupLabel(item.tag)) + ' <b>' +
        signedFixed(item.res, 2) + '</b></span>';
    }).join('') + '</div>';
  }

  function abilityB50Text(evaluation) {
    var rates = evaluation.rates || {};
    var pieces = [];
    pieces.push('B50 共 ' + dashValue(evaluation.count) + ' 首：SSS+ ' + (rates['SSS+'] || 0) +
      ' / SSS ' + (rates['SSS'] || 0) + ' / SS+ ' + (rates['SS+'] || 0) + '。');
    if (evaluation.avg_ach !== null && evaluation.avg_ach !== undefined) {
      pieces.push('平均达成率 ' + fmtFixed(evaluation.avg_ach, 2) + '%，平均定数 ' +
        fmtFixed(evaluation.avg_ds, 2) + '。');
    }
    if (evaluation.b35_avg_rating !== null && evaluation.b15_avg_rating !== null &&
        evaluation.b35_avg_rating !== undefined && evaluation.b15_avg_rating !== undefined) {
      var gap = Number(evaluation.b35_avg_rating) - Number(evaluation.b15_avg_rating);
      var gapText = Math.abs(gap).toFixed(1);
      pieces.push('B35 平均单曲 Rating ' + fmtFixed(evaluation.b35_avg_rating, 1) + '，B15 平均单曲 Rating ' +
        fmtFixed(evaluation.b15_avg_rating, 1) + '，' +
        (gap > 0.05 ? 'B15 低 ' + gapText + '。' :
          (gap < -0.05 ? 'B15 反而更高 ' + gapText + '。' : '两边接近。')));
    }
    if (evaluation.high_144) {
      pieces.push('14.4+ 共 ' + evaluation.high_144 + ' 首' +
        (evaluation.high_145 ? '（14.5+ ' + evaluation.high_145 + ' 首）' : '') + '。');
    }
    var highSSPlus = (evaluation.ssplus || []).filter(function (entry) {
      return Number(entry.level) >= 14.4;
    }).slice(0, 5);
    if (highSSPlus.length) {
      pieces.push('14.4+ 的 SS+：' + highSSPlus.map(function (entry) {
        return entry.title + ' ' + fmtFixed(entry.ach, 2);
      }).join('、') + '。');
    }
    return pieces.join('');
  }

  function abilityRecRowHtml(row, index) {
    var chart = chartFromApiRef(row);
    var coverId = chart ? chart.song_id : row.song_id;
    var gain = Number(row.gain);
    var gainText = Number.isFinite(gain) ? (Math.abs(gain - Math.round(gain)) < 0.005 ? String(Math.round(gain)) : gain.toFixed(1)) : '—';
    var nextGap = Number(row.next) - Number(row.ach);
    var bucketText = (row.bucket === 'b15' ? '在 B15' : '在 B35') + (row.inb ? '' : ' 能进');
    return '<button type="button" class="ability-rec-row" ' +
      'data-chart-id="' + esc(row.chart_id) + '" ' +
      'data-song-id="' + esc(row.song_id) + '" ' +
      'data-difficulty="' + esc(row.difficulty_name) + '">' +
      '<span class="ability-rec-rank">' + (index + 1) + '</span>' +
      coverHtml(coverId, row.title, 'cover-list') +
      '<span class="ability-rec-main">' +
        '<span class="ability-rec-title">' + esc(row.title) + '</span>' +
        '<span class="ability-rec-meta">' + difficultyBadgeHtml(row.difficulty_name) +
          '<span class="ability-rec-level">' + fmtFixed(row.ds, 1) + '</span>' +
          regionChipsHtml(row.regions, 'region-chips-inline') +
          '<span>达成率 ' + fmtFixed(row.ach, 4) + '% → ' + fmtFixed(row.next, 1) + '%</span>' +
          (nextGap > 0 ? '<span class="ability-rec-gap">还差 ' + fmtFixed(nextGap, 2) + '%</span>' : '') +
        '</span>' +
        '<span class="ability-rec-metrics">' +
          '<span class="ability-rec-gain">+' + esc(gainText) + ' rating</span>' +
          '<span>' + esc(bucketText) + '</span>' +
          '<span>PC ' + esc(dashValue(row.pc)) + '</span>' +
        '</span>' +
      '</span>' +
    '</button>';
  }

  function abilityChainStepHtml(step) {
    var cls = diffClass(step.difficulty_name);
    var achText = step.ach === null || step.ach === undefined ? '未打' : fmtFixed(step.ach, 2);
    return '<button type="button" class="ability-chain-step" ' +
      'data-chart-id="' + esc(step.chart_id) + '" ' +
      'data-song-id="' + esc(step.song_id) + '" ' +
      'data-difficulty="' + esc(step.difficulty_name) + '">' +
      '<i class="ability-chain-dot ' + cls + '"></i>' +
      '<span class="ability-chain-diff ' + cls + '">' + esc(step.difficulty_name) + ' ' +
        fmtFixed(step.level_num, 1) + '</span>' +
      '<span class="ability-chain-song">' + esc(step.title) + '</span>' +
      (step.is_target ? '<span class="ability-chain-target">目标</span>' : '') +
      '<span class="ability-chain-ach">' + esc(achText) + '</span>' +
      '<span class="ability-chain-regions">' + regionChipsHtml(step.regions, 'region-chips-inline') + '</span>' +
    '</button>';
  }

  function abilityChainCardHtml(chain) {
    var steps = (chain.steps || []).map(abilityChainStepHtml).join('');
    var floor = chain.floor === null || chain.floor === undefined ? '—' : fmtFixed(chain.floor, 1);
    var gain = Number(chain.gain);
    var gainText = Number.isFinite(gain) ? (Math.abs(gain - Math.round(gain)) < 0.005 ? String(Math.round(gain)) : gain.toFixed(1)) : '—';
    var bucketText = (chain.bucket === 'b15' ? '在 B15' : '在 B35') + (chain.inb ? '' : ' 能进');
    return '<article class="ability-chain-card">' +
      '<button type="button" class="ability-chain-head" ' +
        'data-chart-id="' + esc(chain.chart_id) + '" ' +
        'data-song-id="' + esc(chain.song_id) + '" ' +
        'data-difficulty="' + esc(chain.difficulty_name) + '">' +
        coverHtml(chain.song_id, chain.title, 'cover-list') +
        '<span class="ability-chain-head-main">' +
          '<span class="ability-chain-title">' + esc(chain.title) + '</span>' +
          '<span class="ability-chain-meta">' + difficultyBadgeHtml(chain.difficulty_name) +
            '<span>' + fmtFixed(chain.level_num, 1) + '</span>' +
            regionChipsHtml(chain.regions, 'region-chips-inline') +
            '<span>达成 ' + fmtFixed(chain.ach, 2) + '% · PC ' + esc(dashValue(chain.pc)) + '</span>' +
          '</span>' +
          '<span class="ability-chain-gain">+' + esc(gainText) + ' rating → ' +
            fmtFixed(chain.next, 1) + '% <em>' + esc(bucketText) + '</em></span>' +
        '</span>' +
      '</button>' +
      '<div class="ability-chain-label">从 ' + floor + ' 到 ' + fmtFixed(chain.level_num, 1) + '</div>' +
      '<div class="ability-chain-steps">' + steps + '</div>' +
    '</article>';
  }

  function abilityInt(value) {
    var n = Number(value);
    return Number.isFinite(n) ? Math.max(0, Math.round(n)) : null;
  }

  function abilityCoverage(data) {
    var total = abilityInt(data.total_scores);
    var feature = abilityInt(data.feature_matched);
    if (feature === null) feature = abilityInt(data.count);
    var stat = abilityInt(data.stat_matched);
    if (stat === null) stat = abilityInt(data.matched);
    var unmatched = abilityInt(data.unmatched_chart);
    var missing = abilityInt(data.missing_chart_stats);
    var below = abilityInt(data.below_min_ach) || 0;
    var excluded = abilityInt(data.excluded_total);
    if (excluded === null && total !== null && stat !== null) excluded = Math.max(0, total - stat);
    return {
      total: total, feature: feature, stat: stat, unmatched: unmatched,
      missing: missing, below: below, excluded: excluded
    };
  }

  function abilityCoverageNote(data) {
    var c = abilityCoverage(data);
    if (c.stat === null || c.total === null) return '';
    return '<p class="ability-note">只统计有同谱面全服平均的成绩：算入 ' + c.stat + ' / ' + c.total +
      ' 条，没算入 ' + esc(dashValue(c.excluded)) +
      ' 条。这里的高低是和同谱面全服平均比，不代表绝对水平。</p>';
  }

  function abilityCoverageDetailsHtml(data) {
    var c = abilityCoverage(data);
    if (c.total === null || c.stat === null) return '';
    var reasons = [];
    if (c.unmatched !== null) reasons.push('找不到对应谱面 ' + c.unmatched + ' 条');
    if (c.missing !== null) reasons.push('暂无同谱面全服平均 ' + c.missing + ' 条');
    if (c.below > 0) reasons.push('低于最低达成率门槛 ' + c.below + ' 条');
    var reasonText = reasons.length ? reasons.join(' + ') : '没写原因';
    var summaryReasons = reasons.length ? '：' + reasonText : '';
    return '<details class="ability-coverage">' +
      '<summary>统计范围：算入 ' + c.stat + ' / ' + c.total + '，没算入 ' +
        esc(dashValue(c.excluded)) + ' 条' + summaryReasons + '（看原因）</summary>' +
      '<ul>' +
        '<li>全部成绩：' + c.total + ' 条</li>' +
        '<li>找得到对应谱面的：' + (c.feature === null ? '—' : c.feature) + ' 条</li>' +
        '<li>有同谱面全服平均、已分析：' + c.stat + ' 条</li>' +
        '<li>没算进来：' + esc(dashValue(c.excluded)) + ' 条（' + reasonText + '）</li>' +
      '</ul>' +
      '<p>找不到对应谱面，通常是宴、旧谱，或谱面资料还没收录；没有同谱面全服平均，就是全服平均数据里没有这张谱。只有算进来的成绩参与雷达、强弱项和差值。</p>' +
    '</details>';
  }

  function abilityHtml(data) {
    var groups = data.groups || {};
    var b50 = data.b50 || {};
    var recs = (data.recommendations || []).slice(0, 15);
    var chains = (data.chains && data.chains.targets) || [];
    var floor = data.chains ? data.chains.floor : null;
    var user = data.user || {};
    var coverage = abilityCoverage(data);
    var recHtml = recs.length ? recs.map(abilityRecRowHtml).join('') :
      '<p class="muted">现在没有能靠升下一档涨分的谱。</p>';
    var chainHtml = chains.length ? '<div class="ability-chain-grid">' +
      chains.map(abilityChainCardHtml).join('') + '</div>' :
      '<p class="muted">暂时没有可用的 Master 谱练习顺序。</p>';
    var rates = b50.rates || {};
    var metaText = dataMetaText(data.meta);
    var chips = '<span>SSS+ <b>' + (rates['SSS+'] || 0) + '</b></span>' +
      '<span>SSS <b>' + (rates['SSS'] || 0) + '</b></span>' +
      '<span>SS+ <b>' + (rates['SS+'] || 0) + '</b></span>' +
      '<span>平均定数 <b>' + fmtFixed(b50.avg_ds, 2) + '</b></span>' +
      '<span>14.4+ <b>' + (b50.high_144 || 0) + ' 首</b></span>';
    var rankPrefix = (data.national_top_percent !== null && data.national_top_percent !== undefined)
      ? 'Rating 全国前 ' + fmtFixed(data.national_top_percent, 1) + '% · ' : '';
    return '<p class="analysis-summary">' + rankPrefix + esc(user.name || '') + ' · Rating ' +
        fmtRating(data.rating) + '（B35 ' + fmtRating(data.rating_b35) + ' + B15 ' +
        fmtRating(data.rating_b15) + '）· 已分析 ' + esc(dashValue(coverage.stat)) + ' / ' +
        esc(dashValue(coverage.total)) + ' 条成绩</p>' +
      (metaText ? '<p class="data-meta">' + esc(metaText) + '</p>' : '') +
      '<div class="ability-top-grid">' +
        '<section class="panel ability-radar-panel">' +
          '<div class="analysis-section-head ability-radar-head">' +
            '<h2 class="section-title">能力雷达</h2>' +
            '<div class="ability-radar-actions">' +
              '<span class="analysis-count">和同谱面全服平均比</span>' +
              '<button type="button" class="ghost-btn compact ability-terms-btn" data-ability-terms ' +
                'aria-haspopup="dialog">这些词是什么意思？</button>' +
            '</div>' +
          '</div>' +
          abilityRadarSvg(groups) +
          abilityGroupBarsHtml(groups) +
          '<p class="ability-note">差值 = 你的达成率 − 同谱面全服平均（按这个难点在谱里的强度加权），单位是百分点。</p>' +
          abilityCoverageDetailsHtml(data) +
        '</section>' +
        '<div class="ability-side">' +
          '<section class="panel ability-tags-panel">' +
            '<div class="ability-tag-block">' +
              '<div class="analysis-section-head">' +
                '<h2 class="section-title">弱项标签</h2>' +
                '<span class="analysis-count">负得越多越弱</span>' +
              '</div>' +
              abilityTagChipsHtml(data.weak_tags, 'weak', '没有明显弱项（每个难点都不低于同谱面全服平均；不代表绝对水平）。') +
            '</div>' +
            '<div class="ability-tag-block">' +
              '<div class="analysis-section-head">' +
                '<h2 class="section-title">强项标签</h2>' +
                '<span class="analysis-count">正得越多越强</span>' +
              '</div>' +
              abilityTagChipsHtml(data.strong_tags, 'strong', '没有明显强项（每个难点都不高于同谱面全服平均）。') +
            '</div>' +
            abilityCoverageNote(data) +
          '</section>' +
          '<section class="panel ability-b50-panel">' +
            '<div class="analysis-section-head">' +
              '<h2 class="section-title">B50 评价</h2>' +
              '<span class="analysis-count">B35 旧谱 + B15 新谱</span>' +
            '</div>' +
            '<div class="ability-b50-chips">' + chips + '</div>' +
            '<p class="ability-b50-text">' + esc(abilityB50Text(b50)) + '</p>' +
          '</section>' +
        '</div>' +
      '</div>' +
      '<section class="panel ability-rec-panel">' +
        '<div class="analysis-section-head">' +
          '<h2 class="section-title">吃分推荐</h2>' +
          '<span class="analysis-count">离下一档还差多少 · 前 ' + recs.length + '</span>' +
        '</div>' +
        '<p class="ability-note">只看下一档：已经在 B50 里，冲上去就涨分；不在 B50 里，要超过 B35/B15 的门槛才进榜。</p>' +
        '<div class="ability-rec-list">' + recHtml + '</div>' +
      '</section>' +
      '<section class="panel ability-chain-panel">' +
        '<div class="analysis-section-head">' +
          '<h2 class="section-title">Master 谱推荐和练习顺序</h2>' +
          '<span class="analysis-count">练习起点 ' + (floor === null || floor === undefined ? '—' : fmtFixed(floor, 1)) + '</span>' +
        '</div>' +
        '<p class="ability-note">从上面的吃分推荐里选 Master 谱当目标；从练习起点往上，每一步找最像且更难的谱。起点会按 B50 平均定数自动定，也能在上方改。</p>' +
        chainHtml +
      '</section>';
  }

  function handleAbilityGet(page, body, result) {
    var response = result.response;
    var data = result.data;
    if (response.ok && data && data.ok === true) {
      abilityData = data;
      body.innerHTML = abilityHtml(data);
      var poster = page.querySelector('#abilityPoster');
      if (poster) poster.disabled = false;
      return;
    }
    abilityData = null;
    if (data && data.ok === false) {
      body.innerHTML = apiErrorCardHtml(data.error || ('HTTP ' + response.status));
    } else {
      body.innerHTML = localServiceCardHtml();
    }
    var poster = page.querySelector('#abilityPoster');
    if (poster) poster.disabled = true;
  }

  function loadAbility(page) {
    if (!pageAlive(page)) return;
    var body = page.querySelector('#abilityBody');
    if (!body) return;
    var seq = ++abilityRequestSeq;
    abilityData = null;
    var poster = page.querySelector('#abilityPoster');
    if (poster) poster.disabled = true;
    body.innerHTML = '<div class="loading-inline"><span class="spinner"></span>正在计算能力与练习顺序…</div>';
    var query = state.ability.floor ? '?floor=' + encodeURIComponent(state.ability.floor) : '';
    fetchJsonApi('/api/ability' + query)
      .then(function (result) {
        if (!pageAlive(page) || seq !== abilityRequestSeq) return;
        handleAbilityGet(page, body, result);
      })
      .catch(function () {
        if (!pageAlive(page) || seq !== abilityRequestSeq) return;
        body.innerHTML = localServiceCardHtml();
      });
  }

  function renderAbility() {
    setTitle('能力');
    var floors = ['', '10', '10.5', '11', '11.5', '12', '12.5', '13', '13.5', '14'];
    var options = floors.map(function (value) {
      var label = value === '' ? '自动' : Number(value).toFixed(1);
      return '<option value="' + value + '"' + (state.ability.floor === value ? ' selected' : '') + '>' + label + '</option>';
    }).join('');
    appEl.innerHTML =
      '<section class="ability-page" id="abilityPage">' +
        '<header class="analysis-head">' +
          '<p class="eyebrow">PLAYER LENS</p>' +
          '<div class="analysis-head-row">' +
            '<div>' +
              '<h1 class="analysis-title">能力</h1>' +
              '<p class="analysis-sub">看你的强项和弱项、B50 表现、哪些谱最容易涨分，以及一首首怎么练。</p>' +
            '</div>' +
            '<div class="ability-controls">' +
              '<label class="analysis-level ability-floor">' +
                '<span class="field-label">练习起点</span>' +
                '<select id="abilityFloor">' + options + '</select>' +
              '</label>' +
              '<button type="button" class="ghost-btn compact" id="abilityPoster" disabled>生成海报</button>' +
            '</div>' +
          '</div>' +
        '</header>' +
        '<div id="abilityBody" class="analysis-body"></div>' +
      '</section>';

    var page = document.getElementById('abilityPage');
    var floorSelect = page.querySelector('#abilityFloor');
    var poster = page.querySelector('#abilityPoster');
    var body = page.querySelector('#abilityBody');
    floorSelect.addEventListener('change', function () {
      state.ability.floor = floorSelect.value;
      loadAbility(page);
    });
    poster.addEventListener('click', function () {
      if (!abilityData) return;
      if (!window.MaimaiPoster || typeof window.MaimaiPoster.render !== 'function') {
        showToast('海报组件没加载');
        return;
      }
      poster.disabled = true;
      poster.textContent = '生成中…';
      window.MaimaiPoster.render(abilityData).then(function (blob) {
        var playerName = abilityData.user && abilityData.user.name ? abilityData.user.name : 'player';
        showImagePreview(blob, '能力海报_' + safeFilePart(playerName, 'player') + '.png', '能力海报已生成');
      }).catch(function (err) {
        showToast('海报生成失败：' + ((err && err.message) || err));
      }).then(function () {
        poster.disabled = false;
        poster.textContent = '生成海报';
      });
    });
    body.addEventListener('click', function (event) {
      var helpButton = event.target.closest ? event.target.closest('.ability-term-help') : null;
      if (helpButton) {
        event.preventDefault();
        toggleAbilityHelp(helpButton);
        return;
      }
      var termsButton = event.target.closest ? event.target.closest('[data-ability-terms]') : null;
      if (termsButton) {
        event.preventDefault();
        openAbilityTermsModal();
        return;
      }
      var row = event.target.closest('button[data-chart-id]');
      if (!row) return;
      var chart = chartFromRowElement(row);
      if (!chart) {
        showToast('谱面库里找不到');
        return;
      }
      location.hash = chartLink(chart.index);
    });
    body.addEventListener('mouseover', function (event) {
      if (abilityHelpState.pinned) return;
      var button = event.target.closest ? event.target.closest('.ability-term-help') : null;
      if (!button) return;
      showAbilityHelp(button.getAttribute('data-ability-term'), button, false);
    });
    body.addEventListener('mouseout', function (event) {
      var button = event.target.closest ? event.target.closest('.ability-term-help') : null;
      if (!button) return;
      if (event.relatedTarget && button.contains(event.relatedTarget)) return;
      if (abilityHelpState.pinned) return;
      scheduleAbilityHelpHide();
    });
    body.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      var button = event.target.closest ? event.target.closest('.ability-term-help') : null;
      if (!button || event.repeat) return;
      event.preventDefault();
      toggleAbilityHelp(button);
    });
    loadAbility(page);
  }

  // -------------------------------------------------------- review / scores

  var SCORE_RANKS = ['SSS+', 'SSS', 'SS+', 'SS', 'S+', 'S', 'AAA', 'AA', 'A', 'BBB', 'BB', 'B', 'C', 'D'];
  var SCORE_PAGE_SIZE = 40;
  var SCORE_VIEWS = [
    ['all', '全成绩'], ['complete', '完成表'], ['incomplete', '未完成表'],
    ['unplayed', '未游玩'], ['constant', '定数表'], ['fc', 'FC/AP 统计']
  ];
  var scoresSearchTimer = null;
  var detailScoreRequestSeq = 0;

  function fmtInt(value) {
    var n = Number(value);
    return Number.isFinite(n) ? String(Math.round(n)) : '—';
  }

  function fmtAchievement(value) {
    var n = Number(value);
    return Number.isFinite(n) ? n.toFixed(4) + '%' : '—';
  }

  function scoreChart(score) {
    if (!score) return null;
    return chartFromApiRef({
      chart_id: score.chart_id,
      song_id: score.song_id,
      difficulty: score.difficulty
    });
  }

  function scoreLevelText(score) {
    if (score && score.level !== null && score.level !== undefined && score.level !== '') {
      return String(score.level);
    }
    if (!score || score.level_num === null || score.level_num === undefined || score.level_num === '') return '—';
    var n = Number(score.level_num);
    return Number.isFinite(n) ? n.toFixed(1) : '—';
  }

  function scoreTitleHtml(score) {
    var title = esc(score.title || '未收录曲目');
    var chart = scoreChart(score);
    return chart ? '<a href="' + chartLink(chart.index) + '">' + title + '</a>' : title;
  }

  function scoreChartActionsHtml(score, includePath) {
    var chart = scoreChart(score);
    if (!chart) return '<span class="score-unlinked">谱面库未收录</span>';
    return '<a class="ghost-btn compact" href="' + chartLink(chart.index) + '">详情</a>' +
      (includePath ? '<a class="ghost-btn compact" href="#/path/' + chart.index + '">练法</a>' : '');
  }

  function fmtDateTimeSeconds(value) {
    if (!value) return '—';
    var date = new Date(value);
    if (isNaN(date.getTime())) return String(value);
    function pad(n) { return n < 10 ? '0' + n : String(n); }
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate()) +
      ' ' + pad(date.getHours()) + ':' + pad(date.getMinutes()) + ':' + pad(date.getSeconds());
  }

  function reviewStatCardHtml(label, value, sub) {
    return '<div class="review-stat-card">' +
      '<span class="review-stat-label">' + esc(label) + '</span>' +
      '<b class="review-stat-value">' + esc(value) + '</b>' +
      '<span class="review-stat-sub">' + esc(sub) + '</span>' +
    '</div>';
  }

  function reviewBarListHtml(rows, labelKey, countKey, subFn) {
    rows = rows || [];
    var max = 0;
    rows.forEach(function (row) {
      var n = Number(row && row[countKey]);
      if (Number.isFinite(n) && n > max) max = n;
    });
    if (max <= 0) max = 1;
    return '<div class="tag-bars review-bars">' + rows.map(function (row) {
      var label = String((row && row[labelKey]) || '—');
      var count = Number(row && row[countKey]);
      var width = Number.isFinite(count) && count > 0 ? Math.max(2, (count / max) * 100) : 0;
      var sub = subFn ? subFn(row) : '';
      return '<div class="review-bar-row">' +
        '<div class="tag-bar-head"><span>' + esc(label) + '</span>' +
          '<span class="tag-value">' + esc(fmtInt(count)) + '</span></div>' +
        '<div class="bar-track"><span style="width:' + width.toFixed(1) + '%"></span></div>' +
        (sub ? '<div class="review-bar-sub">' + sub + '</div>' : '') +
      '</div>';
    }).join('') + '</div>';
  }

  function reviewDifficultyBarsHtml(data) {
    return reviewBarListHtml(data.difficulty_distribution || [], 'difficulty', 'count', function (row) {
      var parts = ['PC ' + fmtInt(row.pc)];
      if (row.average_achievement !== null && row.average_achievement !== undefined) {
        parts.push('均 ' + fmtFixed(row.average_achievement, 2) + '%');
      }
      if (row.excluded_from_rating) parts.push('不计入总达成率 / Rating');
      return esc(parts.join(' · '));
    });
  }

  function reviewRateDetailsHtml(data) {
    var s = data.summary || {};
    var rate = s.total_achievement_average;
    var rows = (data.difficulty_distribution || []).filter(function (row) {
      return row.average_achievement !== null && row.average_achievement !== undefined;
    });
    var bars = rows.map(function (row) {
      var avg = Number(row.average_achievement);
      var width = Math.max(0, Math.min(100, avg));
      return '<div class="review-bar-row">' +
        '<div class="tag-bar-head"><span>' + esc(row.difficulty) + '</span>' +
          '<span class="tag-value">' + fmtFixed(avg, 2) + '% · ' + esc(fmtInt(row.count)) + ' 首</span></div>' +
        '<div class="bar-track"><span style="width:' + width.toFixed(1) + '%"></span></div>' +
      '</div>';
    }).join('');
    return '<details class="review-details review-rate-details">' +
      '<summary><span>总达成率 <b>' + (rate === null || rate === undefined ? '—' : fmtFixed(rate, 2) + '%') + '</b></span>' +
        '<span>不含宴 · ' + esc(fmtInt(s.rated_count)) + ' 首 · 按难度展开</span></summary>' +
      '<div class="tag-bars review-bars">' + bars + '</div>' +
      '<p class="review-note">总达成率用账号当前的汇总；平均不含宴。PC、FC、FS 来自最近一次扫码同步。</p>' +
    '</details>';
  }

  function reviewActivityTitleHtml(activity) {
    var chart = activity.chart_id ? chartFromApiRef({
      chart_id: activity.chart_id,
      song_id: activity.song_id,
      difficulty: activity.difficulty
    }) : null;
    var title = esc(activity.title || '未收录曲目');
    return chart ? '<a href="' + chartLink(chart.index) + '">' + title + '</a>' : title;
  }

  function reviewActivityListHtml(data) {
    var activities = data.activities || [];
    var meta = data.activity_meta || {};
    var note = meta.note || '最近 15 条活动，不是每一局成绩；已过滤非游玩事件。';
    if (!activities.length) {
      return '<p class="review-note">' + esc(note) + '</p><p class="muted">当前没有可显示的游玩活动。</p>';
    }
    var rows = activities.map(function (item) {
      var current = item.current;
      var currentHtml = current
        ? '<b>' + fmtAchievement(current.achievement) + '</b>' +
          '<span>当前最佳成绩 · PC ' + esc(fmtInt(current.play_count)) +
            (current.rating !== null && current.rating !== undefined ? ' · 单曲 Rating ' + esc(fmtInt(current.rating)) : '') +
          '</span>'
        : '<span>当前成绩里找不到这张谱</span>';
      return '<div class="review-activity-row">' +
        '<div class="review-activity-cover">' + coverHtml(item.song_id, item.title, 'cover-sm') + '</div>' +
        '<div class="review-activity-main">' +
          '<div class="review-activity-title">' + reviewActivityTitleHtml(item) +
            ' <span class="badge diff-' + diffClass(item.difficulty) + '">' + esc(item.difficulty) + '</span>' +
            (item.level_text ? ' <span class="score-level">' + esc(item.level_text) + '</span>' : '') +
          '</div>' +
          '<div class="review-activity-meta">' + esc(item.time_text || '时间未知') +
            (item.is_utage ? ' · 宴不计入 Rating' : '') + '</div>' +
        '</div>' +
        '<div class="review-activity-score">' + currentHtml + '</div>' +
      '</div>';
    }).join('');
    return '<p class="review-note">' + esc(note) +
      (meta.filtered_count ? '（去掉了 ' + esc(meta.filtered_count) + ' 条不是游玩的活动）' : '') + '</p>' +
      '<div class="review-activity-list">' + rows + '</div>';
  }

  function reviewCourseListHtml(data) {
    var courses = data.courses || [];
    var meta = data.course_meta || {};
    if (!courses.length) return '<p class="muted">暂无课程记录。</p>';
    var rows = courses.map(function (item) {
      var dates = [];
      if (item.best_achievement_date) dates.push('最佳 ' + item.best_achievement_date);
      if (item.last_play_date) dates.push('最近 ' + item.last_play_date);
      return '<div class="review-course-row">' +
        '<div class="review-course-main">' +
          '<div class="review-course-title"><b>' + esc(item.course_name) + '</b>' +
            (item.mapped ? ' <span class="review-id">#' + esc(item.course_id) + '</span>' : '') + '</div>' +
          '<div class="review-course-meta">最佳 ' + fmtAchievement(item.best_achievement) +
            ' · PC ' + esc(fmtInt(item.play_count)) +
            ' · 最近一次通过：' + (item.is_last_clear ? '是' : '否') + '</div>' +
        '</div>' +
        '<div class="review-course-date">' + esc(dates.join(' / ') || '日期未知') + '</div>' +
      '</div>';
    }).join('');
    return '<p class="review-note">' + esc(meta.note || '') + '</p>' +
      '<div class="review-course-list">' + rows + '</div>';
  }

  function reviewTopPlayedHtml(data) {
    var rows = data.top_played || [];
    if (!rows.length) return '<p class="muted">暂无 PC 记录。</p>';
    return '<div class="review-top-list">' + rows.map(function (item, i) {
      var chart = scoreChart(item);
      var title = chart ? '<a href="' + chartLink(chart.index) + '">' + esc(item.title) + '</a>' : esc(item.title);
      return '<div class="review-top-row">' +
        '<span class="review-top-rank">' + (i + 1) + '</span>' +
        '<div class="review-top-main">' +
          '<div class="review-top-title">' + title +
            ' <span class="badge diff-' + diffClass(item.difficulty) + '">' + esc(item.difficulty) + '</span>' +
            (item.level ? ' <span class="score-level">' + esc(item.level) + '</span>' : '') + '</div>' +
          '<div class="review-top-meta">达成率 ' + fmtAchievement(item.achievement) +
            (item.rating !== null && item.rating !== undefined ? ' · 单曲 Rating ' + esc(fmtInt(item.rating)) : '') + '</div>' +
        '</div>' +
        '<b class="review-top-pc">PC ' + esc(fmtInt(item.play_count)) + '</b>' +
      '</div>';
    }).join('') + '</div>';
  }

  function reviewStatusPillsHtml(data) {
    function pills(rows) {
      return (rows || []).filter(function (row) { return Number(row.count) > 0; }).map(function (row) {
        return '<span class="review-pill"><b>' + esc(row.label) + '</b> ' + esc(fmtInt(row.count)) + '</span>';
      }).join('');
    }
    return '<div class="review-pill-group"><span class="review-pill-label">连击</span>' +
        (pills(data.combo_distribution) || '<span class="muted">暂无</span>') + '</div>' +
      '<div class="review-pill-group"><span class="review-pill-label">同步</span>' +
        (pills(data.sync_distribution) || '<span class="muted">暂无</span>') + '</div>';
  }

  function reviewDistributionHtml(data) {
    var s = data.summary || {};
    var levelBars = reviewBarListHtml(data.level_distribution || [], 'level', 'count', function (row) {
      return esc('PC ' + fmtInt(row.pc));
    });
    return '<section class="panel review-panel">' +
      '<div class="review-section-head"><h2>PC 与成绩分布</h2>' +
        '<span class="review-section-meta">总 PC ' + esc(fmtInt(s.total_pc)) + '</span></div>' +
      '<div class="review-two-col">' +
        '<div><h3 class="review-subhead">按难度</h3>' + reviewDifficultyBarsHtml(data) + '</div>' +
        '<div><h3 class="review-subhead">评级分布</h3>' +
          reviewBarListHtml(data.rank_distribution || [], 'rank', 'count', null) + '</div>' +
      '</div>' +
      '<details class="review-details"><summary><span>按定数段</span><span>展开分布</span></summary>' +
        levelBars + '<p class="review-note">按定数整数分段；没收录的谱面单独列出；宴不计入总达成率。</p></details>' +
      '<h3 class="review-subhead">玩得最多的曲</h3>' + reviewTopPlayedHtml(data) +
      '<h3 class="review-subhead">FC / FS / AP <button type="button" class="ghost-btn compact review-fc-link" data-scores-view="fc">FC/AP 细分 →</button></h3>' + reviewStatusPillsHtml(data) +
    '</section>';
  }

  function historyDelta(value) {
    var n = Number(value);
    if (!Number.isFinite(n)) return '—';
    return (n >= 0 ? '+' : '') + Math.round(n);
  }

  function reviewHistoryHtml(data) {
    var count = Number(data.history_count) || 0;
    var entries = data.history || [];
    var note = '<p class="review-note">历史记录从现在开始：每次扫码绑定、自动或手动刷新会记一条；过去的 Rating / B50 补不回来。</p>';
    if (!count) {
      return '<section class="panel review-panel"><div class="review-section-head"><h2>历史记录</h2>' +
        '<span class="review-section-meta">0 条</span></div>' +
        '<p class="muted">还没有历史记录。下次扫码绑定或刷新成绩后开始记录。</p>' + note + '</section>';
    }
    var latest = entries[entries.length - 1];
    var previous = entries.length >= 2 ? entries[entries.length - 2] : null;
    var delta = '';
    if (previous) {
      delta = '<div class="review-history-delta">' +
        '<span>Rating ' + historyDelta(Number(latest.rating) - Number(previous.rating)) + '</span>' +
        '<span>PC ' + historyDelta(Number(latest.total_pc) - Number(previous.total_pc)) + '</span>' +
        '<span>最近 ' + esc(fmtDateTimeSeconds(latest.at)) + '</span></div>';
    } else {
      delta = '<p class="review-note">现在只有 1 条记录；有 2 条后才会显示 Rating / PC 变化。</p>';
    }
    var rows = entries.slice().reverse().map(function (item) {
      return '<div class="review-history-row">' +
        '<span>' + esc(fmtDateTimeSeconds(item.at)) + '</span>' +
        '<span>Rating ' + esc(fmtInt(item.rating)) + '</span>' +
        '<span>PC ' + esc(fmtInt(item.total_pc)) + '</span>' +
        '<span>段位 ' + esc(fmtInt(item.course_rank)) + '</span>' +
      '</div>';
    }).join('');
    return '<section class="panel review-panel"><div class="review-section-head"><h2>历史记录</h2>' +
      '<span class="review-section-meta">' + esc(fmtInt(count)) + ' 条</span></div>' + delta +
      '<div class="review-history-list">' + rows + '</div>' + note + '</section>';
  }

  function reviewFavoriteCardsHtml(data) {
    var favorites = data.favorites || [];
    if (!favorites.length) return '<p class="muted">暂无收藏曲目。</p>';
    return '<div class="review-favorite-grid">' + favorites.map(function (item) {
      var chart = chartFromApiRef({ chart_id: item.chart_id, song_id: item.song_id });
      var content = coverHtml(item.song_id, item.title, 'cover-sm') +
        '<span class="review-favorite-title">' + esc(item.title) + '</span>';
      return chart ? '<a class="review-favorite-card" href="' + chartLink(chart.index) + '">' + content + '</a>'
        : '<div class="review-favorite-card">' + content + '</div>';
    }).join('') + '</div>';
  }

  function reviewRecommendationsHtml(data) {
    var recs = data.recommendations || [];
    if (!recs.length) return '<p class="muted">暂无官方推荐。</p>';
    var rows = recs.map(function (item) {
      var chart = chartFromApiRef({ chart_id: item.chart_id, song_id: item.music_id, difficulty: item.difficulty });
      var title = chart ? '<a href="' + chartLink(chart.index) + '">' + esc(item.title) + '</a>' : esc(item.title);
      return '<div class="review-rec-row">' +
        '<span class="review-rec-title">' + title + '</span>' +
        '<span class="badge diff-' + diffClass(item.difficulty) + '">' + esc(item.difficulty) + '</span>' +
        (item.level_text ? '<span class="score-level">' + esc(item.level_text) + '</span>' : '') +
        (item.average_achievement !== null && item.average_achievement !== undefined
          ? '<span class="review-rec-avg">均 ' + fmtAchievement(item.average_achievement) + '</span>' : '') +
      '</div>';
    }).join('');
    return '<details class="review-details"><summary><span>官方推荐 ' + esc(fmtInt(recs.length)) + ' 首</span>' +
      '<span>展开查看</span></summary><div class="review-rec-list">' + rows + '</div></details>';
  }

  function reviewFavoritesHtml(data) {
    var favoriteMeta = data.favorite_meta || {};
    var recMeta = data.recommendation_meta || {};
    return '<section class="panel review-panel"><div class="review-section-head"><h2>收藏 / 官方推荐</h2>' +
      '<span class="review-section-meta">先看这里</span></div>' +
      '<h3 class="review-subhead">收藏 · ' + esc(fmtInt(favoriteMeta.song_count || 0)) + ' 首</h3>' +
      reviewFavoriteCardsHtml(data) +
      (favoriteMeta.item_count ? '<p class="review-note">另有 ' + esc(fmtInt(favoriteMeta.item_count)) + ' 个不是歌曲的收藏，这里没展开。</p>' : '') +
      reviewRecommendationsHtml(data) + '</section>';
  }

  function reviewBoundariesHtml(data) {
    var items = data.boundaries || [];
    if (!items.length) return '';
    return '<section class="panel review-boundaries"><h2>数据说明</h2><ul>' +
      items.map(function (item) { return '<li>' + esc(item) + '</li>'; }).join('') +
    '</ul></section>';
  }

  function reviewMetaText(meta) {
    if (!meta) return '';
    var parts = [];
    if (meta.pc_stale) {
      if (meta.full_scan_at) parts.push('PC / FC / FS 来自 ' + fmtDateTime(meta.full_scan_at) + ' 的扫码同步');
      if (meta.last_updated_at) parts.push('达成率 / B50 自动更新于 ' + fmtDateTime(meta.last_updated_at));
    } else if (meta.last_updated_at) {
      parts.push('扫码同步于 ' + fmtDateTime(meta.last_updated_at));
    }
    if (meta.auto_refresh_available === false) parts.push('自动更新暂不可用');
    else if (meta.auto_refresh_last_error) parts.push('自动更新失效，请重新启用');
    else if (meta.auto_refresh_enabled === true) parts.push('自动更新已启用');
    else if (meta.auto_refresh_enabled === false) parts.push('自动更新暂未启用');
    return parts.join(' · ');
  }

  function reviewHtml(data) {
    var s = data.summary || {};
    var metaText = reviewMetaText(data.meta);
    var dateLine = '首次游玩 ' + esc(s.first_play_date || '—') + ' · 最近游玩 ' + esc(s.last_play_date || '—') +
      (s.last_region_name ? ' · ' + esc(s.last_region_name) : '');
    return '<header class="review-head">' +
        '<p class="eyebrow">PC REVIEW</p>' +
        '<div class="review-head-row"><div>' +
          '<h1>回顾</h1>' +
          '<p class="review-sub">当前账号' + (data.user_name ? ' · ' + esc(data.user_name) : '') +
            ' · ' + esc(s.course_rank_name || '—') + '</p>' +
          (metaText ? '<p class="data-meta">' + esc(metaText) + '</p>' : '') +
        '</div><a class="ghost-btn compact" href="#/scores">全成绩 →</a></div>' +
      '</header>' +
      fortuneCardHtml((data.user_name || '') + '|' + (s.rating || ''), data.user_name || '今日签') +
      '<div class="review-summary-grid">' +
        reviewStatCardHtml('Rating', fmtRating(s.rating),
          '最高 ' + fmtRating(s.highest_rating) + ' · B35 ' + fmtRating(s.b35) + ' + B15 ' + fmtRating(s.b15)) +
        reviewStatCardHtml('段位', (s.course_rank_name || '—') + ' / ' + (s.class_rank_name || '—'),
          '课程段位 ' + fmtInt(s.course_rank) + ' · 等级 ' + fmtInt(s.class_rank)) +
        reviewStatCardHtml('总 PC', fmtInt(s.total_pc),
          '全成绩 ' + fmtInt(s.score_count) + ' 首 · 宴 ' + fmtInt(s.utage_count) + ' 首') +
        reviewStatCardHtml('总 Sync / 总 DX 分', fmtInt(s.total_sync) + ' / ' + fmtInt(s.total_dx),
          'Sync 总数 · DX 总分') +
      '</div>' +
      '<p class="review-date-line">' + dateLine + '</p>' +
      reviewRateDetailsHtml(data) +
      '<section class="panel review-panel">' +
        '<div class="review-section-head"><h2>最近游玩</h2>' +
          '<span class="review-section-meta">' + esc(fmtInt(data.activity_meta && data.activity_meta.source_count)) + ' 条活动</span></div>' +
        reviewActivityListHtml(data) +
      '</section>' +
      '<section class="panel review-panel">' +
        '<div class="review-section-head"><h2>段位和课程记录</h2>' +
          '<span class="review-section-meta">' + esc(fmtInt(data.course_meta && data.course_meta.count)) + ' 条课程记录</span></div>' +
        reviewCourseListHtml(data) +
      '</section>' +
      reviewDistributionHtml(data) +
      reviewHistoryHtml(data) +
      reviewFavoritesHtml(data) +
      reviewBoundariesHtml(data);
  }

  function reviewErrorHtml(message) {
    return '<header class="review-head"><p class="eyebrow">PC REVIEW</p><h1>回顾</h1></header>' +
      '<div class="b50-state-card"><h2>回顾暂不可用</h2><p class="b50-notice">' + esc(message) + '</p>' +
      '<div class="b50-state-actions"><a class="primary-btn compact" href="#/b50">去绑定 B50</a></div></div>';
  }

  function renderReview() {
    setTitle('回顾');
    appEl.innerHTML = '<section class="review-page" id="reviewPage"><div class="b50-state-card">' +
      '<div class="loading-inline"><span class="spinner"></span>正在整理回顾…</div></div></section>';
    var page = document.getElementById('reviewPage');
    fetchJsonApi('/api/review').then(function (result) {
      if (!pageAlive(page)) return;
      var data = result.data;
      if (result.response.ok && data && data.ok === true) {
        page.innerHTML = reviewHtml(data);
        return;
      }
      page.innerHTML = reviewErrorHtml((data && data.error) || '回顾数据读取失败，请稍后重试');
    }).catch(function () {
      if (pageAlive(page)) page.innerHTML = reviewErrorHtml('回顾数据读取失败，请稍后重试');
    });
  }

  function filteredScoreRows(rows, filters) {
    var q = String(filters.query || '').trim().toLowerCase();
    var minRaw = String(filters.levelMin === null || filters.levelMin === undefined ? '' : filters.levelMin).trim();
    var maxRaw = String(filters.levelMax === null || filters.levelMax === undefined ? '' : filters.levelMax).trim();
    var minLevel = minRaw === '' ? null : Number(minRaw);
    var maxLevel = maxRaw === '' ? null : Number(maxRaw);
    if (minLevel !== null && !Number.isFinite(minLevel)) minLevel = null;
    if (maxLevel !== null && !Number.isFinite(maxLevel)) maxLevel = null;
    var out = (rows || []).filter(function (row) {
      if (filters.difficulty && row.difficulty !== filters.difficulty) return false;
      if (filters.rank && row.rate !== filters.rank) return false;
      if (filters.combo === 'fc' && !(Number(row.combo_status) >= 1)) return false;
      if (filters.combo === 'ap' && !(Number(row.combo_status) >= 3)) return false;
      if (filters.sync === 'fs' && !(Number(row.sync_status) >= 1)) return false;
      if (filters.sync === 'fdx' && !(Number(row.sync_status) >= 3)) return false;
      if (filters.sync === 'sync' && Number(row.sync_status) !== 5) return false;
      if (minLevel !== null || maxLevel !== null) {
        var lv = Number(row.level_num);
        if (row.level_num === null || row.level_num === undefined || !Number.isFinite(lv)) return false;
        if (minLevel !== null && lv < minLevel) return false;
        if (maxLevel !== null && lv > maxLevel) return false;
      }
      if (q) {
        var als = aliases[String(row.song_id)] || [];
        var hay = [row.title, row.song_id, row.chart_id, als.join(' ')].join('\n').toLowerCase();
        if (hay.indexOf(q) < 0) return false;
      }
      return true;
    });
    return out.sort(function (a, b) {
      if (filters.sort === 'achievement') return Number(b.achievement || 0) - Number(a.achievement || 0);
      if (filters.sort === 'level') {
        var al = a.level_num === null || a.level_num === undefined ? -1 : Number(a.level_num);
        var bl = b.level_num === null || b.level_num === undefined ? -1 : Number(b.level_num);
        return bl - al || Number(b.achievement || 0) - Number(a.achievement || 0);
      }
      if (filters.sort === 'pc') return Number(b.play_count || 0) - Number(a.play_count || 0);
      var ar = a.rating === null || a.rating === undefined ? -1 : Number(a.rating);
      var br = b.rating === null || b.rating === undefined ? -1 : Number(b.rating);
      return br - ar || Number(b.achievement || 0) - Number(a.achievement || 0);
    });
  }

  function scoresTabsHtml(active) {
    return '<nav class="scores-tabs" aria-label="成绩视图">' + SCORE_VIEWS.map(function (item) {
      return '<button type="button" class="scores-tab' + (item[0] === active ? ' active' : '') +
        '" data-scores-view="' + item[0] + '">' + esc(item[1]) + '</button>';
    }).join('') + '</nav>';
  }

  function scoresViewTitle(view) {
    var found = SCORE_VIEWS.filter(function (item) { return item[0] === view; })[0];
    return found ? found[1] : '全成绩';
  }

  function scoreCardHtml(score) {
    var rating = score.rating === null || score.rating === undefined ? '不参与' : fmtInt(score.rating);
    return '<article class="score-card">' +
      '<div class="score-card-main">' +
        '<div class="score-card-cover">' + coverHtml(score.song_id, score.title, 'cover-sm') + '</div>' +
        '<div class="score-card-title-wrap">' +
          '<div class="score-card-title">' + scoreTitleHtml(score) +
            ' <span class="badge diff-' + diffClass(score.difficulty) + '">' + esc(score.difficulty) + '</span>' +
            ' <span class="score-level">' + esc(scoreLevelText(score)) + '</span></div>' +
          '<div class="score-card-meta">' +
            '评级 ' + esc(score.rate || '—') +
            ' · 定数 ' + esc(scoreLevelText(score)) +
            ' · ' + (score.is_utage ? '宴不参与 Rating' : (score.featured ? '谱面库' : '谱面库未收录')) +
          '</div>' +
        '</div>' +
      '</div>' +
      '<div class="score-card-stats">' +
        '<div><span>达成率</span><b>' + fmtAchievement(score.achievement) + '</b></div>' +
        '<div><span>单曲 Rating</span><b>' + esc(rating) + '</b></div>' +
        '<div><span>DX 分</span><b>' + esc(dashValue(score.dx_score)) + '</b></div>' +
        '<div><span>PC</span><b>' + esc(fmtInt(score.play_count)) + '</b></div>' +
        '<div><span>连击</span><b>' + esc(score.fc || '—') + '</b></div>' +
        '<div><span>同步</span><b>' + esc(score.fs || '—') + '</b></div>' +
      '</div>' +
      '<div class="score-card-actions">' + scoreChartActionsHtml(score, true) + '</div>' +
    '</article>';
  }

  function scorePagerHtml(total, page) {
    var pages = Math.max(1, Math.ceil(total / SCORE_PAGE_SIZE));
    return '<div class="scores-pager">' +
      '<button type="button" class="pager-btn" id="scoresPrev"' + (page <= 1 ? ' disabled' : '') + '>上一页</button>' +
      '<span class="pager-status">第 ' + page + ' / ' + pages + ' 页 · 共 ' + fmtInt(total) + ' 首</span>' +
      '<button type="button" class="pager-btn" id="scoresNext"' + (page >= pages ? ' disabled' : '') + '>下一页</button>' +
    '</div>';
  }

  function renderScoresResults(page, rows) {
    var results = page.querySelector('#scoresResults');
    var pager = page.querySelector('#scoresPagerStatus');
    if (!results || !pager) return;
    var filtered = filteredScoreRows(rows, state.scores);
    var pages = Math.max(1, Math.ceil(filtered.length / SCORE_PAGE_SIZE));
    if (state.scores.page > pages) state.scores.page = pages;
    if (state.scores.page < 1) state.scores.page = 1;
    var start = (state.scores.page - 1) * SCORE_PAGE_SIZE;
    var slice = filtered.slice(start, start + SCORE_PAGE_SIZE);
    results.innerHTML = slice.length
      ? '<div class="score-card-list">' + slice.map(scoreCardHtml).join('') + '</div>'
      : '<div class="empty-state"><div class="empty-icon">∅</div><p>没有符合当前条件的成绩。</p></div>';
    pager.innerHTML = scorePagerHtml(filtered.length, state.scores.page);
    var prev = page.querySelector('#scoresPrev');
    var next = page.querySelector('#scoresNext');
    if (prev) prev.addEventListener('click', function () {
      if (state.scores.page > 1) { state.scores.page -= 1; renderScoresResults(page, rows); }
    });
    if (next) next.addEventListener('click', function () {
      var totalPages = Math.max(1, Math.ceil(filtered.length / SCORE_PAGE_SIZE));
      if (state.scores.page < totalPages) { state.scores.page += 1; renderScoresResults(page, rows); }
    });
  }

  function scoresPageHtml(data) {
    var s = state.scores;
    var rankOptions = '<option value="">全部评级</option>' + SCORE_RANKS.map(function (rank) {
      return '<option value="' + esc(rank) + '"' + (s.rank === rank ? ' selected' : '') + '>' + esc(rank) + '</option>';
    }).join('');
    var diffOptions = '<option value="">全部难度</option>' + DIFF_NAMES.map(function (name) {
      return '<option value="' + esc(name) + '"' + (s.difficulty === name ? ' selected' : '') + '>' + esc(name) + '</option>';
    }).join('');
    var sortOptions = [
      ['rating', 'Rating 高 → 低'], ['achievement', '达成率高 → 低'],
      ['level', '等级高 → 低'], ['pc', 'PC 高 → 低']
    ].map(function (item) {
      return '<option value="' + item[0] + '"' + (s.sort === item[0] ? ' selected' : '') + '>' + item[1] + '</option>';
    }).join('');
    return '<header class="scores-head"><p class="eyebrow">ALL SCORES</p>' +
        '<div class="scores-head-row"><div><h1>全成绩</h1>' +
        '<p class="scores-sub">当前账号 · ' + esc(fmtInt(data.score_count)) + ' 首 · 总 PC ' +
          esc(fmtInt(data.total_pc)) + ' · Rating ' + fmtRating(data.rating) + '</p>' +
        '<p class="data-meta">来自当前账号已同步的成绩；没打过的歌不在本页。宴不计入单曲 Rating。</p></div>' +
        '<a class="ghost-btn compact" href="#/review">回顾 →</a></div></header>' +
      '<section class="panel scores-filters">' +
        '<div class="scores-filter-grid">' +
          '<label class="field score-search"><span class="field-label">搜索曲名 / 别名 / 曲 ID</span>' +
            '<input id="scoreQuery" type="search" autocomplete="off" placeholder="例如：Love You、11835" value="' + esc(s.query) + '"></label>' +
          '<label class="field"><span class="field-label">难度</span><select id="scoreDifficulty">' + diffOptions + '</select></label>' +
          '<label class="field"><span class="field-label">评级</span><select id="scoreRank">' + rankOptions + '</select></label>' +
        '</div>' +
        '<div class="scores-filter-grid scores-filter-grid-2">' +
          '<label class="field"><span class="field-label">等级/定数 ≥</span><input id="scoreLevelMin" type="number" step="0.1" inputmode="decimal" placeholder="例如 13.0" value="' + esc(s.levelMin) + '"></label>' +
          '<label class="field"><span class="field-label">等级/定数 ≤</span><input id="scoreLevelMax" type="number" step="0.1" inputmode="decimal" placeholder="例如 14.5" value="' + esc(s.levelMax) + '"></label>' +
          '<label class="field"><span class="field-label">连击状态</span><select id="scoreCombo">' +
            '<option value=""' + (s.combo === '' ? ' selected' : '') + '>全部</option>' +
            '<option value="fc"' + (s.combo === 'fc' ? ' selected' : '') + '>FC 或以上</option>' +
            '<option value="ap"' + (s.combo === 'ap' ? ' selected' : '') + '>AP 或以上</option>' +
          '</select></label>' +
          '<label class="field"><span class="field-label">同步状态</span><select id="scoreSync">' +
            '<option value=""' + (s.sync === '' ? ' selected' : '') + '>全部</option>' +
            '<option value="fs"' + (s.sync === 'fs' ? ' selected' : '') + '>FS 或以上</option>' +
            '<option value="fdx"' + (s.sync === 'fdx' ? ' selected' : '') + '>FDX 或以上</option>' +
            '<option value="sync"' + (s.sync === 'sync' ? ' selected' : '') + '>SYNC</option>' +
          '</select></label>' +
          '<label class="field"><span class="field-label">排序</span><select id="scoreSort">' + sortOptions + '</select></label>' +
        '</div>' +
        '<div class="scores-filter-foot"><span class="muted">本页只读当前账号；筛选在浏览器本地完成。</span>' +
          '<button type="button" class="ghost-btn compact" id="scoreReset">清空筛选</button></div>' +
      '</section>' +
      '<section class="scores-results-wrap" id="scoresResults"></section>' +
      '<div id="scoresPagerStatus"></div>';
  }

  function scoreTableStatus(view) {
    return { complete: 'complete', incomplete: 'incomplete', unplayed: 'unplayed', constant: 'all' }[view] || 'all';
  }

  function scoreTableParams(view, page) {
    var t = state.scores.table;
    var params = new URLSearchParams();
    params.set('status', scoreTableStatus(view));
    params.set('page', String(Math.max(1, Number(page) || 1)));
    params.set('page_size', '40');
    if (t.query.trim()) params.set('q', t.query.trim());
    if (t.difficulty) params.set('difficulty', t.difficulty);
    if (t.levelMin !== '') params.set('level_min', t.levelMin);
    if (t.levelMax !== '') params.set('level_max', t.levelMax);
    if (t.combo) params.set('combo', t.combo);
    if (t.sync) params.set('sync', t.sync);
    if (t.rank) params.set('rank', t.rank);
    return params.toString();
  }

  function progressCoverageHtml(summary) {
    var c = summary.coverage;
    var extra = [];
    if (c.utage) extra.push('宴 ' + fmtInt(c.utage) + ' 首单独列');
    if (c.missing_features) extra.push('谱面资料缺失 ' + fmtInt(c.missing_features) + ' 首');
    if (c.other_region) extra.push('其他区域 ' + fmtInt(c.other_region) + ' 首');
    if (c.unknown_region) extra.push('区域不明 ' + fmtInt(c.unknown_region) + ' 首');
    if (c.duplicate_chart_ids_ignored) extra.push('去掉 ' + fmtInt(c.duplicate_chart_ids_ignored) + ' 个重复谱面');
    if (c.stats_missing) extra.push('暂无全服平均 ' + fmtInt(c.stats_missing) + ' 张');
    return '<section class="panel scores-coverage">' +
      '<div class="scores-coverage-grid">' +
        '<div><span>国服定数表</span><b>' + fmtInt(c.cn_library) + '</b><small>不重复谱面</small></div>' +
        '<div><span>完成（≥80%）</span><b>' + fmtInt(c.complete) + '</b><small>有成绩且达成率达标</small></div>' +
        '<div><span>未完成（<80%）</span><b>' + fmtInt(c.incomplete) + '</b><small>有成绩但未到 80%</small></div>' +
        '<div><span>未游玩</span><b>' + fmtInt(c.unplayed) + '</b><small>国服曲库无成绩</small></div>' +
      '</div>' +
      '<p class="scores-coverage-note">当前账号已同步的成绩 ' + fmtInt(c.raw_scores) + ' 首：国服匹配 ' + fmtInt(c.cn_matched) +
        ' 首；' + esc(extra.join('、') || '无额外缺口') +
        '。完成/未完成/未游玩分母为 ' + fmtInt(c.cn_library) + ' 张不重复的国服谱面；宴不算在内。' +
        '国服行数 ' + fmtInt(c.cn_rows) + '（有 ' + fmtInt(c.duplicate_chart_ids_ignored) + ' 个重复谱面）。</p>' +
    '</section>';
  }

  function fcCountGridHtml(title, counts, note) {
    return '<div class="progress-fc-card"><h3>' + esc(title) + '</h3>' +
      '<div class="progress-fc-values">' + ['FC', 'FC+', 'AP', 'AP+'].map(function (label) {
        return '<span><b>' + fmtInt((counts || {})[label] || 0) + '</b>' + esc(label) + '</span>';
      }).join('') + '</div>' +
      (note ? '<p class="muted">' + esc(note) + '</p>' : '') + '</div>';
  }

  function syncCountGridHtml(title, counts) {
    return '<div class="progress-fc-card"><h3>' + esc(title) + '</h3>' +
      '<div class="progress-fc-values">' + ['FS', 'FS+', 'FDX', 'FDX+', 'SYNC'].map(function (label) {
        return '<span><b>' + fmtInt((counts || {})[label] || 0) + '</b>' + esc(label) + '</span>';
      }).join('') + '</div></div>';
  }

  function progressMatrixHtml(title, buckets, order) {
    var keys = order || Object.keys(buckets || {});
    if (order) {
      keys = keys.filter(function (key) { return buckets && Object.prototype.hasOwnProperty.call(buckets, key); });
    }
    var rows = keys.map(function (key) {
      var b = buckets[key] || {};
      return '<tr><td>' + esc(key) + '</td><td>' + fmtInt(b.total) + '</td><td>' + fmtInt(b.complete) +
        '</td><td>' + fmtInt(b.incomplete) + '</td><td>' + fmtInt(b.unplayed) +
        '</td><td>' + fmtInt((b.fc || {}).FC) + '</td><td>' + fmtInt((b.fc || {})['FC+']) +
        '</td><td>' + fmtInt((b.fc || {}).AP) + '</td><td>' + fmtInt((b.fc || {})['AP+']) + '</td></tr>';
    }).join('');
    return '<div class="progress-breakdown"><h3>' + esc(title) + '</h3>' +
      '<div class="progress-table-wrap"><table class="progress-table"><thead><tr>' +
        '<th>分组</th><th>总数</th><th>完成</th><th>未完成</th><th>未游玩</th><th>FC</th><th>FC+</th><th>AP</th><th>AP+</th>' +
      '</tr></thead><tbody>' + rows + '</tbody></table></div></div>';
  }

  function progressStatsHtml(data) {
    var p = data.progress || {};
    var c = p.coverage || {};
    var difficultyOrder = DIFF_NAMES.filter(function (name) {
      return p.fc && p.fc.by_difficulty && Object.prototype.hasOwnProperty.call(p.fc.by_difficulty, name);
    });
    var levelOrder = Object.keys((p.fc && p.fc.by_level) || {}).sort(function (a, b) {
      if (a === '未收录') return 1;
      if (b === '未收录') return -1;
      return Number(b) - Number(a);
    });
    var statusOrder = ['complete', 'incomplete', 'unplayed'];
    var levelTotal = Object.keys((p.fc && p.fc.by_level) || {});
    var metaNote = data.meta ? dataMetaText(data.meta) : '';
    return '<header class="scores-head"><p class="eyebrow">FC / AP STATS</p>' +
        '<div class="scores-head-row"><div><h1>FC / AP 统计</h1>' +
          '<p class="scores-sub">和全成绩、回顾用同一份当前成绩；宴、其他区域和谱面资料缺失分数单独列出。</p>' +
          (metaNote ? '<p class="data-meta">' + esc(metaNote) + '</p>' : '') +
        '</div><a class="ghost-btn compact" href="#/review">回顾 →</a></div></header>' +
      progressCoverageHtml(p) +
      '<section class="panel progress-panel"><div class="review-section-head"><h2>全成绩 FC / AP（含宴、其他区域、未收录）</h2>' +
        '<span class="review-section-meta">和回顾的连击统计一致</span></div>' +
        '<div class="progress-fc-grid">' +
          fcCountGridHtml('全成绩', p.fc && p.fc.all, '全部 ' + fmtInt(c.raw_scores) + ' 首；包含宴和非国服。') +
          fcCountGridHtml('国服非宴', p.fc && p.fc.cn, '只算国服不重复、且你有成绩的谱面。') +
          fcCountGridHtml('宴（单独）', p.fc && p.fc.utage, '宴不算进国服定数表的分母。') +
        '</div>' +
        '<div class="progress-fc-grid progress-sync-grid">' +
          syncCountGridHtml('全成绩 FS / SYNC', p.sync && p.sync.all) +
          syncCountGridHtml('国服非宴 FS / SYNC', p.sync && p.sync.cn) +
          syncCountGridHtml('宴 FS / SYNC', p.sync && p.sync.utage) +
        '</div>' +
        '<p class="review-note">PC / FC / FS 来自最近一次扫码同步；自动更新只刷达成率/DX/B50，可能陈旧。' +
          '全成绩包含宴、其他区域、谱面资料缺失的分数；国服只算 ' + fmtInt(c.cn_library) + ' 张不重复谱面。</p>' +
      '</section>' +
      '<section class="panel progress-panel"><div class="review-section-head"><h2>细分</h2>' +
        '<span class="review-section-meta">FC/FC+/AP/AP+ 按难度 / 等级 / 完成状态</span></div>' +
        progressMatrixHtml('按难度', p.fc && p.fc.by_difficulty, difficultyOrder) +
        progressMatrixHtml('按等级（向下取整）', p.fc && p.fc.by_level, levelOrder) +
        progressMatrixHtml('按完成状态', p.fc && p.fc.by_status, statusOrder) +
        '<p class="review-note">完成：有成绩且达成率 ≥80%；未完成：有成绩但低于 80%；未游玩：没有成绩。' +
          '分母只算不重复的国服谱面；已忽略 ' + fmtInt(c.duplicate_chart_ids_ignored) + ' 个重复谱面。暂无全服平均 ' + fmtInt(c.stats_missing) + ' 张；' +
          'SSS+ ' + fmtInt((p.ranks && p.ranks.sss_plus && p.ranks.sss_plus.all) || 0) + ' / 国服 ' +
          fmtInt((p.ranks && p.ranks.sss_plus && p.ranks.sss_plus.cn) || 0) + '；SSS ' +
          fmtInt((p.ranks && p.ranks.sss && p.ranks.sss.all) || 0) + ' / 国服 ' +
          fmtInt((p.ranks && p.ranks.sss && p.ranks.sss.cn) || 0) + '。</p>' +
      '</section>';
  }

  function scoreTableFiltersHtml(view) {
    var t = state.scores.table;
    var diffOptions = '<option value="">全部难度</option>' + DIFF_NAMES.map(function (name) {
      return '<option value="' + esc(name) + '"' + (t.difficulty === name ? ' selected' : '') + '>' + esc(name) + '</option>';
    }).join('');
    var comboOptions = [['', '全部'], ['fc', 'FC 或以上'], ['ap', 'AP 或以上'],
      ['FC', '仅 FC'], ['FC+', '仅 FC+'], ['AP', '仅 AP'], ['AP+', '仅 AP+']];
    var syncOptions = [['', '全部'], ['fs', 'FS 或以上'], ['fdx', 'FDX 或以上'], ['sync', 'SYNC'],
      ['FS', '仅 FS'], ['FS+', '仅 FS+'], ['FDX', '仅 FDX'], ['FDX+', '仅 FDX+'], ['SYNC', '仅 SYNC']];
    var rankOptions = [['', '全部'], ['SSS+', 'SSS+'], ['SSS', 'SSS']];
    return '<section class="panel scores-filters progress-filters">' +
      '<div class="scores-filter-grid progress-filter-grid">' +
        '<label class="field score-search"><span class="field-label">搜索曲名 / 别名 / 曲 ID</span>' +
          '<input id="tableQuery" type="search" autocomplete="off" placeholder="例如：raputa、11835" value="' + esc(t.query) + '"></label>' +
        '<label class="field"><span class="field-label">难度</span><select id="tableDifficulty">' + diffOptions + '</select></label>' +
        '<label class="field"><span class="field-label">等级/定数 ≥</span><input id="tableLevelMin" type="number" step="0.1" inputmode="decimal" placeholder="例如 14.0" value="' + esc(t.levelMin) + '"></label>' +
        '<label class="field"><span class="field-label">等级/定数 ≤</span><input id="tableLevelMax" type="number" step="0.1" inputmode="decimal" placeholder="例如 14.5" value="' + esc(t.levelMax) + '"></label>' +
        '<label class="field"><span class="field-label">连击</span><select id="tableCombo">' + comboOptions.map(function (item) {
          return '<option value="' + esc(item[0]) + '"' + (t.combo === item[0] ? ' selected' : '') + '>' + esc(item[1]) + '</option>';
        }).join('') + '</select></label>' +
        '<label class="field"><span class="field-label">同步</span><select id="tableSync">' + syncOptions.map(function (item) {
          return '<option value="' + esc(item[0]) + '"' + (t.sync === item[0] ? ' selected' : '') + '>' + esc(item[1]) + '</option>';
        }).join('') + '</select></label>' +
        '<label class="field"><span class="field-label">评级</span><select id="tableRank">' + rankOptions.map(function (item) {
          return '<option value="' + esc(item[0]) + '"' + (t.rank === item[0] ? ' selected' : '') + '>' + esc(item[1]) + '</option>';
        }).join('') + '</select></label>' +
        '<button type="button" class="ghost-btn compact" id="tableReset">清空筛选</button>' +
      '</div>' +
      '<div class="scores-filter-foot"><span class="muted">按条件筛选 · 怎么算：完成 ≥80% / 未完成 <80% / 未游玩：没有成绩；' + esc(scoresViewTitle(view)) + '。</span></div>' +
    '</section>';
  }

  function scoreTableRowHtml(row) {
    var score = row.score || {};
    var statusLabel = row.status === 'complete' ? '完成' : (row.status === 'incomplete' ? '未完成' : '未游玩');
    var index = row.index;
    var inner = '<span class="progress-row-cover">' + coverHtml(row.song_id, row.title, 'cover-sm') + '</span>' +
      '<span class="progress-row-main"><strong class="progress-row-title">' + esc(row.title) + '</strong>' +
        '<span class="progress-row-meta"><span class="badge diff-' + diffClass(row.difficulty_name) + '">' + esc(row.difficulty_name || '未收录') + '</span> ' +
          '定数 ' + esc(row.level || '未收录') + ' · ' + esc(row.artist || '曲师未收录') +
          ' · ' + esc(row.version || '版本未收录') + '</span>' +
        '<span class="progress-row-note">' + (score.achievement !== null && score.achievement !== undefined
          ? '达成率 ' + fmtAchievement(score.achievement) + ' · 评级 ' + esc(score.rate || '—') + ' · FC ' + esc(score.fc || '—') + ' · FS ' + esc(score.fs || '—')
          : '没有成绩') + (row.stats_missing ? ' · 暂无全服平均' : '') + '</span>' +
      '</span>' +
      '<span class="progress-row-side"><span class="progress-status ' + esc(row.status) + '">' + statusLabel + '</span>' +
        '<small>' + (row.stats_missing ? '缺全服平均数据' : '') + '</small></span>';
    if (index === null || index === undefined) return '<div class="progress-row">' + inner + '</div>';
    return '<a class="progress-row" href="' + chartLink(index) + '">' + inner + '</a>';
  }

  function scoreTablePageHtml(data, view) {
    var subtitle = view === 'complete' ? '完成 = 有成绩且达成率 ≥80%' :
      (view === 'incomplete' ? '未完成 = 有成绩但达成率 <80%' :
        (view === 'unplayed' ? '未游玩 = 国服曲库里没有成绩' : '定数表 = 全部国服不重复谱面，以及我的状态'));
    var metaNote = data.meta ? dataMetaText(data.meta) : '';
    return '<header class="scores-head"><p class="eyebrow">SCORES TABLES</p>' +
        '<div class="scores-head-row"><div><h1>' + esc(scoresViewTitle(view)) + '</h1>' +
          '<p class="scores-sub">' + esc(subtitle) + ' · 国服曲库不重复谱面 ' + fmtInt(((data.summary || {}).coverage || {}).cn_library) + ' 张</p>' +
          (metaNote ? '<p class="data-meta">' + esc(metaNote) + '</p>' : '') +
        '</div><a class="ghost-btn compact" href="#/review">回顾 →</a></div></header>' +
      progressCoverageHtml(data.summary || {}) +
      scoreTableFiltersHtml(view) +
      '<div class="progress-list-head"><span id="tableCount">共 ' + fmtInt(data.total) + ' 张</span>' +
        '<span class="muted">第 ' + esc(data.page) + ' / ' + esc(data.pages) + ' 页</span></div>' +
      '<div class="progress-list">' + ((data.items || []).length ? data.items.map(scoreTableRowHtml).join('') : '<div class="empty-state"><div class="empty-icon">∅</div><p>没有符合条件的结果。</p></div>') + '</div>' +
      '<div class="scores-pager">' +
        '<button type="button" class="pager-btn" id="tablePrev"' + (data.page <= 1 ? ' disabled' : '') + '>上一页</button>' +
        '<span class="pager-status">第 ' + esc(data.page) + ' / ' + esc(data.pages) + ' 页</span>' +
        '<button type="button" class="pager-btn" id="tableNext"' + (data.page >= data.pages ? ' disabled' : '') + '>下一页</button>' +
      '</div>';
  }

  function scoresAccessErrorHtml(view, message) {
    return scoresTabsHtml(view) +
      '<header class="scores-head"><p class="eyebrow">SCORES</p><h1>' + esc(scoresViewTitle(view)) + '</h1></header>' +
      '<div class="b50-state-card"><h2>' + esc(scoresViewTitle(view)) + ' 暂不可用</h2>' +
      '<p class="b50-notice">' + esc(message || '请先请先到 B50 页扫码绑定') + '</p>' +
      '<div class="b50-state-actions"><a class="primary-btn compact" href="#/b50">去绑定 B50</a></div></div>';
  }

  function renderScoreTable(page, view) {
    var params = scoreTableParams(view, state.scores.table.page);
    page.innerHTML = scoresTabsHtml(view) + '<div class="b50-state-card">' +
      '<div class="loading-inline"><span class="spinner"></span>正在读取' + esc(scoresViewTitle(view)) + '…</div></div>';
    fetchJsonApi('/api/tables?' + params).then(function (result) {
      if (!pageAlive(page)) return;
      var data = result.data;
      if (!result.response.ok || !data || data.ok !== true) {
        page.innerHTML = scoresAccessErrorHtml(view, (data && data.error) || '成绩表读取失败，请稍后重试');
        return;
      }
      state.scores.table.page = data.page || 1;
      page.innerHTML = scoresTabsHtml(view) + scoreTablePageHtml(data, view);
      function rerender() {
        state.scores.table.page = 1;
        renderScoreTable(page, view);
      }
      var query = page.querySelector('#tableQuery');
      if (query) query.addEventListener('input', function () {
        clearTimeout(scoresSearchTimer);
        scoresSearchTimer = setTimeout(function () {
          if (!pageAlive(page)) return;
          state.scores.table.query = query.value;
          rerender();
        }, 140);
      });
      ['tableDifficulty', 'tableCombo', 'tableSync', 'tableRank'].forEach(function (id) {
        var el = page.querySelector('#' + id);
        if (!el) return;
        el.addEventListener('change', function () {
          if (id === 'tableDifficulty') state.scores.table.difficulty = el.value;
          else if (id === 'tableCombo') state.scores.table.combo = el.value;
          else if (id === 'tableSync') state.scores.table.sync = el.value;
          else state.scores.table.rank = el.value;
          rerender();
        });
      });
      ['tableLevelMin', 'tableLevelMax'].forEach(function (id) {
        var el = page.querySelector('#' + id);
        if (!el) return;
        el.addEventListener('input', function () {
          clearTimeout(scoresSearchTimer);
          scoresSearchTimer = setTimeout(function () {
            if (!pageAlive(page)) return;
            if (id === 'tableLevelMin') state.scores.table.levelMin = el.value;
            else state.scores.table.levelMax = el.value;
            rerender();
          }, 140);
        });
      });
      var reset = page.querySelector('#tableReset');
      if (reset) reset.addEventListener('click', function () {
        state.scores.table = { query: '', difficulty: '', levelMin: '', levelMax: '', combo: '', sync: '', rank: '', page: 1 };
        renderScoreTable(page, view);
      });
      var prev = page.querySelector('#tablePrev');
      var next = page.querySelector('#tableNext');
      if (prev) prev.addEventListener('click', function () {
        if (state.scores.table.page > 1) {
          state.scores.table.page -= 1;
          renderScoreTable(page, view);
        }
      });
      if (next) next.addEventListener('click', function () {
        if (state.scores.table.page < data.pages) {
          state.scores.table.page += 1;
          renderScoreTable(page, view);
        }
      });
    }).catch(function () {
      if (pageAlive(page)) page.innerHTML = scoresAccessErrorHtml(view, '成绩表读取失败，请稍后重试');
    });
  }

  function renderFcStats(page) {
    page.innerHTML = scoresTabsHtml('fc') + '<div class="b50-state-card">' +
      '<div class="loading-inline"><span class="spinner"></span>正在读取 FC / AP 统计…</div></div>';
    fetchJsonApi('/api/progress').then(function (result) {
      if (!pageAlive(page)) return;
      var data = result.data;
      if (!result.response.ok || !data || data.ok !== true) {
        page.innerHTML = scoresAccessErrorHtml('fc', (data && data.error) || 'FC / AP 统计读取失败，请稍后重试');
        return;
      }
      page.innerHTML = scoresTabsHtml('fc') + progressStatsHtml(data);
    }).catch(function () {
      if (pageAlive(page)) page.innerHTML = scoresAccessErrorHtml('fc', 'FC / AP 统计读取失败，请稍后重试');
    });
  }

  function renderScores() {
    var view = state.scores.view || 'all';
    if (view !== 'all') {
      setTitle(scoresViewTitle(view));
      appEl.innerHTML = '<section class="scores-page" id="scoresPage">' +
        scoresTabsHtml(view) + '<div class="b50-state-card"><div class="loading-inline"><span class="spinner"></span>正在读取成绩…</div></div></section>';
      var viewPage = document.getElementById('scoresPage');
      if (view === 'fc') renderFcStats(viewPage);
      else renderScoreTable(viewPage, view);
      return;
    }
    setTitle('全成绩');
    appEl.innerHTML = '<section class="scores-page" id="scoresPage">' + scoresTabsHtml('all') +
      '<div class="b50-state-card">' +
      '<div class="loading-inline"><span class="spinner"></span>正在读取全成绩…</div></div></section>';
    var page = document.getElementById('scoresPage');
    fetchJsonApi('/api/scores').then(function (result) {
      if (!pageAlive(page)) return;
      var data = result.data;
      if (!result.response.ok || !data || data.ok !== true) {
        page.innerHTML = scoresTabsHtml('all') + '<header class="scores-head"><p class="eyebrow">ALL SCORES</p><h1>全成绩</h1></header>' +
          '<div class="b50-state-card"><h2>全成绩暂不可用</h2><p class="b50-notice">' +
          esc((data && data.error) || '全成绩读取失败，请稍后重试') + '</p>' +
          '<div class="b50-state-actions"><a class="primary-btn compact" href="#/b50">去绑定 B50</a></div></div>';
        return;
      }
      if (!data.scores || !data.scores.length) {
        page.innerHTML = scoresTabsHtml('all') + scoresPageHtml(data) + '';
        page.querySelector('#scoresResults').innerHTML = '<div class="empty-state"><div class="empty-icon">∅</div><p>当前账号暂无成绩。</p></div>';
        return;
      }
      page.innerHTML = scoresTabsHtml('all') + scoresPageHtml(data);
      var rows = data.scores;
      renderScoresResults(page, rows);
      function rerender() { state.scores.page = 1; renderScoresResults(page, rows); }
      var query = page.querySelector('#scoreQuery');
      if (query) query.addEventListener('input', function () {
        clearTimeout(scoresSearchTimer);
        scoresSearchTimer = setTimeout(function () {
          if (!pageAlive(page)) return;
          state.scores.query = query.value;
          rerender();
        }, 140);
      });
      ['scoreDifficulty', 'scoreRank', 'scoreCombo', 'scoreSync', 'scoreSort'].forEach(function (id) {
        var el = page.querySelector('#' + id);
        if (!el) return;
        el.addEventListener('change', function () {
          if (id === 'scoreDifficulty') state.scores.difficulty = el.value;
          else if (id === 'scoreRank') state.scores.rank = el.value;
          else if (id === 'scoreCombo') state.scores.combo = el.value;
          else if (id === 'scoreSync') state.scores.sync = el.value;
          else if (id === 'scoreSort') state.scores.sort = el.value;
          rerender();
        });
      });
      ['scoreLevelMin', 'scoreLevelMax'].forEach(function (id) {
        var el = page.querySelector('#' + id);
        if (!el) return;
        el.addEventListener('input', function () {
          clearTimeout(scoresSearchTimer);
          scoresSearchTimer = setTimeout(function () {
            if (!pageAlive(page)) return;
            if (id === 'scoreLevelMin') state.scores.levelMin = el.value;
            else state.scores.levelMax = el.value;
            rerender();
          }, 140);
        });
      });
      var reset = page.querySelector('#scoreReset');
      if (reset) reset.addEventListener('click', function () {
        state.scores = { view: 'all', query: '', difficulty: '', rank: '', combo: '', sync: '', sort: 'rating', levelMin: '', levelMax: '', page: 1, table: { query: '', difficulty: '', levelMin: '', levelMax: '', combo: '', sync: '', rank: '', page: 1 } };
        renderScores();
      });
    }).catch(function () {
      if (pageAlive(page)) {
        page.innerHTML = scoresTabsHtml('all') + '<header class="scores-head"><p class="eyebrow">ALL SCORES</p><h1>全成绩</h1></header>' +
          '<div class="b50-state-card"><h2>全成绩暂不可用</h2><p class="b50-notice">全成绩读取失败，请稍后重试。</p>' +
          '<div class="b50-state-actions"><a class="primary-btn compact" href="#/b50">去绑定 B50</a></div></div>';
      }
    });
  }

  function loadMyScore(chart) {
    var body = document.getElementById('myScoreBody');
    if (!body) return;
    var seq = ++detailScoreRequestSeq;
    fetchJsonApi('/api/scores').then(function (result) {
      if (seq !== detailScoreRequestSeq || !pageAlive(body)) return;
      var data = result.data;
      if (!result.response.ok || !data || data.ok !== true) {
        body.innerHTML = '<p class="b50-notice">' + esc((data && data.error) || '尚未绑定当前账号；绑定后即可查看我的成绩。') + '</p>';
        return;
      }
      var score = null;
      for (var i = 0; i < (data.scores || []).length; i++) {
        if (String(data.scores[i].chart_id) === String(chart.chart_id)) { score = data.scores[i]; break; }
      }
      if (!score) {
        body.innerHTML = '<p class="my-score-empty">未游玩</p><p class="review-note">当前账号没有这张谱面的成绩。</p>';
        return;
      }
      var rating = score.rating === null || score.rating === undefined ? '不参与' : fmtInt(score.rating);
      body.innerHTML = '<div class="my-score-grid">' +
        '<div><span>达成率</span><b>' + fmtAchievement(score.achievement) + '</b></div>' +
        '<div><span>单曲 Rating</span><b>' + esc(rating) + '</b></div>' +
        '<div><span>DX 分</span><b>' + esc(dashValue(score.dx_score)) + '</b></div>' +
        '<div><span>PC</span><b>' + esc(fmtInt(score.play_count)) + '</b></div>' +
        '<div><span>评级</span><b>' + esc(score.rate || '—') + '</b></div>' +
        '<div><span>FC / FS / AP</span><b>' + esc((score.fc || '—') + ' / ' + (score.fs || '—')) + '</b></div>' +
      '</div>' +
      '<p class="review-note">与当前账号的全成绩数据一致。' +
        (score.is_utage ? ' 宴不参与 Rating。' : '') + '</p>';
    }).catch(function () {
      if (seq === detailScoreRequestSeq && pageAlive(body)) {
        body.innerHTML = '<p class="b50-notice">我的成绩读取失败，请稍后重试。</p>';
      }
    });
  }

  // ---------------------------------------------------------------- B50

  function pageAlive(page) {
    return !!(page && document.body.contains(page));
  }

  function b50LoadingHtml(text) {
    return '<div class="b50-state-card">' +
      '<div class="loading-inline"><span class="spinner"></span>' + esc(text) + '</div>' +
    '</div>';
  }

  function b50Difficulty(levelIndex) {
    return b50Lib ? b50Lib.difficultyName(levelIndex) : String(levelIndex || '—');
  }

  function showB50NoService(page, detail) {
    if (!pageAlive(page)) return;
    page.innerHTML =
      '<div class="b50-state-card">' +
        '<p class="eyebrow">LOCAL SERVICE</p>' +
        '<h2>B50 要连接本机服务</h2>' +
        '<p class="muted">B50 会从本机服务读取你的绑定和成绩，必须连接本机服务。' +
          '只打开静态网页（比如 GitHub Pages）是读不到 B50 的。</p>' +
        (detail ? '<p class="b50-notice error">' + esc(detail) + '</p>' : '') +
        '<p class="muted">自己部署时，先启动服务：</p>' +
        '<pre class="b50-command">python3 web/api_server.py 8765</pre>' +
        '<div class="b50-state-actions">' +
          '<button type="button" class="ghost-btn" id="b50Retry">重新检测</button>' +
          '<a class="ghost-btn" href="' + chartsBackHref() + '">返回谱面库</a>' +
        '</div>' +
      '</div>';
    var retry = page.querySelector('#b50Retry');
    if (retry) {
      retry.addEventListener('click', function () { loadB50(page); });
    }
  }

  function decodeQrImageFile(file) {
    return new Promise(function (resolve, reject) {
      if (!window.jsQR) {
        reject(new Error('二维码识别组件没加载，刷新页面再试'));
        return;
      }
      if (!file || (file.type && file.type.indexOf('image/') !== 0)) {
        reject(new Error('请选择图片文件'));
        return;
      }
      var reader = new FileReader();
      reader.onerror = function () { reject(new Error('图片读取失败')); };
      reader.onload = function () {
        var image = new Image();
        image.onerror = function () { reject(new Error('图片无法打开')); };
        image.onload = function () {
          try {
            var maxSide = 2600;
            var scale = Math.min(1, maxSide / Math.max(image.naturalWidth || 1, image.naturalHeight || 1));
            var width = Math.max(1, Math.round((image.naturalWidth || 1) * scale));
            var height = Math.max(1, Math.round((image.naturalHeight || 1) * scale));
            var canvas = document.createElement('canvas');
            canvas.width = width;
            canvas.height = height;
            var ctx = canvas.getContext('2d', { willReadFrequently: true });
            if (!ctx) {
              reject(new Error('当前浏览器不支持 Canvas'));
              return;
            }
            ctx.drawImage(image, 0, 0, width, height);
            var pixels = ctx.getImageData(0, 0, width, height);
            var code = window.jsQR(pixels.data, width, height, { inversionAttempts: 'attemptBoth' });
            if (code && code.data) resolve(String(code.data));
            else reject(new Error('没有在图片里找到二维码，请裁剪到二维码本身或换一张清晰图片'));
          } catch (err) {
            reject(err);
          }
        };
        image.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  function showB50Bind(page, notice, isError, rebind) {
    if (!pageAlive(page)) return;
    var title = rebind ? '重新扫码更新' : '绑定玩家二维码';
    var desc = rebind
      ? '当前已绑定。重新扫码会更新全成绩、PC、FC、FS、收藏等数据；这次不会开启自动更新，要自动更新请回 B50 页用一张新码开启。把二维码文字或机台/微信里的链接粘到下面就行；一般 5–10 秒出结果，之后后台安全退出约 62 秒，期间别上机或重复绑定。'
      : '还没绑定。第一次扫码会读取全成绩、PC、FC、FS 等数据；这次不会开启自动更新，绑定后可回 B50 页用一张新码开启。把以 <code>SGWCMAID</code> 开头的二维码文字，或机台/微信里的 <code>.../qrcode/req/MAID...</code> 链接粘到下面（链接会自动转换）。一般 5–10 秒出结果，之后后台安全退出约 62 秒，期间别上机或重复绑定。';
    var submitLabel = rebind ? '重新扫码更新' : '扫码绑定并读取全部数据';
    page.innerHTML =
      '<div class="b50-bind-card">' +
        '<p class="eyebrow">' + (rebind ? 'RE-SCAN' : 'BIND PLAYER') + '</p>' +
        '<h2>' + title + '</h2>' +
        '<div class="b50-qq-entry">' +
          '<div><strong>想在 QQ 里查 B50？</strong>' +
            '<span>绑定后，在群里 @机器人 直接发“B50”查文字摘要。</span></div>' +
          '<button type="button" class="ghost-btn compact" data-qq-bind>绑定 QQ</button>' +
        '</div>' +
        '<p class="muted">' + desc + '</p>' +
        (notice ? '<p class="b50-notice' + (isError ? ' error' : '') + '">' +
          esc(notice) + '</p>' : '') +
        '<form id="b50BindForm" novalidate>' +
          '<label class="field">' +
            '<span class="field-label">二维码文字 / 链接</span>' +
            '<textarea id="b50Qr" rows="4" autocomplete="off" autocapitalize="off" ' +
              'spellcheck="false" placeholder="SGWCMAID... 或 https://.../MAID..."></textarea>' +
          '</label>' +
          '<label class="ghost-btn wide qr-file-btn" for="b50QrFile">读取二维码图片' +
            '<input id="b50QrFile" type="file" accept="image/*" hidden>' +
          '</label>' +
          '<p class="form-hint">也可以直接粘贴二维码截图；图片只在这个浏览器里识别，不会上传。</p>' +
          '<label class="field" id="b50InviteWrap" hidden>' +
            '<span class="field-label">邀请码（只有测试服需要才填）</span>' +
            '<input id="b50Invite" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="向分享链接的人要">' +
          '</label>' +
          '<p class="form-hint" id="b50BindConcurrencyHint">正在查询同时能处理多少人的绑定。返回后还要在后台退出登录约 62 秒；人多时会排队。二维码通常几分钟就过期，过期请重新获取。</p>' +
          '<div class="form-error" id="b50BindError" role="alert"></div>' +
          '<p class="form-hint" id="b50BindProgress" hidden>正在登录并读取全部数据（约 5–10 秒；前面有人时会排队）…</p>' +
          '<button type="submit" class="primary-btn wide" id="b50BindBtn">' + submitLabel + '</button>' +
        '</form>' +
      '</div>';

    var form = page.querySelector('#b50BindForm');
    var qrEl = page.querySelector('#b50Qr');
    var errorEl = page.querySelector('#b50BindError');
    var button = page.querySelector('#b50BindBtn');
    var inviteWrap = page.querySelector('#b50InviteWrap');
    var inviteEl = page.querySelector('#b50Invite');
    var progressEl = page.querySelector('#b50BindProgress');
    var concurrencyHint = page.querySelector('#b50BindConcurrencyHint');
    var fileInput = page.querySelector('#b50QrFile');

    function useQrFile(file) {
      if (!file) return;
      errorEl.textContent = '';
      showToast('正在读取二维码图片…');
      decodeQrImageFile(file).then(function (code) {
        if (!pageAlive(page)) return;
        qrEl.value = code;
        errorEl.textContent = '';
        showToast('已读取二维码，请点击绑定');
        qrEl.focus();
      }).catch(function (err) {
        if (!pageAlive(page)) return;
        errorEl.textContent = '读取二维码图片失败：' + ((err && err.message) || err);
      });
    }

    if (fileInput) {
      fileInput.addEventListener('change', function () {
        var file = fileInput.files && fileInput.files[0];
        useQrFile(file);
        fileInput.value = '';
      });
    }
    form.addEventListener('paste', function (event) {
      var items = event.clipboardData && event.clipboardData.items;
      if (!items) return;
      for (var i = 0; i < items.length; i++) {
        if (items[i].type && items[i].type.indexOf('image/') === 0) {
          var file = items[i].getAsFile();
          if (file) {
            event.preventDefault();
            useQrFile(file);
            return;
          }
        }
      }
    });

    fetch('/api/config', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (cfg) {
      if (cfg && cfg.invite_required && inviteWrap) inviteWrap.hidden = false;
      if (cfg && cfg.bind_concurrency && concurrencyHint) {
        concurrencyHint.textContent = '最多同时绑定 ' + cfg.bind_concurrency +
          ' 人；每次绑定后还要在后台安全退出登录约 62 秒，人多时新请求会排队。二维码通常几分钟就过期，过期请重新生成。';
      }
    }).catch(function () {});

    form.addEventListener('submit', function (event) {
      event.preventDefault();
      errorEl.textContent = '';
      var qr = qrEl.value.trim();
      if (!qr) {
        errorEl.textContent = '请先粘贴二维码文字';
        qrEl.focus();
        return;
      }
      button.disabled = true;
      button.textContent = '正在绑定…';
      if (progressEl) {
        progressEl.hidden = false;
        progressEl.textContent = '正在登录并读取全部数据（约 5–10 秒；前面有人时会排队）…';
      }
      var slowTimer = setTimeout(function () {
        if (progressEl) {
          progressEl.textContent = '还在处理，可能在排队或等上一批后台退出登录；二维码几分钟就会过期，请留意。';
        }
      }, 80000);

      fetch('/api/b50', {
        method: 'POST',
        cache: 'no-store',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json'
        },
        body: JSON.stringify({ qr: qr, invite: inviteEl ? inviteEl.value.trim() : '' })
      }).then(function (response) {
        return readApiJson(response).then(function (data) {
          return { response: response, data: data };
        });
      }).then(function (result) {
        clearTimeout(slowTimer);
        if (!pageAlive(page)) return;
        var response = result.response;
        var data = result.data;
        if (response.ok && data && data.ok === true &&
            Array.isArray(data.b35) && Array.isArray(data.b15)) {
          markAccessBound();
          renderB50Data(page, data);
          showToast(bindingAutoRefreshToast(data.meta, rebind));
          return;
        }
        if (data && data.error) {
          // Show the backend error verbatim.
          errorEl.textContent = String(data.error);
        } else if (data) {
          errorEl.textContent = 'HTTP ' + response.status;
        } else {
          errorEl.textContent = 'B50 要连接本机服务（没有返回数据）';
        }
        button.disabled = false;
        button.textContent = submitLabel;
        if (progressEl) progressEl.hidden = true;
      }).catch(function () {
        clearTimeout(slowTimer);
        if (!pageAlive(page)) return;
        errorEl.textContent = '连不上本机服务';
        button.disabled = false;
        button.textContent = submitLabel;
        if (progressEl) progressEl.hidden = true;
      });
    });
  }

  function showB50EnableAuto(page, meta) {
    if (!pageAlive(page)) return;
    var previousError = (meta && meta.auto_refresh_last_error)
      ? '<p class="b50-notice error">上次自动更新失败；重新启用不会修改当前成绩/B50。</p>' : '';
    page.innerHTML =
      '<div class="b50-bind-card">' +
        '<p class="eyebrow">ENABLE AUTO REFRESH</p>' +
        '<h2>启用自动更新</h2>' +
        '<p class="muted">当前账号已绑定。请用一张<strong>新的二维码</strong>（第一次绑定或重新扫码用的那张不要再用）。这一步会换一个只读的更新凭据，' +
          '并读一次成绩，确认还是同一个账号；<strong>不用再等 62 秒退出登录</strong>。确认后会自动更新达成率和 B50，' +
          '后台和手动同步都不用再扫码。二维码只在内存里用，不会保存。PC、FC、FS 仍来自上次扫码同步。</p>' +
        previousError +
        '<form id="b50EnableForm" novalidate>' +
          '<label class="field">' +
            '<span class="field-label">新二维码文字 / 链接</span>' +
            '<textarea id="b50EnableQr" rows="4" autocomplete="off" autocapitalize="off" ' +
              'spellcheck="false" placeholder="SGWCMAID... 或 https://.../MAID..."></textarea>' +
          '</label>' +
          '<label class="ghost-btn wide qr-file-btn" for="b50EnableQrFile">读取二维码图片' +
            '<input id="b50EnableQrFile" type="file" accept="image/*" hidden>' +
          '</label>' +
          '<p class="form-hint">也可以直接粘贴二维码截图；图片只在这个浏览器里识别，不会上传。</p>' +
          '<div class="form-error" id="b50EnableError" role="alert"></div>' +
          '<p class="form-hint" id="b50EnableProgress" hidden>正在换自动更新凭据，并核对是不是同一个账号（不用等 62 秒）…</p>' +
          '<div class="b50-state-actions">' +
            '<button type="submit" class="primary-btn wide" id="b50EnableBtn">启用自动更新</button>' +
            '<button type="button" class="ghost-btn" id="b50EnableCancel">返回 B50</button>' +
          '</div>' +
        '</form>' +
      '</div>';

    var form = page.querySelector('#b50EnableForm');
    var qrEl = page.querySelector('#b50EnableQr');
    var errorEl = page.querySelector('#b50EnableError');
    var button = page.querySelector('#b50EnableBtn');
    var progressEl = page.querySelector('#b50EnableProgress');
    var fileInput = page.querySelector('#b50EnableQrFile');
    var cancel = page.querySelector('#b50EnableCancel');

    function useQrFile(file) {
      if (!file) return;
      errorEl.textContent = '';
      showToast('正在读取二维码图片…');
      decodeQrImageFile(file).then(function (code) {
        if (!pageAlive(page)) return;
        qrEl.value = code;
        errorEl.textContent = '';
        showToast('已读取二维码，请点击启用');
        qrEl.focus();
      }).catch(function (err) {
        if (!pageAlive(page)) return;
        errorEl.textContent = '读取二维码图片失败：' + ((err && err.message) || err);
      });
    }

    if (fileInput) {
      fileInput.addEventListener('change', function () {
        var file = fileInput.files && fileInput.files[0];
        useQrFile(file);
        fileInput.value = '';
      });
    }
    form.addEventListener('paste', function (event) {
      var items = event.clipboardData && event.clipboardData.items;
      if (!items) return;
      for (var i = 0; i < items.length; i++) {
        if (items[i].type && items[i].type.indexOf('image/') === 0) {
          var file = items[i].getAsFile();
          if (file) {
            event.preventDefault();
            useQrFile(file);
            return;
          }
        }
      }
    });
    if (cancel) {
      cancel.addEventListener('click', function () {
        if (pageAlive(page)) loadB50(page);
      });
    }

    form.addEventListener('submit', function (event) {
      event.preventDefault();
      errorEl.textContent = '';
      var qr = qrEl.value.trim();
      if (!qr) {
        errorEl.textContent = '请先粘贴一张全新的二维码文本';
        qrEl.focus();
        return;
      }
      button.disabled = true;
      button.textContent = '启用中…';
      if (progressEl) progressEl.hidden = false;
      var slowTimer = setTimeout(function () {
        if (progressEl) {
          progressEl.textContent = '还在换自动更新凭据、核对账号；服务器可能有点慢，请稍候…';
        }
      }, 30000);
      fetch('/api/auto-refresh/enable', {
        method: 'POST',
        cache: 'no-store',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json'
        },
        body: JSON.stringify({ qr: qr })
      }).then(function (response) {
        return readApiJson(response).then(function (data) {
          return { response: response, data: data };
        });
      }).then(function (result) {
        clearTimeout(slowTimer);
        if (!pageAlive(page)) return;
        var response = result.response;
        var data = result.data;
        if (response.ok && data && data.ok === true) {
          showToast('自动更新已启用');
          loadB50(page);
          return;
        }
        if (data && data.error) {
          errorEl.textContent = String(data.error);
        } else if (data) {
          errorEl.textContent = 'HTTP ' + response.status;
        } else {
          errorEl.textContent = '本机服务没有返回数据';
        }
        button.disabled = false;
        button.textContent = '启用自动更新';
        if (progressEl) progressEl.hidden = true;
      }).catch(function () {
        clearTimeout(slowTimer);
        if (!pageAlive(page)) return;
        errorEl.textContent = '连不上本机服务';
        button.disabled = false;
        button.textContent = '启用自动更新';
        if (progressEl) progressEl.hidden = true;
      });
    });
  }

  function handleB50Get(page, response, data) {
    if (!pageAlive(page)) return;
    if (response.ok && data && data.ok === true &&
        Array.isArray(data.b35) && Array.isArray(data.b15)) {
      renderB50Data(page, data);
      return;
    }
    if (data && data.ok === false) {
      var error = data.error ? String(data.error) : ('HTTP ' + response.status);
      var unbound = response.status === 404 && /未绑定/.test(error);
      showB50Bind(page, unbound ? '' : error, !unbound);
      return;
    }
    if (response.status === 404 || response.status === 200) {
      // Typical for GitHub Pages / a plain static server (HTML 404 or SPA 200).
      showB50NoService(page);
      return;
    }
    showB50NoService(page, '读取 B50 失败（HTTP ' + response.status + '）');
  }

  function loadB50(page) {
    if (!pageAlive(page)) return;
    page.innerHTML = b50LoadingHtml('正在读取 B50…');
    var seq = ++b50RequestSeq;
    fetch('/api/b50', {
      cache: 'no-store',
      headers: { 'Accept': 'application/json' }
    }).then(function (response) {
      return readApiJson(response).then(function (data) {
        return { response: response, data: data };
      });
    }).then(function (result) {
      if (!pageAlive(page) || seq !== b50RequestSeq) return;
      handleB50Get(page, result.response, result.data);
    }).catch(function () {
      if (!pageAlive(page) || seq !== b50RequestSeq) return;
      showB50NoService(page, '连不上本机服务');
    });
  }

  var qqBindOverlay = null;
  var qqBindTimer = null;
  var qqBindPollTimer = null;
  var qqBindExpiresAt = 0;
  var qqBindExpired = false;
  var qqBindCode = '';
  var qqBindKeyHandler = null;

  function qqBindBody() {
    return document.getElementById('qqBindBody');
  }

  function qqBindSetError(message) {
    var el = document.getElementById('qqBindError') || document.getElementById('qqCodeError');
    if (el) el.textContent = message || '';
  }

  function qqBindStopTimers() {
    if (qqBindTimer) { clearInterval(qqBindTimer); qqBindTimer = null; }
    if (qqBindPollTimer) { clearInterval(qqBindPollTimer); qqBindPollTimer = null; }
  }

  function qqBindClose() {
    qqBindStopTimers();
    if (qqBindKeyHandler) {
      document.removeEventListener('keydown', qqBindKeyHandler, true);
      qqBindKeyHandler = null;
    }
    if (qqBindOverlay) {
      qqBindOverlay.remove();
      qqBindOverlay = null;
    }
    document.body.classList.remove('qq-bind-open');
    qqBindCode = '';
    qqBindExpired = false;
  }

  function qqBindKey(event) {
    if (event.key === 'Escape' && qqBindOverlay) qqBindClose();
  }

  function qqBindNoPlayer() {
    var body = qqBindBody();
    if (!body) return;
    body.innerHTML =
      '<div class="qq-bind-empty">' +
        '<span class="badge badge-missing">还没有 B50 玩家数据</span>' +
        '<h3>先完成 B50 二维码绑定</h3>' +
        '<p>QQ 绑定对象是当前浏览器会话对应的网站玩家。请先关闭本面板，在 B50 页完成一次二维码绑定，再回来生成绑定码。</p>' +
        '<a class="primary-btn wide" href="#/b50" data-qq-close>去绑定 B50</a>' +
      '</div>';
  }

  function qqBindServiceError(message) {
    var body = qqBindBody();
    if (!body) return;
    body.innerHTML =
      '<div class="qq-bind-empty">' +
        '<span class="badge badge-missing">暂不可用</span>' +
        '<h3>QQ 绑定服务暂时不可用</h3>' +
        '<p>' + esc(message || '请稍后重试。') + '</p>' +
        '<button type="button" class="ghost-btn wide" data-qq-action="retry">重新检测</button>' +
      '</div>';
  }

  function qqBindUnbound(message) {
    var body = qqBindBody();
    if (!body) return;
    body.innerHTML =
      '<div class="qq-bind-intro">' +
        '<p>把当前网站玩家的 B50 关联到一个 QQ。绑定后，在 QQ 群里 @机器人 直接发 <code>B50</code> 就能查文字摘要。</p>' +
        '<ul class="qq-bind-rules">' +
          '<li>只用于把 QQ 与当前网站玩家关联，不代表登录或转让账号。</li>' +
          '<li>绑定码 6 位数字，约 10 分钟内有效，一次性；重新生成后旧码立即作废。</li>' +
          '<li>不要发到公开群；只在群里 @机器人 发“绑定 123456”，不要加 ! 或 #。</li>' +
        '</ul>' +
      '</div>' +
      '<button type="button" class="primary-btn wide" data-qq-action="generate">生成绑定码</button>' +
      '<div class="qq-bind-error" id="qqBindError" role="alert">' + esc(message || '') + '</div>' +
      '<p class="qq-bind-foot">生成码只显示一次；关闭面板后如果还需要，请重新生成。</p>';
  }

  function qqBindBound(status) {
    var body = qqBindBody();
    if (!body) return;
    var nickname = status.nickname || 'QQ 用户';
    body.innerHTML =
      '<div class="qq-bind-bound">' +
        '<span class="badge qq-bound-badge">已绑定</span>' +
        '<h3>已绑定 QQ</h3>' +
        '<p class="qq-bound-name">' + esc(nickname) + '</p>' +
        '<p class="qq-bound-meta">' + esc(status.hint || '标识 —') + '</p>' +
        '<p class="qq-bound-time">绑定时间：' + esc(fmtDateTime(status.boundAt)) + '</p>' +
        '<p class="muted">在群里 @机器人 直接发 <code>B50</code> 即可查询 B50 摘要。网站不展示完整 QQ 标识或玩家 UID。</p>' +
        '<p class="muted">还要用另一个 QQ 机器人（比如奶萌）？点下面生成一个绑定码，在那个机器人里发 <code>绑定 码</code>，两个入口会共用这个网站账号。</p>' +
        '<button type="button" class="ghost-btn wide" data-qq-action="generate">再绑一个 QQ / 机器人</button>' +
        '<button type="button" class="ghost-btn wide" data-qq-action="unbind">解绑 QQ</button>' +
        '<div class="qq-bind-error" id="qqBindError" role="alert"></div>' +
      '</div>';
  }

  function qqBindConfirmUnbind() {
    var body = qqBindBody();
    if (!body) return;
    body.innerHTML =
      '<div class="qq-bind-empty qq-bind-confirm">' +
        '<span class="badge badge-missing">解绑确认</span>' +
        '<h3>确认解绑 QQ？</h3>' +
        '<p>解绑后，这个 QQ 在群里发 B50 会提示尚未绑定。网站可以随时重新生成绑定码。</p>' +
        '<div class="qq-bind-confirm-actions">' +
          '<button type="button" class="primary-btn wide" data-qq-action="unbind-confirm">确认解绑</button>' +
          '<button type="button" class="ghost-btn wide" data-qq-action="cancel-unbind">取消</button>' +
        '</div>' +
      '</div>';
  }

  function qqBindCountdown() {
    var el = document.getElementById('qqBindTimer');
    if (!el) return;
    var left = qqBindExpiresAt - Date.now();
    if (left <= 0) {
      qqBindExpired = true;
      el.textContent = '已过期，请重新生成';
      if (qqBindTimer) { clearInterval(qqBindTimer); qqBindTimer = null; }
      return;
    }
    var seconds = Math.ceil(left / 1000);
    var mm = Math.floor(seconds / 60);
    var ss = seconds % 60;
    el.textContent = '剩余 ' + (mm < 10 ? '0' + mm : mm) + ':' + (ss < 10 ? '0' + ss : ss);
  }

  function qqBindCodeView() {
    var body = qqBindBody();
    if (!body) return;
    var code = qqBindCode || '';
    body.innerHTML =
      '<div class="qq-bind-code-card">' +
        '<span class="qq-code-label">你的绑定码</span>' +
        '<div class="qq-code-value" aria-label="6 位绑定码">' + esc(code.slice(0, 3)) +
          '<span class="qq-code-gap" aria-hidden="true"> </span>' + esc(code.slice(3)) + '</div>' +
        '<p class="qq-code-timer" id="qqBindTimer" aria-live="polite"></p>' +
        '<div class="qq-bind-actions">' +
          '<button type="button" class="primary-btn" data-qq-action="copy">复制绑定码</button>' +
          '<button type="button" class="ghost-btn" data-qq-action="generate">重新生成</button>' +
        '</div>' +
        '<div class="qq-bind-error" id="qqCodeError" role="alert"></div>' +
        '<p class="qq-code-command">在要绑定的 QQ 机器人里发：<code>绑定 ' + esc(code) + '</code></p>' +
        '<ul class="qq-bind-rules">' +
          '<li>6 位数字，约 10 分钟内有效，一次性；关闭后不显示，重新生成会让旧码立即作废。</li>' +
          '<li>只用于把 QQ 与当前网站玩家关联；已绑定多个入口时也共用同一个账号。</li>' +
        '</ul>' +
      '</div>';
    qqBindExpired = false;
    qqBindCountdown();
  }

  function qqBindPollStatus() {
    if (!qqBindOverlay) return;
    fetchJsonApi('/api/qq/status').then(function (result) {
      if (!qqBindOverlay) return;
      var data = result.data;
      if (result.response.ok && data && data.ok === true && data.bound) {
        qqBindStopTimers();
        qqBindBound(data);
      }
    }).catch(function () {});
  }

  function qqBindStartTimers() {
    qqBindStopTimers();
    qqBindTimer = setInterval(qqBindCountdown, 1000);
    qqBindPollTimer = setInterval(qqBindPollStatus, 5000);
  }

  function qqBindLoadStatus(notice) {
    var body = qqBindBody();
    if (!body) return;
    qqBindStopTimers();
    qqBindCode = '';
    qqBindExpired = false;
    body.innerHTML = '<div class="qq-bind-loading"><span class="spinner"></span>正在读取 QQ 绑定状态…</div>';
    fetchJsonApi('/api/qq/status').then(function (result) {
      if (!body || !qqBindOverlay) return;
      var data = result.data;
      if (result.response.ok && data && data.ok === true) {
        if (data.bound) {
          qqBindBound(data);
          if (notice) qqBindSetError(notice);
        } else {
          qqBindUnbound(notice || '');
        }
        return;
      }
      if (result.response.status === 404 && data && /未绑定/.test(String(data.error || ''))) {
        qqBindNoPlayer();
        return;
      }
      qqBindServiceError((data && data.error) || 'QQ 绑定服务暂不可用，请稍后重试');
    }).catch(function () {
      if (body && qqBindOverlay) qqBindServiceError('连不上本机服务');
    });
  }

  function qqBindEnableActions() {
    if (!qqBindOverlay) return;
    var buttons = qqBindOverlay.querySelectorAll('[data-qq-action]');
    for (var i = 0; i < buttons.length; i++) buttons[i].disabled = false;
  }

  function qqBindGenerate() {
    if (!qqBindOverlay) return;
    var button = qqBindOverlay.querySelector('[data-qq-action="generate"]');
    if (button) button.disabled = true;
    qqBindSetError('');
    fetch('/api/qq/bind-code', {
      method: 'POST',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: '{}'
    }).then(function (response) {
      return readApiJson(response).then(function (data) {
        return { response: response, data: data };
      });
    }).then(function (result) {
      if (!qqBindOverlay) return;
      var data = result.data;
      if (result.response.ok && data && data.ok === true && data.code) {
        qqBindCode = String(data.code);
        qqBindExpiresAt = Date.now() + Number(data.expiresIn || 600) * 1000;
        qqBindExpired = false;
        qqBindCodeView();
        qqBindStartTimers();
        return;
      }
      if (result.response.status === 404 && data && /找不到玩家数据|未绑定/.test(String(data.error || ''))) {
        qqBindNoPlayer();
        return;
      }
      var message = (data && data.error) || '生成绑定码失败，请稍后重试';
      if (data && data.retry_after) message += '（约 ' + data.retry_after + ' 秒）';
      if (qqBindCode && document.getElementById('qqBindTimer')) {
        qqBindSetError(message);
        qqBindEnableActions();
      } else {
        qqBindUnbound(message);
      }
    }).catch(function () {
      if (!qqBindOverlay) return;
      if (qqBindCode && document.getElementById('qqBindTimer')) {
        qqBindSetError('连不上本机服务，请稍后重试');
        qqBindEnableActions();
      } else {
        qqBindServiceError('连不上本机服务');
      }
    });
  }

  function qqBindCopyCode() {
    if (!qqBindCode) return;
    if (qqBindExpired) {
      qqBindSetError('绑定码已过期，请重新生成');
      return;
    }
    copyText(qqBindCode).then(function (ok) {
      if (!qqBindOverlay) return;
      if (ok) {
        var button = qqBindOverlay.querySelector('[data-qq-action="copy"]');
        if (button) button.textContent = '已复制';
        qqBindSetError('');
      } else {
        qqBindSetError('复制失败，请长按绑定码手动选择');
      }
    });
  }

  function qqBindUnbind() {
    fetch('/api/qq/unbind', {
      method: 'POST',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: '{}'
    }).then(function (response) {
      return readApiJson(response).then(function (data) {
        return { response: response, data: data };
      });
    }).then(function (result) {
      if (!qqBindOverlay) return;
      var data = result.data;
      if (result.response.ok && data && data.ok === true) {
        qqBindStopTimers();
        qqBindCode = '';
        qqBindUnbound('已解绑 QQ。');
        return;
      }
      if (result.response.status === 404 && data && /未绑定/.test(String(data.error || ''))) {
        qqBindNoPlayer();
        return;
      }
      qqBindLoadStatus((data && data.error) || '解绑失败，请稍后重试');
    }).catch(function () {
      if (qqBindOverlay) qqBindLoadStatus('连不上本机服务，请稍后重试');
    });
  }

  function qqBindAction(name) {
    if (name === 'generate') return qqBindGenerate();
    if (name === 'copy') return qqBindCopyCode();
    if (name === 'unbind') return qqBindConfirmUnbind();
    if (name === 'unbind-confirm') return qqBindUnbind();
    if (name === 'cancel-unbind') return qqBindLoadStatus();
    if (name === 'retry') return qqBindLoadStatus();
  }

  function qqBindClick(event) {
    if (!qqBindOverlay) return;
    if (event.target === qqBindOverlay || (event.target.closest && event.target.closest('[data-qq-close]'))) {
      qqBindClose();
      return;
    }
    var actionEl = event.target.closest ? event.target.closest('[data-qq-action]') : null;
    if (!actionEl || actionEl.disabled) return;
    event.preventDefault();
    qqBindAction(actionEl.getAttribute('data-qq-action'));
  }

  function openQqBindModal() {
    if (qqBindOverlay) qqBindClose();
    var overlay = document.createElement('div');
    overlay.className = 'qq-bind-overlay';
    overlay.innerHTML =
      '<div class="qq-bind-modal" role="dialog" aria-modal="true" aria-labelledby="qqBindTitle">' +
        '<button type="button" class="qq-bind-x" data-qq-close aria-label="关闭">×</button>' +
        '<p class="eyebrow">QQ BINDING</p>' +
        '<h2 id="qqBindTitle">绑定 QQ</h2>' +
        '<div id="qqBindBody" class="qq-bind-body"></div>' +
      '</div>';
    document.body.appendChild(overlay);
    document.body.classList.add('qq-bind-open');
    qqBindOverlay = overlay;
    overlay.addEventListener('click', qqBindClick);
    qqBindKeyHandler = qqBindKey;
    document.addEventListener('keydown', qqBindKeyHandler, true);
    qqBindLoadStatus();
  }

  function renderB50() {
    setTitle('B50');
    appEl.innerHTML = '<section class="b50-page" id="b50Page">' +
      b50LoadingHtml('正在读取 B50…') + '</section>';
    var page = document.getElementById('b50Page');
    loadB50(page);
  }

  function b50SortScores(scores) {
    return (scores || []).slice().sort(function (a, b) {
      return Number(b.dx_rating || 0) - Number(a.dx_rating || 0);
    });
  }

  function b50TableHtml(scores) {
    var rows = scores.map(function (score, i) {
      var diffName = b50Difficulty(score.level_index);
      var levelValue = Number(score.level_value);
      var levelLabel = Number.isFinite(levelValue) ? levelValue.toFixed(1) : dashValue(score.level);
      var achievement = Number(score.achievements);
      var achievementLabel = Number.isFinite(achievement) ? achievement.toFixed(4) + '%' : '—';
      var typeLabel = score.type === 'STANDARD' ? 'STD' : (score.type || '');
      var matched = b50Matcher ? b50Matcher(score) : null;
      var coverSongId = matched ? matched.song_id : score.id;
      return '<tr class="b50-row" tabindex="0" role="link" ' +
        'aria-label="查看 ' + esc(score.title) + ' 的谱面详情" ' +
        'data-title="' + esc(score.title) + '" ' +
        'data-level-index="' + esc(score.level_index) + '" ' +
        'data-level-value="' + esc(score.level_value) + '" ' +
        'data-type="' + esc(score.type) + '">' +
        '<td class="num">' + (i + 1) + '</td>' +
        '<td class="title-cell"><span class="title-with-cover">' +
          coverHtml(coverSongId, score.title, 'cover-sm') +
          '<span class="title-text">' +
            '<span class="b50-score-title">' + esc(score.title) + '</span>' +
            (typeLabel ? ' <span class="score-type">' + esc(typeLabel) + '</span>' : '') +
            regionChipsHtml(score.regions, 'region-chips-inline') +
          '</span>' +
        '</span></td>' +
        '<td class="nowrap"><span class="badge diff-' + diffClass(diffName) + '">' +
          esc(diffName) + '</span></td>' +
        '<td class="num">' + esc(levelLabel) + '</td>' +
        '<td class="num">' + esc(achievementLabel) +
          (score.rate ? '<span class="score-rate">' + esc(score.rate) + '</span>' : '') +
        '</td>' +
        '<td class="num">' + esc(dashValue(score.dx_score)) + '</td>' +
        '<td class="num">' + esc(dashValue(score.play_count)) + '</td>' +
        '<td class="num rating-cell">' + esc(dashValue(score.dx_rating)) + '</td>' +
      '</tr>';
    }).join('');
    return '<div class="table-wrap">' +
      '<table class="path-table b50-table">' +
        '<thead><tr>' +
          '<th>#</th><th>曲名</th><th>难度</th><th>定数</th>' +
          '<th>达成率</th><th>DX 分</th><th>PC</th><th>单曲 rating</th>' +
        '</tr></thead>' +
        '<tbody>' + rows + '</tbody>' +
      '</table>' +
    '</div>';
  }

  function openB50Row(row) {
    var score = {
      title: row.getAttribute('data-title'),
      level_index: row.getAttribute('data-level-index'),
      level_value: Number(row.getAttribute('data-level-value')),
      type: row.getAttribute('data-type')
    };
    var chart = b50Matcher ? b50Matcher(score) : null;
    if (!chart) {
      showToast('谱面库里找不到');
      return;
    }
    location.hash = chartLink(chart.index);
  }

  function syncB50(page) {
    var button = page.querySelector('#b50Sync');
    if (!button) return;
    var label = button.textContent;
    button.disabled = true;
    button.textContent = '同步中…';
    fetch('/api/refresh', { method: 'POST', cache: 'no-store' })
      .then(function (response) {
        return readApiJson(response).then(function (data) {
          return { response: response, data: data };
        });
      })
      .then(function (result) {
        if (!pageAlive(page)) return;
        var data = result.data;
        if (result.response.ok && data && data.ok === true) {
          showToast('成绩已同步');
          loadB50(page);
          return;
        }
        showToast((data && data.error) || ('同步失败（HTTP ' + result.response.status + '）'));
        button.disabled = false;
        button.textContent = label;
        if (pageAlive(page)) {
          setTimeout(function () {
            if (pageAlive(page)) loadB50(page);
          }, 600);
        }
      })
      .catch(function () {
        if (!pageAlive(page)) return;
        showToast('连不上本机服务');
        button.disabled = false;
        button.textContent = label;
      });
  }

  function renderB50Data(page, data) {
    if (!pageAlive(page)) return;
    var b35 = b50SortScores(data.b35);
    var b15 = b50SortScores(data.b15);
    var metaText = dataMetaText(data.meta);
    var poolParts = [];
    if (data.national_top_percent !== null && data.national_top_percent !== undefined) {
      poolParts.push('Rating 全国前 ' + fmtFixed(data.national_top_percent, 1) + '%');
    }
    if (data.score_count !== null && data.score_count !== undefined) {
      poolParts.push('全成绩 ' + data.score_count + ' 首');
    }
    if (data.total_pc !== null && data.total_pc !== undefined) {
      poolParts.push('PC ' + data.total_pc);
    }
    var metaLine = poolParts.concat(metaText ? [metaText] : []).join(' · ');
    var autoAvailable = !!(data.meta && data.meta.auto_refresh_available === true);
    var autoEnabled = !!(data.meta && data.meta.auto_refresh_enabled === true);
    var autoError = !!(data.meta && data.meta.auto_refresh_last_error);
    var syncEnabled = autoEnabled && autoAvailable;
    var enableNeeded = autoAvailable && (!autoEnabled || autoError);
    var enableLabel = autoError ? '重新启用自动更新' : '启用自动更新';
    var enableButton = enableNeeded
      ? '<button type="button" class="primary-btn compact" id="b50EnableAuto">' + enableLabel + '</button>'
      : '';
    var scanLabel = '扫码更新全成绩';
    var autoNotice = autoRefreshFallbackHtml(data.meta);
    var fortuneSeed = ((data.user && data.user.name) || '') + '|' + ((data.user && data.user.rating) || '');
    var fortune = fortuneCardHtml(fortuneSeed, (data.user && data.user.name) || '今日签');
    page.innerHTML =
      '<header class="b50-head">' +
        '<p class="eyebrow">BEST 50</p>' +
        '<div class="b50-head-row">' +
          '<div>' +
            '<h1 class="b50-title">B50</h1>' +
            '<p class="b50-sub">B50 = B35 旧谱 + B15 新谱' +
              (data.user && data.user.name ? ' · ' + esc(data.user.name) : '') + '</p>' +
            (metaLine ? '<p class="data-meta">' + esc(metaLine) + '</p>' : '') +
            autoNotice +
            (enableButton ? '<div class="b50-auto-action-row">' + enableButton + '</div>' : '') +
          '</div>' +
          '<div class="b50-head-actions">' +
            '<button type="button" class="primary-btn compact" id="b50Profile">完整版画像</button>' +
            '<button type="button" class="ghost-btn" id="b50Image">B50 图片</button>' +
            '<button type="button" class="ghost-btn" data-qq-bind>绑定 QQ</button>' +
            (syncEnabled ? '<button type="button" class="ghost-btn" id="b50Sync">同步成绩</button>' : '') +
            '<button type="button" class="ghost-btn" id="b50Scan">' + scanLabel + '</button>' +
            '<button type="button" class="ghost-btn" id="b50Refresh">刷新</button>' +
          '</div>' +
        '</div>' +
      '</header>' +
      fortune +
      '<div class="rating-grid">' +
        '<div class="rating-card main">' +
          '<span class="rating-label">Rating</span>' +
          '<b class="rating-value">' + esc(fmtRating(data.rating)) + '</b>' +
        '</div>' +
        '<div class="rating-card">' +
          '<span class="rating-label">B35</span>' +
          '<b class="rating-value">' + esc(fmtRating(data.rating_b35)) + '</b>' +
        '</div>' +
        '<div class="rating-card">' +
          '<span class="rating-label">B15</span>' +
          '<b class="rating-value">' + esc(fmtRating(data.rating_b15)) + '</b>' +
        '</div>' +
      '</div>' +
      '<p class="table-hint">按单曲 Rating 从高到低排。点一行会按曲名和定数找到谱面详情；左右滑动查看全部列。</p>' +
      '<div id="b50Tables">' +
        '<section class="b50-section">' +
          '<div class="b50-section-head">' +
            '<h2 class="section-title">B35</h2>' +
            '<span class="b50-count">' + b35.length + ' 首</span>' +
          '</div>' +
          b50TableHtml(b35) +
        '</section>' +
        '<section class="b50-section">' +
          '<div class="b50-section-head">' +
            '<h2 class="section-title">B15</h2>' +
            '<span class="b50-count">' + b15.length + ' 首</span>' +
          '</div>' +
          b50TableHtml(b15) +
        '</section>' +
      '</div>' +
      '<div class="chain-poster-cta b50-poster-cta b50-profile-cta">' +
        '<div class="chain-poster-copy">' +
          '<p class="eyebrow">COMPLETE PLAYER PROFILE</p>' +
          '<h3>生成完整版玩家画像</h3>' +
          '<p>头像、昵称、段位和 Rating、能力雷达、强项/弱项、4 条吃分推荐、B50 全部 50 首、能力详情和 B50 评价。生图时才读取能力与分析数据，全部在浏览器里画，可以保存成 PNG。</p>' +
        '</div>' +
        '<button type="button" class="primary-btn" id="b50ProfileBottom">生成完整版画像 →</button>' +
      '</div>' +
      '<div class="chain-poster-cta b50-poster-cta">' +
        '<div class="chain-poster-copy">' +
          '<p class="eyebrow">BEST 50 POSTER</p>' +
          '<h3>把这 50 首生成一张图片</h3>' +
          '<p>把这 50 首生成一张图。包含玩家名、Rating、B35 / B15 全部曲目、封面、达成率和单曲 Rating；生成后可以预览并保存成 PNG。</p>' +
        '</div>' +
        '<button type="button" class="primary-btn" id="b50ImageBottom">生成 B50 图片 →</button>' +
      '</div>';

    var refresh = page.querySelector('#b50Refresh');
    if (refresh) {
      refresh.addEventListener('click', function () { loadB50(page); });
    }
    var scan = page.querySelector('#b50Scan');
    if (scan) {
      scan.addEventListener('click', function () {
        showB50Bind(page, '', false, true);
      });
    }
    var enableAuto = page.querySelector('#b50EnableAuto');
    if (enableAuto) {
      enableAuto.addEventListener('click', function () {
        showB50EnableAuto(page, data.meta || {});
      });
    }
    var sync = page.querySelector('#b50Sync');
    if (sync) {
      sync.addEventListener('click', function () { syncB50(page); });
    }
    var imageBtn = page.querySelector('#b50Image');
    var imageBtnBottom = page.querySelector('#b50ImageBottom');
    var b50ImageBusy = false;
    function generateB50Image() {
      if (b50ImageBusy) return;
      if (!window.MaimaiB50Poster || typeof window.MaimaiB50Poster.render !== 'function') {
        showToast('B50 图片组件没加载，刷新页面再试');
        return;
      }
      b50ImageBusy = true;
      var buttons = [imageBtn, imageBtnBottom].filter(function (button) { return !!button; });
      var labels = buttons.map(function (button) { return button.textContent; });
      buttons.forEach(function (button) {
        button.disabled = true;
        button.textContent = '生成中…';
      });
      var playerName = data.user && data.user.name ? data.user.name : 'player';
      var ratingPart = data.rating !== null && data.rating !== undefined ? '_' + data.rating : '';
      var filename = 'B50_' + safeFilePart(playerName, 'player') + ratingPart + '_' + fileDateStamp() + '.png';
      window.MaimaiB50Poster.render(data, charts).then(function (blob) {
        showImagePreview(blob, filename, 'B50 图片已生成');
      }).catch(function (err) {
        showToast('B50 图片生成失败：' + ((err && err.message) || err));
      }).then(function () {
        b50ImageBusy = false;
        buttons.forEach(function (button, index) {
          button.disabled = false;
          button.textContent = labels[index];
        });
      });
    }
    if (imageBtn) imageBtn.addEventListener('click', generateB50Image);
    if (imageBtnBottom) imageBtnBottom.addEventListener('click', generateB50Image);

    var profileBtn = page.querySelector('#b50Profile');
    var profileBtnBottom = page.querySelector('#b50ProfileBottom');
    var profileImageBusy = false;
    function generateFullProfileImage() {
      if (profileImageBusy) return;
      if (!window.MaimaiB50Poster || typeof window.MaimaiB50Poster.renderFull !== 'function') {
        showToast('完整版画像组件没加载，刷新页面再试');
        return;
      }
      profileImageBusy = true;
      var buttons = [profileBtn, profileBtnBottom].filter(function (button) { return !!button; });
      var labels = buttons.map(function (button) { return button.textContent; });
      buttons.forEach(function (button) {
        button.disabled = true;
        button.textContent = '读取能力数据…';
      });
      var playerName = data.user && data.user.name ? data.user.name : 'player';
      var ratingPart = data.rating !== null && data.rating !== undefined ? '_' + data.rating : '';
      var filename = '完整画像_' + safeFilePart(playerName, 'player') + ratingPart + '_' + fileDateStamp() + '.png';
      Promise.all([
        fetchJsonApi('/api/ability'),
        fetchJsonApi('/api/analysis?level_min=14')
      ]).then(function (results) {
        var abilityResult = results[0] || {};
        var analysisResult = results[1] || {};
        if (!abilityResult.response || !abilityResult.response.ok || !abilityResult.data || abilityResult.data.ok !== true) {
          throw new Error((abilityResult.data && abilityResult.data.error) || ('能力数据读取失败（HTTP ' + (abilityResult.response ? abilityResult.response.status : '?') + '）'));
        }
        if (!analysisResult.response || !analysisResult.response.ok || !analysisResult.data || analysisResult.data.ok !== true) {
          throw new Error((analysisResult.data && analysisResult.data.error) || ('分析数据读取失败（HTTP ' + (analysisResult.response ? analysisResult.response.status : '?') + '）'));
        }
        buttons.forEach(function (button) { button.textContent = '绘制完整画像…'; });
        return window.MaimaiB50Poster.renderFull(data, charts, abilityResult.data, analysisResult.data, {
          avatarUrl: '/api/avatar?t=' + Date.now()
        });
      }).then(function (blob) {
        showImagePreview(blob, filename, '完整版画像已生成');
      }).catch(function (err) {
        showToast('完整版画像生成失败：' + ((err && err.message) || err));
      }).then(function () {
        profileImageBusy = false;
        buttons.forEach(function (button, index) {
          button.disabled = false;
          button.textContent = labels[index];
        });
      });
    }
    if (profileBtn) profileBtn.addEventListener('click', generateFullProfileImage);
    if (profileBtnBottom) profileBtnBottom.addEventListener('click', generateFullProfileImage);
    var tables = page.querySelector('#b50Tables');
    if (tables) {
      tables.addEventListener('click', function (event) {
        var row = event.target.closest('tr.b50-row');
        if (row) openB50Row(row);
      });
      tables.addEventListener('keydown', function (event) {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        var row = event.target.closest('tr.b50-row');
        if (!row) return;
        event.preventDefault();
        openB50Row(row);
      });
    }
  }

  // ------------------------------------------------------------- routing

  function renderNotFound() {
    setTitle('未找到');
    appEl.innerHTML =
      '<div class="empty-state page-empty">' +
        '<div class="empty-icon">?</div>' +
        '<p>找不到这张谱面，可能链接里的序号已失效。</p>' +
        '<a class="primary-btn" href="' + chartsBackHref() + '">回到列表</a>' +
      '</div>';
  }

  function updateNav(route) {
    var items = document.querySelectorAll('.topnav a[data-nav]');
    var activeName = route.name === 'b50' ? 'b50' :
      (route.name === 'scores' ? 'scores' :
        (route.name === 'review' ? 'review' :
          (route.name === 'ability' ? 'ability' :
            (route.name === 'analysis' ? 'analysis' :
              ((route.name === 'charts' || route.name === 'chart' || route.name === 'path') ? 'charts' : '')))));
    for (var i = 0; i < items.length; i++) {
      var active = items[i].getAttribute('data-nav') === activeName;
      items[i].classList.toggle('active', active);
      if (active) items[i].setAttribute('aria-current', 'page');
      else items[i].removeAttribute('aria-current');
    }
  }

  function renderArcades(query) {
    if (!window.MaimaiArcades || typeof window.MaimaiArcades.render !== 'function') {
      setTitle('机厅 / 工具');
      appEl.innerHTML = '<div class="service-need-card"><p class="eyebrow">ARCADE MAP</p>' +
        '<h2>机厅地图没加载</h2><p class="muted">机厅地图组件没加载，刷新页面再试。</p></div>';
      return;
    }
    window.MaimaiArcades.render(appEl, { setTitle: setTitle, query: query || '' });
  }

  function handleRoute() {
    var next = parseRoute();
    var previous = renderedRoute;

    stopAudioPreview();
    clearTimeout(searchTimer);
    hideAbilityHelp();
    closeAbilityTermsModal();
    if (qqBindOverlay) qqBindClose();
    if (previous && previous.name === 'arcades' && next.name !== 'arcades' &&
        window.MaimaiArcades && typeof window.MaimaiArcades.cleanup === 'function') {
      window.MaimaiArcades.cleanup();
    }
    if (previous && previous.name === 'charts') {
      chartsScrollY = window.scrollY;
    }

    updateNav(next);
    if (next.name === 'charts' && (!previous || previous.name !== 'charts')) {
      state.chartsAdvancedOpen = false;
    }

    if (next.name === 'home') {
      renderHome();
    } else if (next.name === 'charts') {
      if (next.query && (!previous || previous.name !== 'charts')) applyChartsQuery(next.query);
      renderCharts();
    } else if (next.name === 'b50') {
      renderB50();
    } else if (next.name === 'scores') {
      renderScores();
    } else if (next.name === 'review') {
      renderReview();
    } else if (next.name === 'analysis') {
      renderAnalysis();
    } else if (next.name === 'ability') {
      renderAbility();
    } else if (next.name === 'arcades') {
      renderArcades(next.query);
    } else {
      var chart = charts[next.index];
      if (!chart) renderNotFound();
      else if (next.name === 'chart') renderDetail(chart);
      else renderPath(chart);
    }

    renderedRoute = next;
    if (next.name === 'charts' && previous &&
        (previous.name === 'chart' || previous.name === 'path')) {
      window.scrollTo(0, chartsScrollY);
    } else {
      window.scrollTo(0, 0);
    }
  }

  // ---------------------------------------------------------- boot & PWA

  function setupServiceWorker() {
    var secure = location.protocol === 'https:' || location.hostname === 'localhost' ||
      location.hostname === '127.0.0.1';
    if (!('serviceWorker' in navigator) || !secure) {
      badgeEl.textContent = '离线缓存要用 HTTPS';
      badgeEl.classList.remove('ready');
      return;
    }
    badgeEl.textContent = '正在缓存离线内容';
    var hadController = !!navigator.serviceWorker.controller;
    var reloaded = false;
    navigator.serviceWorker.addEventListener('controllerchange', function () {
      if (!hadController || reloaded) return;
      reloaded = true;
      window.location.reload();
    });
    navigator.serviceWorker.register('./sw.js').then(function () {
      return navigator.serviceWorker.ready;
    }).then(function () {
      badgeEl.textContent = '离线就绪';
      badgeEl.classList.add('ready');
    }).catch(function () {
      badgeEl.textContent = '离线缓存不可用';
    });
  }

  function setupAmbientParallax() {
    var ambient = document.querySelector('.ambient');
    if (!ambient || typeof window.matchMedia !== 'function') return;
    var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    var finePointer = window.matchMedia('(hover: hover) and (pointer: fine)');
    if (!finePointer.matches) return;
    var layers = Array.prototype.slice.call(ambient.querySelectorAll('.ambient-depth'));
    if (!layers.length) return;
    var targetX = 0;
    var targetY = 0;
    var frame = 0;
    function reset() {
      targetX = 0;
      targetY = 0;
      if (frame) {
        cancelAnimationFrame(frame);
        frame = 0;
      }
      layers.forEach(function (layer) {
        layer.style.transform = 'translate3d(0, 0, 0)';
      });
    }
    function apply() {
      frame = 0;
      layers.forEach(function (layer) {
        var depth = Number(layer.getAttribute('data-depth')) || 1;
        layer.style.transform = 'translate3d(' +
          (targetX * depth).toFixed(2) + 'px, ' +
          (targetY * depth).toFixed(2) + 'px, 0)';
      });
    }
    function onPointerMove(event) {
      if (reduceMotion.matches) {
        reset();
        return;
      }
      if (event.pointerType === 'touch') return;
      var nx = (event.clientX / Math.max(1, window.innerWidth) - 0.5) * 2;
      var ny = (event.clientY / Math.max(1, window.innerHeight) - 0.5) * 2;
      targetX = Math.max(-10, Math.min(10, nx * 9));
      targetY = Math.max(-8, Math.min(8, ny * 7));
      if (!frame) frame = requestAnimationFrame(apply);
    }
    window.addEventListener('pointermove', onPointerMove, { passive: true });
    document.addEventListener('mouseleave', reset);
    window.addEventListener('blur', reset);
    if (typeof reduceMotion.addEventListener === 'function') {
      reduceMotion.addEventListener('change', function () {
        if (reduceMotion.matches) reset();
      });
    }
  }

  function showFatal(message) {
    appEl.innerHTML =
      '<div class="fatal-card">' +
        '<h2>加载失败</h2>' +
        '<p>' + esc(message) + '</p>' +
        '<p class="muted">请通过本机服务或 HTTPS 打开，例如：</p>' +
        '<pre>python3 -m http.server 8080 -d web</pre>' +
      '</div>';
    setTitle('加载失败');
  }

  function boot() {
    if (!window.MAIMAI_TAXONOMY || !window.MaimaiPath || !window.MaimaiB50) {
      showFatal('页面缺少曲库或练习数据。请刷新重试；还不行就检查部署时有没有漏文件。');
      return;
    }
    engine = window.MaimaiPath.createEngine(window.MAIMAI_TAXONOMY);
    setupAmbientParallax();

    fetch('./data/charts.json').then(function (response) {
      if (!response.ok) throw new Error('HTTP ' + response.status);
      return response.json();
    }).then(function (rows) {
      charts = engine.decodeCharts(rows);
      b50Matcher = b50Lib.createMatcher(charts);
      buildChartLookups();
      return fetch('./data/aliases.json').then(function (r) {
        return r.ok ? r.json() : {};
      }).catch(function () { return {}; });
    }).then(function (aliasMap) {
      aliases = aliasMap || {};
      setTitle('');
      window.addEventListener('hashchange', handleRoute);
      window.addEventListener('pagehide', stopAudioPreview);
      window.addEventListener('resize', hideAbilityHelp);
      window.addEventListener('scroll', hideAbilityHelp, true);
      document.addEventListener('keydown', function (event) {
        if (event.key !== 'Escape') return;
        if (abilityTermsOverlay) {
          closeAbilityTermsModal();
          return;
        }
        if (abilityHelpState.popover) hideAbilityHelp();
        closeChartsAdvancedPanel({ focus: true });
        closePathAdvancedOptions({ focus: true });
      });
      document.addEventListener('click', function (event) {
        if (!abilityHelpState.popover || abilityHelpState.popover.hidden) return;
        var target = event.target;
        if (target && target.closest && (
            target.closest('.ability-term-help') ||
            target.closest('.analysis-term-help') ||
            target.closest('#abilityHelpPopover') ||
            target.closest('[data-ability-terms]') ||
            target.closest('[data-analysis-terms]'))) return;
        hideAbilityHelp();
      });
      document.addEventListener('click', function (event) {
        var target = event.target;
        if (!target || !target.closest) return;
        if (!target.closest('#chartsAdvancedWrap')) closeChartsAdvancedPanel();
        if (!target.closest('#pathAdvancedOptions') &&
            !target.closest('#pathAdvancedToggle') &&
            !target.closest('#pathAdvancedSection')) {
          closePathAdvancedOptions();
        }
      });
      document.addEventListener('change', function (event) {
        var lock = event.target && event.target.id === 'lockMinLevel' ? event.target : null;
        if (!lock) return;
        state.lockMinLevel = !!lock.checked;
        handleRoute();
      });
      document.addEventListener('click', function (event) {
        var qqBindBtn = event.target && event.target.closest
          ? event.target.closest('[data-qq-bind]') : null;
        if (qqBindBtn) {
          event.preventDefault();
          openQqBindModal();
          return;
        }
        var scoreTab = event.target && event.target.closest
          ? event.target.closest('[data-scores-view]') : null;
        if (scoreTab) {
          var scoreView = scoreTab.getAttribute('data-scores-view');
          if (scoreView) {
            state.scores.view = scoreView;
            if (location.hash.indexOf('#/scores') !== 0) location.hash = '#/scores';
            else renderScores();
          }
          return;
        }
        var staminaBtn = event.target && event.target.closest
          ? event.target.closest('[data-stamina-action]') : null;
        if (staminaBtn) {
          var stamina = staminaBtn.getAttribute('data-stamina-action');
          if (stamina && stamina !== state.stamina) {
            state.stamina = stamina;
            handleRoute();
          }
          return;
        }
        var button = event.target && event.target.closest
          ? event.target.closest('[data-region-action]') : null;
        if (!button) return;
        var mode = button.getAttribute('data-region-action');
        if (!mode || mode === state.region) return;
        state.region = mode;
        handleRoute();
      });
      handleRoute();
      checkAccess();
      setupServiceWorker();
    }).catch(function (err) {
      showFatal('曲库数据加载失败：' + ((err && err.message) || err));
    });
  }

  boot();
})();
