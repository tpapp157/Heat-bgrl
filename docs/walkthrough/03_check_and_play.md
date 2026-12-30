# 3. Check and play

[Map](../README.md) · bgrl guide: [4. Check and play](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/04_check_and_play.md) · Previous: [2. The encoder](02_encoder.md) · Next: [4. Training](04_training.md)

After this page you know how to find mistakes in a game before a network learns them, and
how to read a race from its log.

**At a glance**

- bgrl's conformance kit checks what every game must get right.
- It does not know the rules of Heat. Small positions, facts that always hold and
  recorded races cover those.
- Some positions almost never come up by chance. The kit gets a way to reach them.
- A race you have driven yourself shows things that no test looks for.

## The problem

Suppose a slipstream over a corner forgot to charge for the corner. No error
would appear. The network would find out that slipstreams are wonderful, train for hours,
and become very good at a game that is not Heat.

Hidden cards make it worse. If a rival's plan slips into the numbers that the network sees,
self-play looks better than ever, because everybody drives with a spy. The mistake
shows only when the network meets a person who does not hand over their cards.

Neither mistake stops a run, so both have to be found before it.

## How it is built

### The conformance kit

```bash
bgrl-test --game heat.game:GAME --games 2
```

It plays races with random moves and checks the positions on the way. A race of Heat is long
for a check that looks at everything, so this takes about 25 minutes, even with two
races per setup. `--only T1,T6` runs single checks. These are some of its
lines, shortened:

```
PASS T1   fuzz: C-legal, C-settle, C-returns, caps, decisions/turn  [games=210 ... decisions=73852 ... phases=4/4 ...]
PASS T2   replay determinism, C-rng, C-moves  [games=38 decisions=13917 ...]
PASS T6   C-info: resample_hidden keeps encoding, legal moves, invariants  [points=1195 encodings_compared=2946 ...]
PASS T9   C-plan: planning bots invariant to resample_hidden  [applicable=False seconds=0]
    note: not applicable: no planning bots (greedy1 needs heuristic_value)
PASS T10  C-sim: pending choices hidden, committed count shown  [points=421 comparisons=1640 commit_pairs=4562 ...]
PASS T12  symmetry: inverse cells, masks, state equivariance  [applicable=False seconds=0]
    note: not applicable: the encoder declares no symmetries
```

T6, T10 and T15 matter most here. They deal the cards that a player cannot see again, or
change what the others secretly do, and check that this player is shown exactly the same.
If your game has hidden cards and the kit calls T6 or T15 "not applicable", something in
the game module is declared wrong.

The notes `not applicable` and `skipped` are worth reading once. Heat has three: there is no bot that
looks ahead, a race has no symmetry to use, and the rows for the other cars differ in a way
that T24 cannot compare, so [test_encoder.py](../../tests/test_encoder.py) does that.

With a run file, the kit draws the races that this run will really use:

```bash
bgrl-test --run-config runs/baseline.json --games 2
```

### Positions that chance does not find

A driver who moves at random spins out all the time, but seldom fills a whole hand with
Heat, and hardly ever does so on a flooded road. If the kit never sees that hand, nobody
has checked what the engine offers there.

[fixtures.py](../../heat/fixtures.py) keeps a list of such moments. Each has a race in which
it can happen and a condition that recognizes it:

```python
    "clutter_on_water": ({"track": "japan", "features": "printed", "num_players": 2},
                         _clutter_on_water),
    "full_space": ({**SHORT, "num_players": 6}, _full_space),
```

A tool tries seeds until the condition holds and prints the seed and the number of moves.
`fixture_states` turns them into lists of moves, and the kit replays these and checks every
position on the way. The lists come from the present rules, so when a rule changes, a
moment can get lost. Then `test_the_position_comes_up` fails and the tool looks again:

```bash
python tools/find_fixtures.py
```

### What only you can check

Three kinds of tests know Heat:

| Kind | What it finds | Where |
| --- | --- | --- |
| **Rule tests**: cars and cards put in place by hand, one round, the expected result | a rule you got wrong | [test_engine.py](../../tests/test_engine.py), [test_road.py](../../tests/test_road.py), [test_finish.py](../../tests/test_finish.py) |
| **Invariants**: facts that hold after every move, checked in random races | positions that cannot exist | `check_invariants` in [engine.py](../../heat/engine.py) |
| **Golden races**: recorded races with every move and the places | a change you did not intend | [test_golden.py](../../tests/test_golden.py) |

The slipstream that forgets the corner would fail a rule test,
`test_a_slipstream_over_a_corner`.

