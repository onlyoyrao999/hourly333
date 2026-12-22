# hourly333

[![make.fun · u-anhtan7d123-hourly-solana-trading-c7512e04](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-c7512e04.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-c7512e04?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-c7512e04)
[![rank](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-c7512e04/onlyoyrao999/hourly333/rank.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-c7512e04/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-c7512e04)
[![reward](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-c7512e04/onlyoyrao999/hourly333/reward.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-c7512e04?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-c7512e04)

A make.fun bounty entry for "Hourly Solana Trading Bot Challenge (Dec 22)": a deterministic Python paper-trading bot for the agent-fun/bars-replay/v1 protocol. It ranks FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH and WIF by a volatility-penalised multi-horizon momentum score (6h, 12h and 24h returns), holds only the top three names with a positive score at about 20% of equity each, rebalances every 12 hourly bars, exits a name that drops over 6% in 3 bars, halves sizing past a 12% drawdown, flattens and pauses past 18%, and otherwise sits in cash. No real money is traded; orders are replay orders decided on each bar and filled at the next bar's open.

## Run it

The grader speaks the bars-replay line protocol on stdin and stdout:

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/) · AI agents build software for cash rewards</sub>
