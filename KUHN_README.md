# PokerAI

A working research prototype of Stanley Su's **Developing Adaptive AI Strategies in Imperfect-Information Games: Exploiting Opponent Weaknesses in Poker** (Sections 3.1-3.2). It combines a game-theoretic baseline, PPO, observable opponent modeling, and search-driven adaptation.

**Version 0.1 implements two-player Kuhn poker, not Texas Hold'em.** This deliberately small imperfect-information game lets us verify correctness, calculate exact exploitability, and test the proposed hybrid before scaling it. It is an offline simulator with synthetic opponents and an optional human console game.

## Open and run in PyCharm

Open this folder as a project. The local `.idea` configuration uses the existing `torch_env2` interpreter. Three saved run configurations are included:

On this computer, `Open_PokerAI.cmd` opens the project in the installed PyCharm. The automated IDE launch could not be verified in this execution session; the project and run configurations can also be opened using **File > Open**.

- **PokerAI Demo**: train MCCFR, train PPO, then benchmark all components.
- **PokerAI Play**: play a console game against the adaptive agent, using saved checkpoints.
- **PokerAI Evaluate**: run a longer comparison with three sessions per opponent.

Pretrained checkpoints and example benchmark outputs are included. In the terminal, with the project as the working directory:

```powershell
python main.py demo
python main.py play
python -m unittest discover -s tests -v
```

The interpreter used and verified on this computer is:

```text
C:\Users\stanl\anaconda3\envs\torch_env2\python.exe
```

If `python` on PATH does not select it, use its absolute path:

```powershell
& 'C:\Users\stanl\anaconda3\envs\torch_env2\python.exe' main.py play
```

For a different computer, select a Python 3.10+ interpreter and install `requirements.txt`. The code runs on CPU. The personal interpreter path is only in this README and PyCharm's SDK configuration; the Python package does not depend on it.

## What is implemented

| Proposal component | Implementation | Validation |
| --- | --- | --- |
| Imperfect-information game | Kuhn simulator: private J/Q/K cards, public actions, net-chip payoffs | All terminal paths, zero-sum returns, hidden-card isolation |
| Robust baseline | Chance-sampled MCCFR; positive-regret matching; reach-weighted strategy averaging | Known Kuhn Nash value and exact exploitability |
| Reinforcement learning | PyTorch actor-critic, PPO clipped objective, value loss, entropy bonus, gradient clipping | Learning changes parameters; save/load round-trip; finite loss |
| Self-play | Frozen neural snapshots mixed with an opponent population | Reproducible seeded rollouts |
| Opponent modeling | Bayesian posterior over equilibrium and five synthetic types; latent cards marginalized on folds | Posterior identification and analytic marginalization tests |
| Adaptation | Forgetting factor, evidence-dependent confidence, posterior shift diagnostics | Stationary and behavior-switch traces |
| Search refinement | Root-level chance-sampled MCCFR against the frozen opponent model | Fixed-opponent refinement approaches exact best response |
| Hybrid policy | Baseline + PPO-conditioned search, weighted by opponent-model confidence | Normalized actions and frozen-policy risk bound |
| Evaluation | Seat-balanced shared deals, component ablations, exact frozen EV, paired block intervals, latency | JSON and CSV experiment outputs |

## Data and information flow

Each player observes only their own card and the public betting history. At hand end, the model receives the opponent card only if there was a showdown. On a fold it integrates the opponent-action likelihood over the two possible unseen cards. It never trains from an unrevealed card.

The six model hypotheses are equilibrium, calling station, overfolder, maniac, tight, and random. Posterior weights are updated from observed actions. With a forgetting factor of 0.97, stale evidence gradually loses influence. Entropy-based confidence is also discounted until enough hands have been observed. This is a finite synthetic hypothesis library, so confidence does not prove accuracy against an arbitrary opponent.

At a refresh, PPO uses the current posterior as input to propose a policy. Two root-level MCCFR solves optimize each seat against the frozen modeled opponent, initialized from that PPO proposal. The search result receives 85% of the proposal weight and PPO receives 15%. The resulting proposal is mixed with the baseline by at most `0.8 * confidence`.

Before accepting that mixture, the agent computes exact Kuhn exploitability. It reduces the deviation weight until the frozen policy's exploitability is at most the baseline's exploitability plus the risk budget (default 0.15 chips/hand). The bound is checked for **each frozen policy**. It is not a theorem guaranteeing safety for an adaptive agent whose policy changes in response to observations, and it is not Libratus-style safe subgame solving.

## Commands

