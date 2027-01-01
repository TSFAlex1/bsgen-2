title: Questions
desc: Short answers about BSGen 2.

### Are the maps as good as ones by people?
Not always. A good mapper feels the music in a way the AI doesn't. Watch the map first, and change or remake what you don't like.

### Is it free?
Yes, and open source.

### How long does a map take?
That depends on your graphics card, the song and the number of drafts. The app shows an estimate before you start, learned from the maps your computer already made.

### Do I need a graphics card?
No, but it's much slower without one, and training isn't practical. [Google Colab](colab) is the way around it.

### Does it work with AMD cards?
The card isn't used then. The app runs on the processor.

### Does it work on Quest?
The app runs on a computer. It makes normal map zips, which a modded Quest can play. With [Phone and Quest](phone) you can add songs and download maps on the headset.

### Can I publish the maps?
Yes, if you may share the song, and if you say it was made by AI. See [Publish](publish).

### Can they get ranked?
People decide that. The app can follow [what a program can measure](ranked).

### Does it copy maps by people?
It learned patterns from many human maps, as the original bsgen did. **Map like** counts a mapper's habits and nudges the model. It doesn't paste parts of their maps.

### Will an update delete my trained model?
No. Models, maps and settings are in `workspace/`, which updates and Git leave alone.

### Can I use two models at once?
Each kind of model has one version in use. You can switch between maps, and rewrite a part with another one.

### Why is there a setting for a BeatLeader profile on replays?
A replay file has to name a player. BeatLeader's own site shows that profile's name, so you can put yours there. The replay is still the bot's.

### Is there an app for Mac?
It hasn't been tested on a Mac.

### Who makes this?
It's an independent fork of [bsgen](https://github.com/cata02222/bsgen) by cata02222. It isn't affiliated with Beat Games, Beat Sage, BeatLeader, ScoreSaber or BeatSaver.
