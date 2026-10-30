# SUPERNIT Academy Study frontend

October 17 final poker pass: the Strategy sanity note now explains `river_unbeatable_no_fold`, including shared nuts that can tie. Version 2 proves that no unblocked opponent holding beats the hero's final river hand; the shared policy mask applies this to runtime inference, hero search/rollouts and future training. Earlier-street nuts and vulnerable made hands retain fold availability. The original checkpoints remain unchanged and their training version is still reported separately. A reusable evaluator indexing bug is also corrected: equity follows `obs.player`, including absolute seat 1, instead of always reporting seat 0. Browser spots already use observing seat 0, so that web path retains its equity semantics.

October 17 study edit history: the builder has Undo, Redo and a selector for up to 40 complete local spot snapshots. `static/history.js` holds the bounded journal under `supernit.history.v1`; `static/app.js` validates stored snapshots, records completed edits and restores cards, position, street, amounts, opponent action, policy, simulation settings and exact custom player inputs. Consecutive typing in the same field is grouped until blur or navigation; typing back to the original value removes the empty step. New edits after undo discard the redo branch. Invalid drafts do not enter the journal; Undo first restores the latest valid node, and refresh loads the last valid edit. History and its cursor survive refresh. Damaged or unsupported history is ignored without blocking the app. Browser storage failures still allow in-memory editing and analysis.

Player assumptions are copied into every snapshot, independent of later changes to saved players. Loading a custom spot retains the exact entered weights instead of rescaling them, preserving request identity. Undo/redo resets node-sizing bookkeeping to the restored amounts, so later bet edits preserve chip totals. Restoring a snapshot marks displayed results and comparisons stale and blocks JSON export until fresh analysis; history stores inputs, not analysis outputs. Saved-player and saved-spot collection save/delete operations are managed separately. This is study-edit navigation, not a replay of earlier poker actions; earlier streets remain unspecified. Frontend handler and journal tests cover branches, invalid drafts, typing groups, exact player snapshots, decimal chip accounting, reload, corrupt storage and stale exports; the real HTTP route serves the new module. Rendered browser verification remains outstanding.

October 17 blueprint coverage: the Strategy panel discloses whether its baseline component uses a heuristic fallback or a coverage-weighted CFR estimate. `AnalysisService` adds `blueprint` provenance to every response/export, with source, table hit, nullable node-decision count, table weight, prior strength, reason and whether the active mode uses this component. Neural mode hides the baseline note. Unknown coverage is `null`, not zero. A known zero count and an unseen node have separate explanations. The original legacy table lacks counts, so it currently uses the heuristic despite preserved stored rows. Future CFR artifacts record actual dealt-decision support and use explicit experimental shrinkage; counts do not certify convergence or represent observed player evidence. Existing response fixtures without provenance remain compatible.

October 17 opponent comparison: `POST /api/compare` accepts the unchanged spot schema. `AnalysisService.compare` validates/analyzes the selected player, then analyzes a copied request with `opponent: "unknown"` and no custom model. Node, mode, seed, samples and depth stay fixed. `comparison.py` aligns all legal actions and returns selected-minus-reference frequency deltas in percentage points and per-action EV model shifts. Both complete analysis snapshots, ranges and manual-evidence labels are returned. Existing full-result/value caches are reused; there is no added comparison work in `/api/analyze`. The reference is a uniform six-style prior at zero assumption strength, not an equilibrium baseline. Same seeds do not guarantee matching opponent draws, and EV differences across models are not measured adaptation profit or exploitability. The Baseline tab's frequencies are independent of opponent assumptions.

The optional comparison panel uses the active policy tab in both columns. Busy state prevents overlapping requests; changes mark old comparisons stale, late replies cannot replace a changed spot, and exports include a comparison only when it matches the current analysis. Each column independently retains at most two bet sizes, although their displayed union can contain three. Sizes unused by both are collapsed. Backend tests compare both columns to independent analyses, verify unknown-model identity and Baseline invariance, cache behavior, input preservation and 100BB preflop nodes. HTTP and actual frontend-handler tests cover the new route, validation, comparison states, stale replies, failure recovery and current-only export. Rendered browser verification remains outstanding.

