# Overnight development progress

## Pass 0 - October 17, 2026, early morning Pacific

Status: complete. The user authorized repeated optimization tonight.
Six hourly follow-up passes were created in this chat using the heartbeat
`optimize-supernit-academy-tonight`. Cutoff is 07:00 Pacific on October 17.

Current correctness baseline: 68 Python tests and both JavaScript suites passed
in the preceding development turn. The fixed top-two bet-size runtime rule is
already implemented. Models remain the existing 100BB checkpoints.

Completed:

- `pokerai/holdem/engine.py:117`: replaced recursive deepcopy with copies of all
  mutable state containers. Frozen action events and immutable tuples can be
  shared. Differential tests check every legal branch across randomized full
  hands against deepcopy, and verify parent state isolation.
- `pokerai/web/analysis.py:240` and `:269`: added a bounded 64-entry rollout-value
  cache keyed by the actual observation, opponent style weights/confidence,
  sample count, and seed. Policy tabs and search depth can reuse identical EV
  and equity calculations. Full-result caching remains separate.
- `pokerai/web/static/app.js:151`: shows an EV-reuse indicator when applicable.
- `scripts/benchmark_study.py:20`: reproducible latency and seeded-output
  comparisons, including a deepcopy/no-value-reuse reference mode.
- `tests/test_holdem_engine.py:42` and `tests/test_web_analysis.py:144`: new
  branch-equivalence, isolation, and cache validity checks.

Verification: all 71 Python tests pass; both JavaScript suites and syntax checks
pass. Nine seeded analysis signatures match the original baseline exactly.

Controlled sequential measurements (model loading excluded; samples=8, depth=1,
seed=7; three spots across three policy tabs, three repeats):

- Reference median nine-request batch: 485.62 ms.
- Optimized median batch: 203.98 ms, a 2.38x speedup in this workload.
- Reference 2,000 branch copies: median 254.77 ms.
- Optimized 2,000 branch copies: median 8.60 ms, a 29.61x microbenchmark speedup.
- Six of nine requests reuse rollout values in every optimized batch.

Evidence: `results_overnight/2026-10-17/before_controlled.json` and
`after_controlled.json`. Preliminary `before.json`/`after.json` runs had
different concurrent test workloads and must not be used for speed claims.
These are local diagnostic measurements, not a universal latency guarantee.

No model weights, historical benchmark results, opponent assumptions, or
strategy rules were changed. Rendered browser verification remains outstanding.

Next scheduled pass: player-model editor and named local profiles. The
rollout-value cache must include every added behavior parameter or model
signature when extending opponent assumptions; the current key covers the
existing style weights and confidence only. Preserve old spot compatibility.
Six scheduled passes remain after this initial pass; do not recreate them.

## Pass 1 - October 17, 2026, 01:15–01:23 Pacific

Status: complete. Clock checked at wake: 01:15 Pacific, before the 07:00 cutoff.
Implemented the highest unfinished priority: a named manual player-model editor.
Five scheduled follow-up passes remain; the existing heartbeat is unchanged.

Changed files and current line locations:

- `pokerai/web/static/index.html:11`, `:43`, `:55`, `:93`: load the player
  schema module; add Custom player model to the opponent selector; add the
  collapsible editor with six style weights, name, assumption strength and
  saved-player controls; display the actual analysis model and evidence label.
- `pokerai/web/static/styles.css:31`: editor layout using the existing palette.
- `pokerai/web/static/player.js:1`: pure client schema validation, normalization
  and preset initialization. Reject blank names, control characters, missing
  styles, invalid numbers, zero total weights and invalid strength.
- `pokerai/web/static/app.js:21`, `:23`, `:50`, `:166`, `:203`, `:217`: browser
  storage for up to 20 named models; save/update/load/delete; custom payloads,
  validation, stale-result handling, saved-spot restore and export integration.
  Existing preset requests omit custom assumptions. Deleting a saved player
  keeps the current scenario. Old saved spots remain supported.
- `pokerai/web/player_model.py:6`: independent strict backend validation and
  normalization of `{name, weights, confidence}`.
- `pokerai/web/analysis.py:172`, `:197`, `:270`, `:289`, `:323`: custom manual
  mixture in the existing opponent model; behavior signature for value caching;
  response includes normalized weights, manual assumption source and zero
  observed hands. Every added behavior input is included in cache identity;
  renaming alone can reuse rollout values.
- `pokerai/web/server.py:14`: serve the player schema JavaScript asset.
- `tests/test_web_player.py:28`, `:56`, `:88`: six Python schema, continuation,
  range/blocker, preset-equivalence and cache tests.
- `tests/test_web_http.py:44`, `:70`: asset serving and actual custom-model HTTP
  response/invalid-input integration.
- `tests/test_web_player.js:1`: client schema and preset validation.
- `tests/test_web_frontend.js:6`, `:89`: actual handlers for editing,
  save/update/load/delete, stored data, custom saved spots and incomplete inputs.
- `README.md:21`, `FRONTEND_NOTES.md:3`: usage, API schema, assumption semantics,
  compatibility, checks and limitations.

Verification:

- Full Python suite: 78 tests passed in 13.892 s. Three JavaScript suites passed,
  including 43 legal node fixtures and the real app-handler test harness.
  Both modified JavaScript modules passed syntax checks.
- All nine seeded legacy preset analyses (preflop/flop/river across three tabs)
  exactly match the previous optimized numerical signatures. Three-repeat local
  diagnostic median nine-request batch: 167.77 ms; six value-cache hits each
  batch. Evidence: `results_overnight/2026-10-17/player_editor_parity.json:1`.
  Different run timings are not evidence that this editor improves speed.
