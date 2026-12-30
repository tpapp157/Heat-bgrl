# Options as rows

[Map](../README.md) · Used in: [2. The encoder](../walkthrough/02_encoder.md#every-option-says-what-it-leads-to)

**Read this when** the moves of your game are different in every position, or there are too
many possible ones to give each its own output.
**Skip it when** your game has a small, fixed set of moves.

## The problem

How many moves are there in Heat? For one hand, typically about 30 plans. Over all hands there
are about 250 different plans, and then come some 600 different discards. A
network with an output for each of them would have to learn each one separately. It would meet
"3rd gear with a 1, a 3 and a Stress card" once in a while, and what it learned there would
tell it nothing about the same plan with a 2 instead of the 1.

Yet the two plans are nearly the same: one space more, and perhaps one Heat. A driver does not
think of them as two of 250 moves, but as "about this fast, about this expensive".

## How it works here

Each option becomes a row of 62 numbers that describe what it leads to, and the network gives
every row a score. The [encoder page](../walkthrough/02_encoder.md) shows how that fits into
the network. This page is about what goes into a row and how it is worked out.

### One row in full

Before the last corner of [the example race](../the_game.md#a-corner-that-decides-a-race),
with a limit of 2, P0 could gamble on two Stress cards in 2nd gear. These are the numbers of
that row which are not 0, before they are scaled:

| Columns | Value | In words |
| --- | --- | --- |
| `kind.plan`, `gear.2` | 1, 1 | a plan, in 2nd gear |
| `used.Stress` | 2 | what it plays |
| `kept.3`, `kept.0`, `kept.5`, `kept.Stress` | 2, 1, 1, 1 | what stays in the hand |
| `speed.low`, `speed.mean`, `speed.high` | 2, 4.8, 8 | how fast it could turn out |
| `moved.low`, `moved.mean`, `moved.high` | 2, 4.8, 8 | how far the car would get |
| `corner1.chance`, `corner1.over` | 1, 2.8 | it crosses the corner for sure, on average 2.8 too fast |
| `due.mean`, `due.high` | 2.8, 6 | the bill in Heat, on average and at worst |
| `due_left` | 2.2 | Heat left in the engine after that, on average |
| `spin` | 0.067 | the chance to spin out |
| `kept_range.low1` to `high4` | 0 to 5, 1 to 9, 4 to 12, 7 to 15 | the slowest and fastest next round, for each gear |

The worst case is 6 Heat, P0 has 5, and so there is a chance to spin out. The last line is
what a driver would call "keeping a slow card for the corner".

### The odds are counted, not tried

A Stress card turns over cards from the deck until a speed card comes up. P0 has three 1s,
three 2s, one 3 and three 4s left there. For two Stress cards the question is: of all pairs of
these ten cards, how many add up to 2, to 3, and so on up to 8?

[odds.py](../../heat/odds.py) goes through the card values one after the other and counts how
many sets of each size have each sum:

```python
        for a in range(min(n, k) + 1):
            shift = a * v
            new[a:, shift:] += comb(n, a) * ways[:k + 1 - a, :size - shift]
```

There are 45 pairs. Three of them are two 4s, for a speed of 8, and 3 / 45 is the 0.067 in the
table. If the deck runs out, the discard pile is shuffled and the count goes on there, as in
the game.

Trying random flips would be simpler to write. But it needs hundreds of tries for an estimate
that still shakes, and a network that sees the same position twice should get the same
numbers. Counting takes microseconds, and results are kept for the next hand that has the same
cards.

### Which options deserve a row

Rows are for *different* choices. Two 3s are the same card twice, so a plan with one of them
appears once. The options come from [plays.py](../../heat/plays.py), which is also where the
engine takes its legal moves, in the same order. This makes the answer easy to use: row 5 is
move 5.

Different does not mean important. Many plans differ by one point of speed on an empty
straight, and the network may spread its probability over all of them. That can look
undecided when it is only indifferent. When you read what a network prefers, add up the plans
that lead to nearly the same thing.

### Where the description stops

A row says what follows from the rules, never whether it is good. It would be easy to add a
column with the score that [the pacer](bots.md) gives a plan. The network would learn faster at
first, and it would learn the pacer's opinion.

And a row must not promise what nobody knows. When you plan, the others have not moved. The
plan's numbers therefore describe the drive on an empty road, and only `slip_chance`
looks at where the cars stand now. After the plans are shown, the rows of a boost or a
slipstream use the real road.

## Options

| To change | Edit | Remember |
| --- | --- | --- |
| a column | `_LAYOUT` in [features.py](../../heat/features.py) and the function that fills it | the shape of the input changes, so older networks no longer fit |
| the scale of a column | the last entry of its line in `_LAYOUT` | most values should lie between -1 and 1 |
| the options themselves | [plays.py](../../heat/plays.py) | this changes the rules as well |

## Check it

```bash
python -m pytest tests/test_features.py tests/test_odds.py tests/test_plays.py
```

The best test needs no example by hand. `test_rows_of_a_turn_equal_the_engine` lets the engine
play every option and compares what happened with what the row had said.
`test_against_simulated_flips` compares the odds with random flips.
`test_rows_are_distinct_and_use_nothing_hidden` makes sure that no two options look the same.

## Pitfalls

- **Two options with equal rows.** The network cannot tell them apart and gives them the same
  score. Either they are the same choice, or a column is missing.
- **Rows and moves in a different order.** Everything runs, and every move is the wrong one.
  Take both from one function.
- **A description that peeks.** Working out a result with the real deck order or a rival's
  plan would be exact, and cheating.
- **A second set of rules.** Whatever computes the rows repeats a part of the engine. Without
  a test that compares the two, they drift apart.

## Reference

bgrl: [Encoder schema](https://github.com/tpapp157/boardgame-rl/blob/main/docs/reference/encoder_schema.md)
and [Multi-part moves](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/multi_part_moves.md).
