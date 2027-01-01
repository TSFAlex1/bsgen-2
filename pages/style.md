title: Style, mappers and your taste
desc: Steer maps towards a style, a mapper from BeatSaver, a mix of mappers, or your own edits.

## The four styles

**Acc**, **Tech**, **Midspeed** and **Speed** are sliders. You can mix them. Tech leans on angles and crossovers, Speed on streams, Acc on slow centred cuts, Midspeed on flow.

They also settle songs that can be counted at two tempos: Tech takes the slower count, Speed the faster one.

## Map like somebody

Press **Pick a mapper** under **Map like** and search for anybody on BeatSaver with at least a few maps.

The app reads up to 20 of their best liked maps in a few seconds: where they put notes and how one leads to the next, how dense and technical they map, and how many walls and bombs they use. That steers the map model.

**How much like them** says how far. Above 100% the habits get stronger, and the patterns more often odd.

It borrows habits. It doesn't copy maps, and it doesn't put their name on yours.

!!! note "How well it works"
    On six songs, the map's mix of places and cuts came closer to the chosen mapper's in 6 of 6 for one mapper and 5 of 6 for another. Whether a player would recognise them hasn't been tested.

## Mix mappers

Press **Mix in another** to add up to four. Each has a slider, and together they always make 100%. Moving one takes from the others.

To keep a mix, type a name and press **Save this mix**. It then shows up under **Your mixes**.

A mix takes the shared habits of everyone in it, weighted by their percentages. A pattern one of them never uses becomes rarer, even if the others like it. So mixing two very different mappers gives something in between rather than parts by each of them.

On the command line, a mix looks like this:

```bash
python -m bsgen.generate --audio song.mp3 --stars 8 --mapper "First #123 @60 + Second #456 @40"
```

## Your own taste

Whenever you change notes in the [editor](change-a-map), have a part written again, or undo one of these, the app compares the map before and after. It counts which moves of each hand went away and which took their place. Later maps then use less of what you removed and more of what you put in.

- **Your own taste** in the studio sets how much this counts. At 0%, maps are made as if you had never changed one.
- The **Models** page shows what was learned, in words, with a button to forget it all.
- A single edit says little. It takes the same change several times before a pattern gets clearly rarer.
- Only maps made by the app count, and **Fix weak spots** doesn't, because that isn't your choice.
- It stays on your computer, in `workspace/taste.json`.

!!! note "How well it works"
    Somebody who moves every top-row note down was simulated. After learning from three of their maps, notes in the top row of the other songs fell from 14-26% to 5-8%, in every song tried. Moving crossed notes back worked less well: from 18-25% to 14-26%. Such a strong, one-sided taste also cost some quality: the weighted flaws in 100 swings rose from 0.5 to 3.7, before weak spots are written again. Maps by people have 6.1. If maps get strange, lower the setting or forget what was learned.
