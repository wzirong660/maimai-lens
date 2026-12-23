'use strict';
var assert = require('assert');
var fs = require('fs');
var path = require('path');
var audio = require('./audio.js');
var charts = JSON.parse(fs.readFileSync(path.join(__dirname, 'data', 'charts.json'), 'utf8'));

var raputa = charts.filter(function (c) { return c.chart_id === '11662-5'; })[0];
var yes = charts.filter(function (c) { return c.chart_id === '11835-4'; })[0];
assert(raputa && yes, 'fixture charts missing');
assert.strictEqual(audio.cueIdForChart(raputa), 1662);
assert.strictEqual(audio.cueIdForChart(yes), 1835);
assert.strictEqual(audio.sourceForChart(raputa).url,
  'https://assets2.lxns.net/maimai/music/1662.mp3');
assert.strictEqual(audio.sourceForChart(raputa).attribution, 'LXNS 落雪咖啡屋公开音源');
assert.strictEqual(audio.cueIdForChart({ song_id: 11662, cue_id: 9999 }), 9999);
assert.strictEqual(audio.cueIdForChart({ song_id: 11662, cueId: 9998 }), 9998);
assert.strictEqual(audio.cueIdForChart({ song_id: 12025, missing_features: true }), null);
assert.strictEqual(audio.cueIdForChart({ song_id: 11662, cue_id: 9999, missing_features: true }), null);
assert.strictEqual(audio.cueIdForChart({ song_id: 10000 }), null);
assert.strictEqual(audio.cueIdForChart({}), null);
assert.strictEqual(audio.sourceForChart({ song_id: 12025, missing_features: true }), null);
assert.strictEqual(charts.filter(function (c) { return c.song_id === '12025'; }).length, 0);
var badCue = charts.filter(function (c) { return !(c.cue_id > 0); });
assert.strictEqual(badCue.length, 0, 'every feature chart must have a positive cue_id');
console.log('PASS: audio cueId mapping and LXNS URL');
