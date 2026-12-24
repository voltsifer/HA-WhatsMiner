import test from 'node:test';
import assert from 'node:assert/strict';
import { Window } from 'happy-dom';

const win = new Window({ url: 'http://localhost/' });
for (const name of ['HTMLElement', 'document', 'customElements']) globalThis[name] = win[name];
globalThis.window = win;
await import('../custom_components/whatsminer_local/www/ha-whatsminer-heatmap-card.js');

const id = 'sensor.slot_0_chips';
function makeCard(chips, config = {}) {
  const card = document.createElement('ha-whatsminer-heatmap-card');
  document.body.append(card);
  card.setConfig({ entity: id, ...config });
  card.hass = { states: { [id]: { state: '95', attributes: { slot: 0, chips } } } };
  return card;
}

test('Card renders, selects a chip and switches the comparison mode', () => {
  const card = makeCard([{ id: 'U1', temperature: 92 }, { id: 'U2', temperature: 96 }]);
  const root = card.shadowRoot;
  assert.equal(root.querySelectorAll('.chip').length, 2);
  root.querySelector('.chip').click();
  assert.match(root.querySelector('.details').textContent, /U1.*92.0/);
  root.querySelectorAll('.mode')[1].click();
  assert.equal(root.querySelector('.mode.active').textContent, 'Δ from median');
});

test('A board with 172 chips renders every chip without truncation', () => {
  const card = makeCard(Array.from({length: 172}, (_, index) => ({id: `U${index + 1}`, temperature: 90 + index / 100})), {columns: 14});
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 172);
  assert.equal(card.shadowRoot.querySelectorAll('.chipid')[171].textContent, 'U172');
  card.shadowRoot.querySelectorAll('.chip')[171].click();
  assert.match(card.shadowRoot.querySelector('.details').textContent, /U172/);
});

test('Lost readings are not kept on the map', () => {
  const card = makeCard([{ id: 'U1', temperature: 92 }]);
  card.hass = { states: { [id]: { state: 'unavailable', attributes: { chips: [{ id: 'U1', temperature: 92 }] } } } };
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 0);
  assert.match(card.shadowRoot.textContent, /no fresh chip data/);
});

test('Selected chip exposes all available telemetry with zero and missing values', () => {
  const card = makeCard([{ id: 'C0', temperature: 73, frequency_raw: 480, voltage_raw: 275,
    nonce: 1234, errors: 3, crc_errors: 0, x: 0, x_secondary: 2, repeat: null,
    pct: 99.3, pct_secondary: 96.6, password: 'never-display-this' }]);
  const cell = card.shadowRoot.querySelector('.chip');
  cell.click();
  const text = card.shadowRoot.querySelector('.details').textContent;
  for (const expected of ['Frequency (raw): 480', 'Voltage (raw): 275', 'Nonce: 1234',
    'Errors: 3', 'CRC errors: 0', 'x (first): 0', 'x (second): 2', 'Repeat: —',
    'pct (first, %): 99.3', 'pct (second, %): 96.6']) assert.ok(text.includes(expected), expected);
  assert.ok(!text.includes('never-display-this'));
  assert.match(card.shadowRoot.textContent, /units\/scales are unverified/);
});

test('Other telemetry remains selectable when every temperature is missing', () => {
  const card = makeCard([]);
  card.hass = { states: { [id]: { state: 'unknown', attributes: { slot: 0,
    chips: [{ id: 'C0', temperature: null, voltage_raw: 275, errors: 0 }] } } } };
  const cell = card.shadowRoot.querySelector('.chip');
  assert.ok(cell);
  cell.click();
  assert.match(card.shadowRoot.querySelector('.details').textContent, /Voltage \(raw\): 275.*Errors: 0/);
});

test('Chip labels and titles cannot inject HTML', () => {
  const card = makeCard([{ id: '<img src=x onerror=alert(1)>', temperature: 92 }], { title: '<script>bad()</script>' });
  assert.equal(card.shadowRoot.querySelectorAll('img,script').length, 0);
  assert.match(card.shadowRoot.querySelector('.chipid').textContent, /<img/);
});

