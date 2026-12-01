'use strict';

const byId = id => document.getElementById(id);
const storageKey = 'supernit-practice-hand-v1';
const opponentPauseMs = 500;
const styles = {
  balanced: 'Mixes calls and aggression according to hand strength and price.',
  calling_station: 'Calls frequently and raises relatively little.',
  overfolder: 'Gives up frequently when facing a bet.',
  maniac: 'Bets and raises aggressively, even with weak holdings.',
  tight: 'Continues selectively and favors stronger hands.',
  random: 'Samples from the available actions after table sizing and poker safeguards.'
};
const suits = {s: '♠', h: '♥', d: '♦', c: '♣'};
const suitNames = {s: 'spades', h: 'hearts', d: 'diamonds', c: 'clubs'};
const ruleNames = {
  preflop_aa_no_fold: 'Keep pocket aces preflop.',
  unopened_premium_no_fold: 'Continue with QQ, KK or AK in unopened blinds.',
  made_royal_flush_no_fold: 'Continue with a royal flush.',
  river_unbeatable_no_fold: 'Continue with an unbeatable river hand.'
};
let hand = null;
let review = null;
let busy = false;
let recovery = null;
let savedId = null;
const titleCase = word => word[0].toUpperCase() + word.slice(1);
const profileName = key => titleCase(key.replaceAll('_', ' '));
const bb = amount => amount + ' BB';

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function remember(id) {
  savedId = id;
  try {
    if (id) sessionStorage.setItem(storageKey, JSON.stringify({id, position: byId('position').value}));
    else sessionStorage.removeItem(storageKey);
  } catch { /* Play remains available in this tab without browser storage. */ }
}

async function request(op, payload) {
  const response = await fetch('/api/play/' + op, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || 'The table could not complete the request.');
    error.status = response.status;
    throw error;
  }
  return data;
}

function drawCards(id, cards, slots, backs = false) {
  const nodes = Array.from({length: slots}, (_, i) => {
    const card = cards[i];
    const rank = card && (card[0] === 'T' ? '10' : card[0]);
    const suit = card && card[1];
    const kind = card ? ('hd'.includes(suit) ? ' red' : '') : (backs ? ' back' : ' slot');
    const node = el('span', '', 'card' + kind);
    if (card) node.append(el('span', rank, 'rank'), el('span', suits[suit], 'pip'));
    node.setAttribute('role', 'img');
    node.setAttribute('aria-label', card ? rank + ' of ' + suitNames[suit] : backs ? 'Face-down card' : 'Undealt');
    return node;
  });
  byId(id).replaceChildren(...nodes);
}

function resultText(result) {
  const amount = bb(Math.abs(result.net_bb));
  const outcome = result.net_bb > 0 ? 'You won ' + amount : result.net_bb < 0 ? 'You lost ' + amount : 'Split pot';
  if (result.ending === 'fold') {
    const refund = result.uncalled_bb ? ' Uncalled ' + bb(result.uncalled_bb) + ' returned.' : '';
    return (result.folded === 0 ? 'You folded. ' : 'Opponent folded. ') + outcome + '.' + refund;
  }
  return 'Showdown. ' + outcome + '. You · ' + result.hand_ranks[0] + ' / Opponent · ' + result.hand_ranks[1] + '.';
}

function actionButton(label, kind, handler) {
  const button = el('button', label, kind);
  button.disabled = busy || recovery === 'state';
  button.addEventListener('click', handler);
  return button;
}

