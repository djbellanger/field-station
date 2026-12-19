package com.djbellanger.fieldstation;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/** The watch note must match the Field Station note format exactly (#38). */
public class WatchNoteTest {
    @Test public void bodyMatchesTheFormat() {
        String expected = "# Belt squeal on dock 4\n"
                + "Noticed: 2026-12-16 18:48\n"
                + "Who: \n"
                + "What: Belt squeal on dock 4\n"
                + "Started: \n"
                + "Where: \n"
                + "Why: \n"
                + "Fix idea: \n"
                + "Fix done: \n"
                + "Tags: \n";
        assertEquals(expected, WatchNote.body("  Belt squeal on dock 4 ", "2026-12-16 18:48", ""));
    }

    @Test public void openLoopLineIsEmpty() {
        assertTrue(WatchNote.body("x", "2026-12-16 18:48", "watch-test").contains("\nFix done: \n"));
        assertTrue(WatchNote.body("x", "2026-12-16 18:48", "watch-test").endsWith("Tags: watch-test\n"));
    }

    @Test public void fileNameUsesSpokenTimeAndId() {
        assertEquals("2026-12-16_1848_belt-squeal-on-dock-4-watch-7f3a.md",
                WatchNote.fileName("Belt squeal on dock 4", "2026-12-16 18:48", "7F3A9c2e-1111-2222-3333-444455556666"));
    }

    @Test public void sameIdSameFile() {
        String id = "0b1c2d3e-aaaa-bbbb-cccc-dddddddddddd";
        assertEquals(WatchNote.fileName("Hi", "2026-12-16 18:48", id), WatchNote.fileName("Hi", "2026-12-16 18:48", id));
    }

    @Test public void slugFollowsTheExistingRule() {
        assertEquals("belt-squeal-on-dock-4", WatchNote.slug("Belt squeal, on DOCK #4!"));
        assertEquals("note", WatchNote.slug("!!!"));
        assertEquals("note", WatchNote.slug(""));
        // trimmed first, then cut to 40: a trailing "-" can stay, same as the phone app, the Pi and JASPER
        String s = WatchNote.slug("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa bbbb");
        assertEquals(40, s.length());
        assertEquals("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-", s);
    }

    @Test public void titleIsCutAt60() {
        String long70 = "0123456789012345678901234567890123456789012345678901234567890123456789";
        assertEquals(60, WatchNote.title(long70).length());
        assertEquals("Problem note", WatchNote.title("   "));
    }

    @Test public void noticedShape() {
        assertTrue(WatchNote.validNoticed("2026-12-16 18:48"));
        assertFalse(WatchNote.validNoticed("2026-12-16T18:48"));
        assertFalse(WatchNote.validNoticed(null));
    }

    // ----- quick notes (Part B): the phone app's quick note format, from toMd() in index.html

    @Test public void quickNoteMatchesThePhoneFormat() {
        assertEquals("# Order more zip ties\nNoticed: 2026-12-19 09:05\n\nOrder more zip ties\n",
                WatchNote.body("quick", " Order more zip ties ", "2026-12-19 09:05", ""));
    }

    @Test public void quickNoteIsNotAnOpenLoop() {
        assertFalse(WatchNote.body("quick", "x", "2026-12-19 09:05", "").contains("Fix done:"));
    }

    @Test public void quickTitleIsFirstLineCutTo40() {
        assertEquals("Quick note", WatchNote.quickTitle("   "));
        assertEquals("a".repeat(40), WatchNote.quickTitle("a".repeat(50) + "\nsecond line"));
        assertEquals("2026-12-19_0905_order-more-zip-ties-watch-7f3a.md",
                WatchNote.fileName("quick", "Order more zip ties", "2026-12-19 09:05", "7f3a-1"));
    }

    @Test public void problemIsTheDefaultKind() {
        assertEquals(WatchNote.body("x", "2026-12-19 09:05", ""), WatchNote.body("problem", "x", "2026-12-19 09:05", ""));
    }
}
