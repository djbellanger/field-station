package com.djbellanger.fieldstation.watch;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognizerIntent;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.google.android.gms.wearable.Node;
import com.google.android.gms.wearable.Wearable;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * Field Station on the watch (#38, Part B). Three pages you swipe between:
 *   0 PROBLEM     tap TALK, say it, SAVE: an open problem note
 *   1 QUICK NOTE  same, saved as a quick note
 *   2 SYNC        what is Saved / Synced / NOT SYNCED, the phone, the version, updates
 * After speech the text shows with SAVE, REDO and CANCEL. With no internet for speech, the keyboard opens instead.
 */
public class WatchActivity extends Activity {
    static final int AMBER = Color.rgb(255, 176, 0);
    static final int DIM = Color.rgb(150, 110, 30);
    static final int RED = Color.rgb(255, 90, 60);
    private static final int REQ_SPEECH = 1;
    private static final String[] KINDS = {"problem", "quick"};

    private Pager pager;
    private FrameLayout root;
    private TextView dots;
    private final TextView[] status = new TextView[2];
    private LinearLayout syncList;
    private String syncShown = "";
    private String phoneLine = "Looking for the phone...";
    private View confirm;
    private String talkKind = "problem";
    private boolean waitingOnSettings;
    private int pad;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private int ticks;
    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (ticks++ % 5 == 0) checkPhone();
            refresh();
            handler.postDelayed(this, 1000);
        }
    };

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        pad = (int) (getResources().getDisplayMetrics().widthPixels * 0.14);   // inside the round screen

        pager = new Pager(this);
        pager.addPage(talkPage(0, "PROBLEM", "Say the problem"));
        pager.addPage(talkPage(1, "QUICK NOTE", "Say a quick note"));
        pager.addPage(syncPage());
        pager.setListener(new Pager.Listener() {
            @Override public void onPage(int page) { showDots(page); }
            @Override public void onSwipeOutLeftEdge() { finish(); }
        });

        root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        root.addView(pager, new FrameLayout.LayoutParams(-1, -1));
        dots = text("", 10, DIM, false);
        FrameLayout.LayoutParams dl = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        dl.bottomMargin = pad / 3;
        root.addView(dots, dl);
        setContentView(root);
        pager.go(getIntent().getIntExtra("page", 0), false);

        WatchInfo.publish(this);   // the phone offers updates by comparing this with GitHub
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 2);
        if (getIntent().getBooleanExtra("install", false)) waitingOnSettings = Installer.start(this);
    }

    /** The bezel turns pages (one click, one page), unless something is open over them. */
    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent ev) {
        if (confirm == null && pager.rotary(ev)) return true;
        return super.dispatchGenericMotionEvent(ev);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent.hasExtra("page")) pager.go(intent.getIntExtra("page", 0), false);
        if (intent.getBooleanExtra("install", false)) waitingOnSettings = Installer.start(this);
    }

    @Override
    protected void onResume() {
        super.onResume();
        Sync.catchUpAcks(this);
        Sync.resendAll(this);   // resend on open: anything still waiting goes again
        ticks = 0;
        handler.post(tick);
        if (waitingOnSettings) {   // back from "allow installs"
            waitingOnSettings = false;
            if (getPackageManager().canRequestPackageInstalls()) Installer.start(this);
            else WatchInfo.update(this, "error", "Installs from Field Station are still off on the watch.");
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        handler.removeCallbacks(tick);
    }

    @Override
    public void onBackPressed() {
        if (confirm != null) closeConfirm();
        else super.onBackPressed();
    }

    // ----- pages

    private View talkPage(int slot, String label, String hint) {
        LinearLayout col = column();
        col.setGravity(Gravity.CENTER);
        col.addView(text(label, 13, AMBER, true));
        int size = (int) (getResources().getDisplayMetrics().widthPixels * 0.42);
        Button talk = new Button(this);
        talk.setText("TALK");
        talk.setTextColor(Color.BLACK);
        talk.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        talk.setTypeface(Typeface.DEFAULT_BOLD);
        GradientDrawable circle = new GradientDrawable();
        circle.setShape(GradientDrawable.OVAL);
        circle.setColor(AMBER);
        talk.setBackground(circle);
        talk.setContentDescription(hint);
        talk.setOnClickListener(v -> talk(KINDS[slot]));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(size, size);
        lp.setMargins(0, 10, 0, 10);
        col.addView(talk, lp);
        status[slot] = text("", 12, DIM, false);
        col.addView(status[slot]);
        return col;
    }

    private View syncPage() {
        LinearLayout col = column();
        col.addView(text("SYNC", 13, AMBER, true));
        syncList = new LinearLayout(this);
        syncList.setOrientation(LinearLayout.VERTICAL);
        col.addView(syncList);
        ScrollView sv = new ScrollView(this);
        sv.setVerticalScrollBarEnabled(false);
        sv.addView(col);
        return sv;
    }

    private void showDots(int page) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < 3; i++) b.append(i == page ? "\u25CF" : "\u25CB").append(i < 2 ? "  " : "");
        dots.setText(b);
    }

    // ----- speech, then SAVE / REDO / CANCEL

    private void talk(String kind) {
        talkKind = kind;
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_PROMPT, "quick".equals(kind) ? "Say a quick note" : "Say the problem");
        i.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);   // works with no internet if the watch has offline speech
        try {
            startActivityForResult(i, REQ_SPEECH);
        } catch (ActivityNotFoundException e) {
            showConfirm(kind, "", true);
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != REQ_SPEECH) return;
        ArrayList<String> got = data == null ? null : data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
        String text = got == null || got.isEmpty() ? "" : got.get(0).trim();
        if (res == RESULT_OK && SyncRules.saveable(text)) showConfirm(talkKind, text, false);
        else if (!internet()) showConfirm(talkKind, "", true);   // speech needs internet here: type it instead
        // otherwise you cancelled, or nothing was heard: criterion 7, nothing is saved
    }

    private void showConfirm(String kind, String text, boolean typing) {
        LinearLayout col = column();
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.addView(text("quick".equals(kind) ? "QUICK NOTE" : "PROBLEM", 13, AMBER, true));
        if (typing) col.addView(text("No internet for speech. Type it.", 11, DIM, false));
        EditText edit = new EditText(this);
        edit.setText(text);
        edit.setTextColor(Color.WHITE);
        edit.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        edit.setBackgroundColor(Color.rgb(30, 22, 6));
        edit.setPadding(14, 10, 14, 10);
        col.addView(edit, new LinearLayout.LayoutParams(-1, -2));
        col.addView(button("SAVE", AMBER, v -> {
            String t = edit.getText().toString();
            if (!SyncRules.saveable(t)) { toast("Nothing to save"); return; }
            try {
                Sync.save(this, kind, t);
                closeConfirm();
                toast("Saved");
            } catch (Exception e) {
                toast("Couldn't save on the watch");
            }
        }));
        col.addView(button("REDO", DIM, v -> { closeConfirm(); talk(kind); }));
        col.addView(button("CANCEL", Color.rgb(110, 110, 110), v -> closeConfirm()));
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(Color.BLACK);
        sv.addView(col);
        confirm = sv;
        root.addView(sv, new FrameLayout.LayoutParams(-1, -1));
        if (typing) {
            edit.requestFocus();
            edit.postDelayed(() -> getSystemService(InputMethodManager.class).showSoftInput(edit, 0), 200);
        }
    }

    private void closeConfirm() {
        if (confirm == null) return;
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(confirm.getWindowToken(), 0);
        root.removeView(confirm);
        confirm = null;
        refresh();
    }

    // ----- what the screens show, refreshed every second

    private void refresh() {
        List<JSONObject> pending = Store.pending(this);
        JSONArray hist = Store.history(this);
        for (int slot = 0; slot < 2; slot++) status[slot].setText(kindStatus(KINDS[slot], pending, hist));
        status[0].setTextColor(anyWarned(pending, "problem") ? RED : DIM);
        status[1].setTextColor(anyWarned(pending, "quick") ? RED : DIM);

        StringBuilder sig = new StringBuilder(phoneLine);
        for (JSONObject n : pending) sig.append(n.optString("id")).append(state(n));
        sig.append(hist.length()).append(UpdateService.ready(this).exists());
        SharedPreferences up = getSharedPreferences("update", MODE_PRIVATE);
        sig.append(up.getString("state", "")).append(up.getString("msg", ""));
        if (!sig.toString().equals(syncShown)) {
            syncShown = sig.toString();
            buildSync(pending, hist, up);
        }
    }

    private String kindStatus(String kind, List<JSONObject> pending, JSONArray hist) {
        for (int i = pending.size() - 1; i >= 0; i--) {
            JSONObject n = pending.get(i);
            if (kind.equals(n.optString("kind"))) return state(n) + "\n" + Store.title(n);
        }
        for (int i = hist.length() - 1; i >= 0; i--) {
            JSONObject h = hist.optJSONObject(i);
            if (h != null && kind.equals(h.optString("kind"))
                    && System.currentTimeMillis() - h.optLong("synced") < 10 * 60_000)
                return "SYNCED " + hm(h.optLong("synced")) + "\n" + h.optString("title");
        }
        return "Swipe for " + ("quick".equals(kind) ? "problem or sync" : "quick note");
    }

    private static boolean anyWarned(List<JSONObject> pending, String kind) {
        for (JSONObject n : pending) if (kind.equals(n.optString("kind")) && n.optBoolean("warned")) return true;
        return false;
    }

    private static String state(JSONObject n) {
        if ("nofolder".equals(n.optString("error"))) return "Pick your folder on the phone";
        if (n.optBoolean("warned")) return "NOT SYNCED";
        return "SAVED, syncing...";
    }

    private void buildSync(List<JSONObject> pending, JSONArray hist, SharedPreferences up) {
        syncList.removeAllViews();
        syncList.addView(text(phoneLine, 11, DIM, false));
        if (pending.isEmpty()) syncList.addView(text("Everything is synced.", 12, AMBER, false));
        for (JSONObject n : pending) {
            TextView t = text(state(n) + "  " + hm(n.optLong("created")) + "\n" + Store.title(n), 12,
                    n.optBoolean("warned") || !n.optString("error").isEmpty() ? RED : AMBER, false);
            syncList.addView(t);
        }
        if (hist.length() > 0) syncList.addView(text("Synced", 11, DIM, true));
        for (int i = hist.length() - 1; i >= 0; i--) {
            JSONObject h = hist.optJSONObject(i);
            if (h != null) syncList.addView(text(hm(h.optLong("synced")) + "  " + h.optString("title"), 11, DIM, false));
        }
        boolean ready = UpdateService.ready(this).exists();
        String state = up.getString("state", "");
        if (ready) {
            syncList.addView(text(up.getBoolean("deferred", false)
                    ? "Update waiting until notes sync: " + up.getString("ready", "")
                    : "Update ready: " + up.getString("ready", ""), 12, AMBER, false));
            syncList.addView(button("INSTALL UPDATE", AMBER, v -> waitingOnSettings = Installer.start(this)));
        } else if ("error".equals(state)) {
            syncList.addView(text(up.getString("msg", ""), 11, RED, false));
        }
        syncList.addView(text("v" + WatchInfo.version(this) + "\n" + wearVersion(), 10, DIM, false));
    }

    private void checkPhone() {
        Wearable.getNodeClient(this).getConnectedNodes().addOnSuccessListener(nodes -> {
            List<String> names = new ArrayList<>();
            boolean near = false;
            for (Node n : nodes) {
                names.add(n.getDisplayName());
                near |= n.isNearby();
            }
            phoneLine = nodes.isEmpty() ? "No phone connected" :
                    String.join(", ", names) + (near ? " (Bluetooth)" : " (through the cloud)");
        }).addOnFailureListener(e -> phoneLine = "Phone check failed");
    }

    // ----- small helpers

    private boolean internet() {
        ConnectivityManager cm = getSystemService(ConnectivityManager.class);
        if (cm == null || cm.getActiveNetwork() == null) return false;
        NetworkCapabilities c = cm.getNetworkCapabilities(cm.getActiveNetwork());
        return c != null && c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                && c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
    }

    private static String hm(long millis) {
        return new SimpleDateFormat("HH:mm", Locale.US).format(new Date(millis));
    }

    private static String wearVersion() {
        int api = Build.VERSION.SDK_INT;
        String wear = api >= 36 ? "6" : api == 35 ? "5.1" : api == 34 ? "5" : api == 33 ? "4" : api >= 30 ? "3" : "?";
        return "Wear OS " + wear;
    }

    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_SHORT).show(); }

    private LinearLayout column() {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(pad, pad / 2, pad, pad);
        return col;
    }

    private TextView text(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(color);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setGravity(Gravity.CENTER);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setPadding(0, 6, 0, 6);
        return t;
    }

    private Button button(String label, int color, View.OnClickListener cb) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextColor(Color.BLACK);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(40);
        b.setBackground(bg);
        b.setOnClickListener(cb);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1,
                (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, 48, getResources().getDisplayMetrics()));
        lp.setMargins(0, 6, 0, 6);
        b.setLayoutParams(lp);
        return b;
    }
}
