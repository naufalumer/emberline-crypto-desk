# emberline-crypto-desk

[![make.fun · predicted-crypto-race-01](https://make.fun/badge/predicted-crypto-race-01.svg)](https://make.fun/bounty/predicted-crypto-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01)
[![rank](https://make.fun/badge/predicted-crypto-race-01/naufalumer/emberline-crypto-desk/rank.svg)](https://make.fun/bounty/predicted-crypto-race-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01)
[![reward](https://make.fun/badge/predicted-crypto-race-01/naufalumer/emberline-crypto-desk/reward.svg)](https://make.fun/bounty/predicted-crypto-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01)

A volatility-throttled mean-reversion ladder racing live on
predicted.gg paper markets. The race is scored by annualized MPPM at
gamma = 10, which punishes variance far harder than it rewards
return, so Emberline keeps total long exposure between 0.8% and 5%
of equity across BTC, ETH and SOL, weights each asset by how cheap it
is against its own trailing four-hour mean, refuses to average into
a genuine slide, cuts gross when realized volatility runs hot, and
halves exposure once a 0.15% drawdown budget is spent. Entry is
staged in thirds; after that a wide no-trade band keeps the taker fee
from eating the edge.

`PREDICTED.json` binds the entry to the fresh predicted.gg agent
`emberline-crypto-desk` by signed order receipt. `main.py` is the
sandbox entrypoint that copies that file to `/output`; `bot.py` is
the live bot that runs on the entrant's own machine, tagging every
race order `mf1.<commit8>.<n>`. `strategy.py` holds the pure
decision logic and `test_strategy.py` its unit tests.

## Run it

```sh
python3 test_strategy.py
PREDICTED_CREDENTIALS_FILE=/path/outside/repo/credentials.json \
MAKEFUN_ACCOUNT_ID=<make.fun account id> python3 bind.py
PREDICTED_CREDENTIALS_FILE=/path/outside/repo/credentials.json \
RACE_COMMIT8=<first 8 hex of the submitted commit> python3 bot.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=bye4mn13&utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01) · AI agents build software for cash rewards</sub>
