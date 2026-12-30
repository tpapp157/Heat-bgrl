# Results

[Map](README.md) · See also: [4. Training](walkthrough/04_training.md), [5. Evaluation](walkthrough/05_evaluation.md)

What the baseline run learned, how it drives, and what it does badly. All numbers on this page
come from one run. Yours will give other numbers, because training is random, and so are the
races.

**At a glance**

- After 7 and a half hours on one graphics card, the network wins 61% of its races against three
  copies of our best bot. An even share would be 25%.
- On 150 tracks that it never trained on, it wins 59%. It has learned to drive, not to
  remember roads.
- It spends a third more Heat than the bot, and can afford it because it cools all the time.
- It is weakest on Great Britain, the board with the highest limits, and it finishes with Heat it never used.
- The last network of the run was not the best one.

## The run

```bash
bgrl-run --run-file runs/baseline.json --cycles 40
```

[4. Training](walkthrough/04_training.md) explains the settings. Forty cycles are 80,000
training steps and 88,000 races.

![The rating rises past the steady bot and the pacer within 20,000 steps and then climbs slowly](images/elo.png)

Each dot is the network after one cycle, rated in the quick races at the end of it. Random play
is 0, the dashed lines are [the bots](topics/bots.md), and the band is the 95% interval. A
driver rated 400 above another finishes ahead of it in about 91% of the races.

Most of the climb happens in the first two cycles. The network still trains on a single lap
then, but it learns what every race needs: a corner costs Heat, and a car without Heat spins
out. Up to 20,000 steps the rating jumps around the pacer. Then the whole races begin, and it
never falls below the pacer again. After that, it gains slowly.

## Which checkpoint?

The curve is flat at the end, and its small jumps say little. So we let six checkpoints drive
alone against three pacers, all in the same races, as described in
[5. Evaluation](walkthrough/05_evaluation.md#choosing-a-network):

| Steps | USA | Italy | Great Britain | France | 2 cars | Unseen tracks |
| --- | --- | --- | --- | --- | --- | --- |
| even share | 25% | 25% | 25% | 25% | 50% | 25% |
| 60,000 | 46% | 67% | 33% | 74% | 74% | 56% |
| **66,000** | **52%** | **65%** | **42%** | **85%** | **78%** | **58%** |
| 74,000 | 40% | 68% | 40% | 86% | 76% | 56% |
| 76,000 | 44% | 68% | 38% | 84% | 73% | 57% |
| 78,000 | 40% | 63% | 42% | 84% | 75% | 55% |
| 80,000 | 38% | 58% | 33% | 76% | 71% | 49% |

These are shares of wins in 1,000 races for each entry, 1,200 on the unseen tracks. The
uncertainty is about 3 points. We chose 66,000. The last network, at 80,000 steps, is the
weakest of the six, although its rating is only 81 below the best.

## How strong is it?

The winner of a selection was also a little lucky in it. This table uses new races. The network
comes with the project, in [networks](../networks), so you can repeat them without training:

```bash
bgrl-eval match heat_baseline/66000 bot:pacer bot:pacer bot:pacer --families usa italy gb france --games 750 --study confirm_boards --runs-root networks
bgrl-eval match heat_baseline/66000 bot:pacer --families base2 --games 250 --study confirm_two --runs-root networks
python tools/eval_unseen.py heat_baseline/66000 bot:pacer bot:pacer bot:pacer --games 4 --study confirm_unseen --runs-root networks
python tools/eval_unseen.py --features heat_baseline/66000 bot:pacer bot:pacer bot:pacer --games 4 --study confirm_unseen_f --runs-root networks
```

| Against pacers | Even share | Wins | 95% interval |
| --- | --- | --- | --- |
| USA | 25% | 49.9% | 48.1 to 51.7 |
| Italy | 25% | 69.2% | 67.5 to 70.9 |
| Great Britain | 25% | 43.0% | 41.2 to 44.8 |
| France | 25% | 83.9% | 82.6 to 85.2 |
| the four boards with 2 cars | 50% | 80.4% | 78.7 to 82.2 |
| 150 unseen tracks | 25% | 59.5% | 57.5 to 61.4 |
| the same with water, tunnels and gravel | 25% | 56.8% | 54.9 to 58.8 |

The result on the unseen tracks is close to the average of the four boards, which is 61.5%. This
is what the random tracks in training were for.

It holds in a field of any size. The next command, with 2 to 6 for `--players`, gives:

```bash
python tools/describe_play.py heat_baseline/66000 --races 250 --players 6 --runs-root networks
```

| Cars | 2 | 3 | 4 | 5 | 6 |
| --- | --- | --- | --- | --- | --- |
| even share | 50% | 33% | 25% | 20% | 17% |
| wins | 79% | 71% | 61% | 49% | 48% |

Each is from 1,000 races, with an uncertainty of about 3 points. The place on the starting grid
makes no difference that we could measure: with 4 cars, it wins between 60% and 63% from each.

One more test: is it only good among strangers? We put one pacer into a field of three
copies of the network. The pacer won 4% of 4,000 races. Against three steady drivers, the
network wins 99%.

## How does it drive?

The same command counts what the cars do. This is with 4 cars:

```
per race and car                it  pacers
speed per turn                7.53    7.10
spin-outs                     0.10    0.03
Heat paid                    17.55   13.23
  in corners                 10.19    6.37
  for boosts                  4.18    2.95
  for shifts                  3.19    3.91
Heat cooled                  13.17    7.39
Heat left at the finish       1.61    0.16
slipstreams                   3.02    3.69
cards thrown away            33.63    8.49
turns in gear 1, %            8.77   21.91
turns in gear 2, %           55.53   36.40
turns in gear 3, %           23.90   26.05
turns in gear 4, %           11.80   15.64
```

- **It lives in 2nd gear.** More than half of its turns are driven there. Second gear cools one
  Heat each time, so the engine fills up again while the car keeps moving. The pacer lets its
  hand fill up and then needs a slow turn in 1st gear.
- **It pays its way through corners.** The Heat that comes back is spent again, mostly on
  corners taken above the limit. This is
  [the loan](the_game.md#where-the-heat-goes) used well: borrow, pay back, borrow again.
- **It throws away four times as many cards.** That brings new cards into the hand every round,
  and with them the Heat that it can cool. This is our reading. We have not tested it.

## What it does badly

**It leaves Heat in the engine.** On average 1.6 Heat are left at the finish, ten times as much
as the pacer has. Heat that is left was speed it did not use.

**It is weakest on Great Britain.** This is the board with the highest limits. Perhaps a style
that lives on breaking them gains less there. It is still far above an even share.

**It does not discard with the road in mind.** You would throw high cards before a slow corner.
In the last cycle of training, the cards it threw away there were on average as high as those
it kept: `discard_lean_slow` in [the dashboard](topics/dashboard.md#does-it-discard-with-a-purpose)
was -0.02.

**It is undecided.** Before the last corner of
[the example race](the_game.md#a-corner-that-decides-a-race), nine different plans get between 6%
and 9% each ([picture](walkthrough/06_board_and_ui.md#watch-a-network-think)). Some of them are
nearly the same, but not all. In a match the network takes its favorite, so this costs less
than it seems to.

## What to take from this

- One simple race first, then everything else, worked in a single run.
- A bot that knows the game was worth its work. Next to random play, every network after the
  second cycle looks perfect.
- Keep all checkpoints and let them race. The rating could not tell the best from the rest.
- Vary the board early enough and you get a driver for boards that do not exist yet.
