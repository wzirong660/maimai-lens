/* 机厅 / 工具：Arcadegent 中国机厅地图 + 服务器状态 + 工具占位. */
(function (root) {
  'use strict';

  var DEFAULT_FILTERS = {
    q: '', province: '', city: '', machine: 'maimai',
    maimai_qty: 'all', map_filter: 'all', open_filter: 'all', sort: 'default'
  };
  var FILTER_MOBILE = '(max-width: 760px)';

  var state = {
    container: null,
    options: null,
    meta: null,
    map: null,
    cityLayer: null,
    storeLayer: null,
    storeMarkers: {},
    filters: cloneFilters(DEFAULT_FILTERS),
    draftFilters: cloneFilters(DEFAULT_FILTERS),
    filterOpen: false,
    pickerEl: null,
    pickerKeyHandler: null,
    page: 1,
    pages: 1,
    listSeq: 0,
    mapSeq: 0,
    statusHtml: '',
    detailEl: null,
    keyHandler: null,
    queueTimer: null,
    queueStoreId: null,
    tool: 'rating'
  };

  var DAY_NAMES = { mon: '周一', tue: '周二', wed: '周三', thu: '周四', fri: '周五', sat: '周六', sun: '周日' };
  var STATUS_SEQ = 0;

  function esc(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function fmtNumber(value) {
    var n = Number(value);
    return Number.isFinite(n) ? n.toLocaleString('zh-CN') : '—';
  }

  function fmtDate(value) {
    if (!value) return '—';
    var d = new Date(value);
    if (!Number.isFinite(d.getTime())) return String(value);
    return d.toLocaleDateString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' });
  }

  function fmtClock(value) {
    if (!value) return '—';
    var d = new Date(value);
    if (!Number.isFinite(d.getTime())) return String(value);
    return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
  }

  function api(url) {
    return fetch(url, { cache: 'no-store', headers: { Accept: 'application/json' } })
      .then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (data) {
          if (!response.ok || !data || data.ok !== true) {
            var err = new Error((data && data.error) || ('HTTP ' + response.status));
            err.status = response.status;
            throw err;
          }
          return data;
        });
      });
  }

  function postApi(url, payload) {
    return fetch(url, {
      method: 'POST',
      cache: 'no-store',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {})
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (!response.ok || !data || data.ok !== true) {
          var err = new Error((data && data.error) || ('HTTP ' + response.status));
          err.status = response.status;
          err.code = data && data.code;
          throw err;
        }
        return data;
      });
    });
  }

  function cloneFilters(source) {
    var out = {};
    Object.keys(DEFAULT_FILTERS).forEach(function (key) {
      out[key] = source && source[key] !== undefined && source[key] !== null ? String(source[key]) : DEFAULT_FILTERS[key];
    });
    return out;
  }

  function normalizeFilters(source) {
    var out = cloneFilters(DEFAULT_FILTERS);
    if (!source) return out;
    out.q = String(source.q || '');
    out.province = String(source.province || '');
    out.city = String(source.city || '');
    out.machine = String(source.machine || 'maimai');
    out.maimai_qty = ['all', '1', '2', '4', 'unknown'].indexOf(String(source.maimai_qty)) >= 0
      ? String(source.maimai_qty) : 'all';
    out.map_filter = ['all', 'map', 'list'].indexOf(String(source.map_filter)) >= 0
      ? String(source.map_filter) : 'all';
    out.open_filter = ['all', 'open', 'closed', 'unknown'].indexOf(String(source.open_filter)) >= 0
      ? String(source.open_filter) : 'all';
    out.sort = ['default', 'maimai_desc', 'name'].indexOf(String(source.sort)) >= 0
      ? String(source.sort) : 'default';
    return out;
  }

  function filtersFromQuery(query) {
    var params = new URLSearchParams(query || '');
    var filters = normalizeFilters({
      q: params.get('q') || '',
      province: params.get('province') || '',
      city: params.get('city') || '',
      machine: params.get('machine') || 'maimai',
      maimai_qty: params.get('maimai_qty') || 'all',
      map_filter: params.get('map_filter') || 'all',
      open_filter: params.get('open_filter') || 'all',
      sort: params.get('sort') || 'default'
    });
    var page = parseInt(params.get('page') || '1', 10);
    return { filters: filters, page: Number.isFinite(page) && page > 1 ? page : 1 };
  }

  function urlParams() {
    var f = state.filters;
    var params = new URLSearchParams();
    if (f.q) params.set('q', f.q);
    if (f.province) params.set('province', f.province);
    if (f.city) params.set('city', f.city);
    if (f.machine && f.machine !== 'maimai') params.set('machine', f.machine);
    if (f.maimai_qty && f.maimai_qty !== 'all') params.set('maimai_qty', f.maimai_qty);
    if (f.map_filter && f.map_filter !== 'all') params.set('map_filter', f.map_filter);
    if (f.open_filter && f.open_filter !== 'all') params.set('open_filter', f.open_filter);
    if (f.sort && f.sort !== 'default') params.set('sort', f.sort);
    if (state.page > 1) params.set('page', String(state.page));
    return params;
  }

  function syncUrl() {
    var qs = urlParams().toString();
    var next = '#/arcades' + (qs ? '?' + qs : '');
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, '', next);
    }
  }

  function queryUrl(path, extra) {
    var f = state.filters;
    var params = new URLSearchParams();
    if (f.q) params.set('q', f.q);
    if (f.province) params.set('province', f.province);
    if (f.city) params.set('city', f.city);
    params.set('machine', f.machine || 'all');
    if (f.maimai_qty && f.maimai_qty !== 'all') params.set('maimai_qty', f.maimai_qty);
    if (f.map_filter && f.map_filter !== 'all') params.set('map_filter', f.map_filter);
    if (f.open_filter && f.open_filter !== 'all') params.set('open_filter', f.open_filter);
    if (f.sort && f.sort !== 'default') params.set('sort', f.sort);
    Object.keys(extra || {}).forEach(function (key) { params.set(key, extra[key]); });
    return path + '?' + params.toString();
  }

  function filterLabels(filters) {
    var chips = [];
    if (filters.province || filters.city) {
      chips.push({ key: 'location', label: filters.province
        ? (filters.city ? filters.province + ' · ' + filters.city : filters.province)
        : filters.city });
    }
    if (filters.machine && filters.machine !== 'maimai') {
      chips.push({ key: 'machine', label: filters.machine === 'all' ? '全部机种' : machineLabel(filters.machine) });
    }
    var qtyLabels = { '1': '舞萌≥1台', '2': '舞萌≥2台', '4': '舞萌≥4台', 'unknown': '舞萌数量未知' };
    if (filters.maimai_qty && filters.maimai_qty !== 'all') {
      chips.push({ key: 'maimai_qty', label: qtyLabels[filters.maimai_qty] || filters.maimai_qty });
    }
    if (filters.map_filter === 'map') chips.push({ key: 'map_filter', label: '可地图' });
    if (filters.map_filter === 'list') chips.push({ key: 'map_filter', label: '仅列表' });
    if (filters.open_filter === 'open') chips.push({ key: 'open_filter', label: '营业中' });
    if (filters.open_filter === 'closed') chips.push({ key: 'open_filter', label: '已打烊' });
    if (filters.open_filter === 'unknown') chips.push({ key: 'open_filter', label: '营业未知' });
    return chips;
  }

  function filterCount(filters) {
    return filterLabels(filters).length;
  }

  function isMobileFilters() {
    return typeof window.matchMedia === 'function' && window.matchMedia(FILTER_MOBILE).matches;
  }

  function resetMap() {
    if (state.map) {
      try { state.map.remove(); } catch (err) { /* already detached */ }
    }
    state.map = null;
    state.cityLayer = null;
    state.storeLayer = null;
    state.storeMarkers = {};
  }

  function pageShell() {
    return '' +
      '<div class="arcades-page" id="arcadesPage">' +
        '<header class="arcades-head">' +
          '<p class="eyebrow">ARCADE MAP · TOOLS</p>' +
          '<h1 class="arcades-title">机厅 / 工具</h1>' +
          '<p class="arcades-sub" id="arcadesSub">正在读取全国音游地图数据…</p>' +
        '</header>' +
        '<section class="panel arcade-filters" id="arcadeFilters">' +
          '<div class="arcade-search-row">' +
            '<label class="field arcade-search-field"><span class="field-label">店名 / 地址 / 拼音</span>' +
              '<input id="arcadeSearch" type="search" inputmode="search" autocomplete="off" placeholder="例如 广州、南京西路、烈火">' +
            '</label>' +
            '<button type="button" class="ghost-btn compact arcade-filter-toggle" id="arcadeFilterToggle" ' +
              'aria-controls="arcadeFilterPanel" aria-expanded="false">筛选 <span id="arcadeFilterCount">0</span></button>' +
          '</div>' +
          '<div class="arcade-active-row">' +
            '<div class="arcade-active-chips" id="arcadeActiveChips"></div>' +
            '<button type="button" class="arcade-clear-filters" id="arcadeClearFilters" hidden>清空筛选</button>' +
            '<span class="arcade-active-count" id="arcadeActiveCount">已选 0 项</span>' +
          '</div>' +
          '<div class="arcade-filter-backdrop" id="arcadeFilterBackdrop" hidden></div>' +
          '<div class="arcade-filter-panel" id="arcadeFilterPanel" role="region" aria-label="筛选条件">' +
            '<div class="arcade-filter-head">' +
              '<div><p class="eyebrow">FILTERS</p><h2 id="arcadeFilterTitle">筛选条件</h2>' +
                '<p class="arcade-filter-sub" id="arcadeFilterDraftCount">本次选择 0 项</p></div>' +
              '<button type="button" class="ghost-btn compact arcade-filter-close" id="arcadeFilterClose">关闭</button>' +
            '</div>' +
            '<div class="arcade-filter-grid">' +
              '<div class="arcade-filter-field arcade-filter-location">' +
                '<span class="field-label">省 / 城市</span>' +
                '<div class="arcade-picker-buttons">' +
                  '<button type="button" class="arcade-picker-button" id="arcadeProvinceBtn" data-arcade-picker="province" ' +
                    'aria-label="选择省份" aria-haspopup="listbox">全部省份</button>' +
                  '<button type="button" class="arcade-picker-button" id="arcadeCityBtn" data-arcade-picker="city" ' +
                    'aria-label="选择城市" aria-haspopup="listbox">全部城市</button>' +
                '</div>' +
              '</div>' +
              '<div class="arcade-filter-field">' +
                '<span class="field-label">机种</span>' +
                '<button type="button" class="arcade-picker-button" id="arcadeMachineBtn" data-arcade-picker="machine" ' +
                  'aria-label="选择机种" aria-haspopup="listbox">舞萌 DX</button>' +
              '</div>' +
              '<div class="arcade-filter-field">' +
                '<span class="field-label">舞萌机台</span>' +
                '<div class="arcade-seg" role="group" aria-label="舞萌机台数量">' +
                  '<button type="button" data-arcade-qty="all" aria-pressed="true">不限</button>' +
                  '<button type="button" data-arcade-qty="1" aria-pressed="false">≥1台</button>' +
                  '<button type="button" data-arcade-qty="2" aria-pressed="false">≥2台</button>' +
                  '<button type="button" data-arcade-qty="4" aria-pressed="false">≥4台</button>' +
                  '<button type="button" data-arcade-qty="unknown" aria-pressed="false">未知</button>' +
                '</div>' +
              '</div>' +
              '<div class="arcade-filter-field">' +
                '<span class="field-label">地图</span>' +
                '<div class="arcade-seg" role="group" aria-label="地图可用性">' +
                  '<button type="button" data-arcade-map="all" aria-pressed="true">不限</button>' +
                  '<button type="button" data-arcade-map="map" aria-pressed="false">可地图</button>' +
                  '<button type="button" data-arcade-map="list" aria-pressed="false">仅列表</button>' +
                '</div>' +
              '</div>' +
              '<div class="arcade-filter-field">' +
                '<span class="field-label">营业</span>' +
                '<div class="arcade-seg" role="group" aria-label="营业状态">' +
                  '<button type="button" data-arcade-open="all" aria-pressed="true">不限</button>' +
                  '<button type="button" data-arcade-open="open" aria-pressed="false">营业中</button>' +
                  '<button type="button" data-arcade-open="closed" aria-pressed="false">已打烊</button>' +
                  '<button type="button" data-arcade-open="unknown" aria-pressed="false">未知</button>' +
                '</div>' +
              '</div>' +
              '<div class="arcade-filter-field">' +
                '<span class="field-label">排序</span>' +
                '<div class="arcade-seg" role="group" aria-label="机厅排序">' +
                  '<button type="button" data-arcade-sort="default" aria-pressed="true">默认</button>' +
                  '<button type="button" data-arcade-sort="maimai_desc" aria-pressed="false">机台多</button>' +
                  '<button type="button" data-arcade-sort="name" aria-pressed="false">店名</button>' +
                '</div>' +
              '</div>' +
            '</div>' +
            '<p class="arcade-filter-note">营业状态按数据营业时间与当前北京时间估算，非实时；缺失/异常显示未知。机台数量缺失/未知单独标注，不按 0 处理。</p>' +
            '<div class="arcade-filter-actions">' +
              '<button type="button" class="ghost-btn compact" id="arcadeFilterReset">重置筛选</button>' +
              '<button type="button" class="primary-btn compact" id="arcadeFilterApply">应用筛选</button>' +
            '</div>' +
          '</div>' +
          '<p class="form-hint" id="arcadeFilterHint">默认只看舞萌 DX；地图只叠加 GCJ-02 门店，WGS-84/无坐标门店仍可在列表和详情查看。</p>' +
        '</section>' +
        '<div class="arcade-map-layout">' +
          '<section class="panel arcade-map-panel" id="arcadeMapPanel">' +
            '<div class="arcade-map-head"><div><p class="eyebrow">MAP</p><h2>机厅地图</h2></div>' +
              '<div class="arcade-map-actions"><span class="arcade-map-count" id="arcadeMapCount"></span>' +
                '<button type="button" class="ghost-btn compact" id="arcadeMapFull">全屏地图</button></div></div>' +
            '<div id="arcadeMap" class="arcade-map" aria-label="全国机厅地图"></div>' +
            '<p class="arcade-map-note" id="arcadeMapNote"></p>' +
          '</section>' +
          '<section class="panel arcade-list-panel">' +
            '<div class="arcade-list-head"><div><p class="eyebrow">LIST</p><h2>机厅列表</h2></div>' +
              '<span class="arcade-list-count" id="arcadeListCount"></span></div>' +
            '<div id="arcadeList" class="arcade-list"></div>' +
            '<nav id="arcadePager" class="pager" aria-label="机厅分页"></nav>' +
          '</section>' +
        '</div>' +
        '<section class="panel arcade-status-panel" id="arcadeStatusPanel">' +
          '<div class="arcade-status-head"><div><p class="eyebrow">SERVER STATUS</p><h2>舞萌服务器状态</h2></div>' +
            '<button type="button" class="ghost-btn compact" id="arcadeStatusRefresh">刷新</button></div>' +
          '<div id="arcadeStatusBody"><div class="loading-inline"><span class="spinner"></span>正在查询服务器状态…</div></div>' +
        '</section>' +
        '<section class="panel arcade-tools">' +
          '<div class="arcade-tools-head"><p class="eyebrow">TOOLS</p><h2>工具</h2>' +
            '<span class="muted">排卡 / 服务器状态 / 好友对比 / 谱面预览 / 计算器</span></div>' +
          '<div class="arcade-tool-grid">' +
            '<article class="arcade-tool-card arcade-calc-card">' +
              '<h3>单曲 Rating 计算器</h3>' +
              '<p class="muted">换算单曲 Rating、由目标反推达成率、查看当前 Rating 容错。仅供估算，不写入 B50。</p>' +
              '<div class="arcade-calc-grid">' +
                '<label class="field"><span class="field-label">定数</span><input id="calcDs" type="number" step="0.1" min="1" max="15" value="14.0" inputmode="decimal"></label>' +
                '<label class="field"><span class="field-label">达成率</span><input id="calcAch" type="number" step="0.0001" min="0" max="100.5" value="100.5" inputmode="decimal"></label>' +
                '<label class="field"><span class="field-label">目标 Rating</span><input id="calcTarget" type="number" step="1" min="0" max="500" value="315" inputmode="numeric"></label>' +
              '</div>' +
              '<div class="arcade-calc-result" id="calcResult" aria-live="polite"></div>' +
            '</article>' +
            '<article class="arcade-tool-card arcade-queue-card">' +
              '<h3>排卡</h3>' +
              '<p>在机厅列表点「排卡」或打开门店详情；支持全店队列、指定机台、1P/2P 偏好。QQ 群里 @机器人 可直接发 排队 / 取消 / 我的排队 / 排队情况 / 完成。</p>' +
              '<p class="queue-note">数据为玩家自助排队，不代表机厅官方；到店请以现场为准。</p>' +
              '<div id="arcadeMyQueue" class="arcade-my-queue"><div class="loading-inline"><span class="spinner"></span>正在读取我的排队…</div></div>' +
            '</article>' +
            '<article class="arcade-tool-card"><h3>好友对比</h3>' +
              '<p>需要双方授权或分享码；当前未开放好友成绩读取，不展示未经授权的好友数据。</p>' +
              '<span class="pending-tag">下一批</span></article>' +
            '<article class="arcade-tool-card"><h3>谱面预览</h3>' +
              '<p>需要 simai / 社区渲染支持；当前先保留入口，谱面细节仍在谱面详情页。</p>' +
              '<span class="pending-tag">下一批</span></article>' +
            '<article class="arcade-tool-card"><h3>试听</h3>' +
              '<p>曲库详情已接入 LXNS 落雪咖啡屋公开音源，仅在线播放、不存音频；源失败时显示暂不可用。未绑定也能播。</p>' +
              '<span class="mini-tag hot">已接入</span></article>' +
          '</div>' +
        '</section>' +
        '<section class="arcade-attribution" id="arcadeAttribution"></section>' +
      '</div>';
  }

  function renderFilterControls() {
    var meta = state.meta;
    if (!meta) return;
    var draft = state.draftFilters;
    var provinceBtn = document.getElementById('arcadeProvinceBtn');
    var cityBtn = document.getElementById('arcadeCityBtn');
    var machineBtn = document.getElementById('arcadeMachineBtn');
    if (provinceBtn) provinceBtn.textContent = draft.province || '全部省份';
    if (cityBtn) cityBtn.textContent = draft.city || '全部城市';
    if (machineBtn) machineBtn.textContent = draft.machine === 'all' ? '全部机种' : machineLabel(draft.machine);
    [['data-arcade-qty', 'maimai_qty'], ['data-arcade-map', 'map_filter'],
      ['data-arcade-open', 'open_filter'], ['data-arcade-sort', 'sort']].forEach(function (group) {
      Array.prototype.forEach.call(document.querySelectorAll('[' + group[0] + ']'), function (button) {
        var active = button.getAttribute(group[0]) === String(draft[group[1]]);
        button.classList.toggle('active', active);
        button.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
    });
    var draftCount = document.getElementById('arcadeFilterDraftCount');
    if (draftCount) draftCount.textContent = '本次选择 ' + fmtNumber(filterCount(draft)) + ' 项';
  }

  function renderActiveChips() {
    var chips = filterLabels(state.filters);
    var count = chips.length;
    var box = document.getElementById('arcadeActiveChips');
    var clear = document.getElementById('arcadeClearFilters');
    var countEl = document.getElementById('arcadeFilterCount');
    var activeCount = document.getElementById('arcadeActiveCount');
    var toggle = document.getElementById('arcadeFilterToggle');
    if (box) {
      box.innerHTML = chips.length ? chips.map(function (chip) {
        return '<button type="button" class="arcade-filter-chip" data-filter-chip="' + esc(chip.key) + '" ' +
          'aria-label="移除 ' + esc(chip.label) + '">' + esc(chip.label) +
          '<span aria-hidden="true">×</span></button>';
      }).join('') : '<span class="arcade-active-empty">未选筛选</span>';
    }
    if (clear) clear.hidden = !chips.length;
    if (countEl) countEl.textContent = String(count);
    if (activeCount) activeCount.textContent = '已选 ' + count + ' 项';
    if (toggle) toggle.setAttribute('aria-label', '打开筛选，当前已选 ' + count + ' 项');
  }

  function openFilterSheet() {
    if (!isMobileFilters() || state.filterOpen || !state.meta) return;
    closePicker();
    state.draftFilters = cloneFilters(state.filters);
    state.filterOpen = true;
    renderFilterControls();
    var panel = document.getElementById('arcadeFilterPanel');
    var backdrop = document.getElementById('arcadeFilterBackdrop');
    var toggle = document.getElementById('arcadeFilterToggle');
    if (panel) {
      panel.classList.add('open');
      panel.setAttribute('role', 'dialog');
      panel.setAttribute('aria-modal', 'true');
    }
    if (backdrop) backdrop.hidden = false;
    if (toggle) toggle.setAttribute('aria-expanded', 'true');
    document.body.classList.add('arcade-filter-open');
    setTimeout(function () {
      var focus = document.getElementById('arcadeProvinceBtn');
      if (focus) focus.focus();
    }, 0);
  }

  function closeFilterSheet() {
    if (!state.filterOpen) return;
    state.filterOpen = false;
    state.draftFilters = cloneFilters(state.filters);
    var panel = document.getElementById('arcadeFilterPanel');
    var backdrop = document.getElementById('arcadeFilterBackdrop');
    var toggle = document.getElementById('arcadeFilterToggle');
    if (panel) {
      panel.classList.remove('open');
      panel.setAttribute('role', 'region');
      panel.removeAttribute('aria-modal');
    }
    if (backdrop) backdrop.hidden = true;
    if (toggle) toggle.setAttribute('aria-expanded', 'false');
    document.body.classList.remove('arcade-filter-open');
    renderFilterControls();
    if (toggle) toggle.focus();
  }

  function closePicker() {
    if (state.pickerKeyHandler) {
      document.removeEventListener('keydown', state.pickerKeyHandler);
      state.pickerKeyHandler = null;
    }
    if (state.pickerEl && state.pickerEl.parentNode) state.pickerEl.parentNode.removeChild(state.pickerEl);
    state.pickerEl = null;
    if (state.pickerReturnFocus && typeof state.pickerReturnFocus.focus === 'function') {
      try { state.pickerReturnFocus.focus(); } catch (err) { /* ignore */ }
    }
    state.pickerReturnFocus = null;
  }

  function cityInProvince(province, city) {
    return (state.meta && state.meta.cities || []).some(function (item) {
      return item.province === province && item.name === city;
    });
  }

  function selectPicker(kind, value, province) {
    var draft = state.draftFilters;
    if (kind === 'province') {
      draft.province = value || '';
      if (!value) draft.city = '';
      else if (draft.city && !cityInProvince(value, draft.city)) draft.city = '';
    } else if (kind === 'city') {
      draft.city = value || '';
      if (value && province) draft.province = province;
    } else if (kind === 'machine') {
      draft.machine = value || 'all';
    }
    closePicker();
    renderFilterControls();
  }

  function openPicker(kind) {
    var meta = state.meta;
    if (!meta || !document.body.contains(state.container)) return;
    closePicker();
    state.pickerReturnFocus = document.activeElement;
    var title = kind === 'province' ? '选择省份' : kind === 'city' ? '选择城市' : '选择机种';
    var placeholder = kind === 'city' ? '搜索城市或省份' : kind === 'province' ? '搜索省份' : '搜索机种';
    var options = [];
    var current = kind === 'province' ? state.draftFilters.province
      : kind === 'city' ? state.draftFilters.city : state.draftFilters.machine;
    if (kind === 'province') {
      options.push({ value: '', label: '全部省份' });
      (meta.provinces || []).forEach(function (item) {
        options.push({ value: item.name, label: item.name });
      });
    } else if (kind === 'city') {
      options.push({ value: '', label: '全部城市' });
      (meta.cities || []).filter(function (item) {
        return !state.draftFilters.province || item.province === state.draftFilters.province;
      }).forEach(function (item) {
        options.push({
          value: item.name, province: item.province,
          label: state.draftFilters.province ? item.name : item.name + ' · ' + item.province
        });
      });
    } else {
      options.push({ value: 'all', label: '全部机种' });
      (meta.machines || []).slice().sort(function (a, b) {
        if (a.key === 'maimai') return -1;
        if (b.key === 'maimai') return 1;
        return 0;
      }).forEach(function (item) {
        options.push({ value: item.key, label: item.label });
      });
    }
    var overlay = document.createElement('div');
    overlay.className = 'arcade-picker-overlay';
    overlay.innerHTML = '<div class="arcade-picker" role="dialog" aria-modal="true" aria-label="' + esc(title) + '">' +
      '<div class="arcade-picker-head"><div><p class="eyebrow">SELECT</p><h3>' + esc(title) + '</h3></div>' +
        '<button type="button" class="ghost-btn compact" data-picker-close>关闭</button></div>' +
      '<label class="field arcade-picker-search"><span class="field-label">搜索</span>' +
        '<input id="arcadePickerSearch" type="search" autocomplete="off" placeholder="' + esc(placeholder) + '"></label>' +
      '<div class="arcade-picker-list" id="arcadePickerList" role="listbox">' +
        options.map(function (option) {
          var active = String(option.value) === String(current || '');
          return '<button type="button" class="arcade-picker-option' + (active ? ' active' : '') + '" ' +
            'data-picker-value="' + esc(option.value) + '" ' +
            (option.province ? 'data-picker-province="' + esc(option.province) + '" ' : '') +
            'data-picker-label="' + esc(String(option.label).toLowerCase()) + '">' +
            '<span>' + esc(option.label) + '</span>' + (active ? '<b>当前</b>' : '') + '</button>';
        }).join('') +
      '</div></div>';
    document.body.appendChild(overlay);
    state.pickerEl = overlay;
    var search = overlay.querySelector('#arcadePickerSearch');
    var list = overlay.querySelector('#arcadePickerList');
    if (search) {
      search.addEventListener('input', function () {
        var query = search.value.trim().toLowerCase();
        Array.prototype.forEach.call(list.children, function (button) {
          button.hidden = !!query && String(button.getAttribute('data-picker-label') || '').indexOf(query) < 0;
        });
      });
    }
    overlay.addEventListener('click', function (event) {
      if (event.target === overlay || (event.target.closest && event.target.closest('[data-picker-close]'))) {
        closePicker();
        return;
      }
      var option = event.target.closest ? event.target.closest('[data-picker-value]') : null;
      if (!option) return;
      selectPicker(kind, option.getAttribute('data-picker-value') || '', option.getAttribute('data-picker-province') || '');
    });
    state.pickerKeyHandler = function (event) { if (event.key === 'Escape') closePicker(); };
    document.addEventListener('keydown', state.pickerKeyHandler);
    setTimeout(function () { if (search) search.focus(); }, 0);
  }

  function applyDraftFilters() {
    state.filters = cloneFilters(state.draftFilters);
    state.page = 1;
    state.draftFilters = cloneFilters(state.filters);
    if (state.filterOpen) closeFilterSheet();
    closePicker();
    syncUrl();
    renderFilterControls();
    renderActiveChips();
    loadList();
    loadMap();
  }

  function resetFilterKey(filters, key) {
    if (key === 'location') {
      filters.province = '';
      filters.city = '';
    } else if (key === 'machine') {
      filters.machine = 'maimai';
    } else if (key === 'maimai_qty') {
      filters.maimai_qty = 'all';
    } else if (key === 'map_filter') {
      filters.map_filter = 'all';
    } else if (key === 'open_filter') {
      filters.open_filter = 'all';
    }
  }

  function removeFilter(key) {
    var filters = cloneFilters(state.filters);
    resetFilterKey(filters, key);
    state.filters = filters;
    state.draftFilters = cloneFilters(filters);
    state.page = 1;
    closePicker();
    if (state.filterOpen) closeFilterSheet();
    syncUrl();
    renderFilterControls();
    renderActiveChips();
    loadList();
    loadMap();
  }

  function resetFilters() {
    var q = state.filters.q;
    state.filters = cloneFilters(DEFAULT_FILTERS);
    state.filters.q = q;
    state.draftFilters = cloneFilters(state.filters);
    state.page = 1;
    closePicker();
    if (state.filterOpen) closeFilterSheet();
    syncUrl();
    renderFilterControls();
    renderActiveChips();
    loadList();
    loadMap();
  }

  function applyMapCitySelection(province, city) {
    state.filters.province = province || '';
    state.filters.city = city || '';
    state.page = 1;
    state.draftFilters = cloneFilters(state.filters);
    syncUrl();
    renderFilterControls();
    renderActiveChips();
    loadList();
    loadMap();
  }

  function machineLabel(key) {
    var found = (state.meta && state.meta.machines || []).filter(function (item) { return item.key === key; })[0];
    return found ? found.label : key;
  }

  function updateHeader() {
    var meta = state.meta;
    if (!meta) return;
    var sub = document.getElementById('arcadesSub');
    if (sub) {
      sub.textContent = '中国 ' + fmtNumber(meta.counts.stores) + ' 家机厅 · 舞萌 ' +
        fmtNumber(meta.counts.maimai) + ' 家（地图可叠加 ' + fmtNumber(meta.counts.maimai_gcj02) +
        ' 家） · 数据快照 ' + fmtDate(meta.snapshot_at);
    }
    var attr = document.getElementById('arcadeAttribution');
    if (attr) {
      attr.innerHTML = '<p><strong>数据与许可：</strong>Arcadegent 合并机厅数据集（中国子集，MPL-2.0，快照 ' +
        esc(fmtDate(meta.snapshot_at)) + '）· 原始来源：' +
        '<a href="https://map.bemanicn.com" target="_blank" rel="noopener">BEMANICN 全国音游地图</a>、' +
        '<a href="https://nearcade.cn" target="_blank" rel="noopener">nearcade</a>、' +
        '<a href="https://zenius-i-vanisher.com/v5.2/arcades.php" target="_blank" rel="noopener">Zenius -I- vanisher.com</a>。' +
        ' 数据页：<a href="' + esc(meta.data.manifest) + '" target="_blank" rel="noopener">manifest</a> · ' +
        '<a href="' + esc(meta.data.license_file) + '" target="_blank" rel="noopener">MPL-2.0 LICENSE</a> · ' +
        '<a href="https://github.com/Vorest3679/Arcadegent" target="_blank" rel="noopener">Arcadegent</a>。' +
        ' 地图底图：高德地图 GCJ-02 栅格瓦片；机厅数据不做个人识别。状态源：' +
        '<a href="https://mai.chongxi.us" target="_blank" rel="noopener">isMaiDown by Chongxi</a>（30 秒缓存，失败显示暂不可用）。</p>';
    }
    renderFilterControls();
    renderActiveChips();
  }

  function loadList() {
    var seq = ++state.listSeq;
    var list = document.getElementById('arcadeList');
    var pager = document.getElementById('arcadePager');
    var count = document.getElementById('arcadeListCount');
    if (!list) return;
    list.innerHTML = '<div class="arcade-loading"><span class="spinner"></span>正在读取机厅…</div>';
    api(queryUrl('/api/arcades', { page: state.page, page_size: 40 })).then(function (data) {
      if (seq !== state.listSeq || !state.container || !document.body.contains(list)) return;
      state.pages = data.pages || 1;
      state.page = data.page || 1;
      if (count) count.textContent = '筛选后 ' + fmtNumber(data.total) + ' / 共 ' +
        fmtNumber(data.base_total !== undefined ? data.base_total : data.total) + ' 家';
      syncUrl();
      if (!data.items.length) {
        list.innerHTML = '<div class="arcade-empty"><strong>没有匹配的机厅</strong><p>换个城市/减少条件，或清空搜索。</p></div>';
        pager.innerHTML = '';
        return;
      }
      list.innerHTML = data.items.map(arcadeRowHtml).join('');
      pager.innerHTML = '<button type="button" class="ghost-btn compact" data-arcade-page="prev"' +
        (state.page <= 1 ? ' disabled' : '') + '>上一页</button>' +
        '<span class="pager-info">' + esc(state.page) + ' / ' + esc(state.pages) + '</span>' +
        '<button type="button" class="ghost-btn compact" data-arcade-page="next"' +
        (state.page >= state.pages ? ' disabled' : '') + '>下一页</button>';
    }).catch(function (err) {
      if (seq !== state.listSeq) return;
      if (list) list.innerHTML = '<div class="arcade-empty"><strong>机厅列表暂不可用</strong><p>' + esc(err.message || '请稍后重试') + '</p></div>';
      if (pager) pager.innerHTML = '';
    });
  }

  function arcadeRowHtml(item) {
    var tags = [];
    if (item.maimai) tags.push('<span class="mini-tag hot">舞萌</span>');
    if (item.open_label) {
      tags.push('<span class="mini-tag arcade-open-tag ' + esc(item.open_status || 'unknown') +
        '" title="按数据营业时间估算，非实时">' + esc(item.open_label) + '</span>');
    }
    (item.machine_groups || []).slice(0, 3).forEach(function (name) {
      if (name !== 'maimai') tags.push('<span class="mini-tag">' + esc(name.replace(/^exact:/, '')) + '</span>');
    });
    var quantity = '';
    if (item.maimai) {
      quantity = item.maimai_quantity_known
        ? '<b>' + fmtNumber(item.maimai_quantity) + '</b><small>舞萌机台</small>'
        : '<b>?</b><small>舞萌未知</small>';
    } else {
      quantity = '<b>—</b><small>无舞萌</small>';
    }
    return '<div class="arcade-row" role="button" tabindex="0" data-arcade-id="' + esc(item.id) + '">' +
      '<span class="arcade-row-main"><strong>' + esc(item.name) + '</strong>' +
        '<span class="arcade-row-sub">' + esc(item.province || '') + ' · ' + esc(item.city || '') +
          (item.county ? ' · ' + esc(item.county) : '') + '</span>' +
        '<span class="arcade-row-address">' + esc(item.address || '地址未收录') + '</span>' +
        '<span class="arcade-row-tags">' + tags.join('') + '</span>' +
      '</span>' +
      '<span class="arcade-row-side">' + quantity +
        '<small>机种 ' + fmtNumber(item.arcade_count) + '</small>' +
        (item.map_eligible ? '<small class="map-yes">可地图</small>' : '<small class="map-no">仅列表</small>') +
        (item.maimai ? '<button type="button" class="ghost-btn compact arcade-row-queue" data-arcade-queue="' + esc(item.id) + '">排卡</button>' : '') +
      '</span></div>';
  }

  function loadMap() {
    var seq = ++state.mapSeq;
    api(queryUrl('/api/arcades/map')).then(function (data) {
      if (seq !== state.mapSeq || !state.container) return;
      if (!state.map) return;
      renderMap(data);
    }).catch(function (err) {
      if (seq !== state.mapSeq) return;
      var note = document.getElementById('arcadeMapNote');
      if (note) note.textContent = '地图数据暂不可用：' + (err.message || '请稍后重试');
    });
  }

  function initMap() {
    var el = document.getElementById('arcadeMap');
    if (!el) return;
    if (!root.L || typeof root.L.map !== 'function') {
      el.innerHTML = '<div class="arcade-empty"><strong>地图模块未加载</strong><p>Leaflet 未加载；列表仍可使用。</p></div>';
      return;
    }
    state.map = root.L.map(el, {
      center: [35.2, 104.5], zoom: 4, minZoom: 3, maxZoom: 17,
      preferCanvas: true, worldCopyJump: false, attributionControl: true,
      zoomControl: true
    });
    root.L.tileLayer('https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=7&x={x}&y={y}&z={z}', {
      subdomains: '1234', maxZoom: 18, minZoom: 3,
      attribution: '&copy; <a href="https://www.amap.com/" target="_blank" rel="noopener">高德地图</a> · 机厅数据 Arcadegent / BEMANICN / nearcade (MPL-2.0)'
    }).addTo(state.map);
    state.map.on('popupopen', function () {});
    var full = document.getElementById('arcadeMapFull');
    if (full) {
      full.addEventListener('click', function () {
        var panel = document.getElementById('arcadeMapPanel');
        if (!panel) return;
        panel.classList.toggle('fullscreen');
        full.textContent = panel.classList.contains('fullscreen') ? '退出全屏' : '全屏地图';
        if (state.map) setTimeout(function () { state.map.invalidateSize(); }, 60);
      });
    }
  }

  function markerRadius(count) {
    return Math.max(4, Math.min(10, 3 + Math.log2(Math.max(1, Number(count) || 1)) * 1.25));
  }

  function clearMapLayers() {
    if (state.cityLayer) { state.map.removeLayer(state.cityLayer); state.cityLayer = null; }
    if (state.storeLayer) { state.map.removeLayer(state.storeLayer); state.storeLayer = null; }
    state.storeMarkers = {};
  }

  function renderMap(data) {
    if (!state.map) return;
    clearMapLayers();
    var note = document.getElementById('arcadeMapNote');
    var count = document.getElementById('arcadeMapCount');
    var rows = data.items || [];
    if (!state.filters.city) {
      state.cityLayer = root.L.layerGroup();
      rows.forEach(function (city) {
        if (!Number.isFinite(Number(city.latitude)) || !Number.isFinite(Number(city.longitude))) return;
        var marker = root.L.circleMarker([Number(city.latitude), Number(city.longitude)], {
          radius: markerRadius(city.count), weight: 1.5, color: '#c72b62',
          fillColor: city.maimai ? '#e13a78' : '#1e8a70', fillOpacity: 0.65
        });
        marker.bindTooltip(esc(city.city || city.province || '') + ' · ' + fmtNumber(city.count) + ' 家', { direction: 'top' });
        marker.on('click', function () {
          applyMapCitySelection(city.province || '', city.city || '');
        });
        marker.addTo(state.cityLayer);
      });
      state.cityLayer.addTo(state.map);
      if (count) count.textContent = rows.length + ' 个城市 · ' + fmtNumber(data.map_eligible) + ' 家可地图';
      if (note) note.textContent = data.note || '城市级聚合；点击城市查看门店。';
      if (rows.length) {
        var bounds = root.L.latLngBounds(rows.map(function (city) { return [Number(city.latitude), Number(city.longitude)]; }));
        state.map.fitBounds(bounds.pad(0.08), { maxZoom: 6, animate: false });
      } else {
        state.map.setView([35.2, 104.5], 4, { animate: false });
        if (note && data.map_filter !== 'list') {
          note.textContent = '当前筛选没有 GCJ-02 坐标；WGS-84/无坐标门店仍在列表。';
        }
      }
      return;
    }
    state.storeLayer = root.L.layerGroup();
    rows.forEach(function (store) {
      if (!Number.isFinite(Number(store.latitude)) || !Number.isFinite(Number(store.longitude))) return;
      var marker = root.L.circleMarker([Number(store.latitude), Number(store.longitude)], {
        radius: 5, weight: 1.2, color: '#ffffff', fillColor: '#e13a78', fillOpacity: 0.92
      });
      marker.bindTooltip(esc(store.name || ''), { direction: 'top' });
      marker.on('click', function () { openDetail(store.id); });
      marker.addTo(state.storeLayer);
      state.storeMarkers[String(store.id)] = marker;
    });
    state.storeLayer.addTo(state.map);
    if (count) count.textContent = '当前城市 ' + fmtNumber(data.map_eligible) + ' 家可地图';
    if (note) note.textContent = data.note || '只显示当前城市 GCJ-02 点位。';
    if (rows.length) {
      var bounds = root.L.latLngBounds(rows.map(function (store) { return [Number(store.latitude), Number(store.longitude)]; }));
      state.map.fitBounds(bounds.pad(0.14), { maxZoom: 14, animate: false });
    }
  }

  function hoursHtml(store) {
    var rows = store.opening_hours || [];
    if (!rows.length) return '<p class="muted">营业时间未收录。</p>';
    return '<div class="arcade-hours">' + rows.map(function (item) {
      return '<div><span>' + esc(DAY_NAMES[item.day] || item.day || '') + '</span><b>' +
        esc(item.open || '?') + '–' + esc(item.close || '?') + '</b></div>';
    }).join('') + '</div>';
  }

  function machinesHtml(store) {
    var rows = store.arcades || [];
    if (!rows.length) return '<p class="muted">机台列表未收录。</p>';
    return '<div class="arcade-machines">' + rows.map(function (item) {
      return '<div class="arcade-machine"><div><strong>' + esc(item.title_name || '未命名机台') + '</strong>' +
        '<span>' + esc(item.version || '版本未收录') + '</span></div>' +
        '<div class="arcade-machine-side"><b>' + esc(item.quantity === null || item.quantity === undefined ? '—' : item.quantity) + '</b><small>台</small>' +
        (item.coin ? '<small>' + esc(item.coin) + '</small>' : '') + '</div></div>';
    }).join('') + '</div>';
  }

  function sourceLinks(store) {
    var links = [];
    if (store.source === 'bemanicn') links.push('<a href="https://map.bemanicn.com" target="_blank" rel="noopener">BEMANICN 全国音游地图</a>');
    if (store.source === 'nearcade') links.push('<a href="https://nearcade.cn" target="_blank" rel="noopener">nearcade</a>');
    links.push('<a href="https://github.com/Vorest3679/Arcadegent" target="_blank" rel="noopener">Arcadegent</a>');
    return links.join(' · ');
  }

  // --------------------------------------------------------------- queue
  function queueStateText(entry) {
    if (!entry) return '—';
    if (entry.status === 'called') return '已叫号（15 分钟内有效）';
    if (entry.status === 'waiting') {
      return '等待中' + (entry.position ? ' · 第 ' + entry.position + ' 位' : '');
    }
    return entry.status || '—';
  }

  function queueMemberHtml(entry) {
    if (!entry) return '';
    return '<span class="queue-member"><b>' + esc(entry.display_name || '玩家') + '</b>' +
      '<small>标识 ' + esc(entry.display_ref || '—') + '</small></span>' +
      '<span class="queue-state">' + esc(queueStateText(entry)) + '</span>';
  }

  function queueMyHtml(entry) {
    return '<div class="queue-my-card">' +
      '<div class="queue-my-head"><strong>我的排队</strong>' +
        '<span class="queue-badge">' + esc(queueStateText(entry)) + '</span></div>' +
      '<p>' + esc(entry.queue_label || '全店队列') + (entry.expires_at ? ' · 截止 ' + esc(fmtClock(entry.expires_at)) : '') + '</p>' +
      '<p class="queue-note">同一门店同时只能有一个有效排队；换队列请先取消。</p>' +
      '<div class="queue-actions">' +
        '<button type="button" class="ghost-btn compact" data-queue-action="leave">取消排队</button>' +
        (entry.status === 'called' ? '<button type="button" class="ghost-btn compact queue-primary" data-queue-action="complete">完成</button>' : '') +
      '</div>' +
    '</div>';
  }

  function queueFormHtml(data) {
    var machines = Number(data.machine_count || 0);
    var machineOptions = '';
    for (var i = 1; i <= machines; i++) {
      machineOptions += '<option value="' + i + '">' + i + '号机</option>';
    }
    return '<div class="queue-form">' +
      '<div class="queue-form-grid">' +
        '<label class="field"><span class="field-label">队列</span><select id="queueScope">' +
          '<option value="store">全店队列</option>' +
          (machines ? '<option value="machine">指定机台</option>' : '') +
        '</select></label>' +
        '<label class="field queue-machine-field" id="queueMachineField"><span class="field-label">机台</span>' +
          '<select id="queueMachine">' + machineOptions + '</select></label>' +
        '<label class="field"><span class="field-label">1P/2P 偏好</span><select id="queuePref">' +
          '<option value="any">不限</option><option value="1P">1P</option><option value="2P">2P</option>' +
        '</select></label>' +
      '</div>' +
      '<div class="queue-form-actions"><button type="button" class="primary-btn queue-join-btn" data-queue-action="join">加入排队</button>' +
        '<span class="queue-note">全店队列先到先排；指定机台按机台号各自 FIFO。队首会立刻叫号，15 分钟内有效。</span></div>' +
      (machines ? '' : '<p class="queue-note">这家店未收录可确认的舞萌机台数量，只支持全店队列。</p>') +
    '</div>';
  }

  function queueBindPrompt() {
    return '<div class="queue-bind-prompt"><strong>未绑定</strong>' +
      '<p>排队、取消和完成需要先绑定玩家二维码。</p>' +
      '<a class="ghost-btn compact" href="#/b50">去 B50 绑定</a></div>';
  }

  function queueOverviewHtml(data) {
    var sq = data.store_queue || {};
    var html = '<div class="queue-overview">' +
      '<div class="queue-overview-head"><strong>当前队列</strong><span>' +
        fmtNumber(sq.count || 0) + ' 人 · 等待 ' + fmtNumber(sq.waiting_count || 0) + '</span></div>' +
      '<div class="queue-block"><div class="queue-block-head"><strong>全店队列</strong><span>' +
        fmtNumber(sq.count || 0) + ' 人</span></div>';
    if (sq.called) html += '<div class="queue-line"><span class="queue-tag called">叫号中</span>' + queueMemberHtml(sq.called) + '</div>';
    (sq.next || []).forEach(function (entry) {
      html += '<div class="queue-line"><span class="queue-tag">等待</span>' + queueMemberHtml(entry) + '</div>';
    });
    if (!sq.called && !(sq.next || []).length) html += '<p class="queue-note">全店队列当前无人排队。</p>';
    html += '</div>';
    if (Number(data.machine_count || 0) > 0) {
      html += '<div class="queue-block"><div class="queue-block-head"><strong>机台队列</strong><span>' +
        fmtNumber(data.machine_count) + ' 台舞萌</span></div><div class="queue-machine-grid">';
      (data.machine_queues || []).forEach(function (mq) {
        var called = mq.called;
        var first = (mq.next || [])[0];
        html += '<div class="queue-machine-card"><div class="queue-machine-head"><b>' +
          esc(mq.machine_no) + '号机</b><span>' + fmtNumber(mq.count || 0) + ' 人</span></div>' +
          (called ? '<div class="queue-line"><span class="queue-tag called">叫号</span>' + queueMemberHtml(called) + '</div>' :
            (first ? '<div class="queue-line"><span class="queue-tag">等待</span>' + queueMemberHtml(first) + '</div>' :
              '<p class="queue-note">暂无人排队</p>')) +
        '</div>';
      });
      html += '</div></div>';
    } else {
      html += '<p class="queue-note">这家店未收录机台数量，只支持全店队列。</p>';
    }
    html += '</div>';
    return html;
  }

  function renderQueuePanel(data, preserve) {
    var body = document.getElementById('arcadeQueueBody');
    if (!body) return;
    var oldScope = null, oldMachine = null, oldPref = null;
    if (preserve) {
      var s = document.getElementById('queueScope'); var m = document.getElementById('queueMachine'); var p = document.getElementById('queuePref');
      if (s) oldScope = s.value;
      if (m) oldMachine = m.value;
      if (p) oldPref = p.value;
    }
    var my = data.my || [];
    var html = '';
    if (my.length) {
      html += queueMyHtml(my[0]);
      html += '<p class="queue-note">已在这家店排队；先取消才能换全店/机台队列。</p>';
    } else if (!data.bound) {
      html += queueBindPrompt();
    } else {
      html += queueFormHtml(data);
    }
    html += queueOverviewHtml(data);
    html += '<p class="queue-foot-note">数据为玩家自助排队，不代表机厅官方；到店请以现场为准。' +
      ' QQ 群也可 @机器人 发 排队 / 我的排队 / 排队情况。</p>';
    html += '<div class="queue-message" id="arcadeQueueMessage" role="status"></div>';
    body.innerHTML = html;
    if (preserve) {
      var s2 = document.getElementById('queueScope'); var m2 = document.getElementById('queueMachine'); var p2 = document.getElementById('queuePref');
      if (s2 && oldScope !== null) s2.value = oldScope;
      if (m2 && oldMachine !== null) m2.value = oldMachine;
      if (p2 && oldPref !== null) p2.value = oldPref;
    }
    syncQueueMachineField();
  }

  function syncQueueMachineField() {
    var scope = document.getElementById('queueScope');
    var field = document.getElementById('queueMachineField');
    if (!scope || !field) return;
    var machine = scope.value === 'machine';
    field.hidden = !machine;
    if (machine) {
      var select = document.getElementById('queueMachine');
      if (select && !select.value) select.value = '1';
    }
  }

  function queueMessage(text, isError) {
    var el = document.getElementById('arcadeQueueMessage');
    if (!el) return;
    el.textContent = text || '';
    el.className = 'queue-message' + (isError ? ' is-error' : '');
  }

  function loadQueuePanel(storeId, silent) {
    var body = document.getElementById('arcadeQueueBody');
    if (!body) return Promise.resolve();
    if (!silent) body.innerHTML = '<div class="loading-inline"><span class="spinner"></span>正在读取排队…</div>';
    return api('/api/queue/store?arcade_id=' + encodeURIComponent(storeId)).then(function (data) {
      if (!document.getElementById('arcadeQueueBody')) return;
      renderQueuePanel(data, !!silent);
    }).catch(function (err) {
      if (silent) return;
      body.innerHTML = '<div class="arcade-empty"><strong>排卡暂不可用</strong><p>' +
        esc(err.message || '请稍后重试') + '</p></div>';
    });
  }

  function setupQueuePanel(store, focusQueue) {
    var panel = document.getElementById('arcadeQueuePanel');
    if (!panel) return;
    if (state.queueTimer) { clearInterval(state.queueTimer); state.queueTimer = null; }
    state.queueStoreId = store.id;
    panel.addEventListener('change', function (event) {
      if (event.target && event.target.id === 'queueScope') syncQueueMachineField();
    });
    panel.addEventListener('click', function (event) {
      var button = event.target.closest ? event.target.closest('[data-queue-action]') : null;
      if (!button) return;
      var action = button.getAttribute('data-queue-action');
      if (action === 'refresh') {
        loadQueuePanel(store.id, false);
        return;
      }
      if (action === 'join') {
        var scopeEl = document.getElementById('queueScope');
        var machineEl = document.getElementById('queueMachine');
        var prefEl = document.getElementById('queuePref');
        postApi('/api/queue/join', {
          arcade_id: store.id,
          scope: scopeEl ? scopeEl.value : 'store',
          machine_no: scopeEl && scopeEl.value === 'machine' && machineEl ? Number(machineEl.value) : null,
          preference: prefEl ? prefEl.value : 'any'
        }).then(function () {
          return loadQueuePanel(store.id, true);
        }).then(loadMyQueue).catch(function (err) {
          queueMessage(err.message || '加入排队失败', true);
        });
        return;
      }
      if (action === 'leave' || action === 'complete') {
        postApi('/api/queue/' + action, { arcade_id: store.id }).then(function () {
          return loadQueuePanel(store.id, true);
        }).then(loadMyQueue).catch(function (err) {
          queueMessage(err.message || '操作失败', true);
        });
      }
    });
    loadQueuePanel(store.id, false).then(function () {
      if (focusQueue && panel && document.body.contains(panel)) {
        panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });
    state.queueTimer = setInterval(function () {
      if (!document.body.contains(panel)) {
        clearInterval(state.queueTimer);
        state.queueTimer = null;
        return;
      }
      loadQueuePanel(store.id, true);
    }, 20000);
  }

  function loadMyQueue() {
    var el = document.getElementById('arcadeMyQueue');
    if (!el) return Promise.resolve();
    return api('/api/queue/my').then(function (data) {
      var entries = data.entries || [];
      if (!entries.length) {
        el.innerHTML = '<p class="queue-note">当前没有有效排队；在机厅列表点「排卡」或打开门店详情。</p>';
        return;
      }
      el.innerHTML = '<div class="queue-my-list">' + entries.map(function (entry) {
        return '<button type="button" class="queue-my-row" data-queue-open-store="' + esc(entry.arcade_id) + '">' +
          '<strong>' + esc(entry.arcade_name) + '</strong>' +
          '<span>' + esc(entry.queue_label || '全店队列') + ' · ' + esc(queueStateText(entry)) + '</span>' +
          '<small>点击打开门店排卡</small></button>';
      }).join('') + '</div>';
    }).catch(function (err) {
      if (err && err.status === 404) {
        el.innerHTML = '<p class="queue-note">未绑定：请先到 <a href="#/b50">B50 页</a>绑定二维码。</p>';
      } else {
        el.innerHTML = '<p class="queue-note">我的排队暂不可用。</p>';
      }
    });
  }

  function bindMyQueue() {
    var el = document.getElementById('arcadeMyQueue');
    if (!el) return;
    el.addEventListener('click', function (event) {
      var btn = event.target.closest ? event.target.closest('[data-queue-open-store]') : null;
      if (!btn) return;
      openDetail(btn.getAttribute('data-queue-open-store'), { queue: true });
    });
  }

  function closeDetail() {
    if (state.queueTimer) { clearInterval(state.queueTimer); state.queueTimer = null; }
    if (state.detailEl && state.detailEl.parentNode) state.detailEl.parentNode.removeChild(state.detailEl);
    state.detailEl = null;
    document.body.classList.remove('arcade-detail-open');
    if (state.keyHandler) {
      document.removeEventListener('keydown', state.keyHandler);
      state.keyHandler = null;
    }
  }

  function openDetail(id, options) {
    options = options || {};
    closeDetail();
    var overlay = document.createElement('div');
    overlay.className = 'arcade-detail-overlay';
    overlay.innerHTML = '<div class="arcade-detail" role="dialog" aria-modal="true" aria-label="机厅详情">' +
      '<div class="arcade-detail-head"><div><p class="eyebrow">ARCADE</p><h2>正在读取…</h2></div>' +
      '<button type="button" class="ghost-btn compact" data-arcade-detail-close>关闭</button></div>' +
      '<div class="arcade-detail-body"><div class="loading-inline"><span class="spinner"></span>正在读取机厅详情…</div></div></div>';
    document.body.appendChild(overlay);
    document.body.classList.add('arcade-detail-open');
    state.detailEl = overlay;
    state.keyHandler = function (event) { if (event.key === 'Escape') closeDetail(); };
    document.addEventListener('keydown', state.keyHandler);
    overlay.addEventListener('click', function (event) {
      if (event.target === overlay || (event.target.closest && event.target.closest('[data-arcade-detail-close]'))) closeDetail();
    });
    api('/api/arcades/' + encodeURIComponent(id)).then(function (data) {
      if (!data.store || !state.detailEl) return;
      var store = data.store;
      var head = overlay.querySelector('.arcade-detail-head');
      var body = overlay.querySelector('.arcade-detail-body');
      head.innerHTML = '<div><p class="eyebrow">ARCADE</p><h2>' + esc(store.name || '机厅详情') + '</h2>' +
        '<p class="arcade-detail-sub">' + esc(store.province || '') + ' · ' + esc(store.city || '') +
        (store.county ? ' · ' + esc(store.county) : '') +
        (store.open_label ? ' · ' + esc(store.open_status === 'unknown' ? '营业未知' : store.open_label + '（按营业时间估算）') : '') +
        '</p></div>' +
        '<button type="button" class="ghost-btn compact" data-arcade-detail-close>关闭</button>';
      var coordLink = '';
      if (store.map_eligible && store.coord_system === 'gcj02') {
        coordLink = '<a class="ghost-btn compact" target="_blank" rel="noopener" href="https://uri.amap.com/marker?position=' +
          encodeURIComponent(Number(store.longitude) + ',' + Number(store.latitude)) +
          '&name=' + encodeURIComponent(store.name || '机厅') + '&coordinate=gaode&callnative=0">在高德地图打开</a>';
      }
      body.innerHTML =
        '<div class="arcade-detail-address"><span class="field-label">地址</span><strong>' + esc(store.address || '未收录') + '</strong>' +
          '<p>' + (store.transport ? esc(store.transport) : '交通未收录') + '</p></div>' +
        '<div class="arcade-detail-actions">' + coordLink +
          '<span class="mini-tag">' + esc(store.coord_label || store.coord_system || '无坐标') + '</span></div>' +
        '<section class="arcade-queue-panel" id="arcadeQueuePanel">' +
          '<div class="arcade-queue-head"><div><p class="eyebrow">QUEUE</p><h3>排卡</h3></div>' +
            '<button type="button" class="ghost-btn compact" data-queue-action="refresh">刷新</button></div>' +
          '<p class="queue-note">数据为玩家自助排队，不代表机厅官方；到店请以现场为准。</p>' +
          '<div id="arcadeQueueBody"><div class="loading-inline"><span class="spinner"></span>正在读取排队…</div></div>' +
        '</section>' +
        (store.map_eligible ? '' : '<p class="arcade-map-note">该门店坐标不是 GCJ-02，未叠加到高德地图；列表和详情仍可查看。</p>') +
        '<div class="arcade-detail-grid">' +
          '<section><h3>营业时间</h3>' + hoursHtml(store) + '</section>' +
          '<section><h3>价格 / 来源</h3><p class="arcade-detail-price">' +
            (store.price !== null && store.price !== undefined && store.price !== '' ? esc(store.price) : '价格未收录') +
            '</p><p class="muted">来源：' + esc(store.source || '—') + ' · 更新 ' + esc(store.updated_at ? fmtDate(store.updated_at) : '—') + '</p>' +
            '<p class="muted">数据快照：' + esc(fmtDate(data.snapshot_at)) + ' · ' + esc(data.license || 'MPL-2.0') + '</p></section>' +
        '</div>' +
        '<section class="arcade-detail-machines"><h3>机台（' + fmtNumber((store.arcades || []).length) + ' 种）</h3>' + machinesHtml(store) + '</section>' +
        '<p class="arcade-detail-source">来源链接：' + sourceLinks(store) +
          ' · <a href="' + esc((state.meta && state.meta.data && state.meta.data.manifest) || '/api/arcades/manifest') + '" target="_blank" rel="noopener">数据 manifest</a>' +
          ' · <a href="' + esc((state.meta && state.meta.data && state.meta.data.license_file) || '/api/arcades/license') + '" target="_blank" rel="noopener">MPL-2.0</a></p>';
      overlay.querySelector('[data-arcade-detail-close]').addEventListener('click', closeDetail);
      setupQueuePanel(store, !!options.queue);
      if (store.map_eligible && state.storeMarkers[String(store.id)]) {
        state.map.panTo([Number(store.latitude), Number(store.longitude)], { animate: true, duration: 0.25 });
      }
    }).catch(function (err) {
      if (!state.detailEl) return;
      overlay.querySelector('.arcade-detail-body').innerHTML = '<div class="arcade-empty"><strong>详情暂不可用</strong><p>' + esc(err.message || '请稍后重试') + '</p></div>';
    });
  }

  function statusClass(verdict) {
    var v = String(verdict || '').toLowerCase();
    if (v === 'normal') return 'ok';
    if (v === 'recovering') return 'recovering';
    if (v === 'degraded') return 'warn';
    if (v === 'maintenance' || v === 'outage') return 'bad';
    return 'unknown';
  }

  function renderStatus(payload) {
    var body = document.getElementById('arcadeStatusBody');
    if (!body) return;
    stripUnsafe(payload);
    if (!payload || !payload.available) {
      body.innerHTML = '<div class="arcade-status-error"><strong>服务器状态暂不可用</strong>' +
        '<p>' + esc((payload && payload.error) || '未配置数据源或请求失败') + '</p>' +
        '<p class="muted">数据源：<a href="https://mai.chongxi.us" target="_blank" rel="noopener">isMaiDown by Chongxi</a>；状态暂不可用时不猜测服务器状态。</p></div>';
      return;
    }
    var data = payload.data || {};
    var services = (data.services || []).map(function (service) {
      return '<div class="arcade-status-row"><span><i class="status-dot ' + esc(statusClass(service.state)) + '"></i>' +
        esc(service.name || service.key || '服务') + '</span><span>' + esc(service.state_text || service.state || '—') + '</span>' +
        '<small>' + (service.latency !== null && service.latency !== undefined ? esc(service.latency) + ' ms' : '') +
        (service.duration_text ? ' · ' + esc(service.duration_text) : '') + '</small></div>';
    }).join('');
    var reports = data.reports || {};
    var broadcast = data.broadcast;
    if (broadcast && typeof broadcast === 'object') {
      broadcast = broadcast.text || broadcast.title || broadcast.message || '';
    }
    body.innerHTML =
      '<div class="arcade-status-main"><span class="status-pill ' + esc(statusClass(data.verdict)) + '">' +
        esc(data.verdict_text || data.verdict || '状态未知') + '</span>' +
        '<p>' + esc(data.summary || data.verdict_text || '') + '</p></div>' +
      '<div class="arcade-status-services">' + services + '</div>' +
      (broadcast ? '<p class="arcade-status-broadcast">公告：' + esc(broadcast) + '</p>' : '') +
      '<p class="arcade-status-meta">数据时间：' + esc(data.timestamp || '—') + ' · 获取：' + esc(payload.fetched_at || '—') +
        (payload.cached ? ' · 缓存 ' + esc(payload.age_seconds || 0) + 's' : '') +
        ' · 近 1 小时上报异常 ' + esc(reports.anomaly_count !== undefined ? reports.anomaly_count : '—') +
        ' / 正常 ' + esc(reports.normal_count !== undefined ? reports.normal_count : '—') +
        ' · 来源：<a href="' + esc((payload.source && payload.source.url) || 'https://mai.chongxi.us') + '" target="_blank" rel="noopener">isMaiDown by Chongxi</a></p>';
  }

  function stripUnsafe(payload) {
    if (payload && payload.source && payload.source.source_url) {
      payload.source.source_url = String(payload.source.source_url);
    }
    return payload;
  }

  function loadStatus() {
    var body = document.getElementById('arcadeStatusBody');
    if (!body) return;
    var seq = ++STATUS_SEQ;
    body.innerHTML = '<div class="loading-inline"><span class="spinner"></span>正在查询服务器状态…</div>';
    api('/api/arcades/status').then(function (payload) {
      if (seq !== STATUS_SEQ) return;
      renderStatus(payload);
    }).catch(function (err) {
      if (seq !== STATUS_SEQ) return;
      renderStatus({ available: false, error: err.message || '服务器状态暂不可用' });
    });
  }

  function calcApi() {
    return root.MaimaiArcadeTools || null;
  }

  function initTools() {
    var tools = calcApi();
    if (!tools) return;
    var ds = document.getElementById('calcDs');
    var ach = document.getElementById('calcAch');
    var target = document.getElementById('calcTarget');
    var out = document.getElementById('calcResult');
    if (!ds || !ach || !target || !out) return;
    function update() {
      var d = Number(ds.value);
      var a = Number(ach.value);
      var t = Number(target.value);
      var parts = [];
      if (Number.isFinite(d) && d > 0 && Number.isFinite(a)) {
        a = Math.max(0, Math.min(100.5, a));
        var rating = tools.singleRating(a, d);
        parts.push('<p class="calc-primary">当前单曲 Rating：<b>' + fmtNumber(rating) + '</b></p>');
        var keep = tools.minAchievementForRating(rating, d);
        var next = tools.minAchievementForRating(rating + 1, d);
        var tolerance = [];
        if (keep !== null) tolerance.push('维持 ' + rating + ' 最低 ' + keep.toFixed(4) + '%');
        if (next !== null) tolerance.push('升到 ' + (rating + 1) + ' 需 ' + next.toFixed(4) + '%');
        if (tolerance.length) parts.push('<p class="calc-note">' + tolerance.join('；') + '</p>');
      }
      if (Number.isFinite(t) && Number.isFinite(d) && d > 0) {
        var min = tools.minAchievementForRating(t, d);
        if (min === null) parts.push('<p class="calc-note">目标 ' + fmtNumber(t) + ' 在当前定数下超过 100.5% 上限（最大 ' + fmtNumber(tools.singleRating(100.5, d)) + '）。</p>');
        else parts.push('<p class="calc-note">目标 ' + fmtNumber(t) + ' 需要达成率 ≥ <b>' + min.toFixed(4) + '%</b></p>');
      }
      out.innerHTML = parts.join('') || '<p class="calc-note">输入定数和达成率后自动计算。</p>';
    }
    [ds, ach, target].forEach(function (input) { input.addEventListener('input', update); });
    update();
  }

  function bindFilters() {
    var search = document.getElementById('arcadeSearch');
    var toggle = document.getElementById('arcadeFilterToggle');
    var backdrop = document.getElementById('arcadeFilterBackdrop');
    var panel = document.getElementById('arcadeFilterPanel');
    var close = document.getElementById('arcadeFilterClose');
    var apply = document.getElementById('arcadeFilterApply');
    var reset = document.getElementById('arcadeFilterReset');
    var timer = null;

    if (search) {
      search.value = state.filters.q;
      search.addEventListener('input', function () {
        state.filters.q = search.value;
        state.draftFilters.q = search.value;
        state.page = 1;
        syncUrl();
        clearTimeout(timer);
        timer = setTimeout(function () { loadList(); loadMap(); }, 220);
      });
    }
    if (toggle) toggle.addEventListener('click', openFilterSheet);
    if (backdrop) backdrop.addEventListener('click', closeFilterSheet);
    if (close) close.addEventListener('click', closeFilterSheet);
    if (apply) apply.addEventListener('click', applyDraftFilters);
    if (reset) reset.addEventListener('click', resetFilters);
    if (panel) panel.addEventListener('click', function (event) {
      var pickerButton = event.target.closest ? event.target.closest('[data-arcade-picker]') : null;
      if (pickerButton) {
        openPicker(pickerButton.getAttribute('data-arcade-picker'));
        return;
      }
      var qty = event.target.closest ? event.target.closest('[data-arcade-qty]') : null;
      if (qty) {
        state.draftFilters.maimai_qty = qty.getAttribute('data-arcade-qty');
        renderFilterControls();
        return;
      }
      var mapButton = event.target.closest ? event.target.closest('[data-arcade-map]') : null;
      if (mapButton) {
        state.draftFilters.map_filter = mapButton.getAttribute('data-arcade-map');
        renderFilterControls();
        return;
      }
      var openButton = event.target.closest ? event.target.closest('[data-arcade-open]') : null;
      if (openButton) {
        state.draftFilters.open_filter = openButton.getAttribute('data-arcade-open');
        renderFilterControls();
        return;
      }
      var sortButton = event.target.closest ? event.target.closest('[data-arcade-sort]') : null;
      if (sortButton) {
        state.draftFilters.sort = sortButton.getAttribute('data-arcade-sort');
        renderFilterControls();
      }
    });
    var chips = document.getElementById('arcadeActiveChips');
    if (chips) chips.addEventListener('click', function (event) {
      var chip = event.target.closest ? event.target.closest('[data-filter-chip]') : null;
      if (chip) removeFilter(chip.getAttribute('data-filter-chip'));
    });
    var clear = document.getElementById('arcadeClearFilters');
    if (clear) clear.addEventListener('click', resetFilters);
    var pager = document.getElementById('arcadePager');
    if (pager) pager.addEventListener('click', function (event) {
      var btn = event.target.closest ? event.target.closest('[data-arcade-page]') : null;
      if (!btn || btn.disabled) return;
      state.page += btn.getAttribute('data-arcade-page') === 'next' ? 1 : -1;
      state.page = Math.max(1, state.page);
      syncUrl();
      loadList();
    });
    var list = document.getElementById('arcadeList');
    if (list) list.addEventListener('click', function (event) {
      var queueBtn = event.target.closest ? event.target.closest('[data-arcade-queue]') : null;
      if (queueBtn) {
        event.stopPropagation();
        openDetail(queueBtn.getAttribute('data-arcade-queue'), { queue: true });
        return;
      }
      var row = event.target.closest ? event.target.closest('[data-arcade-id]') : null;
      if (!row) return;
      var id = row.getAttribute('data-arcade-id');
      openDetail(id, {});
      var marker = state.storeMarkers[String(id)];
      if (marker && state.map) state.map.panTo(marker.getLatLng(), { animate: true, duration: 0.25 });
    });
    if (list) list.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      if (!event.target || event.target.getAttribute('role') !== 'button') return;
      if (event.target.closest && event.target.closest('[data-arcade-queue]')) return;
      event.preventDefault();
      var id = event.target.getAttribute('data-arcade-id');
      if (id) openDetail(id, {});
    });
    var refresh = document.getElementById('arcadeStatusRefresh');
    if (refresh) refresh.addEventListener('click', loadStatus);
  }

  function cleanup() {
    closePicker();
    if (state.filterOpen) closeFilterSheet();
    closeDetail();
    document.body.classList.remove('arcade-filter-open', 'arcade-detail-open');
  }

  function render(container, options) {
    closePicker();
    if (state.filterOpen) closeFilterSheet();
    closeDetail();
    resetMap();
    state.container = container;
    state.options = options || {};
    var parsed = filtersFromQuery(state.options.query || '');
    state.meta = null;
    state.page = parsed.page;
    state.pages = 1;
    state.filters = parsed.filters;
    state.draftFilters = cloneFilters(state.filters);
    state.filterOpen = false;
    state.pickerReturnFocus = null;
    state.storeMarkers = {};
    document.body.classList.remove('arcade-filter-open');
    if (state.options.setTitle) state.options.setTitle('机厅 / 工具');
    container.innerHTML = pageShell();
    initMap();
    bindFilters();
    initTools();
    bindMyQueue();
    loadMyQueue();
    loadStatus();
    api('/api/arcades/meta').then(function (meta) {
      if (!document.body.contains(container)) return;
      state.meta = meta;
      updateHeader();
      loadList();
      loadMap();
    }).catch(function (err) {
      if (!document.body.contains(container)) return;
      var list = document.getElementById('arcadeList');
      var sub = document.getElementById('arcadesSub');
      if (sub) sub.textContent = '机厅数据暂不可用：' + (err.message || '请稍后重试');
      if (list) list.innerHTML = '<div class="arcade-empty"><strong>机厅数据暂不可用</strong><p>' + esc(err.message || '请确认本地 api_server.py 正在运行') + '</p></div>';
    });
  }

  root.MaimaiArcades = { render: render, cleanup: cleanup };
})(typeof window !== 'undefined' ? window : this);
