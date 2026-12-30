# Features this example does not use

[Map](../README.md) · Used in: no page of the walkthrough

**Read this when** your game differs from Heat, or you wonder whether bgrl can do something you
did not see here.
**Skip it when** you only want to understand this project.

## The problem

One game cannot show everything. In Heat, everyone drives for themselves with the same cards, and
a race is over after some twenty rounds. If your game has two unequal sides, or lasts for
hundreds of turns, you could finish these pages without learning that bgrl has something for
you. This page names the larger features we left out, why, and when you would want them. The
links lead to bgrl's docs, which explain how each one works.

## What the game does not need

These depend on the rules of your game. If the last column describes it, you need the feature.

| Feature | Where | Why not here | You need it when |
| --- | --- | --- | --- |
| [Asymmetric sides](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/players_seats_roles.md#asymmetric-sides) | `role_of` | all cars have the same cards and the same goal | the sides have different pieces, powers or goals |
| [Co-op and solo games](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/players_seats_roles.md#co-op-and-solo-games) | `outcome` | everyone drives for themselves (`"ffa"`) | all players win or lose together (`"coop"`) |
| [Symmetries](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/symmetries.md) | `symmetries` | a road has a direction, and a mirrored one is the same to our network | the board can be turned or mirrored without changing the game |

Of these, sides that differ change the most: the encoder has to say which side it is
looking from, and a result means little until you know who had which side.

## What could help, but is not used

These are choices about training, and they would work with Heat too. We have not measured
them here, so the third column is a reason and not a result.

| Feature | Where | Why not here | Try it when |
| --- | --- | --- | --- |
| [Extra prediction targets](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/aux_heads.md) | `model.aux` | the network learned to race without them. The target is ready: `moves_ahead` in [diagnostics.py](../../heat/diagnostics.py) says how far each other car goes this round | the network misses something that shows only later, such as what the others are about to do |
| [Reward shaping](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/long_games.md) | `shaping_potential`, `learner.k_shape` | races are short, and the second value, `place`, already says more than win or loss | the final result comes too late to teach much |
| [A game clock](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/long_games.md) | `game_time` | a round is a good measure of time | turns differ greatly in length, such as days on a calendar |
| [Rare decisions more often](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/row_sampling.md) | `learner.balance` | every kind of decision comes up in nearly every race | an important choice is made once in many games |
| [A model of your own](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/custom_models.md) | `model.builder` | bgrl's network can read all our tensors | you have trained with bgrl's network and can name what it cannot express |

## Beyond training

[External agents](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/external_agents.md)
let another program or a language model drive a car. The game needs no extra code for it, only
good texts for moves and positions, and
[those exist](../walkthrough/06_board_and_ui.md#words). We did not try it.

## How to use it

Go through the first table with your rules beside you, before you write the engine. Leave the
second table alone until a first run has finished. Then pick the one feature that fits a problem
you have *seen*, and compare it with a run without it.

## Check it

`test_features_not_used` in [tests/test_docs.py](../../tests/test_docs.py) checks that the names
on this page exist in bgrl, and that this project really does not use them.

## Reference

bgrl: [Game module](https://github.com/tpapp157/boardgame-rl/blob/main/docs/reference/game_module.md)
and [Config](https://github.com/tpapp157/boardgame-rl/blob/main/docs/reference/config.md) list
every option there is.