- Deterministic sensitivity evidence:
  `results_overnight/2026-10-17/player_models.json:1`. In one fixed preflop
  continuation observation, fold probability changes from 3.92% (calling
  station) to 71.95% (overfolder). In a fixed flop-bet node with two explicitly
  controlled candidate hands, AA probability changes from 62.43% to 63.52%.
  This demonstrates both behavior paths use the input; it is not a quality,
  profitability, calibration or GTO-strength measurement. Report includes
  seeded 32-world action/equity examples and exact assumptions.
- Models, logo and historical result files retain their prior timestamps;
  experiment outputs use new filenames. No packages, accounts, publications,
  chats, subagents or additional automations were used.

Limitations: these are mixtures of six synthetic policies, with no observed-hand
statistics or direct per-combo range editing. Assumption strength is subjective;
0% does not erase the selected range/continuation weights. Browser storage is
local to the browser. The existing environment could not render the local app;
DOM handler checks are not rendered browser verification.

Next pass: a 13x13 opponent-range view with blockers, combo weights, and explicit
sampled/assumed labels. Prefer exposing the same likelihood calculation used by
analysis; avoid a decorative range that differs from sampled opponent cards.
Preserve the custom model behavior signature in all caches.

## Pass 2 - October 17, 2026, 02:17–02:24 Pacific

Status: complete. Clock checked before work: 02:17 Pacific, before the 07:00
cutoff. Actual files matched the preceding pass; no intervening user code edits
were found in the inspected analysis/frontend/model files. Four scheduled
follow-up passes remain; the existing heartbeat is unchanged.

Completed: an interactive 13×13 opponent-range histogram tied to the exact
opponent hole-card draws used by EV and showdown-equity rollouts. The display
distinguishes not-drawn from fully-blocked hand classes, shows known blockers,
and exposes drawn suit combinations with counts and sample weights. It supports
a single keyboard tab stop, arrow navigation and selection across tab rerenders.

Changed files and current line locations:

- `pokerai/web/ranges.py:14`, `:21`, `:27`: canonical pair/suited/offsuit class
  names, bounded known-card availability cache, and empirical sample histogram.
  All 169 classes include exact available/blocked combination counts. Duplicate
  draws and reversed card order aggregate into one combination. The helper only
  reads hero hole cards and the board, never a hidden dealt opponent hand.
- `pokerai/web/analysis.py:17`, `:220`, `:248`, `:295`, `:318`: optional range
  description from the existing rollout samples, cached with matching values
  and included as `opponent_range` in responses/exports. Other callers retain
  the two-value helper return unless they request `include_range=True`. No RNG
  draws, sampling rules, action probabilities or continuation rules change.
- `pokerai/web/static/index.html:93`: range panel, legend, selected-cell details
  and explicit empirical-sample limitations.
- `pokerai/web/static/app.js:192`, `:203`, `:209`, `:240`: selection/details,
  keyboard navigation, 169-cell rendering and response integration. Missing
  range data remains compatible with old responses; stale grids fade with EVs.
- `pokerai/web/static/styles.css:32`: distinct drawn, undrawn, blocked, selected
  and focused states, compact grid and combination details.
- `tests/test_web_ranges.py:23`, `:77`: six new classification, all-street
  combinatorial accounting, duplicate/blocker, hidden-deal independence,
  exact-rollout-correspondence, numerical parity and cache tests.
- `tests/test_web_http.py:64`: verify full range data in an actual handler reply.
- `tests/test_web_frontend.js:10`, `:91`: test DOM attribute/focus support plus
  actual grid handlers, 169 cells, blocker/undrawn distinction, combination
  weights, one tab stop, arrow keys and retained selection.
- `README.md:23`, `FRONTEND_NOTES.md:3`: range usage, API shape, compatibility,
  sample semantics, validation scope and visual-QA limitation.

Verification and measurements:

- Full Python suite: 84 tests passed in 13.772 s. All three JavaScript suites
  passed; modified app JavaScript passed syntax checks. Existing 43 legal-node
  fixtures still pass.
- Tests enumerate every legal opponent combination on each street and verify
  that total availability equals C(52-known cards, 2), all class/combination
  weights sum correctly, and blocked combinations receive no draws. A separate
  recording sampler proves the response histogram describes the actual hands
  used by rollouts, with unchanged EV/equity when range output is enabled.
- Sequential three-repeat nine-request diagnostic batches (model load excluded,
  samples=8, depth=1, seed=7): before median 258.05 ms; after median 173.26 ms;
  six value-cache hits in each batch. All nine old numerical signatures exactly
  match. Evidence: `results_overnight/2026-10-17/range_view_before.json:1` and
  `range_view_after.json:1`. Runtime varies between runs; do not attribute the
  observed timing ratio to this added feature or claim a speed improvement.
- Isolated warm-cache descriptive work on a 32-draw flop node: median 0.263 ms
  to build the 169-cell metadata; JSON encoding median 0.026 ms without range,
  0.325 ms with range. Response size 2,078 → 32,534 bytes. Five repeats × 200
  operations, alternating encoding order; excludes sampling, search, inference,
  rollouts, transport and browser rendering. Evidence:
  `results_overnight/2026-10-17/range_view_overhead.json:1`.
- `results_overnight/2026-10-17/range_view_samples.json:1`: complete seeded
  32-draw manual-player example, 30 distinct combinations, including a fully
  blocked AA cell. Replaying the sampler with seed 2045 reproduces it exactly.
