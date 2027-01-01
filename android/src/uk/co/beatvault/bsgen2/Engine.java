package uk.co.beatvault.bsgen2;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.os.Environment;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.util.Log;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.FileWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.InetAddress;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONException;
import org.json.JSONObject;

/** Runs the scripts: unpacks the small Linux once, starts Python in it, and ends all of it when the app is closed. */
public class Engine extends Service {
    interface Screen { void show(JSONObject what); }

    static Engine now;
    static Screen screen;
    static JSONObject last;
    private static final Handler ui = new Handler(Looper.getMainLooper());

    private static volatile Process before;  // the scripts of a window that was just closed

    private Process process;
    private Thread worker;
    private volatile boolean closing;
    private PowerManager.WakeLock awake;

    static File log(Context c) { return new File(c.getFilesDir(), "log.txt"); }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public void onCreate() {
        now = this;
        NotificationManager m = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        m.createNotificationChannel(new NotificationChannel("run", "BSGen 2 is running", NotificationManager.IMPORTANCE_LOW));
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, Main.class), PendingIntent.FLAG_IMMUTABLE);
        startForeground(1, new Notification.Builder(this, "run").setSmallIcon(R.drawable.note).setContentTitle("BSGen 2 is running")
                .setContentText("Close its window to stop it").setContentIntent(open).setOngoing(true).build());
        awake = ((PowerManager) getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "bsgen2:map");
        awake.setReferenceCounted(false);
    }

    @Override public int onStartCommand(Intent i, int flags, int id) {
        if (worker == null || !worker.isAlive()) {
            last = null;
            worker = new Thread(new Runnable() { @Override public void run() { work(); } }, "engine");
            worker.start();
        }
        return START_NOT_STICKY;
    }

    /** The window was closed or swiped away. */
    @Override public void onTaskRemoved(Intent i) { stopSelf(); }

    @Override public void onDestroy() {
        closing = true;
        now = null;
        last = null;
        if (awake.isHeld()) awake.release();
        Process p = process;
        if (p != null) {
            try { p.getOutputStream().close(); } catch (IOException e) { /* it's gone already */ }  // boot.py then ends everything it started
            before = p;
            end(p);
        }
        stopForeground(true);
    }

    /** Gives the scripts a moment to end by themselves, then ends whatever is left of them. */
    private static void end(final Process p) {
        new Thread(new Runnable() { @Override public void run() {
            try {
                if (p.waitFor(4, TimeUnit.SECONDS)) return;
            } catch (InterruptedException e) { /* then right away */ }
            Matcher m = Pattern.compile("pid=(\\d+)").matcher(p.toString());
            List<Integer> all = new ArrayList<>();
            if (m.find()) all.add(Integer.parseInt(m.group(1)));
            for (int i = 0; i < all.size(); i++) for (int[] x : family()) if (x[1] == all.get(i)) all.add(x[0]);
            for (int pid : all) {
                try { Os.kill(pid, OsConstants.SIGKILL); } catch (ErrnoException e) { /* it's gone already */ }
            }
            Log.i("BSGen2", "ended " + all.size() + " programs");
        } }, "end").start();
    }

    /** {program, the one that started it} of everything that runs in this app. */
    private static List<int[]> family() {
        List<int[]> out = new ArrayList<>();
        String[] all = new File("/proc").list();
        if (all != null) for (String n : all) {
            if (!n.matches("\\d+")) continue;
            try (BufferedReader r = new BufferedReader(new FileReader("/proc/" + n + "/stat"))) {
                String line = r.readLine();
                out.add(new int[] {Integer.parseInt(n), Integer.parseInt(line.substring(line.lastIndexOf(')') + 2).split(" ")[1])});
            } catch (IOException | RuntimeException e) { /* another app's, or gone */ }
        }
        return out;
    }

    private void tell(final JSONObject o) {
        ui.post(new Runnable() { @Override public void run() {
            if (closing) return;
            if (o.has("error") || o.has("ready")) Log.i("BSGen2", o.toString());
            if (!o.has("busy")) last = o;  // what a page that is made again starts with
            if (o.has("busy")) {
                if (o.optBoolean("busy")) awake.acquire(6 * 3600 * 1000L); else if (awake.isHeld()) awake.release();
            } else if (screen != null) screen.show(o);
        } });
    }

    private void tell(Object... pairs) {
        try {
            JSONObject o = new JSONObject();
            for (int i = 0; i < pairs.length; i += 2) o.put((String) pairs[i], pairs[i + 1]);
            tell(o);
        } catch (JSONException e) { throw new IllegalStateException(e); }
    }

    private void work() {
        try {
            File files = getFilesDir(), linux = new File(files, "linux"), home = new File(files, "home"), tmp = new File(files, "tmp");
            Process old = before;
            if (old != null) old.waitFor(10, TimeUnit.SECONDS);  // it still has the port
            unpack(files, linux);
            Unpack.delete(tmp);
            home.mkdirs();
            tmp.mkdirs();
            dns(new File(linux, "etc/resolv.conf"));
            String libs = getApplicationInfo().nativeLibraryDir;
            List<String> cmd = new ArrayList<>(Arrays.asList(libs + "/libproot.so", "--kill-on-exit", "--link2symlink", "-r", linux.getPath(), "-b", "/dev", "-b", "/proc", "-b", "/sys",
                    "-b", home + ":/home/bsgen", "-b", tmp + ":/tmp", "-b", tmp + ":/dev/shm"));
            File shared = Environment.getExternalStorageDirectory();
            if (shared != null && shared.canRead()) cmd.addAll(Arrays.asList("-b", shared + ":/sdcard"));
            cmd.addAll(Arrays.asList("-w", "/home/bsgen", "/opt/python/bin/python3", "-u", "/opt/bsgen/boot.py"));
            ProcessBuilder b = new ProcessBuilder(cmd).redirectErrorStream(true).directory(files);
            Map<String, String> env = b.environment();
            env.clear();
            env.put("PROOT_LOADER", libs + "/libloader.so");
            env.put("PROOT_TMP_DIR", tmp.getPath());
            env.put("HOME", "/home/bsgen");
            env.put("USER", "bsgen");
            env.put("LOGNAME", "bsgen");
            env.put("PATH", "/opt/python/bin:/usr/bin:/bin");
            env.put("TMPDIR", "/tmp");
            env.put("LANG", "C.UTF-8");
            env.put("TZ", java.util.TimeZone.getDefault().getID());
            env.put("BSGEN2_APK", getPackageManager().getPackageInfo(getPackageName(), 0).versionName);
            if (closing) return;
            process = b.start();
            if (closing) { end(process); return; }
            boolean said = false;
            try (FileWriter out = new FileWriter(log(this)); BufferedReader in = new BufferedReader(new InputStreamReader(process.getInputStream(), "UTF-8"))) {
                for (String line; (line = in.readLine()) != null; ) {
                    if (line.startsWith("@@")) {
                        try {
                            JSONObject o = new JSONObject(line.substring(2));
                            said |= o.has("error");
                            tell(o);
                            if (!o.has("error")) continue;
                        } catch (JSONException e) { /* then it's just text */ }
                    }
                    out.write(line + "\n");
                    out.flush();
                }
            }
            int code = process.waitFor();
            Log.i("BSGen2", "the scripts ended: " + code);
            if (!said) tell("error", "BSGen 2 stopped by itself (" + code + "). The log says more.");
        } catch (Exception e) {
            if (!closing) tell("error", "BSGen 2 couldn't start: " + e.getMessage());
        } finally {
            process = null;
        }
    }

    private void unpack(File files, File linux) throws Exception {
        String want = String.valueOf(getPackageManager().getPackageInfo(getPackageName(), 0).getLongVersionCode());
        File mark = new File(files, "linux.version");
        if (linux.isDirectory() && mark.exists() && want.equals(new BufferedReader(new FileReader(mark)).readLine())) return;
        tell("step", "linux", "text", "Unpacking", "part", 0);
        mark.delete();
        Unpack.delete(linux);
        Unpack.tar(getAssets().open("linux.bin"), linux, new Unpack.Told() {
            @Override public void at(long bytes) { tell("step", "linux", "text", "Unpacking", "part", Math.min(1.0, bytes / 160e6)); }
        });
        try (FileWriter w = new FileWriter(mark)) { w.write(want + "\n"); }
    }

    /** Linux programs don't know Android's way of finding addresses, so they get this network's servers. */
    private void dns(File to) throws IOException {
        StringBuilder s = new StringBuilder();
        ConnectivityManager c = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
        Network n = c.getActiveNetwork();
        LinkProperties p = n == null ? null : c.getLinkProperties(n);
        if (p != null) for (InetAddress a : p.getDnsServers()) s.append("nameserver ").append(a.getHostAddress().split("%")[0]).append("\n");
        s.append("nameserver 1.1.1.1\nnameserver 8.8.8.8\n");
        try (FileOutputStream o = new FileOutputStream(to)) { o.write(s.toString().getBytes("UTF-8")); }
    }
}
