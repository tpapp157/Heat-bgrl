# 2. The encoder

[Map](../README.md) · bgrl guide: [2. Encoder](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/02_encoder.md) and [3. Model](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/03_model.md) · Previous: [1. The engine](01_engine.md) · Next: [3. Check and play](03_check_and_play.md)

After this page you know what the network gets for each decision, how its answer becomes a
move, and how one network can drive on every track against one to five others.

**At a glance**

- The road is shown from the car: 4 spaces back, 27 ahead, and the next corners as a list.
- Cards are counts, one row per type.
- Every option is a row that says what would come of it, with exact odds.
- One output scores those rows, whatever the question is.
- Each player sees its own cards, and of the others only what everyone can see.

## The problem

Two cars are level before a corner with a limit of 2, and you hold a 0, a 3, another 3, a
5 and three Stress cards. What do you look at? How far the corner is and what comes after
it. How much Heat you have left. What the other car could do. And then, for each plan that
comes to mind: how fast would that be, what would it cost, and what could I still play
next round?

The network has to answer from the numbers of this one position, because it remembers
nothing. Two things make that harder than in many games. The road is different on every
track, and the list of possible plans is different with every hand.

## How it is built

[encoder.py](../../heat/encoder.py) turns a position into eight arrays:

| Array | Shape | Contents |
| --- | --- | --- |
| `global` | 40 | phase, my gear and engine, this turn, the race |
| `cards_x` | card types x 16 | where my cards of each type are |
| `cars_x` | cars x 58 | one row per car, mine first |
| `sectors_x` | 9 x 10 | the next corners and the road before them |
| `window_x` | 1 x 32 x 14 | the road around me, space by space |
| `window_cars` | 1 x 32 x 2 | which car stands where |
| `cand_x` | options x 62 | what each option would lead to |
| `cand_cells` | options x 3 x 2 | where on the road it would end |

The number of cars and options is left open. bgrl calls that a **named axis**: a race of
two and a race of six use the same network, and so do 8 options and 98.

### The road from the driver's seat

A network that sees the whole board from above can learn that braking at space 53 of the
USA track is a good idea. On the next track that is worth nothing. So the road is written
as you would see it from the car: not "a corner at space 57" but "a corner one space ahead,
limit 2".

It comes at two distances. The **window** shows each space from 4 behind the car to 27
ahead, with corners, hazards, the finish and the places that are taken. That covers every
place the car can reach in one turn. The **sectors** look further, with one row for each of
the next nine corners: how far it is, its limit, and how long the road before it is. You
plan the next move with the first and your Heat with the second.

`test_the_same_road_at_two_places_of_a_loop` checks the idea: where the road ahead is the
same, these arrays are the same, wherever on the board it is.

### Cards as counts

Two 3s are interchangeable, so there is no row for each card in your hand. There is a row
for each *type*, with the number of copies in the hand, the deck, the discard pile and on
the table. This is the difference between a hand of seven Heat and one of seven good
cards, and it also holds what you can still draw.

### The other cars

