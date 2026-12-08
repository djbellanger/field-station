package com.djbellanger.fieldstation;

import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.widget.RemoteViews;

/** 2x1: talk a note or snap a photo note in one tap. */
public class PairWidget extends AppWidgetProvider {
    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        WidgetStyle st = WidgetStyle.get(c);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_pair);
            WidgetStyle.tint(v, R.id.pair_root, st.bg);
            WidgetStyle.tint(v, R.id.pair_voice, st.panel);
            WidgetStyle.tint(v, R.id.pair_photo, st.panel);
            v.setTextColor(R.id.pair_voice, st.ink);
            v.setTextColor(R.id.pair_photo, st.ink);
            v.setOnClickPendingIntent(R.id.pair_voice, QuickNoteWidget.open(c, "voice", 35));
            v.setOnClickPendingIntent(R.id.pair_photo, QuickNoteWidget.open(c, "photo", 36));
            m.updateAppWidget(id, v);
        }
    }

    static void refresh(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        int[] ids = m.getAppWidgetIds(new ComponentName(c, PairWidget.class));
        if (ids.length > 0) new PairWidget().onUpdate(c.getApplicationContext(), m, ids);
    }
}