function renderTable() {
  const live = hand && !hand.result;
  const opponentTurn = live && hand.actor === 1;
  const selected = byId('opponent').value;
  byId('table-scene').dataset.phase = !hand ? 'ready' : live ? 'playing' : 'complete';
  byId('opponent').disabled = byId('position').disabled = Boolean(live || busy || recovery === 'state');
  byId('style-note').textContent = styles[selected];
  byId('street').textContent = hand?.result?.ending === 'showdown' ? 'Showdown' : hand ? titleCase(hand.street) : 'Table ready';
  byId('bot-name').textContent = profileName(hand ? hand.opponent : selected) + (hand ? (hand.button === 1 ? ' · BTN' : ' · BB') : '');
  byId('hero-name').textContent = 'You' + (hand ? (hand.button === 0 ? ' · BTN' : ' · BB') : '');
  byId('hero-stack').textContent = bb(hand?.stacks_bb[0] ?? 100);
  byId('bot-stack').textContent = bb(hand?.stacks_bb[1] ?? 100);
  byId('pot-label').textContent = hand?.result ? 'Final pot' : 'Pot';
  byId('pot').textContent = bb(hand?.pot_bb ?? 0);
  for (const [index, seat] of ['hero', 'bot'].entries()) {
    byId(seat + '-dealer').hidden = !hand || hand.button !== index;
    const wager = byId(seat + '-wager');
    const amount = hand?.street_bets_bb?.[index] ?? 0;
    wager.hidden = !live || amount === 0;
    wager.querySelector('span').textContent = bb(amount);
    wager.setAttribute('aria-label', (index === 0 ? 'Your bet' : 'Opponent bet') + ' · ' + bb(amount));
  }
  byId('hero-seat').classList.toggle('to-act', Boolean(live && !opponentTurn && !busy));
  byId('bot-seat').classList.toggle('to-act', Boolean(opponentTurn));
  for (const [id, won] of [['hero-seat', hand?.result?.net_bb > 0], ['bot-seat', hand?.result?.net_bb < 0]]) {
    byId(id).classList.toggle('won', won);
  }
  drawCards('bot-cards', hand?.opponent_hole || [], 2, Boolean(hand));
  drawCards('board', hand?.board || [], 5);
  drawCards('hero-cards', hand?.hole || [], 2);
  byId('status').textContent = !hand ? 'Choose an opponent and deal your first hand.'
    : opponentTurn ? profileName(hand.opponent) + ' is thinking…'
    : live ? 'Your action · ' + titleCase(hand.street) : resultText(hand.result);
  byId('deal-area').replaceChildren(...(hand ? [] : [actionButton('Deal hand', 'deal', deal)]));
  byId('action-dock').hidden = !hand && byId('error').hidden && !recovery;
  const buttons = live ? hand.actions.map(a => actionButton(a.label, ['fold', 'call'][a.id] || 'raise',
    () => run('act', {hand_id: hand.hand_id, revision: hand.revision, action: a.id})))
    : hand ? [actionButton('Deal next hand', 'deal', deal)] : [];
  if (hand?.result) {
    const link = el('a', 'View review', 'review-link');
    link.href = '#review';
    buttons.push(link);
  }
  byId('actions').replaceChildren(...buttons);
  const bounds = hand?.custom_raise;
  byId('custom-sizing').hidden = !bounds;
  if (bounds) {
    const input = byId('raise-to');
    input.min = bounds.min_bb;
    input.max = bounds.max_bb;
    input.step = bounds.step_bb;
    input.placeholder = bounds.min_bb;
    input.disabled = byId('submit-size').disabled = busy || recovery === 'state';
    byId('size-label').textContent = bounds.verb === 'Raise' ? 'Custom raise to (BB)' : 'Custom bet (BB)';
    byId('submit-size').textContent = bounds.verb;
    byId('size-range').textContent = bounds.min_bb === bounds.max_bb ? 'All-in only · ' + bb(bounds.max_bb)
      : bounds.min_bb + '–' + bb(bounds.max_bb) + ' total on this street, including chips already in.';
  }
  let previous = '';
  const history = (hand?.history || []).map(event => {
    const item = el('li');
    if (event.street !== previous) item.append(el('span', titleCase(event.street), 'street-label'));
    previous = event.street;
    const line = el('div', '', 'history-line');
    line.append(el('span', event.player === 0 ? 'You' : profileName(hand.opponent)), el('strong', event.action));
    item.append(line);
    return item;
  });
  byId('history').replaceChildren(...history);
  byId('empty-history').hidden = history.length > 0;
  byId('retry').hidden = !recovery;
  byId('retry').disabled = busy;
  byId('retry').textContent = recovery === 'review' ? 'Retry review' : 'Reload hand';
}

