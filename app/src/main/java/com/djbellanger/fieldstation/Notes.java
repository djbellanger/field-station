package com.djbellanger.fieldstation;

import android.content.ContentResolver;
import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Reads and writes notes in the folder the person picked (their Syncthing FieldNotes folder). */
public final class Notes {
    private Notes() {}

    static final String PREFS = "fieldstation";
    static final String KEY_TREE = "tree";

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static Uri tree(Context c) {
        String s = prefs(c).getString(KEY_TREE, null);
        return s == null ? null : Uri.parse(s);
    }

    static void setTree(Context c, Uri uri) {
        prefs(c).edit().putString(KEY_TREE, uri.toString()).apply();
    }

    static String folderName(Context c) {
        Uri t = tree(c);
        if (t == null) return "";
        String id = DocumentsContract.getTreeDocumentId(t);
        int i = id.lastIndexOf(':');
        String path = i >= 0 ? id.substring(i + 1) : id;
        return path.isEmpty() ? "storage root" : path;
    }

    /** One child of a folder: name, document id, and whether it is a folder. */
    static final class Child {
        final String id, name;
        final boolean dir;
        Child(String id, String name, boolean dir) { this.id = id; this.name = name; this.dir = dir; }
    }

    static List<Child> children(Context c, Uri tree, String parentId) {
        List<Child> out = new ArrayList<>();
        Uri kids = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentId);
        String[] cols = {Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE};
        try (Cursor cur = c.getContentResolver().query(kids, cols, null, null, null)) {
            if (cur == null) return out;
            while (cur.moveToNext()) {
                out.add(new Child(cur.getString(0), cur.getString(1), Document.MIME_TYPE_DIR.equals(cur.getString(2))));
            }
        } catch (Exception e) {
            // folder gone or permission lost
        }
        return out;
    }

    static String readText(ContentResolver r, Uri doc) throws Exception {
        try (InputStream in = r.openInputStream(doc)) {
            return new String(readAll(in), StandardCharsets.UTF_8);
        }
    }

    static byte[] readAll(InputStream in) throws Exception {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
        return bo.toByteArray();
    }

    static boolean isNote(String name) {
        return name != null && name.endsWith(".md") && !name.startsWith(".") && !name.contains(".sync-conflict");
    }

    /** Every note in the folder, as [{name, text}], newest file name first. */
    static JSONArray list(Context c) {
        JSONArray arr = new JSONArray();
        Uri t = tree(c);
        if (t == null) return arr;
        String root = DocumentsContract.getTreeDocumentId(t);
        List<Child> kids = children(c, t, root);
        List<Child> notes = new ArrayList<>();
        for (Child k : kids) if (!k.dir && isNote(k.name)) notes.add(k);
        Collections.sort(notes, (a, b) -> b.name.compareTo(a.name));
        for (Child k : notes) {
            try {
                JSONObject o = new JSONObject();
                o.put("name", k.name);
                o.put("text", readText(c.getContentResolver(), DocumentsContract.buildDocumentUriUsingTree(t, k.id)));
                arr.put(o);
            } catch (Exception e) {
                // skip unreadable file
            }
        }
        return arr;
    }

    static String findOrMakeDir(Context c, Uri t, String parentId, String name) throws Exception {
        for (Child k : children(c, t, parentId)) if (k.dir && name.equals(k.name)) return k.id;
        Uri made = DocumentsContract.createDocument(c.getContentResolver(),
                DocumentsContract.buildDocumentUriUsingTree(t, parentId), Document.MIME_TYPE_DIR, name);
        if (made == null) throw new Exception("could not make folder " + name);
        return DocumentsContract.getDocumentId(made);
    }

    /** Creates or replaces a file in the folder (or a subfolder of it). */
    static boolean write(Context c, String sub, String name, String mime, byte[] data) {
        Uri t = tree(c);
        if (t == null || name == null || name.contains("/")) return false;
        try {
            String parent = DocumentsContract.getTreeDocumentId(t);
            if (sub != null) parent = findOrMakeDir(c, t, parent, sub);
            Uri doc = null;
            for (Child k : children(c, t, parent)) {
                if (!k.dir && name.equals(k.name)) { doc = DocumentsContract.buildDocumentUriUsingTree(t, k.id); break; }
            }
            if (doc == null) {
                doc = DocumentsContract.createDocument(c.getContentResolver(),
                        DocumentsContract.buildDocumentUriUsingTree(t, parent), mime, name);
            }
            if (doc == null) return false;
            try (OutputStream out = c.getContentResolver().openOutputStream(doc, "wt")) {
                if (out == null) return false;
                out.write(data);
            }
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /** Text of a file in the folder root (e.g. .state.json), or null if it's missing or unreadable. */
    static String readRootFile(Context c, String name) {
        Uri t = tree(c);
        if (t == null || name == null || name.contains("/")) return null;
        try {
            String root = DocumentsContract.getTreeDocumentId(t);
            for (Child k : children(c, t, root)) {
                if (!k.dir && name.equals(k.name)) {
                    return readText(c.getContentResolver(), DocumentsContract.buildDocumentUriUsingTree(t, k.id));
                }
            }
        } catch (Exception e) {
            return null;
        }
        return null;
    }

    /** Moves a note into FieldNotes/.trash/ (same as the Pi): copy there first, then remove the original.
     *  If .trash already has that name, the copy gets a "<unix seconds>_" prefix, like the Pi. */
    static boolean trash(Context c, String name) {
        Uri t = tree(c);
        if (t == null || name == null || name.contains("/")) return false;
        try {
            String root = DocumentsContract.getTreeDocumentId(t);
            Uri src = null;
            for (Child k : children(c, t, root)) {
                if (!k.dir && name.equals(k.name)) { src = DocumentsContract.buildDocumentUriUsingTree(t, k.id); break; }
            }
            if (src == null) return true;
            byte[] data;
            try (InputStream in = c.getContentResolver().openInputStream(src)) { data = readAll(in); }
            String bin = findOrMakeDir(c, t, root, ".trash");
            String dst = name;
            for (Child k : children(c, t, bin)) {
                if (!k.dir && name.equals(k.name)) { dst = (System.currentTimeMillis() / 1000) + "_" + name; break; }
            }
            if (!write(c, ".trash", dst, "application/octet-stream", data)) return false;
            return DocumentsContract.deleteDocument(c.getContentResolver(), src);
        } catch (Exception e) {
            return false;
        }
    }

    /** Deletes a file in the folder (or a subfolder). Missing files count as deleted. */
    static boolean delete(Context c, String sub, String name) {
        Uri t = tree(c);
        if (t == null || name == null || name.contains("/")) return false;
        try {
            String parent = DocumentsContract.getTreeDocumentId(t);
            if (sub != null) {
                String found = null;
                for (Child d : children(c, t, parent)) if (d.dir && sub.equals(d.name)) found = d.id;
                if (found == null) return true;
                parent = found;
            }
            for (Child k : children(c, t, parent)) {
                if (!k.dir && name.equals(k.name)) {
                    return DocumentsContract.deleteDocument(c.getContentResolver(),
                            DocumentsContract.buildDocumentUriUsingTree(t, k.id));
                }
            }
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    static byte[] readPhoto(Context c, String name) {
        Uri t = tree(c);
        if (t == null) return null;
        try {
            String root = DocumentsContract.getTreeDocumentId(t);
            for (Child d : children(c, t, root)) {
                if (d.dir && "photos".equals(d.name)) {
                    for (Child k : children(c, t, d.id)) {
                        if (!k.dir && name.equals(k.name)) {
                            try (InputStream in = c.getContentResolver().openInputStream(
                                    DocumentsContract.buildDocumentUriUsingTree(t, k.id))) {
                                return readAll(in);
                            }
                        }
                    }
                }
            }
        } catch (Exception e) {
            return null;
        }
        return null;
    }

    /** One open note for the widgets: file name, title, and a short second line. */
    static final class Item {
        final String file, title, sub;
        Item(String file, String title, String sub) { this.file = file; this.title = title; this.sub = sub; }
    }

    /** Open items, newest first: no "Done:" line, and for problem notes an empty "Fix done:". */
    static List<Item> openItems(Context c) {
        List<Item> out = new ArrayList<>();
        JSONArray all = list(c);
        for (int i = 0; i < all.length(); i++) {
            JSONObject o = all.optJSONObject(i);
            String text = o.optString("text", "");
            int fields = 0;
            boolean fixed = false, done = false;
            String title = "", where = "", noticed = "";
            String[] lines = text.split("\n");
            if (lines.length > 0) title = lines[0].replaceFirst("^#\\s*", "").trim();
            for (String l : lines) {
                if (l.matches("^(Who|What|Started|Where|Why|Fix idea|Fix done|Tags):.*")) fields++;
                if (l.startsWith("Fix done:") && l.substring(9).trim().length() > 0) fixed = true;
                if (l.startsWith("Done:") && l.substring(5).trim().length() > 0) done = true;
                if (l.startsWith("Where:")) where = l.substring(6).trim();
                if (l.startsWith("Noticed:")) noticed = l.substring(8).trim();
            }
            if (done || (fields >= 3 && fixed)) continue;
            String sub = where.isEmpty() ? noticed : where + "  ·  " + noticed;
            out.add(new Item(o.optString("name"), title.isEmpty() ? o.optString("name") : title, sub));
        }
        return out;
    }

    static String[] openSummary(Context c) {
        List<Item> items = openItems(c);
        return new String[]{String.valueOf(items.size()), items.isEmpty() ? "" : items.get(0).title};
    }

    /** Checks a note off by adding a "Done:" line under "Noticed:" (same as the app does). */
    static boolean markDone(Context c, String name) {
        Uri t = tree(c);
        if (t == null || name == null || name.contains("/")) return false;
        try {
            String root = DocumentsContract.getTreeDocumentId(t);
            String text = null;
            for (Child k : children(c, t, root)) {
                if (!k.dir && name.equals(k.name)) {
                    text = readText(c.getContentResolver(), DocumentsContract.buildDocumentUriUsingTree(t, k.id));
                    break;
                }
            }
            if (text == null) return false;
            String[] lines = text.split("\n", -1);
            for (String l : lines) if (l.startsWith("Done:") && l.substring(5).trim().length() > 0) return true;
            String stamp = new java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", java.util.Locale.US).format(new java.util.Date());
            StringBuilder b = new StringBuilder();
            boolean added = false;
            for (int i = 0; i < lines.length; i++) {
                b.append(lines[i]);
                if (i < lines.length - 1) b.append('\n');
                if (!added && lines[i].startsWith("Noticed:")) {
                    if (i == lines.length - 1) b.append('\n');
                    b.append("Done: ").append(stamp).append('\n');
                    added = true;
                }
            }
            String out = b.toString();
            if (!added) {
                int nl = out.indexOf('\n');
                out = nl < 0 ? out + "\nDone: " + stamp + "\n" : out.substring(0, nl + 1) + "Done: " + stamp + "\n" + out.substring(nl + 1);
            }
            return write(c, null, name, "application/octet-stream", out.getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) {
            return false;
        }
    }
}
