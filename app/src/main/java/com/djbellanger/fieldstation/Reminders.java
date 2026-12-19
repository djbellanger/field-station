package com.djbellanger.fieldstation;

import android.Manifest;
import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;

import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;

/**
 * Schedule reminders (#34). A block line in today.md ending in "!now" or "!10" pings the phone at the block's
 * start or that many minutes before, on the block's days.
 *
 * One alarm at a time: it is set for the next reminder. When it fires it posts the notification(s) due then,
 * re-reads today.md and sets the next one. While the next reminder is more than 30 minutes away the alarm is a
 * check instead, so blocks added on the Pi (synced into today.md while the app is closed) are picked up.
 * Also rescheduled when the app opens, when a block is saved, after a restart and after an app update.
 */
public class Reminders extends BroadcastReceiver {
    static final String CHANNEL = "remind";
    static final long CHECK_MS = 30 * 60 * 1000L;
    static final long DAY_MS = 24 * 60 * 60 * 1000L;
    private static final String PREFS = "reminders";

    @Override
    public void onReceive(Context c, Intent i) {
        long at = i.getLongExtra("at", 0);
        if (at > 0) {
            if (!quiet(c)) fire(c, at);
            schedule(c, at);
        } else {
            schedule(c, System.currentTimeMillis());   // a check, a restart, an app update or a clock change
            String a = i.getAction();
            if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(a) || Intent.ACTION_BOOT_COMPLETED.equals(a)) {
                // watch notes that came in while the listener was quiet (#38, Stage 0 finding 1)
                PendingResult done = goAsync();
                Context app = c.getApplicationContext();
                new Thread(() -> {
                    try { WatchListener.catchUp(app); WatchAutoJob.schedule(app); } finally { done.finish(); }
                }).start();
            }
        }
    }

    // ----- quiet mode (phone only)
    static boolean quiet(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("quiet", false);
    }

    static void setQuiet(Context c, boolean q) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("quiet", q).apply();
        schedule(c, System.currentTimeMillis());
    }

    // ----- when reminders happen
    static final class Hit {
        final long at; final SharedSettings.Block block;
        Hit(long at, SharedSettings.Block block) { this.at = at; this.block = block; }
    }

    /** Every reminder after `from` (exclusive) in the next 8 days, in no particular order. */
    static List<Hit> upcoming(Context c, long from) {
        List<Hit> out = new ArrayList<>();
        Calendar day = Calendar.getInstance();
        day.setTimeInMillis(from);
        day.set(Calendar.HOUR_OF_DAY, 0);
        day.set(Calendar.MINUTE, 0);
        day.set(Calendar.SECOND, 0);
        day.set(Calendar.MILLISECOND, 0);
        for (int d = 0; d < 8; d++) {
            String name = SharedSettings.dayName(day.get(Calendar.DAY_OF_WEEK));
            for (SharedSettings.Block b : SharedSettings.todayBlocks(c, name)) {
                if (b.remind < 0) continue;
                Calendar t = (Calendar) day.clone();
                t.set(Calendar.HOUR_OF_DAY, b.min / 60);
                t.set(Calendar.MINUTE, b.min % 60);
                t.add(Calendar.MINUTE, -b.remind);   // may land on the day before: still the right moment
                long ms = t.getTimeInMillis();
                if (ms > from) out.add(new Hit(ms, b));
            }
            day.add(Calendar.DAY_OF_MONTH, 1);
        }
        return out;
    }

    static boolean any(Context c) {
        for (String d : SharedSettings.DAYS)
            for (SharedSettings.Block b : SharedSettings.todayBlocks(c, d)) if (b.remind >= 0) return true;
        return false;
    }

    // ----- the alarm
    static PendingIntent pending(Context c, long at) {
        Intent i = new Intent(c, Reminders.class).putExtra("at", at);
        return PendingIntent.getBroadcast(c, 60, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Sets the one alarm: the next reminder after `from`, or a check in 30 minutes if that comes first. */
    static void schedule(Context c, long from) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        am.cancel(pending(c, 0));
        if (quiet(c)) return;
        long next = Long.MAX_VALUE;
        for (Hit h : upcoming(c, from)) next = Math.min(next, h.at);
        long now = System.currentTimeMillis();
        long check = now + CHECK_MS;
        if (next == Long.MAX_VALUE) {
            // no reminders this week: a relaxed check, in case some arrive from the Pi
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, check, pending(c, 0));
            return;
        }
        boolean real = next <= check;
        long when = real ? next : check;
        PendingIntent p = pending(c, real ? next : 0);
        boolean exact = Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms();
        try {
            if (exact) am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, p);
            else am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, p);
        } catch (SecurityException e) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, p);
        }
    }

    // ----- the notification
    static void fire(Context c, long at) {
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        if (Build.VERSION.SDK_INT >= 33
                && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return;
        // a reminder more than 10 minutes late (phone was off) is skipped rather than shown wrong
        if (System.currentTimeMillis() - at > 10 * 60 * 1000L) return;
        channel(nm);
        for (Hit h : upcoming(c, at - 1)) {
            if (h.at != at) continue;
            SharedSettings.Block b = h.block;
            String title = b.remind == 0 ? "Now: " + b.what : "In " + b.remind + " min: " + b.what;
            Notification n = new Notification.Builder(c, CHANNEL)
                    .setSmallIcon(android.R.drawable.ic_lock_idle_alarm)
                    .setContentTitle(title)
                    .setContentText(b.time + "  " + b.what)
                    .setContentIntent(QuickNoteWidget.open(c, "today", 61))
                    .setAutoCancel(true)
                    .setCategory(Notification.CATEGORY_REMINDER)
                    .build();
            nm.notify(1000 + Math.floorMod((b.time + b.what).hashCode(), 100000), n);
        }
    }

    static void channel(NotificationManager nm) {
        NotificationChannel ch = new NotificationChannel(CHANNEL, "Schedule reminders", NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription("Pings you when a Today block starts, or a few minutes before");
        nm.createNotificationChannel(ch);
    }
}