- Original checkpoints, logo and historical results remain unchanged. Only
  distinct new evidence outputs were written; no packages/accounts/publications,
  extra chats/automations or subagents were used.

Limitations: this is a finite-particle, with-replacement histogram of EV/equity
samples, not a full posterior, entered range or solved strategy. Empty cells
can be possible; adaptive search uses separate samples. Direct combo editing
and observed-hand statistics remain unfinished. Rendered browser verification
is still unavailable; DOM checks do not establish visual layout correctness.

Next pass: a baseline-versus-player comparison at the same legal node, making
the assumptions for each column explicit and comparing sampled EVs as well as
action frequencies. The current Baseline policy tab shares the selected
opponent's EV estimates, so a genuine opponent-assumption comparison must run
both models and label the existing baseline as an approximation.

## Pass 3 - October 17, 2026, 03:15–03:23 Pacific

Status: complete. Clock checked before work: 03:15 Pacific, before the 07:00
cutoff. Inspected analysis, frontend, server, ranges and tests; relevant files
retained the preceding pass's timestamps and no intervening user changes were
found. Three scheduled follow-up passes remain; the heartbeat is unchanged.

Completed: optional side-by-side comparison of the selected opponent assumptions
against an unknown-opponent reference at the same node. Both columns use the
active policy mode, seed, sample count and lookahead setting. The reference is
an equal mixture of six synthetic styles at zero assumption strength; it is
not an equilibrium benchmark. The action rows show each column's frequency,
sampled EV/standard error, and selected-minus-reference frequency shift in
percentage points. Both complete model/range snapshots are exportable.

Changed files and current line locations:

- `pokerai/web/comparison.py:4`: align all legal actions, compute frequency
  deltas and per-action EV model shifts; collapse sizes unused by both columns.
  Two columns can have three distinct sizes in their union; each column still
  independently uses at most two, with passive actions preserved.
- `pokerai/web/analysis.py:18`, `:265`: comparison service runs the selected
  request and a copied unknown-opponent request, preserving all node/sampling
  inputs and reusing existing bounded caches. Original requests are not mutated.
  Ordinary `analyze` computations remain unchanged.
- `pokerai/web/server.py:59`, `:74`: add `POST /api/compare` through the existing
  local-origin, JSON-size/format validation and shared analysis lock.
- `pokerai/web/static/index.html:92`: optional Compare players panel with two
  labeled columns, per-action rows, collapsed unused sizes, assumptions and
  uncertainty explanations. The button requires a selected player profile.
- `pokerai/web/static/app.js:11`, `:114`, `:115`, `:232`, `:243`, `:255`, `:290`,
  `:301`: shared busy state, comparison stale-state handling, aligned rows,
  requests and rendering, late-response rejection, failure recovery and export
  inclusion only when the comparison matches the current analysis/spot.
- `pokerai/web/static/styles.css:32`: compact comparison columns, assumption
  headers, frequency/value rows and stale-state styling.
- `tests/test_web_comparison.py:25`, `:45`: five new row/service tests for
  independent-analysis parity, request preservation, zero-shift unknown
  identity, Baseline frequency invariance, current caches, 100BB preflop,
  top-two sizes and invalid settings/nodes.
- `tests/test_web_http.py:73`: real comparison-handler response, card
  validation and origin rejection.
- `tests/test_web_frontend.js:11`, `:21`, `:152`: class/focus/request harness
  and actual comparison handlers, busy controls, model headings, zero-weight
  sizes, shifts, stale input/export, late responses and error recovery.
- `scripts/benchmark_comparison.py:16`, `:26`, `:66`: reproducible nine-case
  comparison benchmark, numerical and range-hash replay assertions, cold/warm
  cache measurements and optional complete example output.
- `README.md:25`, `FRONTEND_NOTES.md:3`: workflow, API, assumption semantics,
  cached comparisons, export validity and limitations.

Verification and evidence:

- Full Python suite: 90 tests passed in 14.561 s. All three JavaScript suites
  and modified app syntax passed. The 43 legal-node fixtures still pass.
- Both comparison columns exactly match separate normal analyses. Unknown
  versus unknown has zero shifts. Baseline policy frequencies are invariant
  to the opponent model, while its EVs may change. Changed assumptions trigger
  the correct value-cache calculation. Every comparison preserves 100BB and
  hidden-card isolation through the existing validated observation path.
- Ordinary-analysis nine-case numerical signatures remain identical before
  and after. Three-repeat local median batches: before 174.73 ms, after
  219.87 ms, with six value-cache hits each time. Evidence:
  `results_overnight/2026-10-17/comparison_before.json:1` and
  `comparison_after.json:1`. Timing varied between runs; no speed improvement
  is claimed. The new comparison is optional and adds no second-model work to
  ordinary analysis.
- `results_overnight/2026-10-17/comparison_benchmark.json:1`: three repeats of
  nine comparisons (18 analysis columns) across preflop/flop/river and all
  three policy tabs, samples=8, depth=1, seed=7. Median initial batch 413.61 ms;
  repeated cached batch 8.57 ms. Initial batches reused values in 12 of 18
  columns; repeat batches reused all 18 complete results. All numeric
  signatures and sampled-range SHA-256 hashes match across repeats and caches.
  Model load, JSON transport and browser rendering are excluded; global
  feature/likelihood caches are not reset. These are local diagnostic costs,
  not universal latency guarantees or evidence of improved playing strength.
- `results_overnight/2026-10-17/comparison_example.json:1`: complete seeded
  flop/adaptive comparison for a 70% calling-station / 30% maniac assumption,
  strength 0.65, including both sampled ranges. Eight-world values can have
  large uncertainty; this example demonstrates sensitivity, not profitability.
