const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

function fixture(process = true) {
  const opened = [];
  const el = (tag, cls, text) => ({tag, cls, text, children: [], appendChild(node) {this.children.push(node);},
    setAttribute() {}, classList: {toggle() {}}});
  const item = {code: 'SYN01', q: 'Synthetic requirement', levels: ['D1'], observed_zones: ['hot'], applicability: 'When present'};
  const W = {state: {data: {process_assessment: process, common_items: process ? [item] : [], zones: [{code: 'hot', title: 'Hot'}]}},
    el, tx: (key, data) => key + (data ? ':' + JSON.stringify(data) : ''),
    button(cls, text, run) {return Object.assign(el('button', cls, text), {run});}, sheet: {open(opts) {opened.push(opts);}}};
  vm.runInNewContext(fs.readFileSync('src/web/static/walk-unseen.js', 'utf8'), {window: {DecimusWalk: W}});
  return {W, opened, item};
}

test('shared requirement opens with an explicit place request, without manufacturing a zone', () => {
  const {W, opened} = fixture();
  const block = W.commonBlock(true);
  assert.equal(block.tag, 'details');
  block.children[2].children[0].children[0].run();
  assert.equal(opened[0].code, 'SYN01');
  assert.equal(opened[0].requirePlace, true);
  assert.equal(opened[0].zone, undefined);
  assert.equal(W.state.data.zones.length, 1);
  assert.match(block.children[2].children[0].children[1].text, /Hot/);
});

test('an observation elsewhere remains actionable in a physical zone', () => {
  const {W, opened, item} = fixture();
  const zone = {code: 'cold', recorded: [], unseen: [item], unseen_info: []};
  const block = W.unseenBlock(zone, true);
  const row = block.children[1].children[0].children[0].children[0];
  row.children[0].run();
  assert.equal(opened[0].zone, 'cold');
  assert.equal(opened[0].code, 'SYN01');
  assert.match(row.children[1].text, /walk.scope.observations/);
  assert.match(row.children[1].text, /Hot/);
});

test('legacy blank mode has neither shared section nor cross-zone explanation', () => {
  const {W, item} = fixture(false);
  assert.equal(W.commonBlock(true), null);
  assert.equal(W.itemContextHint(item), null);
});
