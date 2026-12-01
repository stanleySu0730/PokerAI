"""Legal masked policies, interpretable synthetic opponents, and card features."""
import numpy as np
from .cards import evaluate
from .engine import N_ACTIONS, call_pot_odds
from .config import MAX_BET_SIZES, BLUEPRINT_PRIOR_DECISIONS
from .sanity import policy_action_mask

PROFILE_NAMES = ("balanced", "calling_station", "overfolder", "maniac", "tight", "random")


def masked_normalize(values, mask):
    values = np.asarray(values, dtype=np.float64)
    mask = np.asarray(mask, dtype=bool)
    if values.shape != (N_ACTIONS,) or mask.shape != values.shape or not np.all(np.isfinite(values)) or np.any(values < 0) or not mask.any():
        raise ValueError("Invalid action distribution or empty legal mask")
    values = np.where(mask, values, 0)
    total = values.sum()
    return values / total if total > 0 else mask.astype(float) / mask.sum()


def limit_bet_sizes(values, mask, max_sizes=MAX_BET_SIZES):
    """Keep the strongest bet sizes, preserving total aggression and passive mass.

    Fold/check/call stay available. All-in counts as a bet size. Ties prefer the
    lower action index, making equal-weight choices reproducible.
    """
    if isinstance(max_sizes, bool) or not isinstance(max_sizes, int) or not 1 <= max_sizes <= N_ACTIONS - 2:
        raise ValueError("The bet-size limit must be an integer from 1 to 3")
    probabilities = masked_normalize(values, mask)
    bets = np.flatnonzero(np.asarray(mask, dtype=bool) & (np.arange(N_ACTIONS) >= 2) & (probabilities > 0))
    if len(bets) <= max_sizes:
        return probabilities
    ranked = bets[np.argsort(-probabilities[bets], kind="stable")]
    retained = ranked[:max_sizes]
    aggression = float(probabilities[bets].sum())
    result = probabilities.copy()
    result[bets] = 0
    result[retained] = probabilities[retained] * (aggression / probabilities[retained].sum())
    return result


def decision_probabilities(values, obs):
    """Apply poker sanity constraints before retaining the top two bet sizes."""
    return limit_bet_sizes(values, policy_action_mask(obs))


