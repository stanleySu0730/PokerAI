"""Narrow poker constraints for this heads-up, no-rake cash-game engine.

These rules prevent clear mistakes; they are not a solved strategy. They do
not change engine legality or infer anything from actual hidden opponent cards.
"""
from functools import lru_cache
from itertools import combinations
from .cards import evaluate

POKER_SANITY_VERSION = 2


@lru_cache(maxsize=4096)
def has_royal_flush(hole, board):
    return len(board) >= 3 and evaluate((*hole, *board))[:2] == (8, 14)


@lru_cache(maxsize=4096)
def has_unbeatable_river(hole, board):
    """Prove no unblocked two-card holding can beat hero on the final board.

    This includes shared nuts: a call can tie but cannot lose at showdown.
    Never consult a sampled/actual opponent hand or assume a player range.
    """
    if len(board) != 5:
        return False
    rank = evaluate((*hole, *board))
    # With two pair or less, an opponent can always hold a better set/boat.
    if rank[0] < 3:
        return False
    blocked = set((*hole, *board))
    available = [c for c in range(52) if c not in blocked]
    return all(evaluate((*other, *board)) <= rank for other in combinations(available, 2))


def poker_sanity_rules(obs):
    if not obs.legal_mask[0]:
        return ()
    ranks = tuple(sorted((c // 4 for c in obs.hole), reverse=True))
    if obs.street == 0:
        if ranks == (12, 12):
            return ("preflop_aa_no_fold",)
        unopened = (obs.player == obs.button and not obs.history
                    and obs.pot == obs.small_blind + obs.big_blind
                    and obs.street_contributions[obs.player] == obs.small_blind
                    and obs.street_contributions[1 - obs.player] == obs.big_blind)
        if unopened and ranks in ((11, 11), (10, 10), (12, 11)):
            return ("unopened_premium_no_fold",)
    elif has_royal_flush(tuple(sorted(obs.hole)), tuple(sorted(obs.board))):
        return ("made_royal_flush_no_fold",)
    elif obs.street == 3 and has_unbeatable_river(tuple(sorted(obs.hole)), tuple(sorted(obs.board))):
        return ("river_unbeatable_no_fold",)
    return ()


def policy_action_mask(obs):
    """Keep game legality intact while disallowing narrowly identified mistakes."""
    mask = obs.legal_mask
    if poker_sanity_rules(obs):
        mask[0] = False
    return mask
