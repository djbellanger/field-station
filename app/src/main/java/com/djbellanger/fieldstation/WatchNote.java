package com.djbellanger.fieldstation;

/**
 * A note spoken on the watch, as the Markdown file the phone writes into FieldNotes (#38).
 * Plain Java with no Android parts, so its unit tests run without a device.
 *
 * Same format as the Pi, the phone app and JASPER's add_problem: a problem note with only What filled in.
 * Its empty "Fix done:" line makes it an open loop everywhere.
 * A quick note (kind "quick", Part B) is the phone app's quick note: a title, Noticed, a blank line, the text.
 */
final class WatchNote {
    static final String[] LABELS = {"Who", "What", "Started", "Where", "Why", "Fix idea", "Fix done", "Tags"};

    private WatchNote() { }

    /** Same rule as the phone app, the Pi and JASPER: lowercase, runs of other characters become "-",
     *  trim "-" from both ends, then cut to 40 (so a slug can end in "-"), "note" if nothing is left. */
    static String slug(String text) {
        String s = text.toLowerCase(java.util.Locale.ROOT).replaceAll("[^a-z0-9]+", "-").replaceAll("^-+|-+$", "");
        if (s.length() > 40) s = s.substring(0, 40);
        return s.isEmpty() ? "note" : s;
    }

    static String title(String text) {
        String t = text.trim();
        if (t.length() > 60) t = t.substring(0, 60);
        return t.isEmpty() ? "Problem note" : t;
    }

    static boolean isQuick(String kind) { return "quick".equals(kind); }

    /** The phone app's quick note title: the first line, cut to 40, "Quick note" if empty. */
    static String quickTitle(String text) {
        String t = text.trim();
        int nl = t.indexOf('\n');
        if (nl >= 0) t = t.substring(0, nl).trim();
        if (t.length() > 40) t = t.substring(0, 40);
        return t.isEmpty() ? "Quick note" : t;
    }

    static String quickBody(String text, String noticed) {
        return "# " + quickTitle(text) + "\nNoticed: " + noticed + "\n\n" + text.trim() + "\n";
    }

    static String fileName(String kind, String text, String noticed, String id) {
        return isQuick(kind) ? name(quickTitle(text), noticed, id) : fileName(text, noticed, id);
    }

    static String body(String kind, String text, String noticed, String tags) {
        return isQuick(kind) ? quickBody(text, noticed) : body(text, noticed, tags);
    }

    /**
     * File name: YYYY-MM-DD_HHMM_slug-watch-xxxx.md, from the time the note was spoken (noticed is
     * "YYYY-MM-DD HH:MM"). The ending comes from the note's id, so a resend always maps to the same
     * file and no other device can make the same name.
     */
    static String fileName(String text, String noticed, String id) {
        return name(title(text), noticed, id);
    }

    private static String name(String title, String noticed, String id) {
        String tag = id.replace("-", "").toLowerCase(java.util.Locale.ROOT);
        if (tag.length() > 4) tag = tag.substring(0, 4);
        String day = noticed.substring(0, 10);
        String hhmm = noticed.substring(11, 13) + noticed.substring(14, 16);
        return day + "_" + hhmm + "_" + slug(title) + "-watch-" + tag + ".md";
    }

    /** The file's text. tags may be empty; Stage 0 test notes use "watch-test" so they're easy to find. */
    static String body(String text, String noticed, String tags) {
        String what = text.trim();
        StringBuilder b = new StringBuilder();
        b.append("# ").append(title(text)).append('\n');
        b.append("Noticed: ").append(noticed).append('\n');
        for (String label : LABELS) {
            String v = label.equals("What") ? what : label.equals("Tags") ? tags : "";
            b.append(label).append(": ").append(v).append('\n');
        }
        return b.toString();
    }

    /** "YYYY-MM-DD HH:MM", the only shape fileName() accepts. */
    static boolean validNoticed(String noticed) {
        return noticed != null && noticed.matches("\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}");
    }
}
