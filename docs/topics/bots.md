# Bots

[Map](../README.md) · Used in: [4. Training](../walkthrough/04_training.md#who-sits-in-the-other-cars), [5. Evaluation](../walkthrough/05_evaluation.md#drivers-that-never-change)

**Read this when** you want to know who the network races against, or want to write such an
opponent yourself.
**Skip it when** you have a strong opponent already.

## The problem

Random moves are a poor opponent. A car that takes corners at any speed spends the race
spinning, and soon even a poor network beats it every time. To see whether a
network is any good, you need a driver that knows what a corner is.

It does not have to be brilliant. It has to be sensible, always the same, fast enough for
millions of decisions, and honest: it may not look at cards that a player cannot see.

## How it works here

Both bots choose from the rows that [describe each option](options_as_rows.md) to the network.
So they know what a player may know, and nothing else. They also need no code for adding up
cards or odds. A bot is just an opinion about the rows.

### Steady

Steady takes the fastest plan that costs no Heat. It never boosts and never throws a card
away. So it hardly ever spins out, and it finishes with an engine full of Heat that it
could have used.

### Pacer

The pacer gives every option a score in spaces, and takes the best:

```python
    score = (_one(raw, "moved", 1) - price * paid - SPIN * _one(raw, "spin")
             - TO_COME * to_come(state, raw, land))
```

In words: the spaces it gains, minus what the Heat is worth, minus the risk of spinning out,
minus the trouble that waits at the next corner. For plans it adds something for Heat that is
cooled.

Two of these terms make it a decent driver:

- **The price of Heat changes.** Early in the race, one Heat is worth 1.1 spaces, since it
  comes back as a dead card. In the last quarter the price falls to 0.3, if there is more Heat
  than the remaining corners need. So it saves first and spends at the end.
- **It looks one corner ahead.** `to_come` asks: with the cards I keep, could I still take the
  next corner? A plan that leaves only high cards in front of a tight corner loses points.

Before a straight it throws away its 0s and 1s, and before a tight corner its 4s and 5s.

### How good are they?

```bash
python tools/bot_races.py --races 200
```

```
pacer against 3 steady, 200 races 
board    win share      place  rounds | per race: spin-outs   Heat paid  boosts  slipstreams  Engine left   (the others)
all     0.880 +-0.045   1.19    19.9 |   0.07 (0.00)   13.75 (0.25)   3.21 (0.00)   2.07 (4.41)   0.17
usa     0.840 +-0.102   1.20    19.1 |   0.28 (0.00)   16.12 (0.82)   3.00 (0.00)   1.18 (4.19)   0.12
italy   0.920 +-0.075   1.18    23.7 |   0.00 (0.00)   14.62 (0.08)   5.06 (0.00)   2.84 (5.75)   0.32
gb      0.900 +-0.083   1.18    16.5 |   0.00 (0.00)   12.68 (0.02)   3.08 (0.00)   2.06 (3.87)   0.18
france  0.860 +-0.096   1.18    20.2 |   0.00 (0.00)   11.58 (0.07)   1.68 (0.00)   2.20 (3.84)   0.06
```

One pacer against three steady drivers wins 88% of the races, where 25% would be even. Look at
the Heat. The pacer pays about 14 in a race, more than twice what its engine holds, so
it has cooled and spent it again. At the finish almost nothing is left. Steady pays next to
nothing.

### What the pacer does not know

- It never looks at the other cars. It takes a slipstream when one is offered, as long as it
  adds nothing to the bill, but it does not plan for one.
- It looks only at the next corner, not at the one after it.
- It is always the same, so an opponent can learn its habits.

These gaps are useful. A network that beats the pacer by a wide margin has probably found
something in at least one of them.

### Tuning it

The weights are plain numbers at the top of [bots.py](../../heat/bots.py). The same tool
tries others, for one car against three with the usual weights:

```bash
python tools/bot_races.py pacer pacer --set SPIN=8 HEAT_PRICE=1.2
```

An even share is now 25%. With 1,000 races, the number shakes by about 3 points, and if you try
ten settings, the best of them was also lucky. Measure it once more before you believe it.

## Options

| Weight | Value | Meaning |
| --- | --- | --- |
| `HEAT_PRICE`, `HEAT_PRICE_END` | 1.1, 0.3 | what one Heat is worth in spaces, early and at the end |
| `SPIN` | 12 | what a spin-out costs |
| `COOLING` | 1.1 | what it is worth to cool one Heat |
| `TO_COME` | 1 | each point of speed too much at the next corner |
| `END` | 0.25 | the part of the race in which Heat gets cheaper |

## Check it

```bash
python -m pytest tests/test_bots.py
```

It races the bots against each other and makes sure that the pacer beats steady. The
[golden races](../walkthrough/03_check_and_play.md#what-only-you-can-check) notice when a bot
starts to choose different moves.

## Pitfalls

- **Changing a bot after the first results.** Every rating against the old one loses its
  meaning. Add a new bot instead.
- **A bot that sees too much.** Give it the same input as the network, not the state of the
  game.
- **Training only against bots.** The network learns to beat them, and little else. Here they
  sit in [15% of the races](../walkthrough/04_training.md#who-sits-in-the-other-cars).

## Reference

bgrl: [Choosing opponents](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/08_selfplay.md#choosing-opponents)
and [Entrants](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/10_evaluation.md#entrants).
