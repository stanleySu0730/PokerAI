"""Standard full-hand training and play configuration for SUPERNIT Academy."""
BIG_BLIND = 2
DEFAULT_STACK_BB = 100
DEFAULT_STACK = DEFAULT_STACK_BB * BIG_BLIND
DEFAULT_CHECKPOINT = "checkpoints/holdem_100bb_ppo.pt"
DEFAULT_BLUEPRINT = "checkpoints/holdem_100bb_cfr.json"
# Two fixed pot fractions occupy action slots 2/3; slot 4 is always all-in.
POT_BET_FRACTIONS = (0.5, 1.0)
MAX_BET_SIZES = 2
# Heuristic shrinkage strength, not a statistical convergence guarantee.
BLUEPRINT_PRIOR_DECISIONS = 32
