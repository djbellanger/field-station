package com.djbellanger.fieldstation;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.view.View;
import android.widget.RemoteViews;

import java.util.List;

/** 2x1: the newest open item with a box to check it off. The next one slides in after. */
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
        boolean noFolder = Notes.tree(c) == null;
        if (!noFolder) {
            List<Notes.Item> items = Notes.openItems(c);
            if (!items.isEmpty()) top = items.get(0);
        }
        WidgetStyle st = WidgetStyle.get(c);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_next);
            WidgetStyle.tint(v, R.id.next_root, st.bg);
            WidgetStyle.tint(v, R.id.next_check, st.ink);
            v.setTextColor(R.id.next_title, st.ink);
            v.setTextColor(R.id.next_sub, st.mid);
            if (top == null) {
                v.setViewVisibility(R.id.next_check, View.GONE);
                v.setTextViewText(R.id.next_title, noFolder ? "Pick folder in app" : "All clear");
                v.setTextViewText(R.id.next_sub, noFolder ? "" : "Tap to capture something");
                v.setOnClickPendingIntent(R.id.next_text, QuickNoteWidget.open(c, "quick", 37));
            } else {
                v.setViewVisibility(R.id.next_check, View.VISIBLE);
                v.setTextViewText(R.id.next_title, top.title);
                v.setTextViewText(R.id.next_sub, top.sub);
                Intent check = new Intent(c, WidgetActionActivity.class);
                check.putExtra("op", "check");
                check.putExtra("file", top.file);
                check.putExtra("title", top.title);
                v.setOnClickPendingIntent(R.id.next_check, PendingIntent.getActivity(c, 38, check,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
                v.setOnClickPendingIntent(R.id.next_text, QuickNoteWidget.open(c, "note:" + top.file, 39));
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
