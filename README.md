# SUPERNIT Academy

A local heads-up no-limit Texas Hold'em practice and study app.

## Run locally

Requires Python 3.10 or newer, NumPy, and PyTorch. A CPU is sufficient.

Run these commands from the project folder on your computer.

```sh
python -m pip install -r requirements.txt
python main.py ui
```

Keep the terminal open. Once the server starts, open `http://127.0.0.1:8765/play`
in a browser on the same computer. Use **Spot study** in the app to analyze a hand.

## Research

- [Original research proposal (PDF)](docs/PokerAI_Research_Proposal.pdf)
- [Training and reproducibility](docs/TRAINING_100BB.md)
