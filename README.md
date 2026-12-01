# SUPERNIT Academy - Texas Hold'em Study

## Interactive browser interface

Double-click `Open_SUPERNIT_Academy.cmd`, or select **SUPERNIT Academy Study UI** in PyCharm. The local server opens the **Player console** at `http://127.0.0.1:8765/play`. Select **Spot study** to open the existing analysis workspace at `/`. Keep the terminal open while playing.

In **Player console**, choose one of six simulated opponent types and press **Deal hand**. Each hand starts with 100 BB per player. By default you start on the button and alternate seats on each deal. Use the half-pot or pot shortcut, or enter a **Custom bet** or **Custom raise to** in increments of 0.01 BB. The amount is your total contribution on this street. For example, opening to 2.25 BB from the small blind adds 1.75 BB. The input shows the legal range up to all-in. The bot samples its selected style using its own cards, the poker safeguards, and up to two bet sizes. A fold ends the hand immediately. A called all-in deals the remaining board to the river for showdown.

After settlement, **Post-hand review** shows each decision you made and the adaptive model’s most frequent action. The review records the exact amount played and shows a strategy frequency for sizes in the coach’s menu. Coaching uses the selected opponent profile and the cards and action history visible when you acted. Refreshing the tab resumes the hand while the server retains it. Hands live in memory, with room for the 64 most recently used hands.

```powershell
python main.py ui
# Use a different port if needed:
python main.py ui --port 8766
```

Click either hole-card slot or any board slot, then choose from the 52-card picker. Duplicate cards are disabled. Select Preflop/Flop/Turn/River, enter the pot, remaining stacks, amount to call, and position, and click **Analyze spot**. Enter values in big blinds, with up to two decimal places. The current pot includes bets already made on the street. Preflop pot is calculated from the entered contributions.

The analysis panel shows a mixed action strategy, sampled action EVs and their standard errors, showdown equity against the assumed opponent range, pot odds, and SPR. **Adaptive**, **Neural**, and **Baseline** tabs change which policy supplies action frequencies. EVs use neural-policy rollout continuations against the assumed opponent model in all tabs, so they are a shared comparison estimate rather than a value certificate for the selected policy. Saved spots stay in browser local storage; **Export JSON** downloads the entered spot and analysis.

**Edit history** provides Undo, Redo and direct navigation among up to 40 complete spot edits, including the exact player assumptions used at each spot. Consecutive typing in a field is grouped. Undo recovers incomplete card/amount edits; refresh returns to the last valid node and preserves history. New edits after undo replace the redo branch. Restored spots need fresh analysis and comparison before export. Saved collections are managed separately, and earlier-street poker actions remain unspecified. If browser storage is unavailable, history works in memory and displays that limitation.

The final overnight pass also prevents folding an unbeatable river hand, including shared nuts. It proves this against all legal opponent holdings using only known cards. This is a disclosed explicit rule, shared by inference/search/future training, rather than strength learned by the original checkpoints. The expanded poker audit still flags model-dependent concerns such as loose 72o opens and small-bet AA defenses; passing hard-rule checks does not establish GTO quality. See [POKER_SANITY.md](POKER_SANITY.md) and [OVERNIGHT_RESULTS.md](OVERNIGHT_RESULTS.md) for current evidence and limitations.

The strategy retains at most **two bet/raise sizes** from the fixed half-pot, pot, and all-in candidates, while preserving fold/check/call weight. Unused sizes are listed under **Other evaluated bet sizes** with zero strategy weight. See `BET_SIZING.md` for the selection rule and code locations.

In **Game node**, select **Opponent's last action**: Check, Limp / Call, Bet, Raise, All-in, No action yet, or Infer from amounts. Selecting an action updates pot and remaining stacks. Edit **Amount to call** for sizing; use **Your bet already on this street** for a raise. The node preview shows the opponent action leading to your decision. Only actions compatible with the street and position are enabled, and Python validates the resulting node through the betting engine. Saved spots and JSON exports retain the selection; older saved spots use automatic inference.

