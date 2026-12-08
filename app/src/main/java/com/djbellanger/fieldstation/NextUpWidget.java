package com.djbellanger.fieldstation;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;

import java.util.List;

/** 2x1: the newest open item with a box to check it off. Checking one brings up the next. */
public class NextUpWidget extends AppWidgetProvider {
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

    static void draw(Context c, AppWidgetManager m, int[] ids) {
        Notes.Item top = null;
        boolean folder = Notes.tree(c) != null;
        if (folder) {
            List<Notes.Item> items = Notes.openItems(c);
            if (!items.isEmpty()) top = items.get(0);
        }
        WidgetStyle st = WidgetStyle.get(c);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_nextup);
            WidgetStyle.tint(v, R.id.nu_root, st.bg);
            WidgetStyle.tint(v, R.id.nu_check, st.ink);
            v.setTextColor(R.id.nu_label, st.warn);
            v.setTextColor(R.id.nu_title, st.ink);
            if (top == null) {
                v.setTextViewText(R.id.nu_title, folder ? "All clear" : "Pick folder in app");
                v.setViewVisibility(R.id.nu_check, android.view.View.GONE);
                v.setOnClickPendingIntent(R.id.nu_text, QuickNoteWidget.open(c, "quick", 33));
            } else {
                v.setTextViewText(R.id.nu_title, top.title);
                v.setViewVisibility(R.id.nu_check, android.view.View.VISIBLE);
                Intent check = new Intent(c, WidgetActionActivity.class);
                check.putExtra("op", "check");
                check.putExtra("file", top.file);
                check.putExtra("title", top.title);
                v.setOnClickPendingIntent(R.id.nu_check, PendingIntent.getActivity(c, 31, check,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
                Intent open = new Intent(c, WidgetActionActivity.class);
                open.putExtra("op", "open");
                open.putExtra("file", top.file);
                v.setOnClickPendingIntent(R.id.nu_text, PendingIntent.getActivity(c, 32, open,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
            }
            m.updateAppWidget(id, v);
        }
    }

    static void refresh(Context c) {
        final Context app = c.getApplicationContext();
        AppWidgetManager m = AppWidgetManager.getInstance(app);
        int[] ids = m.getAppWidgetIds(new ComponentName(app, NextUpWidget.class));
        if (ids.length == 0) return;
        new Thread(() -> draw(app, m, ids)).start();
    }
}
