# 1. The engine

[Map](../README.md) · bgrl guide: [1. Game engine](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/01_game_engine.md) · Before: [The game](../the_game.md) · Next: [2. The encoder](02_encoder.md)

After this page you know how a race becomes a program (the **engine**) that bgrl can
play, and where to look when you want to change a rule.

**At a glance**

- A round is cut into decisions where something new becomes known, and nowhere else.
- A car's turn is a list of steps. Most steps run by themselves; a few stop and ask.
- Everyone plans in secret, so the engine keeps each plan to itself until the car moves.
- The deck has no order. A card is drawn when the rules need one.
- Cards and tracks are data. The rules read their properties.

## The problem

A driver commits to a gear and up to four cards while the others do the same in secret.
Then the plan meets the road. A Stress card turns out to be a 4, the car ends up right
behind another one, and suddenly there is a slipstream to take or leave, with a corner
in the way. After all that comes the quiet question of which cards to throw away.

The engine has to ask these questions one at a time, each at the moment when the driver
knows what there is to know. If it asks too early, it takes away a choice that the game
gives you. If it asks too often, races get longer, and the network has more small steps to
learn before it can connect a fast corner with the bad hand that follows.

## How it is built

### Cut a round where something is revealed

There are four kinds of decision. bgrl calls them **phases**:

| Phase | The question | Moves |
| --- | --- | --- |
| `plan` | which gear, and which cards? | `("plan", 2, 2, 2)`: 2nd gear and two cards of type 2, which are 3s |
| `react` | boost, take the adrenaline push, or go on? | `("react", "boost")`, `("react", "plus1")`, `("react", "done")` |
| `slip` | use the slipstream? | `("slip", 0)`, `("slip", 1)` |
| `discard` | which cards go? | `("discard",)`, `("discard", 4)` |

A plan is one move, even though it names a gear and several cards. You learn nothing new
between choosing the gear and choosing the last card, so there is no reason to stop in
between. A boost is different: it flips a card, and what comes up may change what you
want next. So `react` is asked again after every answer except "done".

The price of whole plans is a long list. In 32 races between four copies of
[the pacer bot](../topics/bots.md) on the four base boards, a plan had 31 options in the
middle and 98 at most. A discard had 6 in the middle, and the other questions had two or
three. In return a race is short: a car decides a little more than three times a round,
and about 60 times in all.

