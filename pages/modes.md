title: Game modes
desc: One Saber, No Arrows, 90° and 360° from the same map.

Tick them under **Game modes** before you make a map, or on the map's page afterwards. They go into the same zip, next to the normal map.

| Mode | How it's made |
|---|---|
| **One Saber** | The right hand takes the strongest hits it can reach, down and up in turn, placed the way people's One Saber maps do |
| **No Arrows** | The same notes, each cut any way |
| **90°** | The lanes turn up to 45° to each side |
| **360°** | The lanes turn all the way around |

They're made from the finished Standard map by rules, in about a second, not by a model of their own. When you rewrite or edit the Standard map, they follow.

[Ranking rules](ranked) are only applied to Standard.

On the command line:

```bash
python -m bsgen.generate --audio song.mp3 --stars 7 --modes OneSaber,NoArrows,90Degree,360Degree
```
