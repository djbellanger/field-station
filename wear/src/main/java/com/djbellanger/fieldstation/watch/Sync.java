package com.djbellanger.fieldstation.watch;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.VibrationEffect;
import android.os.Vibrator;

import com.google.android.gms.wearable.DataClient;
import com.google.android.gms.wearable.DataItem;
import com.google.android.gms.wearable.DataMap;
import com.google.android.gms.wearable.DataMapItem;
import com.google.android.gms.wearable.PutDataMapRequest;
import com.google.android.gms.wearable.Wearable;

import org.json.JSONObject;

import java.io.File;

/**
 * Getting a watch note to the phone (#38, Part B).
 *  - save: stored on the watch ("Saved"), sent as /note/<id>, and a 30 s alarm set.
 *  - ack ok from the phone: the note is deleted here ("Synced"), the alarm and any warning cleared.
 *  - 30 s with no ack: one buzz, a NOT SYNCED notification, and a resend.
 *  - resend: when the app opens, when the phone comes back (SyncService), after a restart or update.
 * A resend may reach a phone that already wrote the note; the phone's ledger answers ok without writing again.
 */
final class Sync {
    static final String WARN = "com.djbellanger.fieldstation.watch.WARN";

    private Sync() { }

    static JSONObject save(Context c, String kind, String text) throws Exception {
        JSONObject n = Store.create(c, kind, text);
        send(c, n);
        scheduleWarn(c, n);
        return n;
    }

    static void send(Context c, JSONObject n) {
        PutDataMapRequest req = PutDataMapRequest.create("/note/" + n.optString("id"));
        DataMap m = req.getDataMap();
        m.putInt("v", 1);
        m.putString("id", n.optString("id"));
        m.putString("kind", n.optString("kind"));
        m.putString("text", n.optString("text"));
        m.putString("noticed", n.optString("noticed"));
        m.putString("device", "watch");
        m.putString("tags", "");
        m.putLong("sent", System.currentTimeMillis());   // changes on every resend, so the phone hears it again
        Wearable.getDataClient(c).putDataItem(req.asPutDataRequest().setUrgent());
    }

    static void resendAll(Context c) {
        for (JSONObject n : Store.pending(c)) send(c, n);
    }

    /** Answers that came in while nothing was listening. */
    static void catchUpAcks(Context c) {
        Uri prefix = new Uri.Builder().scheme("wear").path("/ack/").build();
        Wearable.getDataClient(c).getDataItems(prefix, DataClient.FILTER_PREFIX).addOnSuccessListener(buf -> {
            for (DataItem item : buf) onAck(c, item);
            buf.release();
        });
    }

    static synchronized void onAck(Context c, DataItem item) {
        String path = item.getUri().getPath();
        if (path == null || !path.startsWith("/ack/")) return;
        String id = path.substring(5);
        DataMap m = DataMapItem.fromDataItem(item).getDataMap();
        JSONObject n = Store.get(c, id);
        if (m.getBoolean("ok")) {
            if (n != null) {
                Store.addHistory(c, n);
                Store.remove(c, id);
            }
            cancelWarn(c, id);
            DataClient dc = Wearable.getDataClient(c);   // done: keep the Data Layer empty
            dc.deleteDataItems(new Uri.Builder().scheme("wear").path("/note/" + id).build());
            dc.deleteDataItems(new Uri.Builder().scheme("wear").path("/ack/" + id).build());
            installIfWaiting(c);
        } else if (n != null) {
            Store.set(c, id, "error", m.getString("error", "failed"));
        }
    }

    /** An update that arrived while a note was syncing installs once nothing is waiting (UpdateService). */
    static void installIfWaiting(Context c) {
        if (!Store.pending(c).isEmpty()) return;
        if (!c.getSharedPreferences("update", Context.MODE_PRIVATE).getBoolean("deferred", false)) return;
        c.getSharedPreferences("update", Context.MODE_PRIVATE).edit().putBoolean("deferred", false).apply();
        File f = UpdateService.ready(c);
        if (f.exists() && c.getPackageManager().canRequestPackageInstalls()) {
            Context app = c.getApplicationContext();
            new Thread(() -> Installer.commit(app, f)).start();
        }
    }

    // ----- the 30 second warning

    private static PendingIntent warnIntent(Context c, String id, int flags) {
        Intent i = new Intent(c, WarnReceiver.class).setAction(WARN).putExtra("id", id)
                .setData(Uri.parse("note:" + id));   // one alarm per note
        return PendingIntent.getBroadcast(c, 0, i, flags | PendingIntent.FLAG_IMMUTABLE);
    }

    static void scheduleWarn(Context c, JSONObject n) {
        AlarmManager am = c.getSystemService(AlarmManager.class);
        long at = SyncRules.warnAt(n.optLong("created"));
        PendingIntent pi = warnIntent(c, n.optString("id"), PendingIntent.FLAG_UPDATE_CURRENT);
        if (Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms())
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
        else
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
    }

    static void cancelWarn(Context c, String id) {
        PendingIntent pi = warnIntent(c, id, PendingIntent.FLAG_NO_CREATE);
        if (pi != null) c.getSystemService(AlarmManager.class).cancel(pi);
        c.getSystemService(NotificationManager.class).cancel(notifId(id));
    }

    static void warn(Context c, String id) {
        JSONObject n = Store.get(c, id);
        if (n == null || n.optBoolean("warned")) return;   // synced already, or warned once
        Store.set(c, id, "warned", true);
        Vibrator v = c.getSystemService(Vibrator.class);
        if (v != null) v.vibrate(VibrationEffect.createOneShot(400, VibrationEffect.DEFAULT_AMPLITUDE));
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        // low importance: no sound or buzz of its own, the buzz above is the one alert
        nm.createNotificationChannel(new NotificationChannel("sync", "Not synced", NotificationManager.IMPORTANCE_LOW));
        Intent open = new Intent(c, WatchActivity.class).putExtra("page", 2).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent pi = PendingIntent.getActivity(c, notifId(id), open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification note = new Notification.Builder(c, "sync")
                .setSmallIcon(android.R.drawable.stat_notify_error)
                .setContentTitle("NOT SYNCED")
                .setContentText(Store.title(n))
                .setContentIntent(pi)
                .setOnlyAlertOnce(true)
                .build();
        try { nm.notify(notifId(id), note); } catch (SecurityException ignored) { }
        send(c, n);
    }

    /** After a restart or update: alarms are gone, so set them again, and warn now for any that came due. */
    static void rescheduleAll(Context c) {
        long now = System.currentTimeMillis();
        for (JSONObject n : Store.pending(c)) {
            if (SyncRules.shouldWarn(n.optLong("created"), n.optBoolean("warned"), now)) warn(c, n.optString("id"));
            else if (!n.optBoolean("warned")) scheduleWarn(c, n);
        }
    }

    static int notifId(String id) { return 100 + (id.hashCode() & 0xffff); }
}
