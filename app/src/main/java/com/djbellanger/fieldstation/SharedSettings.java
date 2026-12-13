package com.djbellanger.fieldstation;

import android.content.Context;
import android.net.Uri;
import android.provider.DocumentsContract;

import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

/** Shared settings files in FieldNotes/settings/. Defaults match pi/run.py DEFAULTS exactly. */
public final class SharedSettings {
    private SharedSettings() {}

    static final String DIR = "settings";

    static final Map<String, String> DEFAULTS = new LinkedHashMap<>();
    static {
        DEFAULTS.put("today.md",
                "# Today\n"
                + "One line per block: HH:MM then what it is (24 hour time). Edit this on your phone.\n\n"
                + "07:00 Wake up, meds, water\n"
                + "07:30 Animals fed\n"
                + "08:00 Work\n"
                + "17:30 Home, eat\n"
                + "18:30 Project time\n"
                + "20:30 Wind down\n"
                + "22:30 Bed\n");
        DEFAULTS.put("microtasks.md",
                "# Micro tasks\n"
                + "One small thing per line, starting with \"- \". SPIN picks from these and your open loops.\n\n"
                + "- Put 5 things back where they belong\n"
                + "- Drink a glass of water\n"
                + "- Clear one surface\n"
                + "- Answer one message you've been putting off\n"
                + "- Write one line in a note about today\n");
        DEFAULTS.put("status.txt",
                "# STATUS checks: Name host port (lines starting with # are ignored)\n"
                + "Internet 1.1.1.1 53\n"
                + "Syncthing 127.0.0.1 22000\n"
                + "# Grove yourserver.example 7777\n");
    }

    static boolean known(String name) { return name != null && DEFAULTS.containsKey(name); }

    /** The file's text. Creates it from the default if missing, so either device can be first. */
    static String read(Context c, String name) {
        if (!known(name)) return "";
        Uri t = Notes.tree(c);
        if (t == null) return DEFAULTS.get(name);
        try {
            String root = DocumentsContract.getTreeDocumentId(t);
            String dir = Notes.findOrMakeDir(c, t, root, DIR);
            for (Notes.Child k : Notes.children(c, t, dir)) {
                if (!k.dir && name.equals(k.name)) {
                    return Notes.readText(c.getContentResolver(), DocumentsContract.buildDocumentUriUsingTree(t, k.id));
                }
            }
        } catch (Exception e) {
            return DEFAULTS.get(name);
        }
        String def = DEFAULTS.get(name);
        write(c, name, def);
        return def;
    }

    static boolean write(Context c, String name, String text) {
        if (!known(name) || text == null) return false;
        return Notes.write(c, DIR, name, "application/octet-stream", text.getBytes(StandardCharsets.UTF_8));
    }
}