test('Explicit missing positions remain visible and unmatched chips are labelled', () => {
  const card = makeCard([{ id: 'U2', temperature: 92 }, { id: 'U3', temperature: null }], {
    layouts: { '0': [['U1', 'U2']] },
  });
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 3);
  assert.equal(card.shadowRoot.querySelectorAll('.missing').length, 2);
  assert.match(card.shadowRoot.textContent, /outside the specified layout/);
});

function autoCard(states = {}, config = { auto_discover: true }) {
  const card = document.createElement('ha-whatsminer-heatmap-card');
  document.body.append(card);
  card.setConfig(config);
  card.hass = { states };
  return card;
}
function boardState(slot, friendlyName = `Miner board ${slot}`) {
  return { state: '73', attributes: { source: 'web', slot, friendly_name: friendlyName,
    chips: Array.from({length: 172}, (_, index) => ({id: `C${index}`, temperature: 73})) } };
}

test('Auto discovery renders three 172-chip boards without configured entity IDs', () => {
  const card = autoCard({
    'sensor.actual_renamed_board_2': boardState(2),
    'sensor.actual_renamed_board_0': boardState(0),
    'sensor.actual_renamed_board_1': boardState(1),
    'sensor.chip_temperature': { state: '73', attributes: { source: 'web', slot: 0, chip_id: 'C0' } },
    'sensor.unrelated': { state: '1', attributes: { chips: [{id: 'not-a-board', temperature: 1}] } },
  });
  assert.equal(card.shadowRoot.querySelectorAll('.board').length, 3);
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 516);
  assert.equal(card.shadowRoot.querySelector('.boardname').textContent, 'Miner board 0');
});

test('Discovery responds to new, removed, renamed and unavailable boards', () => {
  const zero = boardState(0);
  const card = autoCard({'sensor.zero': zero});
  card.hass = { states: { 'sensor.zero': zero, 'sensor.one': boardState(1) } };
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 344);
  card.hass = { states: { 'sensor.zero': zero } };
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 172);
  card.hass = { states: { 'sensor.renamed_zero': zero } };
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 172);
  card.hass = { states: { 'sensor.renamed_zero': { state: 'unavailable', attributes: {} } } };
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 0);
  assert.match(card.shadowRoot.textContent, /sensor.renamed_zero: no fresh chip data/);
  card.hass = { states: { 'sensor.renamed_zero': zero } };
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 172);
});

test('Discovery with no maps explains source setup and picker stub has no placeholders', () => {
  const card = autoCard({}, {});
  assert.match(card.shadowRoot.textContent, /No web chip maps found.*Enable web chip data/);
  assert.equal(card.constructor.getStubConfig().auto_discover, true);
  assert.ok(!Object.hasOwn(card.constructor.getStubConfig(), 'entities'));
});

test('Missing explicit entity explains how to replace example IDs', () => {
  const card = autoCard({}, {entity: 'sensor.replace_with_board_0_web_map'});
  assert.match(card.shadowRoot.textContent, /entity does not exist.*auto_discover: true/);
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 0);
});

test('Explicit selection stays scoped and invalid mixed discovery configuration is rejected', () => {
  const states = {'sensor.miner_a': boardState(0, 'Miner A'), 'sensor.miner_b': boardState(0, 'Miner B')};
  const card = autoCard(states, {entity: 'sensor.miner_a'});
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 172);
  assert.throws(() => card.setConfig({entity: 'sensor.miner_a', auto_discover: true}), /Remove entity\/entities/);
  assert.throws(() => card.setConfig({auto_discover: 'true'}), /must be true or false/);
  assert.throws(() => card.setConfig({auto_discover: false}), /Specify web chip map/);
});

