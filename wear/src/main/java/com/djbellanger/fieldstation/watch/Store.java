package com.djbellanger.fieldstation.watch;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.TimeZone;
import java.util.UUID;

/**
 * Notes kept on the watch until the phone has written them (#38, Part B). This is the source of truth:
 * one JSON file per note, {id, kind, text, noticed, created, warned, error}. A note is "Saved" while its file
 * is here, and deleted once the phone says it wrote it ("Synced"). The last few synced notes are kept as a
 * short history (title and time only) for the Sync screen.
 */
final class Store {
    private Store() { }

    static File dir(Context c) {
        File d = new File(c.getFilesDir(), "notes");
        d.mkdirs();
        return d;
    }

    static synchronized JSONObject create(Context c, String kind, String text) throws Exception {
        long now = System.currentTimeMillis();
        JSONObject n = new JSONObject()
                .put("id", UUID.randomUUID().toString())
                .put("kind", "quick".equals(kind) ? "quick" : "problem")
                .put("text", text.trim())
                .put("noticed", SyncRules.noticed(now, TimeZone.getDefault()))
                .put("created", now)
                .put("warned", false)
                .put("error", "");
        write(c, n);
        return n;
    }

    /** Written to a temp file then renamed, so a restart mid-write never leaves half a note. */
    static synchronized void write(Context c, JSONObject n) throws Exception {
        File f = new File(dir(c), n.getString("id") + ".json");
        File tmp = new File(dir(c), n.getString("id") + ".tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(n.toString().getBytes(StandardCharsets.UTF_8));
            out.getFD().sync();
        }
        if (!tmp.renameTo(f)) throw new Exception("couldn't save the note");
    }

    static synchronized JSONObject get(Context c, String id) {
        File f = new File(dir(c), id + ".json");
        if (!f.exists()) return null;
        try (InputStream in = new FileInputStream(f)) {
            byte[] b = new byte[(int) f.length()];
            int off = 0, r;
            while (off < b.length && (r = in.read(b, off, b.length - off)) > 0) off += r;
            return new JSONObject(new String(b, 0, off, StandardCharsets.UTF_8));
        } catch (Exception e) {
            return null;
        }
    }

    /** Every note not synced yet, oldest first. */
    static synchronized List<JSONObject> pending(Context c) {
        List<JSONObject> out = new ArrayList<>();
        File[] files = dir(c).listFiles((d, name) -> name.endsWith(".json"));
        if (files == null) return out;
        for (File f : files) {
            JSONObject n = get(c, f.getName().substring(0, f.getName().length() - 5));
            if (n != null) out.add(n);
        }
        out.sort((a, b) -> Long.compare(a.optLong("created"), b.optLong("created")));
        return out;
    }

    static synchronized void remove(Context c, String id) {
        new File(dir(c), id + ".json").delete();
    }

    static synchronized void set(Context c, String id, String key, Object value) {
        JSONObject n = get(c, id);
        if (n == null) return;
        try {
            n.put(key, value);
            write(c, n);
        } catch (Exception ignored) { }
    }

    static String title(JSONObject n) {
        String t = n.optString("text").trim();
        int nl = t.indexOf('\n');
        if (nl >= 0) t = t.substring(0, nl);
        return t.length() > 40 ? t.substring(0, 40) + "..." : t;
    }

    // ----- history of synced notes, newest last

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("notes", Context.MODE_PRIVATE);
    }

    static synchronized void addHistory(Context c, JSONObject n) {
        JSONArray h = history(c);
        try {
            h.put(new JSONObject().put("title", title(n)).put("kind", n.optString("kind")).put("synced", System.currentTimeMillis()));
        } catch (Exception ignored) { }
        while (h.length() > 10) h.remove(0);
        prefs(c).edit().putString("history", h.toString()).apply();
    }

    static synchronized JSONArray history(Context c) {
        try {
            return new JSONArray(prefs(c).getString("history", "[]"));
        } catch (Exception e) {
            return new JSONArray();
        }
    }
}