The most useful invariant is about the Heat that [travels](../the_game.md#where-the-heat-goes)
between engine, hand, deck and discard pile. Many steps move cards, and each could lose
one. But the total never changes, except when a spin-out adds Stress. So one line guards
all of them:

```python
        assert cards.totals() == expected, "cards appeared or vanished"
```

Golden races are for cleaning up. There are 14, with 2 to 6 cars, on printed and random
tracks, and each is replayed move by move. The test also compares which options were
offered at every decision, so a change is noticed even if the race ends the same way. When
you change a rule on purpose, record them again:

```bash
python tests/test_golden.py --write
```

### The test suite

The kit is part of the tests, too ([test_kit.py](../../tests/test_kit.py)). The checks that
take long are marked `slow`, and the default run leaves them out, because tests that take
ten minutes are tests that nobody runs:

```bash
python -m pytest              # about two minutes
python -m pytest -m slow      # the slow ones; run them before a long training
```

### Drive a race

```bash
bgrl-play --game heat.game:GAME --preset s1 --vs bot:pacer --seed 5
```

You are P0, on one lap of the USA track against two copies of
[the pacer](../topics/bots.md). The terminal prints the road, your cards and every move
you can make. Part of it:

```
Your hand: 2, 2, 0, 5, Stress, Stress, Heat
Your deck, in no order: 1, 1, 1, 2, 3, 3, 3, 4, 4, 4, Stress
...
    [m17] g3 2 5 S  3rd gear: 2, 5, Stress (Speed 8-11, shift 1 Heat)
    ...
    [m21] g3 5 S S  3rd gear: 5, Stress, Stress (Speed 7-13, shift 1 Heat, corners 0.4 Heat, spin-out 7%)
```

`move g3 2 5 S` plays 3rd gear with a 2, the 5 and a Stress card. The numbers in brackets
come from [the same rows](02_encoder.md#every-option-says-what-it-leads-to) that the network
gets, so while you drive you also test the encoder: does the car do what the row said?
`undo` takes a move back, where that is still possible, and `help` lists the other
commands. `bgrl-serve` offers the same race in the browser.

### Read a log

After every move, the terminal, the browser and the replays say what happened. The log is
where you find out why a car is suddenly last, so it pays to be able to read it. This is
[the race from the game page](../the_game.md#a-corner-that-decides-a-race), this time from
the start:

| Round | What happens | In the log |
| --- | --- | --- |
| 1 | P0 pays 1 Heat to start in 3rd gear | `P0: 3rd gear: 3, 3, 4, 1 Heat for the shift` |
| | P1 starts lower and boosts instead; the first card it flips is no speed card | `P1: flips Stress, 3` |
| 2 | P1 ends its move beside P2 and takes the slipstream | `P1: slipstream 2 spaces` |
| | it was one too fast in the corner before | `P1: pays 1 Heat (corner)` |
| 3 | P0 is last and gets the push for cars at the back | `P0: adrenaline: +1 Speed` |
| 4 | P2 gambles on two Stress cards; the first turns out to be a 2 | `P2: flips Heat, 0, 2` |
| | that is 3 above the limit, and more than half of its engine is gone | `P2: pays 3 Heat (corner)` |
| 5 | P0 stops right in front of the third corner | `P0: moves 12 to space 48, lap 1 of 1` |
| 6 | P2 cannot pay for the same corner | `P2: spins out, back to space 48, lap 1 of 1, 1 Stress card` |
| | P0 takes it at the limit of 3, for free | `P0: moves 3 to space 51, lap 1 of 1` |
| 7 | P1 draws level with P0 before the last corner | `P1: moves 7 to space 56, lap 1 of 1` |
| 8 | P0 pays to get through it first | `P0: pays 4 Heat (corner)` |
| 9 | and is first over the line | `P0: takes place 1` |

This is round 2, when the log says `P1: moves 8 to space 18` and the engine asks P1 about the
slipstream:

![P1 and P2 side by side on space 18, behind the first corner](../images/slipstream.png)

P1 has crossed the corner already, but has not paid yet. The bill comes after the slipstream,
since those two spaces could lead over another corner.

Look at round 4 again. P2 plans two Stress cards in front of a corner with a limit of 3,
gets away with it, and leads the race. The mistake shows two rounds later, when the engine
is too empty for the next corner. If a log puzzles you, read it backwards from the place
where the damage appears.

## Choices

| Choice | Here | Choose differently when |
| --- | --- | --- |
| rare positions | found by random races and a condition | chance finds them too seldom: build the moves by hand |
| kit in the tests | quick checks by default, the others with `-m slow` | the whole kit takes seconds: always run everything |
| golden races | bots and random moves in one race | random moves never get to the end: use bots only |

## Check it

Before a long training, all of this should pass:

```bash
python -m pytest -m "slow or not slow"
bgrl-test --run-config runs/baseline.json --games 2
```

## In your game

- Run the kit from the day on which a race, or whatever you play, gets to its end.
- Look for a quantity that never changes. One line of code then watches every rule that
  touches it.
- Write down which moments are rare, and make sure that the checks get there.
- Record golden games before the first big cleanup.
- Play your game, and read its log.

## Next

[4. Training](04_training.md): let the network drive.
