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
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognizerIntent;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import com.google.android.gms.wearable.DataClient;
import com.google.android.gms.wearable.DataEvent;
import com.google.android.gms.wearable.DataEventBuffer;
import com.google.android.gms.wearable.DataItem;
import com.google.android.gms.wearable.DataMap;
import com.google.android.gms.wearable.DataMapItem;
import com.google.android.gms.wearable.Node;
import com.google.android.gms.wearable.PutDataMapRequest;
import com.google.android.gms.wearable.Wearable;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.UUID;

/**
 * Stage 0 spike (#38): SEND TEST sends fixed text, TALK sends what you say. The phone writes each one into
 * FieldNotes and answers; the log shows how many seconds that took. Answers three questions:
 * does a note arrive with the phone locked, after Bluetooth comes back, and does speech work offline.
 * Stage 1 part A adds updates from the phone: an update shows here with INSTALL UPDATE.
 */
public class SpikeActivity extends Activity implements DataClient.OnDataChangedListener {
    private static final int AMBER = Color.rgb(255, 176, 0);
    private static final int DIM = Color.rgb(150, 110, 30);
    private static final int REQ_SPEECH = 1;

    private TextView phone, log, updateLine;
    private Button install;
    private boolean waitingOnSettings;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable poll = new Runnable() {
        @Override public void run() {
            checkPhone();
            showUpdate();
            handler.postDelayed(this, 5000);
        }
    };

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        int w = getResources().getDisplayMetrics().widthPixels;
        int pad = (int) (w * 0.14);   // keep everything inside the round screen

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(pad, pad / 2, pad, pad);

        col.addView(text("FIELD STATION", 12, AMBER, true));
        col.addView(text("v" + WatchInfo.version(this), 11, DIM, false));
        phone = text("Looking for the phone...", 12, DIM, false);
        col.addView(phone);
        col.addView(button("SEND TEST", v -> send("Stage 0 test " + clock(), "test")));
        col.addView(button("TALK", v -> talk()));
        col.addView(text(wearVersion(), 11, DIM, false));
        updateLine = text("", 12, AMBER, false);
        col.addView(updateLine);
        install = button("INSTALL UPDATE", v -> waitingOnSettings = Installer.start(this));
        col.addView(install);
        log = text("", 12, AMBER, false);
        log.setGravity(Gravity.START);
        col.addView(log);

        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(Color.BLACK);
        sv.addView(col);
        setContentView(sv);
        showLog();

