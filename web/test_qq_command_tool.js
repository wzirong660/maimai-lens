/* Security regression: the QQ bridge gets the raw user text as one argv item. */
const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { pathToFileURL } = require('url');

(async () => {
  const root = path.resolve(__dirname, '..');
  const mod = await import(pathToFileURL(path.join(root, 'docs/qqbot-patches/qq-command-tool.mjs')).href);
  const sentinel = path.join(os.tmpdir(), 'qqbot-injection-' + process.pid + '-' + Date.now());
  try { fs.unlinkSync(sentinel); } catch (_) {}
  const payloads = [
    "'; touch " + sentinel + "; echo '",
    '`touch ' + sentinel + '`',
    '$(touch ' + sentinel + ')',
    '第一行\n touch ' + sentinel + '\n第三行',
    '--help --version',
    '长文本'.repeat(4000),
  ];
  const opts = {
    root,
    python: path.join(root, '.venv311/bin/python'),
    script: path.join(root, 'scripts/qq_bridge.py'),
    dataDir: path.join(root, 'data'),
  };
  for (let i = 0; i < payloads.length; i++) {
    const text = '随机 ' + payloads[i];
    const inv = mod.buildQQBridgeArgv({ text, openid: 'safe-test-openid', nickname: '安全测试', group_openid: 'safe-test-group' }, opts);
    assert.strictEqual(inv.command, opts.python);
    assert.strictEqual(inv.argv[0], opts.script);
    assert.ok(inv.argv.includes('--text=' + text), 'text must remain one untouched argv item');
    assert.ok(!inv.argv.some((part) => part === 'sh' || part === '-c'), 'shell must not be in argv');
    const result = await mod.runQQBridge({ text, openid: 'safe-test-openid' }, opts);
    assert.ok(result && typeof result === 'object');
    assert.ok(String(result.caption || '').includes('QQ群已精简'), 'payload ' + i + ' should be plain text');
    assert.ok(!fs.existsSync(sentinel), 'shell injection created sentinel for payload ' + i);
  }
  let rejected = false;
  try {
    mod.buildQQBridgeArgv({ text: '长'.repeat(mod.MAX_QQ_TEXT_CHARS + 1), openid: 'safe-test-openid' }, opts);
  } catch (_) { rejected = true; }
  assert.ok(rejected, 'oversized text should be rejected, not truncated');
  console.log('PASS: QQ bridge argv injection guards (' + payloads.length + ' payloads)');
})().catch((err) => { console.error(err); process.exit(1); });
