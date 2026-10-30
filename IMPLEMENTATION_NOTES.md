# First implementation: measured results

Verified on October 14, 2026 using the existing PyCharm `torch_env2` environment (PyTorch 2.5.1), on CPU.

## Scope

The complete hybrid pipeline runs in two-player Kuhn poker. This is a validation environment for the draft's algorithmic idea. No Texas Hold'em engine, historical hand ingestion, or human-professional strength evaluation is included.

## Validation

- **14 automated tests pass.** They cover payouts, zero-sum returns, all terminal paths, hidden-card isolation, known equilibria, MCCFR convergence and reproducibility, exact best-response correctness, fixed-opponent search, Bayesian observations, frozen posterior caching, guarded mixtures, and PPO checkpoint round-trips.
- Exact best response is independently checked against enumeration of all 64 pure information-set strategies per seat.
- The console game was exercised through complete hands in both seats.
- PyCharm project/run-configuration XML parses successfully. Automated opening of the IDE was not verified; use `Open_PokerAI.cmd` or File > Open.

## Training

| Component | Configuration | Measured result |
| --- | --- | --- |
| MCCFR | 30,000 sampled deals, seed 7 | Exploitability 0.002614 chips/hand |
| MCCFR self-play | Both seats use the averaged strategy | Player-zero EV -0.055561; known equilibrium value -0.055556 |
| PPO | 80 updates x 512 hands = 40,960 training hands, seed 7 | Standalone frozen exploitability 0.360005 chips/hand |
| Online search | 400 chance samples per seat, refreshed every 25 observed hands | Maximum final frozen exploitability across reported sessions: 0.152583 chips/hand |

The frozen-policy cap is the measured baseline exploitability plus 0.15 chips/hand, i.e. 0.152614. It constrains each stored policy snapshot. It does not prove a worst-case bound for the observation-dependent evolving agent.

## Comparison

Three independent 1,000-hand sessions per opponent and agent variant; alternating seats; shared deals and action random numbers. The full comparison contains 72,000 simulated hands across six opponents and four agent variants. Another 1,000-hand session examines a behavior switch.

Numbers below are empirical net chips/hand. Intervals refer to the paired difference using blocks of 50 hands and are approximate descriptive intervals.

| Opponent | MCCFR | Hybrid | Hybrid gain | Approximate 95% interval for gain |
| --- | ---: | ---: | ---: | --- |
| Equilibrium baseline | +0.020 | +0.013 | -0.007 | [-0.023, +0.009] |
| Calling station | +0.157 | +0.243 | +0.086 | [+0.071, +0.101] |
| Overfolder | +0.013 | +0.110 | +0.096 | [+0.074, +0.118] |
| Maniac | +0.102 | +0.206 | +0.105 | [+0.084, +0.126] |
| Tight | +0.008 | +0.069 | +0.061 | [+0.044, +0.077] |
| Random | +0.121 | +0.248 | +0.127 | [+0.100, +0.154] |

The search-only agent obtains similar or slightly better gains than the full hybrid in this run. The results support useful adaptation against the selected synthetic opponents, but they do **not** establish that adding PPO improves the search-based method. Standalone PPO is substantially more exploitable and performs unevenly across opponent types. Longer training, equilibrium distillation, broader populations, and further independent seeds should be investigated before claiming a neural advantage.

The model-switch session changes a calling station to a maniac after hand 500. At hand 500 the posterior assigns about 99.6% to calling station; by the next saved snapshot at hand 550 it assigns about 99.8% to maniac. This is one synthetic example, not a measured detection-accuracy benchmark or a universal adaptation-time guarantee.

The posterior-cache optimization was checked against the original conditional predictions. Both complete benchmark runs produced identical seeded rewards. The included outputs are from the cached implementation. Latency numbers include simulated play and search refreshes and were collected in this execution environment; they do not establish the draft's neural inference target.

## Files to inspect

- `results/benchmark.json`: full-precision outcomes, approximate paired intervals, exact final frozen EVs, latency, and opponent-model diagnostics.
- `results/benchmark.csv`: sortable comparisons.
- `results/behavior_switch.json`: changing-opponent trace.
- `checkpoints/mccfr.json`, `checkpoints/ppo.pt`: runnable trained models.
- `README.md`: architecture, commands, assumptions, and the staged path to Leduc and Hold'em.
