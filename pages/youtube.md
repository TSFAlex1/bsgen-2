title: YouTube
desc: Songs from YouTube links, and what to do when YouTube refuses.

Paste a link to a video or a playlist. The app gets the audio with [yt-dlp](https://github.com/yt-dlp/yt-dlp).

## "Confirm you're not a bot"

YouTube refuses some downloads with "Sign in to confirm you're not a bot". The app then looks for a browser on your computer that's signed in to YouTube and uses that login. **YouTube login** under the link box shows what it found, lets you choose another one, and turns it off.

- **Windows blocks this for Chrome and Edge.** Sign in to YouTube in Firefox and choose that, or export a `cookies.txt` while on youtube.com and add it there.
- The login is only used when YouTube asks for one.
- A cookies file stays in `workspace/`, with everything but its YouTube lines removed.

!!! warning "Use a spare account"
    YouTube can suspend accounts that are used for downloads.

The simplest way around all of it is to add the audio file instead.

On the command line:

```bash
python -m bsgen.generate --youtube "https://www.youtube.com/watch?v=..." --stars 7 --cookies-from-browser firefox
```

Only publish maps of songs you're allowed to share.