October 17 range viewer: `ranges.py` builds a conventional 169-class matrix from the exact opponent hands already sampled by `evaluate_actions`. The web response adds `opponent_range` with source `analysis_samples`, draw count, unique combinations, sampling seed, known blocked cards, available/blocked combination counts, class draw counts/weights and individual drawn combination counts/weights. No extra hands or RNG draws are introduced. Range data is cached together with the matching EV/equity results, and exports include it. The optional `include_range` argument preserves the existing two-value `evaluate_actions` return for other callers. This does not alter the opponent sampler, style assumptions, training or runtime bet-size rules.

The grid in `static/index.html` and `static/app.js` uses distinct fully-blocked and not-drawn states; class selection shows suit combinations. A single tab stop and arrow keys navigate all 169 cells. Stale results fade with the analysis. All percentages are fractions of all rollout draws, not fractions of available combinations. Samples are finite and drawn with replacement; adaptive strategy search uses separate samples. Six added range tests plus existing HTTP/frontend integration cover exact rollout correspondence, blockers on all streets, class orientation, duplicate aggregation, hidden-deal independence, cache reuse and keyboard behavior. The full Python suite passes 84 tests; all three JavaScript suites and syntax checks pass. Rendered browser verification remains outstanding.

October 17 player editor: `static/player.js` validates and normalizes named style mixtures; `static/app.js` saves up to 20 players under `supernit.players.v1` in browser local storage. A custom spot carries `opponent: "custom"` and `player_model: {name, weights, confidence}`. Weights must specify the six existing style names, be finite numbers between 0 and 100, and have a positive total. Confidence is a manual assumption-strength input from 0 to 1. `player_model.py` independently validates the request; `AssumedOpponent` uses normalized weights in the existing action-likelihood, card-range and continuation model. Responses explicitly identify manual evidence and zero observed hands. This adds no learned statistics, new neural features, model training, or model files.

Saved spots and exports carry the custom model snapshot, while old spots and preset API requests remain compatible. Rollout values key on the model's behavior signature (weights and assumption strength), allowing renames to reuse values while behavior changes trigger recalculation. Six new player tests plus an HTTP integration case bring the full Python suite to 78 passing tests; all three JavaScript suites and syntax checks pass. Nine seeded preset analyses exactly match the prior optimized baseline (`results_overnight/2026-10-17/player_editor_parity.json`). A three-repeat diagnostic batch median was 167.77 ms with six value-cache hits per batch; timings vary between runs and are not evidence of a speed improvement from this editor. Rendered browser verification remains outstanding.

Overnight optimization on October 17: simulations now copy only mutable state
containers, and matching action-value/equity computations are reused across
policy tabs and search depths. A 64-entry value cache is separate from complete
result caching; the UI shows **EV reused** when appropriate. All 71 Python tests
and both JavaScript suites pass. Controlled local timing and exact seeded-output
parity are recorded in `OVERNIGHT_PROGRESS.md` and `results_overnight/2026-10-17/`.

The final strategy now retains two bet/raise sizes at most, alongside legal fold/check/call actions. Candidate sizes are half-pot, pot, and all-in; ranking uses policy probability while preserving fold/call and total aggression weight. Unused candidates appear in a collapsed **Other evaluated bet sizes** section marked **Not used**. All 68 Python tests and the JavaScript checks pass. See `BET_SIZING.md` for implementation details; visual browser verification remains outstanding.

## Opponent action selection (October 15, 2026)

The **Game node** panel now includes **Opponent's last action**: Infer from
amounts, No action yet, Check, Limp / Call, Bet, Raise, or All-in. Unavailable
actions are disabled for the street/position. The selector describes the action
leading to a live hero decision; a fold or a postflop call that completes the
round is not a new decision on that street.

Selecting an action adjusts the pot and remaining stacks while preserving the
entered starting stacks and prior-street pot. Change **Amount to call** to edit
the opponent sizing. For a raise, **Your bet already on this street** is now
beside the action selector. Sizing edits in an explicit node also update pot
and stacks; manually edited pot/stack values remain available. The preview
shows the street, opponent action, and hero decision before analysis.

The request includes an optional `opponent_action` field. Python validates the
selection against the actual reconstructed engine events. Analysis history
distinguishes checks, calls, bets, raises, and all-ins. The selected action is
saved/exported with the spot; older saved spots default to automatic inference.
Earlier-street history remains unspecified.

