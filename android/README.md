# BSGen 2 for Quest

An Android app around the same scripts as everywhere else. Nothing of BSGen 2 itself is in it, so it only has to be built again when something in this folder or `bsgen2/getapp.py` changes.

| Part | What it does |
| --- | --- |
| `src/…/Main.java` | The window: the loading screen, then the page at `127.0.0.1:7860`. Also file choosing, saving to Downloads and links that open in the browser. |
| `src/…/Engine.java` | A foreground service that unpacks the small Linux once, starts `boot.py` in it and ends it all when the window is closed. |
| `linux.py`, `linux/boot.py` | Packs Ubuntu's base system and Python for ARM; what runs first inside. `boot.py` downloads the app and hands over to `bsgen2/quest.py`, which installs the packages, gets the models and starts the server. |
| `proot/` | [proot](https://github.com/termux/proot) lets Linux programs run in an app's folder without root. GPL-2.0, with the source it was built from. |
| `gpu/` | Mesa's open driver for Adreno chips (MIT), built for Android's own interface to them. `native/gpu` and `bsgen/gpu.py` use it for the map model's step. |

**Stopping.** The app holds the other end of `boot.py`'s input. When the window is closed, or Android ends the app in any other way, that end closes and `boot.py` ends every program it started. proot does the same for what is left.

**Why it targets Android 9.** Newer targets may not start programs that were downloaded, and Python's packages are such programs. That rules out the Meta store, not sideloading.

Build it on Ubuntu:

```bash
sudo apt install default-jdk aapt apksigner zipalign dalvik-exchange
```

```bash
BSGEN2_KEYSTORE=key.p12 BSGEN2_KEYPASS=... bash android/build.sh site/BSGen-2-Quest.apk
```

The key never goes in the repository. Without the same key, an update can't be installed over the old app, only after removing it with everything in it.
Raise `versionCode` in `AndroidManifest.xml` for every new build: that is what makes the app unpack its Linux again.