test('M60VK2A cells show one PCB label while preserving source readings and the mapping warning', () => {
  const card = makeCard([{id: 'C0', temperature: 73, voltage_raw: 275, errors: 3},
                         {id: 'C171', temperature: 81, crc_errors: 0}], {layout: 'm60vk2a'});
  const root = card.shadowRoot;
  assert.equal(root.querySelectorAll('.chip').length, 172);
  assert.equal(root.querySelectorAll('.missing').length, 170);
  const cells = [...root.querySelectorAll('.chip')];
  const zero = cells.find(cell => cell.querySelector('.chipid').textContent === 'U1');
  const last = cells.find(cell => cell.querySelector('.chipid').textContent === 'U172');
  assert.ok(zero);
  assert.ok(last);
  for (const cell of cells) {
    assert.equal(cell.querySelectorAll('.chipid').length, 1);
    assert.match(cell.querySelector('.chipid').textContent, /^U[1-9][0-9]*$/);
    assert.ok(!cell.textContent.includes('*'));
  }
  assert.ok(!zero.textContent.includes('C0'));
  assert.match(zero.title, /C0/);
  assert.equal(zero.style.gridRow, '6');
  assert.equal(zero.style.gridColumn, '22');
  assert.equal(last.style.gridRow, '1');
  assert.equal(last.style.gridColumn, '21');
  assert.match(root.querySelector('.placement').textContent, /unverified/i);
  assert.match(root.textContent, /C0\s*(?:→|->|=|to)\s*U1/);
  assert.match(root.textContent, /unverified/i);
  assert.match(root.querySelector('.grid').style.gridTemplateColumns, /repeat\(22, minmax\(0(?:px)?, 1fr\)\)/);
  const tracks = root.querySelector('.grid').style.gridTemplateRows.split(/\s+/);
  assert.equal(tracks.length, 9);
  assert.equal(tracks.filter(track => track === 'var(--chip-height)').length, 8);
  assert.equal(tracks[4], 'var(--board-gap)');
  zero.click();
  assert.match(root.querySelector('.details').textContent, /C0/);
  assert.match(root.querySelector('.details').textContent, /73\.0/);
  assert.match(root.querySelector('.details').textContent, /assumed PCB U1/i);
  assert.match(root.querySelector('.details').textContent, /Voltage \(raw\): 275.*Errors: 3/);
  last.click();
  assert.match(root.querySelector('.details').textContent, /C171/);
  assert.match(root.querySelector('.details').textContent, /81\.0/);
  assert.match(root.querySelector('.details').textContent, /assumed PCB U172/i);
  assert.match(root.querySelector('.details').textContent, /CRC errors: 0/);
});

test('Physical candidate is opt-in and invalid profile configuration is rejected', () => {
  const card = makeCard([{id: 'C0', temperature: 73}]);
  assert.equal(card.shadowRoot.querySelectorAll('.chip').length, 1);
  assert.ok(!/assumed PCB/.test(card.shadowRoot.textContent));
  assert.ok(!Object.hasOwn(card.constructor.getStubConfig(), 'layout'));
  assert.throws(() => card.setConfig({entity: id, layout: 'unknown-board'}));
  assert.throws(() => card.setConfig({entity: id, layout: 'm60vk2a', layouts: {'0': [['C0']]}}));
});


test('Three compact M60VK2A boards retain all readings with one set of explanatory notes', () => {
  const card = autoCard({
    'sensor.board_0': boardState(0),
    'sensor.board_1': boardState(1),
    'sensor.board_2': boardState(2),
  }, {auto_discover: true, layout: 'm60vk2a'});
  const root = card.shadowRoot;
  assert.ok(root.querySelector('ha-card.compact'));
  assert.equal(root.querySelectorAll('.boards > .board').length, 3);
  assert.equal(root.querySelectorAll('.chip').length, 516);
  assert.equal(root.querySelectorAll('.chipid').length, 516);
  assert.equal(root.querySelectorAll('.mapping-warning').length, 1);
  assert.match(root.querySelector('.mapping-warning').textContent, /unverified/i);
  assert.equal(root.querySelectorAll('details.disclosure').length, 1);
  assert.equal(root.querySelector('details.disclosure').open, false);
  assert.equal(root.querySelector('details.disclosure summary').textContent, 'Layout and telemetry notes');
  for (const board of root.querySelectorAll('.board')) {
    const cells = [...board.querySelectorAll('.chip')];
    assert.equal(cells.length, 172);
    assert.deepEqual(new Set(cells.map(cell => cell.querySelector('.chipid').textContent)),
      new Set(Array.from({length: 172}, (_, index) => `U${index + 1}`)));
    assert.ok(cells.every(cell => cell.querySelector('.temp').textContent === '73.0°'));
    assert.equal(board.querySelectorAll('.mapping-warning, details.disclosure').length, 0);
  }
});

