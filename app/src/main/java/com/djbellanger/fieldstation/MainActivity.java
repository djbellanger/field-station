package com.djbellanger.fieldstation;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.graphics.Insets;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.provider.Settings;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.view.WindowInsets;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;

/** Hosts the Field Station screens (assets/index.html) and gives them the FieldNotes folder, voice and camera. */
public class MainActivity extends Activity {
    static final int REQ_FOLDER = 1, REQ_VOICE = 2, REQ_FILE = 3, REQ_CAMERA = 4, REQ_MIC = 8;

    WebView web;
    ValueCallback<Uri[]> fileCallback;
    boolean pageReady;
    String pendingOpen;
    TextToSpeech tts;
    boolean ttsReady;
    String ttsWaiting;
    boolean pendingInstall;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().setStatusBarColor(Color.BLACK);
        getWindow().setNavigationBarColor(Color.BLACK);

        web = new WebView(this);
        web.setBackgroundColor(Color.rgb(5, 11, 6));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        web.addJavascriptInterface(new Bridge(), "FS");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                pageReady = true;
                // App-only screens live in their own files next to index.html
                // Loaded in this order (async=false keeps it): each file needs the ones before it
                // A widget link (pendingOpen) runs after the last file loads, so app-only screens like Today can take it.
                String open = pendingOpen == null ? "null" : JSONObject.quote(pendingOpen);
                pendingOpen = null;
                view.evaluateJavascript("(function(o){var f=['update.js','settings.js','today.js','schedule.js','spin.js','status.js','pad.js','theme.js','jasper.js'];"
                        + "f.forEach(function(n,i){var s=document.createElement('script');s.src=n;s.async=false;"
                        + "if(i==f.length-1)s.onload=s.onerror=function(){if(o&&window.nativeOpen)nativeOpen(o)};"
                        + "document.body.appendChild(s)})})(" + open + ")", null);
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = cb;
                openPhotoChooser();
                return true;
            }
        });
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(5, 11, 6));
        root.addView(web, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(root);
        // Android 15 draws apps edge to edge: keep the page clear of the status bar, nav bar and keyboard
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets b = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()
                        | WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, b.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        pendingOpen = getIntent().getStringExtra("open");
        web.loadUrl("file:///android_asset/index.html");
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        String open = intent.getStringExtra("open");
        if (open == null) return;
        if (pageReady) js("window.nativeOpen && nativeOpen(" + JSONObject.quote(open) + ")");
        else pendingOpen = open;
    }

    /** Re-reads today.md and sets the next reminder alarm, off the UI thread (the file can be slow to read). */
    void rescheduleReminders() {
        new Thread(() -> Reminders.schedule(MainActivity.this, System.currentTimeMillis())).start();
    }

    @Override
    protected void onResume() {
        super.onResume();
        rescheduleReminders();
        if (pageReady) js("window.nativeResume && nativeResume()");
        if (pendingInstall) {
            if (getPackageManager().canRequestPackageInstalls()) installUpdate();
            else {
                pendingInstall = false;
                js("window.onUpdateError && onUpdateError('Installs from Field Station are still off. Tap UPDATE to try again.')");
            }
        }
    }

    /** Opens Android's installer on the downloaded update. The first time, Android asks to allow installs from this app. */
    void installUpdate() {
        if (!getPackageManager().canRequestPackageInstalls()) {
            pendingInstall = true;
            Toast.makeText(this, "Allow Field Station to install updates, then go back", Toast.LENGTH_LONG).show();
            try {
                startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + getPackageName())));
            } catch (ActivityNotFoundException e) {
                pendingInstall = false;
                js("window.onUpdateError && onUpdateError('Open Settings and allow Field Station to install apps')");
            }
            return;
        }
        pendingInstall = false;
        Intent i = new Intent(Intent.ACTION_VIEW);
        i.setDataAndType(UpdateProvider.uri(), UpdateProvider.APK);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            startActivity(i);
            js("window.onUpdateReady && onUpdateReady()");
        } catch (ActivityNotFoundException e) {
            js("window.onUpdateError && onUpdateError('No installer found on this phone')");
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        web.evaluateJavascript("window.nativeBack ? nativeBack() : false", value -> {
            if (!"true".equals(value)) MainActivity.super.onBackPressed();
        });
    }

    /** Speaks a reply out loud (JASPER). Starts the phone's text-to-speech the first time. */
    void speak(String text) {
        runOnUiThread(() -> {
            if (tts == null) {
                ttsWaiting = text;
                tts = new TextToSpeech(this, status -> {
                    ttsReady = status == TextToSpeech.SUCCESS;
                    if (ttsReady && ttsWaiting != null) tts.speak(ttsWaiting, TextToSpeech.QUEUE_FLUSH, null, "jasper");
                    ttsWaiting = null;
                });
            } else if (ttsReady) {
                tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "jasper");
            } else {
                ttsWaiting = text;
            }
        });
    }

    @Override
    protected void onDestroy() {
        if (tts != null) tts.shutdown();
        super.onDestroy();
    }

    void openAssistantSettings() {
        Intent[] tries = {
                new Intent(Settings.ACTION_VOICE_INPUT_SETTINGS),
                new Intent("android.settings.MANAGE_DEFAULT_APPS_SETTINGS"),
                new Intent(Settings.ACTION_SETTINGS)};
        for (Intent i : tries) {
            try {
                startActivity(i);
                Toast.makeText(this, "Pick JASPER under Digital assistant app", Toast.LENGTH_LONG).show();
                return;
            } catch (ActivityNotFoundException e) {
                // try the next one
            }
        }
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] perms, int[] results) {
        super.onRequestPermissionsResult(req, perms, results);
        if (req != REQ_MIC) return;
        if (results.length > 0 && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED) openAssistantSettings();
        else js("window.FS && FS.toast && FS.toast('JASPER needs the microphone to listen.')");
    }

    void js(String code) {
        runOnUiThread(() -> web.evaluateJavascript(code, null));
    }

    void openPhotoChooser() {
        Intent camera = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
        File f = PhotoProvider.file(this);
        if (f.exists()) f.delete();
        camera.putExtra(MediaStore.EXTRA_OUTPUT, PhotoProvider.uri());
        camera.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);

        Intent gallery = new Intent(Intent.ACTION_GET_CONTENT);
        gallery.setType("image/*");
        gallery.addCategory(Intent.CATEGORY_OPENABLE);

        Intent chooser = Intent.createChooser(gallery, "Add a photo");
        chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{camera});
        try {
            startActivityForResult(chooser, REQ_FILE);
        } catch (ActivityNotFoundException e) {
            fileCallback.onReceiveValue(null);
            fileCallback = null;
        }
    }

    @Override
    protected void onActivityResult(int req, int result, Intent data) {
        super.onActivityResult(req, result, data);
        if (req == REQ_FOLDER) {
            if (result == RESULT_OK && data != null && data.getData() != null) {
                Uri tree = data.getData();
                try {
                    getContentResolver().takePersistableUriPermission(tree,
                            Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                    Notes.setTree(this, tree);
                    ProblemsWidget.refresh(this);
                } catch (SecurityException e) {
                    Toast.makeText(this, "Couldn't get access to that folder", Toast.LENGTH_LONG).show();
                }
            }
            js("window.onFolder && onFolder()");
        } else if (req == REQ_VOICE) {
            String text = "";
            if (result == RESULT_OK && data != null) {
                ArrayList<String> r = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
                if (r != null && !r.isEmpty()) text = r.get(0);
            }
            js("window.onVoice && onVoice(" + JSONObject.quote(text) + ")");
        } else if (req == REQ_CAMERA) {
            // Photo tile: hand the shot to the page as a data URL; the page shrinks and attaches it
            File f = PhotoProvider.file(this);
            if (result == RESULT_OK && f.exists() && f.length() > 0) {
                try (java.io.FileInputStream in = new java.io.FileInputStream(f)) {
                    String b64 = Base64.encodeToString(Notes.readAll(in), Base64.NO_WRAP);
                    js("window.onPhoto && onPhoto('data:image/jpeg;base64," + b64 + "')");
                } catch (Exception e) {
                    Toast.makeText(this, "Couldn't read that photo", Toast.LENGTH_LONG).show();
                }
            }
        } else if (req == REQ_FILE && fileCallback != null) {
            Uri[] picked = null;
            if (result == RESULT_OK) {
                if (data != null && data.getData() != null) {
                    picked = new Uri[]{data.getData()};
                } else {
                    File f = PhotoProvider.file(this);
                    if (f.exists() && f.length() > 0) picked = new Uri[]{PhotoProvider.uri()};
                }
            }
            fileCallback.onReceiveValue(picked);
            fileCallback = null;
        }
    }

    /** What the page can call as window.FS. */
    class Bridge {
        @JavascriptInterface public boolean isApp() { return true; }

        @JavascriptInterface public String folder() { return Notes.folderName(MainActivity.this); }

        @JavascriptInterface public void pickFolder() {
            runOnUiThread(() -> {
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
                i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                        | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
                try {
                    startActivityForResult(i, REQ_FOLDER);
                } catch (ActivityNotFoundException e) {
                    Toast.makeText(MainActivity.this, "No folder picker on this phone", Toast.LENGTH_LONG).show();
                }
            });
        }

        @JavascriptInterface public void setLook(String theme, boolean dark) {
            WidgetStyle.save(MainActivity.this, theme, dark);
            ProblemsWidget.refresh(MainActivity.this);
        }

        /** The Pi's FieldNotes/.state.json (theme sync, #26). Empty string if missing. */
        @JavascriptInterface public String readState() {
            String s = Notes.readRootFile(MainActivity.this, ".state.json");
            return s == null ? "" : s;
        }

        @JavascriptInterface public boolean writeState(String text) {
            return Notes.write(MainActivity.this, null, ".state.json", "application/octet-stream",
                    text.getBytes(StandardCharsets.UTF_8));
        }

        /** Exact colors on screen ("#rrggbb" x 7), so widgets match custom colors. Redraws every widget. */
        @JavascriptInterface public void setWidgetColors(String csv) {
            android.content.Context app = getApplicationContext();
            String old = Notes.prefs(app).getString("colors", "");
            if (csv.equals(old)) return;
            WidgetStyle.saveColors(app, csv);
            ProblemsWidget.refresh(app);
            NextUpWidget.refresh(app);
            TodayWidget.refresh(app);
            TodoWidget.refresh(app);
            DuoWidget.refresh(app);
            QuickNoteWidget.refresh(app);
        }

        @JavascriptInterface public String list() { return Notes.list(MainActivity.this).toString(); }

        /** Shared settings file text (today.md, microtasks.md, status.txt); made from the default if missing. */
        @JavascriptInterface public String readSetting(String name) { return SharedSettings.read(MainActivity.this, name); }

        @JavascriptInterface public boolean writeSetting(String name, String text) {
            boolean ok = SharedSettings.write(MainActivity.this, name, text);
            if (ok && "today.md".equals(name)) {
                TodayWidget.refresh(MainActivity.this);
                rescheduleReminders();
            }
            return ok;
        }

        /** Schedule reminders (#34): quiet mode switch, phone only. */
        @JavascriptInterface public boolean remindQuiet() { return Reminders.quiet(MainActivity.this); }

        @JavascriptInterface public void setRemindQuiet(boolean q) {
            new Thread(() -> Reminders.setQuiet(MainActivity.this, q)).start();
        }

        /** Called when a block gets a reminder: asks for notification permission the first time. */
        @JavascriptInterface public void askNotify() {
            if (Build.VERSION.SDK_INT >= 33
                    && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                runOnUiThread(() -> requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 8));
            }
        }

        /** Spin timer: alarm + notification at whenMillis. Asks for notification permission the first time. */
        @JavascriptInterface public void spinStart(double whenMillis, String task) {
            if (Build.VERSION.SDK_INT >= 33
                    && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                runOnUiThread(() -> requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 7));
            }
            SpinTimer.start(MainActivity.this, (long) whenMillis, task);
        }

        @JavascriptInterface public void spinCancel() { SpinTimer.cancel(MainActivity.this); }

        /** JASPER: starts the engine in the background, then calls onJasperReady(version); "" = not in this build. */
        @JavascriptInterface public void jasperStart() {
            new Thread(() -> js("window.onJasperReady && onJasperReady("
                    + JSONObject.quote(Jasper.version(MainActivity.this)) + ")")).start();
        }

        /** JASPER: one request. The result comes back through onJasper(json). */
        @JavascriptInterface public void jasperAsk(String text) {
            new Thread(() -> js("window.onJasper && onJasper("
                    + JSONObject.quote(Jasper.ask(MainActivity.this, text)) + ")")).start();
        }

        @JavascriptInterface public void say(String text) { speak(text); }

        /** Speak replies ON/OFF, shared with the assistant panel. */
        @JavascriptInterface public void setJasperSpeak(boolean on) {
            getSharedPreferences("jasper", MODE_PRIVATE).edit().putBoolean("speak", on).apply();
        }

        /** True if JASPER is the phone's digital assistant (long-press power opens it). */
        @JavascriptInterface public boolean jasperIsAssistant() {
            if (Build.VERSION.SDK_INT < 29) return false;
            android.app.role.RoleManager rm = getSystemService(android.app.role.RoleManager.class);
            return rm != null && rm.isRoleHeld(android.app.role.RoleManager.ROLE_ASSISTANT);
        }

        /** Asks for the microphone if needed, then opens the phone's "Digital assistant app" setting. */
        @JavascriptInterface public void jasperMakeAssistant() {
            runOnUiThread(() -> {
                if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, REQ_MIC);
                } else {
                    openAssistantSettings();
                }
            });
        }

        @JavascriptInterface public void hush() { runOnUiThread(() -> { if (tts != null) tts.stop(); }); }

        /** Status check: TCP connect to host:port (2 s timeout), same as the Pi's probe().
         *  Answers through window.onStatus(id, ok, ms) because it needs the network. */
        @JavascriptInterface public void probe(String id, String host, int port) {
            new Thread(() -> {
                long t0 = System.currentTimeMillis();
                boolean ok;
                try (java.net.Socket s = new java.net.Socket()) {
                    s.connect(new java.net.InetSocketAddress(host, port), 2000);
                    ok = true;
                } catch (Exception e) {
                    ok = false;
                }
                long ms = System.currentTimeMillis() - t0;
                js("window.onStatus && onStatus(" + JSONObject.quote(id) + "," + ok + "," + ms + ")");
            }).start();
        }

        @JavascriptInterface public boolean writeNote(String name, String text) {
            boolean ok = Notes.write(MainActivity.this, null, name, "application/octet-stream",
                    text.getBytes(StandardCharsets.UTF_8));
            if (ok) ProblemsWidget.refresh(MainActivity.this);
            return ok;
        }

        @JavascriptInterface public boolean writePhoto(String name, String base64) {
            try {
                return Notes.write(MainActivity.this, "photos", name, "image/jpeg", Base64.decode(base64, Base64.DEFAULT));
            } catch (IllegalArgumentException e) {
                return false;
            }
        }

        /** Moves the note to FieldNotes/.trash/ (recoverable), same as the Pi. Photos stay where they are. */
        @JavascriptInterface public boolean deleteNote(String name) {
            boolean ok = Notes.trash(MainActivity.this, name);
            if (ok) ProblemsWidget.refresh(MainActivity.this);
            return ok;
        }

        @JavascriptInterface public boolean deletePhoto(String name) {
            return Notes.delete(MainActivity.this, "photos", name);
        }

        @JavascriptInterface public String readPhoto(String name) {
            byte[] b = Notes.readPhoto(MainActivity.this, name);
            return b == null ? "" : "data:image/jpeg;base64," + Base64.encodeToString(b, Base64.NO_WRAP);
        }

        @JavascriptInterface public void startVoice() { listen("Speak your note"); }

        /** Voice typing with a custom prompt. The words come back through onVoice(text). */
        @JavascriptInterface public void listen(String prompt) {
            runOnUiThread(() -> {
                if (tts != null) tts.stop();
                Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                i.putExtra(RecognizerIntent.EXTRA_PROMPT, prompt == null ? "Speak" : prompt);
                try {
                    startActivityForResult(i, REQ_VOICE);
                } catch (ActivityNotFoundException e) {
                    Toast.makeText(MainActivity.this, "No voice typing app found", Toast.LENGTH_LONG).show();
                }
            });
        }

        @JavascriptInterface public void takePhoto() {
            runOnUiThread(() -> {
                Intent camera = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
                File f = PhotoProvider.file(MainActivity.this);
                if (f.exists()) f.delete();
                camera.putExtra(MediaStore.EXTRA_OUTPUT, PhotoProvider.uri());
                camera.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                try {
                    startActivityForResult(camera, REQ_CAMERA);
                } catch (ActivityNotFoundException e) {
                    Toast.makeText(MainActivity.this, "No camera app found", Toast.LENGTH_LONG).show();
                }
            });
        }

        @JavascriptInterface public String version() { return Updater.version(MainActivity.this); }

        /** Answers through window.onUpdateInfo(info) because it needs the network. */
        @JavascriptInterface public void checkUpdate(boolean includeTest) {
            new Thread(() -> {
                String info = Updater.check(MainActivity.this, includeTest);
                js("window.onUpdateInfo && onUpdateInfo(" + info + ")");
            }).start();
        }

        /** Downloads with window.onUpdateProgress(percent), then opens the installer. */
        @JavascriptInterface public void downloadUpdate(String url) {
            new Thread(() -> {
                try {
                    Updater.download(MainActivity.this, url,
                            p -> js("window.onUpdateProgress && onUpdateProgress(" + p + ")"));
                    runOnUiThread(MainActivity.this::installUpdate);
                } catch (Exception e) {
                    js("window.onUpdateError && onUpdateError(" + JSONObject.quote(Updater.friendly(e)) + ")");
                }
            }).start();
        }

        @JavascriptInterface public void toast(String msg) {
            runOnUiThread(() -> Toast.makeText(MainActivity.this, msg, Toast.LENGTH_SHORT).show());
        }
    }
}