- Checkpoints, logo and old evidence outputs retain prior timestamps. No
  packages, accounts, publications, subagents, extra chats or automations were
  used; all new experiment outputs have distinct names.

Limitations: the reference is a synthetic mixed prior and each EV column uses
its own assumed cards and continuations. Same seed does not ensure matching
draws; no paired uncertainty or full-policy adaptation profit is estimated.
No equilibrium/exploitability claim is supported. Rendered browser verification
remains outstanding; frontend tests are handler/DOM checks only. Direct combo
range editing and learned observed-player statistics are still unfinished.

Next pass: improve decision-node navigation with undo and a clearly labeled
local edit history, retaining saved-player snapshots, validated chip accounting
and comparison stale-state rules. Do not fabricate earlier-street hand history.

## User steering fix - October 17, 2026, 03:27–03:39 Pacific

User request: use poker intuition during every optimization, actively find
strategic nonsense such as open-folding AA, and fix simple demonstrated errors.
Status: complete for the clear no-fold cases below. Three scheduled passes
still remain; this user-triggered fix does not create or consume a heartbeat.
Clock checked before work: 03:27 Pacific, before the overnight cutoff.

Reproduction and reasoning:

- Fresh 100BB heads-up AA folded 3.6085% Adaptive, 5.5679% Neural, and 1.2138%
  Baseline. Unopened QQ/KK/AK and made royal flushes also had nonzero folds.
- The game engine correctly permits a human fold. The problem was unconstrained
  learned/heuristic probabilities and shallow sampled policies retaining fold
  mass in clear strategic no-fold situations. Softmax/entropy and heuristic
  smoothing do not guarantee poker correctness. These are policy constraints,
  not engine-legality changes or a claim that the checkpoint learned the fix.
- Introduced narrowly scoped, explicit rules: never fold AA preflop in this
  heads-up no-rake cash engine; never fold QQ/KK/AK from untouched blinds; never
  fold a made royal flush. KK after a raise and AA after the flop remain
  eligible to fold. No general never-fold rule for premium-looking cards.

Changed files and current line locations:

- `AGENTS.md:3`, `POKER_SANITY.md:1`, `OVERNIGHT_PLAN.md:11`, `:48`: make poker
  judgment and the audit mandatory for every project optimization, separate
  hard mistakes from review findings, and prioritize poker fixes over UI work.
- `pokerai/holdem/sanity.py:9`, `:17`, `:35`: versioned, narrow policy masks
  based only on hero/private and public cards. Royal detection has a bounded
  cache. Actual hidden opponent cards are never consulted.
- `pokerai/holdem/policies.py:42`: shared final decision normalization applies
  sanity constraints before the top-two sizing filter. Nonfold weights are
  renormalized; bet filtering preserves passive mass after this step.
- `pokerai/holdem/neural.py:75`, `:89`, `:134`, `:186`: constrained neural
  inference, distillation targets/masks, future PPO collection/update masks,
  and new artifact version metadata. Existing network weights are unchanged.
  Future training still explores available bet sizes under the existing setup.
- `pokerai/holdem/agent.py:32`, `:42`: both adaptive branches use the shared
  finalizer and disclose rule identifiers in diagnostics.
- `pokerai/holdem/search.py:30`, `:33`, `:43`, `:64`, `:128`: hero regret/average
  strategies, hero rollout decisions and traversed hero actions obey the same
  constraints; future CFR artifacts record the version. Synthetic opponent
  style likelihoods/predictions are not rewritten.
- `pokerai/holdem/experiments.py:29`: hero evaluation uses the shared finalizer.
- `pokerai/web/analysis.py:314`, `:341`: all three policy tabs apply the rules
  and export active rule/version metadata. Checkpoint training version remains
  0 for the original checkpoint; runtime rule version is 1. The sizing metadata
  explicitly says passive-mass preservation is after poker sanity constraints.
- `pokerai/web/static/index.html:86`, `pokerai/web/static/app.js:281`: show an
  explicit Strategy note when a poker sanity rule constrains a decision.
- `scripts/audit_poker_sanity.py:16`, `:60`: 90 reproducible cases spanning
  premium openings, AA versus raise/shove, royal flush, dangerous-flop AA and
  weak-hand opening review; three policies and three opponent assumptions.
- `tests/test_poker_sanity.py:33`, `:132`: six new tests cover all six AA suit
  combinations, both seats, raises/all-ins, normalization/two sizes, royal
  flushes on flop/turn/river, valid postflop folds, hidden-deal independence,
  neural/search/rollout protection, UI API metadata, and actual constrained
  future PPO collection/loss masks on a forced AA deal.
- `tests/test_web_frontend.js:91`: active-rule disclosure and compatibility
  with old responses without rule metadata.
- `README.md:29`, `BET_SIZING.md:69`: explain runtime safeguards, unchanged
  checkpoint and passive-mass normalization semantics.

Verification:

- Before audit: 72 no-fold-rule failures in 90 evaluated scenarios. After:
  zero. AA opening fold probabilities are exactly 0 in all three tabs.
  Evidence: `results_overnight/2026-10-17/poker_sanity_before.json:1`,
  `poker_sanity_after.json:1` and final-schema `poker_sanity_verified.json:1`.
  Seed=7, samples=4; these are deterministic behavioral checks, not strength
  estimates. The preliminary after file is preserved as its own snapshot.
- Full Python suite: 96 tests passed in 13.563 s. All three JavaScript suites
  and modified app syntax passed. The added PPO test uses a disposable
  checkpoint; the original 100BB PPO/CFR artifacts and logo retain their prior
  timestamps and sizes. No production retraining was performed.
