# 6. The board and the UI

[Map](../README.md) · bgrl guide: [12. Rendering and UI](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/12_rendering_and_ui.md), [13. Play and inspect](https://github.com/tpapp157/boardgame-rl/blob/main/docs/guide/13_play_and_inspect.md) · Previous: [5. Evaluation](05_evaluation.md)

After this page you know how a race becomes something you can look at and click on, and how
to watch a network drive.

**At a glance**

- Words come first. They are enough to drive in the terminal, to read a log and to test.
- There is one drawing for every track: an oval.
- Whatever can be clicked or marked has a name. The browser, the replays and the analysis of
  a network all use the same names.
- Every text and every picture is made for one viewer, and shows no other hand.

## The problem

You have a network that wins, and you want to know how. A list of moves such as
`("plan", 3, 1, 4, 6)` does not tell you. You want to see the car, the corner in front of
it, the cards in its hand, and what else it could have done.

bgrl brings the browser, the replays and the tools that look into a network. It cannot know
what a corner looks like. The game has to say three things: how to put a race into words, how
to draw it, and what to click for each move. In Heat, the last one takes some thought.
One move holds a gear and up to four cards, and there may be close to a hundred of them.

## How it is built

### Words

These functions in [interactive.py](../../heat/interactive.py) turn a race into text:

| Function | Example |
| --- | --- |
| `describe_move` | `2nd gear: 3, 3 (Speed 6, corners 4 Heat)` |
| `notation` | `g2 3 3`, the short form that you type |
| `prompt` | `Discard which cards? (d 1 1, or d for none)` |
| `text_view` | the whole race as text, with the road line by line |
| `trace_to_events` | the lines of [the log](03_check_and_play.md#read-a-log) |

This is all you need to type a move:

| You type | It means |
| --- | --- |
| `g3 4 4 S` | 3rd gear with two 4s and a Stress card, in any order |
| `b`, `+1`, `done` | boost, take the adrenaline push, go on |
| `slip`, `stay` | use the slipstream or not |
| `d 1 1`, `d` | throw away two 1s, or nothing |

### Every track is an oval

The real boards wind through the landscape. Ours do not:

![A race on the USA track: the oval on the left, the cars and P0's cards on the right](../images/frame.png)

Nothing in the rules depends on whether a bend goes left or right. What counts is the number
of spaces to the next corner, and that is easier to see when all roads run the same way. An
oval also works for a track that was made up a moment ago and has no picture at all.

`render_static` in [render.py](../../heat/render.py) draws what never changes during a race,
and `render` everything else. The size is always the same, so that the pictures of a replay
fit on top of each other.

### Names for everything

Before the drawing puts a space on the screen, it gives the shape a name:

```python
            s.anchor(space_anchor(space, spot), path=pts, hit_path=pts)
            s.poly(pts, fill=fill, stroke="#ffffff", sw=1)
```

bgrl calls this an **anchor**. The name of a space is `space:56:0`, a car is `car:1`, a card
in your hand `card:6`, and the buttons are `gear:3` or `action:boost`.

### From clicks to a move

You choose a plan the way you would at the table: first the gear, then the cards one after
the other, then you say that you are done. For the program a plan is a single move, so
`move_ui` gives each one the clicks that lead to it. This is 2nd gear with a 3 and the 5:

```
gear:2  card:2  card:5  action:done
gear:2  card:5  card:2  action:done
```

Card 2 is a 3, and card 5 is the 5. Both orders are there, because nobody should have to
know which card to touch first. The browser compares your clicks with the lists and
offers only what can still lead to a legal move.

"Done" has to come last, though the cards alone would be clear without it. As soon as the
others have planned, you cannot take your plan back, and a slip of the finger should not cost
a race.

### What the viewer may see

Each of these functions gets a `viewer`. The log is a good example of why that matters. When
P0 plans, P0 reads `P0: 2nd gear: 3, 3`, while the others read `P0 has planned`. When P0
discards a card, P1 reads `discard 1 card`. The drawing takes what it says about the others
from [the same function as the encoder](../topics/hidden_cards.md), so a rule about what is
secret has to be right in one place only.

### Drive in the browser

```bash
bgrl-serve --game heat.game:GAME --runs-root networks
```

It prints an address. There you choose the track and who drives each car: you, a bot, or
`heat_baseline/66000`, the network from [Results](../results.md). Without `--runs-root`, you get
the newest networks of your own runs instead. During planning, bgrl lets everybody choose
[at the same time](../topics/simultaneous_choices.md).

### Watch a network think

A replay draws a finished race, move by move. The run keeps the races it was trained on, so
you can pick any of them. With a network named, the pictures also show what that network would
have done at each point:

```bash
bgrl-replay --game heat.game:GAME --shard ../runs/heat_baseline/experience/shard_000001.bgrl.gz --game-idx 7 --viewer seat:0 --models heat_baseline/latest --out frames --gif
```

![The example race before its last corner: the race on the left, on the right the plans the network considers and its chance to win](../images/replay.png)

On the right are its favorite plans, and below them its estimate of the chance to win over the
whole race. The gears are colored by how much it likes them.

This is where the names pay off. The network's answer is a list of probabilities for the rows
of [`cand_x`](02_encoder.md#every-option-says-what-it-leads-to), and row 17 means nothing to
you. `anchor_of_entity` says which part of the picture a row belongs to. For an option it is
the space where the car would land, so that the likely plans light up on the road:

```python
        return space_anchor(track.space(int(raw_rows(state, seat, [move])[1][0])), 0)
```

## Choices

| Choice | Here | Choose differently when |
| --- | --- | --- |
| drawing | one oval for all tracks | the shape of the board matters for the rules, as with a map |
| a move of several parts | one list of clicks per move | there are too many orders to list: ask in several steps |
| last click | always "done" | a wrong click is easy to take back |

## Check it

```bash
python -m pytest tests/test_render.py tests/test_interactive.py
```

`test_a_race_is_played_by_clicks` drives a race using clicks alone.
`test_hidden_cards_do_not_change_the_picture` deals the others new hands and compares the
drawings. `test_no_text_over_another` finds words that overlap, which happens with every new
track and is easy to miss by eye.

## In your game

- Write the words first. You need them in tests long before you need a picture.
- Draw what matters for decisions and leave out the rest.
- Give everything on the screen a name from the start.
- Take what others may see from one function, for the text, the drawing and the network.

## Next

Back to [the map](../README.md). The topics go deeper into what is special about Heat;
[Simultaneous choices](../topics/simultaneous_choices.md) and
[Options as rows](../topics/options_as_rows.md) are good ones to begin with.
