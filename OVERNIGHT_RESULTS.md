# SUPERNIT Academy — overnight results, October 17, 2026

The overnight run is complete. The `optimize-supernit-academy-tonight`
heartbeat was deleted through the app after the final scheduled pass, before
07:00 America/Los_Angeles. No further overnight wakeups remain for this run.

Open `Open_SUPERNIT_Academy.cmd`, or run `python main.py ui`. If the server was
already running during development, restart it and refresh the browser to load
the updated Python code and frontend assets.

## What is ready

- Named browser-local player models, with editable mixtures of six styles and
  manual assumption strength. Saved spots retain their own player snapshots.
  These assumptions affect opponent cards and continuation behavior; the UI
  explicitly records zero observed hands.
- A 13×13 opponent-range histogram using the exact EV/equity samples, with
  blockers, suit-combination details and keyboard navigation. Not-drawn hands
  are distinct from impossible hands. This is a sampled view, not direct
  per-combination range editing or a solved range.
- Same-node comparison against the unknown six-style prior, keeping policy
  mode, seed and sample settings fixed. Columns show aligned action frequencies
  and sampled EVs. The unknown prior is not an equilibrium reference, and EV
  shifts across assumptions are not measured exploitative profit.
- Persistent Undo/Redo and navigation through 40 complete study edits,
  including exact player inputs, decimal node amounts and simulation settings.
  Invalid drafts can be recovered; restored spots require fresh analysis and
  comparison. Earlier-street poker actions remain unspecified.
- Safe branch copying and bounded result/value caches. The original controlled
  nine-request workload measured 485.62→203.98 ms (2.38×) with exact seeded
  output parity at that pass. Those local measurements exclude model loading
  and do not establish a general latency guarantee.
- Explicit poker safeguards across hero inference, search/rollouts and future
  training. Preflop AA, untouched-blind premiums, made royals and provably
  unbeatable river hands cannot fold. Shared river nuts may tie. Runtime labels
  distinguish these rules from behavior learned by the original checkpoints.
- Sparse CFR rows require recorded node support before contributing to the
  baseline. Unsupported original rows remain preserved but use a disclosed
  heuristic fallback. Supported rows blend with an experimental 32-decision
  prior; support is not proof of convergence or observed player evidence.

SUPERNIT branding and the supplied logo, 100BB/player defaults, preflop/full-hand
training, hidden-card isolation and two active bet sizes plus passive actions
are retained. The original PPO/CFR files and logo were not replaced; their final
sizes and timestamps match the prior records. Tests train disposable models
only. No new production checkpoint was promoted.

## Final concrete poker fixes

The old policy could fold an unbeatable final river hand. On the rainbow
Broadway board As Kd Qh Jc Ts with 7h 2d, Baseline folded 68.995% in the tested
IP node, although calling 2BB into the current 8BB pot guarantees +3BB future
return. That fold rate is now 0%. Across five nut classes, both positions and
all three tabs, 30/30 formerly nonzero fold cases now have zero fold weight.

The new rule checks all 990 unblocked opponent holdings on the final board,
without reading hidden cards or assuming an opponent range. It handles top
quads, nut flushes/straights, dry top sets and shared nuts. Counterexamples
retain fold availability: a flush or quads can lose to a straight flush, and
an earlier-street nut hand can still be overtaken. Human folds remain legal.

The reusable action evaluator also used absolute seat 0 for showdown equity.
It now follows the observing player; a royal flush correctly reports 100%
equity in either absolute seat. Browser nodes already use observing seat 0.

Primary changed code: `pokerai/holdem/sanity.py:19`,
`pokerai/web/analysis.py:243`, `pokerai/web/static/app.js:339`, and
`scripts/audit_poker_sanity.py:16`. Detailed pass locations and evidence are in
`OVERNIGHT_PROGRESS.md`.

## Final verification and measured limits

- 111 Python tests pass, including exact engine replay/accounting, source
  isolation, independent five-card ranking, two absolute seats, temporary
  training masks, inference, caches and HTTP routes.
- All four JavaScript suites and all four frontend syntax checks pass. These
  exercise actual app handlers using a DOM stub; they are not rendered browser
  verification. Browser tooling previously timed out, so visual QA is pending.
- The final 64-world audit covers 180 cases: zero hard-rule violations and 12
  strategic review findings. Its success exit code covers hard violations only.
  Reviews comprise three loose 72o opening policies and nine AA small-flop-bet
  defenses across the tested tabs/player assumptions.
- Two separate 2,048-world runs for each of four review nodes preserve the
  concerns. In the 72o SB opening node, ordinary raises estimate approximately
  −6.4 to −7.6BB with roughly 1.0–1.1BB Monte Carlo SE, under the current modeled
  opponent and neural continuations. Neural still raises about 66.46% there.
  These are not solved action values or real-player profitability estimates.
- AA on Ks Qh Jh facing a small bet still has positive call estimates of about
  +38.5 to +44.6BB (SE 1.2–1.4BB), while the policies fold some weight. This
  points to policy/model quality work; the continuation model itself can be
  biased. No universal postflop AA no-fold rule was imposed.
- The final sequential timing check was 164.10→164.96 ms median for nine
  requests, with identical seeded signatures: no new speed gain is claimed.
  Proving a new eligible river nut hand costs about 10–18 ms in the measured
  cases; cached checks are much cheaper. The bounded proof cache has 4,096
  entries. These are local diagnostics, not global performance guarantees.

Evidence is preserved under `results_overnight/2026-10-17/`, especially
`pass6_river_before.json`, `pass6_river_after.json`, `pass6_sanity_final.json`,
`pass6_extended_review.json`, `pass6_river_cost.json`, and the original
`before_controlled.json` / `after_controlled.json`.

## Remaining work

The study workflow is improved; strategic strength remains unverified. Prioritize
the unresolved policy/value disagreements, held-out opponent tests and model
calibration before treating output as strong poker advice. Future training and
experiments must use distinct checkpoints/results and include preflop coverage.
Direct combo-range editing, UI learning from observed hands, complete legal
full-hand replay and rendered browser QA remain unfinished. Any further
development requires a new user request; tonight's schedule is removed.