- Strategy/value changes from the new policy constraints are intentional;
  do not expect old numerical analysis signatures to match. Historical speed
  reports remain historical; no new speed or playing-strength gain is claimed.
- Updated the EXISTING heartbeat prompt through automation_update to require
  `POKER_SANITY.md`, poker judgment and the audit on every remaining pass.
  Verified original automation id, thread, creation time, schedule, ACTIVE
  status and 07:00 cutoff are retained. No extra automation was created.

Remaining finding and next pass:

The old Baseline table opens 72o all-in at a fresh 100BB node about 29.3648%.
This occurs in the same Baseline policy for all three tested opponent profiles
(three review findings), not three independent strength measurements. It is
strategically suspicious and is now prioritized ahead of node navigation.
Investigate sparse blueprint support and the preflop sizing abstraction; use
larger seeded checks and poker reasoning. Do not call a probability threshold
proof of incorrect play or impose a universal exploit-blind ban without
examining context. Zero hard-rule failures is not evidence of a strong strategy.

Rendered browser verification remains outstanding. These explicit rules do not
constitute an equilibrium solution, empirical player calibration, or a broad
guarantee against bad poker decisions.

## Pass 4 - October 17, 2026, 04:15–04:25 Pacific

Status: complete. Clock checked before work: 04:15 Pacific, before the 07:00
cutoff. Read AGENTS.md, POKER_SANITY.md, the overnight plan and latest progress;
inspected actual policy, search, configuration, API and frontend code. Relevant
source timestamps matched the user-steering fix; no intervening code edits were
found. Two scheduled follow-up passes remain; no automation was added/changed.

Poker judgment and root cause:

- Reproduced the 100BB 72o opening shove: Baseline frequency 29.3648%. The
  underlying table row assigns 25.0882% to all-in; retaining two bet sizes
  renormalizes aggression to 29.3648%. Legal sizes really are 2BB, 3BB and 100BB,
  so this was not an action-index or chip-unit bug.
- The stored row is present in the original 324-entry, 100-hand, samples=8,
  depth=1 CFR artifact. No per-node training-decision counts were stored, yet
  inference used every stored row at full weight. Total training hands and
  counterfactual/particle visits do not establish support at this node.
- Independent terminal-only diagnostics integrate each synthetic opponent's
  fold/call probabilities over uniformly sampled legal hole cards and boards.
  No PPO/CFR continuation or action search is involved. Two seeds × 8,192
  worlds estimate the shove against the unknown mixture at -14.8161 BB
  (SE 0.4775; approximate 95% interval [-15.7520, -13.8801]) and -14.1991 BB
  (SE 0.4785; interval [-15.1369, -13.2614]). Folding is 0 future BB. Terminal
  chip-accounting tests independently match the engine: opponent fold +1.5BB;
  a called shove pays `200 * showdown_share - 99.5` future BB.
- This supports the local strategic concern within the current synthetic
  models. The tight-style case is close to zero and its first interval crosses
  zero. No universal all-in prohibition or real-player profit claim is inferred.

Implemented one shared blueprint reliability improvement:

- Legacy entries with missing node coverage use the heuristic fallback; the
  original table stays intact and inspectable. Missing counts are represented
  as null, separately from known zero counts and absent table rows.
- Supported estimates blend with the heuristic at `n / (n + 32)`, where n is
  actual dealt training decisions at the abstract information set. This is an
  explicit experimental shrinkage heuristic, not calibrated confidence or a
  convergence criterion. Future CFR training records these counts and schema.
- The Strategy panel and exports disclose the baseline source and coverage.
  Neural mode does not imply it uses the baseline component. The neural
  checkpoint, opponent likelihoods, engine legality and all-in availability
  are unchanged. A covered row can still assign probability to a shove.

Changed files and current line locations:

- `pokerai/holdem/config.py:11`: 32-decision prior setting, explicitly labeled
  as heuristic rather than a statistical guarantee.
- `pokerai/holdem/policies.py:149`, `:169`, `:180`, `:183`: coverage validation,
  source/provenance, fallback for unsupported rows and supported blending.
- `pokerai/holdem/search.py:110`, `:123`, `:133`, `:141`: count one actual dealt
  decision per trained node (not sampled worlds/search visits), persist support
  schema/prior, and load both legacy and supported artifacts explicitly.
- `pokerai/web/analysis.py:357`: baseline provenance in responses and exports,
  including whether the selected policy uses it.
- `pokerai/web/static/index.html:87`, `pokerai/web/static/app.js:283`: visible
  heuristic/blended baseline explanation, unknown/zero/unseen distinctions,
  recorded decision count and convergence limitation.
- `scripts/diagnose_opening_jam.py:21`, `:66`: reproducible terminal-only
  diagnostic with integrated fold/call behavior, standard errors and intervals.
- `tests/test_blueprint_support.py:21`: six new tests for legacy preservation,
  coverage blending, hidden-card isolation, null/zero/unseen counts, invalid
  support/schema handling, API source disclosure and terminal chip accounting.
- `tests/test_holdem_ai.py:107`: future training-count totals equal actual
  coverage decisions; counts/prior survive an artifact round trip.
- `tests/test_web_frontend.js:96`: fallback/weighted disclosure and Neural-tab
  compatibility using actual app handlers.
- `POKER_SANITY.md:46`, `OVERNIGHT_PLAN.md:48`: mark the checked jam resolved,
  retain it in the ongoing review, and explain the support heuristic/limitations.
- `README.md:31`, `FRONTEND_NOTES.md:3`: source behavior, schema semantics,
  original legacy table fallback and unchanged neural checkpoint.