test('Compact sizing can be disabled without changing chip identity or telemetry', () => {
  const card = makeCard([{id: 'C0', temperature: 73, errors: 0}], {layout: 'm60vk2a', compact: false});
  const root = card.shadowRoot;
  assert.ok(!root.querySelector('ha-card').classList.contains('compact'));
  const cell = [...root.querySelectorAll('.chip')].find(chip => chip.querySelector('.chipid').textContent === 'U1');
  assert.ok(cell);
  cell.click();
  assert.match(root.querySelector('.details').textContent, /C0.*assumed PCB U1.*Errors: 0/);
  card.setConfig({entity: id, layout: 'm60vk2a', compact: true});
  assert.ok(card.shadowRoot.querySelector('ha-card.compact'));
  for (const compact of ['true', 1, null, {}, []]) {
    assert.throws(() => card.setConfig({entity: id, layout: 'm60vk2a', compact}), /compact must be true or false/);
  }
});

function minerMap(host, slot) {
  const state = boardState(slot);
  state.attributes.miner_host = host;
  return state;
}

test('Two miners grow to three, retain selection, then recover from removal', () => {
  const states = {'sensor.renamed': minerMap('miner-1', 0), 'sensor.two': minerMap('miner-2', 0)};
  const card = autoCard(states, {});
  const root = card.shadowRoot;
  const tabs = () => root.querySelectorAll('.miner');
  assert.equal(tabs().length, 3);
  tabs()[1].click();
  assert.equal(root.querySelectorAll('.chip').length, 172);
  const expanded = {...states, 'sensor.third': minerMap('miner-3', 0)};
  card.hass = {states: expanded};
  assert.equal(tabs().length, 4);
  assert.match(root.querySelector('.miner[aria-pressed=true]').textContent, /miner-1/);
  card.hass = {states: {...expanded, 'sensor.renamed': {state: 'unavailable', attributes: {}}}};
  assert.equal(root.querySelectorAll('.chip').length, 0);
  assert.match(tabs()[1].textContent, /0\/1 reporting/);
  delete expanded['sensor.renamed'];
  card.hass = {states: expanded};
  assert.equal(root.querySelectorAll('.chip').length, 344);
});

test('Host uses exact metadata and unrelated changes keep chip nodes intact', () => {
  const states = {'sensor.renamed': minerMap('Miner', 1), 'sensor.other': minerMap('miner2', 2)};
  const card = autoCard(states, {host: 'miner'});
  const root = card.shadowRoot;
  assert.equal(root.querySelectorAll('.board').length, 1);
  const first = root.querySelector('.chip');
  first.click();
  card.hass = {states: {...states, 'sensor.other': minerMap('miner2', 2)}};
  assert.equal(first, root.querySelector('.chip'));
  assert.equal(first.getAttribute('aria-pressed'), 'true');
  assert.throws(() => card.setConfig({entity: id, host: 'miner'}));
  assert.throws(() => card.setConfig({host: '  '}));
});

test('Default labels and one column per miner for discovered and explicit boards', () => {
  const states = {};
  for (const host of ['a','b','c']) {
    for (let slot = 0; slot < 3; slot++) {
      const board = minerMap(host, slot);
      board.attributes.chips = [{id:'C0', temperature:73}];
      states['sensor.' + host + slot] = board;
    }
  }
  for (const config of [{}, {entities: Object.keys(states)}]) {
    const root = autoCard(states, config).shadowRoot;
    assert.equal(root.querySelectorAll('.columns > .boards').length, 3);
    for (const column of root.querySelectorAll('.boards')) {
      assert.equal(column.querySelectorAll('.board').length, 3);
    }
    assert.equal(root.querySelector('.temp').textContent, '73.0°');
    root.querySelectorAll('.miner')[2].click();
    assert.equal(root.querySelectorAll('.boards').length, 1);
    assert.equal(root.querySelector('.host').textContent, 'b');
  }
  const compact = autoCard({'sensor.zero': states['sensor.a0']}, {layout:'m60vk2a'}).shadowRoot;
  assert.equal(compact.querySelector('.overview'), null);
  compact.querySelector('.zoom').click();
  assert.ok(compact.querySelector('.overview'));
});

