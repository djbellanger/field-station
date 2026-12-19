package com.djbellanger.fieldstation.watch;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/** The timing rules for watch notes (#38, Part B), plain Java so they have unit tests. */
final class SyncRules {
    static final long WARN_AFTER = 30_000;   // criterion 2: not synced after 30 seconds, buzz once

    private SyncRules() { }

    static long warnAt(long created) { return created + WARN_AFTER; }

    /** True once 30 s have passed without a warning yet. One buzz per note, never more. */
    static boolean shouldWarn(long created, boolean warned, long now) {
        return !warned && now >= warnAt(created);
    }

    /** Criterion 7: empty or blank text is never saved. */
    static boolean saveable(String text) {
        return text != null && !text.trim().isEmpty();
    }

    /** The Noticed time: when the note was spoken, not when it synced. */
    static String noticed(long millis, TimeZone tz) {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US);
        f.setTimeZone(tz);
        return f.format(new Date(millis));
    }
}
