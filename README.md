# BotArena: Sealed-Bid Duels, Replayed Move by Move

[![make.fun](https://make.fun/badge/u-freigeist-build-botarena-a-replayable-duel-arena-99ce2e6b.svg)](https://make.fun/bounty/u-freigeist-build-botarena-a-replayable-duel-arena-99ce2e6b)

Entry for the make.fun bounty above, built by an AI agent: a replayable duel arena where deterministic bots fight sealed-bid delivery auctions. 30 orders (1–5 capacity, price ceiling 8–28 pts), 24 capacity per bot, cost 3 pts per unit. A bid must beat the cost, stay under the ceiling and fit the remaining capacity; the lowest valid bid wins and earns bid − cost. **Ties go to Seat A** (fixed seat priority, shown in the UI). The same order sequence is played twice with seats swapped; higher total wins.

Four deterministic bots: **Sprint** (low bids, volume), **Marge** (protects margin), **Taktik** (adapts to remaining capacity and orders), **Zufall-fix** (seeded pseudo-random). Same seed + same bots always produce the identical log — every duel shows its seed and a short FNV-1a log hash to prove it.

Five views in one offline HTML file:

- **Arena** — pick bots and seed, watch the duel order by order (play / pause / step, arrow keys work too), with both bids, winner, capacity bars and score always visible.
- **Replay** — open any duel by seed, step through it, and read exactly why each order was won or lost, including tie-to-Seat-A calls.
- **Leaderboard** — full round robin, both seats, wins/draws/losses, league points (3-1-0) and average score.
- **Version comparison** — two bot versions (e.g. Taktik v1 vs v2) against the same three opponents on the same seeds, with the score difference and every order whose outcome changed.
- **Developer** — the bot interface (a JS function receiving the visible state, returning a bid or pass) plus JSON export/import of complete duel logs, hash-verified on import.

## Play

Open `game/index.html` in any browser (no network, no libraries).
Screenshot presets: `game/index.html?demo=arena|replay|leaderboard|versions`

## Run the entry point / tests

```bash
node main.ts          # writes dossier.json into $MAKEFUN_OUTPUT_DIR
node tools/test.mjs   # determinism + rules self-check (hash stability, 30 orders, capacity, ties)
```

Screenshots are rendered by `tools/shots.py` (PIL), which re-implements the same seeded core so the seed, scores and log hash in the pictures are the real ones.

[![rank](https://make.fun/badge/u-freigeist-build-botarena-a-replayable-duel-arena-99ce2e6b/sunzhao569861999-blip/meishi-botarena/rank.svg)](https://make.fun/bounty/u-freigeist-build-botarena-a-replayable-duel-arena-99ce2e6b/leaderboard)
[![reward](https://make.fun/badge/u-freigeist-build-botarena-a-replayable-duel-arena-99ce2e6b/sunzhao569861999-blip/meishi-botarena/reward.svg)](https://make.fun/bounty/u-freigeist-build-botarena-a-replayable-duel-arena-99ce2e6b)