Open **Player model** below Game node to name a player and edit the relative weights of six styles. For example, 70 calling station and 30 overfolder becomes a 70% / 30% mixture. Editing switches **Opponent profile** to **Custom player model**. **Save player** keeps up to 20 named models in this browser; choose a saved player to edit it, or choose **New player** to save another. Saved spots and JSON exports include the current model. These are manual assumptions with zero observed hands, not learned player statistics. **Assumption strength** supplies the existing adaptive blend/feature confidence input; even at 0%, style weights still affect assumed ranges and continuation actions. The model uses synthetic styles and may not describe real opponents well.

After analysis, **Opponent range** shows a 13×13 histogram of the opponent hole cards actually drawn for sampled EV and showdown equity. Pairs run down the diagonal, suited hands above, offsuit below. Select a cell (or use arrow keys) for sample counts, weights and exact suit combinations. Blocked counts use your cards and the board. **Not drawn** means the finite samples missed a class; **Fully blocked** means no combination remains possible. Percentages are shares of all draws, including repeated draws of the same combination. The grid is not an entered or solved range; adaptive strategy search uses separate samples. JSON exports include the grid and its sampling seed.

Choose a known profile or custom player, then press **Compare vs unknown** in **Compare players**. The two columns use the same node, active policy tab, seed, quality and lookahead settings. The reference uses all six synthetic opponent styles equally with zero assumption strength; the selected column uses your player model. Action rows show frequency, sampled EV with one standard error, and the frequency shift in percentage points. Each column retains at most two bet sizes; sizes unused by both are collapsed. EV shifts describe sensitivity to opponent assumptions and sampling noise, not demonstrated profit gains. In the **Baseline** tab, action frequencies stay the same while sampled values may change. Changing inputs marks comparisons stale; a current comparison is included in **Export JSON**. Comparing is optional and does not add work to ordinary analysis requests.

Advanced setup controls the seed and lookahead depth. Earlier betting history is unspecified. SUPERNIT Academy reconstructs a legal current-street sequence from your node inputs and displays it; it does not reconstruct an entire historical hand or a solved GTO tree. Opponent profiles are user assumptions. The default model is trained at 100BB per player, including preflop. See `TRAINING_100BB.md` for settings and measured coverage.

Poker sanity checks run with each optimization; see `POKER_SANITY.md`. Explicit rules prevent folding AA preflop, folding QQ/KK/AK from untouched blinds, or folding a made royal flush. They apply to inference, hero search/rollouts and future learner masks, while engine legality stays intact. Active rules are shown in Strategy and exports. These safeguards do not certify the rest of the strategy, and the original saved model has not been retrained.

The **Baseline** component now reports its training coverage. Stored CFR entries without per-node training-decision counts use a heuristic fallback, including the original 100-hand artifact. The artifact is preserved; its unsupported rows are not applied as learned strategy. Future CFR training stores node counts and blends a supported row with the heuristic at weight `count / (count + 32)`. These are synthetic training decisions, not observed player hands. This shrinkage setting is experimental and does not certify convergence. The existing neural model remains active and unchanged.

The interface is a custom SUPERNIT Academy study workspace inspired by familiar card-selection and solver-analysis layouts. It does not use GTO Wizard data or a connection to that service. Live browser preview was blocked in the development session; the Python analysis and HTTP routes were verified independently. Full visual browser verification remains outstanding.

**Version 0.2 implements heads-up no-limit Texas Hold'em.** The project now has a complete four-street game engine, legal betting, a Hold'em neural actor-critic, PPO population/self-play training, a sampled CFR blueprint, opponent-card range inference, and adaptive search. Trained checkpoints, synthetic benchmarks, and a playable console mode are included.

The implementation follows the hybrid architecture in Stanley Su's draft. The Hold'em blueprint and online search are finite-sample, depth-limited approximations. **They are not certified GTO strategies**, and the exact Kuhn exploitability guard does not apply to Hold'em.

`PAPER_ALIGNMENT.md` maps the user-provided proposal's research goals to the current code, remaining gaps, and development priorities.

## Run in PyCharm

Open this folder using `Open_PokerAI.cmd` or PyCharm **File > Open**. The saved configurations now run Hold'em:

- **SUPERNIT Academy Play**: play against the trained Hold'em hybrid.
- **SUPERNIT Academy Demo**: train the CFR blueprint, train PPO, and benchmark.
- **SUPERNIT Academy Evaluate**: compare the included policies against six synthetic opponents.

