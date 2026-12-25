/* Regression for the QQ wake gate and narrowed privacy recall regex. */
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const src = fs.readFileSync(path.join(__dirname, '..', 'docs/qqbot-patches/files/lib/gateway/middleware-setup.js'), 'utf8');
function regex(name) {
  const line = src.split('\n').find((l) => l.startsWith('const ' + name + ' = '));
  assert.ok(line, 'regex missing: ' + name);
  return new Function('return ' + line.slice(line.indexOf('= ') + 2).replace(/;$/, ''))();
}
const wakeGroup = regex('GROUP_WAKE_RE');
const wakeFuzzy = regex('FUZZY_WAKE_RE');
const privacy = regex('PRIVACY_RECALL_RE');
const retired = regex('RETIRED_QQ_RE');
const wake = (text) => wakeGroup.test(text) || wakeFuzzy.test(text);

for (const text of ['B50', '最近', '回顾', '能力', '分析', '帮助', '绑定 123456', '怎么绑定', '奶萌在吗',
  '帮我看看 B50', '我最近打得怎么样', '我强不强', '帮我找歌 曲师 Kai', '搜歌 曲师 Kai',
  '帮我排个卡 3', '机厅 广州', '排队 猫窝', '我的排队', '查成绩 raputa', '你好', '在吗']) {
  assert.ok(wake(text), 'should wake: ' + text);
}
for (const text of ['今天中午吃什么', '哈哈哈', '你好可爱', '我最近有点累', '这个电影分析一下', '我想买新手机']) {
  assert.ok(!wake(text), 'should not wake: ' + text);
}
for (const text of ['完成表', '随机', '地图', '状态', '计算 14.0 100.5', '猜歌', '练法 raputa']) {
  assert.ok(retired.test(text), 'retired notice should catch: ' + text);
}

for (const text of ['绑定 123456', '手机号 13800138000', 'QQ号 123456789',
  '身份证 110101199001011234', 'openid: 8BB02C7BE0F408E824483A4A09D33364',
  'UID 11753521', 'test@example.com']) {
  assert.ok(privacy.test(text), 'privacy recall should keep: ' + text);
}
for (const text of ['12345678901', '0123456789abcdef0123456789abcdef', '110101199001011234',
  '我今天抽到一个 32 位哈希 0123456789abcdef0123456789abcdef']) {
  assert.ok(!privacy.test(text), 'privacy recall should not over-match: ' + text);
}
console.log('PASS: QQ wake gate, retired notice, privacy recall guards');
