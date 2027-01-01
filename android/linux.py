"""Packs the small Linux of the Quest app: Ubuntu's base system and Python for ARM, as one archive. python linux.py base.tar.gz python.tar.gz out.tar.gz files...
Android can't make hard links, so those become ordinary links. Links come last, so that nothing is ever written through one."""
import io
import posixpath
import sys
import tarfile

DROP = ("etc/hosts/", "etc/resolv.conf/", "usr/share/man/", "usr/share/locale/", "usr/share/info/", "usr/share/bash-completion/", "usr/lib/systemd/", "var/lib/apt/lists/", "var/cache/", "dev/", "proc/", "sys/",
        "opt/python/include/", "opt/python/share/", "opt/python/lib/tcl", "opt/python/lib/tk", "opt/python/lib/itcl", "opt/python/lib/thread", "opt/python/lib/libtcl", "opt/python/lib/libtk",
        *(f"opt/python/lib/python3.12/{x}" for x in ("test/", "idlelib/", "tkinter/", "turtledemo/", "lib2to3/", "lib-dynload/_tkinter", "config-3.12")))


def main(base, python, out, *extra):
    files, links = [], []
    with tarfile.open(base) as a, tarfile.open(python) as b, tarfile.open(out, "w:gz", compresslevel=9) as to:
        for src, under in ((a, ""), (b, "opt/")):
            for m in src:
                name = posixpath.normpath(under + m.name)
                if name == "." or name.startswith(("/", "..")) or (name + "/").startswith(DROP) or not (m.isfile() or m.isdir() or m.issym() or m.islnk()):
                    continue
                target = m.linkname
                if m.islnk():
                    target = posixpath.relpath(posixpath.normpath(under + m.linkname), posixpath.dirname(name))
                n = tarfile.TarInfo(name)
                n.mode, n.mtime = (m.mode | 0o600 | (0o100 if m.isdir() else 0)) & 0o755, 0
                if m.issym() or m.islnk():
                    n.type, n.linkname = tarfile.SYMTYPE, target
                    links.append(n)
                elif m.isdir():
                    n.type = tarfile.DIRTYPE
                    to.addfile(n)
                else:
                    n.size = m.size
                    to.addfile(n, src.extractfile(m))
                files.append(n.size)
        for d in ("dev", "proc", "sys", "tmp", "home/bsgen", "sdcard", "opt/bsgen"):
            n = tarfile.TarInfo(d)
            n.type, n.mode = tarfile.DIRTYPE, 0o755
            to.addfile(n)
        texts = {"etc/hosts": b"127.0.0.1 localhost\n::1 localhost\n", "etc/resolv.conf": b"nameserver 1.1.1.1\nnameserver 8.8.8.8\n"}  # the app writes the network's own over it
        for name, data in [*texts.items(), *(("opt/bsgen/" + posixpath.basename(f), open(f, "rb").read()) for f in extra)]:
            n = tarfile.TarInfo(name)
            n.size, n.mode = len(data), 0o644
            to.addfile(n, io.BytesIO(data))
        for n in links:
            to.addfile(n)
    print(len(files), "files,", sum(files) // 1_000_000, "MB,", len(links), "links")


main(*sys.argv[1:])