def strength(hole, board):
    """Cheap hand-strength feature, explicitly not a calibrated showdown equity."""
    ranks = sorted((c // 4 + 2 for c in hole), reverse=True)
    if len(board) == 0:
        if ranks[0] == ranks[1]:
            return 0.55 + 0.4 * (ranks[0] - 2) / 12
        score = 0.08 + 0.45 * ((sum(ranks) / 2 - 2) / 12)
        score += 0.06 * (hole[0] % 4 == hole[1] % 4) + 0.05 * (ranks[0] - ranks[1] <= 2)
        score += 0.08 * (ranks[0] == 14)
        return min(0.95, score)
    rank = evaluate((*hole, *board))
    bases = (0.16, 0.43, 0.63, 0.76, 0.84, 0.89, 0.94, 0.97, 0.99)
    score = bases[rank[0]] + 0.04 * rank[1] / 14
    # A made hand already on the board is weak evidence about the hole cards.
    if len(board) == 5 and evaluate(board) == rank:
        score = 0.25
    return min(0.999, score)


def draws(hole, board):
    cards = (*hole, *board)
    suits = [sum(c % 4 == s for c in cards) for s in range(4)]
    ranks = {c // 4 + 2 for c in cards}
    if 14 in ranks:
        ranks.add(1)
    four_to_straight = any(sum(h - d in ranks for d in range(5)) == 4 for h in range(5, 15))
    return float(max(suits) == 4 and len(board) < 5), float(four_to_straight and len(board) < 5)


def style_probabilities(name, hole, board, to_call, pot, stack, mask, estimated_strength=None):
    value = strength(hole, board) if estimated_strength is None else estimated_strength
    if name == "random":
        return masked_normalize(np.ones(N_ACTIONS), mask)
    odds = call_pot_odds(to_call, pot, stack)
    facing = to_call > 0
    sigmoid = lambda x: 1 / (1 + np.exp(np.clip(-x, -50, 50)))
    if name == "calling_station":
        fold, aggression = 0.025 + 0.02 * (1 - value), 0.04 + 0.18 * value
    elif name == "overfolder":
        fold, aggression = 0.85 - 0.45 * value, 0.08 + 0.45 * value
    elif name == "maniac":
        fold, aggression = 0.03, 0.7 + 0.2 * value
    elif name == "tight":
        fold, aggression = sigmoid(9 * (0.65 + odds / 2 - value)), 0.04 + 0.8 * max(0, value - 0.6)
    elif name == "balanced":
        fold, aggression = sigmoid(8 * (odds + 0.15 - value)), 0.12 + 0.6 * value
    else:
        raise ValueError(name)
    weights = np.zeros(N_ACTIONS)
    if facing:
        raise_fraction = aggression * max(0.05, value - 0.35) if name != "maniac" else aggression
        weights[0] = fold
        weights[1] = (1 - fold) * (1 - raise_fraction)
        bet = (1 - fold) * raise_fraction
    else:
        weights[1] = 1 - aggression
        bet = aggression
    # Commit more readily at a low stack-to-pot ratio; deep shoves are rare.
    all_in_fraction = min(0.65, 0.02 + 0.30 * pot / max(stack, 1)) * (0.4 + 0.6 * value)
    if name == "maniac":
        all_in_fraction = max(0.20, all_in_fraction)
    weights[2] = bet * (1 - all_in_fraction) * 0.65
    weights[3] = bet * (1 - all_in_fraction) * 0.35
    weights[4] = bet * all_in_fraction
    # Preserve available aggression when one sizing collapses to all-in.
    available = np.asarray(mask)[2:]
    if available.any() and np.sum(weights[2:] * available) > 0:
        weights[2:] *= bet / np.sum(weights[2:] * available)
    return masked_normalize(weights + 1e-5, mask)


class HeuristicPolicy:
    def __init__(self, name="balanced"):
        if name not in PROFILE_NAMES:
            raise ValueError(name)
        self.name = name

    def probabilities(self, obs):
        return style_probabilities(self.name, obs.hole, obs.board, obs.to_call,
                                   obs.pot, obs.stacks[obs.player], obs.legal_mask)


def info_key(obs, abstract=False):
    """Every key uses hero-private and public data only, never a hidden deal."""
    if abstract:
        ranks = sorted(c // 4 for c in obs.hole)
        private = (tuple(ranks), obs.hole[0] % 4 == obs.hole[1] % 4,
                   int(strength(obs.hole, obs.board) * 10), draws(obs.hole, obs.board))
        board = (len(obs.board), len(set(c // 4 for c in obs.board)),
                 max((sum(c % 4 == s for c in obs.board) for s in range(4)), default=0))
        bets = (int(10 * obs.to_call / max(obs.pot, 1)),
                min(20, int(2 * min(obs.stacks) / max(obs.pot, 1))))
    else:
        private, board = tuple(sorted(obs.hole)), tuple(obs.board)
        bets = (obs.stacks, obs.contributions, obs.street_contributions,
                obs.current_bet, obs.last_full_raise, obs.pending)
    history = tuple((e.player == obs.player, e.street, e.kind,
                     round((e.raise_to or 0) / max(e.pot, 1), 1) if abstract else e.raise_to) for e in obs.history)
    return repr((private, board, bets, obs.street, obs.player == obs.button,
                 tuple(bool(v) for v in obs.legal_mask), history))


class BlueprintPolicy:
    """Sparse CFR estimates shrunk toward a heuristic using actual node coverage.

    Legacy tables without per-node decision counts remain available for
    inspection but are not treated as supported estimates. Counts are not a
    convergence certificate; the blend is an explicit experimental heuristic.
    """
    def __init__(self, table=None, node_support=None, prior_decisions=BLUEPRINT_PRIOR_DECISIONS):
        if isinstance(prior_decisions, bool) or not isinstance(prior_decisions, int) or prior_decisions < 1:
            raise ValueError("Blueprint prior decisions must be a positive integer")
        self.table = table or {}
        if node_support is not None:
            if not isinstance(node_support, dict) or any(
                    not isinstance(key, str) or key not in self.table or isinstance(count, bool)
                    or not isinstance(count, int) or count < 0 for key, count in node_support.items()):
                raise ValueError("Blueprint support must map stored nodes to nonnegative decision counts")
        self.node_support = node_support
        self.prior_decisions = prior_decisions
        self.fallback = HeuristicPolicy()

    def _coverage(self, obs):
        key = info_key(obs, True)
        hit = key in self.table
        count = self.node_support.get(key) if hit and self.node_support is not None else None
        weight = count / (count + self.prior_decisions) if count is not None else 0.0
        reason = "unseen_node" if not hit else "node_support_unavailable" if count is None else (
            "zero_recorded_decisions" if count == 0 else "support_weighted_estimate")
        return key, {"source": "support_weighted_cfr" if weight else "heuristic_fallback",
                     "table_hit": hit, "node_decisions": count, "table_weight": weight,
                     "prior_decisions": self.prior_decisions, "reason": reason}

    def provenance(self, obs):
        return self._coverage(obs)[1]

    def probabilities(self, obs):
        key, coverage = self._coverage(obs)
        base = self.fallback.probabilities(obs)
        weight = coverage["table_weight"]
        if weight == 0:
            return base
        learned = masked_normalize(self.table[key], obs.legal_mask)
        return masked_normalize((1 - weight) * base + weight * learned, obs.legal_mask)
