"""Song names out of file names, tags and video titles: who it is by, what it is called, and what is only decoration."""
import re
import unicodedata
from difflib import SequenceMatcher

WIDE = {c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)} | {0x3000: " ", 0x3010: "[", 0x3011: "]", 0x3014: "[", 0x3015: "]"}
QUOTED = re.compile(r"^(.*?)\s*(?:[「『]([^」』]+)[」』]|[\"“”„]([^\"“”„]+)[\"“”]|(?:(?<=\s)|^)['‘]([^'’]+(?:['’][^\W_]+[^'’]*)*)['’](?=\s|$|[(\[]))(.*)$")
DASH = re.compile(r"\s+[-–—―]+\s+|\s*[–—―]+\s*")
LOOSE = re.compile(r"\s+-\s*|\s*-\s+")
# words that only describe the file or the video
DECOR = set("official music video videos audio lyric lyrics lyrical visualizer visualiser visual clip videoclip hd hq uhd 4k 8k 2k 1080p 720p 480p 1440p 2160p 60fps mv pv amv gmv m v "
            "explicit clean uncensored dirty color colour coded han rom eng english sub subs subbed subtitles subtitled romanized kan with and full version free download dl copyright "
            "no ncs release out now unreleased new premiere original mix remaster remastered remasterizado best quality high album single oficial clipe offizielles musikvideo clip "
            "officiel movie film monstercat music lyricvideo audio only stream on screen mp3 flac wav kbps the track from song theme hour loop".split())
WEAK = set("with and full version no new original the track from music song theme on only single album sub english m v best high quality mix free clean color now out hour loop release".split())
TAIL = re.compile(r"(?<=\S)\s+(?:official\s+)?(?:(?:music|lyrics?)\s+video|video\s*clip|m/v|mv|visuali[sz]er|lyrics|with lyrics|official(?:\s+(?:video|audio|mv))?|hd|hq|4k|8k|full hd|audio|\d{2,4}\s?kbps|1080p|720p)$", re.I)
FEAT = re.compile(r"\s*[(\[]\s*(?:ft\.?|feat\.?|featuring|with|w/|prod\.?(?:uced)?(?: by)?)\s+[^)\]]*[)\]]|\s+(?:ft\.?|feat\.?|featuring|prod\.?(?: by)?)\s+[^(\[]*", re.I)
BRACKET = re.compile(r"\s*[(\[]([^()\[\]]*)[)\]]")
SITE = r"(?:[\w-]+\.)+(?:com|net|org|io|cc|pm|me|to|cm|so|gg|is|app|guru|dev|nu|li|biz|tools|mobi|ru)"
NOBODY = re.compile(r"(?:unknown|various|diverse|\[?unknown)?\s*(?:artists?|interpret|album)\]?|<unknown>|unknown|n/?a|none|various|va|\d{1,3}", re.I)
NOTHING = re.compile(r"(?:audio|track|titel|piste|pista)[\s_-]*\d*|untitled|unknown|video ?playback|\d{1,3}|audio ?file|recording[\s\d]*|new recording[\s\d]*", re.I)
# what makes it another recording
KINDS = dict(remix=r"remix(?:ed)?|rmx|bootleg|flip|rework|vip|mashup|edit(?!ion)(?<!radio edit)", live=r"live|unplugged|concert", acoustic=r"acoustic|piano version|stripped",
             instrumental=r"instrumental|karaoke|backing track|off vocal|minus one", cover=r"covers?|tribute|originally performed|in the style of|made famous|lullaby|8.?bit|chiptune|metal version|reimagined",
             fast=r"nightcore|sped.?up|speed.?up|spedup", slow=r"slowed|daycore|reverb|chopped", short=r"tv.?size|tv.?ver(?:sion)?\.?|short ver(?:sion)?\.?|game ver(?:sion)?\.?|cut ver(?:sion)?\.?", long=r"extended")
KINDS = {k: re.compile(rf"(?<!\w)(?:{v})(?!\w)", re.I) for k, v in KINDS.items()}


