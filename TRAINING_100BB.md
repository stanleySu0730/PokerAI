# Standard 100BB training, including preflop

The default is **100 big blinds per player at the start of each hand**:
200 chips each with blinds 1/2. The two players have 200BB combined. Every
training hand starts preflop; stacks reset between hands.

The runtime policy now retains at most two bet sizes, as documented in
`BET_SIZING.md`. This does not change the saved checkpoint weights. The
included execution benchmark below predates that selection rule; regenerate
evaluation outputs when comparing the current runtime policy.

`pokerai/holdem/config.py` defines the defaults used by training, console play,
evaluation, and the browser's model loader. Explicit `--stack` overrides remain
available for deliberate experiments; the value is chips per player, not BB.

## Current checkpoint

- Blueprint: `checkpoints/holdem_100bb_cfr.json`.
- Neural model: `checkpoints/holdem_100bb_ppo.pt`.
- Per-update training records: `checkpoints/holdem_100bb_ppo.training.json`.
- Run settings, coverage, timings, and runtime: `results_holdem_100bb/training_run.json`.
- Original 20BB checkpoints remain at their original paths.

This run used seed 7, a 100-hand CFR blueprint with 8 sampled worlds and depth 1,
256 distillation hands, and 40 PPO updates of 128 hands each: **5,120 PPO hands**.

The PPO optimizer received decisions from all four streets:

| Street | Training decisions |
| --- | ---: |
| Preflop | 5,588 |
| Flop | 2,805 |
| Turn | 1,746 |
| River | 1,101 |

Preflop decisions included 3,530 in the small blind/button and 2,058 in the big
blind. The PPO data covered all 169 rank/suitedness starting-hand classes across
the run; this does not mean every class was seen in every position or betting
sequence, or sampled equally often. Distillation separately recorded 473 preflop
decisions and 153 classes. Blueprint training recorded 259 preflop decisions.

Measured training time was 5.80 seconds for the blueprint and 26.91 seconds for
distillation plus PPO, totaling 32.71 seconds on this CPU run. Loading, tests,
and subsequent evaluation are outside that timing. These numbers are not a
hardware-independent speed guarantee.

## Reproduce

From the project directory with its configured interpreter:

```powershell
python main.py holdem-cfr --hands 100 --samples 8 --depth 1 --seed 7
python main.py holdem-train --updates 40 --hands-per-update 128 --distill-hands 256 --seed 7
python main.py holdem-evaluate --hands 32 --sessions 2 --samples 4 --output results_holdem_100bb
```

These training commands replace the selected 100BB checkpoint files. Use
distinct `--output` paths and a matching `--blueprint` for alternatives.

The included execution benchmark contains 1,536 hands across six synthetic
opponents and four agent variants. Its two 32-hand sessions per comparison
are too small to establish poker strength. Earlier 20BB benchmarks stay in
`results_holdem/` and are documented in `HOLDEM_IMPLEMENTATION_NOTES.md`.

## Study preflop

Select **Preflop** in the browser and enter your two cards. For the initial
small-blind decision, use 99.5BB remaining, 0.5BB committed, 0.5BB to call, and
99BB remaining for the opponent. The current pot is 1.5BB.

For a big-blind decision facing a raise to 3BB, use OOP, 99BB remaining, 1BB
committed, 2BB to call, and 97BB remaining for the opponent. The current pot is
4BB. The API validates both examples through the actual betting engine.

The browser's model note reads the checkpoint's metadata. Saved spots retain
their entered stacks. Fresh postflop inputs default to a 6BB pot and 97BB
remaining per player; preflop position controls use the 100BB starting stacks.

Training on preflop is already part of full-hand PPO and CFR. The new coverage
records make that participation inspectable. This is an initial model, not a
solved preflop chart or a GTO certificate.

Validation: all 54 Python tests pass, including loaded-model analysis of the
100BB preflop examples in both positions. JavaScript syntax and direct
street-transition checks also pass.
