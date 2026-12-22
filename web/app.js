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
  var renderedRoute = null;
  var homeScrollY = 0;
  var searchTimer = null;
  var toastTimer = null;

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

  var state = {
    home: { query: '', difficulty: '', page: 0 },
    pathSettings: { steps: 10, minLevel: 0, minGap: 0.45, maxGap: 1.10 }
  };

  function esc(value) {
    return String(value === null || value === undefined ? '' : value).replace(
      /[&<>"']/g,
      function (ch) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
      }
    );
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

  // Two external sources then a local CSS/initial placeholder.  The service
  // worker deliberately ignores cross-origin requests, so covers are never
  // precached or runtime-cached by this app.
  function coverHtml(songId, title, sizeClass) {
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
    return '<span class="cover ' + sizeClass + '" style="--cover-hue:' + hue + '" aria-hidden="true">' +
      '<span class="cover-fallback">' + initial + '</span>' +
      '<img class="cover-img" src="' + esc(primary) + '" ' +
        'data-cover-fallback="' + esc(fallback) + '" data-cover-fallback2="' + esc(fallback2) + '" ' +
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

  function dashValue(value) {
    return value === null || value === undefined || value === '' ? '—' : String(value);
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
    var parts = raw.split('/');
    if (parts[0] === 'b50') return { name: 'b50' };
    if ((parts[0] === 'chart' || parts[0] === 'path') && /^\d+$/.test(parts[1] || '')) {
      return { name: parts[0], index: Number(parts[1]) };
    }
    return { name: 'home' };
  }

  function chartLink(index) {
    return '#/chart/' + index;
  }

  // ---------------------------------------------------------------- home

  function filteredCharts() {
    var q = state.home.query.trim().toLowerCase();
    var diff = state.home.difficulty;
    var out = [];
    for (var i = 0; i < charts.length; i++) {
      var c = charts[i];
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

  function chartCardHtml(chart) {
    return '<a class="chart-card" href="' + chartLink(chart.index) + '">' +
      coverHtml(chart.song_id, chart.title, 'cover-list') +
      '<span class="card-main">' +
        '<span class="card-title">' + esc(chart.title) + '</span>' +
        '<span class="card-sub">' + esc(chart.coarse_class) +
          ' · NPS ' + fmtFixed(chart.notes_per_sec, 2) +
          ' · 物量 ' + esc(chart.total_notes) +
          ' · 曲 ID ' + esc(chart.song_id) +
          (aliases[String(chart.song_id)] ? ' · 别名 ' + esc(aliases[String(chart.song_id)].slice(0,3).join('、')) : '') + '</span>' +
      '</span>' +
      '<span class="card-side">' +
        badgeHtml(chart) +
        '<span class="card-level">' + esc(levelText(chart)) + '</span>' +
      '</span>' +
    '</a>';
  }

  function updateHomeList() {
    var filtered = filteredCharts();
    var total = filtered.length;
    var pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (state.home.page >= pages) state.home.page = pages - 1;
    if (state.home.page < 0) state.home.page = 0;

    var page = state.home.page;
    var start = page * PAGE_SIZE;
    var slice = filtered.slice(start, start + PAGE_SIZE);

    var countEl = document.getElementById('resultCount');
    var listEl = document.getElementById('chartList');
    var pagerEl = document.getElementById('pager');

    if (countEl) {
      if (!total) countEl.textContent = '没有匹配的谱面';
      else countEl.textContent = '共 ' + total + ' 张谱面 · 第 ' + (page + 1) + ' / ' + pages + ' 页';
    }
    if (listEl) {
      listEl.innerHTML = slice.length
        ? slice.map(chartCardHtml).join('')
        : '<div class="empty-state"><div class="empty-icon">空</div><p>换个关键词，或者清空难度筛选试试。</p></div>';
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
    var options = '<option value="">全部难度</option>';
    DIFF_NAMES.forEach(function (name) {
      options += '<option value="' + esc(name) + '">' + esc(name) + '</option>';
    });
    appEl.innerHTML =
      '<section class="hero">' +
        '<p class="eyebrow">MAIMAI PATHFINDER</p>' +
        '<h1>舞萌<span>链路</span></h1>' +
        '<p class="hero-sub">从 7095 张谱面里，找到通往目标谱的练习阶梯。</p>' +
      '</section>' +
      '<section class="toolbar" id="toolbar">' +
        '<label class="field search-field">' +
          '<span class="field-label">搜索曲名 / 曲 ID / chart ID</span>' +
          '<input id="searchInput" type="search" inputmode="search" autocomplete="off" ' +
            'autocapitalize="off" spellcheck="false" enterkeyhint="search" ' +
            'placeholder="例如 raputa、11662、11662-5">' +
        '</label>' +
        '<label class="field diff-field">' +
          '<span class="field-label">难度</span>' +
          '<select id="difficultySelect">' + options + '</select>' +
        '</label>' +
      '</section>' +
      '<div class="results-head">' +
        '<span id="resultCount" class="result-count"></span>' +
        '<span class="result-hint">纯静态 · 离线可用</span>' +
      '</div>' +
      '<div id="chartList" class="chart-list"></div>' +
      '<nav id="pager" class="pager" aria-label="分页"></nav>';

    var searchInput = document.getElementById('searchInput');
    var difficultySelect = document.getElementById('difficultySelect');
    var pagerEl = document.getElementById('pager');
    var listEl = document.getElementById('chartList');

    searchInput.value = state.home.query;
    difficultySelect.value = state.home.difficulty;

    searchInput.addEventListener('input', function () {
      state.home.query = searchInput.value;
      state.home.page = 0;
      clearTimeout(searchTimer);
      searchTimer = setTimeout(updateHomeList, 90);
    });
    difficultySelect.addEventListener('change', function () {
      state.home.difficulty = difficultySelect.value;
      state.home.page = 0;
      updateHomeList();
    });

    pagerEl.addEventListener('click', function (event) {
      var btn = event.target.closest('button[data-page]');
      if (!btn || btn.disabled) return;
      var page = state.home.page + (btn.getAttribute('data-page') === 'next' ? 1 : -1);
      state.home.page = Math.max(0, page);
      updateHomeList();
      var toolbar = document.getElementById('toolbar');
      if (toolbar) toolbar.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });

    updateHomeList();
  }

  // -------------------------------------------------------------- detail

  function renderDetail(chart) {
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
      : '<p class="muted">这张谱没有可展示的细标签。</p>';

    var sameSong = charts.filter(function (c) {
      return c.song_id === chart.song_id && c.index !== chart.index;
    }).sort(function (a, b) {
      if (a.level_num !== b.level_num) return a.level_num - b.level_num;
      return a.chart_id < b.chart_id ? -1 : (a.chart_id > b.chart_id ? 1 : 0);
    });
    var sameSongHtml = sameSong.length
      ? '<section class="panel">' +
          '<h2 class="panel-title">同曲其它难度</h2>' +
          '<div class="same-song-list">' +
            sameSong.map(function (c) {
              return '<a class="same-song" href="' + chartLink(c.index) + '">' +
                '<span>' + badgeHtml(c) + '</span>' +
                '<span class="same-song-level">' + esc(levelText(c)) + '</span>' +
              '</a>';
            }).join('') +
          '</div>' +
        '</section>'
      : '';

    appEl.innerHTML =
      '<article class="detail">' +
        '<a class="back-link" href="#/">← 返回列表</a>' +
        '<header class="detail-head detail-head-cover">' +
          '<div class="detail-cover">' + coverHtml(chart.song_id, chart.title, 'cover-lg') + '</div>' +
          '<div class="detail-head-main">' +
            '<h1 class="detail-title">' + esc(chart.title) + '</h1>' +
            (aliases[String(chart.song_id)] ? '<div class="detail-aliases">别名：' + esc(aliases[String(chart.song_id)].join(' / ')) + '</div>' : '') +
            '<div class="detail-badges">' + badgeHtml(chart) +
              '<span class="level-big">' + esc(levelText(chart)) + '</span>' +
              '<span class="chart-id">' + esc(chart.chart_id) + '</span>' +
            '</div>' +
          '</div>' +
        '</header>' +
        '<div class="stat-grid">' +
          '<div class="stat"><span class="stat-label">BPM</span>' +
            '<b class="stat-value">' + fmtBpm(chart.bpm_max) + '</b>' +
            '<span class="stat-sub">' + ((chart.bpm_changes || 0) > 0 ? '变速 ' + esc(chart.bpm_changes) + ' 次' : '恒定') + '</span></div>' +
          '<div class="stat"><span class="stat-label">物量</span>' +
            '<b class="stat-value">' + esc(chart.total_notes) + '</b>' +
            '<span class="stat-sub">总 note 数</span></div>' +
          '<div class="stat"><span class="stat-label">时长</span>' +
            '<b class="stat-value">' + fmtDuration(chart.duration) + '</b>' +
            '<span class="stat-sub">' + fmtFixed(chart.duration, 1) + ' 秒</span></div>' +
          '<div class="stat"><span class="stat-label">NPS</span>' +
            '<b class="stat-value">' + fmtFixed(chart.notes_per_sec, 2) + '</b>' +
            '<span class="stat-sub">notes / sec</span></div>' +
          '<div class="stat"><span class="stat-label">2 秒峰值</span>' +
            '<b class="stat-value">' + esc(chart.peak_density_2s) + '</b>' +
            '<span class="stat-sub">peak density 2s</span></div>' +
          '<div class="stat"><span class="stat-label">粗类</span>' +
            '<b class="stat-value stat-value-small">' + esc(chart.coarse_class) + '</b>' +
            '<span class="stat-sub">coarse class</span></div>' +
        '</div>' +
        '<div class="note-grid">' +
          '<div class="note-item"><span>tap</span><b>' + esc(chart.tap) + '</b></div>' +
          '<div class="note-item"><span>hold</span><b>' + esc(chart.hold) + '</b></div>' +
          '<div class="note-item"><span>slide</span><b>' + esc(chart.slide) + '</b></div>' +
          '<div class="note-item"><span>touch</span><b>' + esc(chart.touch) + '</b></div>' +
          '<div class="note-item"><span>break</span><b>' + esc(chart.break) + '</b></div>' +
        '</div>' +
        '<div class="actions">' +
          '<a class="primary-btn" href="#/path/' + chart.index + '">生成链路 →</a>' +
        '</div>' +
        '<section class="panel">' +
          '<h2 class="panel-title">细标签 Top 15（强度 ≥ 0.01）</h2>' +
          '<div class="tag-bars">' + tagHtml + '</div>' +
        '</section>' +
        sameSongHtml +
      '</article>';
  }

  // ---------------------------------------------------------------- path

  function renderPath(chart) {
    setTitle('生成链路 · ' + chart.title);
    var s = state.pathSettings;
    appEl.innerHTML =
      '<section class="path-page">' +
        '<a class="back-link" href="' + chartLink(chart.index) + '">← 目标详情</a>' +
        '<header class="path-head">' +
          '<p class="eyebrow">TRAINING PATH</p>' +
          '<h1 class="path-title">' + esc(chart.title) + '</h1>' +
          '<div class="detail-badges">' + badgeHtml(chart) +
            '<span class="level-big">' + esc(levelText(chart)) + '</span>' +
            '<span class="chart-id">目标 · ' + esc(chart.chart_id) + '</span>' +
          '</div>' +
        '</header>' +
        '<form class="config-card" id="pathForm" novalidate>' +
          '<div class="form-grid">' +
            '<label class="field">' +
              '<span class="field-label">步数（含目标，2–14）</span>' +
              '<input id="pathSteps" type="number" min="2" max="14" step="1" inputmode="numeric" value="' + esc(s.steps) + '">' +
            '</label>' +
            '<label class="field">' +
              '<span class="field-label">最低定数</span>' +
              '<input id="pathMinLevel" type="number" min="0" step="0.1" inputmode="decimal" placeholder="例如 13.7" value="' + esc(s.minLevel) + '">' +
            '</label>' +
          '</div>' +
          '<details class="advanced">' +
            '<summary>高级：相邻定数步长</summary>' +
            '<div class="form-grid">' +
              '<label class="field">' +
                '<span class="field-label">min gap</span>' +
                '<input id="pathMinGap" type="number" min="0.05" step="0.05" inputmode="decimal" value="' + esc(s.minGap) + '">' +
              '</label>' +
              '<label class="field">' +
                '<span class="field-label">max gap</span>' +
                '<input id="pathMaxGap" type="number" min="0.05" step="0.05" inputmode="decimal" value="' + esc(s.maxGap) + '">' +
              '</label>' +
            '</div>' +
            '<p class="form-hint">找不到时自动放宽到 0.35–1.30 与 0.30–1.60。</p>' +
          '</details>' +
          '<div class="form-error" id="pathError" role="alert"></div>' +
          '<button class="primary-btn wide" id="generatePath" type="submit">生成链路</button>' +
        '</form>' +
        '<div id="pathResult" class="path-result"></div>' +
      '</section>';

    var form = document.getElementById('pathForm');
    var stepsInput = document.getElementById('pathSteps');
    var minLevelInput = document.getElementById('pathMinLevel');
    var minGapInput = document.getElementById('pathMinGap');
    var maxGapInput = document.getElementById('pathMaxGap');
    var errorEl = document.getElementById('pathError');
    var resultEl = document.getElementById('pathResult');
    var button = document.getElementById('generatePath');
    var generation = 0;

    function setError(message) {
      errorEl.textContent = message || '';
    }

    function readSettings() {
      var steps = Number(stepsInput.value);
      if (!Number.isInteger(steps) || steps < 2 || steps > 14) {
        setError('步数必须是 2–14 的整数。');
        stepsInput.focus();
        return null;
      }
      var minLevel = minLevelInput.value.trim() === '' ? 0 : Number(minLevelInput.value);
      if (!Number.isFinite(minLevel) || minLevel < 0) {
        setError('最低定数必须是 ≥ 0 的数字，留空视为 0。');
        minLevelInput.focus();
        return null;
      }
      var minGap = minGapInput.value.trim() === '' ? 0.45 : Number(minGapInput.value);
      var maxGap = maxGapInput.value.trim() === '' ? 1.10 : Number(maxGapInput.value);
      if (!Number.isFinite(minGap) || !Number.isFinite(maxGap) || minGap <= 0 || maxGap < minGap) {
        setError('gap 需满足 0 < min gap ≤ max gap。');
        return null;
      }
      return { steps: steps, minLevel: minLevel, minGap: minGap, maxGap: maxGap };
    }

    function generate(isAuto) {
      setError('');
      var settings = readSettings();
      if (!settings) return;
      state.pathSettings = settings;
      var token = ++generation;
      button.disabled = true;
      button.textContent = '计算中…';
      resultEl.innerHTML = '<div class="loading-inline"><span class="spinner"></span>正在计算链路…</div>';

      setTimeout(function () {
        try {
          var result = engine.findPath(chart, charts, settings);
          if (token !== generation) return;
          renderPathResult(chart, result, settings);
          if (!isAuto) {
            resultEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }
        } catch (err) {
          if (token !== generation) return;
          resultEl.innerHTML = '';
          var message = (err && err.message) || '生成失败';
          if (message === 'no feasible training path found') {
            message = '未找到可行链路：可尝试减少步数或降低最低定数。';
          }
          setError(message);
        } finally {
          if (token === generation) {
            button.disabled = false;
            button.textContent = '生成链路';
          }
        }
      }, 30);
    }

    form.addEventListener('submit', function (event) {
      event.preventDefault();
      generate(false);
    });

    // Run once with the persisted/default settings.
    generate(true);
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
        (chart.coarse_class === target.coarse_class ? '同粗类' : '共享细标签');
      return '<tr' + (isTarget ? ' class="is-target"' : '') + '>' +
        '<td class="num">' + (i + 1) + '</td>' +
        '<td class="title-cell"><span class="title-with-cover">' +
          coverHtml(chart.song_id, chart.title, 'cover-sm') +
          '<a href="' + chartLink(chart.index) + '">' + esc(chart.title) + '</a>' +
        '</span></td>' +
        '<td class="nowrap">' + esc(chart.difficulty_name) + ' / ' + esc(levelText(chart)) + '</td>' +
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
          coverHtml(chart.song_id, chart.title, 'cover-sm') +
          '<span class="step-num">' + (i + 1) + '</span>' +
          '<a class="step-title" href="' + chartLink(chart.index) + '">' + esc(chart.title) + '</a>' +
          '<span class="step-meta">' + badgeHtml(chart) + ' ' + esc(levelText(chart)) + '</span>' +
        '</div>' +
        '<div class="step-sub">' +
          (isTarget ? '链路终点（目标谱）' : '与目标相似度 ' + fmtFixed(sim, 3)) +
          ' · ' + (chart.coarse_class === target.coarse_class ? '与目标同粗类' : '粗类不同，靠细标签关联') +
        '</div>' +
        '<div class="tag-line">' +
          '<span class="tag-line-label">common</span>' +
          '<div class="tag-chips">' + tagChipsHtml(tags.common, '无', 'common') + '</div>' +
        '</div>' +
        '<div class="tag-line">' +
          '<span class="tag-line-label">缺失/较弱</span>' +
          '<div class="tag-chips">' + tagChipsHtml(tags.missing, '无', 'missing') + '</div>' +
        '</div>' +
      '</section>';
    }).join('');

    var requestedNote = result.steps !== settings.steps
      ? '（请求 ' + settings.steps + ' 步，实际 ' + result.steps + ' 步）'
      : '';

    var resultEl = document.getElementById('pathResult');
    resultEl.innerHTML =
      '<div class="result-head">' +
        '<div>' +
          '<h2 class="section-title">训练链路</h2>' +
          '<p class="result-summary">' + result.path.length + ' 步' + requestedNote +
            ' · ' + esc(result.tierLabel) +
            ' · 平均相似度 ' + fmtFixed(result.averageSimilarity, 3) +
            ' · 步长 ' + fmtFixed(result.minGap, 2) + '–' + fmtFixed(result.maxGap, 2) +
          '</p>' +
        '</div>' +
        '<div class="result-actions">' +
          '<button type="button" class="ghost-btn" id="copyPathBtn">复制文本</button>' +
          '<button type="button" class="ghost-btn" id="downloadPathBtn">导出 .md</button>' +
        '</div>' +
      '</div>' +
      '<p class="table-hint">左右滑动表格查看 Δ定数与相似度；点击曲名可打开谱面详情。</p>' +
      '<div class="table-wrap">' +
        '<table class="path-table">' +
          '<thead><tr>' +
            '<th>#</th><th>曲名</th><th>难度 / 定数</th>' +
            '<th>Δ上一步</th><th>Δ目标</th><th>相似度</th><th>关联</th>' +
          '</tr></thead>' +
          '<tbody>' + rows + '</tbody>' +
        '</table>' +
      '</div>' +
      '<h2 class="section-title step-list-title">每一步练什么</h2>' +
      '<div class="step-cards">' + stepCards + '</div>';

    var text = buildPathText(target, result, settings);
    var copyBtn = document.getElementById('copyPathBtn');
    var downloadBtn = document.getElementById('downloadPathBtn');

    copyBtn.addEventListener('click', function () {
      copyText(text).then(function (ok) {
        showToast(ok ? '已复制链路文本' : '复制失败，请长按选择文本');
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
    lines.push('> 路径为**从简单到难**，最后一步是目标曲；由 舞萌链路 PWA 的本地算法生成。');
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
    lines.push('| 峰值密度（2秒窗） | ' + target.peak_density_2s + ' |');
    lines.push('| 粗类 | ' + target.coarse_class + ' |');
    lines.push('| tap/hold/slide/touch/break | ' + target.tap + ' / ' + target.hold +
      ' / ' + target.slide + ' / ' + target.touch + ' / ' + target.break + ' |');
    lines.push('');
    lines.push('### 细标签 Top 15');
    lines.push('');
    lines.push('| 细标签 | 强度 |');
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
        (chart.coarse_class === target.coarse_class ? '同粗类' : '共享细标签');
      lines.push('| ' + (i + 1) + ' | ' + mdEscape(chart.title) + ' | ' +
        chart.difficulty_name + ' / ' + levelText(chart) + ' | ' +
        (prev ? signedFixed(chart.level_num - prev.level_num, 2) : '—') + ' | ' +
        signedFixed(target.level_num - chart.level_num, 2) + ' | ' +
        fmtFixed(sim, 3) + ' | ' + relation + ' |');
    });
    lines.push('');
    lines.push('> 候选约束：' + result.tierLabel + '。相似度 = 0.85 × 加权余弦 + 0.15 × ' +
      'active_tags Jaccard；强度惩罚与 step gap 规则均与 analysis/path.py 一致。');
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
        lines.push('- 这是目标谱，前面各步的主配置均围绕它建立。');
      }
      lines.push('- common tags：' + (tags.common.length ? tags.common.join('、') : '—'));
      lines.push('- 缺失/较弱 tags：' + (tags.missing.length ? tags.missing.join('、') : '—'));
      lines.push('- 粗类：' + chart.coarse_class + '；与目标同粗类：' +
        (chart.coarse_class === target.coarse_class ? '是' : '否（靠细标签关联）'));
      lines.push('');
    });
    lines.push('## 4. 说明');
    lines.push('');
    lines.push('- 步数：请求 ' + settings.steps + ' 步，实际 ' + result.steps + ' 步（含目标）。');
    lines.push('- 最低定数：' + settings.minLevel + '。');
    lines.push('- 数据来源：analysis/features.jsonl；谱面与音乐版权归 SEGA 所有，本工具仅供个人学习。');
    lines.push('');
    return lines.join('\n');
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
        '<h2>B50 需要本地服务</h2>' +
        '<p class="muted">B50 会读取本机绑定信息，必须和 <code>api_server.py</code> 一起运行。' +
          '纯静态托管（GitHub Pages 等）没有 <code>/api/b50</code>，因此无法读取 B50。</p>' +
        (detail ? '<p class="b50-notice error">' + esc(detail) + '</p>' : '') +
        '<p class="muted">启动示例：</p>' +
        '<pre class="b50-command">python3 pwa/api_server.py 8765</pre>' +
        '<div class="b50-state-actions">' +
          '<button type="button" class="ghost-btn" id="b50Retry">重新检测</button>' +
          '<a class="ghost-btn" href="#/">返回谱面库</a>' +
        '</div>' +
      '</div>';
    var retry = page.querySelector('#b50Retry');
    if (retry) {
      retry.addEventListener('click', function () { loadB50(page); });
    }
  }

  function showB50Bind(page, notice, isError) {
    if (!pageAlive(page)) return;
    page.innerHTML =
      '<div class="b50-bind-card">' +
        '<p class="eyebrow">BIND PLAYER</p>' +
        '<h2>绑定玩家二维码</h2>' +
        '<p class="muted">尚未绑定。请在 maimai 机器上打开二维码，把以 ' +
          '<code>SGWCMAID</code> 开头的文本粘贴到下面。</p>' +
        (notice ? '<p class="b50-notice' + (isError ? ' error' : '') + '">' +
          esc(notice) + '</p>' : '') +
        '<form id="b50BindForm" novalidate>' +
          '<label class="field">' +
            '<span class="field-label">二维码文本</span>' +
            '<textarea id="b50Qr" rows="4" autocomplete="off" autocapitalize="off" ' +
              'spellcheck="false" placeholder="SGWCMAID..."></textarea>' +
          '</label>' +
          '<p class="form-hint">二维码通常几分钟内过期；过期请重新获取。</p>' +
          '<div class="form-error" id="b50BindError" role="alert"></div>' +
          '<button type="submit" class="primary-btn wide" id="b50BindBtn">绑定并读取 B50</button>' +
        '</form>' +
      '</div>';

    var form = page.querySelector('#b50BindForm');
    var qrEl = page.querySelector('#b50Qr');
    var errorEl = page.querySelector('#b50BindError');
    var button = page.querySelector('#b50BindBtn');

    form.addEventListener('submit', function (event) {
      event.preventDefault();
      errorEl.textContent = '';
      var qr = qrEl.value.trim();
      if (!qr) {
        errorEl.textContent = '请先粘贴二维码文本';
        qrEl.focus();
        return;
      }
      button.disabled = true;
      button.textContent = '绑定中…';

      fetch('/api/b50', {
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
        if (!pageAlive(page)) return;
        var response = result.response;
        var data = result.data;
        if (response.ok && data && data.ok === true &&
            Array.isArray(data.b35) && Array.isArray(data.b15)) {
          renderB50Data(page, data);
          showToast('绑定成功，已刷新 B50');
          return;
        }
        if (data && data.error) {
          // Show the backend error verbatim.
          errorEl.textContent = String(data.error);
        } else if (data) {
          errorEl.textContent = 'HTTP ' + response.status;
        } else {
          errorEl.textContent = 'B50 需要本地服务（/api/b50 没有返回 JSON）';
        }
        button.disabled = false;
        button.textContent = '绑定并读取 B50';
      }).catch(function () {
        if (!pageAlive(page)) return;
        errorEl.textContent = '无法连接本地 B50 服务';
        button.disabled = false;
        button.textContent = '绑定并读取 B50';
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
      showB50Bind(page, error, !unbound);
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
      showB50NoService(page, '无法连接本地 B50 服务');
    });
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
          '</span>' +
        '</span></td>' +
        '<td class="nowrap"><span class="badge diff-' + diffClass(diffName) + '">' +
          esc(diffName) + '</span></td>' +
        '<td class="num">' + esc(levelLabel) + '</td>' +
        '<td class="num">' + esc(achievementLabel) +
          (score.rate ? '<span class="score-rate">' + esc(score.rate) + '</span>' : '') +
        '</td>' +
        '<td class="num">' + esc(dashValue(score.dx_score)) + '</td>' +
        '<td class="num rating-cell">' + esc(dashValue(score.dx_rating)) + '</td>' +
      '</tr>';
    }).join('');
    return '<div class="table-wrap">' +
      '<table class="path-table b50-table">' +
        '<thead><tr>' +
          '<th>#</th><th>曲名</th><th>难度</th><th>定数</th>' +
          '<th>达成率</th><th>DX 分</th><th>单曲 rating</th>' +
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
      showToast('不在谱面库');
      return;
    }
    location.hash = chartLink(chart.index);
  }

  function renderB50Data(page, data) {
    if (!pageAlive(page)) return;
    var b35 = b50SortScores(data.b35);
    var b15 = b50SortScores(data.b15);
    page.innerHTML =
      '<header class="b50-head">' +
        '<p class="eyebrow">BEST 50</p>' +
        '<div class="b50-head-row">' +
          '<div>' +
            '<h1 class="b50-title">B50</h1>' +
            '<p class="b50-sub">来自本机 api_server.py · 最近一次绑定</p>' +
          '</div>' +
          '<button type="button" class="ghost-btn" id="b50Refresh">刷新</button>' +
        '</div>' +
      '</header>' +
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
      '<p class="table-hint">按单曲 rating 降序 · 点击任意一行，按标题 + 定数匹配谱面库；左右滑动可查看全部列。</p>' +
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
      '</div>';

    var refresh = page.querySelector('#b50Refresh');
    if (refresh) {
      refresh.addEventListener('click', function () { loadB50(page); });
    }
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
        '<a class="primary-btn" href="#/">回到列表</a>' +
      '</div>';
  }

  function updateNav(route) {
    var items = document.querySelectorAll('.topnav a[data-nav]');
    var activeName = route.name === 'b50' ? 'b50' : 'charts';
    for (var i = 0; i < items.length; i++) {
      var active = items[i].getAttribute('data-nav') === activeName;
      items[i].classList.toggle('active', active);
      if (active) items[i].setAttribute('aria-current', 'page');
      else items[i].removeAttribute('aria-current');
    }
  }

  function handleRoute() {
    var next = parseRoute();
    var previous = renderedRoute;

    if (previous && previous.name === 'home') {
      homeScrollY = window.scrollY;
    }

    updateNav(next);

    if (next.name === 'home') {
      renderHome();
    } else if (next.name === 'b50') {
      renderB50();
    } else {
      var chart = charts[next.index];
      if (!chart) renderNotFound();
      else if (next.name === 'chart') renderDetail(chart);
      else renderPath(chart);
    }

    renderedRoute = next;
    if (next.name === 'home' && previous && previous.name !== 'home') {
      window.scrollTo(0, homeScrollY);
    } else {
      window.scrollTo(0, 0);
    }
  }

  // ---------------------------------------------------------- boot & PWA

  function setupServiceWorker() {
    var secure = location.protocol === 'https:' || location.hostname === 'localhost' ||
      location.hostname === '127.0.0.1';
    if (!('serviceWorker' in navigator) || !secure) {
      badgeEl.textContent = '需 HTTPS 才能离线';
      badgeEl.classList.remove('ready');
      return;
    }
    badgeEl.textContent = '离线缓存中';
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
      badgeEl.textContent = '离线不可用';
    });
  }

  function showFatal(message) {
    appEl.innerHTML =
      '<div class="fatal-card">' +
        '<h2>加载失败</h2>' +
        '<p>' + esc(message) + '</p>' +
        '<p class="muted">请通过本地 HTTP 服务器或 HTTPS 打开，例如：</p>' +
        '<pre>python3 -m http.server 8080 -d pwa</pre>' +
      '</div>';
    setTitle('加载失败');
  }

  function boot() {
    if (!window.MAIMAI_TAXONOMY || !window.MaimaiPath || !window.MaimaiB50) {
      showFatal('页面缺少算法、标签或 B50 辅助文件。请确认 data/taxonomy.js、path.js 与 b50.js 已随包发布。');
      return;
    }
    engine = window.MaimaiPath.createEngine(window.MAIMAI_TAXONOMY);

    fetch('./data/charts.json').then(function (response) {
      if (!response.ok) throw new Error('HTTP ' + response.status);
      return response.json();
    }).then(function (rows) {
      charts = engine.decodeCharts(rows);
      b50Matcher = b50Lib.createMatcher(charts);
      return fetch('./data/aliases.json').then(function (r) {
        return r.ok ? r.json() : {};
      }).catch(function () { return {}; });
    }).then(function (aliasMap) {
      aliases = aliasMap || {};
      setTitle('');
      window.addEventListener('hashchange', handleRoute);
      handleRoute();
      setupServiceWorker();
    }).catch(function (err) {
      showFatal('无法读取 data/charts.json：' + ((err && err.message) || err));
    });
  }

  boot();
})();
