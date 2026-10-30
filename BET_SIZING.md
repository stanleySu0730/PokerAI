# Fixed candidates with two selected bet sizes

The deployed strategy uses at most **two bet/raise sizes**, in addition to any
legal fold and check/call actions. The candidates are half-pot, pot, and all-in.
All-in counts toward the two-size limit. Minimum-raise rules and short stacks
can adjust or collapse candidate amounts, so fewer than two sizes may remain.

`pokerai/holdem/config.py` defines `POT_BET_FRACTIONS = (0.5, 1.0)` and
`MAX_BET_SIZES = 2`. The two fractions occupy the existing action slots 2/3;
slot 4 is all-in. Adding action slots requires a corresponding neural schema
change. Changing the fractions changes the actions represented by the existing
network outputs and should be accompanied by matching training and evaluation.

## Selection

`limit_bet_sizes()` in `pokerai/holdem/policies.py` ranks legal aggressive
actions by their policy probability. It keeps the top two and redistributes
the total aggressive probability between them in proportion to their original
weights. Fold and check/call probabilities are preserved. Equal weights prefer
the lower action index, so ties are reproducible.

For example:

| Action | Candidate weight | Selected weight |
| --- | ---: | ---: |
| Fold | 10% | 10% |
| Call | 40% | 40% |
| Half-pot raise | 30% | 33.33% |
| Pot raise | 15% | 16.67% |
| All-in | 5% | 0% |

The result keeps 50% total aggression and 50% passive/fold weight. Ranking uses
policy probability, not the UI's finite-sample EV estimate. This rule focuses
the action distribution; its effect on playing strength requires evaluation.

## Integration

- `agent.py` applies the rule after the final blueprint/neural/search blend,
  including decisions that do not run search. Console play uses this agent.
- `web/analysis.py` applies it to all three browser policy tabs.
- `search.py` applies it to hero continuation choices during rollouts; internal
  search can still compare every legal candidate. Opponent predictions retain
  their full action distribution.
- `experiments.py` applies it to the evaluated player's decisions and records
  the sizing settings in new benchmark reports. Synthetic opponent policies
  remain unrestricted.

Raw neural outputs and CFR candidate strategies remain available internally.
PPO's training exploration is unchanged. The existing 100BB checkpoint weights
were not retrained for this runtime selection change. Future blueprint outputs
record the rollout sizing limit and fixed fractions in their metadata.

## Interface and API

`actions` contains fold/check/call and retained bet sizes. `other_actions`
contains unused legal aggressive candidates with frequency zero; their EVs are
still evaluated for comparison. `bet_sizing` records the configured limit,
ranking rule, fractions, and selected bet action IDs.

The browser shows unused sizes under **Other evaluated bet sizes**, marked
**Not used**. They are excluded from the strategy bar. This change does not
avoid all candidate simulations, so it is not a guaranteed latency improvement.

Validation: all 68 Python tests pass. JavaScript syntax and app-handler checks
pass, including the retained-size display and collapsed alternatives. Tests
cover preserved passive/aggressive mass, illegal sizes, short stacks, all-in
selection, ties, both adaptive branches, all policy tabs, and hero-only rollout
restrictions. Rendered browser verification remains outstanding.
# Poker sanity constraints before sizing

The October 17 poker sanity rules run before the two-size filter. AA cannot
fold preflop, QQ/KK/AK cannot fold from untouched blinds, and a made royal flush
cannot fold. Nonfold weights are renormalized before sizing. Thus passive-mass
preservation refers to the already constrained distribution, not the old raw
network/blueprint output. The engine still permits a human fold. See
`pokerai/holdem/sanity.py`, `decision_probabilities` in `policies.py`, and
`POKER_SANITY.md` for scope, tests and limitations.
