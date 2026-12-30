# Tracks

[Map](../README.md) · Used in: [4. Training](../walkthrough/04_training.md#the-races-get-harder), [5. Evaluation](../walkthrough/05_evaluation.md#roads-it-has-never-seen)

**Read this when** your game has several boards or maps, or you want a network that copes with
new ones.
**Skip it when** the board is always the same and always will be.

## The problem

A network that races on one board for hours will know that board very well. It may know that
round 3 is the moment to brake, without ever having understood why. Put it on another road
and it brakes in the middle of a straight.

More boards help, but there are only ten. Even ten can be learned by heart, given enough
races. If you want a driver and not a collection of ten habits, the road has to change
faster than it can be remembered.

## How it works here

### The ten boards

A track is a loop with a number of laps and a list of corners. Nothing else about its shape
matters:

| Board | Spaces per lap | Laps | Corner limits, in order | Special |
| --- | --- | --- | --- | --- |
| `usa` | 69 | 2 | 7, 3, 3, 2 | |
| `italy` | 54 | 3 | 5, 2, 3 | |
| `gb` | 63 | 2 | 10, 6, 5, 4, 3 | |
| `france` | 60 | 2 | 5, 2, 4, 3, 4 | |
| `japan` | 60 | 2 | 4, 4, 2, 5, 3 | water |
| `mexico` | 60 | 3 | 7, 7, 6, 4, 2, 2 | |
| `spain` | 109 | 1 | 5, 4, 4, 4, 2, 5, 2, 3, 4, 4, 3 | tunnels |
| `netherlands` | 55 | 3 | 5, 5, 3, 8, 4 | |
| `south_africa` | 71 | 2 | 4, 3, 2, 6, 5, 2, 4 | gravel |
| `germany` | 62 | 2 | 5, 2, 2, 6, 4, 4 | |

The first four are the base boards. The numbers tell you how a race will feel. Great Britain
is fast: its first corner has a limit of 10. Spain is one long lap with eleven corners, so the
next one is never far away. A few boards also start you with a little more or less Heat or
Stress.

### Water, tunnels and gravel

![The USA track with water after the first corner, a tunnel around the second and gravel after the third](../images/features.png)

| Place | What it does | What it takes away |
| --- | --- | --- |
| water | shifting down costs 1 more Heat if you start the round there | late braking |
| tunnel | you may not discard cards there | preparing your hand |
| gravel | ending your turn there costs 1 Heat, if you have one | stopping where you like |

Three boards come with such places. In this project they can be put on any road, or left out,
because they are kept apart from the layout: `features` is a key of its own in
[the spec](../walkthrough/01_engine.md#which-race-is-driven). The same road can then be driven
with and without them, which shows what they change.

### Random tracks

[randtracks.py](../../heat/randtracks.py) makes new roads in two ways:

- **Varied**: a printed board in which the way from one corner to the next is up to two
  spaces longer or shorter, and each limit up to one higher or lower. The rhythm of the board stays, but knowing it by heart does not help.
- **Free**: 3 to 11 corners, one or two long straights and limits drawn as often as they occur
  on the boards.

![Three random tracks with four, six and four corners](../images/random_tracks.png)

In training, the family `aug` draws a printed board in a quarter of its races, a varied one in
three eighths and a free one in the rest. A fifth of the new roads get a **chicane**, two
corners close together, because half of the printed boards ask for that skill and
chance alone would rarely produce it.

Random must not mean absurd. A race on a new road is 90 to 180 spaces long, there is always room to line
up before the start, and corners keep a distance of at least three spaces, except in a chicane.
Each limit is taken from a list like the ones on real boards. We checked that
[the pacer](bots.md) drives these roads about as well as the printed ones. If a bot that is
fine on the boards spun out all the time here, the generator would be making a different
game.

### Tracks kept aside

150 random tracks are never used in training. How they are kept apart and what they are for is
explained under [Evaluation](../walkthrough/05_evaluation.md#roads-it-has-never-seen).

## Options

Any of these can stand in the `params` of an `aug` entry in a run file. The full list with all
defaults is at the top of [randtracks.py](../../heat/randtracks.py).

| Parameter | Default | Meaning |
| --- | --- | --- |
| `layouts` | board 0.25, varied 0.375, free 0.375 | the mix of printed, varied and free roads |
| `gap_change`, `limit_change` | -2 to 2, -1 to 1 | how far a varied board may differ |
| `corners`, `straights` | 3 to 11, 1 to 2 | the shape of a free road |
| `race` | 90 to 180 | spaces from start to finish |
| `chicane` | 0.2 | share of new roads that get one |
| `features` | none 0.5, one 0.375, mixed 0.125 | how many races have water, tunnels or gravel |

You can also write a road by hand:

```python
        {"num_players": 3, "track": "netherlands", "laps": 2},
        {"num_players": 4, "track": "japan", "features": "printed"},
```

Instead of a name, `track` accepts a layout with `length`, `laps`, `corners`, `heat` and
`stress`. Each corner is a space and a limit, as in `[[17, 2], [26, 4]]`.

## Check it

```bash
python -m pytest tests/test_tracks.py tests/test_randtracks.py tests/test_road.py
```

`test_every_draw_is_a_good_spec_of_plain_data` draws many tracks and checks each. `test_shares`
compares how often each kind comes up with what was asked for.
`test_the_pacer_drives_random_tracks_like_the_boards` is the check described above.

## Pitfalls

- **New roads too early.** A network that cannot take a corner yet learns more on one simple
  road. Bring in the variety [later](../walkthrough/04_training.md#the-races-get-harder).
- **Only new roads.** The printed boards are what people will race on. Keep a share of them to
  the end.
- **One random stream for everything.** Here, layout and features draw from separate random
  numbers, so a change to one does not change the other. Otherwise you could not compare the
  same road with and without gravel.
- **Showing the board instead of the road.** All of this helps only if the network sees
  [the road from the car](../walkthrough/02_encoder.md#the-road-from-the-drivers-seat).

## Reference

bgrl: [Boards and maps](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/boards_and_maps.md)
and [Curricula](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/curricula.md).
