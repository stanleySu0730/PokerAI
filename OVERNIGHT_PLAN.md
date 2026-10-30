# SUPERNIT Academy overnight development

User request: optimize repeatedly tonight toward a polished GTO Wizard-like
study experience with player modeling. This work is authorized in the existing
local project and chat. User-facing reports must link changed files and lines.

Window: early morning October 17, 2026, America/Los_Angeles, ending at 07:00.
Final scheduled pass completed October 17 before the cutoff. The existing
heartbeat was deleted through automation_update; no further pass is scheduled.
See `OVERNIGHT_RESULTS.md` and the final entry in `OVERNIGHT_PROGRESS.md`.
The chat heartbeat `optimize-supernit-academy-tonight` scheduled six hourly
follow-up passes. Read `OVERNIGHT_PROGRESS.md` before every pass. Do one bounded
improvement with meaningful verification, then record the outcome and next step.
Read `POKER_SANITY.md` as well. Every optimization must include poker judgment
and the sanity audit; reproduce and fix clear strategic mistakes before UI or
speed improvements. Treat review findings separately from proven invariants.
Do not launch duplicate development loops or subagents. On the final scheduled
pass, or when the cutoff is reached, stop and remove the heartbeat if it still
exists; report the completed work and any outstanding limitations.

## Preserve

- SUPERNIT Academy name and user-supplied logo.
- Default 100BB per player; full-hand training includes preflop.
- Two retained bet/raise sizes plus fold/check/call; keep passive mass intact.
- Hidden-card isolation, valid betting/chip accounting, old saved spots.
- Original model files and historical benchmark outputs.
- Honest distinctions between sampled research policies and certified GTO.

## Priorities

0. First pass now: measure analysis speed, optimize safe branch copying and
   reuse of identical rollout estimates, and prove seeded output parity.
1. Player-model editor: named locally saved players, editable style/tendency
   assumptions, explicit confidence/evidence labels, and backend validation.
   Ensure settings change range sampling and opponent continuation behavior.
2. Show ranges: a useful 13x13 view of the assumed/sampled opponent range with
   card blockers, combo weights, and clear sampled-versus-entered labels.
3. Baseline-versus-player study: compare action strategy and EV under selected
   player assumptions, avoiding fabricated equilibrium or exploitability labels.
4. Improve decision-node navigation and hand-history replay, with legal state
   transitions, undo, and persistence. Preserve the current simple spot API.
   Pass 5 adds bounded, persistent study-edit undo/redo and exact player
   snapshots. Earlier-street hand replay remains unfinished and unspecified;
   edit history must not be presented as actual poker action history.
5. Strengthen validation and evidence: independent opponent cases, adaptation
   checks, cached/uncached performance, and browser checks when accessible.
6. Final pass: fix demonstrated regressions, verify the finished workflows,
   consolidate documentation and exact code links, and stop the heartbeat.

These are priorities, not a claim that every large feature can be completed in
one pass. Prefer a smaller working improvement to a broad unfinished change.
Respect user edits. If code has changed since a prior pass, inspect it first.
The user's October 17 steering prioritizes simple poker correctness issues
such as folding preflop AA. Pass 4 resolved the checked weak-hand deep open jams
through blueprint coverage weighting. Keep reviewing poker decisions and the
audit before resuming the planned node-navigation work.

## Verification

Use `C:\Users\stanl\anaconda3\envs\torch_env2\python.exe` for the project.
Use the bundled Node executable for the JavaScript suites. Run focused tests
while working and the applicable full suite before reporting an integrated
change. For performance changes, save before/after measurements and verify
seeded numerical parity or explicitly explain any intended algorithm change.

Local browser tooling has repeatedly timed out reaching the local server. If
that persists, document the limitation; do not represent DOM stubs or syntax
checks as rendered browser verification.

## Public product references

- https://help.gtowizard.com/study-mode/
- https://help.gtowizard.com/how-to-use-the-range-builder/
- https://blog.gtowizard.com/profiles_explained_modeling_exploitable_opponents/

Use these as feature inspiration. GTO Wizard already documents player profiles;
SUPERNIT's current finite-style model is an approximation, not evidence of
parity with that service. Do not copy proprietary data or require its account.
