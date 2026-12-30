# 4. Training

[Map](../README.md) · bgrl guide: [5. First run](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/05_first_run.md) to [9. The learner](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/09_learner.md) · Previous: [3. Check and play](03_check_and_play.md) · Next: [5. Evaluation](05_evaluation.md)

After this page you know how one run leads a network from its first corner to races of six
cars on tracks it has never seen, and why each setting has its value.

**At a glance**

- A run is one JSON file. It lists only what differs from bgrl's defaults.
- The races get harder during the run: one lap first, then whole races, then more cars,
  then new roads.
- In three of ten races the network meets others than itself: a bot, or its own past.
- The learning rate is a fifth of the default. With the default, the network kept
  forgetting how to drive.

## The problem

A network that has learned nothing moves at random, and a random driver is a sad sight. It
takes corners at any speed, spins out many times and needs about twice as many rounds as a
sensible one. Somewhere in there it paid a Heat at the right moment, but the result of the
race says nothing about that.

So the first difficulty is to give it races from which something can be learned. The second
comes later. A driver who only ever races copies of itself learns what works against
those copies. If all of them brake too early, braking early looks fine. And if the
network changes too much at once, its rivals change as well, and what it has just learned is
out of date.

## How it is built

Training repeats one **cycle**: the network drives a round of races against itself and
others, learns from them, and drives some rated races. The learning part is an **epoch**
of 2,000 small **steps**.

### First a tiny run

```bash
bgrl-run --run-file runs/smoke.json --cycles 1
```

[smoke.json](../../runs/smoke.json) drives 64 races, trains a very small network for 30
steps and rates it, all on the CPU in about a minute. It says nothing about strength. It
shows that the parts fit together, which is worth knowing before a run that takes hours.

### The real run

```bash
bgrl-run --run-file runs/baseline.json --cycles 40
```

[baseline.json](../../runs/baseline.json) needs a GPU. If the run is interrupted, the same
command with the number of missing cycles goes on from the last finished one. The rest of
this section explains every setting in the file.

### The races get harder

`selfplay.specs` is the list of races to draw from. Each entry has a weight, and here most
weights follow a schedule: they change with the number of the cycle. This one starts at 0,
grows from cycle 20 on and is complete at cycle 23:

```json
      {"family": "5p", "gen": "full", "weight_schedule": {"clock": "cycle", "at": [19, 20, 23], "value": [0.0, 0.25, 1.0]}, "params": {"num_players": 5}},
```

Together the entries give this program:

| Cycles | New | Share of the races |
| --- | --- | --- |
| 0 to 9 | one lap of the USA board, 3 cars | 100% |
| from 10 | whole races on the four base boards with 2, 3 and 4 cars | 33% for each number of cars |
| from 20 | 5 and 6 cars | rising to 20% for each number of cars in cycle 23 |
| from 25 | random tracks and the six expansion boards | rising to 69% in cycle 28 |
| from 31 | water, tunnels and gravel | rising to 34% in cycle 33; as many random races without them |

