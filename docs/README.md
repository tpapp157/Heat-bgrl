# Map of the docs

Start with the list that fits you.

**I want to understand the game**

1. [The game](the_game.md): how a race works, and why its decisions are hard

**I want to see how a game is built with bgrl**

Each page follows one or more chapters of
[bgrl's guide](https://github.com/tpapp157/boardgame-rl/blob/main/docs/README.md) and shows
what they mean for a full game. You can keep both open side by side. First read
[the game](the_game.md). Then:

1. [The engine](walkthrough/01_engine.md): a race as a chain of decisions
2. [The encoder](walkthrough/02_encoder.md): what the network sees and answers
3. [Check and play](walkthrough/03_check_and_play.md): finding mistakes before training, and
   reading a race
4. [Training](walkthrough/04_training.md): one run from the first corner to unknown tracks
5. [Evaluation](walkthrough/05_evaluation.md): how good is the network, and how sure is that?
6. [The board and the UI](walkthrough/06_board_and_ui.md): driving by clicks, and watching a
   network drive

**I want to know how well it works**

- [Results](results.md): what the baseline run learned, how it drives, and what it does badly

**I have a question about one part**

- [Simultaneous choices](topics/simultaneous_choices.md): everyone plans in secret
- [Options as rows](topics/options_as_rows.md): describing a move by what it leads to
- [Hidden cards](topics/hidden_cards.md): what the others may know
- [Tracks](topics/tracks.md): ten boards, water, tunnels, gravel, and random roads
- [Bots](topics/bots.md): the two scripted drivers
- [The training curriculum](walkthrough/04_training.md#the-races-get-harder): which races come
  when, and why
- [Dashboard](topics/dashboard.md): numbers that show how a network drives
- [Features not used](topics/features_not_used.md): what else bgrl can do

**I want to read the code**

Begin with [game.py](../heat/game.py). It connects all parts, and each line names the module
that does the work.

## Which file does what

| File in `heat/` | What it does | Explained in |
| --- | --- | --- |
| [game.py](../heat/game.py) | connects all parts for bgrl; read it first | every page |
| [engine.py](../heat/engine.py) | the race in progress and the steps of a turn | [1](walkthrough/01_engine.md) |
| [plays.py](../heat/plays.py) | the options of every decision | [1](walkthrough/01_engine.md) |
| [cards.py](../heat/cards.py) | one row of properties for each type of card | [1](walkthrough/01_engine.md) |
| [decks.py](../heat/decks.py) | the cards of one player: draw, flip, pay, cool | [1](walkthrough/01_engine.md) |
| [movement.py](../heat/movement.py) | where cars land, slipstream, spin-outs | [1](walkthrough/01_engine.md) |
| [tracks.py](../heat/tracks.py) | the ten boards, and the road as numbers | [1](walkthrough/01_engine.md) |
| [specs.py](../heat/specs.py) | which races are driven, and when one is cut off | [1](walkthrough/01_engine.md#which-race-is-driven) |
| [encoder.py](../heat/encoder.py) | from a position to arrays, from outputs to moves | [2](walkthrough/02_encoder.md) |
| [features.py](../heat/features.py) | what each option would lead to | [2](walkthrough/02_encoder.md#every-option-says-what-it-leads-to) |
| [odds.py](../heat/odds.py) | the exact odds of card flips | [2](walkthrough/02_encoder.md#every-option-says-what-it-leads-to) |
| [hidden.py](../heat/hidden.py) | what the others know of a player's cards | [2](walkthrough/02_encoder.md#what-must-not-get-in) |
| [randtracks.py](../heat/randtracks.py) | random tracks | [Tracks](topics/tracks.md) |
| [bots.py](../heat/bots.py) | two scripted drivers | [Bots](topics/bots.md) |
| [fixtures.py](../heat/fixtures.py) | rare positions for the checks | [3](walkthrough/03_check_and_play.md#positions-that-chance-does-not-find) |
| [diagnostics.py](../heat/diagnostics.py) | numbers about each finished race | [Dashboard](topics/dashboard.md) |
| [retrace.py](../heat/retrace.py) | more numbers, from playing a race again | [Dashboard](topics/dashboard.md#playing-a-race-again) |
| [dash.py](../heat/dash.py) | names and charts for those numbers in bgrl's dashboard | [Dashboard](topics/dashboard.md) |
| [interactive.py](../heat/interactive.py) | moves and positions in words, typed moves, clicks | [6](walkthrough/06_board_and_ui.md) |
| [render.py](../heat/render.py) | the drawing | [6](walkthrough/06_board_and_ui.md#every-track-is-an-oval) |

The run files are in [runs](../runs), the trained network in [networks](../networks), the tests in [tests](../tests). The pictures in these
pages are drawn by [make_doc_images.py](../tools/make_doc_images.py).
