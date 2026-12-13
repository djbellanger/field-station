package com.djbellanger.fieldstation;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;

import java.util.Calendar;
import java.util.List;
import java.util.Locale;

/** 2x1: NOW and NEXT from settings/today.md, same as the Today tab. Redraws when the next block starts. */
public class TodayWidget extends AppWidgetProvider {
    static final String TICK = "com.djbellanger.fieldstation.TODAY_TICK";

    @Override
    public void onReceive(Context c, Intent i) {
        if (TICK.equals(i.getAction()) || Intent.ACTION_TIME_CHANGED.equals(i.getAction())
                || Intent.ACTION_TIMEZONE_CHANGED.equals(i.getAction())) {
            final PendingResult pr = goAsync();
            final Context app = c.getApplicationContext();
            final AppWidgetManager m = AppWidgetManager.getInstance(app);
            final int[] ids = m.getAppWidgetIds(new ComponentName(app, TodayWidget.class));
            new Thread(() -> {
                try {
                    draw(app, m, ids);
                } finally {
                    pr.finish();
                }
            }).start();
            return;
        }
        super.onReceive(c, i);
    }

    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        final PendingResult pr = goAsync();
        final Context app = c.getApplicationContext();
        new Thread(() -> {
            try {
                draw(app, m, ids);
            } finally {
                pr.finish();
            }
        }).start();
    }

    @Override
    public void onDisabled(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am != null) am.cancel(tick(c));
    }

    static String left(int m) {
        return m >= 60 ? (m / 60) + "h " + (m % 60) + "m" : m + " min";
    }

    static void draw(Context c, AppWidgetManager m, int[] ids) {
        Calendar now = Calendar.getInstance();
        int mins = now.get(Calendar.HOUR_OF_DAY) * 60 + now.get(Calendar.MINUTE);
        boolean folder = Notes.tree(c) != null;
        List<SharedSettings.Block> blocks = folder
                ? SharedSettings.todayBlocks(c, SharedSettings.dayName(now.get(Calendar.DAY_OF_WEEK)))
                : new java.util.ArrayList<>();
        // Same as the Pi: NOW is the last block that has started; NEXT is the one after it.
        int cur = -1;
        for (int i = 0; i < blocks.size(); i++) if (blocks.get(i).min <= mins) cur = i;
        int nxt = cur + 1 < blocks.size() ? cur + 1 : -1;

        String label, title;
        if (!folder) { label = "TODAY"; title = "Pick folder in app"; }
        else if (blocks.isEmpty()) { label = "TODAY"; title = "Nothing scheduled"; }
        else {
            label = "NOW";
            title = cur >= 0 ? blocks.get(cur).what : "Before your day starts";
        }
        String next = !folder || blocks.isEmpty() ? "" : nxt >= 0
                ? String.format(Locale.ROOT, "Next %s (in %s): %s", blocks.get(nxt).time, left(blocks.get(nxt).min - mins), blocks.get(nxt).what)
                : "Last block. Finish line.";

        WidgetStyle st = WidgetStyle.get(c);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_today);
            WidgetStyle.tint(v, R.id.td_root, st.bg);
            v.setTextColor(R.id.td_label, st.mid);
            v.setTextColor(R.id.td_now, st.ink);
            v.setTextColor(R.id.td_next, st.warn);
            v.setTextViewText(R.id.td_label, label);
            v.setTextViewText(R.id.td_now, title);
            v.setTextViewText(R.id.td_next, next);
            v.setOnClickPendingIntent(R.id.td_root, QuickNoteWidget.open(c, "today", 41));
            m.updateAppWidget(id, v);
        }
        if (ids.length > 0) schedule(c, now, blocks, mins, nxt);
    }

    /** Wake again when the next block starts (or just after midnight for tomorrow's schedule). */
    static void schedule(Context c, Calendar now, List<SharedSettings.Block> blocks, int mins, int nxt) {
        Calendar at = (Calendar) now.clone();
        at.set(Calendar.SECOND, 5);
        at.set(Calendar.MILLISECOND, 0);
        if (nxt >= 0) {
            at.set(Calendar.HOUR_OF_DAY, blocks.get(nxt).min / 60);
            at.set(Calendar.MINUTE, blocks.get(nxt).min % 60);
        } else {
            at.add(Calendar.DAY_OF_MONTH, 1);
            at.set(Calendar.HOUR_OF_DAY, 0);
            at.set(Calendar.MINUTE, 0);
        }
        // Also redraw at least every 15 minutes so "in Xh Ym" stays close
        long when = Math.min(at.getTimeInMillis(), now.getTimeInMillis() + 15 * 60 * 1000L);
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am != null) am.set(AlarmManager.RTC, when, tick(c));
    }

    static PendingIntent tick(Context c) {
        Intent i = new Intent(c, TodayWidget.class).setAction(TICK);
        return PendingIntent.getBroadcast(c, 40, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    static void refresh(Context c) {
        final Context app = c.getApplicationContext();
        AppWidgetManager m = AppWidgetManager.getInstance(app);
        int[] ids = m.getAppWidgetIds(new ComponentName(app, TodayWidget.class));
        if (ids.length == 0) return;
        new Thread(() -> draw(app, m, ids)).start();
    }
}