The order follows what a driver needs first. One lap is short, so the result comes soon
after the decisions that led to it, and there are still four corners to learn from.
A second lap adds what makes Heat hard:
[the loan has to be paid back](../the_game.md#where-the-heat-goes) before the race is
over. More cars add traffic. New roads come late, because they ask for something that must
already be there: a way of driving that can be carried from one track to another.
[Tracks](../topics/tracks.md) describes these roads.

The four base boards never disappear. At the end they still make up 31% of the races, so
that the network does not lose on them what it gains elsewhere. bgrl calls such a program a
[curriculum](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/curricula.md).

Three things help when you write one:

- **How a schedule is read.** `at` lists cycles and `value` the weights there. In between, the
  weight moves in a straight line; before the first and after the last cycle it stays as it is.
  So `"at": [9, 10], "value": [1.0, 0.0]` is a switch, and `[19, 20, 23]` with
  `[0.0, 0.25, 1.0]` a slow start.
- **Weights are not shares.** A share is a weight divided by the sum of all weights in that
  cycle. That is why the random tracks can get 69% with a weight of 11: the five entries with
  the base boards have 1 each. When a new entry comes in, all others shrink.
- **Look at what is driven.** Each round of self-play writes its `mixture` into the log as it
  starts, with the share of every family.

New kinds of races come in over a few cycles where the step is large, as with more cars and new
roads. The move from one lap to whole races is a hard switch, because the short race has
nothing left to teach that the long one does not contain.

**Does the short race help?** In our trials we trained two networks for about as many cycles.
One saw whole races from the start, 19 cycles of them. The other began with 10 cycles of the
one-lap race and then had 8 of whole races. This is how often each won with one car against
three pacers, where 25% would be even:

| | USA | Italy | Great Britain | France |
| --- | --- | --- | --- | --- |
| whole races only | 20% | 33% | 20% | 61% |
| the short race first | 35% | 59% | 31% | 58% |

One car of the second against three of the first won 32% of the races. That speaks for
starting small, but it was one run of each kind, and luck may have had a part in it. For the
later steps we have no such comparison.

### Who sits in the other cars

`selfplay.seating` decides that. In the first ten cycles the network drives every car. After
that there are three kinds of races:

| Name | Share | The other cars |
| --- | --- | --- |
| `mirror` | 70% | the network itself |
| `vs_pacer` | 15% | [the pacer](../topics/bots.md), a bot that weighs spaces against Heat |
| `vs_past` | 15% | older versions of the network, four of them loaded for each round and spread over the whole run |

The bot punishes habits that all copies share. The older networks punish forgetting: whoever
finds a new trick must still beat the driver from ten cycles ago.
In these races the network has a single car, because the question is how it does in a field
of strangers. Mirror races stay the main part. A driver who trains only against the pacer
learns to beat the pacer, which is a smaller goal.

### How much is driven

| Setting | Value | bgrl default | Reason |
| --- | --- | --- | --- |
| `selfplay.max_games` | 2200 | none | a round ends when all of its races are over, see below |
| `selfplay.target_rows` | 10,000,000 | enough for one epoch | out of reach on purpose, so that it never ends a round |
| `selfplay.actors`, `selfplay.k` | 8, 256 | CPU cores minus 2; from 512 races in all | 2,048 races at once give the GPU large batches. Adapt the first to your CPU |
| `selfplay.server.cache_policy`, `memory_fraction` | `threshold`, 0.75 | `every_pass`, 0.25 | faster, but only for a run that has the GPU to itself |
| `learner.cap_unit`, `learner.cap` | `seat`, 96 | `game`, 64 | a car decides about 60 times in a whole race. The default takes 64 decisions from a whole *race* and would leave most of them unused |

The first line hides a trap. Normally a round ends when there are enough decisions to learn
from, and the races still on the road are dropped. Those are not just any races. They are
the long ones: more laps, more cars, more spin-outs. The network would see fewer of
exactly the races it finds hardest. With a fixed number of races, all of them are driven to
the end.

### How the network learns

| Setting | Value | bgrl default | Reason |
| --- | --- | --- | --- |
| `learner.lr` | 0.0001, falling to 0.00003 between cycles 32 and 38 | 0.0005 | the network forgot too much at the default, see the next section |
| `learner.stream_weights` | win 1, place 0.05 | `win` only | five of six cars lose. `place` tells them whether they were second or last. More would teach the network to defend a second place |
| `learner.lam` | 0.9 for both | 1 | how far a decision is judged by what really came of it. With 1 only the result counts, and luck in the last rounds blames or praises the first |
| `learner.time_unit` | `turn` | `decision` | `lam` counts rounds. Otherwise a round with a boost and a slipstream would seem longer than one without |
| `learner.targets` | `gae` | `vtrace` | not compared for this game |
| `learner.operator` | `neurd` | the same | written out because the next line belongs to it |
| `learner.neurd_beta` | 4 | 2 | how strongly the network may prefer one option. With 30 plans to choose from, a low limit leaves the best plan too little of the probability. Not compared on its own |
| `learner.refs` | `alpha` 0.2, `lag` 6 epochs | 0.05, 2,000 steps | a pull toward the network's own recent past, so that habits change slowly |
| `learner.batch_size`, `learner.steps_per_epoch` | 128, 2000 | 256, 2000 | small batches need less memory; the number of steps is the default |
| `learner.optimizer`, `learner.weight_decay` | `adamw`, 0.05 | `adam`, 0 | keeps the weights small over a long run |
| `learner.ratio_tol` | 0.5 | 0.02 | see below |

**The ratio check** (`ratio_tol`) makes sure that the network that learns is the one that
drove. It looks at the single worst decision, and a network that is quite undecided between
two plans can tip over from a rounding difference alone. For a new game, keep the
default: a real difference is a serious mistake.

### When a network forgets how to drive

In our first trial, on the one-lap race with bgrl's default learning rate, the network was
better than the pacer after some cycles and worse than random moves after others. These are
ratings ([Elo](05_evaluation.md#the-quick-rating)) after each of the ten cycles, with random
play at 0:

| Learning rate | Rating after cycles 1 to 10 |
| --- | --- |
| 0.0005 | 654, 999, **-179**, 1166, 1102, 749, 1068, 1311, **570**, 1246 |
| 0.0001 | 1113, **588**, 1123, 1047, 1339, 1311, 1349, 1235, 1351, 1522 |

Three times in ten cycles the first network lost much of what it had learned, and twice
nearly all of it. It had not switched to a style that the rating misjudged: after both of
these falls, it also lost almost every race against the network from the cycle before.

We tried several cures. Stopping an epoch as soon as the network had changed a lot did not
help, because it changed within the first hundred steps. A much stronger pull toward the
past did prevent the jumps, and most of the learning as well. Smaller steps helped: the
second network fell once, early on, and then held what it had. In the end it was the
strongest. These were single runs, so luck may have had a part in it.

If your own network jumps like this, try a lower learning rate first. And look at the
rating, not only at the alarm `probe_kl_max`. The alarm says that the network has changed a
lot. It cannot say whether that was good.

### How it is measured

| Setting | Value | bgrl default | Reason |
| --- | --- | --- | --- |
| `eval.anchors` | random, steady, pacer | random | after a few cycles random drivers lose every race and measure nothing |
| `eval.families` | the four base boards with 4 cars, all four with 2 and with 6 | all | the goal of the run, rated from the first cycle on, also while it still trains on one lap |
| `eval.games_per_cell` | 16 | 8 | less noise |
| `eval.device`, `eval.actors`, `eval.k` | `cuda`, 8, 64 | `cpu`, 2, 8 | faster; the GPU is free between two epochs |

[5. Evaluation](05_evaluation.md) is about what these ratings can tell you, and what not.

### What to expect

The baseline took 7 and a half hours on an RTX 5070 Ti and used about 3 GB of its memory. A cycle
lasts 9 to 13 minutes. These are its ratings minus the pacer's, so 0 is as good as the pacer:

| Cycles | Races | Rating minus the pacer's |
| --- | --- | --- |
| 0 to 9 | one lap | -885, -50, -180, -77, -164, -52, 202, -120, -29, 82 |
| 10 to 19 | whole races | 201, 173, 264, 162, 93, 248, 161, 198, 218, 152 |
| 20 to 39 | more cars, new roads | between 102 and 318, the last ten between 216 and 318 |

- **The first ratings are low.** The run trains on one lap and is rated on whole races.
- **Jumps.** The largest fall from one cycle to the next was 322 points, in cycle 7. With
  the lower learning rate at the end, the ratings move less.
- **Two alarms.** `shortfall` came in cycles 1 to 9: 2,200 short races give fewer decisions than
  an epoch wants, so some are used more than once. `probe_kl_max` came once, in cycle 9.
- **No fall when something new began.** You may well see one; a trial run had it.
- **Memory.** The column `shMB` in the report must not keep growing. On Windows it shows
  that the GPU memory is full and spills into the much slower main memory.

## Choices

| Choice | Here | Choose differently when |
| --- | --- | --- |
| program | short races first | the network learns the whole game from the start: leave the program out |
| opponents | itself, a bot, its past | you have no bot that beats random play clearly: only its past |
| end of a round | a number of games | all games are about equally long: the default is simpler |
| second goal | place, with a small weight | places do not matter in your game, or only they do |
| learning rate | a fifth of the default | the ratings rise steadily: keep the default, it learns faster |

## Check it

A run file can be wrong in ways that show only after hours, such as a schedule for a race
that cannot be drawn. This test loads both files, resolves every setting, draws races and
puts them through a network:

```bash
python -m pytest tests/test_run_files.py
```

## In your game

- Make a tiny run file first. It finds most mistakes in a minute.
- Start with the shortest game that still contains the main decision.
- Ask which games are missing when a round ends early.
- Write down a reason for every setting you change, and say so when you have not tested it.
- When strength jumps up and down, change one thing at a time.

## Next

[5. Evaluation](05_evaluation.md): is the network any good? If you want the answer first, see
[Results](../results.md).