def normal(text):
    """Small letters and digits only, so that spelling differences don't matter."""
    text = re.sub(r"(?<=\w)\$|\$(?=\w)", "s", text.translate(WIDE)).replace("&", " and ")
    text = "".join(c for c in unicodedata.normalize("NFKD", text).casefold() if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", re.sub(r"['’‘`´.]", "", text)))


def alike(a, b):
    a, b = normal(a), normal(b)
    if not a or not b:
        return 0.0
    return max(SequenceMatcher(None, a, b).ratio(), SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio(),
               SequenceMatcher(None, " ".join(sorted(a.split())), " ".join(sorted(b.split()))).ratio())


def people(artist):
    """Everyone in "A, B & C feat. D"; the whole first, since "Simon & Garfunkel" are one."""
    return [artist] + [p for p in re.split(r"\s*(?:,|;|/|、|\+|&)\s*|\s+(?:x|×|and|vs\.?|with|ft\.?|feat\.?|featuring)\s+", artist, flags=re.I) if normal(p)]


def same_people(a, b):
    return max((alike(x, y) for x in people(a) for y in people(b)), default=0.0)


def kinds(title):
    """Which other recording a title says it is, such as a remix. Only what stands in brackets or after a dash counts, or at the end."""
    bare, rest = plain(title), " ".join(BRACKET.findall(title)) + " " + " ".join(DASH.split(title)[1:])
    return {k for k, r in KINDS.items() if r.search(rest) or re.search(rf"\s{r.pattern}$", bare, re.I) or k == "fast" and r.search(title)}


def plain(title):
    """Without anything in brackets or after a dash."""
    return BRACKET.sub("", DASH.split(title)[0]).strip() or title


def decor(text):
    """If these words are only decoration, such as "Official 4K Video"."""
    w = re.findall(r"[\w.]+", text.casefold().replace("m/v", "mv").replace("kbps", " kbps"))
    known = [x for x in w if x.strip(".") in DECOR or re.fullmatch(r"(?:19|20)\d\d|\d{2,3}k?", x)]
    return not w or len(known) == len(w) and any(x.strip(".") not in WEAK for x in w) or " ".join(w) in ("full version", "original mix", "original version", "original", "full", "new")


def tidy(text):
    """A file name or video title without the marks of the site or program it came from."""
    t = unicodedata.normalize("NFC", text).translate(WIDE).replace("_", " ").replace("%20", " ")
    t = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]", "", t)
    t = re.sub(rf"^\s*\[?\s*(?:{SITE}|y2mate|yt1s|ytmp3|x2mate|snaptube|spotdown\w*|spotifydown)\s*\]?\s*[-–:]*\s*(?=\S)", "", t, flags=re.I)
    t = re.sub(rf"\s*[(\[]?\s*(?:www\.)?{SITE}\s*[)\]]?\s*$|\s*[(\[]\s*{SITE}\s*[)\]]", "", t, flags=re.I) or t
    t = re.sub(r"[-\s]\d{2,3}k(?:bps)?-\d{6,}$", "", t)
    t = re.sub(r"\s*\[(?=[\w-]*[\d-]|[a-z]+[A-Z]|[A-Z]+[a-z]+[A-Z])[\w-]{11}\]\s*$", "", t)
    t = re.sub(r"(?<=\S)-(?=[\w-]*\d)(?=[\w-]*[a-z])(?=[\w-]*[A-Z])[\w-]{11}$", "", t)
    t = re.sub(r"\s*(?:\(\d{1,2}\)|[-–]\s*(?:copy|kopie|copie)(?:\s*\(\d+\))?)\s*$", "", t, flags=re.I) or t
    t = re.sub(r"[\s(\[]+\d{2,4}\s?kbps[)\]]?\s*$", "", t, flags=re.I)
    t = re.sub(r"^\s*(?:\d{1,2}-\d{2}\s+|\d{1,3}\s*[-.)]\s*|0\d\s+)(?=[^\W\d_]|['\"“「『(\[])", "", t)
    return " ".join(t.split()).strip(" -–—|·•")


def title_of(text):
    """A song's name without decoration and guests. What makes it another recording stays."""
    t = BRACKET.sub(lambda m: "" if decor(m[1]) else m[0], FEAT.sub("", text))
    for _ in range(4):
        t, n = TAIL.subn("", t.strip())
        if not n:
            break
    return " ".join(t.split()).strip(" -–—|·•,:") or " ".join(text.split())


def artist_of(text):
    t = BRACKET.sub(lambda m: "" if decor(m[1]) else m[0], FEAT.sub("", text))
    t = " ".join(t.split()).strip(" -–—|·•,:\"“”")
    return "" if NOBODY.fullmatch(t) else t


def channel_of(text):
    """Who a YouTube channel belongs to."""
    t = re.sub(r"\s*-\s*Topic$", "", (text or "").strip())
    if t.upper().endswith("VEVO") and len(t) > 4:
        t = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t[:-4].strip())
    return re.sub(r"\s+(?:official(?: (?:youtube )?channel)?|music|channel|tv|oficial)$", "", t, flags=re.I).strip()


