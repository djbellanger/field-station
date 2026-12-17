package com.djbellanger.fieldstation;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

/** Which release the phone offers, for itself (android-v*) and for the watch (watch-v*). #38 */
public class UpdaterTest {
    private static JSONObject rel(String tag, String published, String asset) throws Exception {
        JSONObject r = new JSONObject().put("tag_name", tag).put("published_at", published).put("body", "notes");
        JSONArray a = new JSONArray();
        a.put(new JSONObject().put("name", asset)
                .put("browser_download_url", "https://github.com/djbellanger/field-station/releases/download/" + tag + "/" + asset));
        return r.put("assets", a);
    }

    private static JSONArray mixed() throws Exception {
        return new JSONArray()
                .put(rel("watch-v0.2.0-dev.70", "2026-12-18T10:00:00Z", "FieldStation-watch.apk"))
                .put(rel("android-v1.2.0-dev.70", "2026-12-18T10:00:00Z", "FieldStation.apk"))
                .put(rel("pi-v2.0.0", "2026-12-18T11:00:00Z", "field-station-pi.zip"))
                .put(rel("android-v1.2.0-dev.63", "2026-12-10T10:00:00Z", "FieldStation.apk"));
    }

    @Test public void watchOnlySeesWatchReleases() throws Exception {
        JSONObject o = Updater.newest(mixed(), WatchUpdate.TAG, true, 65, "0.1.0", 0);
        assertTrue(o.getBoolean("available"));
        assertEquals("watch-v0.2.0-dev.70", o.getString("tag"));
        assertTrue(o.getString("url").endsWith("FieldStation-watch.apk"));
    }

    @Test public void phoneNeverSeesWatchReleases() throws Exception {
        JSONObject o = Updater.newest(mixed(), Updater.TAG, true, 65, "1.2.0", 0);
        assertEquals("android-v1.2.0-dev.70", o.getString("tag"));
        assertTrue(o.getString("url").endsWith("/FieldStation.apk"));
    }

    @Test public void testBuildIsNewerOnlyAboveTheWatchBuild() throws Exception {
        assertFalse(Updater.newest(mixed(), WatchUpdate.TAG, true, 70, "0.2.0", 0).getBoolean("available"));
        assertFalse(Updater.newest(mixed(), WatchUpdate.TAG, true, 71, "0.2.0", 0).getBoolean("available"));
    }

    @Test public void testBuildsOffMeansNoTestBuilds() throws Exception {
        assertFalse(Updater.newest(mixed(), WatchUpdate.TAG, false, 65, "0.1.0", 0).getBoolean("available"));
    }

    @Test public void fullWatchReleaseByVersion() throws Exception {
        JSONArray r = new JSONArray().put(rel("watch-v0.3.0", "2026-12-20T10:00:00Z", "FieldStation-watch.apk"));
        assertTrue(Updater.newest(r, WatchUpdate.TAG, false, 90, "0.2.0", 0).getBoolean("available"));
        long after = Updater.parseTime("2026-12-21T00:00:00Z");
        assertFalse(Updater.newest(r, WatchUpdate.TAG, false, 90, "0.3.0", after).getBoolean("available"));
    }
}