Source: `static/node.js` contains independently testable node arithmetic;
`static/app.js` connects it to inputs, persistence, and the preview;
`analysis.py` validates engine actions. `server.py` serves the additional script.

Verification: all 60 Python tests pass. Both JavaScript suites pass, including
43 node fixtures that also replay legally through Python at 100BB per player.
The app-handler checks cover selection, decimal sizing, partially cleared
inputs, saved/legacy spots, and preflop controls. The browser preview connection
timed out; rendered-layout verification remains outstanding. The temporary
preview server was stopped.

Training defaults now use 100BB per player and the `holdem_100bb_*` checkpoints. The browser reads actual training-stack/preflop metadata from `/api/health`; fresh preflop and postflop inputs use the same starting stack. `TRAINING_100BB.md` documents the initial run and measured coverage. Saved spot amounts remain unchanged.

The app uses the supplied SUPERNIT Academy logo at `pokerai/web/static/supernit-academy-logo.jpg`, copied unchanged from the user's image. It appears in the sidebar and as the browser icon; the mobile header adds a readable brand label beside the complete logo. Browser titles, exports, server messages, PyCharm configuration labels, and the `Open_SUPERNIT_Academy.cmd` launcher use the new name. Existing saved-spot storage keys and Python package paths remain compatible.

Branding verification: all 17 web analysis/HTTP tests pass, JavaScript syntax passes, and the logo route serves bytes matching the supplied image. The logo is included in Python package data. Rendered browser verification remains outstanding as described below.

Launch with `python main.py ui` or `Open_SUPERNIT_Academy.cmd`. PyCharm has a **SUPERNIT Academy Study UI** run configuration. The server runs on loopback and opens the local browser address; it loads the included Hold'em model and blueprint once at startup. It adds no web-framework or front-end package dependencies.

Implemented interactions: seven hand/board slots, a 52-card picker with duplicate prevention and keyboard navigation, street selection, pot and stack inputs in BB, position and assumed opponent profile, quality/depth controls, adaptive/neural/baseline action distributions, Monte Carlo action values with standard errors, sampled showdown equity, correct capped-call pot odds, effective SPR, visible current-street context, browser-local saved spots, stale-result detection and JSON export.

The API accepts a live hero decision. It infers a minimal legal current-street line through the real Hold'em betting engine. Past streets are represented by a matched pot without action history. Unsupported or inconsistent situations return a validation error; the UI does not invent a result for them.

Action values are future net-chip changes from the entered spot, estimated using neural-policy continuations and a fixed assumed opponent type/range model. Fold has value zero. These estimates are not solved equilibrium values and can disagree with the most frequent action. Known opponent profiles describe assumptions rather than observed evidence. Unknown mixes the six synthetic hypotheses. Full-game GTO strength remains unverified.

Validation: 16 new Python tests cover card collisions, preflop and postflop state construction, decimal BB amounts, raises and all-ins, actual model output, cache behavior, a river royal flush, fold EV, capped-call pot odds, complete HTTP responses, static asset serving, invalid requests and local-origin checks. The full suite now contains 50 tests. JavaScript syntax was checked with Node.

Follow-up validation on October 14, 2026: all 51 Python tests pass, including a regression that submits excessively nested JSON, checks for a clear HTTP 400 response, and then verifies that a normal analysis still succeeds. Blank numeric inputs are now rejected by the frontend rather than silently converted to zero; errors use the field's visible label. JavaScript syntax and direct validation checks pass, including explicit zero values for all-in scenarios. A live browser connection to the local preview server timed out, so rendered browser verification remains outstanding.

The live browser tooling failed to initialize, loopback requests from the development sandbox were blocked, and an isolated headless-browser process could not start successfully. Consequently full rendered-layout and browser-interaction verification remains outstanding. A normal user launch outside the development sandbox is the intended runtime. The local preview server used during development has been stopped.

Source: `pokerai/web/analysis.py`, `pokerai/web/server.py`, and `pokerai/web/static/`. Assets are included in Python package data. The production frontend always calls the real Python service. Network-isolated preview fixtures used for internal checks are outside the project and are not included in the deliverable.
