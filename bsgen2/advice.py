"""How many more tries to give a model that isn't clearly better than the original yet.

The test gives how much closer to people the model came, and how much closer it would have to be before luck is ruled out. A try that
came out ahead is where the next one starts, and each is taken to bring about 0.6 of what the one before did. That is a rule of thumb, not a promise.
"""
FADES = 0.6
MARGIN = 1.2  # tests of extra tries are harder to pass (see train_more in the server)
MOST = 5


def retries(got, gone=0, maps=0):
    """{tries, near, why, tip} for what bsgen2.check found, or None when there is nothing to retry. `near`: the part of the way to a clear
    win, from 0 to 1. `gone`: extra tries already made in the last run. `maps`: how many there are to learn from."""
    word = (got or {}).get("verdict")
    if word not in ("same", "worse", "unsure"):
        return None
    tip = "maps" if maps < 3000 else "longer"
    if word == "unsure" or "change" not in got:
        return dict(tries=0, near=None, why="unsure", tip="maps")
    ahead, needed = -got["change"]["mean"], got["change"]["high"] - got["change"]["mean"]
    near = max(min(ahead / needed, 0.99), 0.0) if needed > 0 else 0.0
    if word == "worse" or near <= 0:  # the next try starts from the original again, so more of the same is just another throw
        return dict(tries=1, near=0.0, why=word if word == "worse" else "level", tip=tip)
    total, tries = near, 0
    while total < MARGIN and tries < MOST:
        tries += 1
        total += near * FADES ** tries
    if total < MARGIN:
        return dict(tries=2 if gone < 3 else 1, near=round(near, 2), why="far", tip=tip)
    return dict(tries=tries if gone < 3 else min(tries, 2), near=round(near, 2), why="close", tip=None)
