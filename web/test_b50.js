#!/usr/bin/env node
/* B50 live API + chart-matching smoke test.
 *
 * Run (with the local backend running):
 *   node pwa/test_b50.js
 *   node pwa/test_b50.js http://127.0.0.1:8765
 *
 * The POST check deliberately uses an invalid QR so it never overwrites the
 * saved player data.  A successful bind still needs a live SGWCMAID QR from
 * the arcade machine.
 */
'use strict';

const fs = require('node:fs');
const path = require('node:path');

const HERE = __dirname;
const BASE = (process.argv[2] || 'http://127.0.0.1:8765').replace(/\/$/, '');
const charts = JSON.parse(fs.readFileSync(path.join(HERE, 'data', 'charts.json'), 'utf8'));
const B50 = require('./b50.js');
const matcher = B50.createMatcher(charts);

function fail(message) {
  console.error('FAIL: ' + message);
  process.exit(1);
}

async function main() {
  console.log('base:', BASE);

  let response;
  try {
    response = await fetch(BASE + '/api/b50', {
      headers: { Accept: 'application/json' },
      cache: 'no-store'
    });
  } catch (err) {
    fail('GET /api/b50 failed: ' + err.message + '（请先启动 python3 pwa/api_server.py 8765）');
  }
  let data = null;
  try { data = await response.json(); } catch (err) { data = null; }

  if (response.status === 200 && data && data.ok === true) {
    if (!Array.isArray(data.b35) || !Array.isArray(data.b15)) {
      fail('GET response is missing b35/b15 arrays');
    }
    console.log('GET 200: rating=%s b35=%d b15=%d b35_rating=%s b15_rating=%s',
      data.rating, data.b35.length, data.b15.length, data.rating_b35, data.rating_b15);

    const all = data.b35.concat(data.b15);
    const misses = [];
    all.forEach(function (score) {
      if (!matcher(score)) misses.push(score.title + ' / ' + score.level_index + ' / ' + score.level_value);
    });
    if (misses.length) fail('not in chart library: ' + misses.join(' | '));
    console.log('PASS all %d B50 scores match charts.json', all.length);

    const fake = Object.assign({}, all[0], { title: '__NOT_IN_LIBRARY__' });
    if (matcher(fake)) fail('fabricated score should not match');
    console.log('PASS fabricated score reports no match');
  } else if (response.status === 404 && data && data.ok === false) {
    console.log('GET 404 (unbound):', data.error);
  } else {
    fail('unexpected GET response: HTTP ' + response.status + ' ' + JSON.stringify(data));
  }

  const invalid = await fetch(BASE + '/api/b50', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
    body: JSON.stringify({ qr: 'INVALID' }),
    cache: 'no-store'
  });
  let invalidData = null;
  try { invalidData = await invalid.json(); } catch (err) { invalidData = null; }
  if (invalid.status !== 400 || !invalidData || invalidData.ok !== false || !invalidData.error) {
    fail('expected a 400 JSON error for an invalid QR, got HTTP ' + invalid.status + ' ' +
      JSON.stringify(invalidData));
  }
  console.log('PASS POST /api/b50 route reached; raw 400 error:', invalidData.error);
  console.log('NOTE: a successful POST requires a fresh SGWCMAID QR and is not tested automatically.');
}

main().catch(function (err) {
  console.error(err.stack || String(err));
  process.exit(1);
});