        WatchInfo.publish(this);   // the phone offers updates by comparing this with GitHub
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 2);
        if (getIntent().getBooleanExtra("install", false)) waitingOnSettings = Installer.start(this);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent.getBooleanExtra("install", false)) waitingOnSettings = Installer.start(this);
    }

    /** INSTALL UPDATE shows only while an update is waiting on the watch. */
    private void showUpdate() {
        boolean ready = UpdateService.ready(this).exists();
        install.setVisibility(ready ? View.VISIBLE : View.GONE);
        SharedPreferences p = getSharedPreferences("update", MODE_PRIVATE);
        String state = p.getString("state", "");
        updateLine.setText(ready ? "Update ready: " + p.getString("ready", "")
                : "error".equals(state) ? p.getString("msg", "") : "");
        updateLine.setVisibility(updateLine.getText().length() == 0 ? View.GONE : View.VISIBLE);
    }

    @Override
    protected void onResume() {
        super.onResume();
        Wearable.getDataClient(this).addListener(this);
        catchUpAcks();
        handler.post(poll);
        if (waitingOnSettings) {   // back from "allow installs"
            waitingOnSettings = false;
            if (getPackageManager().canRequestPackageInstalls()) Installer.start(this);
            else WatchInfo.update(this, "error", "Installs from Field Station are still off on the watch.");
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        Wearable.getDataClient(this).removeListener(this);
        handler.removeCallbacks(poll);
    }

    // ----- sending

    private void send(String text, String how) {
        String id = UUID.randomUUID().toString();
        String noticed = new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).format(new Date());
        long now = System.currentTimeMillis();
        JSONObject e = new JSONObject();
        try {
            e.put("id", id).put("how", how).put("text", text).put("sent", now).put("state", "sending")
                    .put("net", internet() ? "internet" : "no internet");
            JSONArray all = entries();
            all.put(e);
            save(all);
        } catch (Exception ignored) { }

        PutDataMapRequest req = PutDataMapRequest.create("/note/" + id);
        DataMap m = req.getDataMap();
        m.putInt("v", 1);
        m.putString("id", id);
        m.putString("kind", "problem");
        m.putString("text", text);
        m.putString("noticed", noticed);
        m.putString("device", "watch");
        m.putString("tags", "watch-test");
        m.putLong("sent", now);
        Wearable.getDataClient(this).putDataItem(req.asPutDataRequest().setUrgent())
                .addOnSuccessListener(item -> update(id, "waiting", null))
                .addOnFailureListener(ex -> update(id, "not queued: " + ex.getClass().getSimpleName(), null));
        showLog();
    }

    // ----- speech

    private void talk() {
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_PROMPT, "Say a problem");
        try {
            startActivityForResult(i, REQ_SPEECH);
        } catch (ActivityNotFoundException e) {
            note("Speech: no recognizer on this watch");
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != REQ_SPEECH) return;
        String net = internet() ? "internet" : "no internet";
        ArrayList<String> got = data == null ? null : data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
        if (res == RESULT_OK && got != null && !got.isEmpty() && !got.get(0).trim().isEmpty()) {
            note("Speech OK (" + net + ")");
            send(got.get(0).trim(), "talk");
        } else {
            note("Speech: nothing back, code " + res + " (" + net + ")");
        }
    }

    // ----- answers from the phone

    @Override
    public void onDataChanged(DataEventBuffer events) {
        for (DataEvent e : events) {
            if (e.getType() == DataEvent.TYPE_CHANGED) ack(e.getDataItem());
        }
    }

    /** Answers that arrived while this screen was closed. */
    private void catchUpAcks() {
        Uri prefix = new Uri.Builder().scheme("wear").path("/ack/").build();
        Wearable.getDataClient(this).getDataItems(prefix, DataClient.FILTER_PREFIX).addOnSuccessListener(buf -> {
            for (DataItem item : buf) ack(item);
            buf.release();
        });
    }

    private void ack(DataItem item) {
        String path = item.getUri().getPath();
        if (path == null || !path.startsWith("/ack/")) return;
        String id = path.substring(5);
        DataMap m = DataMapItem.fromDataItem(item).getDataMap();
        boolean ok = m.getBoolean("ok");
        String err = m.getString("error", "");
        long written = m.getLong("written");
        update(id, ok ? "written" : ("nofolder".equals(err) ? "Pick your folder on the phone" : "failed: " + err),
                written);
        if (ok) {   // done: clear both items so the Data Layer stays empty
            DataClient dc = Wearable.getDataClient(this);
            dc.deleteDataItems(new Uri.Builder().scheme("wear").path("/note/" + id).build());
            dc.deleteDataItems(new Uri.Builder().scheme("wear").path("/ack/" + id).build());
        }
    }

    private void checkPhone() {
        Wearable.getNodeClient(this).getConnectedNodes().addOnSuccessListener(nodes -> {
            List<String> names = new ArrayList<>();
            boolean near = false;
            for (Node n : nodes) {
                names.add(n.getDisplayName());
                near |= n.isNearby();
            }
            phone.setText(nodes.isEmpty() ? "No phone connected" :
                    String.join(", ", names) + (near ? "  (Bluetooth)" : "  (through the cloud)"));
        }).addOnFailureListener(e -> phone.setText("Phone check failed"));
    }

    // ----- log, kept on the watch so it survives closing the app

    private SharedPreferences prefs() {
        return getSharedPreferences("spike", MODE_PRIVATE);
    }

    private JSONArray entries() {
        try {
            return new JSONArray(prefs().getString("log", "[]"));
        } catch (Exception e) {
            return new JSONArray();
        }
    }

    private void save(JSONArray a) {
        while (a.length() > 30) a.remove(0);
        prefs().edit().putString("log", a.toString()).apply();
    }

    private void update(String id, String state, Long written) {
        JSONArray all = entries();
        try {
            for (int i = 0; i < all.length(); i++) {
                JSONObject e = all.getJSONObject(i);
                if (!id.equals(e.optString("id"))) continue;
                if ("written".equals(e.optString("state")) && !"written".equals(state)) return;
                e.put("state", state);
                if (written != null) e.put("written", written);
            }
        } catch (Exception ignored) { }
        save(all);
        showLog();
    }

    private void note(String line) {
        JSONArray all = entries();
        try {
            all.put(new JSONObject().put("id", "").put("how", "info").put("text", line)
                    .put("sent", System.currentTimeMillis()).put("state", ""));
        } catch (Exception ignored) { }
        save(all);
        showLog();
    }

    private void showLog() {
        JSONArray all = entries();
        StringBuilder b = new StringBuilder();
        SimpleDateFormat hms = new SimpleDateFormat("HH:mm:ss", Locale.US);
        for (int i = all.length() - 1; i >= 0; i--) {
            JSONObject e = all.optJSONObject(i);
            if (e == null) continue;
            long sent = e.optLong("sent");
            b.append(hms.format(new Date(sent))).append("  ");
            if ("info".equals(e.optString("how"))) {
                b.append(e.optString("text"));
            } else {
                String state = e.optString("state");
                if ("written".equals(state)) {
                    double secs = (e.optLong("written") - sent) / 1000.0;
                    b.append(String.format(Locale.US, "WRITTEN +%.1fs", Math.max(0, secs)));
                } else {
                    b.append(state.toUpperCase(Locale.US));
                }
                b.append("\n   ").append(e.optString("how")).append(", ").append(e.optString("net"))
                        .append(": ").append(e.optString("text"));
            }
            b.append("\n\n");
        }
        if (log != null) log.setText(b.length() == 0 ? "Nothing sent yet." : b.toString());
    }

    // ----- small helpers

    private boolean internet() {
        ConnectivityManager cm = getSystemService(ConnectivityManager.class);
        if (cm == null || cm.getActiveNetwork() == null) return false;
        NetworkCapabilities c = cm.getNetworkCapabilities(cm.getActiveNetwork());
        return c != null && c.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
    }

    private static String clock() {
        return new SimpleDateFormat("HH:mm:ss", Locale.US).format(new Date());
    }

    private static String wearVersion() {
        int api = Build.VERSION.SDK_INT;
        String wear = api >= 36 ? "6" : api == 35 ? "5.1" : api == 34 ? "5" : api == 33 ? "4" : api >= 30 ? "3" : "?";
        return "Wear OS " + wear + "  (Android " + Build.VERSION.RELEASE + ", API " + api + ")";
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

    private Button button(String label, View.OnClickListener cb) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextColor(Color.BLACK);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(AMBER);
        bg.setCornerRadius(40);
        b.setBackground(bg);
        b.setOnClickListener(cb);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, 52, getResources().getDisplayMetrics()));
        lp.setMargins(0, 8, 0, 8);
        b.setLayoutParams(lp);
        return b;
    }
}
