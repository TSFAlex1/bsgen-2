"""Puts the app's copy of BeatLeader's replayer on the website, in site/player. Run it again after scripts/bundle_replayer.py.

The files are the same ones; only the page also says who the bot is, because BeatLeader has no profile to show for it, and which
settings to start with. It has no start page there, only the map it was opened with.
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bsgen2 import relay  # noqa: E402

OUT = ROOT / "site/player"
if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(relay.HERE, OUT, ignore=lambda _, names: [n for n in names if relay.only_editor(n)])  # the website has no use for the map editor
page = OUT / "index.html"
page.write_text(page.read_text(encoding="utf-8").replace("<head>", "<head>" + relay.head() + relay.NOTHING, 1), encoding="utf-8")
with open(OUT / "SOURCE.md", "a", encoding="utf-8") as f:
    f.write("On the website, scripts/site_replayer.py also adds to index.html the bot's name and picture, the settings it starts with (bsgen2/viewer_settings.json), and that it has no start page.\n")
print(sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) // 1000000, "MB in", OUT)