def guesses(text, channel="", artist=""):
    """[(title, artist)], the likeliest first. `artist` is known from a tag; `channel` is only who put the video up."""
    artist, channel, whole = artist_of(artist or ""), channel_of(channel), tidy(text)
    out = []

    def add(title, who=""):
        title, who = title_of(title), artist_of(who)
        if normal(title) and not decor(title) and (title, who) not in out:
            out.append((title, who))

    parts = [p for p in re.split(r"\s*(?:\||(?<=\s)//+(?=\s)|(?<=\s)[•·](?=\s))\s*", whole) if normal(p) and not decor(p)] or [whole]
    main = next((p for p in parts if DASH.search(p)), next((p for p in parts if QUOTED.match(p)), parts[0]))
    cut = [p for p in DASH.split(main) if normal(p)]
    for i in range(len(cut) - 1, 1, -1):  # "Artist - Song - Live" is a song and what kind it is
        if decor(cut[i]):
            del cut[i]
        elif kinds(f"x ({cut[i]})") and not (i == len(cut) - 1 and artist and alike(cut[i], artist) > .8):
            cut[i - 1:i + 1] = [f"{cut[i - 1]} ({cut[i]})"]
    cut = [p for p in cut if not re.fullmatch(r"\d{1,3}", p)] or cut
    if len(cut) == 2 and decor(cut[1]):
        cut = cut[:1]
    if artist:
        rest = [p for p in cut if same_people(p, artist) < .85]
        add(rest[-1] if len(cut) > 1 and rest else whole, artist)
    if len(cut) > 1:
        a, b = cut[0], cut[-1]
        q = QUOTED.match(b)
        b = next(filter(None, q.groups()[1:4])) + (q[5] if kinds("x " + q[5]) else "") if q and not normal(q[1]) else b
        if channel and same_people(b, channel) > max(.85, same_people(a, channel)):
            a, b = b, a
        add(b, a)
        add(a, b)
        if len(cut) > 2:
            add(cut[1], cut[0])
            add(cut[0], cut[1])
    else:
        one = cut[0] if cut else whole
        if (q := QUOTED.match(one)) and (normal(q[1]) or normal(q[5]) == "" or decor(q[5])):
            add(next(filter(None, q.groups()[1:4])) + (q[5] if kinds("x " + q[5]) else ""), q[1] or channel)
        if (m := re.fullmatch(r"(.+\S)\s+by\s+(\S.*)", title_of(one), re.I)):
            add(m[1], m[2])
        if len(parts) > 1:
            other = next(p for p in parts + [parts[-1]] if p != main or p is parts[-1])
            if other != main:
                add(main, other)
        if len(loose := [p for p in LOOSE.split(one) if normal(p)]) == 2:
            add(loose[1], loose[0])
        elif " " not in text.strip() and one.count("-") == 1:
            a, b = one.split("-")
            add(b, a)
        add(re.sub(r"(?<=\w)-(?=\w)", " ", one) if one.count("-") > 1 and not re.search(r"\w-\w+.*\s", one) else one, channel)
    if len(cut) < 2:
        add(whole, "")
    return out[:6] or [(whole or text, artist or channel)]
