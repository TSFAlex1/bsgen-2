title: Privacy
desc: Everything BSGen 2 sends over the internet.

Songs, maps, replays and models are never uploaded. There is no account, and nothing is counted. This is all the app contacts:

| Where | When | What it's told |
|---|---|---|
| PyPI and pytorch.org | First start, and the first time notes follow one sound | Nothing. Packages and a model are downloaded |
| Hugging Face | First start, and the first step of training | Nothing. Models and a list of maps are downloaded |
| Deezer, Apple Music, MusicBrainz, Cover Art Archive | Adding a song or making a map, unless **Find name and cover online** is off | Title and artist |
| YouTube | Making a map from a link | The link, with your browser's login if you chose one |
| BeatLeader | The first previews, replay statistics, training the replay model | Which difficulty of which map you look at |
| BeatLeader | **Maps at your level** | The profile you typed |
| ScoreSaber | Replay statistics | Which difficulty of which map you look at |
| BeatSaver | Adding a map by its key, downloading maps to train on, picking a mapper | The keys of those maps, and what you search for |
| GitHub | Updates, and the first time ChroViewer shows a stage | Nothing about you |

As with any website, these see your IP address.

## On your computer

- The app only listens on `127.0.0.1`, which other devices can't reach. Websites you visit can't send it requests either.
- [Phone and Quest](phone) opens a second, much smaller page to your own network. It's off until you turn it on.
- Your [taste](style), your saved mixes and the profile for your level are files in `workspace/`.

## On Google Colab

There the songs you add and the maps you make are on Google's computer, and in your Google Drive if you chose that.

## The source

All of it is [on GitHub](https://github.com/TSFAlex1/bsgen-2), so you can check.
