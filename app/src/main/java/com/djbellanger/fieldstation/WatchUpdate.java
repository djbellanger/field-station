package com.djbellanger.fieldstation;

import android.content.Context;
import android.net.Uri;

import com.google.android.gms.tasks.Tasks;
import com.google.android.gms.wearable.ChannelClient;
import com.google.android.gms.wearable.DataItem;
import com.google.android.gms.wearable.DataItemBuffer;
import com.google.android.gms.wearable.DataMap;
import com.google.android.gms.wearable.DataMapItem;
import com.google.android.gms.wearable.Node;
import com.google.android.gms.wearable.Wearable;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.MessageDigest;
import java.util.List;
import java.util.concurrent.TimeUnit;
import java.util.regex.Pattern;

/**
 * Updates the watch app from the phone (#38, Stage 1 part A). Watch builds are their own releases, watch-v*,
 * never attached to android-v*. The phone downloads the APK and streams it to the watch over a Data Layer channel
 * at /apk/<sha256>. The watch checks it and asks you to tap Install.
 *
 * The watch tells the phone about itself through two data items:
 *   /watch/info   {code, name, updated}   its installed version, put when the watch app starts or updates
 *   /watch/update {state, msg, at}        where an update is: receiving, ready, installing, installed, error
 * Nothing here needs a token: releases are public.
 */
class WatchUpdate {
    static final Pattern TAG = Pattern.compile("^watch-v(\\d+)\\.(\\d+)\\.(\\d+)(?:-dev\\.(\\d+))?$");

    interface Progress { void update(String phase, int percent); }

    /** What the phone knows about the watch, from the Data Layer only (no internet). Blocks. */
    static JSONObject state(Context c) {
        JSONObject out = new JSONObject();
        try {
            DataMap info = item(c, "/watch/info");
            if (info != null) {
                out.put("seen", true);
                out.put("code", info.getLong("code"));
                out.put("name", info.getString("name", ""));
                out.put("updated", info.getLong("updated"));
                out.put("current", info.getString("name", "") + " (build " + info.getLong("code") + ")");
            } else {
                out.put("seen", false);
            }
            DataMap up = item(c, "/watch/update");
            if (up != null) {
                out.put("state", up.getString("state", ""));
                out.put("msg", up.getString("msg", ""));
                out.put("at", up.getLong("at"));
            }
            Node n = watch(c);
            out.put("connected", n != null);
            if (n != null) {
                out.put("watch", n.getDisplayName());
                out.put("nearby", n.isNearby());
            }
        } catch (Exception e) {
            try { out.put("error", "Couldn't reach the watch: " + Updater.friendly(e)); } catch (Exception ignored) { }
        }
        return out;
    }

    /** {current, available, version, url, notes, test, error}, like Updater.check but for the watch. Blocks. */
    static String check(Context c, boolean includeTest) {
        JSONObject out = new JSONObject();
        try {
            DataMap info = item(c, "/watch/info");
            if (info == null) {
                out.put("error", "The phone hasn't seen the watch app yet. Open Field Station on the watch once.");
                return out.toString();
            }
            JSONArray rels = new JSONArray(Updater.get(Updater.RELEASES));
            out = Updater.newest(rels, TAG, includeTest, info.getLong("code"), info.getString("name", ""),
                    info.getLong("updated"));
            out.put("current", info.getString("name", "") + " (build " + info.getLong("code") + ")");
        } catch (Exception e) {
            try { out.put("error", Updater.friendly(e)); } catch (Exception ignored) { }
        }
        return out.toString();
    }

    /** Downloads the watch APK, then streams it to the watch. Blocks; throws with a message for the page. */
    static void send(Context c, String url, Progress progress) throws Exception {
        File apk = Updater.download(url, Updater.cacheFile(c, "FieldStation-watch.apk"),
                p -> progress.update("download", p));
        stream(c, apk, "/apk/" + sha256(apk), progress);
    }