Verification and durable evidence:

- Full Python suite: 102 tests passed in 14.084 s. All three JavaScript suites
  and modified app syntax passed. The 43 legal node fixtures remain passing.
- Mandatory audit: 90 cases, zero no-fold violations before/after; review
  findings decrease from three to zero. The checked 72o Baseline opening
  shove changes from 29.3648% to 0%. It remains a legal evaluated action.
  `results_overnight/2026-10-17/pass4_sanity_before.json:1` and
  `pass4_sanity_after.json:1` preserve both snapshots.
- All 90 per-action EV and standard-error mappings match exactly between
  snapshots (seed=7, samples=4); only intended policy frequencies change.
  Evidence: `results_overnight/2026-10-17/pass4_behavior_comparison.json:1`.
- Independent larger checks:
  `results_overnight/2026-10-17/pass4_opening_jam_ev.json:1` (seed 4181) and
  `pass4_opening_jam_ev_seed4182.json:1` (seed 4182).
- Original PPO/CFR files and supplied logo retain prior timestamps and sizes;
  no production training or artifact replacement was performed. Coverage
  artifact tests train only disposable temporary models. New results use
  distinct filenames. No packages, external accounts, publishing, chats,
  subagents or additional automations were used.

Limitations: the original legacy table currently contributes no learned row
without support metadata, so useful old entries may also be bypassed. The
heuristic fallback and 32-decision shrinkage are not solved poker strategies.
This pass does not establish overall policy strength, empirical opponent
calibration, profitability, convergence or a speed gain. Counts are at abstract
nodes and do not measure independent real-player observations. Browser visual
verification remains outstanding; DOM checks are not rendered-layout QA.

Next pass: rerun the poker sanity audit and inspect source/decisions again,
then improve local node undo/history with honest edit-history labels, preserved
player snapshots and current comparison/export invalidation. Earlier-street
hand history must remain explicitly unspecified. Final pass should integrate
verification and remove the heartbeat as planned before the 07:00 cutoff.

## Pass 5 — persistent study edits and exact player snapshots

October 17, 2026, approximately 05:13–05:23 America/Los_Angeles. Current time
was checked before starting (12:13 UTC), before the 07:00 development cutoff.
Read AGENTS.md, POKER_SANITY.md, the plan, latest progress and actual source.
Source timestamps matched pass 4; no intervening relevant user edits were
identified. Successful source edits and new result files verify write access.

Poker judgment first: ran the required audit to a new path, then inspected
actual action probabilities and EV/standard-error pairs in both positions.
All 90 cases have zero hard failures and zero jam-review findings. AA never
folds preflop, calls the full OOP shove 100%, and a made royal never folds.
The formerly suspicious 100BB 72o opening shove remains at 0% in all checked
tabs/profiles. Those behaviors include the disclosed explicit safeguards and
coverage fallback from prior passes, not newly learned strength.

Remaining judgment concerns: Neural opens 72o with the two ordinary raises
about 66.46% against the modeled unknown at this tested node; Baseline folds
AA about 27.69% on Ks Qh Jh facing 2BB into a 6BB prior pot. Both merit further
review. The latter is a postflop decision, outside the narrow preflop AA rule.
The four-world audit has very large continuation uncertainty (AA call EV on
that flop is +53BB ±19.58BB, one SE); frequencies come from imperfect policies
and are not the EV argmax. These are model-dependent concerns rather than a
proved universal error; no broad weak-hand aggression ban or postflop AA
no-fold rule was added. A clean audit is not evidence of a strong policy.

Completed improvement: an Edit history panel with Undo, Redo and direct
navigation among up to 40 complete spot snapshots. Cards, street, position,
node amounts/action, policy, quality/seed/depth and exact custom player
assumptions are restored together. Consecutive typing in one field is grouped
until blur/navigation, and returning to the original value removes an empty
undo step. Editing after undo replaces the redo branch. Invalid card/amount
drafts do not enter history; Undo restores the last valid node first. Refresh
loads the last valid edit, with the history cursor and redo branch retained.
When browser storage is unavailable, undo remains available in memory and the
status explicitly says so. Damaged history falls back without blocking study.

Two concrete persistence issues were fixed while adding navigation. Loading
a custom spot previously normalized/rescaled raw weights (7/3 became 70/30);
it now validates and retains the exact entered weights and request identity.
Previously a blank numeric input could persist as zero via Number(''); now
only valid complete nodes update the last-spot record. Restoring a node also
resets sizing bookkeeping, preserving chip totals on subsequent bet edits.
Old analysis/comparison keys are cleared on history restoration, so returning
to an identical payload does not revive old exports or a supposedly current
comparison. Fresh analysis/comparison is required. Saved collection additions,
updates and deletions remain separate from spot edit history.

Exact changed code and documentation locations:

- `pokerai/web/static/history.js:10`, `:23`, `:38`: bounded journal, independent
  snapshots, typing groups, draft recovery, undo/redo, branches and persistence.
- `pokerai/web/static/app.js:123`, `:149`, `:163`, `:168`: stored-spot validation,
  history controls, valid-only persistence, storage status and restoration.
  `:228` retains exact custom inputs; `:363`, `:375` bind/start the journal.
  `:115`, `:360` group field typing; `:22` reports storage-write success.
- `pokerai/web/static/index.html:12`, `:32`: load the module and accessible
  Edit history controls, current status and explicit scope labels.
