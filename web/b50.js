/* 舞萌链路 - B50 helpers shared by the browser UI and Node tests.
 *
 * Matches an API score (title + level_index + level_value) to a chart from
 * charts.json.  Titles are compared after NFKC normalisation, case folding
 * and removal of the trailing [DX]/[SD] marker; difficulty names are compared
 * without punctuation (ReMASTER == Re:MASTER).
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.MaimaiB50 = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var DIFFICULTY_NAMES = {
    BASIC: 'Basic',
    ADVANCED: 'Advanced',
    EXPERT: 'Expert',
    MASTER: 'Master',
    REMASTER: 'Re:MASTER'
  };

  function normalizeTitle(value) {
    var text = String(value === null || value === undefined ? '' : value);
    if (typeof text.normalize === 'function') text = text.normalize('NFKC');
    text = text.replace(/\s*\[(?:dx|sd)\]\s*$/i, '');
    text = text.replace(/\s+/g, ' ').trim().toLowerCase();
    return text;
  }

  function normalizeDifficulty(value) {
    return String(value === null || value === undefined ? '' : value)
      .toUpperCase()
      .replace(/[^A-Z]/g, '');
  }

  function difficultyName(levelIndex) {
    var key = normalizeDifficulty(levelIndex);
    if (DIFFICULTY_NAMES[key]) return DIFFICULTY_NAMES[key];
    return levelIndex === null || levelIndex === undefined || levelIndex === ''
      ? '—'
      : String(levelIndex);
  }

  function levelKey(value) {
    var number = Number(value);
    if (!Number.isFinite(number)) return '';
    return number.toFixed(2);
  }

  function createMatcher(charts) {
    var index = new Map();
    (charts || []).forEach(function (chart) {
      if (!chart || chart.level_num === null || chart.level_num === undefined) return;
      var key = normalizeTitle(chart.title) + '\u0000' +
        normalizeDifficulty(chart.difficulty_name) + '\u0000' +
        levelKey(chart.level_num);
      var bucket = index.get(key);
      if (!bucket) {
        bucket = [];
        index.set(key, bucket);
      }
      bucket.push(chart);
    });

    return function find(score) {
      if (!score) return null;
      var level = Number(score.level_value);
      if (!Number.isFinite(level)) return null;
      var key = normalizeTitle(score.title) + '\u0000' +
        normalizeDifficulty(score.level_index) + '\u0000' +
        levelKey(level);
      var hits = index.get(key);
      if (!hits || !hits.length) return null;

      // If both [DX] and [SD] charts share a title, use the score's type.
      var type = String(score.type === null || score.type === undefined ? '' : score.type)
        .toUpperCase();
      var suffix = type === 'DX' ? '[dx]' : (type === 'STANDARD' ? '[sd]' : '');
      if (suffix) {
        var typed = hits.filter(function (chart) {
          var title = String(chart.title).toLowerCase();
          return title.length >= suffix.length &&
            title.slice(title.length - suffix.length) === suffix;
        });
        if (typed.length) hits = typed;
      }

      var sorted = hits.slice().sort(function (a, b) {
        return (a.index || 0) - (b.index || 0);
      });
      return sorted[0] || null;
    };
  }

  return {
    normalizeTitle: normalizeTitle,
    normalizeDifficulty: normalizeDifficulty,
    difficultyName: difficultyName,
    levelKey: levelKey,
    createMatcher: createMatcher
  };
});