    /** Streams a file to the watch over a Data Layer channel at path. Blocks. */
    private static void stream(Context c, File apk, String path, Progress progress) throws Exception {
        Node n = watch(c);
        if (n == null) throw new Exception("No watch connected. Keep it near the phone and try again.");
        ChannelClient cc = Wearable.getChannelClient(c);
        ChannelClient.Channel ch;
        try {
            ch = Tasks.await(cc.openChannel(n.getId(), path), 30, TimeUnit.SECONDS);
        } catch (Exception e) {
            throw new Exception("Couldn't open a connection to the watch. Keep it near the phone and try again.");
        }
        long total = apk.length(), done = 0;
        int last = -1;
        byte[] buf = new byte[8192];
        try (InputStream in = new FileInputStream(apk);
             OutputStream out = Tasks.await(cc.getOutputStream(ch), 30, TimeUnit.SECONDS)) {
            int r;
            while ((r = in.read(buf)) > 0) {
                out.write(buf, 0, r);
                done += r;
                int pct = (int) (done * 100 / Math.max(1, total));
                if (pct != last) { last = pct; progress.update("send", pct); }
            }
            out.flush();
        } catch (Exception e) {
            try { cc.close(ch); } catch (Exception ignored) { }
            throw new Exception("Sending to the watch was cut off. Keep it near the phone and try again.");
        }
        // the watch closes the channel once it has the whole file
    }

    static final String JASPER_RELEASES = "https://api.github.com/repos/djbellanger/JASPER/releases?per_page=60";

    /** Puts the JASPER watch app on the watch, with no computer: finds JASPER's newest watch build (watch-v*,
     *  test builds too), downloads it and streams it to Field Station's watch app at /jasper/<sha256>, which
     *  checks it is JASPER's, signed by JASPER, and installs it (a first install asks for a tap on the watch).
     *  After that, the JASPER phone app keeps it updated. Blocks; throws with a message for the page. */
    static void sendJasper(Context c, Progress progress) throws Exception {
        JSONArray rels = new JSONArray(Updater.get(JASPER_RELEASES));
        String url = null;
        long bestTime = 0;
        for (int i = 0; i < rels.length(); i++) {
            JSONObject r = rels.getJSONObject(i);
            if (r.optBoolean("draft") || !TAG.matcher(r.optString("tag_name")).matches()) continue;
            String u = Updater.apkUrl(r);
            long t = Updater.parseTime(r.optString("published_at"));
            if (u != null && (url == null || t > bestTime)) { url = u; bestTime = t; }
        }
        if (url == null) throw new Exception("There's no JASPER watch app on GitHub yet.");
        File apk = Updater.download(url, Updater.cacheFile(c, "JASPER-watch.apk"), p -> progress.update("download", p));
        stream(c, apk, "/jasper/" + sha256(apk), progress);
    }

    /** The paired watch: one that is nearby (Bluetooth) if there is one, else any connected node. Blocks. */
    static Node watch(Context c) throws Exception {
        List<Node> nodes = Tasks.await(Wearable.getNodeClient(c).getConnectedNodes(), 10, TimeUnit.SECONDS);
        Node any = null;
        for (Node n : nodes) {
            if (n.isNearby()) return n;
            if (any == null) any = n;
        }
        return any;
    }

    /** The newest copy of a data item the watch put, or null. Blocks. */
    private static DataMap item(Context c, String path) throws Exception {
        Uri uri = new Uri.Builder().scheme("wear").path(path).build();
        DataItemBuffer buf = Tasks.await(Wearable.getDataClient(c).getDataItems(uri), 10, TimeUnit.SECONDS);
        try {
            for (DataItem item : buf) return DataMapItem.fromDataItem(item).getDataMap();
            return null;
        } finally {
            buf.release();
        }
    }

    static String sha256(File f) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] buf = new byte[16384];
        try (InputStream in = new FileInputStream(f)) {
            int r;
            while ((r = in.read(buf)) > 0) md.update(buf, 0, r);
        }
        StringBuilder sb = new StringBuilder();
        for (byte b : md.digest()) sb.append(String.format("%02x", b));
        return sb.toString();
    }
}
