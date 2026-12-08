package com.djbellanger.fieldstation;

import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;

/** Home screen counter of open items, with the newest one's title. */
public class ProblemsWidget extends AppWidgetProvider {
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
        String count, line;
        if (Notes.tree(c) == null) {
            count = "--";
            line = "Open the app and pick your FieldNotes folder";
        } else {
            String[] s = Notes.openSummary(c);
            count = s[0];
            line = s[1].isEmpty() ? "All clear. Nothing open." : "Newest: " + s[1];
        }
        WidgetStyle st = WidgetStyle.get(c);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_problems);
            WidgetStyle.tint(v, R.id.problems_root, st.bg);
            v.setTextColor(R.id.problems_count, st.warn);
            v.setTextColor(R.id.problems_label, st.ink);
            v.setTextColor(R.id.problems_line, st.mid);
            v.setTextViewText(R.id.problems_count, count);
            v.setTextViewText(R.id.problems_line, line);
            v.setOnClickPendingIntent(R.id.problems_root, QuickNoteWidget.open(c, "open", 13));
            m.updateAppWidget(id, v);
        }
    }

    /** Called after the app saves or loads, so the counter and the to-do list stay current. */
    static void refresh(Context c) {
        final Context app = c.getApplicationContext();
        AppWidgetManager m = AppWidgetManager.getInstance(app);
        TodoWidget.refresh(app);
        QuickNoteWidget.refresh(app);
        NextUpWidget.refresh(app);
        PairWidget.refresh(app);
        TileWidget.refreshAll(app);
        int[] ids = m.getAppWidgetIds(new ComponentName(app, ProblemsWidget.class));
        if (ids.length == 0) return;
        new Thread(() -> draw(app, m, ids)).start();
    }
}
