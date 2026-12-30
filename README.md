# Heat: Pedal to the Metal on bgrl

Teaching a neural network to race, by self-play, in a board game about pushing an
engine exactly as far as it will go. Built on
[bgrl](https://github.com/tpapp157/boardgame-rl), a framework for training networks to
play board games.

![Two cars side by side before the last corner, and the cards of one driver](docs/images/frame.png)

## The game

In Heat you are a driver in a 1960s Grand Prix. Each round, everyone secretly picks a
gear and plays that many cards from their hand; the total is how far the car goes.
Straights are easy. Corners have a speed limit, and you may break it as long as your
engine can take the heat. Push too hard and you spin out. Push too little and you
watch someone else win with a smoking engine.

A good driver has to

- **spend the engine wisely**, on the few moments of a race where it gains the most;
- **set up the next corner early**, because the gear and the cards you keep now decide
  how fast you can take it;
- **take the right gambles**, with odds that can be worked out from the cards already
  seen;
- **read the other drivers**, since following a car closely gives a free push, but only
  if you guess where it will be.

## What makes it hard to learn

- **Speed is borrowed.** Overheating wins ground at once. The bill comes rounds later,
  when the Heat you spent turns up as dead cards in your hand, just as you need good
  ones. The network has to connect the two, and to spread one small budget over a
  whole race.
- **Everyone moves at the same time.** Drivers commit to their cards in secret, so the
  best play depends on what the others are choosing at that moment.
- **Up to six drivers, each out for themselves.** With more than two players, self-play
  comes with no guarantee of finding a strategy that holds up against everybody.
- **The choices never look the same twice.** Any legal set of cards in any gear within
  reach is a move: typically about 30 for one plan, sometimes close to 100, and
  different with every hand.
- **The road changes.** Ten boards, optional hazards and a generator for new tracks
  show whether a network has learned to drive or only memorized a circuit.

A race is still short, at roughly 50 to 80 decisions per car, and the rules fit on a
few pages. The difficulty comes from how the decisions hang together.

## What is here

- A rules engine for the core game: 2 to 6 cars, ten boards, water, tunnels and gravel,
  and randomly generated tracks
- The network's view of a race, built so that one network can handle every track and
  number of cars
- Two scripted drivers to race against and to measure a network by
- A board to play on in the browser, a text version for the terminal, and replays
- A setup for training and evaluation with bgrl

## Results

One run of 7 and a half hours on an RTX 5070 Ti gives a network that wins 61.5% (+-1) of its
races against three copies of our best bot, where 25% is even, and 59% (+-2) on tracks it has
never seen. It cools all the time to spend more in the corners, but finishes with Heat unused.
[Results](docs/results.md) has the details. The network is in [networks](networks).

## Install

You need Python 3.12 or newer. bgrl comes first, in a folder beside this one:

```bash
git clone https://github.com/tpapp157/boardgame-rl.git ../boardgame-rl
pip install torch --index-url https://download.pytorch.org/whl/cpu   # or the build for your GPU
pip install -e "../boardgame-rl[nn,play,dash]"
pip install -e ".[dev]"
```

## Try it

All of this runs on the CPU. If your machine has a GPU, hide it first:
`export CUDA_VISIBLE_DEVICES=-1` in bash, `$env:CUDA_VISIBLE_DEVICES = "-1"` in
PowerShell.

```bash
bgrl-serve --game heat.game:GAME --runs-root networks               # race in the browser
bgrl-play --game heat.game:GAME --preset s1 --vs bot:pacer          # race in the terminal: 3 cars, 1 lap
python -m pytest                                                    # run the tests, about two minutes
bgrl-run --run-file runs/smoke.json --cycles 1                      # one tiny training cycle, about a minute
```

`bgrl-serve` prints an address to open. For the other seats, choose our trained network,
`heat_baseline/66000`, or `bot:pacer`. The tiny training cycle only shows that everything works; its network cannot
drive yet. Runs are saved in `../runs`, unless you choose another place with `--runs-root`.

## Read on

- [The game](docs/the_game.md): how a race works, and why it is hard.
- [The engine](docs/walkthrough/01_engine.md) and [the encoder](docs/walkthrough/02_encoder.md):
  how the race becomes a program, and what the network sees of it.
- [Training](docs/walkthrough/04_training.md) and [evaluation](docs/walkthrough/05_evaluation.md):
  how a network learns to drive, and how to tell whether it did.
- [The board and the UI](docs/walkthrough/06_board_and_ui.md): driving, and watching a network.
- [Map of the docs](docs/README.md): all pages, and which file does what.
- [game.py](heat/game.py): the best place to start in the code. It connects all the parts.

## Credits and license

Heat: Pedal to the Metal was designed by Asger Harding Granerud and Daniel Skjold
Pedersen and is published by Days of Wonder. This is an unofficial fan project. It is
not endorsed by the designers or the publisher, and it contains no text or artwork from
the game. For the rules see [the publisher's page](https://www.daysofwonder.com/Heat/).
The code, the docs and the trained network are under the [MIT license](LICENSE).
