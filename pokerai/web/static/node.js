/* Betting-node inputs use BB; arithmetic uses integer hundredths of a BB. */
(function (root, factory) {
  const api = factory();
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.PokerNode = api;
})(globalThis, function () {
  const actions = ['auto', 'none', 'check', 'call', 'bet', 'raise', 'all_in'];
  const amountFields = ['pot_bb', 'hero_stack_bb', 'opponent_stack_bb', 'hero_commit_bb', 'to_call_bb'];
  const units = n => Math.round(n * 100);
  const bb = n => n / 100;

  function availableActions(spot) {
    const preflop = spot.board.length === 0;
    return actions.filter(action => {
      if (action === 'none') return preflop ? spot.position === 'IP' : spot.position === 'OOP';
      if (action === 'check') return !preflop && spot.position === 'IP';
      if (action === 'call') return preflop && spot.position === 'OOP';
      if (action === 'bet') return !preflop;
      return true;
    });
  }

  function inferAction(spot) {
    if (spot.board.length === 0 && spot.position === 'IP' &&
        spot.hero_commit_bb === 0.5 && spot.to_call_bb === 0.5) return 'none';
    if (spot.to_call_bb > 0) {
      if (spot.opponent_stack_bb === 0) return 'all_in';
      return spot.board.length === 0 || spot.hero_commit_bb > 0 ? 'raise' : 'bet';
    }
    if (spot.board.length === 0) return 'call';
    return spot.position === 'IP' ? 'check' : 'none';
  }

  function validation(spot) {
    const selected = spot.opponent_action || 'auto';
    if (!actions.includes(selected)) return 'Choose an opponent action.';
    if (selected === 'auto') return null;
    if (!availableActions(spot).includes(selected)) return 'That action cannot lead to your decision in this street and position.';
    const actual = inferAction(spot);
    const allInSizing = actual === 'all_in' &&
      ((selected === 'bet' && spot.board.length > 0 && spot.hero_commit_bb === 0) ||
       (selected === 'raise' && (spot.board.length === 0 || spot.hero_commit_bb > 0)));
    if (selected !== actual && !allInSizing) return 'The amounts do not match the selected opponent action. Adjust the amount to call, your bet, or remaining stacks.';
    return null;
  }

  function resizeAction(before, ownBB, owedBB) {
    if (!amountFields.every(key => Number.isFinite(before[key]) && before[key] >= 0)) throw Error('Complete the node amounts before selecting an action.');
    const priorPot = units(before.pot_bb) - 2 * units(before.hero_commit_bb) - units(before.to_call_bb);
    const heroStart = units(before.hero_stack_bb) + units(before.hero_commit_bb);
    const opponentStart = units(before.opponent_stack_bb) + units(before.hero_commit_bb) + units(before.to_call_bb);
    const own = units(ownBB), owed = units(owedBB), target = own + owed;
    if (priorPot < 0 || !Number.isFinite(own) || !Number.isFinite(owed) || own < 0 || owed < 0 || own >= heroStart || target > opponentStart) {
      throw Error('This action exceeds a remaining stack or the pot is inconsistent. Adjust the node amounts.');
    }
    if (before.board.length === 0 && priorPot !== 0) throw Error('A preflop pot must contain only the current contributions.');
    return {...before, pot_bb: bb(priorPot + own + target), hero_commit_bb: bb(own), to_call_bb: bb(owed),
      hero_stack_bb: bb(heroStart - own), opponent_stack_bb: bb(opponentStart - target)};
  }

  function selectAction(spot, action) {
    if (!availableActions(spot).includes(action)) throw Error('That opponent action is unavailable at this node.');
    if (action === 'auto') return {...spot, opponent_action: action};
    const preflop = spot.board.length === 0;
    let own = spot.hero_commit_bb, owed = spot.to_call_bb;
    if (action === 'none') { own = preflop ? 0.5 : 0; owed = preflop ? 0.5 : 0; }
    if (action === 'check') { own = 0; owed = 0; }
    if (action === 'call') { own = 1; owed = 0; }
    if (action === 'bet') { own = 0; owed = owed > 0 ? owed : 2; }
    if (action === 'raise') {
      own = preflop ? (spot.position === 'OOP' ? 1 : Math.max(2.5, own)) : Math.max(2, own);
      const minimum = preflop ? Math.max(1, own - 1) : own;
      owed = Math.max(owed, minimum, 2);
    }
    if (action === 'all_in') {
      own = preflop ? (spot.position === 'OOP' ? 1 : Math.max(2.5, own)) : own;
      owed = bb(units(spot.opponent_stack_bb) + units(spot.hero_commit_bb) + units(spot.to_call_bb) - units(own));
      if (owed <= 0) throw Error('An opponent all-in must leave you an amount to call.');
    }
    return {...resizeAction(spot, own, owed), opponent_action: action};
  }

  function describe(spot) {
    const action = inferAction(spot);
    const target = bb(units(spot.hero_commit_bb) + units(spot.to_call_bb));
    if (action === 'none') return spot.board.length === 0 ? 'Blinds posted' : 'You act first';
    if (action === 'check') return 'Opponent checks';
    if (action === 'call') return 'Opponent limps / calls';
    if (action === 'bet') return 'Opponent bets ' + target + ' BB';
    if (action === 'raise') return 'Opponent raises to ' + target + ' BB';
    return 'Opponent all-in to ' + target + ' BB';
  }

  return {actions, availableActions, inferAction, validation, resizeAction, selectAction, describe};
});
