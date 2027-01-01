package uk.co.beatvault.bsgen2;

import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.zip.GZIPInputStream;

/** Unpacks the small Linux that linux.py packed: a tar of folders and files, with the links last. */
final class Unpack {
    interface Told { void at(long bytes); }

    private static int fill(InputStream in, byte[] b, int n) throws IOException {
        int have = 0;
        while (have < n) {
            int k = in.read(b, have, n - have);
            if (k < 0) break;
            have += k;
        }
        return have;
    }

    private static String text(byte[] h, int at, int n) throws IOException {
        int end = at;
        while (end < at + n && h[end] != 0) end++;
        return new String(h, at, end - at, "UTF-8");
    }

    static void tar(InputStream raw, File to, Told told) throws IOException, ErrnoException {
        InputStream in = new BufferedInputStream(new GZIPInputStream(raw, 1 << 16), 1 << 16);
        byte[] h = new byte[512], b = new byte[1 << 16];
        long total = 0, said = 0;
        String longName = null, longLink = null;
        while (fill(in, h, 512) == 512 && h[0] != 0) {
            String size = text(h, 124, 12).trim(), prefix = text(h, 345, 155), name = text(h, 0, 100), link = text(h, 157, 100);
            long left = size.isEmpty() ? 0 : Long.parseLong(size, 8);
            int pad = (int) ((512 - left % 512) % 512);
            char kind = (char) h[156];
            if (kind == 'L' || kind == 'K') {  // a name longer than 100 letters comes as an entry of its own
                byte[] n = new byte[(int) left];
                fill(in, n, n.length);
                fill(in, h, pad);
                if (kind == 'L') longName = text(n, 0, n.length); else longLink = text(n, 0, n.length);
                continue;
            }
            if (!prefix.isEmpty()) name = prefix + "/" + name;
            if (longName != null) name = longName;
            if (longLink != null) link = longLink;
            longName = longLink = null;
            if (name.startsWith("/") || ("/" + name + "/").contains("/../")) throw new IOException("bad name " + name);
            File f = new File(to, name);
            int mode = Integer.parseInt(text(h, 100, 8).trim(), 8) & 0755;
            if (kind == '5') {
                f.mkdirs();
                Os.chmod(f.getPath(), mode | 0700);
            } else if (kind == '2') {
                f.getParentFile().mkdirs();
                Os.symlink(link, f.getPath());
            } else {
                f.getParentFile().mkdirs();
                try (OutputStream out = new FileOutputStream(f)) {
                    while (left > 0) {
                        int k = in.read(b, 0, (int) Math.min(b.length, left));
                        if (k < 0) throw new IOException("the archive ends too early");
                        out.write(b, 0, k);
                        left -= k;
                        total += k;
                        if (total - said > 2000000) told.at(said = total);
                    }
                }
                Os.chmod(f.getPath(), mode | 0600);
                fill(in, h, pad);
            }
        }
    }

    /** Deletes a folder without ever following a link out of it. */
    static void delete(File f) {
        try {
            if (OsConstants.S_ISDIR(Os.lstat(f.getPath()).st_mode)) {
                File[] in = f.listFiles();
                if (in != null) for (File x : in) delete(x);
            }
        } catch (ErrnoException e) {
            return;
        }
        f.delete();
    }
}
