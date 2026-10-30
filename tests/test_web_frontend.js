/* Exercise actual app handlers with a minimal DOM; no browser dependency. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const PokerNode = require('../pokerai/web/static/node.js');
const PokerPlayer = require('../pokerai/web/static/player.js');
const PokerHistory = require('../pokerai/web/static/history.js');

class Element {
  constructor(value='') {
    this.value=value;this.children=[];this.options=[];this.dataset={};this.style={};this.events={};this.attributes={};
    const classes=new Set();
    this.classList={add:name=>classes.add(name),remove:name=>classes.delete(name),contains:name=>classes.has(name),toggle(name,enabled){const on=enabled===undefined?!classes.has(name):enabled;on?classes.add(name):classes.delete(name);return on;}};
  }
  get value(){return this._value;}
  set value(value){this._value=String(value);}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  addEventListener(name,handler){this.events[name]=handler;}
  setAttribute(name,value){this.attributes[name]=value;}
  focus(){this.focused=true;}
  checkValidity(){return this.value===''||Number.isFinite(Number(this.value));}
  fire(name){return this.events[name]();}
}

function createApp(storage=new Map()) {
const html=fs.readFileSync('pokerai/web/static/index.html','utf8');
const elements=new Map([...html.matchAll(/\bid="([^"]+)"/g)].map(match=>[match[1],new Element()]));
assert.equal(elements.size,[...html.matchAll(/\bid="([^"]+)"/g)].length,'HTML IDs must remain unique');
for(const match of html.matchAll(/<input\b([^>]+)>/g)) {
  const id=match[1].match(/\bid="([^"]+)"/)[1];
  elements.get(id).value=match[1].match(/\bvalue="([^"]*)"/)?.[1]||'';
}
for(const match of html.matchAll(/<select\b[^>]*\bid="([^"]+)"[^>]*>([\s\S]*?)<\/select>/g)) {
  const options=[...match[2].matchAll(/<option\b([^>]*)>/g)].map(option=>({
    value:option[1].match(/\bvalue="([^"]*)"/)[1],selected:/\bselected\b/.test(option[1])}));
  elements.get(match[1]).options=options;
  elements.get(match[1]).value=(options.find(option=>option.selected)||options[0])?.value||'';
}
const buttons={street:[],position:[],mode:[]};
for(const match of html.matchAll(/<button\b[^>]*\bdata-(street|position|mode)="([^"]+)"[^>]*>/g)) {
  const button=new Element();button.dataset[match[1]]=match[2];buttons[match[1]].push(button);
}
const document={getElementById:id=>{assert.ok(elements.has(id),'Missing DOM element: '+id);return elements.get(id);},
  createElement:()=>new Element(),createTextNode:text=>({textContent:text}),addEventListener(){},
  querySelectorAll:selector=>buttons[selector.match(/data-(street|position|mode)/)?.[1]]||[],
  querySelector:selector=>selector.startsWith('label')?{textContent:'Amount'}:new Element()};
const context=vm.createContext({document,PokerNode,PokerPlayer,PokerHistory,Intl,console,
  localStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value)},
  setTimeout:()=>0,clearTimeout(){},fetch:()=>new Promise(()=>{})});
vm.runInContext(fs.readFileSync('pokerai/web/static/app.js','utf8'),context);
const run=code=>vm.runInContext(code,context);
return {elements,buttons,storage,context,run};
}
const {elements,buttons,storage,context,run}=createApp();
const choose=action=>{elements.get('opponent-action').value=action;elements.get('opponent-action').fire('change');};
const edit=(id,value)=>{elements.get(id).value=value;elements.get(id).fire('input');};

choose('bet');
assert.equal(run('payload().pot_bb'),8);
assert.equal(run('payload().opponent_stack_bb'),95);
assert.equal(run('payload().opponent_action'),'bet');
elements.get('undo-spot').fire('click');
assert.equal(run('payload().pot_bb'),6);assert.equal(run('payload().opponent_action'),'auto');
elements.get('redo-spot').fire('click');
assert.equal(run('payload().pot_bb'),8);assert.equal(run('payload().opponent_action'),'bet');
edit('to-call','');
edit('to-call','4.75');
assert.equal(run('payload().pot_bb'),10.75,'Incomplete input must not discard the original pot');
assert.equal(run('payload().opponent_stack_bb'),92.25);
run('saveSpot()');
assert.equal(run('saved[0].spot.opponent_action'),'bet');
choose('all_in');
assert.equal(run('payload().opponent_stack_bb'),0);
run('applySpot(saved[0].spot)');
assert.equal(run('payload().opponent_action'),'bet');
assert.equal(run('payload().to_call_bb'),4.75);
run('const legacy={...saved[0].spot};delete legacy.opponent_action;applySpot(legacy)');
assert.equal(run('payload().opponent_action'),'auto','Old saved spots retain automatic inference');
run('setStreet(0)');
buttons.position.find(button=>button.dataset.position==='OOP').fire('click');
choose('call');
assert.equal(run('payload().pot_bb'),2);
assert.equal(run('payload().hero_stack_bb'),99);
choose('raise');
assert.equal(run('payload().pot_bb'),4);
assert.equal(run('payload().opponent_stack_bb'),97);
assert.equal(elements.get('opponent-action').options.find(option=>option.value==='bet').disabled,true);
assert.ok(elements.get('node-preview').children.some(child=>child.textContent==='Opponent raises to 3 BB'));
const action=(id,frequency,label)=>({id,frequency,label,raise_to_bb:id>=2?3: null,amount_bb:id>=2?3:0,ev_bb:0,se_bb:0.1});
context.sampleResult={actions:[action(1,0.5,'Check'),action(2,0.3,'Bet 50% pot'),action(3,0.2,'Bet pot')],
  other_actions:[action(4,0,'All-in')],recommended:1,made_hand:'High card',equity:0.5,pot_odds:0,spr:16,
  pot_bb:6,street:'Flop',history:[],samples:4,search_used:false,elapsed_ms:10,cached:false};
run('renderResult(sampleResult)');
assert.equal(elements.get('legal-count').textContent,'2 selected bet sizes');
assert.equal(elements.get('action-rows').children.length,3);
assert.equal(elements.get('other-actions').hidden,false);
assert.equal(elements.get('other-action-rows').children[0].children[1].textContent,'Not used');
run('renderResult({...sampleResult,poker_sanity:{rules:["preflop_aa_no_fold"]}})');
assert.equal(elements.get('poker-sanity-note').hidden,false);
assert.ok(elements.get('poker-sanity-note').textContent.includes('AA is never folded preflop'));
run('renderResult({...sampleResult,poker_sanity:{rules:["river_unbeatable_no_fold"]}})');
assert.ok(elements.get('poker-sanity-note').textContent.includes('shared nuts can tie'));
run('renderResult(sampleResult)');
assert.equal(elements.get('poker-sanity-note').hidden,true,'Old responses remain compatible with the rule disclosure');
run('renderResult({...sampleResult,blueprint:{used_by_policy:true,source:"heuristic_fallback",reason:"node_support_unavailable"}})');
assert.equal(elements.get('blueprint-note').hidden,false);
assert.ok(elements.get('blueprint-note').textContent.includes('counts are unavailable'));
run('renderResult({...sampleResult,blueprint:{used_by_policy:true,source:"support_weighted_cfr",node_decisions:32,table_weight:0.5}})');
assert.ok(elements.get('blueprint-note').textContent.includes('50% sampled CFR estimate'));
run('renderResult({...sampleResult,blueprint:{used_by_policy:false}})');
assert.equal(elements.get('blueprint-note').hidden,true,'The Neural tab must not imply it uses the baseline component');
assert.equal(elements.get('opponent-range-panel').hidden,true,'Responses without range data remain compatible');
const rangeRanks='AKQJT98765432';
const cells=[...rangeRanks].flatMap((first,row)=>[...rangeRanks].map((second,column)=>({
  hand:row===column?first+second:row<column?first+second+'s':second+first+'o',row,column,
  total_combos:row===column?6:row<column?4:12,available_combos:row===column?6:row<column?4:12,
  blocked_combos:0,sample_count:0,sample_weight:0,sampled_combos:[]})));
Object.assign(cells[0],{available_combos:0,blocked_combos:6});
Object.assign(cells[1],{available_combos:1,blocked_combos:3,sample_count:2,sample_weight:0.5,sampled_combos:[{cards:['Ac','Kc'],count:2,weight:0.5}]});
Object.assign(cells[14],{available_combos:3,blocked_combos:3,sample_count:2,sample_weight:0.5,sampled_combos:[{cards:['Kc','Kd'],count:2,weight:0.5}]});
context.sampleRange={source:'analysis_samples',sample_count:4,unique_combos:2,available_combos:1081,
  blocked_cards:['As','Ah','Ad','Kh','2d'],cells};
run('renderResult({...sampleResult,opponent_range:sampleRange,player_model:{name:"Range regular",confidence:0.5}})');
const grid=elements.get('range-grid');
assert.equal(elements.get('opponent-range-panel').hidden,false);
assert.equal(grid.children.length,169);
assert.ok(elements.get('range-model').textContent.startsWith('Range regular'));
assert.equal(grid.children.filter(button=>button.tabIndex===0).length,1,'The grid has a single keyboard entry point');
assert.ok(grid.children[0].className.includes('blocked'));
assert.equal(grid.children[1].attributes['aria-pressed'],'true');
grid.children[0].fire('click');
assert.ok(elements.get('range-details').children[2].textContent.includes('Every combination is blocked'));
grid.children[28].fire('click');
assert.ok(elements.get('range-details').children[2].textContent.includes('zero sampled weight does not exclude'));
grid.children[14].fire('click');
assert.ok(elements.get('range-details').children[2].children[0].textContent.includes('K♣ K♦ · 2 draws · 50%'));
assert.ok(grid.children[14].attributes['aria-label'].includes('3 of 6 combinations available'));
let prevented=false;
grid.children[14].events.keydown({key:'ArrowDown',preventDefault(){prevented=true;}});
assert.equal(prevented,true);assert.equal(grid.children[27].focused,true);
assert.equal(grid.children[27].attributes['aria-pressed'],'true');
run('renderResult({...sampleResult,opponent_range:sampleRange})');
assert.equal(elements.get('range-grid').children[27].attributes['aria-pressed'],'true','Selection survives cached/tab rerender');
edit('player-name','River regular');
assert.equal(run('payload().opponent'),'custom');
edit('weight-calling_station','70');
edit('weight-overfolder','30');
for(const key of ['balanced','maniac','tight','random'])edit('weight-'+key,'0');
edit('player-strength','65');
assert.equal(run('validation()'),null);
elements.get('save-player').fire('click');
assert.equal(run('players.length'),1);
assert.equal(run('players[0].model.weights.calling_station'),0.7);
assert.equal(run('players[0].model.confidence'),0.65);
assert.equal(JSON.parse(storage.get('supernit.players.v1'))[0].model.name,'River regular');
const playerId=elements.get('saved-players').value;
edit('player-name','Updated regular');elements.get('save-player').fire('click');
assert.equal(run('players.length'),1,'Editing a selected saved player updates it');
elements.get('opponent').value='tight';elements.get('opponent').fire('input');
assert.equal(run('payload().player_model'),undefined,'Presets do not send stale custom assumptions');
elements.get('saved-players').value=playerId;elements.get('saved-players').fire('change');
assert.equal(run('payload().player_model.name'),'Updated regular');
assert.equal(run('payload().player_model.weights.calling_station'),70);
run('saveSpot();applySpot(saved[0].spot)');
assert.equal(run('payload().player_model.confidence'),0.65,'Saved spots carry player assumptions');
edit('weight-calling_station','');assert.ok(run('validation()'));
edit('weight-calling_station','70');
edit('player-name','');assert.ok(run('validation()'));
edit('player-name','Updated regular');
elements.get('saved-players').value=playerId;elements.get('delete-player').fire('click');
assert.equal(run('players.length'),0);
assert.equal(run('payload().player_model.name'),'Updated regular','Deleting a saved player retains the current scenario');
async function checkComparisonHandlers(){
  const first={...context.sampleResult,opponent:'unknown',player_model:{name:'Unknown',confidence:0},cached:false};
  const second={...context.sampleResult,opponent:'custom',player_model:{name:'Updated regular',confidence:0.65},
    actions:[action(1,0.4,'Call'),action(3,0.4,'Raise pot'),action(4,0.2,'All-in')],other_actions:[action(2,0,'Raise 50% pot')],cached:true};
  const before=[...first.actions,...first.other_actions],after=[...second.actions,...second.other_actions];
  const rows=before.map(reference=>{const selected=after.find(item=>item.id===reference.id);return {id:reference.id,label:selected.label,reference,selected,frequency_delta_pp:100*(selected.frequency-reference.frequency),ev_shift_bb:0};});
  context.sampleComparison={reference:first,selected:second,reference_label:'Unknown · mixed prior',selected_label:'Updated regular',
    rows,other_rows:[],policy_mode:'adaptive',samples:4,depth:1,elapsed_ms:15};
  run('state.ready=true;refreshAnalyzeButton()');
  assert.equal(elements.get('compare').disabled,false);
  let posted;
  context.fetch=async(url,options)=>{posted={url,body:JSON.parse(options.body)};return {ok:true,json:async()=>context.sampleComparison};};
  const pending=run('comparePlayer()');
  assert.equal(run('state.busy'),true);assert.equal(elements.get('analyze').disabled,true);assert.equal(elements.get('compare').disabled,true);
  await pending;
  assert.equal(posted.url,'/api/compare');assert.equal(posted.body.player_model.name,'Updated regular');
  assert.equal(run('state.busy'),false);assert.equal(elements.get('comparison-results').hidden,false);
  assert.equal(elements.get('compare-status').textContent,'Comparison ready');
  assert.equal(elements.get('comparison-heading').children[0].children[0].textContent,'Unknown · mixed prior');
  assert.equal(elements.get('comparison-heading').children[1].children[0].textContent,'Updated regular');
  assert.equal(elements.get('comparison-rows').children.length,4);
  const half=elements.get('comparison-rows').children.find(row=>row.children[0].children[0].textContent==='Raise 50% pot');
  assert.equal(half.children[1].children[1].children[0].textContent,'Not used');
  assert.equal(half.children[0].children[1].textContent,'Δ -30 pp');
  assert.equal(run('exportData().comparison.selected_label'),'Updated regular');
  const oldKey=run('state.comparisonKey');
  edit('player-strength','66');
  assert.equal(elements.get('comparison-results').classList.contains('stale'),true);
  assert.equal(run('exportData()'),null,'Changed spots cannot export old analysis');
  run('renderResult(sampleComparison.selected)');
  assert.equal(run('exportData().comparison'),undefined,'Fresh single analysis does not export an older comparison');
  let complete;
  context.fetch=()=>new Promise(resolve=>{complete=resolve;});
  const stale=run('comparePlayer()');
  edit('player-name','In-flight change');
  complete({ok:true,json:async()=>context.sampleComparison});await stale;
  assert.equal(run('state.comparisonKey'),oldKey,'A stale response must not overwrite the comparison');
  assert.equal(elements.get('compare-status').textContent,'Spot changed · compare again');
  assert.equal(run('state.busy'),false);
  context.fetch=async()=>({ok:false,json:async()=>({error:'Comparison test failure'})});
  await run('comparePlayer()');
  assert.equal(elements.get('error').textContent,'Comparison test failure');
  assert.equal(elements.get('compare-status').textContent,'Comparison unavailable');
  assert.equal(elements.get('compare-label').textContent,'Compare vs unknown');
  assert.equal(run('state.busy'),false);
  edit('player-name','');let invalidCalls=0;context.fetch=async()=>{invalidCalls++;};
  await run('comparePlayer()');assert.equal(invalidCalls,0,'Invalid player input is blocked before the request');
  edit('player-name','Current player');elements.get('opponent').value='unknown';elements.get('opponent').fire('input');
  assert.equal(elements.get('compare').disabled,true,'Choose a meaningful player assumption before using the comparison button');
}
function checkHistoryHandlers() {
  context.historyFixture={hole:['As','Kh'],board:['Qs','Jh','2d'],position:'IP',mode:'adaptive',opponent:'custom',opponent_action:'auto',
    pot_bb:6,to_call_bb:0,hero_stack_bb:97,opponent_stack_bb:97,hero_commit_bb:0,seed:7,depth:1,samples:32,
    player_model:{name:'Snapshot player',confidence:0.37,weights:{balanced:0,calling_station:7,overfolder:3,maniac:0,tight:0,random:0}}};
  run('applySpot(historyFixture);studyHistory=new PokerHistory.Journal();recordStudyEdit()');
  const snapshot=()=>JSON.parse(run('JSON.stringify(payload())'));
  const initial=snapshot();
  assert.equal(elements.get('undo-spot').disabled,true);
  edit('weight-calling_station','8');
  elements.get('undo-spot').fire('click');
  assert.deepEqual(snapshot(),initial,'Undo preserves exact raw custom weights, name and strength');
  elements.get('redo-spot').fire('click');assert.equal(run('payload().player_model.weights.calling_station'),8);
  edit('player-name','N');edit('player-name','New name');
  const typed=snapshot(), count=run('studyHistory.entries.length');
  elements.get('undo-spot').fire('click');assert.equal(run('payload().player_model.name'),'Snapshot player','Typing in one field is grouped');
  elements.get('redo-spot').fire('click');assert.deepEqual(snapshot(),typed);
  run('clearSlot()');assert.ok(run('validation()'));
  assert.ok(elements.get('history-status').textContent.includes('Incomplete edit'));
  assert.equal(elements.get('redo-spot').disabled,true);
  elements.get('undo-spot').fire('click');assert.deepEqual(snapshot(),typed,'Undo a cleared card restores the last complete spot');
  assert.equal(run('studyHistory.entries.length'),count,'An invalid draft does not add a snapshot');
  choose('bet');edit('to-call','4.75');
  const bet=snapshot();assert.equal(bet.pot_bb,10.75);assert.equal(bet.opponent_stack_bb,92.25);
  edit('to-call','');elements.get('undo-spot').fire('click');assert.deepEqual(snapshot(),bet,'Undo restores a blank amount draft');
  elements.get('undo-spot').fire('click');assert.equal(run('payload().to_call_bb'),2);
  edit('to-call','3');assert.equal(run('payload().pot_bb'),9);assert.equal(run('payload().opponent_stack_bb'),94,'Resizing after undo must use the restored node, without chip drift');
  assert.equal(elements.get('redo-spot').disabled,true,'New sizing removes the redo branch');
  run('renderResult(sampleResult);renderComparison(sampleComparison)');
  elements.get('undo-spot').fire('click');elements.get('redo-spot').fire('click');
  assert.equal(run('exportData()'),null,'Returning to an identical payload does not revive old analysis exports');
  assert.equal(elements.get('export').disabled,true);
  assert.equal(elements.get('comparison-results').classList.contains('stale'),true,'Restoration requires a fresh comparison');
  const beforeReload=snapshot(), cursor=run('studyHistory.cursor');
  const reloaded=createApp(new Map(storage));
  assert.deepEqual(JSON.parse(reloaded.run('JSON.stringify(payload())')),beforeReload);
  assert.equal(reloaded.run('studyHistory.cursor'),cursor,'Reload preserves the history cursor and assumptions');
  assert.equal(reloaded.run('studyHistory.entries.length'),run('studyHistory.entries.length'));
  edit('to-call','');
  const draftReload=createApp(new Map(storage));
  assert.deepEqual(JSON.parse(draftReload.run('JSON.stringify(payload())')),beforeReload,'Reload retains the last valid amounts instead of converting a blank draft to zero');
  elements.get('undo-spot').fire('click');assert.deepEqual(snapshot(),beforeReload);
  reloaded.elements.get('study-history').value='0';reloaded.elements.get('study-history').fire('change');
  assert.deepEqual(JSON.parse(reloaded.run('JSON.stringify(payload())')),initial,'History selector restores the original player snapshot');
  reloaded.elements.get('redo-spot').fire('click');assert.equal(reloaded.run('payload().player_model.weights.calling_station'),8);
  const stored=JSON.parse(storage.get('supernit.history.v1'));stored.entries[0].spot.hole=['As','As'];
  const damagedStorage=new Map(storage);damagedStorage.set('supernit.history.v1',JSON.stringify(stored));
  const damaged=createApp(damagedStorage);
  assert.equal(damaged.run('studyHistory.entries.length'),1,'Invalid stored cards reset history without blocking the current spot');
  for(const invalid of [{seed:-1},{depth:99},{opponent:'invalid'},{player_model:null},{pot_bb:-1},{extra:'unknown field'}]) {
    context.invalidHistorySpot={...initial,...invalid};assert.equal(run('validHistorySpot(invalidHistorySpot)'),false);
  }
  run('setStreet(0)');const preflop=snapshot();
  run('setStreet(1)');assert.ok(run('validation()'));
  elements.get('undo-spot').fire('click');assert.deepEqual(snapshot(),preflop,'Incomplete street navigation can be undone');
  assert.equal(run('payload().hero_stack_bb'),99.5,'100BB/player preflop defaults are retained');
  context.localStorage.setItem=()=>{throw Error('Storage disabled');};
  edit('seed','8');assert.ok(elements.get('history-status').textContent.includes('memory only'));
  elements.get('undo-spot').fire('click');assert.equal(run('payload().seed'),7,'Undo still works when browser storage is unavailable');
}
checkComparisonHandlers().then(()=>{checkHistoryHandlers();console.log('App handler checks passed: node/player/range/comparison workflows; history restoration, player snapshots, chip accounting, reload, drafts and stale exports.');}).catch(error=>{console.error(error);process.exitCode=1;});
