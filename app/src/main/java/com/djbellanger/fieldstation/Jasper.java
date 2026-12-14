package com.djbellanger.fieldstation;

import android.content.Context;
import android.net.Uri;
import android.provider.DocumentsContract;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONObject;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.TimeZone;

/** Runs the JASPER engine (Python, bundled into the app at build time) against the FieldNotes folder.
 *  The glue is src/main/python/fs_jasper.py. Call from a background thread: the first call starts Python. */
final class Jasper {
    private Jasper() {}

    private static synchronized PyObject glue(Context c) {
        if (!Python.isStarted()) Python.start(new AndroidPlatform(c.getApplicationContext()));
        return Python.getInstance().getModule("fs_jasper");
    }

    /** JASPER's version, or "" if it isn't in this build or won't start. */
    static String version(Context c) {
        try {
            return glue(c).callAttr("version").toString();
        } catch (Throwable e) {
            return "";
        }
    }

    /** One request: what was typed or heard in, the engine's result out as JSON (action, reply, data, ok). */
    static String ask(Context c, String text) {
        try {
            long offset = TimeZone.getDefault().getOffset(System.currentTimeMillis());
            String log = new File(c.getFilesDir(), "jasper-log.jsonl").getPath();
            return glue(c).callAttr("handle", text, new Store(c.getApplicationContext()), offset, log).toString();
        } catch (Throwable e) {
            try {
                return new JSONObject().put("action", "none").put("ok", false).put("heard", text)
                        .put("reply", "JASPER hit a problem: " + e.getClass().getSimpleName()).toString();
            } catch (Exception never) {
                return "{}";
            }
        }
    }

    /** The FieldNotes folder as JASPER's store: names(), read(path), write(name, text). */
    public static final class Store {
        private final Context c;

        Store(Context c) { this.c = c; }

        public String[] names() {
            List<String> out = new ArrayList<>();
            Uri t = Notes.tree(c);
            if (t == null) return new String[0];
            try {
                for (Notes.Child k : Notes.children(c, t, DocumentsContract.getTreeDocumentId(t))) {
                    if (!k.dir) out.add(k.name);
                }
            } catch (Exception e) {
                // unreadable folder: no names
            }
            return out.toArray(new String[0]);
        }

        public String read(String path) {
            if (path == null) return "";
            if (path.startsWith("settings/")) return SharedSettings.read(c, path.substring(9));
            if (path.contains("/")) return "";
            String s = Notes.readRootFile(c, path);
            return s == null ? "" : s;
        }

        public boolean write(String name, String text) {
            boolean ok = Notes.write(c, null, name, "application/octet-stream", text.getBytes(StandardCharsets.UTF_8));
            if (ok) ProblemsWidget.refresh(c);
            return ok;
        }
    }
}
