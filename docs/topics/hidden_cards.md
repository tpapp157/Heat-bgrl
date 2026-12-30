# Hidden cards

[Map](../README.md) · Used in: [2. The encoder](../walkthrough/02_encoder.md#what-must-not-get-in), [6. The board and the UI](../walkthrough/06_board_and_ui.md#what-the-viewer-may-see)

**Read this when** players in your game hold cards that others cannot see, but can partly work
out.
**Skip it when** everything lies open, or secrets last only for
[one simultaneous choice](simultaneous_choices.md).

## The problem

You cannot see P1's hand. But you are not blind either. All decks start with the same
cards, and what P1 has played lies on the table. If all three of its 4s are in the discard
pile, P1 will not play a 4 this round. A good driver counts.

So hidden cards raise two questions. What exactly may a player know? And how do we make sure
that the network gets all of it, and nothing more?

## How it works here

### Three kinds of cards

| Cards of another player | What you know |
| --- | --- |
| played, or paid as Heat | everything: they lie open |
| hand, deck, and cards thrown away in the last step of a turn | which cards they are *together*, and how many are in each place |
| Stress cards from a spin-out | that they went into the hand, and stay there until played |

The middle row is the interesting one. Discards are laid face down, so you see how many cards
P1 threw away, but not which. They join the hand and the deck in one big unknown, which
the code calls the **pool**.

[hidden.py](../../heat/hidden.py) writes this down as a `Record`, with one function,
`public_record`, that makes it. Before the last corner of
[the example race](../the_game.md#a-corner-that-decides-a-race), this is what everyone knows
about P2, which has just spun out:

| Field | Value | Meaning |
| --- | --- | --- |
| `n_hand`, `n_deck`, `n_hidden` | 7, 17, 0 | how many cards are where |
| `pool` | 3, 3, 2, 3, 1, 1, 4, 7 | how many 1s, 2s, 3s, 4s, 0s, 5s, Stress and Heat are among them |
| `open_disc` | one 3 | the open discard pile |
| `stress_known` | 1 | one Stress card is certainly in the hand |
| `gear`, `engine` | 1, 0 | as on the table |

Seven Heat cards among 24, and an empty engine: P2 will be slow for a while, and everybody
can know it.

The encoder, the text and the drawing all take what they say about other players from this
record. None of them touches another hand.

### Dealing it again

To check that nothing leaks, you need a second race that looks the same to one player and is
different underneath. `resample_hidden` makes one. For each of the others it shuffles
the pool and deals a new hand, deck and face-down pile of the same sizes.

Dealing is easy. Dealing something *possible* is not, because players have seen more than
sizes:

- If P1 is in 3rd gear, its hand must have held three cards to play.
- If P1 has a decision to make, its cards must offer at least two options. Otherwise
  [the engine would have gone on](../walkthrough/01_engine.md#no-question-with-one-answer)
  without asking.
- A Stress card from a spin-out must be in the hand.

So the function deals and looks whether the hand fits, up to 50 times. If chance does not
give a fitting hand, it deals the cards that are needed first and the others after them.

The last line gives the copy new random numbers for the future. If it kept the old ones, the
next cards would be the same in both races, and a player who looks ahead would see them.

### The checks

With such a copy, the question "does anything leak?" becomes a comparison. The numbers that the
network gets, the text, the legal moves and the picture must be equal in both races, for the
player who cannot tell them apart. Where they differ, there is the leak.

bgrl does this in T6 for the network's input and in T15 for everything that a person is shown.
T15 also searches all texts for words that must not be there. The game gives it these words in
`hidden_tokens`: here, the hands of the others as they would be printed.

### Does counting help?

The network gets the pool, but nobody tells it what to do with it. Whether it learns to
use it is a question for [evaluation](../walkthrough/05_evaluation.md). We can only make
sure that the information is there.

## Options

| To change | Edit |
| --- | --- |
| what others may know | `public_record` in [hidden.py](../../heat/hidden.py); encoder, text and drawing follow |
| what a copy must respect | `_need` and `_redraw` in the same file |
| who sees which move | `move_visibility` in [interactive.py](../../heat/interactive.py) |

## Check it

```bash
python -m pytest tests/test_hidden.py
bgrl-test --game heat.game:GAME --only T6,T15 --games 2
```

bgrl cannot check one thing: whether the cards are dealt with the right odds, or dealt anew
at all. A function that returns an exact copy would pass T6. So our own tests do that.
`test_hands_follow_the_chances` compares thousands of deals with the odds worked out by hand,
and `test_the_future_is_drawn_again` looks at the next cards.

## Pitfalls

- **Counting for the player what it could not count.** The pool may only hold what was seen.
  If the encoder said how many Heat cards P1 has *in its hand*, that would be a leak, even if
  it looks like a harmless total.
- **Forgetting what was seen.** If a spin-out puts a Stress card in a hand before everyone's
  eyes, a new deal without it is a race that cannot exist.
- **Secrets that come back by a detour.** After a reshuffle, the open discards join the
  pool. The same cards are then unknown again, and the record has to follow.

## Reference

bgrl: [Hidden information](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/hidden_information.md)
and [Randomness and replay](https://github.com/tpapp157/boardgame-rl/blob/main/docs/topics/randomness_and_replay.md).
