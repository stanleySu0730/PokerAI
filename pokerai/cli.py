from pathlib import Path
import argparse
import json
import time
import numpy as np
from .agent import AdaptiveAgent
from .game import CARD_NAMES, DEALS, TERMINALS, TablePolicy, action_labels, actor, observe, payoff
from .mccfr import MCCFR
from .metrics import expected_value, exploitability


def save_baseline(iterations, seed, output):
    start = time.perf_counter()
    solver = MCCFR(seed)
    policy = solver.train(iterations)
    artifact = {"game": "kuhn", "algorithm": "chance-sampled MCCFR", "iterations": iterations,
                "seed": seed, "training_seconds": time.perf_counter() - start,
                "exploitability_chips": exploitability(policy),
                "selfplay_player0_value": expected_value(policy, policy), "table": policy.table}
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    print(f"MCCFR: {iterations} iterations, exploitability={artifact['exploitability_chips']:.6f}, "
          f"P0 selfplay value={artifact['selfplay_player0_value']:.6f} (Nash: -0.055556)", flush=True)
    return policy


def load_baseline(path):
    artifact = json.loads(Path(path).read_text(encoding="utf-8"))
    if artifact["game"] != "kuhn":
        raise ValueError("Unsupported checkpoint game")
    return TablePolicy(artifact["table"])


def human_play(baseline, network, hands, seed):
    rng = np.random.default_rng(seed)
    ai = AdaptiveAgent(baseline, network, seed=seed)
    score = 0
    print("Kuhn poker: each antes 1 chip, J<Q<K, one-chip bet. Cards are revealed only at showdown.")
    for hand in range(hands):
        human = hand % 2
        cards = DEALS[int(rng.integers(len(DEALS)))]
        print(f"\nHand {hand + 1}: your card {CARD_NAMES[cards[human]]}, seat {human}")
        history = ""
        while history not in TERMINALS:
            seat = actor(history)
            labels = action_labels(history)
            if seat == human:
                while True:
                    text = input(f"{labels[0]} [0] or {labels[1]} [1] (q to quit): ").strip().lower()
                    if text == "q":
                        return
                    if text in ("0", "1", *labels):
                        action = int(text) if text.isdigit() else labels.index(text)
                        break
            else:
                action = int(rng.choice(2, p=ai.probabilities(cards[seat], history, seat)))
                print(f"AI: {labels[action]}")
            history += "cb"[action]
        reward = payoff(cards, history, human)
        score += reward
        revealed = observe(cards, history, human).revealed_opponent_card
        print(f"Result: {reward:+.0f} chips; total {score:+.0f}" +
              (f"; AI held {CARD_NAMES[revealed]}" if revealed is not None else ""))
        ai.update(observe(cards, history, 1 - human))


def main(argv=None):
    parser = argparse.ArgumentParser(description="SUPERNIT Academy: adaptive poker research prototype")
    subs = parser.add_subparsers(dest="command")
    demo = subs.add_parser("kuhn-demo", help="Train and evaluate the original Kuhn prototype")
    demo.add_argument("--iterations", type=int, default=20000)
    demo.add_argument("--updates", type=int, default=20)
    demo.add_argument("--hands-per-update", type=int, default=256)
    demo.add_argument("--hands", type=int, default=400)
    demo.add_argument("--sessions", type=int, default=1)
    demo.add_argument("--seed", type=int, default=7)
    baseline_cmd = subs.add_parser("train-baseline")
    baseline_cmd.add_argument("--iterations", type=int, default=100000)
    baseline_cmd.add_argument("--seed", type=int, default=7)
    baseline_cmd.add_argument("--output", default="checkpoints/mccfr.json")
    ppo = subs.add_parser("train-ppo")
    ppo.add_argument("--baseline", default="checkpoints/mccfr.json")
    ppo.add_argument("--updates", type=int, default=100)
    ppo.add_argument("--hands-per-update", type=int, default=512)
    ppo.add_argument("--seed", type=int, default=7)
    ppo.add_argument("--output", default="checkpoints/ppo.pt")
    ev = subs.add_parser("evaluate")
    ev.add_argument("--baseline", default="checkpoints/mccfr.json")
    ev.add_argument("--ppo", default="checkpoints/ppo.pt")
    ev.add_argument("--without-ppo", action="store_true")
    ev.add_argument("--hands", type=int, default=1000)
    ev.add_argument("--sessions", type=int, default=3)
    ev.add_argument("--search-iterations", type=int, default=400)
    ev.add_argument("--risk-budget", type=float, default=0.15)
    ev.add_argument("--seed", type=int, default=7)
    ev.add_argument("--output", default="results")
    play = subs.add_parser("kuhn-play")
    play.add_argument("--baseline", default="checkpoints/mccfr.json")
    play.add_argument("--ppo", default="checkpoints/ppo.pt")
    play.add_argument("--hands", type=int, default=20)
    play.add_argument("--seed", type=int, default=7)
    from .holdem.cli import register_commands
    register_commands(subs)
    ui = subs.add_parser("ui", help="Open the interactive Hold'em card-selection frontend")
    ui.add_argument("--port", type=int, default=8765)
    ui.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv if argv is not None else None)
    if args.command is None:
        return main(["ui"])
    if args.command in ("demo", "play"):
        args.command = "holdem-" + args.command
    if args.command == "ui":
        from .web.server import serve
        return serve(args.port, open_browser=not args.no_browser)
    if args.command.startswith("holdem-"):
        from .holdem.cli import run
        return run(args)
    if args.command == "train-baseline":
        save_baseline(args.iterations, args.seed, args.output)
        return
    if args.command == "kuhn-demo":
        from .ppo import train_ppo
        from .experiments import evaluate
        baseline = save_baseline(args.iterations, args.seed, "checkpoints/mccfr.json")
        net, _ = train_ppo(baseline, args.updates, args.hands_per_update, seed=args.seed)
        evaluate(baseline, net, hands=args.hands, sessions=args.sessions, seed=args.seed)
        print("\nComplete. Check results/benchmark.csv and results/behavior_switch.json.")
        return
    baseline = load_baseline(args.baseline)
    if args.command == "train-ppo":
        from .ppo import train_ppo
        train_ppo(baseline, args.updates, args.hands_per_update, seed=args.seed, output=args.output)
    elif args.command == "evaluate":
        from .ppo import load_ppo
        from .experiments import evaluate
        net = None if args.without_ppo else load_ppo(args.ppo)
        evaluate(baseline, net, args.hands, args.sessions, args.search_iterations, args.seed, args.output, args.risk_budget)
    elif args.command == "kuhn-play":
        from .ppo import load_ppo
        net = load_ppo(args.ppo) if Path(args.ppo).exists() else None
        human_play(baseline, net, args.hands, args.seed)
