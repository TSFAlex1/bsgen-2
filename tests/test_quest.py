"""What runs inside the Quest app, as far as an ordinary computer can show it."""
import io
import json
import os
import signal
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pytest

from bsgen2 import options, quest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(os.name == "nt", reason="the headset runs Linux")


def told(capsys):
    return [json.loads(x[2:]) for x in capsys.readouterr().out.splitlines() if x.startswith("@@")]


def pip(tmp_path, monkeypatch, lines, code=0):
    """Something in place of .venv's Python that says what pip would."""
    p = tmp_path / ".venv/bin/python"
    p.parent.mkdir(parents=True)
    p.write_text("#!/bin/sh\necho \"$@\" >> " + str(tmp_path / "asked") + "\ncat <<'X'\n" + "\n".join(lines) + f"\nX\nexit {code}\n")
    p.chmod(0o755)
    (tmp_path / "requirements.txt").write_text("numpy\n")
    own = tmp_path / ".venv/lib/python3.12/site-packages/pip-26.dist-info/RECORD"
    own.parent.mkdir(parents=True)
    own.write_text("")
    for k, v in dict(ROOT=tmp_path, VENV=tmp_path / ".venv", PY=p, STAMP=tmp_path / ".venv/ready.txt", ROOM=0).items():
        monkeypatch.setattr(quest, k, v)


def test_setup_shows_how_far_it_is_and_happens_once(tmp_path, monkeypatch, capsys):
    pip(tmp_path, monkeypatch, ["Collecting torch", "Progress 0 of 200000000", "Progress 200000000 of 200000000", "Installing collected packages: torch"])
    quest.setup()
    got = told(capsys)
    assert all(x["step"] == "packages" and 0 <= x.get("part", 0) <= 1 for x in got) and got[-1]["part"] == .92
    asked = (tmp_path / "asked").read_text().splitlines()
    assert len(asked) == 2 and "whl/cpu" in asked[0] and "requirements.txt" in asked[1]  # never the PyTorch for server graphics cards
    quest.setup()
    assert len((tmp_path / "asked").read_text().splitlines()) == 2 and not told(capsys)


def test_setup_says_what_went_wrong_and_tries_again(tmp_path, monkeypatch, capsys):
    pip(tmp_path, monkeypatch, ["ERROR: No matching distribution found for torch", "a last line"], 1)
    with pytest.raises(quest.Sorry, match="Wi-Fi.*No matching distribution"):
        quest.setup()
    assert not quest.STAMP.exists()
    monkeypatch.setattr(quest, "ROOM", 10 ** 18)
    with pytest.raises(quest.Sorry, match="free space"):
        quest.setup()