```powershell
# Better baseline
python main.py train-baseline --iterations 100000 --seed 7

# Longer PPO training
python main.py train-ppo --updates 150 --hands-per-update 512 --seed 7

# Full comparison: MCCFR, PPO, adaptive search, and hybrid
python main.py evaluate --hands 1000 --sessions 3 --search-iterations 400

# Search-only ablation
python main.py evaluate --without-ppo --hands 1000 --sessions 3 --output results_search_only

# Tighter frozen-policy constraint
python main.py evaluate --risk-budget 0.05 --hands 1000 --sessions 3 --output results_cautious
```

`main.py` with no arguments runs `demo`. Training commands overwrite the checkpoints at their output paths; use `--output` to retain alternatives. The demo also overwrites the default results folder's matching filenames. No historical dataset or downloads are required.

## Outputs and interpretation

- `checkpoints/mccfr.json`: baseline action probabilities, seed, iterations, exploitability, and self-play value.
- `checkpoints/ppo.pt`: neural weights and training metadata.
- `checkpoints/ppo.training.json`: PPO loss, return, and sampled KL by update.
- `results/benchmark.csv` and `.json`: results for all six opponents and four agent variants.
- `results/trace_*.json`: posterior and adaptation diagnostics over time.
- `results/behavior_switch.json`: calling station switches to maniac halfway through a session.
- `IMPLEMENTATION_NOTES.md`: measured results and remaining research work from this run.

**Units are net chips per hand.** Kuhn uses antes and has no big blind, so reporting mbb/hand would be misleading. Exploitability is `(BR_0 + BR_1) / 2`, i.e. NashConv/2. Kuhn's equilibrium player-zero value is `-1/18` chips/hand; alternating seats removes that positional disadvantage.

Simulated returns measure the whole learning session, including the period before the opponent has been identified. The final frozen EV is computed exactly against the known synthetic opponent in both seats; it separates the strategy's quality from finite-sample luck. PPO's standalone exploitability is reported separately. PPO self-play has no built-in guarantee of finding a Nash equilibrium.

Comparisons share deals and action random numbers between agent variants, reset opponent models between sessions, alternate seats, and report approximate paired-block 95% intervals. The adaptive samples are not IID; block intervals are descriptive and need many independent sessions for strong research claims. Timing includes the simulated hand and scheduled search refreshes, so it does not establish the draft's sub-5-ms inference target. Shift flags are diagnostics, not measured detection accuracy.

## Project structure

```text
main.py                 PyCharm/CLI entry point
pokerai/game.py         simulator and legal observations
pokerai/mccfr.py        baseline and fixed-opponent search
pokerai/ppo.py          neural policy, PPO training, checkpoints
pokerai/opponents.py    synthetic policies and opponent posterior
pokerai/agent.py        hybrid policy and frozen exploitability guard
pokerai/metrics.py      exact values and information-set best responses
pokerai/experiments.py  comparisons, ablations, switch traces
pokerai/cli.py          commands and human console play
tests/                  simulator, solver, model, PPO verification
.idea/                  PyCharm project and run configurations
```

## Scaling to the paper's intended poker setting

The next stage should use Leduc, then heads-up no-limit Hold'em. The current search, exact best-response evaluator, action encoding, and Bayesian likelihoods are Kuhn-specific; replacing only the simulator would not make the system correct for Hold'em.

1. Define an environment interface for observations, legal action masks, public state, terminal rewards, and hand-history replay. Add Leduc and validate the solver there.
2. Add a tested Hold'em engine with stack sizes, streets, card evaluation, pot accounting, legal bet sizes, and all-in/side-pot rules. Select and explicitly validate a betting abstraction.
3. Replace the 16-feature encoder with card/board/history tensors and legal-action masking. Add range-aware opponent modeling and population training over diverse betting policies.
4. Implement public-state search with consistent belief ranges, reach weights, and learned leaf values. A per-hidden-deal maximizer would leak information and produce invalid strategies.
5. Replace exact Kuhn exploitability with validated larger-game evaluations, add independent opponents and held-out hands, and benchmark refresh/search latency separately from neural inference. Safe subgame solving needs an additional algorithm and proof conditions.

Human-professional evaluation, historical hand import, CNN card encodings, and full Hold'em are not implemented in this version. Results here establish a runnable prototype and correctness checks, not poker-playing strength at real-world stakes.

## Algorithm references

- User-supplied draft, Sections 3.1-3.2: hybrid PPO, opponent modeling, MCCFR refinement, profitability/adaptability/latency evaluation.
- [Lanctot et al. (2009), Monte Carlo Sampling for Regret Minimization in Extensive Games](https://papers.nips.cc/paper_files/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html).
- [Schulman et al. (2017), Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347).
- [OpenAI Spinning Up: PPO](https://spinningup.openai.com/en/latest/algorithms/ppo.html).
