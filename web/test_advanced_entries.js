/* Static regression for the visible advanced-filter / advanced-option entries. */
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const app = fs.readFileSync(path.join(__dirname, 'app.js'), 'utf8');
const css = fs.readFileSync(path.join(__dirname, 'style.css'), 'utf8');

assert(/id="chartsAdvancedToggle"/.test(app), 'charts toggle entry is missing');
assert(/aria-controls="chartsAdvancedPanel"/.test(app), 'charts toggle must control the panel');
assert(/id="chartsAdvancedPanel"/.test(app), 'charts advanced panel is missing');
assert(/chartsAdvancedOpen \? '' : ' hidden'/.test(app), 'charts panel must be closed by default');
assert(/id="chartsAdvancedCount"/.test(app), 'charts selected-count pill is missing');
assert(/charts-advanced-chip/.test(app), 'charts active chips are missing');
assert(/清空高级条件/.test(app), 'charts advanced clear action is missing');
assert(/chartsAdvancedChips/.test(app), 'charts chip container is missing');
assert(/!app\.includes\('id="chartsAdvanced"'\)/, 'old charts details entry should be gone');
assert(/id="pathAdvancedToggle"/.test(app), 'path top advanced entry is missing');
assert(/aria-controls="pathAdvancedOptions"/.test(app), 'path entry must control the original form');
assert(/高级选项 \/ 换个练法/.test(app), 'path entry label is missing');
assert(/查看所有难点顺序 \/ 详细分析/.test(app), 'existing full-chain action must remain');
assert(/closeChartsAdvancedPanel/.test(app), 'charts Escape/outside close helper is missing');
assert(/closePathAdvancedOptions/.test(app), 'path Escape/outside close helper is missing');
assert(/!target\.closest\('#chartsAdvancedWrap'\)/.test(app), 'charts outside-click close is missing');
assert(/advanced-entry-toggle/.test(css), 'visible entry style is missing');

console.log('PASS: advanced filter/option entries and close wiring');