function renderReview() {
  byId('review').hidden = !hand?.result;
  byId('decisions').replaceChildren();
  if (!hand?.result) return;
  if (!review) {
    byId('review-note').textContent = recovery === 'review' ? 'Review could not be loaded.' : 'Reviewing your decisions…';
    return;
  }
  byId('review-note').textContent = review.decisions.length
    ? 'Recommended is the adaptive model’s most frequent play against ' + profileName(hand.opponent) +
      '. Percentages show how often it takes each action using the information available then.'
    : 'The opponent folded before you had a decision.';
  for (const [index, row] of review.decisions.entries()) {
    const item = el('li');
    const spot = el('div', (index + 1) + '. ' + titleCase(row.street));
    const board = row.board.map(c => (c[0] === 'T' ? '10' : c[0]) + suits[c[1]]).join(' ');
    spot.append(el('small', [board, 'Pot ' + bb(row.pot_bb), bb(row.to_call_bb) + ' to call'].filter(Boolean).join(' · ')));
    item.append(spot);
    for (const [label, action, freq] of [['You played', row.played, row.played_frequency],
                                        ['Recommended', row.recommended, row.frequency]]) {
      const cell = el('div');
      const frequencyText = freq === null ? 'Custom size outside the coach’s menu' : (100 * freq).toFixed(1) + '% of strategy';
      cell.append(el('small', label), el('strong', action), el('small', frequencyText));
      item.append(cell);
    }
    if (row.rules.length) item.append(el('small', 'Poker safeguard · ' + row.rules.map(r => ruleNames[r] || r).join(' '), 'rule'));
    byId('decisions').append(item);
  }
}

async function run(operation, payload) {
  if (busy) return;
  busy = true;
  recovery = null;
  byId('error').hidden = true;
  renderTable();
  try {
    if (operation !== 'review') {
      const {opponent_turns: turns = [], ...nextHand} = await request(operation, payload);
      byId('raise-to').value = '';
      byId('opponent').value = nextHand.opponent;
      remember(nextHand.hand_id);
      review = null;
      for (const turn of turns) {
        hand = {...turn, hand_id: nextHand.hand_id};
        renderTable();
        renderReview();
        await new Promise(resolve => setTimeout(resolve, opponentPauseMs));
      }
      hand = nextHand;
      renderTable();
      renderReview();
    }
    if (hand?.result) {
      operation = 'review';
      review = await request('review', {hand_id: hand.hand_id});
    }
  } catch (error) {
    if (error.status === 404 && operation !== 'deal') {
      remember(null);
      hand = review = null;
    } else if (operation !== 'deal' && !(operation === 'act' && error.status === 400)) {
      recovery = operation === 'review' ? 'review' : 'state';
    }
    byId('error').textContent = error.message;
    byId('error').hidden = false;
  } finally {
    busy = false;
    renderTable();
    renderReview();
  }
}

function deal() {
  const choice = byId('position').value;
  const seat = choice === 'alternate' ? (hand?.button === 0 ? 'big_blind' : 'button') : choice;
  return run('deal', {opponent: byId('opponent').value, seat});
}

byId('retry').addEventListener('click', () => run(recovery, {hand_id: savedId}));
byId('custom-sizing').addEventListener('submit', event => {
  event.preventDefault();
  if (hand?.custom_raise && !busy && !recovery) {
    run('act', {hand_id: hand.hand_id, revision: hand.revision, action: {raise_to_bb: byId('raise-to').value}});
  }
});
byId('opponent').addEventListener('change', renderTable);
try {
  const saved = JSON.parse(sessionStorage.getItem(storageKey));
  if (saved?.id) {
    savedId = saved.id;
    byId('position').value = saved.position;
  }
} catch { /* Empty or unavailable storage starts a new table. */ }
if (savedId) run('state', {hand_id: savedId});
else renderTable();
