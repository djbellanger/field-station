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

    static final String[] DAYS = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"};
    private static final java.util.regex.Pattern LINE = java.util.regex.Pattern.compile("^\\s*(\\d{1,2}):(\\d{2})\\s+(.+)$");
    private static final java.util.regex.Pattern TAG = java.util.regex.Pattern.compile("^\\[([^\\]]*)\\]\\s*(.*)$");

    private static final java.util.regex.Pattern REMIND = java.util.regex.Pattern.compile("\\s*!(now|\\d{1,3})$");

    /** One block of today.md: minutes since midnight, "HH:MM", what it is, and its reminder
     *  (minutes before the block, 0 = at start, -1 = none; from a "!now" or "!10" at the end of the line, #34). */
    static final class Block {
        final int min, remind; final String time, what;
        Block(int min, String time, String what, int remind) {
            this.min = min; this.time = time; this.what = what; this.remind = remind;
        }
    }

    /** Monday-first 3-letter name for a java.util.Calendar DAY_OF_WEEK value. */
    static String dayName(int calendarDay) { return DAYS[(calendarDay + 5) % 7]; }

    /** Blocks for one day, sorted by time. Same rules as pi/run.py today_blocks(day) and settings.js. */
    static java.util.List<Block> todayBlocks(Context c, String day) {
        java.util.List<Block> out = new java.util.ArrayList<>();
        for (String ln : read(c, "today.md").split("\r?\n")) {
            java.util.regex.Matcher m = LINE.matcher(ln);
            if (!m.matches()) continue;
            String what = m.group(3).trim();
            boolean on = true;
            java.util.regex.Matcher t = TAG.matcher(what);
            if (t.matches()) {
                java.util.Set<String> days = new java.util.HashSet<>();
                for (String tok : t.group(1).split("[\\s,]+")) {
                    if (tok.isEmpty()) continue;
                    String d = tok.length() > 3 ? tok.substring(0, 3) : tok;
                    d = d.substring(0, 1).toUpperCase(java.util.Locale.ROOT) + d.substring(1).toLowerCase(java.util.Locale.ROOT);
                    for (String x : DAYS) if (x.equals(d)) days.add(d);
                }
                on = days.isEmpty() || days.contains(day);
                what = t.group(2).trim();
            }
            int remind = -1;
            java.util.regex.Matcher r = REMIND.matcher(what);
            if (r.find()) {
                remind = "now".equals(r.group(1)) ? 0 : Integer.parseInt(r.group(1));
                what = what.substring(0, r.start()).trim();
            }
            if (!on || what.isEmpty()) continue;
            int h = Integer.parseInt(m.group(1));
            out.add(new Block(h * 60 + Integer.parseInt(m.group(2)), String.format(java.util.Locale.ROOT, "%02d:%s", h, m.group(2)), what, remind));
        }
        java.util.Collections.sort(out, (a, b) -> a.min != b.min ? Integer.compare(a.min, b.min) : a.what.compareTo(b.what));
        return out;
    }

    static boolean write(Context c, String name, String text) {
        if (!known(name) || text == null) return false;
        return Notes.write(c, DIR, name, "application/octet-stream", text.getBytes(StandardCharsets.UTF_8));
    }
}
