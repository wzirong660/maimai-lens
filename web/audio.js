/* LXNS public audio preview mapping. No audio is fetched or stored here. */
(function (root) {
  'use strict';

  var CDN_BASE = 'https://assets2.lxns.net/maimai/music/';
  var ATTRIBUTION = 'LXNS 落雪咖啡屋公开音源';

  function positiveInt(value) {
    if (value === null || value === undefined || value === '') return null;
    var number = Number(value);
    if (!isFinite(number) || number <= 0) return null;
    return Math.floor(number);
  }

  function cueIdForChart(chart) {
    if (!chart) return null;
    // Missing-feature/catalog-only records must stay unavailable, even when
    // their numeric song id would produce a cueId.
    if (chart.missing_features || chart.features_missing) return null;
    var explicit = positiveInt(chart.cue_id);
    if (explicit === null) explicit = positiveInt(chart.cueId);
    if (explicit !== null) return explicit;
    var songId = positiveInt(chart.song_id);
    if (songId === null) return null;
    var cue = songId % 10000;
    return cue > 0 ? cue : null;
  }

  function sourceForChart(chart) {
    var cueId = cueIdForChart(chart);
    if (cueId === null) return null;
    var url = CDN_BASE + cueId + '.mp3';
    return { cueId: cueId, url: url, externalUrl: url, attribution: ATTRIBUTION };
  }

  var api = {
    CDN_BASE: CDN_BASE,
    ATTRIBUTION: ATTRIBUTION,
    cueIdForChart: cueIdForChart,
    sourceForChart: sourceForChart
  };
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.MaimaiAudio = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
