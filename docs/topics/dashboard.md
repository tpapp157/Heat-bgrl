# Dashboard

[Map](../README.md) · Used in: [4. Training](../walkthrough/04_training.md), [5. Evaluation](../walkthrough/05_evaluation.md)

**Read this when** you want to see *how* a network drives, not only how often it wins.
**Skip it when** you are still testing the rules.

## The problem

The rating goes up. Good, but why? Perhaps the network has learned to spend its Heat in the
last corners. Perhaps it only stopped spinning out. If the rating then stands still, the
rating cannot tell you what is missing.

A person who watched a few races would know. They would say "it never boosts" or "it throws
away its low cards right before a corner". Nobody can watch 2,200 races per cycle, so the
game has to count what such a person would notice.

## How it works here

```bash
bgrl-dash serve --game heat
```

This opens the dashboard for all runs of the game. bgrl draws losses and ratings by itself.
What belongs to Heat comes from three files:

1. [diagnostics.py](../../heat/diagnostics.py) turns each finished race into numbers, and takes
   the average over all races of a cycle.
2. [retrace.py](../../heat/retrace.py) finds the numbers that the end of a race no longer
   shows.
3. [dash.py](../../heat/dash.py) gives them names and puts them into charts.

### What is counted

Every number answers a question that you would ask about a driver:

| Question | Numbers |
| --- | --- |
| Is it fast? | `rounds`, `speed`, `gear_1` to `gear_4` |
| Does it use its engine? | `heat_paid`, `heat_cooled`, `engine_winner`, `engine_others` |
| What for? | `heat_corner`, `heat_boost`, `heat_shift` |
| Is it reckless? | `spin_outs`, `corner_over`, `engine_empty` |
| Is it timid? | `low_gear_idle`: slow turns that cooled nothing |
| Does it use the others? | `slip_rate`, `slip_spaces` |
| Does it prepare? | `discard_road`, `discard_lean` |
| Is something broken? | `truncated`, `winner_last_turn_spun`: both must stay 0 |

Each chart has a text behind its question mark that says what good and bad look like. For the
rounds per race, it has numbers to compare with: with 4 cars on the four base boards, random
driving takes 41.7 rounds, steady 22.2 and the pacer 19.3.

### Playing a race again

When a race is over, you can still see that a car paid 13 Heat, but not what for. The engine
could count that, too. But then it would carry code for statistics through every race,
and every new question would mean a change to the engine.

A race is stored as its seed and its moves, though, and that is enough to
[repeat it exactly](../walkthrough/01_engine.md#a-deck-without-an-order). So `retrace` drives it
once more, with the engine writing down everything that happens, and counts from there. That
takes a few milliseconds per race. It also works for old runs: a question that you think of
today can be asked of races from last week.

### Does it discard with a purpose?

This was the hardest question. Before a straight you want to be rid of low cards, before a tight
corner of high ones. A network that throws away many cards may be doing that, or it may simply
like to throw away cards. How do you tell?

`discard_road` compares two guesses. First, guess whether a card will be thrown away when you
know only the card. Then guess again when you also know how far the next corner is and how tight.
If the road makes the guess better, the discards depend on the road. The number is the share of
the uncertainty that the road removes. It is 0 for random discards, and also 0 for a fixed
habit such as "always throw the 1s", because then the road tells you nothing new.

It cannot tell sensible from upside down, though. `discard_lean` can. It is above 0 if the car
throws higher cards before a slow corner than on open road.

Even so, such a number describes a driver and does not grade one. In our trial runs,
`discard_road` stayed close to 0, and we took the discards for a weakness. Then we let the pacer
make the discards for the network's car, and the car won less often than before. The network
had reasons that our number does not see. So use these charts to find a question, and a
[match](../walkthrough/05_evaluation.md) to answer it.

### A chart

```python
    _panel("engine", "Heat left in the Engine at the finish", ["engine_*"],
           text="Heat left at the finish was never used. The pacer's winners keep 0.1."),
```

And this is one from [the baseline run](../results.md):

![Three curves over the training steps: spaces lost to full spaces, gained by slipstream, and lost by spin-outs](../images/dashboard.png)

The network stops spinning out within a few cycles. The slipstream takes longer. It jumps
at 20,000 steps, when the races become twice as long, and grows again when there are more cars to
follow.

A chart has a name, a title, the numbers it shows and its text. `split_by="num_players"` draws
one line for each number of cars. Use it where they differ by nature: two cars meet less
traffic than six.

### The same positions every time

The dashboard can also show what each network of a run would do in fixed positions.
`gallery_states` in [fixtures.py](../../heat/fixtures.py) picks them from races between pacers:
the start, a hand full of Heat, a slow corner ahead, a slipstream on offer, the last spaces. You
can then watch the plan in front of the corner change from one cycle to the next.

## Options

| To add | Edit |
| --- | --- |
| a number that the final state still shows | `diag_game` in [diagnostics.py](../../heat/diagnostics.py) |
| a number about something on the way | `retrace` in [retrace.py](../../heat/retrace.py) |
| its name | `LABELS` in [dash.py](../../heat/dash.py) |
| a chart | `PANELS` in the same file |
| a column in the report of each cycle | `CYCLE_REPORT_COLUMNS` in [diagnostics.py](../../heat/diagnostics.py) |

## Check it

```bash
bgrl-dash panels --check --game heat
python -m pytest tests/test_diagnostics.py tests/test_retrace.py tests/test_dash.py
```

The first command finds charts whose numbers do not exist. `test_a_habit_is_not_intention` and
`test_random_and_sensible_discards` try the discard numbers on drivers whose purpose is known,
which is the only way to trust such a number.

## Pitfalls

- **0 instead of nothing.** In a race without a slipstream on offer, the share of slipstreams
  taken is not 0. It does not exist. Return `None`, and the average leaves the race out.
- **Averages over different tables.** If the run begins to race with more cars, almost every
  average moves. Look at the split by number of cars before you look for a reason.
- **Numbers that measure activity.** Ask of each one whether a random driver could score
  well. "Cards thrown per race" is such a number.

## Reference

bgrl: [Dashboard declarations](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/dashboard_declarations.md)
and [Dashboard guide](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/11_dashboard.md).
