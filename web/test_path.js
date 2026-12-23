#!/usr/bin/env node
/* Compare the browser engine with analysis/path.py's current raputa path.
 *
 * Run:
 *   node pwa/test_path.js
 */
'use strict';

const fs = require('node:fs');
const path = require('node:path');

const HERE = __dirname;
const taxonomy = require('./data/taxonomy.js');
const MaimaiPath = require('./path.js');
const engine = MaimaiPath.createEngine(taxonomy);
const raw = JSON.parse(fs.readFileSync(path.join(HERE, 'data', 'charts.json'), 'utf8'));
const charts = engine.decodeCharts(raw);

function fail(message) {
  console.error('FAIL: ' + message);
  process.exit(1);
}

if (charts.length !== 7095) fail('expected 7095 charts, got ' + charts.length);

const pool = charts.filter(function (c) {
  return c.difficulty_name === 'Master' && c.title.toLowerCase().indexOf('raputa') >= 0;
});
pool.sort(function (a, b) {
  if (a.level_num !== b.level_num) return b.level_num - a.level_num;
  return a.chart_id < b.chart_id ? -1 : (a.chart_id > b.chart_id ? 1 : 0);
});
if (!pool.length) fail('raputa Master not found');
const target = pool[0];
if (target.chart_id !== '11662-5' || target.level_num !== 14.9) {
  fail('unexpected target: ' + target.chart_id + ' / ' + target.level_num);
}

const started = Date.now();
const result = engine.findPath(target, charts, {
  steps: 12,
  minLevel: 0,
  minGap: 0.45,
  maxGap: 1.10
});
const elapsed = Date.now() - started;

console.log('target:', target.title, target.difficulty_name, target.level_num, target.chart_id);
console.log('steps:', result.path.length, '| tier:', result.tierLabel);
console.log('avg similarity (candidates):', result.averageSimilarity.toFixed(3));
console.log('levels:', result.path.map(function (c) { return c.level; }).join(', '));
console.log('titles:', result.path.map(function (c) { return c.title; }).join(' | '));
console.log('elapsed:', elapsed + 'ms');

const mdPath = path.join(HERE, '..', 'analysis', 'path_raputa.md');
if (!fs.existsSync(mdPath)) fail('analysis/path_raputa.md not found: ' + mdPath);
const markdown = fs.readFileSync(mdPath, 'utf8');
const section = markdown.split('## 2. ')[1].split('## 3. ')[0];
const expected = [];
section.split('\n').forEach(function (line) {
  if (!line.startsWith('| ')) return;
  const cells = line.split('|').slice(1, -1).map(function (s) { return s.trim(); });
  if (!/^\d+$/.test(cells[0] || '')) return;
  const diffLevel = (cells[2] || '').split(' / ');
  expected.push({ title: cells[1], diffName: diffLevel[0], level: diffLevel[1] });
});

if (result.path.length !== 12) fail('expected 12 steps, got ' + result.path.length);
if (expected.length !== 12) fail('expected 12 rows in path_raputa.md, got ' + expected.length);
if (!result.tierLabel.startsWith('同粗类')) fail('unexpected tier: ' + result.tierLabel);
if (Math.abs(result.averageSimilarity - 0.7612586838709773) > 0.0005) {
  fail('average similarity differs from path.py: ' + result.averageSimilarity);
}

result.path.forEach(function (chart, i) {
  const want = expected[i];
  if (chart.title !== want.title) {
    fail('step ' + (i + 1) + ' title: got ' + JSON.stringify(chart.title) +
      ', expected ' + JSON.stringify(want.title));
  }
  if (chart.difficulty_name !== want.diffName) {
    fail('step ' + (i + 1) + ' difficulty: got ' + chart.difficulty_name +
      ', expected ' + want.diffName);
  }
  if (chart.level !== want.level) {
    fail('step ' + (i + 1) + ' level: got ' + chart.level +
      ', expected ' + want.level);
  }
});

console.log('PASS: 12-step levels/titles match analysis/path_raputa.md');

const highFloor = engine.findPath(target, charts, {
  steps: 10,
  minLevel: 14,
  minGap: 0.45,
  maxGap: 1.10
});
if (highFloor.path.length !== 10) fail('high-floor path expected 10 steps, got ' + highFloor.path.length);
if (highFloor.path.some(function (c) { return c.level_num < 14 - 1e-9; })) {
  fail('high-floor path contains a level below 14');
}
console.log('PASS: high-floor client fallback keeps every step >= 14');
