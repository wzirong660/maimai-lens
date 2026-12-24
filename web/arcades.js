/* 机厅 / 工具：Arcadegent 中国机厅地图 + 服务器状态 + 工具占位. */
(function (root) {
  'use strict';

  var state = {
    container: null,
    options: null,
    meta: null,
    map: null,
    cityLayer: null,
    storeLayer: null,
    storeMarkers: {},
    filters: { q: '', province: '', city: '', machine: 'maimai' },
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

  function queryUrl(path, extra) {
    var params = new URLSearchParams();
    if (state.filters.q) params.set('q', state.filters.q);
    if (state.filters.province) params.set('province', state.filters.province);
    if (state.filters.city) params.set('city', state.filters.city);
    params.set('machine', state.filters.machine || 'all');
    Object.keys(extra || {}).forEach(function (key) { params.set(key, extra[key]); });
    return path + '?' + params.toString();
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
          '<div class="arcade-filter-grid">' +
            '<label class="field arcade-search-field"><span class="field-label">店名 / 地址 / 拼音</span>' +
              '<input id="arcadeSearch" type="search" inputmode="search" autocomplete="off" placeholder="例如 广州、南京西路、烈火">' +
            '</label>' +
            '<label class="field"><span class="field-label">省 / 地区</span><select id="arcadeProvince"><option value="">全部</option></select></label>' +
            '<label class="field"><span class="field-label">城市</span><select id="arcadeCity"><option value="">全部</option></select></label>' +
            '<label class="field"><span class="field-label">机台类型</span><select id="arcadeMachine"><option value="maimai">舞萌 DX</option></select></label>' +
            '<button type="button" class="ghost-btn compact arcade-reset" id="arcadeReset">重置筛选</button>' +
          '</div>' +
          '<p class="form-hint" id="arcadeFilterHint">默认只看舞萌 DX；地图只叠加 GCJ-02（中国大陆/港澳）门店，WGS-84/无坐标门店仍可在列表和详情查看。</p>' +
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

  function fillFilters() {
    var meta = state.meta;
    var provinceSel = document.getElementById('arcadeProvince');
    var citySel = document.getElementById('arcadeCity');
    var machineSel = document.getElementById('arcadeMachine');
    if (!meta) return;
    provinceSel.innerHTML = '<option value="">全部</option>' + (meta.provinces || []).map(function (item) {
      return '<option value="' + esc(item.name) + '">' + esc(item.name) + '（' + fmtNumber(item.count) + '）</option>';
    }).join('');
    provinceSel.value = state.filters.province;
    var cities = (meta.cities || []).filter(function (item) {
      return !state.filters.province || item.province === state.filters.province;
    });
    citySel.innerHTML = '<option value="">全部</option>' + cities.map(function (item) {
      return '<option value="' + esc(item.name) + '">' + esc(item.name) + '（' + fmtNumber(item.count) + '）</option>';
    }).join('');
    citySel.value = state.filters.city;
    var machines = (meta.machines || []).slice();
    machines.sort(function (a, b) {
      if (a.key === 'maimai') return -1;
      if (b.key === 'maimai') return 1;
      return 0;
    });
    machineSel.innerHTML = '<option value="all">全部机种</option>' + machines.map(function (item) {
      return '<option value="' + esc(item.key) + '">' + esc(item.label) + '（' + fmtNumber(item.count) + '）</option>';
    }).join('');
    machineSel.value = state.filters.machine;
    var hint = document.getElementById('arcadeFilterHint');
    if (hint) {
      hint.textContent = '默认只看舞萌 DX；地图只叠加 GCJ-02（中国大陆/港澳）门店，WGS-84/无坐标门店仍可在列表和详情查看。当前筛选：' +
        (state.filters.machine === 'all' ? '全部机种' : (machineLabel(state.filters.machine) || state.filters.machine));
    }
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
    fillFilters();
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
      if (count) count.textContent = '共 ' + fmtNumber(data.total) + ' 家 · 地图可叠加 ' + fmtNumber(data.counts.map_eligible) + ' 家';
      if (!data.items.length) {
        list.innerHTML = '<div class="arcade-empty"><strong>没有匹配的机厅</strong><p>可以换一个城市、机种，或清空搜索。</p></div>';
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
    (item.machine_groups || []).slice(0, 3).forEach(function (name) {
      if (name !== 'maimai') tags.push('<span class="mini-tag">' + esc(name.replace(/^exact:/, '')) + '</span>');
    });
    return '<div class="arcade-row" role="button" tabindex="0" data-arcade-id="' + esc(item.id) + '">' +
      '<span class="arcade-row-main"><strong>' + esc(item.name) + '</strong>' +
        '<span class="arcade-row-sub">' + esc(item.province || '') + ' · ' + esc(item.city || '') +
          (item.county ? ' · ' + esc(item.county) : '') + '</span>' +
        '<span class="arcade-row-address">' + esc(item.address || '地址未收录') + '</span>' +
        '<span class="arcade-row-tags">' + tags.join('') + '</span>' +
      '</span>' +
      '<span class="arcade-row-side"><b>' + fmtNumber(item.arcade_count) + '</b><small>机台数</small>' +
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
          state.filters.province = city.province || '';
          state.filters.city = city.city || '';
          state.page = 1;
          fillFilters();
          loadList();
          loadMap();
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
        if (note) note.textContent = '当前筛选没有 GCJ-02 坐标；WGS-84/无坐标门店仍在列表。';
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
        (store.county ? ' · ' + esc(store.county) : '') + '</p></div>' +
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
    var province = document.getElementById('arcadeProvince');
    var city = document.getElementById('arcadeCity');
    var machine = document.getElementById('arcadeMachine');
    var reset = document.getElementById('arcadeReset');
    var timer = null;
    function reload(resetPage) {
      if (resetPage !== false) state.page = 1;
      fillFilters();
      loadList();
      loadMap();
    }
    if (search) {
      search.value = state.filters.q;
      search.addEventListener('input', function () {
        state.filters.q = search.value.trim();
        clearTimeout(timer);
        timer = setTimeout(function () { reload(); }, 220);
      });
    }
    if (province) province.addEventListener('change', function () {
      state.filters.province = province.value;
      state.filters.city = '';
      state.page = 1;
      fillFilters();
      loadList();
      loadMap();
    });
    if (city) city.addEventListener('change', function () {
      state.filters.city = city.value;
      state.page = 1;
      loadList();
      loadMap();
    });
    if (machine) machine.addEventListener('change', function () {
      state.filters.machine = machine.value;
      state.page = 1;
      fillFilters();
      loadList();
      loadMap();
    });
    if (reset) reset.addEventListener('click', function () {
      state.filters = { q: '', province: '', city: '', machine: 'maimai' };
      state.page = 1;
      if (search) search.value = '';
      fillFilters();
      loadList();
      loadMap();
    });
    var pager = document.getElementById('arcadePager');
    if (pager) pager.addEventListener('click', function (event) {
      var btn = event.target.closest ? event.target.closest('[data-arcade-page]') : null;
      if (!btn || btn.disabled) return;
      state.page += btn.getAttribute('data-arcade-page') === 'next' ? 1 : -1;
      state.page = Math.max(1, state.page);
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

  function render(container, options) {
    closeDetail();
    resetMap();
    state.container = container;
    state.options = options || {};
    state.meta = null;
    state.page = 1;
    state.pages = 1;
    state.filters = { q: '', province: '', city: '', machine: 'maimai' };
    state.storeMarkers = {};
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

  root.MaimaiArcades = { render: render };
})(typeof window !== 'undefined' ? window : this);
