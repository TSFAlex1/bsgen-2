package uk.co.beatvault.bsgen2;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.os.Message;
import android.util.Base64;
import android.view.View;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.net.HttpURLConnection;
import java.net.URL;
import org.json.JSONObject;

/** The window: a loading screen first, then BSGen 2's own page. */
public class Main extends Activity implements Engine.Screen {
    private static final String LOADING = "file:///android_asset/loading.html";
    private static final String HOOK = "(()=>{if(window.__q)return;window.__q=1;const c=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){"
            + "if(!this.href.startsWith('blob:')||!this.hasAttribute('download'))return c.call(this);const n=this.download||'file';fetch(this.href).then(r=>r.blob()).then(b=>{"
            + "const f=new FileReader();f.onload=()=>Quest.save(n,f.result.split(',')[1]||'');f.readAsDataURL(b)})}})()";
    private WebView web;
    private ValueCallback<Uri[]> choosing;
    private boolean loaded, shown;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        Engine.screen = this;
        page();
        if (checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED) begin();
        else requestPermissions(new String[] {Manifest.permission.WRITE_EXTERNAL_STORAGE, Manifest.permission.READ_EXTERNAL_STORAGE}, 2);
    }

    /** A new, empty page that starts with the loading screen. */
    private void page() {
        web = new WebView(this);
        web.setBackgroundColor(Color.rgb(16, 17, 20));
        setContentView(web);
        web.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportMultipleWindows(true);
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        web.addJavascriptInterface(new Bridge(), "Quest");
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (local(r.getUrl()) || !r.isForMainFrame()) return false;
                outside(r.getUrl());
                return true;
            }
            /** Android ends a page's own process when memory is short, or it crashes. The scripts go on, so only the page is made again. */
            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                if (v == web && !isDestroyed()) page();
                v.destroy();
                return true;
            }
            @Override public void onPageFinished(WebView v, String url) {
                if (url.equals(LOADING)) {
                    loaded = true;
                    if (Engine.last != null && !shown) show(Engine.last);
                } else v.evaluateJavascript(HOOK, null);
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> back, FileChooserParams p) {
                if (choosing != null) choosing.onReceiveValue(null);
                choosing = back;
                // by type alone Android hides files it doesn't know, such as .bsor and .bsmodel
                Intent i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                        .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                try {
                    startActivityForResult(Intent.createChooser(i, "Choose a file"), 1);
                } catch (ActivityNotFoundException e) {
                    choosing = null;
                    say("There is no app for choosing files on this headset");
                    return false;
                }
                return true;
            }
            @Override public boolean onCreateWindow(WebView v, boolean dialog, boolean byHand, Message to) {
                final WebView w = new WebView(Main.this);  // only to learn the address
                w.setWebViewClient(new WebViewClient() {
                    @Override public boolean shouldOverrideUrlLoading(WebView x, WebResourceRequest r) {
                        outside(r.getUrl());
                        x.destroy();
                        return true;
                    }
                });
                ((WebView.WebViewTransport) to.obj).setWebView(w);
                to.sendToTarget();
                return true;
            }
        });
        web.setDownloadListener(new DownloadListener() {
            @Override public void onDownloadStart(final String url, String agent, final String how, final String type, long size) {
                if (!local(Uri.parse(url))) return;
                new Thread(new Runnable() { @Override public void run() {
                    try {
                        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                        try (InputStream in = c.getInputStream()) { keep(name(how, url, type), in); } finally { c.disconnect(); }
                    } catch (IOException e) { say("That couldn't be saved: " + e.getMessage()); }
                } }).start();
            }
        });
        shown = loaded = false;
        web.loadUrl(LOADING);
    }

    /** With or without the permission: it's only for saving files and for the game's folder. */
    @Override public void onRequestPermissionsResult(int code, String[] what, int[] got) { begin(); }

    private void begin() { startForegroundService(new Intent(this, Engine.class)); }

    private static boolean local(Uri u) { return "127.0.0.1".equals(u.getHost()) || "file".equals(u.getScheme()) || "blob".equals(u.getScheme()); }

    private void outside(Uri u) {
        if (!"http".equals(u.getScheme()) && !"https".equals(u.getScheme())) return;
        try { startActivity(new Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); } catch (ActivityNotFoundException e) { say("There is no browser to open that in"); }
    }

    @Override public void show(JSONObject o) {
        if (o.has("ready")) {
            if (!shown) { shown = true; web.loadUrl(o.optString("ready")); web.clearHistory(); }
        } else if (shown && o.has("error")) {  // it stopped while the page was open
            shown = loaded = false;
            web.loadUrl(LOADING);
        } else if (loaded && !shown) web.evaluateJavascript("show(" + o + ")", null);
    }

    @Override public void onBackPressed() {
        if (shown && web.canGoBack()) web.goBack(); else moveTaskToBack(true);
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        if (code != 1 || choosing == null) return;
        Uri[] got = null;
        if (result == RESULT_OK && data != null) {
            if (data.getClipData() != null) {
                got = new Uri[data.getClipData().getItemCount()];
                for (int i = 0; i < got.length; i++) got[i] = data.getClipData().getItemAt(i).getUri();
            } else if (data.getData() != null) got = new Uri[] {data.getData()};
        }
        choosing.onReceiveValue(got);
        choosing = null;
    }

    /** Closing the window ends everything. Only switching to another app doesn't, so a map goes on while you play. */
    @Override protected void onDestroy() {
        if (Engine.screen == this) Engine.screen = null;
        if (isFinishing()) stopService(new Intent(this, Engine.class));
        web.destroy();
        super.onDestroy();
    }

    private void say(final String text) {
        runOnUiThread(new Runnable() { @Override public void run() { Toast.makeText(Main.this, text, Toast.LENGTH_LONG).show(); } });
    }

    static String name(String how, String url, String type) {
        if (how != null) {  // Android's own reading of this header misses names outside plain English
            java.util.regex.Matcher m = java.util.regex.Pattern.compile("filename\\*=(?:UTF-8|utf-8)''([^;]+)").matcher(how);
            if (m.find()) return Uri.decode(m.group(1));
            m = java.util.regex.Pattern.compile("filename=\"([^\"]+)\"").matcher(how);
            if (m.find()) return m.group(1);
        }
        return URLUtil.guessFileName(url, how, type);
    }

    private void keep(String name, InputStream in) throws IOException {
        File dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
        if (checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) throw new IOException("BSGen 2 isn't allowed to save files. Allow it in the headset's settings, under Apps");
        dir.mkdirs();
        name = name.replaceAll("[\\\\/:*?\"<>|\\x00-\\x1f]", "_").replaceAll("^\\.+", "");
        int dot = name.lastIndexOf('.');
        String stem = dot > 0 ? name.substring(0, dot) : name, end = dot > 0 ? name.substring(dot) : "";
        if (stem.isEmpty()) stem = "file";
        File f = new File(dir, stem + end);
        for (int i = 2; f.exists(); i++) f = new File(dir, stem + " (" + i + ")" + end);
        try (OutputStream out = new FileOutputStream(f)) {
            byte[] b = new byte[1 << 16];
            for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
        } catch (IOException e) {
            f.delete();
            throw e;
        }
        say("Saved in Downloads: " + f.getName());
    }

    /** What the pages may ask the app for. Only pages from this headset are ever shown in the window. */
    private class Bridge {
        @JavascriptInterface public void save(String name, String base64) {
            try { keep(name, new ByteArrayInputStream(Base64.decode(base64, Base64.DEFAULT))); } catch (IOException | IllegalArgumentException e) { say("That couldn't be saved: " + e.getMessage()); }
        }

        @JavascriptInterface public void again() {
            runOnUiThread(new Runnable() { @Override public void run() { begin(); } });
        }

        @JavascriptInterface public String log() {
            try (RandomAccessFile f = new RandomAccessFile(Engine.log(Main.this), "r")) {
                byte[] b = new byte[(int) Math.min(f.length(), 30000)];
                f.seek(f.length() - b.length);
                f.readFully(b);
                return new String(b, "UTF-8");
            } catch (IOException e) { return ""; }
        }
    }
}