test('All chip metrics are selectable with correct units, missing values and shared scale', () => {
  const fields = ['frequency_raw','voltage_raw','nonce','errors','crc_errors','x','x_secondary','repeat','pct','pct_secondary'];
  const values = Object.fromEntries(fields.map(key => [key, 0]));
  const a = minerMap('a', 0), b = minerMap('b', 0);
  a.attributes.chips = [{id:'C0',temperature:70,...values}, {id:'C1',temperature:71}];
  b.attributes.chips = [{id:'C0',temperature:73,errors:17}];
  const root = autoCard({'sensor.a':a,'sensor.b':b}, {}).shadowRoot;
  for (const key of fields) {
    const select = root.querySelector('.metric');
    select.value = key;
    select.dispatchEvent(new win.Event('change'));
    assert.equal(root.querySelector('.temp').textContent, key.startsWith('pct') ? '0%' : '0');
    assert.equal(root.querySelectorAll('.temp')[1].textContent, '—');
    assert.ok(!root.querySelector('.stats').textContent.includes('°'));
    if (key === 'errors') {
      assert.match(root.querySelector('.legend').textContent, /17/);
      assert.notEqual(root.querySelector('.chip').style.background, root.querySelectorAll('.chip')[2].style.background);
      root.querySelector('.chip').click();
      assert.match(root.querySelector('.details').textContent, /70.0°.*Errors: 0/);
    } else assert.ok(root.querySelector('.bar.flat'));
  }
  assert.throws(() => autoCard({}, {metric:'password'}), /Unknown metric/);
  const empty = autoCard({'sensor.b':b}, {metric:'voltage_raw'}).shadowRoot;
  assert.match(empty.querySelector('.legend').textContent, /No data/);
});

test('Board extrema exclude missing samples, cycle ties and change with the metric', () => {
  const root = makeCard([
    {id:'C0', temperature:65, errors:10},
    {id:'C1', temperature:65, errors:0},
    {id:'C2', temperature:80, errors:1},
    {id:'C3', temperature:null, errors:null},
  ], {layouts: {'0': [['C0','C1','C3']]}}).shadowRoot;
  assert.equal(root.querySelectorAll('.chip.min').length, 2);
  assert.equal(root.querySelector('.chip.max .chipid').textContent, 'C2');
  const min = root.querySelector('.jump.min');
  min.click();
  assert.match(root.querySelector('.details').textContent, /C0.*Board minimum/);
  min.click();
  assert.match(root.querySelector('.details').textContent, /C1.*Board minimum/);
  root.querySelector('.jump.max').click();
  assert.match(root.querySelector('.details').textContent, /C2.*Board maximum/);
  const select = root.querySelector('.metric');
  select.value = 'errors';
  select.dispatchEvent(new win.Event('change'));
  assert.equal(root.querySelector('.chip.min .chipid').textContent, 'C1');
  assert.equal(root.querySelector('.chip.max .chipid').textContent, 'C0');
  assert.match(root.querySelector('.jump.min').textContent, /min 0/);
});

test('Uniform, single and empty readings do not flood maps with markers', () => {
  for (const [temps, summary] of [[[0,0], /All equal/], [[1,null], /Single reading/], [[null,null], /No readings/]]) {
    const root = makeCard(temps.map((temperature, i) => ({id:'C'+i,temperature}))).shadowRoot;
    assert.equal(root.querySelectorAll('.min, .max').length, 0);
    assert.match(root.querySelector('.stats').textContent, summary);
  }
});

test('Extremes are independent per board and use displayed PCB labels', () => {
  const states = {};
  for (const slot of [0,1]) {
    const state = minerMap('test', slot);
    state.attributes.chips = [{id:'C0',temperature:50+slot*20},{id:'C1',temperature:51+slot*20}];
    states['sensor.map'+slot] = state;
  }
  const root = autoCard(states,{layout:'m60vk2a'}).shadowRoot;
  assert.equal(root.querySelectorAll('.chip.max').length, 2);
  assert.match(root.querySelectorAll('.jump.min')[1].textContent,/70.0°.*U1/);
  assert.match(root.querySelector('.jump.max').textContent,/51.0°.*U2/);
});
