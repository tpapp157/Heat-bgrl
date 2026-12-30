# Simultaneous choices

[Map](../README.md) · Used in: [1. The engine](../walkthrough/01_engine.md#secret-plans-one-after-the-other)

**Read this when** in your game several players choose at the same moment, without seeing what
the others do.
**Skip it when** players always act one after the other.

## The problem

You are right behind another car, and both of you are about to plan. If it brakes for the
corner, you can use its slipstream. If it does not, you end up alone in the wind. You have to
decide before you know, and so does the other driver.

A program cannot ask two players at once. It asks one and then the other, and there lies the
danger. If the second player gets any hint of what the first one chose, the game is a
different one: the last seat reacts while all the others guess. Nothing crashes. The last
seat just wins a little too often, and the network learns to wait for hints that no real
opponent will give it.

## How it works here

### Ask in turn, tell nobody

The engine asks seat after seat and keeps the answers in `pending`. Nothing else changes. The
gear is still the old one, and the cards are still counted as part of the hand. Only when the
last plan is in, all gears are shifted at once.

What the others may know is that you have planned. The encoder says so in a single number per
car, `has_planned`, and that is all. The planner itself does see its own plan, as cards that
are as good as played.

### The leaks that are easy to miss

The plan itself is easy to hide. Its traces are harder:

- **Heat.** Shifting by two gears costs one. If the engine paid when the plan was made, the
  others would see the Heat move and know that a jump is coming. So it is paid when the gears
  are shown.
- **The hand.** If the cards left the hand early, its size would give the gear away.
- **The list of options.** A rival's legal plans describe its hand. The encoder shows options
  only to the seat that decides.
- **The log.** It must say `P0 has planned` to the others, not which gear.
- **Saved moves.** A replay or a page in the browser that lists all moves so far would show a
  plan before its time. `move_visibility` marks plans as `reveal_later`, and `reveal_ply`
  says when it is time.

In the usual rules, all gears are shown together after planning, while the cards stay secret
until each car moves. There is a stricter way to play, `"gear_reveal": "move"`, in which each
gear is shown only when its car moves. Then the Heat for the shift must stay secret for
longer, too. `public_engine` adds it back for as long as nobody may know:

```python
        unseen = self.shift_heat[seat] if self._shift_hidden(seat) else 0
        return self.cards[seat].engine + unseen
```

### People do not wait their turn

At a table, everyone plans at once, and nobody wants to sit in front of a screen until three
others are done. One line in [game.py](../../heat/game.py) is enough for bgrl to offer that:

```python
    simultaneous_phases=("plan",),
```

The browser then asks `legal_for` what each seat could choose and accepts the plans in any
order. There is a trap here. A seat with a single legal plan has nothing to choose, and
[the engine plays it](../walkthrough/01_engine.md#no-question-with-one-answer) without asking.
If `legal_for` offered that plan, the browser would wait for an answer to a question that the
engine never puts:

```python
    moves = plays.options(state, seat)
    return moves if len(moves) > 1 else []
```

### What it means for learning

When plans are secret, there is often no best one. If you always brake at the same corner,
the others will count on your slipstream. A good driver is sometimes unpredictable, so
the network's answer is a set of probabilities and not a single plan, and training must not
push it to certainty too soon. The
[pull toward its own past](../walkthrough/04_training.md#how-the-network-learns) helps with
that. It keeps the drivers from chasing each other's latest habit.

## Options

| Option | Values | Effect |
| --- | --- | --- |
| `gear_reveal` in the spec | `plan` (default), `move` | when the others see your new gear |
| `simultaneous_phases` in the game module | names of phases | turns on bgrl's check for leaks, and lets a session collect the choices in any order |

## Check it

bgrl's check T10 changes a choice that is already made and compares what the others are
shown. Our own tests go into the details:

```bash
bgrl-test --game heat.game:GAME --only T10 --games 2
python -m pytest tests/test_hidden.py tests/test_interactive.py
```

`test_a_plan_does_not_show` compares everything public before and after a plan.
`test_gear_reveal_move_shows_nothing_before_the_turn` does the same for the stricter way
to play, and `test_a_hidden_shift_is_not_drawn` looks at the picture.

## Pitfalls

- **Paying early.** Any cost that is paid when a choice is made, and not when it is shown,
  gives the choice away.
- **A seat that wins more than its share.** Among equal drivers all seats should win equally
  often. If the last one to be asked wins more, look for a leak. The
  [seat table](../walkthrough/05_evaluation.md#drivers-that-never-change) of a match shows it.
- **Waiting for a forced choice.** See above.

## Reference

bgrl: [Simultaneous choices](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/rules_modeling.md#simultaneous-choices)
and [Hidden information](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/hidden_information.md).