- `pokerai/web/static/styles.css:32`: history controls/status layout.
- `pokerai/web/server.py:15`: whitelist/serve the new local JavaScript module.
- `tests/test_web_history.js:1`: journal behavior, bounds, deep-copy isolation,
  grouping/reversion, branch replacement, persistence and damaged storage.
- `tests/test_web_frontend.js:26`, `:222`: reusable app bootstrap plus actual
  handler checks for exact snapshots, incomplete drafts, decimal chip totals,
  reload/cursor retention, selector navigation, invalid storage, stale exports,
  preflop defaults and memory-only operation.
- `tests/test_web_http.py:45`: verify the actual new static route is served.
- `README.md:17`, `FRONTEND_NOTES.md:3`: usage, persistence and scope details.
- `OVERNIGHT_PLAN.md:40`: distinguish completed study edits from unfinished
  actual earlier-street hand replay. This progress section records the pass.

Verification and durable evidence:

- Full Python suite: 102 tests passed in 13.897 seconds, including real HTTP
  responses, inference, hidden-card isolation, 100BB/preflop and engine checks.
- All four JavaScript suites passed, including the 43 legal node fixtures,
  existing player/range/comparison controls and the added history regressions.
  All four frontend JavaScript files passed syntax checks.
- `results_overnight/2026-10-17/pass5_sanity_before.json:1` and
  `pass5_sanity_after.json:1`: 90 cases, zero hard violations, zero review
  findings in both snapshots. Original policies and engine were not modified.
- `results_overnight/2026-10-17/pass5_behavior_comparison.json:1`: all 90 action
  frequencies, EVs and standard errors match exactly before/after (seed 7,
  four sampled worlds). This is output parity, not a speed/strength claim.
- Original PPO/CFR checkpoints and supplied logo retain their prior sizes and
  timestamps. Training tests use disposable temporary models only. No original
  model or historical output was replaced. No new dependencies, external
  accounts, publishing, chats, subagents or additional automations were used.

Limitations: this is browser-local study-edit navigation, not a verified full
hand action replay. Earlier-street actions remain unspecified. Only complete
frontend-valid inputs are journaled; Python independently validates the actual
legal poker node before analysis. Results are not persisted as history entries.
Rendered browser verification remains unavailable after the earlier tool
timeouts; DOM/HTTP tests do not establish visual layout or real-browser QA.
Poker models remain approximate, with the strategic review concerns above.

Next/final scheduled pass: check time, rerun the poker audit, inspect those
suspect ordinary opens/small-bet defenses with larger samples if useful,
resolve demonstrated regressions, finish integrated verification/documentation,
then remove the existing heartbeat and summarize durable overnight results.
One scheduled follow-up remains. Start no new work at/after 07:00 Pacific.

## Pass 6 — final river correctness, strategic review and shutdown

October 17, 2026, approximately 06:17–06:29 America/Los_Angeles. Current time
checked before work: 13:17:42 UTC = 06:17:42 Pacific, before the 07:00 cutoff.
Read AGENTS.md, POKER_SANITY.md, the plan/progress and actual source. Inspected
source timestamps matched the previous passes; no intervening relevant user
edits were found. This was the final scheduled pass, not a new overnight loop.

Poker judgment and reproduction:

- Started with a distinct 64-world audit: 90 cases, zero hard violations and
  zero old deep-jam review triggers. Inspected actual AA/72o probabilities and
  EV/SE pairs rather than interpreting the exit code as strategic quality.
- Found an unquestionable new error: unbeatable river hands could fold. On the
  shared rainbow Broadway board As Kd Qh Jc Ts with 7h 2d, Baseline folded
  68.995% in the tested IP node. Calling 2BB into the current 8BB pot guarantees
  +3BB future net return because every opponent holding ties and no better
  hand is possible. Ordinary quads, nut flush/straight and dry top-set cases
  also had nonzero folds. Reproduced five classes × two positions × three tabs
  in `results_overnight/2026-10-17/pass6_river_before.json:1` (30/30 cases).
- Added an exact final-board proof against all 990 legal opponent holdings,
  using only known cards. The shared mask now removes fold weight for these
  unbeatable river hands in hero inference/search/rollouts and future training.
  This is an explicit safeguard, not newly trained strength. Original models
  stay intact; future artifacts report sanity version 2.
- Kept the rule narrow: only the river (existing royal protection remains on
  all streets). Weaker than trips exits early. Actual hidden cards and assumed
  player ranges are never consulted. Counterexamples permit folding a nut
  flush or even quads when a straight flush can beat them, and earlier-street
  nuts remain vulnerable. Engine legality still allows a human fold.
- Also fixed a reusable evaluator bug found during seat checks: showdown
  equity was always for absolute seat 0. It now follows obs.player. The new
  regression verifies a royal flush returns 100% equity in both seat numbers.
  Browser nodes already use observing seat 0, so their semantics are retained.

Changed source and exact current locations:

- `pokerai/holdem/sanity.py:10`, `:19`, `:36`: version 2, bounded cached exact
  river proof and shared `river_unbeatable_no_fold` rule. At most 4,096 proof
  results are retained. Original preflop/royal rules remain in effect.
- `pokerai/web/analysis.py:243`: index hero/opponent equity by observing seat.
- `pokerai/web/static/app.js:339`: disclose river proof and possible shared ties
  in the existing Strategy sanity note.
- `scripts/audit_poker_sanity.py:16`, `:63`, `:87`: add ten river nodes to the
  three-mode/three-profile audit; separately flag loose 72o ordinary opens and
  suspicious AA small-bet folds. Three Monte Carlo SEs is a review heuristic,
  not a calibrated confidence bound or a cure for systematic model bias.
  --require-clean still fails hard violations only; reviews must be inspected.
