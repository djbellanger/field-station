package com.djbellanger.fieldstation;

import android.net.Uri;

import com.google.android.gms.tasks.Tasks;
import com.google.android.gms.wearable.DataEvent;
import com.google.android.gms.wearable.DataEventBuffer;
import com.google.android.gms.wearable.DataItem;
import com.google.android.gms.wearable.DataMap;
import com.google.android.gms.wearable.DataMapItem;
import com.google.android.gms.wearable.PutDataMapRequest;
import com.google.android.gms.wearable.PutDataRequest;
import com.google.android.gms.wearable.Wearable;
import com.google.android.gms.wearable.WearableListenerService;

import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;

/**
 * Notes from the watch (#38, Stage 0). Runs with the phone app closed.
 * The watch puts a data item at /note/<id>; this writes it into FieldNotes as a problem note, then answers
 * with /ack/<id> {ok, error, file, written}. The ack only says ok after the file is really written.
 */
public class WatchListener extends WearableListenerService {
    @Override
    public void onDataChanged(DataEventBuffer events) {
        for (DataEvent e : events) {
            if (e.getType() != DataEvent.TYPE_CHANGED) continue;
            DataItem item = e.getDataItem();
            Uri uri = item.getUri();
            String path = uri.getPath();
            if (path == null || !path.startsWith("/note/")) continue;
            handle(DataMapItem.fromDataItem(item).getDataMap());
        }
    }

    private void handle(DataMap note) {
        String id = note.getString("id", "");
        String text = note.getString("text", "");
        String noticed = note.getString("noticed", "");
        String tags = note.getString("tags", "");
        boolean ok = false;
        String error = "";
        String file = "";
        if (id.isEmpty() || text.trim().isEmpty() || !WatchNote.validNoticed(noticed)) {
            error = "bad note";
        } else if (Notes.tree(this) == null) {
            error = "nofolder";
        } else {
            file = WatchNote.fileName(text, noticed, id);
            byte[] data = WatchNote.body(text, noticed, tags).getBytes(StandardCharsets.UTF_8);
            ok = Notes.write(this, null, file, "application/octet-stream", data);
            if (ok) ProblemsWidget.refresh(this);
            else error = "nofolder";   // a picked folder that can't be written: access was lost, pick it again
        }
        if (id.isEmpty()) return;
        PutDataMapRequest ack = PutDataMapRequest.create("/ack/" + id);
        ack.getDataMap().putBoolean("ok", ok);
        ack.getDataMap().putString("error", error);
        ack.getDataMap().putString("file", file);
        ack.getDataMap().putLong("written", System.currentTimeMillis());
        PutDataRequest req = ack.asPutDataRequest().setUrgent();
        try {
            Tasks.await(Wearable.getDataClient(this).putDataItem(req), 20, TimeUnit.SECONDS);
        } catch (Exception ignored) {
            // the watch keeps the note and shows it as waiting
        }
    }
}
