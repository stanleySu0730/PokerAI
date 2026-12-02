# Poker judgment in every optimization pass

User instruction, October 17, 2026: use poker intuition to identify strategic
mistakes during every optimization. Reproduce and fix clear errors such as
open-folding AA. Poker correctness takes priority over cosmetic or speed work.

Before choosing changes, review the actual decisions and values at 100BB per
player in both positions, across the policy tabs and opponent assumptions. Run
the diagnostic below and inspect its review findings, not just its exit status:

```powershell
& 'C:\Users\stanl\anaconda3\envs\torch_env2\python.exe' scripts/audit_poker_sanity.py --output results_overnight/2026-10-17/UNIQUE_PASS_NAME.json --require-clean
```

Use a distinct filename for every pass. Existing evidence and models must stay
intact. Add a new regression case when a real mistake is discovered. Explain
the poker reasoning, exact trigger, shared-code fix, measured before/after
behavior, and remaining uncertainty in the audit findings and user report.

Review checklist:

- AA must continue preflop in this heads-up, no-rake cash engine, including
  against raises and all-ins. This is not an ICM or tournament model.
- QQ, KK and AK must continue from untouched heads-up blinds. Do not apply
  this opening rule to every later raise. AA can fold after the flop.
- A made royal flush must never fold. Free checks, unmatched all-in amounts,
  and pot odds must remain legal and correctly accounted for.
- An unbeatable river hand must never fold, including shared nuts that can
  only tie. Prove this against every unblocked opponent holding; a nut flush
  can lose to a straight flush and quads can sometimes lose too. Do not extend
  this final-board proof to an earlier street that still has cards to come.
- Inspect implausible frequencies and sizing, such as deep opening shoves
  with weak hands. Investigate the state, sampled search noise, blueprint
  support, training and opponent assumptions before imposing a general rule.
- Compare the recommended mix with sampled EVs and uncertainty. Small noisy
  samples are insufficient evidence of better play or exploitative profit.
- Verify both positions, full-hand/preflop behavior, probability normalization,
  hidden-card isolation, chip accounting and two active bet sizes per policy.
- Fix shared decision/search/training paths where appropriate. Do not just hide
  a bad action in the frontend. Disclose explicit safeguards and distinguish
  them from what the saved network has learned.

Current constraints are in `pokerai/holdem/sanity.py`. They constrain the hero's
policy, neural inference and learner masks, search and continuations. They do
not change engine legality or rewrite synthetic player-style likelihoods.
Runtime outputs disclose rule identifiers. Future PPO/CFR artifacts record
`poker_sanity_version`; the original checkpoints were not retrained for this fix.
Bet-size filtering preserves passive mass after applying these constraints.

Version 2 adds `river_unbeatable_no_fold`. On the river it enumerates at most
990 legal opponent holdings using only the hero's cards and public board.
Results are cached by the exact known cards (4,096 entries); actual opponent
cards and assumed ranges are never read. Weaker than three of a kind cannot
be the absolute nuts and exits without enumeration. Royal flushes keep their
existing all-street rule. This guards the hero policy/search/training paths;
synthetic opponent style likelihoods still model imperfect players and are
not rewritten. Engine legality still permits a human fold.

The audit now has 180 cases including five river-nut classes in both positions,
three policy tabs and three opponent assumptions. It separately flags frequent
72o ordinary opens and the tested AA small-flop-bet folds when a positive call
estimate exceeds three Monte Carlo SEs. These are review heuristics, not proved
invariants or calibrated confidence bounds. Range/continuation bias is outside
Monte Carlo SE. `--require-clean` fails hard no-fold violations only; always
inspect `review_findings`, even when the command succeeds.

Resolved review, October 17 pass 4: the old sparse Baseline table opened 72o
all-in about 29.36% in the tested 100BB node. The stored entry had no per-node
training-decision counts. `BlueprintPolicy` now uses a heuristic when coverage
is missing, and blends supported entries with the heuristic using
`count / (count + 32)`. The 32-decision prior is an explicit experimental
shrinkage setting, not a calibrated confidence or convergence threshold. Future
CFR training stores actual dealt-decision counts, not particle/search visits.
Original models stay intact; no universal all-in ban was added. Keep the 72o
review case and investigate any recurrence or new suspicious behavior.

Two independent 8,192-world terminal-only checks found the 72o shove negative
against the modeled unknown mixture. This supports the local concern, not a
real-player profitability claim. Zero audit findings does not mean the overall
strategy is strong or fully correct. Legacy tables without coverage currently
use heuristic fallback even when a stored row exists; do not imply those rows
are verified or actively supplying the baseline strategy.