- `tests/test_river_sanity.py:41`, `:57`, `:65`, `:77`, `:85`, `:97`, `:107`:
  seven tests for both positions/absolute seats, exact hidden-card isolation,
  independent five-card ranking proof, vulnerable counterexamples, exact shared
  pot return, neural/search/agent masks, web disclosure and evaluator equity.
- `tests/test_poker_review_audit.py:5`: two tests distinguishing review classes
  and avoiding a three-SE trigger for a noisy or zero-fold case.
- `tests/test_web_frontend.js:102`: actual handler renders the shared-nuts rule.
- `POKER_SANITY.md:28`, `:50`, `:59`: proof scope/cost, model separation and
  expanded audit semantics. `README.md:19`, `FRONTEND_NOTES.md:3`: user/API notes.
- `OVERNIGHT_RESULTS.md:1`: consolidated durable results, how to launch, exact
  remaining quality gaps and local measurement limits. `OVERNIGHT_PLAN.md:8`:
  final completion and schedule removal. This entry completes the progress log.

Verification and measured results:

- Full Python suite: 111 tests passed in 16.842 seconds. All four JavaScript
  suites and all four frontend syntax checks pass. Existing 43 legal node
  fixtures, hidden-card isolation, defaults, preflop, cache, comparison and
  history workflows remain passing. No production training was performed.
- `pass6_river_after.json:1`: all 30 reproduced unbeatable-hand fold cases
  change to 0%; equity matches before in each case. Shared-nuts call EV is
  exactly +3BB, tested independently through the real engine. Original files
  are preserved in the same results directory.
- `pass6_sanity_before.json:1`: original 90 cases at 64 worlds. Expanded
  `pass6_sanity_after.json:1`: 180 cases, zero hard violations, old review
  triggers only. Final `pass6_sanity_final.json:1`: 180 cases, zero hard
  violations and 12 newly explicit strategic review findings (three 72o
  ordinary-opening concerns and nine AA small-flop-bet defenses). No deep 72o
  opening jam findings. These review flags were previously not implemented;
  their addition must not be described as a new strategic regression.
- `pass6_extended_review.json:1`: two independently seeded 2,048-world value
  runs for four 100BB/player nodes: 72o SB open, 72o BB after limp, AA small-flop
  bet in both positions. Adaptive frequencies use 64-world search, recorded
  separately from the larger EV draws. Unknown opponent is the six-style prior.
  SB ordinary-raise values are about −6.4 to −7.6BB with SE 1.0–1.1BB while
  Neural still opens about 66.46%. AA call estimates range +38.5 to +44.6BB,
  SE 1.2–1.4BB, while policies retain folds. These are unresolved model/policy
  concerns under imperfect neural continuations, not solved values or evidence
  of real-player profitability. A universal postflop AA rule was not added.
- `pass6_timing_before.json:1`, `pass6_timing_after.json:1`,
  `pass6_river_cost.json:1`: sequential three-repeat nine-request diagnostic
  median 164.10→164.96 ms (+0.52%), with identical nine seeded signatures.
  This small difference is not evidence of a speed gain or meaningful general
  regression. New cold river-nut proof checks cost roughly 10–18 ms across
  the tested classes; 1,000 cached checks total roughly 0.16–0.19 ms. Costs
  exclude model loading and are local diagnostics, not latency guarantees.
- Original checkpoint/logo sizes and timestamps still match prior records:
  PPO 178,284 bytes (Oct 14 22:56:25), CFR 99,018 bytes (Oct 14 22:55:59), logo
  67,628 bytes (Oct 14 19:08:47). All new evidence has distinct filenames.

Shutdown and remaining work:

Deleted `optimize-supernit-academy-tonight` with automation_update in this
final scheduled pass. The app returned deleteStatus=deleted; the matching
automation.toml no longer exists. No further overnight pass is scheduled.
No packages, publishing, external accounts, outreach, chats, subagents or
additional automations were used.

Strategic quality remains unfinished despite the proved-rule fixes. Future
user-directed work should prioritize the exposed policy/value disagreements,
held-out opponent calibration and distinctly saved training experiments.
Direct per-combo range editing, UI evidence learned from observed hands, full
legal earlier-street replay and rendered browser QA also remain outstanding.
DOM/HTTP checks are not visual verification. This run establishes neither
certified GTO nor solved ranges, professional strength or profitability.

## November 30, 2026, manual optimization

- `pokerai/holdem/engine.py:20` shares the call pot-odds calculation with
  the opponent heuristics (`policies.py:80`), neural inputs (`neural.py:39`),
  and study response (`pokerai/web/analysis.py:358`). Facing 40 BB in a 46 BB
  pot with 10 BB behind, the policy input now uses 10 / 26 (38.46%) instead
  of 40 / 86 (46.51%), because the extra 30 BB is returned. Regression
  coverage in `tests/test_web_analysis.py:206` checks both positions and
  compares the heuristic with the equivalent matched-size bet.
- `pokerai/holdem/opponent.py:87` reuses observation values and evaluates
  only styles with nonzero posterior weight when choosing a rollout action.
  A benchmark of 600 calls with the Calling Station profile reduced the
  median from 196 ms to 61 ms, with six style evaluations reduced to one
  per call. The three-spot benchmark reproduced the same seeded outputs
  and did not establish a full-analysis speed gain.
- All 125 Python tests and four JavaScript suites passed. The before and
  after 180-case reports in `tmp/ponytail-20261130/` match exactly, with zero
  hard-rule violations and twelve existing strategy flags on 7–2 offsuit
  opens and pocket aces facing small flop bets.
