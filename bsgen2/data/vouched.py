"""Which mappers BeatSaver has verified and which maps its curators picked. The list of all maps doesn't say, so both are looked up here
and come with the app as vouched.npz.

    python -m bsgen2.data.vouched
"""
import argparse
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .. import paths
from . import catalog

FILE = Path(__file__).resolve().parent.parent / "vouched.npz"


def verified(ids):
    """Those of these uploader ids that BeatSaver marks as verified mappers."""
    ids = sorted(set(map(int, ids)))
    ask = lambda part: catalog.get_json(f"{catalog.API}/users/ids/{','.join(map(str, part))}")
    out = []
    with ThreadPoolExecutor(3) as ex:
        for got in ex.map(ask, [ids[i:i + 50] for i in range(0, len(ids), 50)]):
            out += [u["id"] for u in (got.values() if isinstance(got, dict) else got) if u.get("verifiedMapper")]
    return sorted(out)


def curated():
    """The ids of every curated map from before the test maps start."""
    def ask(page):
        q = urllib.parse.urlencode(dict(sortOrder="Latest", curated="true", pageSize=100, to=catalog.UNSEEN_FROM))
        return catalog.get_json(f"{catalog.API}/search/text/{page}?{q}")
    first = ask(0)
    pages = -(-first["info"]["total"] // 100)
    out = {int(d["id"], 16) for d in first["docs"]}
    with ThreadPoolExecutor(3) as ex:
        for got in ex.map(ask, range(1, pages + 1)):
            out |= {int(d["id"], 16) for d in got["docs"]}
    return sorted(out), first["info"]["total"]


def main():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    import pandas as pd
    with ThreadPoolExecutor(2) as ex:
        a = ex.submit(verified, pd.read_parquet(catalog.snapshot(paths.DATA), columns=["uploader_id"]).uploader_id)
        maps, total = curated()
        people = a.result()
    np.savez_compressed(FILE, mappers=np.array(people, np.int64), maps=np.array(maps, np.int64))
    print(f"{len(people)} verified mappers, {len(maps)} of {total} curated maps, {FILE.stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
