"""Writes pages/settings.json from a copy of the app, so that the lists of settings match it.

    python export.py path/to/bsgen-2
"""
import json
import re
import subprocess
import sys
from pathlib import Path

app, here = Path(sys.argv[1]).resolve(), Path(__file__).parent
sys.path.insert(0, str(app))
from bsgen2 import settings  # noqa: E402

plain = lambda x: json.loads(json.dumps(x, default=str))
js = (app / "bsgen2/web/js/prefs.js").read_text(encoding="utf-8")
part = js[js.index("export const GROUPS"):]
part = part[:part.index("\n];") + 3].replace("export const GROUPS", "const GROUPS")
seg = re.search(r"^.*\bseg = .*$", js, re.M).group(0).replace("export ", "")
code = f"{seg}\n{part}\nconsole.log(JSON.stringify(GROUPS))"
prefs = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
for g in prefs:
    for i in g["items"]:
        if i["key"] == "bl_id":
            i["default"] = ""
(here / "pages/settings.json").write_text(json.dumps(dict(studio=plain(settings.GROUPS), app=prefs), indent=1, ensure_ascii=False), encoding="utf-8")