def test_closing_the_window_ends_everything(tmp_path):
    home, app = tmp_path / "home", tmp_path / "home/bsgen-2"
    (app / "bsgen2").mkdir(parents=True)
    (app / "launch.py").write_text("")
    (app / "installed.json").write_text("{}")
    (app / "bsgen2/quest.py").write_text("import subprocess, sys\np = subprocess.Popen([sys.executable, '-c', 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)'])\n"
                                         "print('child', p.pid, flush=True)\np.wait()\n")
    p = subprocess.Popen([sys.executable, str(ROOT / "android/linux/boot.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=dict(os.environ, HOME=str(home)))
    child = int(p.stdout.readline().split()[1])
    time.sleep(.3)
    assert p.poll() is None
    p.stdin.close()
    assert p.wait(10) == -signal.SIGKILL
    for _ in range(40):
        if not Path(f"/proc/{child}").exists() or Path(f"/proc/{child}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z":
            break
        time.sleep(.1)
    else:
        os.kill(child, signal.SIGKILL)
        raise AssertionError("still running")


@pytest.mark.parametrize("left", [["launch.py", "bsgen2/quest.py"], ["launch.py", "bsgen2/quest.py", "installed.json", "replaced/launch.py"], ["installed.json"], []])
def test_a_download_that_was_cut_off_is_done_again(tmp_path, left):
    """The window can be closed at any moment, and half an app would never start."""
    app, boot = tmp_path / "home/bsgen-2", tmp_path / "boot"
    boot.mkdir()
    for n in left:
        (app / n).parent.mkdir(parents=True, exist_ok=True)
        (app / n).write_text("{}" if n.endswith("json") else "print('old')")
    (boot / "boot.py").write_text((ROOT / "android/linux/boot.py").read_text())
    (boot / "getapp.py").write_text("def update(root, say, repair):\n    assert repair\n    (root / 'bsgen2').mkdir(parents=True, exist_ok=True)\n    (root / 'bsgen2/quest.py').write_text('print(\"new\")')\n")
    p = subprocess.Popen([sys.executable, str(boot / "boot.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=dict(os.environ, HOME=str(tmp_path / "home")))
    out = p.stdout.read()
    p.stdin.close()
    p.wait(10)
    assert "new" in out and "old" not in out


def test_packages_that_were_cut_off_are_installed_again(tmp_path, monkeypatch, capsys):
    pip(tmp_path, monkeypatch, [])
    site = next((tmp_path / ".venv/lib").glob("python*/site-packages"))
    for n in ("half-1.dist-info/METADATA", "whole-1.dist-info/METADATA", "whole-1.dist-info/RECORD"):
        (site / n).parent.mkdir(exist_ok=True)
        (site / n).write_text("")
    quest.setup()
    assert not (site / "half-1.dist-info").exists() and (site / "whole-1.dist-info").exists()
    quest.STAMP.unlink()
    (site / "pip-26.dist-info/RECORD").unlink()  # pip itself wasn't finished
    made = []
    monkeypatch.setattr(quest.subprocess, "run", lambda cmd, **k: made.append(cmd))
    quest.setup()
    assert made == [[sys.executable, "-m", "venv", "--clear", str(tmp_path / ".venv")]]


def test_linux_is_packed_for_android(tmp_path):
    def tar(name, rows):
        with tarfile.open(tmp_path / name, "w:gz") as t:
            for path, kind, what in rows:
                n = tarfile.TarInfo(path)
                n.type, n.mode = kind, 0o555
                if kind == tarfile.REGTYPE:
                    n.size = len(what)
                    t.addfile(n, io.BytesIO(what))
                else:
                    n.linkname = what
                    t.addfile(n)
    tar("base.tgz", [("bin", tarfile.SYMTYPE, "usr/bin"), ("usr/bin/perl", tarfile.REGTYPE, b"p"), ("usr/bin/perl5", tarfile.LNKTYPE, "usr/bin/perl"), ("etc/hosts", tarfile.REGTYPE, b""), ("dev/null", tarfile.CHRTYPE, ""),
                     ("../out", tarfile.REGTYPE, b"x")])
    tar("py.tgz", [("python/bin/python3", tarfile.REGTYPE, b"py"), ("python/lib/python3.12/test/x.py", tarfile.REGTYPE, b"")])
    (tmp_path / "boot.py").write_text("hi")
    subprocess.run([sys.executable, str(ROOT / "android/linux.py"), *(str(tmp_path / x) for x in ("base.tgz", "py.tgz", "out.tgz", "boot.py"))], check=True, capture_output=True)
    with tarfile.open(tmp_path / "out.tgz") as t:
        m = {x.name: x for x in t}
        order = [x.issym() for x in t]
        hosts = t.extractfile("etc/hosts").read()
    assert order == sorted(order) and not any(x.islnk() for x in m.values())  # links last, and no hard ones
    assert m["usr/bin/perl5"].linkname == "perl" and m["bin"].linkname == "usr/bin" and b"localhost" in hosts
    assert "opt/bsgen/boot.py" in m and "opt/python/bin/python3" in m and not {"dev/null", "../out", "opt/python/lib/python3.12/test/x.py"} & set(m)
    assert m["usr/bin/perl"].mode & 0o200  # or Android couldn't delete it again


def test_the_games_folder_in_the_headset(monkeypatch):
    there = "/sdcard/ModData/com.beatgames.beatsaber/Mods/SongCore/CustomLevels"
    monkeypatch.setattr(options.Path, "is_dir", lambda p: str(p) == there)
    monkeypatch.delenv("BSGEN2_QUEST", raising=False)
    assert there not in options.find_game()
    monkeypatch.setenv("BSGEN2_QUEST", "1")
    assert options.find_game() == [there]
