/* 单曲 Rating 计算器；公式与 maimai_lens/player.py 一致。 */
(function (root) {
  'use strict';
  var RATE_TABLE = [
    [0, 0], [10, 1.6], [20, 3.2], [30, 4.8], [40, 6.4], [50, 8.0], [60, 9.6],
    [70, 11.2], [75, 12.0], [80, 13.6], [90, 15.2], [94, 16.8], [97, 20.0],
    [98, 20.3], [99, 20.8], [99.5, 21.1], [100, 21.6], [100.5, 22.4]
  ];
  var RATE_NAMES = ['D', 'C', 'B', 'BB', 'BBB', 'A', 'AA', 'AAA', 'S', 'S+', 'SS', 'SS+', 'SSS', 'SSS+'];
  var RATE_LABELS = [
    [0, 'D'], [10, 'C'], [20, 'B'], [30, 'BB'], [40, 'BBB'], [50, 'A'], [60, 'AA'],
    [70, 'AAA'], [75, 'S'], [80, 'S+'], [90, 'SS'], [94, 'SS+'], [97, 'SSS'], [100.5, 'SSS+']
  ];

  function coefficient(achievement) {
    var value = Number(achievement);
    if (!Number.isFinite(value)) return 0;
    var coefficient = 0;
    for (var i = 0; i < RATE_TABLE.length; i++) {
      if (value >= RATE_TABLE[i][0]) coefficient = RATE_TABLE[i][1];
      else break;
    }
    return coefficient;
  }

  function singleRating(achievement, ds) {
    var value = Number(achievement);
    var level = Number(ds);
    if (!Number.isFinite(value) || !Number.isFinite(level) || level <= 0) return 0;
    value = Math.max(0, Math.min(100.5, value));
    return Math.floor(coefficient(value) * level * Math.min(100.5, value) / 100 + 1e-9);
  }

  function rankLabel(achievement) {
    var value = Number(achievement);
    var label = 'D';
    for (var i = 0; i < RATE_LABELS.length; i++) {
      if (value >= RATE_LABELS[i][0]) label = RATE_LABELS[i][1];
    }
    return label;
  }

  function minAchievementForRating(target, ds) {
    var desired = Number(target);
    var level = Number(ds);
    if (!Number.isFinite(desired) || !Number.isFinite(level) || level <= 0) return null;
    if (desired <= 0) return 0;
    if (singleRating(100.5, level) < desired) return null;
    var low = 0;
    var high = 100.5;
    for (var i = 0; i < 40; i++) {
      var mid = (low + high) / 2;
      if (singleRating(mid, level) >= desired) high = mid;
      else low = mid;
    }
    return Math.ceil(high * 10000) / 10000;
  }

  var api = {
    coefficient: coefficient,
    singleRating: singleRating,
    rankLabel: rankLabel,
    minAchievementForRating: minAchievementForRating
  };
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.MaimaiArcadeTools = api;
})(typeof window !== 'undefined' ? window : this);