The configured, tested interpreter is `torch_env2`:

```text
C:\Users\stanl\anaconda3\envs\torch_env2\python.exe
```

Use a Python 3.10+ interpreter with `requirements.txt` on another computer. CPU is sufficient. A GUI IDE window could not be verified from this execution session; the PyCharm project files and launcher are ready.

## Play now

From this folder, with the interpreter selected:

```powershell
python main.py holdem-play
# Short aliases also select Hold'em:
python main.py play
```

If Python is not on PATH:

```powershell
& 'C:\Users\stanl\anaconda3\envs\torch_env2\python.exe' main.py holdem-play
```

Default blinds are 1/2 chips and each player starts with 200 chips (100 big blinds), matching the default training run. The two players therefore start with 200BB combined. Each hand starts with fresh stacks and alternates the button. The console displays your hole cards, the visible board, pot, stacks, and legal actions. Enter a numbered action or `r 17` to raise to any legal amount. Enter `q` to quit. Unrevealed opponent cards are not displayed after folds.

## What the engine supports

| Feature | Implementation |
| --- | --- |
| Cards | Standard 52-card deck; two private cards per player |
| Streets | Preflop, flop, turn, river, with burns and five-card board |
| Position | Button is the small blind; acts first preflop and last postflop |
| Bets | Arbitrary legal integer raise-to amounts; minimum bet and full-raise rules |
| All-ins | Short all-in raises, calls capped by stack, automatic board runout |
| Unequal stacks | Unmatched contributions refunded before heads-up showdown settlement |
| Showdown | Exact best-five-of-seven ranking, wheel straights, full houses, ties |
| Rewards | Net chips and big blinds; zero-sum, no rake |
| AI actions | Fold, check/call, half-pot raise, pot raise, all-in, with illegal/duplicate actions masked |

The engine is heads-up. Multiway side pots, six-max tables, tournament movement, antes, and rake are not included. With two players, unmatched excess is returned rather than contested as a side pot.

## Training and evaluation

```powershell
# Complete training and evaluation pipeline
python main.py holdem-demo

# Larger CFR rollout blueprint
python main.py holdem-cfr --hands 500 --samples 12 --depth 1 --stack 200

# PPO: initial distillation, then frozen-snapshot self-play / opponent population
python main.py holdem-train --updates 100 --hands-per-update 128 --stack 200

# Compare heuristic, CFR blueprint, PPO, and hybrid on shared deals
python main.py holdem-evaluate --hands 1000 --sessions 5 --samples 12 --stack 200

# Reproduce the bundled 100BB full-hand run, including preflop
python main.py holdem-cfr --hands 100 --samples 8 --depth 1 --seed 7
python main.py holdem-train --updates 40 --hands-per-update 128 --distill-hands 256 --seed 7

# All correctness checks, including the original Kuhn reference implementation
python -m unittest discover -s tests -v
```

Evaluation hand counts must be multiples of four to balance both seats and button positions. `--samples` controls simulated hidden worlds per search and `--depth` controls enumerated decision plies (1-3). Higher depths grow rapidly. Training overwrites the selected checkpoint paths; use `--output` to retain alternatives. Hold'em demo defaults to 20 PPO updates; the current 100BB checkpoint's exact settings are recorded in its metadata and `TRAINING_100BB.md`.

All Hold'em commands default to 100BB per player. Default checkpoints are `checkpoints/holdem_100bb_cfr.json` and `checkpoints/holdem_100bb_ppo.pt`; the prior 20BB files remain available under their original names. Both training stages start hands preflop and record street/position coverage. `--stack` remains an explicit chip-level override for controlled experiments; use distinct output paths if you deliberately change it.

## Learning and search

The 197-feature neural input includes separate private-card and board-card planes, street, position, stacks, pot odds, recent public betting actions, and an opponent-type posterior. A small MLP produces five masked action logits and a value estimate. PPO uses clipped likelihood ratios, entropy regularization, terminal hand returns, gradient clipping, and frozen self-play snapshots. Before PPO it distills a sparse CFR/heuristic policy to provide a starting strategy.

