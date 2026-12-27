/* 舞萌链路 - training-path engine.
 *
 * A dependency-free port of analysis/path.py's find_path()/best_path().
 * It works both as a classic browser script (window.MaimaiPath) and as a
 * CommonJS module for the Node comparison test.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.MaimaiPath = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var NEG = -Infinity;

  function clamp(value, low, high) {
    return Math.min(high, Math.max(low, value));
  }

  // Python's round() is round-half-to-even.  Level bins are int(round(level*4)).
  function pyRound(value) {
    var floor = Math.floor(value);
    var diff = value - floor;
    if (diff > 0.5) return floor + 1;
    if (diff < 0.5) return floor;
    return floor % 2 === 0 ? floor : floor + 1;
  }

  function popcount32(value) {
    var x = value >>> 0;
    x = x - ((x >>> 1) & 0x55555555);
    x = (x & 0x33333333) + ((x >>> 2) & 0x33333333);
    return (((x + (x >>> 4)) & 0x0f0f0f0f) * 0x01010101) >>> 24;
  }

  function compareChartId(a, b) {
    if (a.chart_id < b.chart_id) return -1;
    if (a.chart_id > b.chart_id) return 1;
    return 0;
  }

  function compareLevelChartId(a, b) {
    if (a.level_num < b.level_num) return -1;
    if (a.level_num > b.level_num) return 1;
    return compareChartId(a, b);
  }

  function createEngine(taxonomy) {
    if (!taxonomy || !taxonomy.vectorNames || !taxonomy.fineTags) {
      throw new Error('缺少 taxonomy 数据');
    }
    var tagNames = taxonomy.fineTags.slice();
    var tagIndex = new Map();
    tagNames.forEach(function (name, i) { tagIndex.set(name, i); });

    var algorithm = Object.assign(
      {
        simCosWeight: 0.85,
        simJaccardWeight: 0.15,
        topTags: 10,
        commonTagThreshold: 0.30,
        reportCommonTagThreshold: 0.25,
        missingTagThreshold: 0.15,
        minLevelGap: 0.45,
        maxLevelGap: 1.10,
        suppressTags: ['持续时间'],
        tierLabels: [
          '同粗类或共享≥3个目标Top10细标签',
          '共享≥2个目标Top10细标签',
          '共享≥1个目标Top10细标签',
          '仅按相似度（放宽主配置约束）'
        ]
      },
      taxonomy.algorithm || {}
    );
    var suppressed = new Set(algorithm.suppressTags || []);
    var weights = taxonomy.vectorNames.map(function (name) {
      return suppressed.has(name) ? 0 : (taxonomy.vectorWeights[name] || 0);
    });

    function decodeCharts(rows) {
      return rows.map(function (row, index) {
        var fine = new Float64Array(tagNames.length);
        var rawFine = row.fine_tags || {};
        Object.keys(rawFine).forEach(function (name) {
          var ti = tagIndex.get(name);
          if (ti !== undefined) fine[ti] = rawFine[name];
        });

        var maskLo = 0;
        var maskHi = 0;
        (row.active_tags || []).forEach(function (name) {
          var ti = tagIndex.get(name);
          if (ti === undefined) return;
          if (ti < 32) maskLo |= (1 << ti);
          else maskHi |= (1 << (ti - 32));
        });

        var rawVector = row.vector || [];
        var vec = new Float64Array(rawVector.length);
        var normSq = 0;
        for (var i = 0; i < rawVector.length; i++) {
          var x = +rawVector[i] || 0;
          vec[i] = x;
          normSq += weights[i] * x * x;
        }

        return {
          index: index,
          chart_id: row.chart_id,
          song_id: row.song_id,
          cue_id: row.cue_id,
          title: row.title,
          regions: Array.isArray(row.regions) ? row.regions.slice() : [],
          difficulty_name: row.difficulty_name,
          difficulty: row.difficulty,
          level: row.level,
          level_num: row.level_num,
          coarse_class: row.coarse_class,
          vector: vec,
          normSq: normSq,
          fineTags: fine,
          activeMaskLo: maskLo,
          activeMaskHi: maskHi,
          topFineIdx: (row.top_fine_tags || []).map(function (name) {
            return tagIndex.get(name);
          }),
          notes_per_sec: row.notes_per_sec,
          peak_density_2s: row.peak_density_2s,
          bpm_max: row.bpm_max,
          bpm_changes: row.bpm_changes,
          duration: row.duration,
          total_notes: row.total_notes,
          tap: row.tap,
          hold: row.hold,
          slide: row.slide,
          touch: row.touch,
          break: row.break
        };
      });
    }

    function weightedCosine(a, b) {
      if (!(a.normSq > 0) || !(b.normSq > 0)) return 0;
      var num = 0;
      var av = a.vector;
      var bv = b.vector;
      for (var i = 0; i < weights.length; i++) {
        num += weights[i] * av[i] * bv[i];
      }
      return num / Math.sqrt(a.normSq * b.normSq);
    }

    function jaccard(a, b) {
      var inter = popcount32(a.activeMaskLo & b.activeMaskLo) +
        popcount32(a.activeMaskHi & b.activeMaskHi);
      var union = popcount32(a.activeMaskLo | b.activeMaskLo) +
        popcount32(a.activeMaskHi | b.activeMaskHi);
      if (union === 0) return 1.0;
      return inter / union;
    }

    function similarity(a, b) {
      return algorithm.simCosWeight * weightedCosine(a, b) +
        algorithm.simJaccardWeight * jaccard(a, b);
    }

    function preferredGapPenalty(gap) {
      if (gap < 0.5) return 0.5 * (0.5 - gap);
      if (gap > 1.0) return 0.5 * (gap - 1.0);
      return 0.0;
    }

    // Exact port of path.py::_intensity_penalty.  The BPM-change bonus uses the
    // final target, not the neighbour, just like the reference.
    function intensityPenalty(prev, cur, target) {
      var pen = 0.0;
      var aNps = Math.max(0.1, prev.notes_per_sec || 0.0);
      var bNps = cur.notes_per_sec || 0.0;
      if (bNps < aNps * 0.92) {
        pen += 0.32 * Math.min(1.0, (aNps * 0.92 - bNps) / aNps);
      }
      var aPk = Math.max(1, prev.peak_density_2s || 0);
      var bPk = cur.peak_density_2s || 0;
      if (bPk < aPk) {
        pen += 0.30 * (aPk - bPk) / aPk;
      }
      var aBpm = Math.max(10.0, prev.bpm_max || 10.0);
      var bBpm = cur.bpm_max || 0.0;
      if (bBpm < aBpm * 0.90) {
        pen += 0.45 * Math.min(1.0, (aBpm * 0.90 - bBpm) / aBpm);
      }
      if (bNps > aNps * 1.35) {
        pen += 0.15;
      }
      if ((target.bpm_changes || 0) >= 2 && (cur.bpm_changes || 0) > 0) {
        pen -= 0.12;
      }
      return pen;
    }

    function diversify(pool, target, perBin) {
      perBin = perBin || 12;
      var bins = new Map();
      for (var i = 0; i < pool.length; i++) {
        var r = pool[i];
        var binKey = pyRound(r.level_num * 4);
        var items = bins.get(binKey);
        if (!items) {
          items = [];
          bins.set(binKey, items);
        }
        items.push(r);
      }
      var out = [];
      bins.forEach(function (items) {
        items.sort(function (a, b) {
          if (b._sim !== a._sim) return b._sim - a._sim;
          return compareChartId(a, b);
        });
        for (var i = 0; i < items.length && i < perBin; i++) out.push(items[i]);
      });

      // Python checks membership with dict equality; the duplicate chart rows
      // in features.jsonl are identical after the path field is dropped, so
      // comparing chart_id reproduces that for this corpus.
      var seenIds = new Set();
      for (var k = 0; k < out.length; k++) seenIds.add(out[k].chart_id);
      for (var j = 0; j < pool.length; j++) {
        var cand = pool[j];
        if (String(cand.song_id) === String(target.song_id) && !seenIds.has(cand.chart_id)) {
          out.push(cand);
          seenIds.add(cand.chart_id);
        }
      }
      out.sort(compareLevelChartId);
      return out;
    }

    function lowerBoundLevels(levels, value) {
      var lo = 0;
      var hi = levels.length;
      while (lo < hi) {
        var mid = (lo + hi) >> 1;
        if (levels[mid] < value) lo = mid + 1;
        else hi = mid;
      }
      return lo;
    }

    function dynamicPath(target, pool, steps, minGap, maxGap) {
      var k = steps - 1;
      if (k <= 0) return { path: [target], score: 1.0 };
      var nodes = minGap <= 0
        ? pool.slice().sort(function (a, b) {
            if (a.level_num !== b.level_num) return a.level_num - b.level_num;
            if (a._sim !== b._sim) return b._sim - a._sim;
            return a.chart_id < b.chart_id ? -1 : (a.chart_id > b.chart_id ? 1 : 0);
          })
        : pool.slice().sort(compareLevelChartId);
      var m = nodes.length;
      if (m < k) return null;

      var levels = new Float64Array(m);
      var sims = new Float64Array(m);
      var bpms = new Float64Array(m);
      var npss = new Float64Array(m);
      var peaks = new Float64Array(m);
      for (var n = 0; n < m; n++) {
        var node = nodes[n];
        levels[n] = node.level_num;
        sims[n] = node._sim;
        bpms[n] = node.bpm_max || 0;
        npss[n] = node.notes_per_sec || 0;
        peaks[n] = node.peak_density_2s || 0;
      }

      var dp = [];
      var prev = [];
      for (var layer = 0; layer <= k; layer++) {
        dp.push(new Float64Array(m));
        dp[layer].fill(NEG);
        prev.push(new Int32Array(m));
        prev[layer].fill(-1);
      }
      for (var s = 0; s < m; s++) dp[1][s] = sims[s];

      for (var l = 2; l <= k; l++) {
        var dpPrev = dp[l - 1];
        var dpCur = dp[l];
        var prevCur = prev[l];
        for (var i = 0; i < m; i++) {
          var li = levels[i];
          var lower = lowerBoundLevels(levels, li - maxGap);
          // Lower bound is inclusive in <=, guard against float boundary cases.
          while (lower > 0 && (li - levels[lower - 1]) <= maxGap + 1e-12) lower--;
          var best = NEG;
          var bestIndex = -1;
          for (var j = lower; j < i; j++) {
            var gap = li - levels[j];
            if (gap > maxGap) continue;
            if (gap < minGap) break;
            if (dpPrev[j] === NEG) continue;
            if (minGap > 0) {
              if (bpms[i] < bpms[j] * 0.98) continue;
              if (npss[i] < npss[j] * 0.98) continue;
              if (peaks[i] < peaks[j] * 0.98) continue;
            }
            var pen = preferredGapPenalty(gap);
            var score = dpPrev[j] + sims[i] - pen -
              intensityPenalty(nodes[j], nodes[i], target);
            if (score > best) {
              best = score;
              bestIndex = j;
            }
          }
          dpCur[i] = best;
          prevCur[i] = bestIndex;
        }
      }

      var tl = target.level_num;
      var finalBest = NEG;
      var finalIndex = -1;
      for (var f = 0; f < m; f++) {
        var finalGap = tl - levels[f];
        if (finalGap < minGap || finalGap > maxGap) continue;
        if (dp[k][f] === NEG) continue;
        var finalPen = preferredGapPenalty(finalGap);
        var finalScore = dp[k][f] - finalPen - intensityPenalty(nodes[f], target, target);
        if (finalScore > finalBest) {
          finalBest = finalScore;
          finalIndex = f;
        }
      }
      if (finalIndex < 0) return null;

      var seq = [];
      var at = finalIndex;
      var layerNow = k;
      while (layerNow >= 1) {
        seq.push(nodes[at]);
        at = prev[layerNow][at];
        layerNow--;
      }
      seq.reverse();
      seq.push(target);
      return { path: seq, score: finalBest };
    }

    function findPath(target, charts, options) {
      options = options || {};
      var steps = options.steps === undefined ? 10 : Number(options.steps);
      if (!Number.isInteger(steps) || steps < 2 || steps > 14) {
        throw new Error('目标首数必须是 2–14 的整数');
      }
      var minLevel = options.minLevel === undefined ? 0 : Number(options.minLevel);
      if (!Number.isFinite(minLevel)) minLevel = 0;
      var minGap = options.minGap === undefined ? algorithm.minLevelGap : Number(options.minGap);
      var maxGap = options.maxGap === undefined ? algorithm.maxLevelGap : Number(options.maxGap);
      if (!Number.isFinite(minGap) || !Number.isFinite(maxGap) || minGap <= 0 || maxGap < minGap) {
        throw new Error('gap 需满足 0 < min ≤ max');
      }

      var topIdx = target.topFineIdx.slice(0, algorithm.topTags);
      var tlevel = target.level_num;
      var floorLevel = Math.max(1.0, tlevel - 9.0, minLevel || 0.0);
      var belowTargetCount = 0;
      if (minLevel > 0) {
        for (var bc = 0; bc < charts.length; bc++) {
          var bchart = charts[bc];
          if (bchart.chart_id === target.chart_id) continue;
          if (bchart.level_num === null || bchart.level_num === undefined) continue;
          if (bchart.level_num >= tlevel - 1e-9 || bchart.level_num < floorLevel) continue;
          belowTargetCount++;
        }
      }
      var allowTargetLevel = minLevel > 0 && belowTargetCount < steps - 1;

      var eligible = [];
      for (var c = 0; c < charts.length; c++) {
        var chart = charts[c];
        if (chart.chart_id === target.chart_id) continue;
        if (chart.level_num === null || chart.level_num === undefined) continue;
        if (chart.level_num < floorLevel) continue;
        if (allowTargetLevel) {
          if (chart.level_num > tlevel + 1e-9) continue;
        } else if (chart.level_num >= tlevel - 0.25) {
          continue;
        }
        var common = 0;
        for (var t = 0; t < topIdx.length; t++) {
          var ti = topIdx[t];
          if ((chart.fineTags[ti] || 0) >= algorithm.commonTagThreshold) common++;
        }
        chart._common = common;
        chart._sim = similarity(target, chart);
        eligible.push(chart);
      }

      var rawOrders = [
        steps, steps - 1, steps + 1, steps - 2, steps + 2, steps - 3, steps + 3
      ];
      var orders = [];
      var seenOrders = new Set();
      rawOrders.forEach(function (value) {
        if (value < 2 || value > 14 || seenOrders.has(value)) return;
        seenOrders.add(value);
        orders.push(value);
      });
      var gapCombos = [
        [minGap, maxGap],
        [0.35, 1.30],
        [0.30, 1.60],
        [0.0, Math.max(1.60, maxGap)]
      ];

      for (var tier = 0; tier < 4; tier++) {
        var pool = eligible.filter(function (r) {
          if (tier === 0) {
            var sameClass = target.coarse_class !== '综合型' &&
              r.coarse_class === target.coarse_class;
            return sameClass || r._common >= 3;
          }
          if (tier === 1) return r._common >= 2;
          if (tier === 2) return r._common >= 1;
          return true;
        });
        if (!pool.length) continue;
        var diversified = diversify(pool, target);
        for (var oi = 0; oi < orders.length; oi++) {
          for (var gi = 0; gi < gapCombos.length; gi++) {
            var result = dynamicPath(target, diversified, orders[oi],
              gapCombos[gi][0], gapCombos[gi][1]);
            if (result && result.path) {
              var candidates = result.path.slice(0, -1);
              var avg = 0.0;
              if (candidates.length) {
                for (var ai = 0; ai < candidates.length; ai++) {
                  avg += candidates[ai]._sim === undefined ? 1.0 : candidates[ai]._sim;
                }
                avg = avg / candidates.length;
              }
              return {
                path: result.path,
                score: result.score,
                tierIndex: tier,
                tierLabel: algorithm.tierLabels[tier],
                steps: orders[oi],
                minGap: gapCombos[gi][0],
                maxGap: gapCombos[gi][1],
                averageSimilarity: avg
              };
            }
          }
        }
      }
      throw new Error('no feasible training path found');
    }

    function stepTags(target, chart) {
      var threshold = algorithm.reportCommonTagThreshold;
      var common = [];
      var missing = [];
      var top = target.topFineIdx.slice(0, algorithm.topTags);
      for (var i = 0; i < top.length; i++) {
        var ti = top[i];
        var name = tagNames[ti];
        if (!name || suppressed.has(name)) continue;
        var value = chart.fineTags[ti] || 0;
        if (value >= threshold) common.push(name);
        else missing.push(name);
      }
      return { common: common, missing: missing };
    }

    function topFineTags(chart, limit) {
      limit = limit || 15;
      var entries = [];
      for (var i = 0; i < chart.fineTags.length; i++) {
        var value = chart.fineTags[i];
        if (value > 0) entries.push({ name: tagNames[i], value: value });
      }
      entries.sort(function (a, b) {
        if (b.value !== a.value) return b.value - a.value;
        return 0;
      });
      return entries.slice(0, limit);
    }

    return {
      taxonomy: taxonomy,
      tagNames: tagNames,
      vectorNames: taxonomy.vectorNames,
      weights: weights,
      algorithm: algorithm,
      decodeCharts: decodeCharts,
      similarity: similarity,
      weightedCosine: weightedCosine,
      findPath: findPath,
      stepTags: stepTags,
      topFineTags: topFineTags,
      diversify: diversify
    };
  }

  return {
    createEngine: createEngine,
    pyRound: pyRound,
    popcount32: popcount32
  };
});
