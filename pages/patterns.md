title: Resets and pattern rules
desc: What bombs mean, and which patterns are not allowed.

## Resets

Hands swing down, then up, then down again. A **reset** is swinging the same way twice, with the saber brought back in between. That's fine when the map shows it, and annoying when it doesn't.

Bombs where a saber rests, on the bottom row after a down swing, tell that hand to reset. In 361 human difficulties the hand did so 94 times in 100 when bombs covered both of its lanes, and less than once in 100 when they were only elsewhere.

So the app does this:

- **While a map is written**, a hand can only reset once bombs have shown it, or after a pause of two seconds or more. Once they have, it does.
- **At the end**, every difficulty is read again. A surprise reset that is left gets bombs or loses one note. Bombs that ask for a reset nobody makes are removed.
- **In training**, the map model is marked down for believing in moves that are against the rules. Where a mapper breaks one, that note isn't learned from.
- **On the map's page**, what's left is listed under "Worth a look".

**Only reset where bombs show it**, under Patterns, turns the first two off.

## Patterns that aren't allowed

SS is ScoreSaber's criteria, BL is BeatLeader's.

| Pattern | Where it says so |
|---|---|
| Resets without bombs | SS G.1.A, BL R5.C |
| Bombs that ask for a reset nobody makes | Our own rule |
| Handclaps and swings through the other hand's note | SS R.2.B and G.1.C, BL R3.B and R3.D |
| Notes right behind the other hand's | SS R.2.B, BL R3.G |
| One swing with cuts that don't fit together | SS R.2.B, BL R4.B |
| Notes hidden at eye height | SS G.1.D, BL R5.A |
| Bombs in the way of a swing | SS R.2.D, BL R7 |
