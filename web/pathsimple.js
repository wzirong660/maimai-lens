/* 舞萌练法 - turn multi-chain results into one player-friendly practice plan.
 *
 * No algorithm code lives here.  The path engine and the multichain API remain
 * untouched; this module only chooses one already-computed chain and formats
 * it for the simple share view and the simple share image.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.MaimaiPathSimple = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var BLOCKED_MAIN_TAG = /峰值|持续时间|NPS|粗类/i;

  function stripType(title) {
    return String(title === null || title === undefined ? '' : title)
      .replace(/\[(?:DX|SD|ST)\]\s*$/i, '')
      .trim();
  }

  function timeText(value) {
    var n = Number(value);
    if (!Number.isFinite(n) || n < 0) return '—';
    var seconds = Math.round(n);
    var minutes = Math.floor(seconds / 60);
    seconds = seconds % 60;
    return minutes + ':' + String(seconds).padStart(2, '0');
  }

  function rangeText(t0, t1) {
    var a = Number(t0);
    var b = Number(t1);
    if (!Number.isFinite(a) || !Number.isFinite(b)) return '';
    return timeText(a) + '–' + timeText(b);
  }

  function usefulTag(name) {
    return !!name && !BLOCKED_MAIN_TAG.test(String(name));
  }

  function tagValue(chart, name, tagIndex) {
    if (!chart || !chart.fineTags || !tagIndex) return 0;
    var index = tagIndex.get(String(name));
    if (index === undefined) return 0;
    return Number(chart.fineTags[index]) || 0;
  }

  function focusTagsFor(candidate, chainTags, tagIndex) {
    var names = (chainTags || []).map(function (tag) {
      return tag && tag.name !== undefined ? String(tag.name) : String(tag || '');
    }).filter(usefulTag);
    if (!names.length) return [];
    if (candidate && tagIndex) {
      names.sort(function (a, b) {
        var av = tagValue(candidate, a, tagIndex);
        var bv = tagValue(candidate, b, tagIndex);
        if (bv !== av) return bv - av;
        return 0;
      });
    }
    var picked = [];
    names.forEach(function (name) {
      if (picked.indexOf(name) < 0) picked.push(name);
    });
    return picked.slice(0, 2);
  }

  function targetLevelOf(targetChart, chain) {
    var own = Number(targetChart && targetChart.level_num);
    if (Number.isFinite(own)) return own;
    var path = (chain && chain.path) || [];
    for (var i = path.length - 1; i >= 0; i--) {
      if (path[i] && path[i].is_target) {
        var n = Number(path[i].level_num);
        if (Number.isFinite(n)) return n;
      }
    }
    return NaN;
  }

  /* Build the single recommendation displayed by default.  The API returns
   * several target-config chains; the simple view takes the one with the best
   * average match.  No chain is modified. */
  function buildModel(targetChart, chain, options) {
    var opts = options || {};
    var lookup = typeof opts.chartForStep === 'function' ? opts.chartForStep : function () { return null; };
    var tagIndex = null;
    if (Array.isArray(opts.tagNames) && opts.tagNames.length) {
      tagIndex = new Map();
      opts.tagNames.forEach(function (name, index) { tagIndex.set(String(name), index); });
    }
    var target = targetChart || {};
    var path = (chain && Array.isArray(chain.path)) ? chain.path : [];
    var targetLevel = targetLevelOf(target, chain);
    var targetRange = chain && chain.representative
      ? rangeText(chain.representative.t0, chain.representative.t1)
      : '';
    var chainTags = (chain && Array.isArray(chain.tags) && chain.tags.length)
      ? chain.tags
      : ((chain && chain.representative && Array.isArray(chain.representative.tags))
        ? chain.representative.tags : []);
    var mainTags = chainTags.map(function (tag) {
      return tag && tag.name !== undefined ? String(tag.name) : String(tag || '');
    }).filter(usefulTag);
    var fallbackTags = (opts.fallbackTags || []).filter(usefulTag);
    if (!mainTags.length) mainTags = fallbackTags;
    mainTags = mainTags.filter(function (name, index) {
      return mainTags.indexOf(name) === index;
    }).slice(0, 4);

    var practiceRaw = path.filter(function (step) {
      return step && !step.is_target && String(step.chart_id) !== String(target.chart_id);
    });
    var targetStepRaw = null;
    for (var ti = path.length - 1; ti >= 0; ti--) {
      if (path[ti] && path[ti].is_target) {
        targetStepRaw = path[ti];
        break;
      }
    }
    var targetInfo = {
      title: stripType(target.title || (targetStepRaw && targetStepRaw.title) || ''),
      fullTitle: String(target.title || (targetStepRaw && targetStepRaw.title) || ''),
      songId: target.song_id !== undefined ? target.song_id : (targetStepRaw && targetStepRaw.song_id),
      coverId: target.song_id !== undefined ? target.song_id : (targetStepRaw && targetStepRaw.song_id),
      chartId: target.chart_id || (targetStepRaw && targetStepRaw.chart_id),
      index: target.index !== undefined ? target.index : (targetStepRaw && targetStepRaw.index),
      difficultyName: target.difficulty_name || (targetStepRaw && targetStepRaw.difficulty_name) || '—',
      level: target.level !== undefined ? String(target.level) : (targetStepRaw && targetStepRaw.level) || '',
      levelNum: targetLevel,
      regions: Array.isArray(target.regions) ? target.regions.slice()
        : ((targetStepRaw && Array.isArray(targetStepRaw.regions)) ? targetStepRaw.regions.slice() : []),
      isTarget: true
    };

    var practice = practiceRaw.map(function (step, index) {
      var candidate = lookup(step) || null;
      var prev = index > 0 ? practiceRaw[index - 1] : null;
      var focus = focusTagsFor(candidate, chainTags, tagIndex);
      if (!focus.length) focus = mainTags.slice(0, 2);
      var focusText = focus.join('、');
      var levelNum = Number(step.level_num);
      var targetDelta = Number.isFinite(targetLevel) && Number.isFinite(levelNum)
        ? targetLevel - levelNum : NaN;
      var prevDelta = prev && Number.isFinite(Number(prev.level_num)) && Number.isFinite(levelNum)
        ? levelNum - Number(prev.level_num) : NaN;
      var segment = step.match_segment ? rangeText(step.match_segment.t0, step.match_segment.t1) : '';
      var level = step.level !== undefined ? String(step.level) : (Number.isFinite(levelNum) ? levelNum.toFixed(1) : '—');
      var whyParts = [];
      if (segment && targetRange) {
        whyParts.push('和目标的 ' + targetRange + ' 最像');
      }
      if (Number.isFinite(targetDelta)) {
        whyParts.push('定数 ' + level + '（目标 ' + targetLevel + '），低 ' + targetDelta.toFixed(1));
      } else if (!segment) {
        whyParts.push('定数 ' + level);
      }
      if (step.role) {
        whyParts.push('放在' + step.role + '位');
      } else if (Number.isFinite(prevDelta) && prevDelta > 0) {
        whyParts.push('只比上一首高 ' + prevDelta.toFixed(1) + ' 定数');
      } else if (index === 0) {
        whyParts.push('是这 ' + practiceRaw.length + ' 首里最容易的');
      }
      if (focusText) whyParts.push('先练顺' + focusText);
      return {
        order: index + 1,
        isTarget: false,
        chartId: step.chart_id,
        songId: step.song_id,
        coverId: step.song_id,
        index: step.index,
        title: stripType(step.title || ''),
        fullTitle: String(step.title || ''),
        difficultyName: step.difficulty_name || '—',
        level: level,
        levelNum: levelNum,
        regions: Array.isArray(step.regions) ? step.regions.slice()
          : (candidate && Array.isArray(candidate.regions) ? candidate.regions.slice() : []),
        focusTags: focus,
        focusText: focusText,
        segmentText: segment,
        segment: segment,
        staminaCost: step.stamina_cost,
        staminaBand: step.stamina_band,
        role: step.role,
        hitScore: step.hit_score,
        why: whyParts.join('；') + '。'
      };
    });

    var targetStep = {
      order: practice.length + 1,
      isTarget: true,
      chartId: targetInfo.chartId,
      songId: targetInfo.songId,
      coverId: targetInfo.coverId,
      index: targetInfo.index,
      title: targetInfo.title,
      fullTitle: targetInfo.fullTitle,
      difficultyName: targetInfo.difficultyName,
      level: targetInfo.level,
      levelNum: targetInfo.levelNum,
      regions: targetInfo.regions.slice(),
      focusTags: mainTags.slice(0, 2),
      focusText: mainTags.slice(0, 2).join('、'),
      segmentText: '',
      segment: '',
      why: '把上面练顺的动作带回原速，最后再打目标。'
    };

    var first = practice[0] || null;
    var mainText = mainTags.join('、');
    var conclusionParts = [];
    if (first) {
      conclusionParts.push('先从' + first.title + '（' + first.level + '）开始');
      if (practice.length > 1) conclusionParts.push('按顺序练这 ' + practice.length + ' 首');
      conclusionParts.push('最后回到' + targetInfo.title);
    } else {
      conclusionParts.push('直接回到目标 ' + targetInfo.title);
    }
    return {
      version: 1,
      target: targetInfo,
      mainTags: mainTags,
      mainTagsText: mainText,
      conclusion: conclusionParts.join('，') + '。',
      practice: practice,
      targetStep: targetStep,
      steps: practice.concat([targetStep]),
      practiceCount: practice.length,
      targetRange: targetRange,
      source: 'multichain'
    };
  }

  return {
    buildModel: buildModel,
    stripType: stripType,
    timeText: timeText,
    rangeText: rangeText
  };
});
