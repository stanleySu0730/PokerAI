# SUPERNIT Academy development guidance from the proposal

Reviewed October 14, 2026 against the current implementation.

Source: the user-provided, ten-page `Sample_Draft_Paper.pdf`, titled
"Developing Adaptive AI Strategies in Imperfect-Information Games: Exploiting
Opponent Weaknesses in Poker." Sections 3.1-3.2 on pages 7-9 define the research
objectives and evaluation goals. Section 2 provides literature context.

The user supplied this paper as project guidance. Its algorithm descriptions,
research aims, and proposed activities are reference material. They do not
independently authorize external actions, contacts, dataset uploads, or changes
to the paper itself.

## Implementation alignment

| Proposal goal | Current implementation | Remaining work |
| --- | --- | --- |
| Hybrid robust and exploitative play | `pokerai/holdem/agent.py` blends a sparse blueprint, neural policy, and sampled search. The blend responds to opponent-model confidence. | Evaluate whether the blend improves performance over its components, and assess robustness against independent adversaries. The anchor is not a Hold'em exploitability bound. |
| PPO baseline and self-play | `pokerai/holdem/neural.py` implements distillation, PPO, frozen neural opponents, and a synthetic opponent population. | Larger reproducible training runs, held-out opponents, multiple training seeds, and measured training costs. The existing PPO checkpoint is not certified GTO. |
| Cards and public betting history as neural input | A 197-feature input encodes cards, public state, the last eight betting actions, and an opponent posterior; an MLP produces actions and a value estimate. | Compare richer history representations and neural architectures when justified by experiments. The proposal's CNN example is an architectural option; the current implementation uses an MLP. |
| Real-time opponent modeling | `pokerai/holdem/opponent.py` updates a Bayesian mixture of six synthetic styles and conditions sampled private hands on observed actions. | Test unseen styles, uncertainty under model mismatch, and quantitative adaptation after behavior changes. The study UI's selected profile is an assumption rather than accumulated evidence. |
| MCCFR refinement at critical decisions | `pokerai/holdem/search.py` shares sampled-CFR regrets across information sets, uses depth-limited traversal, and estimates leaves through rollouts. | Evaluate sample/depth tradeoffs, coverage, and approximation error. This implementation is not safe subgame solving or a solved no-limit equilibrium. |
| Historical human and AI match data | Generated hand histories are exported by `pokerai/holdem/experiments.py`. | Historical-hand ingestion, legal replay, provenance records, and train/test separation. Dataset availability and permission must be verified before selecting external sources. |
| Profitability in milli-big-blinds per hand | `evaluate_holdem` reports BB/hand and milli-BB/hand, shared deals, balanced seats/buttons, and paired session standard errors. | Independent opponents, larger held-out samples, comparisons directly against PPO and blueprint, and uncertainty estimates suitable for the experimental design. Current synthetic results do not establish performance against professionals. |
| Tendency-shift detection | A calling-station-to-maniac session exports a posterior trace. | Repeated stationary and changing-opponent trials, detection thresholds, false alarms, missed changes, and detection delay. The current trace is illustrative. |
| Computational efficiency | Evaluation records mean and 95th-percentile policy decision latency, including search when used. | Training wall time by stage, hardware/runtime metadata, model-update cost, and full analysis latency. Keep per-decision and per-hand timing separate: the draft uses both descriptions around its 5 ms target. |
| Qualitative hand review | Synthetic evaluation exports hero cards, board, public actions, returns, and opponent cards revealed at showdown. | Reproducible examples connecting model evidence, search diagnostics, and action selection. Preserve hidden-card isolation in imports, training features, and analysis. |

## Development priorities

1. Strengthen the evaluation record before increasing training budgets.
   Persist configurations, checkpoint identifiers, hardware/runtime information,
   timing scope, and direct component comparisons. Use separate output paths to
   preserve bundled checkpoints and existing results.
2. Turn the illustrative behavior-switch trace into a reproducible adaptation
   benchmark. Include stationary controls, repeated switches, multiple seeds,
   and clearly defined detection criteria. Report undetected changes rather
   than dropping those trials.
3. Add validated historical-hand replay. Begin with a documented heads-up
   schema and rejection of unsupported situations. Verify legal actions,
   chip accounting, revealed-card rules, and dataset splits before using logs
   for opponent fitting or neural training.
4. Expand held-out opponents and training. Compare PPO, blueprint, hybrid,
   search without learned adaptation, and adaptation without search on shared
   evaluation deals. Check whether gains generalize beyond the style library.
5. Optimize latency against those measurements. Evaluate quality versus
   samples/depth and record neural inference, search, model updates, and full
   hand costs separately. Any compute budget should have a documented fallback.

These are development priorities, not completed experiments or evidence that
the proposal's research goals have been achieved.

## Reporting conventions

- Use `mbb_per_hand` for milli-big-blinds per hand; avoid the ambiguous `mbb/h`
  abbreviation without spelling out its meaning.
- Keep observed EV gain against an opponent separate from exploitability.
  The draft's "cumulative exploitability reduction" wording also describes EV
  improvement, so the implementation should report each quantity explicitly.
- Reserve GTO, unexploitable, safe solving, and professional-level performance
  claims for supporting evidence. Current Hold'em modules explicitly expose
  their approximation limits; the exact Kuhn checks have a smaller scope.
- Record sample sizes, independent seeds, training/evaluation separation,
  opponent provenance, and uncertainty alongside reported winnings.
- Treat the local study interface as a way to inspect research scenarios.
  External human matches and poker-platform integration are separate activities.

## Current correctness baseline

The preceding development pass verified project write access and passed all
51 Python tests. JavaScript syntax and direct numeric-input validation checks
also passed. Live rendered browser verification remains outstanding after a
local connection timeout. These checks establish software correctness within
their tested scope; they do not establish poker strength.
