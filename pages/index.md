title: BSGen 2 wiki
nav: Home
desc: Everything about BSGen 2, the AI that makes Beat Saber maps from any song on your own computer.

BSGen 2 makes Beat Saber maps from any song, on your own computer. You drop in a song, choose how hard it should be, and get a zip for the game, with a preview, a report and tools to change what you don't like.

This wiki explains every page, every setting and how it works underneath. You don't have to read it in order.

<div class="cards">
<a href="install"><b>Install it</b><span>Windows, Linux or Google Colab</span></a>
<a href="first-map"><b>Make your first map</b><span>From a song to the game in six steps</span></a>
<a href="settings"><b>Every setting</b><span>What each one does and when to touch it</span></a>
<a href="training"><b>Train your own model</b><span>On the maps and mappers you like</span></a>
<a href="troubleshooting"><b>Something's wrong</b><span>Errors, slow maps, empty previews</span></a>
<a href="blood"><b>Experimental: Blood</b><span>The rewritten version, and its limits</span></a>
</div>

## What you should know first

- **It's AI, and AI makes mistakes.** A part can feel repetitive or miss what the music does. Watch a map before you play it, and [change what you don't like](change-a-map).
- **It's free and open source**, under the AGPL-3.0. It is an independent fork of [cata02222/bsgen](https://github.com/cata02222/bsgen) 1.5.3, whose released models it builds on.
- **Songs and maps stay on your computer.** There's no account. [What goes over the internet](privacy) is a short list.
- **It runs best with an NVIDIA card.** An 8 GB laptop card is enough. Without one, maps take much longer and training isn't practical.

## Which version is which

| Version | What it is | For |
|---|---|---|
| **BSGen 2** | The normal app, in Python. This wiki is about it. | Everybody |
| **BSGen 2 on Colab** | The same app on one of Google's computers | No graphics card of your own |
| **BSGen in Blood** | An experimental rewrite and a past version of the app | Trying it out. [More about it](blood) |
| **bsgen 1.5.3** | The original by cata02222 that this grew out of | [How they compare](results) |