`cars_x` has a row for each car, in the order of seats that starts with the player itself.
"Me" is always row 0, so one network can sit in every seat. bgrl explains this in
[Many players, one schema](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/players_seats_roles.md#many-players-one-schema).

A row holds what a careful opponent could have noted down: position, gear, engine, the
speed and gear of the last two turns, and the cards that were shown last. It also has the
`pool`: how many cards of each type the car has in its hand, its deck and its hidden
discards together. You cannot see an opponent's hand, but you can count, and this is the
counting done for you.

### What must not get in

All of this comes from one function, `public_record` in
[hidden.py](../../heat/hidden.py). It gives the size of a hand and never the cards in it.
A plan that is already made shows only as a mark that the car has planned.

The list of options could leak too, since a rival's legal plans describe its hand. A seat
that has nothing to decide therefore has no rows in `cand_x`.
`test_nothing_hidden_nothing_written_and_relative_seats` draws the hidden cards again and
checks that the numbers stay the same. [Hidden cards](../topics/hidden_cards.md) shows how
that works.

### Every option says what it leads to

Now the plans. The network could get the bare move, "2nd gear, two 3s", and work out the
rest. It would have to learn to add up cards, compare the sum with a limit and know the
odds of a Stress card, all before its first good decision. But these are plain rules, and
the engine knows them. So [features.py](../../heat/features.py) computes them for each
option.

This is what P0 gets before the last corner of
[the example race](../the_game.md#a-corner-that-decides-a-race), for four of its 34 plans.
It has five Heat:

| Plan | Speed | Average price in Heat | Chance to spin out |
| --- | --- | --- | --- |
| 1st gear: 3 | 3 | 1.0 | 0% |
| 2nd gear: 3, 3 | 6 | 4.0 | 0% |
| 2nd gear: Stress, Stress | 2 to 8 | 2.8 | 7% |
| 2nd gear: 3, 5 | 8 | 6.0 | 100% |

P0 took the second. Whether that beats the gamble in the third row is what the network has
to learn. What the gamble costs, it is told.

The other columns say which cards would be played and which kept, and how slow and how fast
each gear could be next round with the kept cards. That last part links this
plan to the next one: throwing a 1 away on a straight costs nothing now, but the
row shows that you can no longer crawl.

The odds are exact. A Stress card turns over cards until a speed card comes up, and
the player knows what is left in the deck. [odds.py](../../heat/odds.py) counts all the
ways the flips can add up instead of trying them at random.

There are limits to what a row can say. When you plan, nobody knows where the others will
be. A plan's row therefore describes the drive alone on an empty road. Only one column,
`slip_chance`, looks at the cars as they stand now. After the cards are shown, the rows of
`react` and `slip` use the real road, with every car on it.

[Options as rows](../topics/options_as_rows.md) goes through one row in full.

No column says "good plan". That would be our opinion, and the network could at best learn
to repeat it.

### One output for every question

A plan, a boost, a slipstream and a discard are different questions, but each is a choice
from a list of rows. So the network has a single output, called a **pointer head**: it
gives every row of `cand` a score.

```python
ACTIONS = ActionSchema(heads=(HeadSpec("choose", "pointer", ("cand",), source="cand"),),
                       max_seats=MAX_SEATS)      # the value per seat needs the number
```

bgrl turns the scores into probabilities. A move is the number of its row, and since both
the rows and the legal moves come from [plays.py](../../heat/plays.py) in the same order,
there is nothing to translate:

```python
            return 0, plays.options(state, int(player)).index(tuple(move))
```

A fixed output for each possible plan would need a place for every set of cards, most of
them illegal in any one hand. It would also learn each on its own. Here, what the network
finds out about "costs 3 Heat" helps with every plan that costs 3 Heat.

### Options point at the road

An option also says where it ends. `cand_cells` names three spaces of the window: the one
where the car would stop and the two after it, which is as far as a slipstream reaches. The
network adds what it knows about these spaces to the option's row. In the same way
`window_cars` connects a space with the car that stands there. Without such links it
would have to find out by comparing numbers which part of the road an option is about.

### Numbers of a similar size

Every column is divided by something close to its largest usual value, so that most numbers
lie between -1 and 1. Heat in the engine is divided by 8, a car's speed by 20. Each column
has a name, and a tool prints a whole position with them:

```bash
python tools/describe_encoding.py usa 4 7 30
```

That is a race of 4 cars on the USA board with seed 7, after 30 random decisions. When
something looks wrong in training, this is the first place to look.

### The network

The game uses bgrl's reference network with these settings from
[game.py](../../heat/game.py):

```python
DEFAULTS = {
    "model.dim": 128,
    "model.blocks": 3,
    "model.grid_kernel": {"window": [1, 3]},        # the road is one space wide
    "model.value_family": {"win": "seat_vector"},   # one win value per seat, summing to 1
}
```

The first two are bgrl's default size, which comes to 7.2 million parameters here. The
third describes the road: a space looks at the space before and after it, and there is
nothing to its sides.

The last one is about having several opponents. Besides choosing a move, the network
estimates how the race will end. With two players, your chance to win says everything. With
six it does not say *who* wins if you do not. `seat_vector` gives one chance for each
car, and together they make 1.

## Choices

| Choice | Here | Choose differently when |
| --- | --- | --- |
| the road | seen from the car | the board is always the same: show it whole |
| options | rows with their outcomes | you have a fixed set of moves: one output for each |
| odds | computed | they cannot be worked out, or take too long |
| cards | counts per type | every card is unique: one row per card |
| opponents' cards | counted for the network | counting is not possible in your game |

## Check it

```bash
python -m pytest tests/test_encoder.py tests/test_features.py tests/test_odds.py
```

The tests compare every array with positions worked out by hand. They also play the options
and check that the engine arrives at what the rows said: `test_rows_of_a_turn_equal_the_engine`.
The odds are compared with simulated flips.

## In your game

- Ask what a position looks like to the player, not on the table. What stays the same when
  the board changes is worth learning.
- If the moves change with every position, describe them and let the network point at one.
- Compute what follows from the rules. Leave out what is a matter of judgment.
- Test your descriptions against the engine. A wrong number here raises no error; the
  network just plays worse.

## Next

[3. Check and play](03_check_and_play.md): is all of this correct?
