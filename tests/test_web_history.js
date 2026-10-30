const assert = require('node:assert/strict');
const {Journal} = require('../pokerai/web/static/history.js');
const spot = value => ({value, player_model: {weights: {tight: 7, maniac: 3}}});
const journal = new Journal(null, p => Number.isInteger(p?.value), 3);
const original = spot(0);journal.record(original, 'Start');original.player_model.weights.tight = 99;
assert.equal(journal.current().player_model.weights.tight, 7, 'Input snapshots must be independent');
const current = journal.current();current.player_model.weights.tight = 42;
assert.equal(journal.current().player_model.weights.tight, 7, 'Restoration must not expose mutable stored snapshots');
assert.equal(journal.canUndo(spot(0)), false);
assert.equal(journal.record(spot(0), 'Duplicate'), false);
journal.record(spot(1), 'Typing', 'amount');journal.record(spot(12), 'Typing', 'amount');
assert.equal(journal.entries.length, 2, 'Consecutive typing is one edit');
assert.equal(journal.undo(spot(12)).value, 0);
assert.equal(journal.redo(spot(0)).value, 12);
journal.record(spot(13), 'Separate edit', 'amount');
assert.equal(journal.entries.length, 3, 'Navigation ends a typing group');
assert.equal(journal.undo(null).value, 13, 'Undo an incomplete draft restores the current valid snapshot first');
assert.equal(journal.canRedo(null), false);
assert.equal(journal.undo(spot(13)).value, 12);
journal.record(spot(20), 'Branch');
assert.equal(journal.canRedo(spot(20)), false, 'A new edit discards the old redo branch');
assert.equal(journal.entries.some(entry => entry.spot.value === 13), false);
journal.record(spot(30), 'Limit');assert.equal(journal.entries.length, 3);
assert.equal(journal.entries[0].spot.value, 12, 'The oldest edit expires at the bound');
assert.equal(journal.move(0).value, 12);assert.equal(journal.move(-1), null);
assert.equal(journal.move(1.2), null);assert.equal(journal.move(99), null);
const stored = journal.serialize();
const restored = new Journal(JSON.parse(JSON.stringify(stored)), p => Number.isInteger(p?.value), 3);
assert.equal(restored.cursor, 0);assert.equal(restored.redo(spot(12)).value, 20);
stored.entries[0].spot.value = 999;
assert.equal(journal.entries[0].spot.value, 12, 'Serialization cannot mutate the journal');
for(const bad of [null, {}, {version:2,entries:[],cursor:0},
  {version:1,entries:[{spot:spot(1),label:'OK'}],cursor:4},
  {version:1,entries:[{spot:{value:'bad'},label:'OK'}],cursor:0},
  {version:1,entries:[null],cursor:0},
  {version:1,entries:[{spot:spot(1),label:'x'.repeat(101)}],cursor:0}]) {
  assert.equal(new Journal(bad, p => Number.isInteger(p?.value)).entries.length, 0, 'Damaged/unsupported history is ignored');
}
assert.equal(new Journal(journal.serialize(), () => {throw Error('bad storage');}).entries.length, 0);
const reverted = new Journal();reverted.record(spot(1),'Start');
reverted.record(spot(12),'Typing','amount');reverted.record(spot(1),'Typing','amount');
assert.equal(reverted.entries.length,1,'Typing back to the original value does not leave an empty undo step');
assert.equal(reverted.canUndo(spot(1)),false);
console.log('Study journal checks passed: snapshots, typing groups, draft undo, redo branches, bounds, persistence and damaged storage.');
