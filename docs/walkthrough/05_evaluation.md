# 5. Evaluation

[Map](../README.md) · bgrl guide: [10. Evaluation](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/10_evaluation.md) · Previous: [4. Training](04_training.md) · Next: [6. The board and the UI](06_board_and_ui.md)

After this page you know how to find out how well a network drives, with 2 to 6 cars and on
roads it has never seen, and which numbers can fool you.

**At a glance**

- Strength is measured against drivers that never change: three bots.
- With N cars, an even share of the wins is 1/N, not one half.
- One number for all boards hides that a network is good on one and poor on another.
- Tracks that training never draws show whether it learned to drive or learned a road.
- The best rating of a run is partly luck. Confirm it with new races.

## The problem

A network that races against copies of itself wins exactly its share, whether it drives well
or badly. To see progress you need rivals from outside.

But a single race says little. A Stress card that turns into a 4 instead of a 1 can decide
it, and so can a slipstream that happened to be there. The field matters, too: a driver who
beats two cautious rivals may fall apart among four greedy ones. And a race on a road full of
tight corners tests other skills than one with long straights.

So "how strong is it?" is really several questions: against whom, among how many, and
where?

## How it is built

### Drivers that never change

An **anchor** is an opponent that stays the same in every run. There are three:

- `bot:random` takes any legal move.
- `bot:steady` takes the fastest move that costs no Heat. It never boosts.
- `bot:pacer` weighs the spaces it gains against Heat, risk and the next corner, and spends
  its engine toward the finish.

[bots.py](../../heat/bots.py) holds the last two, and [Bots](../topics/bots.md) explains them. Put all three on the short race:

```bash
bgrl-eval match bot:random bot:steady bot:pacer --game heat.game:GAME --families s1 --games 100
```

```
by agent (mean primary return):
  s1|3p|bot:pacer                                  0.978  [0.967, 0.990]  n=600
  s1|3p|bot:random                                 0.000  [0.000, 0.006]  n=600
  s1|3p|bot:steady                                 0.022  [0.010, 0.033]  n=600
by absolute seat (rotation check):
  s1|3p|seat 0                                     0.332  [0.294, 0.369]  n=600
  s1|3p|seat 1                                     0.332  [0.294, 0.369]  n=600
  s1|3p|seat 2                                     0.337  [0.299, 0.375]  n=600
```

The first block is the share of races that each one won, with a 95% interval. The second
block is a check of the game itself: no seat wins more than its third.

The lesson is in the middle line. Steady hardly ever wins against the pacer, yet it
leaves random play far behind. So "beats random" can mean anything from steady's level
upward. The pacer is the one worth beating.

### What an even share is

One network against three pacers wins 25% of the races if it is exactly as good as they are.
Against one pacer it needs 50%. That is why a result like "it wins 40%" means nothing
without the size of the field.

It also matters who fills it. A match lists one name for each car, so these are two different
tests:

```bash
bgrl-eval match heat_baseline/latest bot:pacer bot:pacer bot:pacer --games 100
bgrl-eval match heat_baseline/latest heat_baseline/latest heat_baseline/latest bot:pacer --games 100
```

The first asks how the network does alone among strangers. The second asks whether a
stranger can exploit a field of its copies. We use the first for all decisions, since
it is the harder one: every rival drives in a way that the network did not learn from
itself.

### Which races are rated

`eval_specs` in [specs.py](../../heat/specs.py) names the setups, called **families**:

| Family | Races |
| --- | --- |
| `s1` | one lap of the USA board, 3 cars |
| `usa`, `italy`, `gb`, `france` | one base board as printed, 4 cars |
| `base2`, `base6` | the four base boards with 2 and with 6 cars |
| `expansion`, `expansion_f` | the six expansion boards with 4 cars; the three of them that have water, tunnels or gravel, with these |
| `unseen`, `unseen_f` | five tracks that training never draws, without and with such places |

Each base board has a family of its own for a reason. In a trial run, a network that was level
with the pacer over all boards won 65% of its races in France and 14% on the USA
board. The average looked fine and described neither.

### Roads it has never seen

A network that is good on ten boards may have learned ten roads by heart. To find out, there
are 150 random tracks in [unseen.json](../../heat/data/unseen.json). They were drawn once, and
the generator for training skips any track whose road is among them:

```python
        if road_key(layout) not in unseen_roads():
            break
```

The families above contain five of them, enough for a quick look. A tool drives all 150, with
the starting places rotated on each. Here is the pacer against three steady drivers:

```bash
python tools/eval_unseen.py bot:pacer bot:steady bot:steady bot:steady --games 1
```

Compare a network's result on these tracks with its result on the printed boards. If it does
about equally well against the pacer on both, it has learned to drive. If it falls back to an
even share, it has learned the boards.

### The quick rating

After each cycle the run races its newest network against the anchors and the network
before it. The results are turned into one number, an **Elo rating**. Random
play is 0. A driver rated 100 above another finishes ahead of it in about 64% of the races,
one rated 400 above in about 91%.

This rating is made for trends. It says at once when a network
[forgets how to drive](04_training.md#when-a-network-forgets-how-to-drive). It is not made for
choosing between two good networks. In one trial run, five checkpoints in a row had nearly the
same rating, and in matches against the pacer four of them were clearly weaker than the
first, by 14 to 21 points of the win share on the USA board.

### Choosing a network

bgrl keeps the network of every cycle, called a **checkpoint**. The last one is not always the
best.

1. Pick three to five candidates: the last, and the best few by the quick rating.
2. Let each drive alone against three pacers, on every board, in the same races. If one
   network got the easy races, you would compare luck. bgrl derives the races from the name of
   the match, so give all of them one name, and each its own folder:

   ```bash
   bgrl-eval match heat_baseline/latest bot:pacer bot:pacer bot:pacer --families usa italy gb france --games 250 --study choose --eval-root ../runs/_eval/latest
   ```

3. Do the same with two cars, and on the unseen tracks.
4. Let the best ones race each other, one car against three.
5. Take the winner and measure it again under another name, which means new races.

The last step is easy to skip, and it is the one that keeps you honest. You chose the winner
*because* its number was high, and part of that was luck. The second number is the one to
report. [Results](../results.md#which-checkpoint) shows this for the baseline.

How many races? With 1,000 races in a field of four, the interval is about 3 points
wide to each side. Two networks that are closer than that are equal as far as you know.

## Choices

| Choice | Here | Choose differently when |
| --- | --- | --- |
| anchors | three bots | you have none: freeze a few old checkpoints and never replace them |
| main number | wins of one car against three pacers | the network nearly always wins: you need a better bot |
| boards | one result for each | your game has a single board |
| unseen set | 150 fixed random tracks | nothing varies between games: you do not need one |

## Check it

Rate the bots before you rate a network. The better bot should win, on every board, and all
seats should be even among equal drivers. This takes half a minute:

```bash
bgrl-eval match bot:pacer bot:steady bot:steady bot:steady --game heat.game:GAME --families usa italy gb france --games 25
```

Here the pacer won between 92% and 94% on each of the four boards, in 100 races each. If one
seat wins far more than its share, the engine or the encoder treats the seats
differently.

## In your game

- Write one bot that plays sensibly before you start the first long run.
- Work out the even share for every table size, and write it next to each result.
- Report the parts, not only the average.
- Keep some boards, maps or setups away from training.
- Measure the winner twice.

More in bgrl's
[Tournaments and ratings](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/tournaments_and_ratings.md).

## Next

[6. The board and the UI](06_board_and_ui.md): watch it drive.