This is round 8 of [the example race](../the_game.md#a-corner-that-decides-a-race), the one
that decides it:

| Who | Phase | Options | Choice |
| --- | --- | --- | --- |
| P0 | `plan` | 34 | `("plan", 2, 2, 2)` |
| P1 | `plan` | 19 | `("plan", 2, 1, 4)` |
| P2 | `plan` | 8 | `("plan", 2, 0, 6)` |
| P0 | `react` | 2 | `("react", "done")` |
| P0 | `discard` | 4 | `("discard", 4)` |
| P1 | `react` | 2 | `("react", "done")` |
| P1 | `discard` | 2 | `("discard",)` |
| P2 | `react` | 3 | `("react", "plus1")` |
| P2 | `react` | 2 | `("react", "done")` |
| P2 | `discard` | 4 | `("discard",)` |

Nobody was asked about a slipstream, because no car ended its move near another. P2 was
asked twice in `react`, because it was last and used its adrenaline first.

### A turn is a list of steps

Between the questions a lot happens on its own. All of it stands in one line of
[engine.py](../../heat/engine.py):

```python
STEPS = ("reveal", "cool", "react", "slip", "corner", "discard", "replenish")
```

Each step is a method, such as `_step_corner`. It does its work and returns `True` if the
player has to choose now. This loop runs the turn:

```python
            while self.steps:
                name = self.steps.pop(0)
                if getattr(self, "_step_" + name)():
                    self.phase = name
                    return
```

When the answer arrives, the engine carries it out and the loop goes on with the steps
that are left. A step can also change that list, which keeps special cases small. This is
how `react` comes back after a boost:

```python
        if move != ("react", "done"):
            self.steps.insert(0, "react")
        self._run()
```

And if a hand holds so much Heat that no gear can be filled, the car stays where it is
and `replenish` is the only step left.

A step that has nothing to ask returns `False`. No slipstream in reach, no card that may be
thrown away, a tunnel that forbids it: the turn just goes on.

### No question with one answer

Sometimes a question is due but has a single answer, such as a hand with only one legal
plan. `apply` ends with bgrl's `settle`, which plays such moves at once:

```python
        self._apply_raw(move)
        settle(self, apply=self._apply_raw)
```

That is rare in Heat: 7 moves in the 32 races above. It still matters, because the
network never has to look at a position where there is nothing to decide.

One choice is taken away on purpose. The rules let you decide how much Heat to cool, but
Heat in your hand does nothing, while Heat in the engine can pay for something. So the
`cool` step always cools as much as it can, and nobody is asked.

### Secret plans, one after the other

Everyone plans at once, but a program asks one player at a time. The engine asks each seat
in turn and puts the answer into `pending`. Only when the last plan is in does it shift all
gears and start the first car's turn:

```python
        self.pending[self.current_player] = move
        seat = self._next_planner()
        if seat is not None:
            self.current_player = seat
            return
```

This is fair only if the second seat cannot tell what the first one chose. So a plan's
cards stay in the hand until the car moves, and while the others are still planning they
see only that the seat is ready. [game.py](../../heat/game.py) names `plan` in
`simultaneous_phases`, so bgrl's checks look for leaks there, and its browser lets
everybody plan at the same time. [Simultaneous choices](../topics/simultaneous_choices.md) has
the leaks that are easy to miss.

### One list of options

What may a driver do now? [plays.py](../../heat/plays.py) answers that for every phase, and
everyone asks there: the engine checks moves against the list, the encoder describes its
entries, the bots choose from it.

The list holds *different* plans only. With three 1s in your hand there are three ways to
pick up one of them, but they are the same plan. Listing them all would make that plan look
three times as important as others and split the network's probability between copies.

### A deck without an order

A shuffled deck has an order that nobody knows. You can store it, but then the state holds
a secret that every copy, every check and every bot that looks ahead must be careful with.
The engine stores only how many cards of each type are left, and picks one when a card is
drawn or flipped ([decks.py](../../heat/decks.py)):

```python
        i = int(rng.integers(total))
        for card, n in enumerate(self.deck):
            if i < n:
                self.deck[card] -= 1
                return card
            i -= n
```

For the players nothing changes: a random card from an unordered pile is as random as the
top card of a shuffled one. Hands and piles are counts as well.

Each seat draws from its own stream of random numbers. If P0 flips one card more, P1's next
draw stays the same, so you can change one decision in a race and see what it alone does. A
seed and the list of moves are enough to repeat a whole race. That is how bgrl stores one,
see
[Randomness and replay](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/randomness_and_replay.md).

### Cards are rows, tracks are numbers

[cards.py](../../heat/cards.py) describes a card by what it does:

```python
    CardType("5", (5,), copies=1),
    CardType("Stress", symbols={"flip": 1}, discardable=False),
    CardType("Heat", playable=False, discardable=False, copies=1),
```

The rules ask whether a card is playable, not whether it is Heat. A test invents a new card
and plays it without touching the engine: `test_a_new_card_needs_no_change_to_the_engine`.

A track is a loop with a length, a number of laps and a list of corners. Cars do not store
a space and a lap but one number, `x`: the spaces driven since the start line. Laps then
need no code of their own. The car with the highest `x` leads, a car has finished when `x`
reaches laps times length, and the corners you crossed are those between the old `x` and
the new one. Only when two cars might meet does the engine ask [tracks.py](../../heat/tracks.py) for the space on the loop.

Where a car lands, who gives a slipstream and where a spin-out ends are short functions on
such numbers in [movement.py](../../heat/movement.py). They know nothing of cards or turns,
which makes them easy to test.

### Which race is driven

A **spec** is a small dictionary that says which race it is. What you leave out gets these
values from [specs.py](../../heat/specs.py):

```python
DEFAULTS = {
    "num_players": MAX_SEATS,
    "track": "usa",
    "laps": None,              # None: as printed
    "features": "none",
    "gear_reveal": "plan",
    "grid": "random",
}
```

- `track` names a board or describes a road of your own.
- `features` adds water, tunnels and gravel, or leaves them out.
- `gear_reveal` says whether all gears are shown right after planning, or each one when its
  car moves.
- `grid` is the starting order.

The spec and the seed fix everything about a race but the moves. A bad spec is refused
before the race starts, with a message that says what is wrong.

### The result

The goal is to win. Coming second rather than last matters a little too, and gives the
network something to learn from a race it has lost. So a finished race reports two numbers
for every seat:

```python
        return {"win": (place == 1).astype(np.float64),
                "place": (self.num_players + 1) / 2 - place}
```

`win` is 1 for the winner and 0 for the rest. `place` says how far above the middle of the
field a car ended: with three cars that is 1, 0 and -1. bgrl calls each of them a
**stream**.

Nothing in the rules makes a car arrive, and a network that has just started to learn may
crawl. A race therefore ends after a number of rounds that depends on its length, at least
60:

```python
    return max(60, round(60 * Track.from_spec(spec).F / 100))
```

The two laps of the USA board allow 83 rounds. The pacers above needed 16 to 24 on the base
boards.

## Words in the code

| Word | Meaning |
| --- | --- |
| seat | a player's place at the table, P0 to P5 |
| car | the car of that seat, with the same number |
| space, spot | a place on the loop; 0 is the spot on the Race Line, 1 the one beside it |
| progress, `x` | spaces driven since the start line, laps included; below 0 on the grid |
| line | a Corner Line, given by the space right behind it |
| plan | a gear and the cards for it |
| flip | turning over cards for a Stress card or a boost |
| pool | all cards of a seat that others cannot tell apart: hand, deck and hidden discards |
| cluttered | too much Heat in the hand to fill a gear |
| round | one plan and one turn of every car |
| turn | what one car does in a round; bgrl's `turn` counts rounds here |
| decision, move | one single choice, such as a plan or "no boost" |

## Choices

| Choice | Here | Choose differently when |
| --- | --- | --- |
| size of a decision | a whole plan | the list would run into thousands: choose card by card |
| cooling | automatic | keeping the Heat could ever be better |
| the deck | counts, drawn when needed | players may look at the top cards or put cards back in order |
| simultaneous plans | asked one by one, kept in `pending` | choices are open: then the order of asking is part of the game |
| result | win, and place on the side | only winning counts: one stream is enough |

## Check it

These tests need no network and take a few seconds:

```bash
python -m pytest tests/test_engine.py tests/test_plays.py tests/test_movement.py tests/test_decks.py tests/test_finish.py
```

There is one file for each part of the rules. `test_replay_gives_the_same_race` in
`tests/test_golden.py` drives whole recorded races again, so a change that was meant to be
harmless cannot change a rule unnoticed.

## In your game

- Write down what a player learns, and when. Cut the turn there.
- Count the options of your largest decision before you split it. A hundred is fine.
- Make the turn a list of steps if your rules come as numbered steps. A special rule can
  then add or remove one.
- Keep one function that lists the legal moves, and let everything else ask it.
- Do not store what nobody knows yet. Draw it when the rules reveal it.

## Next

[2. The encoder](02_encoder.md): how the network sees all this.
