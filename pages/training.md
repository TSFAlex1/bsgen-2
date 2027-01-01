title: Train your own model
desc: Train BSGen 2 on human maps with one button, and what to expect from it.

You don't have to train. The app makes maps without it. Training teaches the models from maps by people that you choose, and it needs an NVIDIA card.

![The training page with its filters](shots/train.webp)

## Start

1. Look at the **System** page to see whether your card can be used.
2. On the **Train** page, choose which [maps to learn from](training-data). The defaults are good.
3. Choose how long, and press **Train everything**.

| Plan | Maps | What it's for |
|---|---|---|
| Evening | 1,000 | A first try, about 6 hours on a laptop RTX 4060 |
| Night | 3,000 | A good balance |
| Weekend | 8,000 | Many more maps |
| All out | 12,000 | About five days on that card, before extra goes |

The time left is a guess at first. After one run it comes from your computer's own speed. The browser can be closed, but the app has to stay open. You can also [start it at night](queue), after your maps.

## The steps

| Step | What it does |
|---|---|
| Get human maps | Downloads the best-rated maps that pass the filters, reads them and deletes the zips |
| Train the rhythm model | Learns when notes come |
| Train the map model | Learns where notes go. The biggest model, so it takes the longest |
| Train on whole phrases | Learns to prefer the 32 beats a person mapped over the 32 it wrote itself. A round is only kept if it helped |
| Get replays of people | Downloads how people on BeatLeader played the maps you have |
| Train the replay model | Learns to play maps. Done once, unless you tick "Train again" |
| Check the trained models | Only needed if you stopped a step early |
| Write drafts for the critic, train the critic | Only for the critic, which is off |

## While it runs

- **After this step**: go on, train this model once more, or stop.
- **This step**: pause and resume, add 15 minutes or an hour, finish early, or skip it.
- **Rules**: how many extra goes a model gets, when to end a step that no longer gets better, the most time for everything, and what happens when a step fails.

A pause frees the graphics card's processor, but not its memory. If you close the app, the step ends. The rhythm and map models can go on from their last save with **Carry on**.

## Is it better than bsgen 1.5.3?

The app tests that for you, and it's strict:

- Your model and the original both write **new songs** that neither training nor picking has seen. Whoever ends up closer to what people mapped wins, and only a clear win counts.
- Weights part of the way between the original and your model are tried too, because training makes a model better at some things and worse at others.
- If it isn't clearly better, it's trained again, up to twice. Each extra test has to clear a higher bar, since more tests are more chances to be lucky.
- When training is over, the page says how close each model came and how many more tries are worth it.

Until a model wins, the app keeps using the original. **Nobody can promise that yours will win.** More varied maps and more time help most; more of the same maps help least.

!!! note "Has it been done?"
    The map model hasn't been retrained by the makers of this app, because that needs a graphics card they didn't have. A retrained rhythm model wasn't better, so it isn't included.

## Less memory

The defaults are meant for 8 GB. If memory runs out, a batch that doesn't fit is split by itself. Close games while training.