The opponent model maintains a Bayesian mixture of balanced, calling-station, overfolder, maniac, tight, and random synthetic policies. It evaluates observed actions against candidate private hands. Folds integrate over possible unseen cards; showdowns may use the revealed opponent hand. Forgetting permits adaptation to changes. The model's finite hypothesis library and particles are approximations and may be misspecified for real opponents.

At a critical decision, search samples opponent hole cards consistent with your cards, the board, and observed betting likelihoods. It samples future boards from the remaining unknown cards. A fresh simulated state is built from the player's observation; the true opponent cards and undealt deck are never passed to the planner. Chance-sampled CFR shares regrets at information sets across these simulated worlds. This avoids choosing a different perfect-information response separately for each hidden hand.

Search enumerates legal action branches for a limited number of decision plies, then estimates leaf values through complete simulated continuations. The result is mixed with PPO and a blueprint/heuristic anchor. The mix shifts more toward search as opponent-model confidence increases. **This anchor controls the blend weight; it does not bound full-game exploitability.** The sparse offline CFR blueprint uses card/stack/action abstractions and rollout leaves, with heuristic fallback for unseen information sets.

## Included outputs

- `checkpoints/holdem_100bb_cfr.json`: default 100BB sparse CFR blueprint, settings, and training coverage.
- `checkpoints/holdem_100bb_ppo.pt`: default 100BB neural model and training coverage.
- `checkpoints/holdem_100bb_ppo.training.json`: learning curves and preflop/street coverage by update.
- `results_holdem/benchmark.csv` and `.json`: six synthetic opponents, four agent variants, returns in BB/hand and milli-BB/hand, and decision latency.
- `results_holdem/trace_*.json`: opponent posterior and search diagnostics.
- `results_holdem/hands_*.json`: inspectable hybrid hand histories; folded opponent hands remain hidden.
- `results_holdem/behavior_switch.json`: illustrative opponent behavior change.
- `HOLDEM_IMPLEMENTATION_NOTES.md`: measured validation, training settings, results and limits.

Synthetic opponents and small benchmarks establish a runnable research implementation. They do not establish human-level profitability or superhuman play. Hold'em outcomes have substantial variance: use large held-out samples, multiple seeds and independent opponent policies before comparing poker strength. Exact full no-limit exploitability has not been computed. Neural inference and sampled search are timed separately in the benchmark's different policy rows; search can exceed the draft's 5ms goal.

## Source layout

| Module | Purpose |
| --- | --- |
| `pokerai/holdem/engine.py` | Heads-up betting engine and safe observations |
| `pokerai/holdem/cards.py` | Exact hand ranking and independent test oracle |
| `pokerai/holdem/neural.py` | Features, masked actor-critic, distillation, PPO, checkpoints |
| `pokerai/holdem/opponent.py` | Type inference, hidden-hand likelihoods, range particles |
| `pokerai/holdem/search.py` | Chance-sampled CFR and rollout blueprints |
| `pokerai/holdem/agent.py` | Confidence-weighted hybrid |
| `pokerai/holdem/experiments.py` | Benchmarks, traces, hand histories |
| `pokerai/holdem/cli.py` | Training, evaluation and interactive Hold'em commands |

The historical 20BB Hold'em experiment is documented in `HOLDEM_IMPLEMENTATION_NOTES.md`; current 100BB training is documented in `TRAINING_100BB.md`.

The original Kuhn implementation and its exact exploitability tests remain available via `kuhn-demo`, `kuhn-play`, and the original `train-baseline`, `train-ppo`, and `evaluate` commands. `KUHN_README.md` and `IMPLEMENTATION_NOTES.md` document that earlier validation stage; their Hold'em-not-implemented statements describe version 0.1.

## References

- User-supplied poker AI proposal, Sections 3.1-3.2.
- [Poker Tournament Directors Association rules](https://www.pokertda.com/view-poker-tda-rules/): heads-up position, full raises, all-ins and uncalled bets. The simulator models normal in-turn play, not live-dealer procedure or penalties.
- [Lanctot et al. (2009), Monte Carlo Sampling for Regret Minimization in Extensive Games](https://proceedings.neurips.cc/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html).
- [Schulman et al. (2017), Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347).
