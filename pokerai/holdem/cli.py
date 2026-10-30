from pathlib import Path
import numpy as np
from .cards import show, evaluate, CATEGORIES
from .engine import HoldemState, ACTION_NAMES, STREET_NAMES, N_ACTIONS
from .policies import BlueprintPolicy, masked_normalize
from .config import DEFAULT_STACK, DEFAULT_CHECKPOINT, DEFAULT_BLUEPRINT


def register_commands(subs):
    for command in ("holdem-demo", "holdem-train", "holdem-cfr", "holdem-evaluate", "holdem-play"):
        parser = subs.add_parser(command, aliases={"holdem-demo": ["demo"], "holdem-play": ["play"]}.get(command, []), help={"holdem-demo": "Train and evaluate heads-up no-limit Hold'em",
            "holdem-train": "Train the Hold'em PPO network", "holdem-cfr": "Train a sampled, truncated CFR blueprint",
            "holdem-evaluate": "Benchmark Hold'em policies", "holdem-play": "Play heads-up Texas Hold'em"}[command])
        parser.add_argument("--stack", type=int, default=DEFAULT_STACK,
                            help="Starting chips per player; default 200 chips = 100 BB each (BB=2)")
        parser.add_argument("--seed", type=int, default=7)
        if command in ("holdem-demo", "holdem-train"):
            parser.add_argument("--updates", type=int, default=20)
            parser.add_argument("--hands-per-update", type=int, default=64)
            parser.add_argument("--distill-hands", type=int, default=100)
        if command == "holdem-demo":
            parser.add_argument("--cfr-hands", type=int, default=40)
        if command in ("holdem-demo", "holdem-cfr", "holdem-evaluate", "holdem-play"):
            parser.add_argument("--samples", type=int, default=4 if command != "holdem-play" else 12)
            parser.add_argument("--depth", type=int, default=1, choices=(1, 2, 3))
        if command in ("holdem-demo", "holdem-evaluate"):
            parser.add_argument("--hands", type=int, default=80)
            parser.add_argument("--sessions", type=int, default=2)
            parser.add_argument("--output", default="results_holdem")
        if command == "holdem-cfr":
            parser.add_argument("--hands", type=int, default=40)
            parser.add_argument("--output", default=DEFAULT_BLUEPRINT)
        if command == "holdem-train":
            parser.add_argument("--output", default=DEFAULT_CHECKPOINT)
        if command == "holdem-play":
            parser.add_argument("--hands", type=int, default=20)
        if command in ("holdem-evaluate", "holdem-play"):
            parser.add_argument("--checkpoint", default=DEFAULT_CHECKPOINT)
        if command != "holdem-cfr":
            parser.add_argument("--blueprint", default=DEFAULT_BLUEPRINT)


def play_holdem(network, blueprint, hands=20, stack=DEFAULT_STACK, samples=12, depth=1, seed=7):
    from .agent import HoldemAdaptiveAgent
    rng = np.random.default_rng(seed)
    agent = HoldemAdaptiveAgent(network, blueprint, samples=samples, depth=depth, seed=seed)
    total = 0
    print(f"Heads-up no-limit Texas Hold'em. Blinds 1/2; stacks {stack} chips ({stack / 2:g} BB).")
    print("Use a numbered action or 'r AMOUNT' for any legal raise-to amount. q quits.")
    for hand in range(hands):
        state = HoldemState(seed=int(rng.integers(2**31)), stacks=stack, button=hand % 2)
        print(f"\nHand {hand + 1}: you hold {' '.join(show(c) for c in state.holes[0])}; "
              f"{'button / small blind' if state.button == 0 else 'big blind'}")
        while not state.terminal:
            obs = state.observation()
            print(f"{STREET_NAMES[obs.street]} | board: {' '.join(show(c) for c in obs.board) or '-'} | "
                  f"pot {obs.pot} | stacks you={obs.stacks[0]}, AI={obs.stacks[1]}")
            if obs.player == 0:
                labels = []
                for a in np.flatnonzero(obs.legal_mask):
                    label = "check" if a == 1 and obs.to_call == 0 else "call" if a == 1 else ACTION_NAMES[a]
                    detail = f" to {obs.legal_targets[a]}" if a >= 2 else f" {min(obs.to_call, obs.stacks[0])}" if a == 1 and obs.to_call else ""
                    labels.append(f"{a}={label}{detail}")
                while True:
                    text = input("; ".join(labels) + ": ").strip().lower()
                    if text == "q":
                        return
                    try:
                        if text.startswith("r "):
                            state.act("raise", int(text.split()[1]))
                        else:
                            state.step(int(text))
                        break
                    except (ValueError, IndexError) as error:
                        print(f"Invalid action: {error}")
            else:
                probs = masked_normalize(agent.probabilities(obs), obs.legal_mask)
                a = int(rng.choice(N_ACTIONS, p=probs))
                print(f"AI: {ACTION_NAMES[a]}" + (f" to {obs.legal_targets[a]}" if a >= 2 else ""))
                state.step(a)
        reward = state.rewards[0] / state.big_blind
        total += reward
        final = state.observation(0)
        if final.opponent_hole is not None:
            print(f"Showdown: AI held {' '.join(show(c) for c in final.opponent_hole)}; "
                  f"board {' '.join(show(c) for c in final.board)}; "
                  f"your hand {CATEGORIES[evaluate((*final.hole, *final.board))[0]]}")
        print(f"Result {reward:+g} BB; total {total:+g} BB")
        agent.update_hand(state.observation(1))


def run(args):
    from .search import train_blueprint, load_blueprint
    from .neural import train_holdem_ppo, load_holdem_ppo
    if args.command == "holdem-cfr":
        train_blueprint(args.hands, args.samples, args.depth, args.stack, args.seed, args.output)
        return
    blueprint = load_blueprint(args.blueprint) if Path(args.blueprint).exists() else BlueprintPolicy()
    if args.command == "holdem-demo":
        blueprint = train_blueprint(args.cfr_hands, args.samples, args.depth, args.stack, args.seed, args.blueprint)
        network, _ = train_holdem_ppo(args.updates, args.hands_per_update, args.stack, args.seed,
                                      teacher=blueprint, distill_hands=args.distill_hands)
        from .experiments import evaluate_holdem
        evaluate_holdem(network, blueprint, args.hands, args.sessions, args.stack,
                         args.samples, args.depth, args.seed, args.output)
        print("Hold'em demo complete. Use main.py holdem-play to play the trained agent.")
    elif args.command == "holdem-train":
        train_holdem_ppo(args.updates, args.hands_per_update, args.stack, args.seed,
                         teacher=blueprint, distill_hands=args.distill_hands, output=args.output)
    else:
        network = load_holdem_ppo(args.checkpoint) if Path(args.checkpoint).exists() else None
        if args.command == "holdem-play":
            play_holdem(network, blueprint, args.hands, args.stack, args.samples, args.depth, args.seed)
        elif args.command == "holdem-evaluate":
            if network is None:
                raise FileNotFoundError("Train a Hold'em checkpoint with holdem-train or holdem-demo first")
            from .experiments import evaluate_holdem
            evaluate_holdem(network, blueprint, args.hands, args.sessions, args.stack,
                             args.samples, args.depth, args.seed, args.output)
