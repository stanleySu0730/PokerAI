'use strict';
const $ = id => document.getElementById(id);
const ranks = ['A','K','Q','J','T','9','8','7','6','5','4','3','2'];
const suits = ['s','h','d','c'];
const suitGlyph = {s:'♠',h:'♥',d:'♦',c:'♣'};
const suitName = {s:'spades',h:'hearts',d:'diamonds',c:'clubs'};
const rankName = {A:'Ace',K:'King',Q:'Queen',J:'Jack',T:'Ten'};
const boardCounts = [0,3,4,5];
const streetNames = ['Preflop','Flop','Turn','River'];
const fieldMap = {pot_bb:'pot',to_call_bb:'to-call',hero_stack_bb:'hero-stack',opponent_stack_bb:'opponent-stack',hero_commit_bb:'committed',seed:'seed',depth:'depth',samples:'quality'};
const state = {hole:['As','Kh'],board:['Qs','Jh','2d',null,null],street:1,position:'IP',mode:'adaptive',active:{type:'hole',index:0},busy:false,ready:false,result:null,resultKey:null,comparison:null,comparisonKey:null};
let toastTimer;
let previousNodePayload = null;
let studyHistory = null;
let restoringStudy = false;
let historyStored = false;
function node(tag, className, text) {const n=document.createElement(tag);if(className)n.className=className;if(text!==undefined)n.textContent=text;return n;}
function fmt(n,digits=2) {return new Intl.NumberFormat('en-US',{maximumFractionDigits:digits}).format(n);}
function percent(n) {return fmt(n*100,1)+'%';}
function signed(n) {return (n>0?'+':'')+fmt(n,2);}
function storageRead(key,fallback) {try{return JSON.parse(localStorage.getItem(key))??fallback;}catch{return fallback;}}
function storageWrite(key,value) {try{localStorage.setItem(key,JSON.stringify(value));return true;}catch{return false;/* Browsing with storage disabled still supports analysis. */}}
let saved=storageRead('pokerai.saved.v1',[]);if(!Array.isArray(saved))saved=[];
let players=storageRead('supernit.players.v1',[]);
players=Array.isArray(players)?players.slice(0,20).flatMap(item=>{try{return typeof item.id==='string'?[{id:item.id,model:PokerPlayer.normalize(item.model)}]:[];}catch{return [];}}):[];
function readPlayer() {
  const number=id=>$(id).value.trim()===''?null:Number($(id).value);
  const strength=number('player-strength');
  return {name:$('player-name').value,weights:Object.fromEntries(PokerPlayer.styles.map(key=>[key,number('weight-'+key)])),confidence:strength===null?null:strength/100};
}
function fillPlayer(model) {
  $('player-name').value=model.name;
  for(const key of PokerPlayer.styles)$('weight-'+key).value=String(model.weights[key]);
  $('player-strength').value=String(model.confidence*100);
}
function renderPlayers(selected='') {
  const entries=[node('option','','New player'),...players.map(item=>{const option=node('option','',item.model.name);option.value=item.id;return option;})];
  entries[0].value='';$('saved-players').replaceChildren(...entries);$('saved-players').value=selected;
  $('delete-player').disabled=!selected;
}
function updatePlayerSummary() {
  try {
    const spec=PokerPlayer.normalize(readPlayer());
    $('player-weights').textContent=PokerPlayer.styles.filter(key=>spec.weights[key]>0).map(key=>key.replaceAll('_',' ')+': '+percent(spec.weights[key])).join(' · ');
    $('player-summary').textContent=$('opponent').value==='custom'?spec.name+' · manual model':$('opponent').value.replaceAll('_',' ')+' · preset';
  }catch(error){$('player-weights').textContent=error.message;$('player-summary').textContent='Complete the player model';}
}
function selectProfile() {
  if($('opponent').value!=='custom'){fillPlayer(PokerPlayer.preset($('opponent').value));renderPlayers();}
  else $('player-editor').open=true;
  invalidate();
}
function savePlayer() {
  try {
    const model=PokerPlayer.normalize(readPlayer()),selected=$('saved-players').value;
    if(!selected&&players.length>=20)throw Error('Delete a saved player before adding another (20 maximum).');
    const id=selected||String(Date.now())+'-'+Math.random().toString(36).slice(2,8);
    players=players.filter(item=>item.id!==id);players.push({id,model});
    storageWrite('supernit.players.v1',players);renderPlayers(id);$('opponent').value='custom';invalidate();toast('Player saved in this browser');
  }catch(error){showError(error.message);}
}
function loadPlayer() {
  const item=players.find(player=>player.id===$('saved-players').value);
  if(item){fillPlayer({...item.model,weights:Object.fromEntries(PokerPlayer.styles.map(key=>[key,item.model.weights[key]*100]))});$('opponent').value='custom';}
  $('delete-player').disabled=!item;invalidate();
}
function deletePlayer() {
  const id=$('saved-players').value;if(!id)return;
  players=players.filter(item=>item.id!==id);storageWrite('supernit.players.v1',players);renderPlayers();invalidate();toast('Saved player deleted; current assumptions retained');
}
function toast(text) {$('toast').textContent=text;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,2800);}
function hideError() {$('error').hidden=true;}
function showError(text) {$('error').textContent=text;$('error').hidden=false;}
function payload() {const p={hole:[...state.hole],board:state.board.slice(0,boardCounts[state.street]),position:state.position,mode:state.mode,opponent:$('opponent').value,opponent_action:$('opponent-action').value};for(const [key,id] of Object.entries(fieldMap))p[key]=Number($(id).value);if(p.opponent==='custom')p.player_model=readPlayer();return p;}
function selectedCard() {return state[state.active.type][state.active.index];}
function selectionLabel() {return state.active.type==='hole'?'your '+(state.active.index===0?'first':'second')+' card':['the first flop card','the second flop card','the third flop card','the turn','the river'][state.active.index];}
function validCard(code) {return typeof code==='string'&&/^[AKQJT2-9][shdc]$/.test(code);}
function validation() {
  if(!state.hole.every(validCard))return 'Select both of your hole cards.';
  if(!state.board.slice(0,boardCounts[state.street]).every(validCard))return 'Complete the '+streetNames[state.street].toLowerCase()+' board.';
  const all=[...state.hole,...state.board.slice(0,boardCounts[state.street])];if(new Set(all).size!==all.length)return 'A card cannot be selected twice.';
  for(const id of Object.values(fieldMap)){const input=$(id);const label=document.querySelector(`label[for="${id}"]`)?.textContent||id;if(!input.value.trim())return 'Enter the '+label+' value.';if(!input.checkValidity()||!Number.isFinite(Number(input.value)))return 'Check the '+label+' value.';}
  const p=payload();if(p.pot_bb<2*p.hero_commit_bb+p.to_call_bb-1e-8)return 'The current pot must include your bet and the opponent’s bet.';
  if(p.opponent==='custom'){try{PokerPlayer.normalize(p.player_model);}catch(error){return error.message;}}
  return PokerNode.validation(p);
}
function updateNodePreview() {
  const p=payload(), allowed=PokerNode.availableActions(p);
  for(const option of $('opponent-action').options)option.disabled=!allowed.includes(option.value);
  const error=PokerNode.validation(p);
  $('node-help').textContent=error||'Selecting an action updates pot and stacks. Adjust Amount to call for sizing; use Your bet for raises. Earlier streets are unspecified.';
  $('node-help').classList.toggle('invalid',Boolean(error));
  $('node-preview').replaceChildren(node('span','line-chip',streetNames[state.street]),node('span','line-arrow','→'),node('span','line-chip',PokerNode.describe(p)),node('span','line-arrow','→'),node('span','line-chip','Your decision'));
}
function applyNodeAmounts(p) {
  for(const key of ['pot_bb','hero_stack_bb','opponent_stack_bb','hero_commit_bb','to_call_bb'])$(fieldMap[key]).value=String(p[key]);
}
function completeNodeAmounts() {
  return ['pot','hero-stack','opponent-stack','committed','to-call'].every(id=>$(id).value.trim()&&$(id).checkValidity());
}
function rememberNodeAmounts() {
  const p=payload();
  if(completeNodeAmounts()&&p.pot_bb>=2*p.hero_commit_bb+p.to_call_bb-1e-8&&!PokerNode.validation(p))previousNodePayload=p;
}
function selectOpponentAction() {
  try {if(!completeNodeAmounts())throw Error('Complete the node amounts before selecting an action.');applyNodeAmounts(PokerNode.selectAction(payload(),$('opponent-action').value));syncPreflopPot();invalidate();}
  catch(error){invalidate();showError(error.message);}
}
function editNodeAmount(id) {
  let error=null;
  if(['to-call','committed'].includes(id)&&$('opponent-action').value!=='auto'&&previousNodePayload&&$(id).value.trim()&&$(id).checkValidity()){
    try{applyNodeAmounts(PokerNode.resizeAction(previousNodePayload,Number($('committed').value),Number($('to-call').value)));}
    catch(problem){error=problem.message;}
  }
  syncPreflopPot();invalidate(id);if(error)showError(error);
}
function refreshAnalyzeButton() {const disabled=state.busy||!state.ready||Boolean(validation());$('analyze').disabled=disabled;$('compare').disabled=disabled||$('opponent').value==='unknown';}
function refreshComparisonState() {
  if(!state.comparison)return;
  const stale=state.comparisonKey!==JSON.stringify(payload());
  $('comparison-results').classList.toggle('stale',stale);$('compare-status').textContent=stale?'Spot changed · compare again':'Comparison ready';
}
function validHistorySpot(p) {
  try {
    if(!p||!Array.isArray(p.hole)||p.hole.length!==2||!Array.isArray(p.board)||!boardCounts.includes(p.board.length))return false;
    const keys=['hole','board','position','mode','opponent','opponent_action',...Object.keys(fieldMap),...(p.opponent==='custom'?['player_model']:[])];
    if(Object.keys(p).sort().join(',')!==keys.sort().join(','))return false;
    const cards=[...p.hole,...p.board];if(!cards.every(validCard)||new Set(cards).size!==cards.length)return false;
    if(!['IP','OOP'].includes(p.position)||!['adaptive','neural','blueprint'].includes(p.mode)||!['unknown','custom',...PokerPlayer.styles].includes(p.opponent)||!PokerNode.actions.includes(p.opponent_action))return false;
    const bounds={pot_bb:[0.01,4000],hero_stack_bb:[0.01,2000],opponent_stack_bb:[0,2000],hero_commit_bb:[0,2000],to_call_bb:[0,2000],seed:[0,2147483647]};
    if(!Object.entries(bounds).every(([key,[low,high]])=>Number.isFinite(p[key])&&p[key]>=low&&p[key]<=high))return false;
    if(!Number.isInteger(p.seed)||![1,2].includes(p.depth)||![8,32,64].includes(p.samples))return false;
    if(p.opponent==='custom')PokerPlayer.normalize(p.player_model);
    return p.pot_bb>=2*p.hero_commit_bb+p.to_call_bb-1e-8&&!PokerNode.validation(p);
  }catch{return false;}
}
function historyLabel(before,p) {
  if(!before)return 'Starting spot';
  if(before.board.length!==p.board.length)return 'Betting street';
  if(JSON.stringify([before.hole,before.board])!==JSON.stringify([p.hole,p.board]))return 'Cards';
  if(before.position!==p.position)return 'Position';
  if(before.opponent!==p.opponent||JSON.stringify(before.player_model)!==JSON.stringify(p.player_model))return 'Player assumptions';
  if(before.opponent_action!==p.opponent_action)return 'Opponent action';
  if(before.mode!==p.mode)return 'Policy tab';
  if(['samples','depth','seed'].some(key=>before[key]!==p[key]))return 'Analysis settings';
  return 'Node amounts';
}
function historySpot() {return validation()?null:payload();}
function renderStudyHistory() {
  if(!studyHistory)return;
  const current=historySpot(),draft=!studyHistory.matches(current);
  $('undo-spot').disabled=!studyHistory.canUndo(current);$('redo-spot').disabled=!studyHistory.canRedo(current);
  const options=studyHistory.entries.map((entry,index)=>{
    const p=entry.spot,player=p.player_model?.name||p.opponent.replaceAll('_',' ');
    const option=node('option','',(index+1)+'. '+entry.label+' · '+streetNames[boardCounts.indexOf(p.board.length)]+' · '+p.hole.join(' ')+' · '+p.position+' · '+fmt(p.pot_bb)+' BB · '+player);
    option.value=String(index);return option;
  });
  if(draft){const option=node('option','','Unsaved draft · Undo restores the last valid edit');option.value='';options.unshift(option);}
  $('study-history').replaceChildren(...options);$('study-history').value=draft?'':String(studyHistory.cursor);$('study-history').disabled=!studyHistory.entries.length;
  const status=draft?'Incomplete edit · '+studyHistory.entries.length+' complete study edits':'Edit '+(studyHistory.cursor+1)+' of '+studyHistory.entries.length;
  $('history-status').textContent=status+' · '+(historyStored?'saved in this browser':'memory only · browser storage unavailable');
}
function recordStudyEdit(mergeKey=null) {
  if(!studyHistory)return;
  const p=historySpot();if(p){historyStored=storageWrite('pokerai.last.v1',p);if(!restoringStudy)studyHistory.record(p,historyLabel(studyHistory.current(),p),mergeKey);}
  historyStored=storageWrite('supernit.history.v1',studyHistory.serialize())&&historyStored;renderStudyHistory();
}
function restoreStudySpot(spot) {
  if(!spot)return;
  restoringStudy=true;
  try {
    // Results are not history snapshots: restoring inputs requires fresh analysis.
    state.resultKey=null;state.comparisonKey=null;previousNodePayload=null;applySpot(spot);
  }catch(error){showError(error.message);}
  finally{restoringStudy=false;renderStudyHistory();}
}
function invalidate(mergeKey=null) {
  hideError();if(state.result){document.querySelector('.analysis-column').classList.add('changed');$('result-status').className='result-status stale';$('result-status').textContent='Spot changed';$('export').disabled=true;}
  else{$('result-status').textContent='Ready to analyze';}
  updatePlayerSummary();updateNodePreview();refreshAnalyzeButton();refreshComparisonState();rememberNodeAmounts();recordStudyEdit(mergeKey);
}
function syncPreflopPot() {if(state.street===0)$('pot').value=fmt(2*Number($('committed').value)+Number($('to-call').value)).replaceAll(',','');$('pot').readOnly=state.street===0;}
function setStreet(street) {
  $('opponent-action').value='auto';
  const old=state.street;state.street=street;for(let i=boardCounts[street];i<5;i++)state.board[i]=null;
  if(street===0&&old!==0){$('committed').value=state.position==='IP'?'0.5':'1';$('to-call').value=state.position==='IP'?'0.5':'0';$('hero-stack').value=state.position==='IP'?'99.5':'99';$('opponent-stack').value='99';state.active={type:'hole',index:0};}
  if(street!==0&&old===0){$('pot').value='6';$('to-call').value='0';$('committed').value='0';$('hero-stack').value='97';$('opponent-stack').value='97';state.active={type:'board',index:0};}
  if(state.active.type==='board'&&state.active.index>=boardCounts[street])state.active={type:'hole',index:0};
  syncPreflopPot();renderCards();invalidate();
}
function selectSlot(type,index) {
  if(type==='board'&&index>=boardCounts[state.street])setStreet(index<3?1:index===3?2:3);
  state.active={type,index};renderCards();
}
function nextSlot() {
  const slots=[{type:'hole',index:0},{type:'hole',index:1},...Array.from({length:boardCounts[state.street]},(_,index)=>({type:'board',index}))];
  const current=slots.findIndex(s=>s.type===state.active.type&&s.index===state.active.index);
  const empty=slots.find((s,i)=>i>current&&!state[s.type][s.index])||slots.find(s=>!state[s.type][s.index]);
  if(empty)state.active=empty;else state.active=slots[(current+1)%slots.length];
}
function assignCard(code) {
  const used=[...state.hole,...state.board.slice(0,boardCounts[state.street])];if(used.includes(code)&&selectedCard()!==code)return;
  state[state.active.type][state.active.index]=code;nextSlot();renderCards();invalidate();
}
function clearSlot() {state[state.active.type][state.active.index]=null;renderCards();invalidate();}
function makeSlot(type,index,label) {
  const wrap=node('div','slot-wrap');const button=node('button','card-slot');const code=state[type][index];
  button.type='button';button.dataset.slot=type+'-'+index;button.setAttribute('aria-label',label+(code?': '+(rankName[code[0]]||code[0])+' of '+suitName[code[1]]:': empty'));
  if(state.active.type===type&&state.active.index===index)button.classList.add('active');
  if(type==='board'&&index>=boardCounts[state.street])button.classList.add('inactive');
  if(code){button.classList.add('suit-'+code[1]);button.append(node('span','rank',code[0]==='T'?'10':code[0]),node('span','suit',suitGlyph[code[1]]));}
  else button.append(node('span','empty-plus','＋'));
  button.addEventListener('click',()=>selectSlot(type,index));wrap.append(button,node('span','slot-label',label));return wrap;
}
function renderCards() {
  $('hole-slots').replaceChildren(makeSlot('hole',0,'CARD 1'),makeSlot('hole',1,'CARD 2'));
  $('board-slots').replaceChildren(...['FLOP','FLOP','FLOP','TURN','RIVER'].map((l,i)=>makeSlot('board',i,l)));
  $('editing-label').textContent='Editing '+selectionLabel();$('hand-name').textContent=state.hole.every(validCard)?state.hole.map(c=>c[0]).join('')+(state.hole[0][1]===state.hole[1][1]?'s':'o'):'';
  if(state.hole.every(validCard)&&state.hole[0][0]===state.hole[1][0])$('hand-name').textContent=state.hole[0][0]+state.hole[1][0];
  for(const b of document.querySelectorAll('[data-street]')){const selected=Number(b.dataset.street)===state.street;b.classList.toggle('selected',selected);b.setAttribute('aria-pressed',selected);}
  for(const b of document.querySelectorAll('[data-position]')){const selected=b.dataset.position===state.position;b.classList.toggle('selected',selected);b.setAttribute('aria-pressed',selected);}
  for(const b of document.querySelectorAll('[data-mode]')){const selected=b.dataset.mode===state.mode;b.classList.toggle('selected',selected);b.setAttribute('aria-pressed',selected);}
  const selected=[...state.hole,...state.board.slice(0,boardCounts[state.street])].filter(Boolean);$('card-count').textContent=selected.length+' cards selected';
  const buttons=[];
  for(const suit of suits)for(const rank of ranks){const code=rank+suit;const b=node('button','deck-card suit-'+suit);b.type='button';b.dataset.card=code;b.setAttribute('aria-label',(rankName[rank]||rank)+' of '+suitName[suit]);b.title=(rankName[rank]||rank)+' of '+suitName[suit];b.disabled=selected.includes(code)&&selectedCard()!==code;if(selectedCard()===code)b.classList.add('selected-card');b.append(node('span','deck-rank',rank==='T'?'10':rank),node('span','deck-suit',suitGlyph[suit]));b.addEventListener('click',event=>{const keyboard=event.detail===0;assignCard(code);if(keyboard)document.querySelector(`[data-slot="${state.active.type}-${state.active.index}"]`)?.focus();});buttons.push(b);}
  $('deck-grid').replaceChildren(...buttons);refreshAnalyzeButton();
}
function applySpot(spot) {
  if(!spot||!Array.isArray(spot.hole)||spot.hole.length!==2||!Array.isArray(spot.board)||!boardCounts.includes(spot.board.length)||!spot.hole.every(c=>c===null||validCard(c))||!spot.board.every(c=>c===null||validCard(c)))throw Error('Invalid saved spot');
  const player=spot.opponent==='custom'?PokerPlayer.normalize(spot.player_model):PokerPlayer.preset(spot.opponent||'unknown');
  state.hole=[...spot.hole];state.street=boardCounts.indexOf(spot.board.length);state.board=[...spot.board,...Array(5-spot.board.length).fill(null)];state.position=spot.position==='OOP'?'OOP':'IP';state.mode=['adaptive','neural','blueprint'].includes(spot.mode)?spot.mode:'adaptive';state.active={type:'hole',index:0};
  for(const [key,id] of Object.entries(fieldMap))if(Number.isFinite(spot[key]))$(id).value=spot[key];
  if([...$('opponent').options].some(o=>o.value===spot.opponent))$('opponent').value=spot.opponent;
  else $('opponent').value='unknown';
  // Validate above, then retain exact entered weights for snapshot/request identity.
  fillPlayer(spot.opponent==='custom'?spot.player_model:player);renderPlayers();
  $('opponent-action').value=PokerNode.actions.includes(spot.opponent_action)?spot.opponent_action:'auto';
  syncPreflopPot();renderCards();invalidate();
}
function renderSaved() {
  $('saved-count').textContent=saved.length;$('saved-spots').replaceChildren();
  if(!saved.length){$('saved-spots').append(node('p','saved-empty','Save a spot to revisit it. Your collection stays in this browser.'));return;}
  for(const item of saved){if(!item?.spot)continue;const row=node('div','saved-item');const open=node('button','saved-open');const title=(item.spot.hole||[]).filter(Boolean).join(' ')||'Untitled spot';open.append(node('span','saved-title',title+' · '+streetNames[boardCounts.indexOf(item.spot.board?.length)]),node('span','saved-subtitle',fmt(item.spot.pot_bb)+' BB pot · '+item.spot.position));open.addEventListener('click',()=>{try{applySpot(item.spot);toast('Saved spot loaded');}catch{toast('This saved spot cannot be loaded');}});const remove=node('button','saved-remove','×');remove.setAttribute('aria-label','Remove saved spot '+title);remove.addEventListener('click',()=>{saved=saved.filter(s=>s.id!==item.id);storageWrite('pokerai.saved.v1',saved);renderSaved();});row.append(open,remove);$('saved-spots').append(row);}
}
function saveSpot() {const error=validation();if(error){showError(error);return;}const spot=payload();const same=saved.find(s=>JSON.stringify(s.spot)===JSON.stringify(spot));if(!same){saved.unshift({id:String(Date.now()),spot});saved=saved.slice(0,10);storageWrite('pokerai.saved.v1',saved);renderSaved();}toast('Spot saved in this browser');}
function makeActionRow(action,selected=true) {
  const row=node('div','action-row');const title=node('div','action-title');title.append(node('span','action-swatch color-'+action.id));
  const names=node('div');names.append(node('span','action-label',action.label));
  if(action.raise_to_bb!==null)names.append(node('span','action-amount','to '+fmt(action.raise_to_bb,3)+' BB'));
  else if(action.id===1&&action.amount_bb)names.append(node('span','action-amount',fmt(action.amount_bb)+' BB to call'));
  title.append(names);const ev=node('div','action-value',signed(action.ev_bb)+' BB');ev.append(node('small','', '± '+fmt(action.se_bb)+' BB'));
  row.append(title,node('div','action-frequency',selected?percent(action.frequency):'Not used'),ev);return row;
}
let selectedRangeHand=null;
function selectRangeCell(range,cell) {
  selectedRangeHand=cell.hand;
  for(const button of $('range-grid').children){const selected=button.dataset.hand===cell.hand;button.classList.toggle('selected',selected);button.setAttribute('aria-pressed',String(selected));button.tabIndex=selected?0:-1;}
  const heading=node('strong','',cell.hand+' · '+percent(cell.sample_weight)+' of draws');
  const availability=node('p','',cell.available_combos+' of '+cell.total_combos+' combinations available · '+cell.sample_count+' / '+range.sample_count+' draws');
  const detail=node('div','range-combos');
  if(!cell.available_combos)detail.textContent='Every combination is blocked by your cards or the board.';
  else if(!cell.sample_count)detail.textContent='Not drawn in these samples. Possible combinations remain; zero sampled weight does not exclude this hand.';
  else for(const combo of cell.sampled_combos){const cards=combo.cards.map(c=>c[0]+suitGlyph[c[1]]).join(' ');detail.append(node('span','line-chip',cards+' · '+combo.count+' draw'+(combo.count===1?'':'s')+' · '+percent(combo.weight)));}
  $('range-details').replaceChildren(heading,availability,detail);
}
function navigateRange(event,range,index) {
  const shift={ArrowLeft:-1,ArrowRight:1,ArrowUp:-13,ArrowDown:13}[event.key];
  if(shift===undefined)return;
  event.preventDefault();const next=Math.max(0,Math.min(range.cells.length-1,index+shift));
  selectRangeCell(range,range.cells[next]);$('range-grid').children[next].focus();
}
function renderOpponentRange(range) {
  $('opponent-range-panel').hidden=!range;
  if(!range){$('range-grid').replaceChildren();return;}
  $('range-model').textContent=(state.result?.player_model?.name||'Assumed opponent')+' · sampled from manual style assumptions';
  $('range-summary').textContent=range.sample_count+' draws · '+range.unique_combos+' distinct combinations · '+range.available_combos+' possible combinations after blockers';
  $('range-blockers').textContent='Blocked cards: '+range.blocked_cards.map(c=>c[0]+suitGlyph[c[1]]).join(' ');
  const maximum=Math.max(1,...range.cells.map(cell=>cell.sample_count));
  const buttons=range.cells.map((cell,index)=>{
    const heat=!cell.available_combos?'blocked':cell.sample_count?'sampled heat-'+Math.ceil(3*cell.sample_count/maximum):'unsampled';
    const button=node('button','range-cell '+heat,cell.hand);button.type='button';button.dataset.hand=cell.hand;
    const description=cell.hand+': '+percent(cell.sample_weight)+' of draws ('+cell.sample_count+'/'+range.sample_count+'); '+cell.available_combos+' of '+cell.total_combos+' combinations available'+(!cell.available_combos?' · fully blocked':'');
    button.title=description;button.setAttribute('aria-label',description);
    button.addEventListener('click',()=>selectRangeCell(range,cell));button.addEventListener('keydown',event=>navigateRange(event,range,index));return button;
  });
  $('range-grid').replaceChildren(...buttons);
  const selected=range.cells.find(cell=>cell.hand===selectedRangeHand)||range.cells.reduce((best,cell)=>cell.sample_count>best.sample_count?cell:best,range.cells[0]);
  selectRangeCell(range,selected);
}
function comparisonRow(row) {
  const element=node('div','comparison-row'),header=node('div','comparison-row-heading');
  header.append(node('strong','',row.label),node('span','', 'Δ '+signed(row.frequency_delta_pp)+' pp'));
  const columns=node('div','comparison-columns');
  for(const action of [row.reference,row.selected]){
    const column=node('div','comparison-value');
    column.append(node('strong','',action.id>=2&&action.frequency===0?'Not used':percent(action.frequency)),node('span','',signed(action.ev_bb)+' BB ± '+fmt(action.se_bb)+' BB'));
    columns.append(column);
  }
  element.append(header,columns);return element;
}
function renderComparison(result,key=JSON.stringify(payload())) {
  state.comparison=result;state.comparisonKey=key;$('comparison-results').hidden=false;
  const mode={adaptive:'Adaptive',neural:'Neural',blueprint:'Baseline'}[result.policy_mode];
  const headings=[[result.reference_label,result.reference],[result.selected_label,result.selected]].map(([label,data])=>{
    const heading=node('div');heading.append(node('strong','',label),node('span','',mode+' · '+percent(data.player_model.confidence)+' assumption strength'),node('span','',percent(data.equity)+' sampled equity'));return heading;
  });
  $('comparison-heading').replaceChildren(...headings);$('comparison-rows').replaceChildren(...result.rows.map(comparisonRow));
  const other=result.other_rows||[];$('comparison-other').hidden=!other.length;$('comparison-other-rows').replaceChildren(...other.map(comparisonRow));
  const reused=[result.reference,result.selected].filter(data=>data.cached).length;
  $('comparison-meta').textContent=result.samples+' EV draws per model · lookahead setting '+result.depth+' · '+fmt(result.elapsed_ms)+' ms · '+reused+'/2 results cached. Δ is selected minus unknown in percentage points.';
  refreshComparisonState();
}
async function comparePlayer() {
  if(state.busy)return;const error=validation();if(error){showError(error);return;}
  if(!state.ready){showError('Start the local SUPERNIT Academy server before comparing.');return;}
  hideError();const request=payload(),key=JSON.stringify(request);state.busy=true;$('compare-label').textContent='Comparing…';$('compare-status').textContent='Comparing assumptions';refreshAnalyzeButton();
  try{
    const response=await fetch('/api/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
    const result=await response.json();if(!response.ok)throw Error(result.error||'Comparison failed');
    if(JSON.stringify(payload())===key){renderResult(result.selected);renderComparison(result,key);}
    else{$('compare-status').textContent='Spot changed · compare again';toast('Spot changed while comparing. Run it again.');}
  }catch(error){showError(error.message||'Could not reach the local engine');$('compare-status').textContent='Comparison unavailable';}
  finally{state.busy=false;$('compare-label').textContent='Compare vs unknown';refreshAnalyzeButton();}
}
function renderResult(result) {
  state.result=result;state.resultKey=JSON.stringify(payload());document.querySelector('.analysis-column').classList.remove('changed');$('strategy-empty').hidden=true;$('strategy-results').hidden=false;$('result-status').className='result-status current';$('result-status').textContent='Analysis ready';$('export').disabled=false;
  const recommended=result.actions.find(a=>a.id===result.recommended);$('recommended-action').textContent=recommended.label;$('recommended-frequency').textContent=percent(recommended.frequency);
  $('recommended-description').textContent=recommended.raise_to_bb!==null?'Raise to '+fmt(recommended.raise_to_bb,3)+' BB · '+fmt(recommended.amount_bb,3)+' BB added.':recommended.id===1&&recommended.amount_bb>0?'Call '+fmt(recommended.amount_bb,3)+' BB into the '+fmt(result.pot_bb)+' BB pot.':'A mixed strategy for the entered '+result.street.toLowerCase()+' spot.';
  const betSizes=result.actions.filter(action=>action.id>=2&&action.frequency>0).length;
  $('legal-count').textContent=betSizes+' selected bet size'+(betSizes===1?'':'s');$('distribution').replaceChildren();$('action-rows').replaceChildren();
  for(const action of result.actions){const piece=node('div','distribution-piece color-'+action.id);piece.style.width=(action.frequency*100)+'%';piece.title=action.label+': '+percent(action.frequency);$('distribution').append(piece);$('action-rows').append(makeActionRow(action));}
  const other=result.other_actions||[];$('other-actions').hidden=!other.length;$('other-action-rows').replaceChildren(...other.map(action=>makeActionRow(action,false)));
  $('made-hand').textContent=result.made_hand;$('equity').textContent=percent(result.equity);$('pot-odds').textContent=percent(result.pot_odds);$('spr').textContent=fmt(result.spr,1)+'×';
  $('context-line').replaceChildren();if(!result.history.length)$('context-line').append(node('span','line-chip','You act first'));
  result.history.forEach((event,index)=>{if(index)$('context-line').append(node('span','line-arrow','→'));const action=event.action;const label=action==='all_in'?'moves all-in to '+fmt(event.raise_to_bb,3)+' BB':action==='bet'?'bets '+fmt(event.raise_to_bb,3)+' BB':action==='raise'?'raises to '+fmt(event.raise_to_bb,3)+' BB':action==='call'?'calls '+fmt(event.amount_bb)+' BB':action==='check'?'checks':'folds';$('context-line').append(node('span','line-chip',event.player+' '+label));});
  $('sample-meta').textContent=result.samples+' sampled worlds · '+(result.search_used?'search + rollouts':'rollout values');$('timing-meta').textContent=result.cached?'Cached result':fmt(result.elapsed_ms)+' ms'+(result.values_cached?' · EV reused':'');
  if(result.player_model)$('player-assumption').textContent=result.player_model.name+' · manual assumption · 0 observed hands · '+percent(result.player_model.confidence)+' assumption strength. Earlier streets are unspecified.';
  renderOpponentRange(result.opponent_range);
  const sanityLabels={preflop_aa_no_fold:'AA is never folded preflop.',unopened_premium_no_fold:'QQ, KK and AK continue from unopened blinds.',made_royal_flush_no_fold:'A made royal flush is never folded.',river_unbeatable_no_fold:'No legal opponent holding beats your river hand. Continuing cannot lose at showdown; shared nuts can tie.'};
  const sanityRules=result.poker_sanity?.rules||[];$('poker-sanity-note').hidden=!sanityRules.length;$('poker-sanity-note').textContent=sanityRules.length?'Poker sanity rule: '+sanityRules.map(rule=>sanityLabels[rule]||rule).join(' '):'';
  const blueprint=result.blueprint;$('blueprint-note').hidden=!blueprint?.used_by_policy;
  if(blueprint?.used_by_policy)$('blueprint-note').textContent=blueprint.source==='support_weighted_cfr'?'Baseline component: '+percent(blueprint.table_weight)+' sampled CFR estimate + '+percent(1-blueprint.table_weight)+' heuristic · '+blueprint.node_decisions+' recorded training decisions here. Coverage does not establish convergence.':blueprint.reason==='unseen_node'?'Baseline component: heuristic fallback for a node absent from the training table.':blueprint.reason==='zero_recorded_decisions'?'Baseline component: heuristic fallback; no training decisions are recorded at this node.':'Baseline component: heuristic fallback; node-level training counts are unavailable.';
  refreshComparisonState();
}
async function analyze() {
  if(state.busy)return;const error=validation();if(error){showError(error);return;}if(!state.ready){showError('Start the local SUPERNIT Academy server before analyzing.');return;}
  hideError();const request=payload();const requestKey=JSON.stringify(request);state.busy=true;$('analyze').classList.add('loading');$('analyze-label').textContent='Analyzing…';$('result-status').textContent='Simulating continuations';refreshAnalyzeButton();
  try{const response=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});const result=await response.json();if(!response.ok)throw Error(result.error||'Analysis failed');if(JSON.stringify(payload())===requestKey)renderResult(result);else{$('result-status').textContent='Spot changed';toast('Spot changed while analyzing. Run it again.');}}
  catch(error){showError(error.message||'Could not reach the local engine');$('result-status').textContent='Analysis unavailable';}
  finally{state.busy=false;$('analyze').classList.remove('loading');$('analyze-label').textContent='Analyze spot';refreshAnalyzeButton();}
}
function exportData() {if(!state.result||state.resultKey!==JSON.stringify(payload()))return null;const data={spot:payload(),analysis:state.result,exported_at:new Date().toISOString()};if(state.comparison&&state.comparisonKey===state.resultKey)data.comparison=state.comparison;return data;}
function exportResult() {const data=exportData();if(!data)return;const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=node('a');a.href=url;a.download='SUPERNIT_Academy_'+state.hole.join('_')+'_'+streetNames[state.street]+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
function randomize() {const deck=suits.flatMap(s=>ranks.map(r=>r+s));for(let i=deck.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[deck[i],deck[j]]=[deck[j],deck[i]];}state.hole=deck.slice(0,2);state.board=[...deck.slice(2,2+boardCounts[state.street]),...Array(5-boardCounts[state.street]).fill(null)];state.active={type:'hole',index:0};renderCards();invalidate();}
for(const b of document.querySelectorAll('[data-street]'))b.addEventListener('click',()=>setStreet(Number(b.dataset.street)));
for(const b of document.querySelectorAll('[data-position]'))b.addEventListener('click',()=>{state.position=b.dataset.position;$('opponent-action').value='auto';if(state.street===0){$('committed').value=state.position==='IP'?'0.5':'1';$('to-call').value=state.position==='IP'?'0.5':'0';$('hero-stack').value=state.position==='IP'?'99.5':'99';$('opponent-stack').value='99';syncPreflopPot();}renderCards();invalidate();});
for(const b of document.querySelectorAll('[data-mode]'))b.addEventListener('click',()=>{state.mode=b.dataset.mode;renderCards();invalidate();});
for(const id of Object.values(fieldMap))$(id).addEventListener('input',()=>editNodeAmount(id));
$('opponent').addEventListener('input',selectProfile);
for(const id of ['player-name','player-strength',...PokerPlayer.styles.map(key=>'weight-'+key)])$(id).addEventListener('input',()=>{$('opponent').value='custom';invalidate(id);});
$('saved-players').addEventListener('change',loadPlayer);$('save-player').addEventListener('click',savePlayer);$('delete-player').addEventListener('click',deletePlayer);
$('opponent-action').addEventListener('change',selectOpponentAction);
$('undo-spot').addEventListener('click',()=>restoreStudySpot(studyHistory.undo(historySpot())));
$('redo-spot').addEventListener('click',()=>restoreStudySpot(studyHistory.redo(historySpot())));
$('study-history').addEventListener('change',()=>{if($('study-history').value!=='')restoreStudySpot(studyHistory.move(Number($('study-history').value)));});
for(const id of [...Object.values(fieldMap),'player-name','player-strength',...PokerPlayer.styles.map(key=>'weight-'+key)])$(id).addEventListener('blur',()=>{if(studyHistory)studyHistory.mergeKey=null;});
$('compare').addEventListener('click',comparePlayer);
$('clear-slot').addEventListener('click',clearSlot);$('clear-cards').addEventListener('click',()=>{state.hole=[null,null];state.board=Array(5).fill(null);state.active={type:'hole',index:0};renderCards();invalidate();});
$('randomize').addEventListener('click',randomize);$('analyze').addEventListener('click',analyze);$('save-spot').addEventListener('click',saveSpot);$('export').addEventListener('click',exportResult);
document.addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();analyze();}else if(event.key==='Delete'&&!['INPUT','SELECT','TEXTAREA'].includes(event.target.tagName))clearSlot();});
$('deck-grid').addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))return;event.preventDefault();const buttons=[...$('deck-grid').querySelectorAll('button')];let index=buttons.indexOf(document.activeElement);const step={ArrowLeft:-1,ArrowRight:1,ArrowUp:-13,ArrowDown:13}[event.key];for(let i=0;i<52;i++){index=(index+step+52)%52;if(!buttons[index].disabled){buttons[index].focus();break;}}});
renderPlayers();fillPlayer(PokerPlayer.preset('unknown'));updatePlayerSummary();
const previous=storageRead('pokerai.last.v1',null);if(previous){try{applySpot(previous);}catch{/* Invalid old data falls back to the default spot. */}}
renderCards();renderSaved();syncPreflopPot();updateNodePreview();rememberNodeAmounts();
studyHistory=new PokerHistory.Journal(storageRead('supernit.history.v1',null),validHistorySpot);recordStudyEdit();
fetch('/api/health').then(response=>{if(!response.ok)throw Error();return response.json();}).then(health=>{state.ready=Boolean(health.ready);$('model-training').textContent='Research model trained at '+fmt(health.trained_stack_bb)+' BB per player'+(health.starts_preflop?', including preflop.':'.')+' Sampled estimates; GTO strength remains unverified.';$('connection').className='connection ready';$('connection').replaceChildren(node('i'),document.createTextNode('Engine online'));refreshAnalyzeButton();if(!validation())analyze();}).catch(()=>{state.ready=false;$('connection').className='connection offline';$('connection').replaceChildren(node('i'),document.createTextNode('Engine offline'));showError('The local model could not be reached. Run main.py ui and open the printed browser address.');refreshAnalyzeButton();});
