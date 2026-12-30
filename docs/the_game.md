# The game

This page explains Heat: Pedal to the Metal well enough to follow a race and to see why
its decisions are hard. It is not a rulebook. For the full rules, see
[the publisher's page](https://www.daysofwonder.com/Heat/) or
[BoardGameGeek](https://boardgamegeek.com/boardgame/366013/heat-pedal-to-the-metal).

## The game in short

**The first car across the finish line wins.** If several cross it in the same round,
the one that got furthest past it is ahead.

**You get there by driving further than the others, round after round.** You drive by
playing cards, and a higher gear lets you play more of them. What holds you back is the
corners. Each has a speed limit, and every point above it costs one **Heat** from your
engine. Heat is also what pays for sudden bursts of speed. When a corner asks for more
than you have left, you spin out.

**So a race is won by spending Heat well.** Too careful and you fall behind; too greedy
and you are out of Heat when the next corner comes. Whatever is left in the engine at
the finish was speed you did not use. Around this sit three other skills: preparing
your hand for the road ahead, judging risks, and guessing where the other cars will be.

**This is also what makes it a good learning problem.** Almost nothing you do pays off
where you do it. A fast corner now means a worse hand later, a card thrown away on the
straight matters two rounds on, and a plan is only as good as your guess about plans
that nobody has shown yet.

## A round

Everyone plans at the same time and in secret. Then the cars move one by one, the
leader first.

### Choose a gear and cards

This is the big decision. You hold seven cards, mostly speed cards from 1 to 4. The gear
says how many you must play, from one card in 1st gear to four in 4th, and their total
is your speed. You can shift by one gear each round, or by two if you pay a Heat.

Because gears change slowly, you cannot simply race down a straight and brake at the end
of it. To crawl through a tight corner you need a low gear *and* low cards at the right
moment, so you begin to prepare while you are still going fast.

Every deck also holds a few **Stress** cards: moments when the driver is not quite in
control. A Stress card turns into a random speed card when you play it. On an open
straight that hardly matters. Just before a corner it is a gamble, though a calculated
one: you know which cards are left in your deck.

### Move, and perhaps push further

Your car moves as far as its speed. Other cars do not block the way. Then you may be
able to get a little more out of the turn:

- **Boost:** pay one Heat for the value of a random speed card, on top of your speed.
- **Slipstream:** if you end up beside another car or right behind one, you may move two
  more spaces for free. The extra spaces do not count as speed, but they can carry you
  over a corner that you then have to pay for.
- **Adrenaline:** cars at the very back get a small push, which keeps the field together.

The slipstream is why the other drivers matter so much. Two free spaces a round
are worth a lot, but you chose your cards before you knew where anyone would stop.

### Pay for the corners

If you crossed a corner, compare your speed with its limit. At or below it, nothing
happens. Above it, you pay the difference in Heat: speed 8 through a limit of 7 costs
one, while speed 8 through a limit of 3 costs five.

If you cannot pay, you **spin out**. You are put back in front of the corner, in 1st
gear, with an empty engine and more Stress in your hand. It rarely costs the race on the
spot, but it takes several rounds to recover.

### Get ready for the next round

Finally you may throw away speed cards you do not want, and then you draw back up to
seven. It looks like tidying up, yet it is how you prepare: throw out the low cards when
a straight begins, and the high ones when a tight corner is coming.

## Where the Heat goes

Heat is not simply used up. It travels, and this loop is the heart of the game:

1. In your **engine** it is fuel, ready to pay for a corner, a boost or a quick shift.
   On most tracks you start with six.
2. When you pay it, it goes to your **discard pile**, and is shuffled back into your deck
   when that runs out.
3. Some rounds later you draw it. In your **hand** it is dead weight: you cannot play it
   or throw it away, so you have fewer cards to choose from.
4. Driving in a low gear **cools** the car and returns Heat from your hand to the
   engine, where you can spend it again.

Paying Heat is therefore more like a loan than a price. You get the speed now and pay it
back later, with a clogged hand and a slow round to cool down. A good driver plans that
slow round for a corner that would have been slow anyway. And near the end of the race
the loan is never called in, which is why the last corners are the place to spend
everything.

In this project cooling is automatic: the car always cools as much as its gear allows.

## A corner that decides a race

Three cars drive one lap of the USA track. It is round 8, and P0 (blue) and P1 (orange)
are level in front of the last corner. Its limit is 2. This is what P0 sees:

![P0 and P1 side by side before the last corner, with P0's hand below the table](images/frame.png)

P1 takes the careful way: speed 2, no Heat, two spaces. P0 plays 3 and 3 instead. Speed 6
costs four of the five Heat left in the engine, but it puts P0 four spaces ahead:

![P0 is now four spaces ahead of P1 on the final straight](images/corner.png)

P0 has prepared the next move as well. The 5 and three Stress cards were kept back for
the straight, where a high speed costs nothing. In round 9 the last Heat pays for
the jump into 4th gear, all four cards are played, and P0 is over the line. P1 throws in
a boost and crosses it in the same round, but three spaces behind.

Those three spaces are less than the four that P0 bought in the corner. P1 finished with
six Heat still in the engine.

P2 (black) shows the other side. It was leading two rounds earlier, until it went into
the third corner at speed 7 against a limit of 3. The price was four Heat, and it had
three. It spun out and never came back into the race.

## Other tracks

Tracks differ in length, in the number of laps, and in how their corners are spaced. That
changes the rhythm: a long straight rewards high gears, while a chain of tight corners
rewards patience. The project includes ten boards and can generate more. Any of them can
have water, tunnels or gravel, which make shifting down, discarding or stopping in the
wrong place more awkward.

## Words you will meet

| Word | Meaning |
| --- | --- |
| P0 to P5 | the players and their cars |
| speed | the total of your cards, plus boost and adrenaline |
| Corner Line | the line where a corner's limit is checked; you pay when you cross it |
| Race Line | the better side of the road: of two cars side by side, the one on it is ahead |
| flip | to turn over cards from your deck, for a Stress card or a boost |
| plan | your choice of gear and cards for one round |
| turn | everything one car does in a round |
