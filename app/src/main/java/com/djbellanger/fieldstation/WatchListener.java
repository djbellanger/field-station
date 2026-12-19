package com.djbellanger.fieldstation;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;

import com.google.android.gms.tasks.Tasks;
import com.google.android.gms.wearable.DataClient;
import com.google.android.gms.wearable.DataEvent;
import com.google.android.gms.wearable.DataEventBuffer;
import com.google.android.gms.wearable.DataItem;
import com.google.android.gms.wearable.DataItemBuffer;
import com.google.android.gms.wearable.DataMap;
import com.google.android.gms.wearable.DataMapItem;
import com.google.android.gms.wearable.PutDataMapRequest;
import com.google.android.gms.wearable.PutDataRequest;
import com.google.android.gms.wearable.Wearable;
import com.google.android.gms.wearable.WearableListenerService;

import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/**
 * Notes from the watch (#38). Runs with the phone app closed.
 * The watch puts a data item at /note/<id>; this writes it into FieldNotes as a problem note, then answers
 * with /ack/<id> {ok, error, file, written}. The ack only says ok after the file is really written.
 *
 * The ledger remembers every id written here. A resend of a handled id gets an ok ack and no write, so an edit
 * or delete made on the phone wins (criterion 5). The watch resends whenever an ack is slow (Stage 0: the ack
 * can lag far behind the write when going through the cloud).
 */
public class WatchListener extends WearableListenerService {
    static final String LEDGER = "watch_ledger";
    static final long KEEP = 180L * 24 * 3600 * 1000;   // ids older than this are forgotten

    @Override
    public void onDataChanged(DataEventBuffer events) {
        for (DataEvent e : events) {
            if (e.getType() != DataEvent.TYPE_CHANGED) continue;
            DataItem item = e.getDataItem();
            String path = item.getUri().getPath();
            if (path == null || !path.startsWith("/note/")) continue;
            handle(this, DataMapItem.fromDataItem(item).getDataMap());
        }
    }

    /**
     * Handles every watch note still waiting in the Data Layer. Run when the phone app opens and after it updates:
     * Stage 0 found the listener can stay quiet after an update until the app is opened once.
     * Blocks, so call it off the main thread.
     */
    static void catchUp(Context c) {
        try {
            Uri prefix = new Uri.Builder().scheme("wear").path("/note/").build();
            DataItemBuffer buf = Tasks.await(Wearable.getDataClient(c).getDataItems(prefix, DataClient.FILTER_PREFIX),
                    20, TimeUnit.SECONDS);
            try {
                for (DataItem item : buf) handle(c, DataMapItem.fromDataItem(item).getDataMap());
            } finally {
                buf.release();
            }
        } catch (Exception ignored) {
            // no Play services or no watch: nothing to catch up
        }
    }

    /** One note: write it unless the ledger already has it, then answer. Synchronized so a catch-up and the listener never write the same id twice. */
    static synchronized void handle(Context c, DataMap note) {
        String id = note.getString("id", "");
        String text = note.getString("text", "");
        String noticed = note.getString("noticed", "");
        String tags = note.getString("tags", "");
        String kind = note.getString("kind", "problem");
        boolean ok = false;
        String error = "";
        String file = "";
        String done = id.isEmpty() ? null : handled(c, id);
        if (id.isEmpty() || text.trim().isEmpty() || !WatchNote.validNoticed(noticed)) {
            error = "bad note";
        } else if (done != null) {
            ok = true;   // written before: answer again, write nothing
            file = done;
        } else if (Notes.tree(c) == null) {
            error = "nofolder";
        } else {
            file = WatchNote.fileName(kind, text, noticed, id);
            byte[] data = WatchNote.body(kind, text, noticed, tags).getBytes(StandardCharsets.UTF_8);
            ok = Notes.write(c, null, file, "application/octet-stream", data);
            if (ok) {
                remember(c, id, file);
                ProblemsWidget.refresh(c);
            } else {
                error = "nofolder";   // a picked folder that can't be written: access was lost, pick it again
            }
        }
        if (id.isEmpty()) return;
        PutDataMapRequest ack = PutDataMapRequest.create("/ack/" + id);
        ack.getDataMap().putBoolean("ok", ok);
        ack.getDataMap().putString("error", error);
        ack.getDataMap().putString("file", file);
        ack.getDataMap().putLong("written", ok ? writtenAt(c, id) : System.currentTimeMillis());
        PutDataRequest req = ack.asPutDataRequest().setUrgent();
        try {
            Tasks.await(Wearable.getDataClient(c).putDataItem(req), 20, TimeUnit.SECONDS);
        } catch (Exception ignored) {
            // the watch keeps the note and resends it
        }
    }

    // ----- ledger: id -> "millis|file", in the app's private storage (not in FieldNotes, so it never syncs)

    private static SharedPreferences ledger(Context c) {
        return c.getSharedPreferences(LEDGER, Context.MODE_PRIVATE);
    }

    /** The file an id was written to, or null if this phone never wrote it. */
    static String handled(Context c, String id) {
        String v = ledger(c).getString(id, null);
        if (v == null) return null;
        int bar = v.indexOf('|');
        return bar < 0 ? "" : v.substring(bar + 1);
    }

    private static long writtenAt(Context c, String id) {
        String v = ledger(c).getString(id, "");
        int bar = v.indexOf('|');
        try {
            return Long.parseLong(bar < 0 ? v : v.substring(0, bar));
        } catch (NumberFormatException e) {
            return System.currentTimeMillis();
        }
    }

    private static void remember(Context c, String id, String file) {
        long now = System.currentTimeMillis();
        SharedPreferences p = ledger(c);
        SharedPreferences.Editor ed = p.edit();
        for (Map.Entry<String, ?> e : p.getAll().entrySet()) {
            String v = String.valueOf(e.getValue());
            int bar = v.indexOf('|');
            try {
                if (now - Long.parseLong(bar < 0 ? v : v.substring(0, bar)) > KEEP) ed.remove(e.getKey());
            } catch (NumberFormatException ex) {
                ed.remove(e.getKey());
            }
        }
        ed.putString(id, now + "|" + file);
        ed.commit();   // commit, not apply: the ledger must be on disk before the ok ack goes out
    }
}
