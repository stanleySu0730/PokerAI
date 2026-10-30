const assert = require('node:assert/strict');
const node = require('../pokerai/web/static/node.js');

const flop = {hole:['As','Kh'], board:['Qs','Jh','2d'], position:'IP', pot_bb:6,
  hero_stack_bb:97, opponent_stack_bb:97, hero_commit_bb:0, to_call_bb:0, opponent_action:'auto'};
const initial = {...flop, board:[], hero_stack_bb:99.5, opponent_stack_bb:99,
  hero_commit_bb:0.5, to_call_bb:0.5, pot_bb:1.5};
const fixtures = [];

function check(name, spot, action) {
  const next = node.selectAction(spot, action);
  assert.equal(node.validation(next), null, name);
  assert.equal(next.hero_stack_bb + next.opponent_stack_bb + next.pot_bb, 200, name);
  assert.equal(next.hero_stack_bb + next.hero_commit_bb,
    spot.hero_stack_bb + spot.hero_commit_bb, name);
  fixtures.push({name, payload:next});
  return next;
}

const bet = check('flop bet', flop, 'bet');
assert.equal(bet.to_call_bb, 2);
assert.equal(bet.pot_bb, 8);
assert.equal(bet.opponent_stack_bb, 95);
const resized = node.resizeAction(bet, 0, 4.75);
assert.equal(resized.pot_bb, 10.75);
assert.equal(resized.opponent_stack_bb, 92.25);
assert.equal(node.validation(resized), null);
fixtures.push({name:'decimal bet sizing',payload:resized});
const raise = check('flop raise', flop, 'raise');
assert.equal(raise.hero_commit_bb, 2);
assert.equal(raise.pot_bb, 12);
assert.equal(raise.hero_stack_bb, 95);
assert.equal(raise.opponent_stack_bb, 93);
const checked = check('change bet back to check', bet, 'check');
assert.equal(checked.pot_bb, 6);
assert.equal(checked.opponent_stack_bb, 97);
const allIn = check('flop all-in', flop, 'all_in');
assert.equal(allIn.opponent_stack_bb, 0);
assert.equal(allIn.to_call_bb, 97);
assert.throws(()=>node.selectAction(flop,'call'));
assert.throws(()=>node.selectAction(flop,'none'));
assert.throws(()=>node.selectAction(initial,'bet'));
assert.throws(()=>node.resizeAction(bet,0,100));
assert.ok(node.validation({...bet, opponent_action:'check'}));

for(const board of [[],flop.board,[...flop.board,'9c'],[...flop.board,'9c','4h']]) {
  for(const position of ['IP','OOP']) {
    const spot = board.length ? {...flop,board,position} : position==='IP' ? initial :
      {...initial,position,hero_stack_bb:99,hero_commit_bb:1,to_call_bb:0,pot_bb:2};
    for(const action of node.availableActions(spot)) check(board.length+' cards '+position+' '+action,spot,action);
  }
}

if(process.argv.includes('--fixtures')) process.stdout.write(JSON.stringify(fixtures));
else console.log('Opponent-action node checks passed: '+fixtures.length+' legal fixtures, sizing, chip conservation, and invalid selections.');
