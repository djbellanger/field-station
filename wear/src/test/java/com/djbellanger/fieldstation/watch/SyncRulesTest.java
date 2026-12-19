package com.djbellanger.fieldstation.watch;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

import java.util.TimeZone;

/** The watch's timing rules (#38, Part B). */
public class SyncRulesTest {
    @Test public void warnsAt30Seconds() {
        assertEquals(1_030_000, SyncRules.warnAt(1_000_000));
        assertFalse(SyncRules.shouldWarn(1_000_000, false, 1_029_999));
        assertTrue(SyncRules.shouldWarn(1_000_000, false, 1_030_000));
    }

    @Test public void warnsOnlyOnce() {
        assertFalse(SyncRules.shouldWarn(1_000_000, true, 9_000_000));
    }

    @Test public void blankIsNeverSaved() {
        assertFalse(SyncRules.saveable(null));
        assertFalse(SyncRules.saveable("  \n "));
        assertTrue(SyncRules.saveable(" belt squeal "));
    }

    @Test public void noticedIsTheSpokenTime() {
        // 2026-12-16 18:48 UTC
        assertEquals("2026-12-16 18:48", SyncRules.noticed(1797446880000L, TimeZone.getTimeZone("UTC")));
    }
}
