# Historical 20BB Texas Hold'em implementation and validation

The default model has since moved to 100BB per player with recorded preflop coverage. See `TRAINING_100BB.md` for the current run. The measurements below describe the earlier 20BB experiment.

Verified on October 14, 2026 with the existing `torch_env2` interpreter, PyTorch 2.5.1 and NumPy 1.26.4, on CPU.

## Implemented scope

Heads-up no-limit Texas Hold'em: standard deck, two hole cards, preflop/flop/turn/river betting, blinds, position, arbitrary legal integer raises, short all-in raises, automatic all-in runouts, unmatched-bet refunds, exact showdown evaluation, split pots and net-chip rewards. The AI uses five masked actions: fold, check/call, half-pot, pot and all-in.

The research pipeline now runs on Hold'em rather than only Kuhn: sparse truncated-CFR blueprint, neural-policy distillation, PPO with population/self-play rollouts, Bayesian opponent modeling with hidden-card marginalization, range-conditioned chance-sampled CFR search, and synthetic component benchmarks.

## Correctness checks

**34 automated tests pass** across Hold'em and the retained Kuhn reference implementation. Twenty tests directly exercise Hold'em:

- The direct seven-card evaluator agrees with an independent enumeration of all 21 five-card subsets on 500 random hands; named cases cover all nine categories, wheel straights, two trips, three pairs and board ties.
- 600 randomized legal Hold'em hands conserve chips and zero-sum rewards with unequal stacks, alternating buttons and all-in outcomes.
- Explicit checks cover the big blind's preflop option, postflop order, all four streets, legal minimum re-raises, short all-ins, blind all-ins, unequal-stack refunds and hidden cards after folds.
- Neural and synthetic policies assign zero probability to illegal actions.
- Changing the real hidden opponent cards and undealt deck without changing the observation leaves seeded search results unchanged.
- Range particles never collide with the hero's cards or public board.
- Folded opponent cards do not affect model updates; checkpoint save/load and learning updates work.

The interactive console was also exercised through complete Hold'em hands, including a custom raise-to amount. The short `play` alias and the saved PyCharm Play configuration select Hold'em.

## Included training

| Component | Settings |
| --- | --- |
| Game | 20BB stacks: 40 chips per player; blinds 1/2; no rake |
| CFR blueprint | 100 self-play hands; 8 hidden-world samples per decision; depth 1; 289 stored abstract information sets |
| Neural initialization | Distillation from blueprint/heuristic policy over 128 simulated hands |
| PPO | 40 updates x 64 hands = 2,560 training hands; 197 input features; two 128-unit hidden layers; seed 7 |
| Opponents | Frozen neural self-play and six known synthetic styles |
| Online refinement | 8 sampled worlds per critical decision; depth 1 with complete-hand rollout leaves |

This is a small initial training run. The sparse blueprint has extensive heuristic fallback, and the neural training budget is far below that needed to establish strong play. Default CLI training/play stacks match the checkpoint. Other stack sizes are supported by the engine, but performance at them requires matching training and evaluation.

## Measured synthetic benchmark

Three 120-hand sessions per opponent/agent, balanced across both seats and button positions. Four agent variants across six opponents give **8,640 benchmark hands**, plus a separate 120-hand behavior-switch trace. Agents share shuffled decks and per-hand action seeds within each comparison.

Values are empirical BB per hand. This small, high-variance benchmark tests execution and provides initial comparisons; it does not establish profitability against people or independent unknown opponents. Evaluation uses the same synthetic style family represented in the opponent model and training population.

| Opponent | Heuristic | CFR blueprint | PPO | Hybrid |
| --- | ---: | ---: | ---: | ---: |
| Balanced heuristic | -0.197 | +0.061 | +0.136 | +0.358 |
| Calling station | +0.519 | +0.835 | +0.233 | +1.325 |
| Overfolder | +0.257 | +0.394 | +1.383 | +1.061 |
| Maniac | -0.182 | +0.087 | +0.537 | +0.958 |
| Tight | +0.271 | +0.449 | +0.706 | +0.658 |
| Random | -0.008 | -0.394 | +1.946 | +0.950 |

The hybrid outperformed the heuristic in this particular run; PPO exceeded it against several opponents. No claim of statistically established superiority is made. Session-based paired standard errors are included in `results_holdem/benchmark.json`, but three sessions are too few for strong inference. Larger independent seeds, unseen styles and opponent implementations are needed.

PPO-only inference averaged about 0.22-0.24 milliseconds per decision in this run. Hybrid decision means ranged from about 2 to 27 milliseconds depending on how often search ran, with some 95th-percentile times around 50-78 milliseconds. These are measurements on this computer, include sampled search for the hybrid, and are not a hardware-independent guarantee. The hybrid does not satisfy a universal sub-5ms target.

## Material limitations

- No exact Hold'em exploitability calculation or GTO certification. The Kuhn safety guard is not transferred to the larger game.
- CFR uses a finite action/card abstraction, sampled ranges, sparse information sets and truncated rollout leaves. Online search is against a frozen approximate opponent model, not safe subgame solving.
- Opponent inference uses a finite known style library and importance-resampled card particles. Its confidence can be wrong under model misspecification.
- Hand-strength features are heuristic features, not calibrated showdown equity estimates.
- Heads-up only; no multiway side pots, six-max, rake, historical hand importing or human-professional evaluation.
- Play is a local console simulation; PyCharm project files/run configurations are prepared, but an open IDE window was not verified by automation.

Inspect `results_holdem/benchmark.csv`, hand-history JSON files, and opponent/search traces to reproduce and review the behavior. Use `python main.py holdem-demo` to retrain the pipeline, or `python main.py holdem-play` to use the bundled checkpoint.
