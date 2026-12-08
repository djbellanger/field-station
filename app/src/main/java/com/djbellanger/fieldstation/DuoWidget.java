package com.djbellanger.fieldstation;

import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.widget.RemoteViews;

/** 2x1: a new quick note, or a quick note that opens the camera first. */
public class DuoWidget extends AppWidgetProvider {
    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        WidgetStyle st = WidgetStyle.get(c);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_duo);
            WidgetStyle.tint(v, R.id.duo_root, st.bg);
            WidgetStyle.tint(v, R.id.duo_note, st.panel);
            WidgetStyle.tint(v, R.id.duo_photo, st.panel);
            v.setTextColor(R.id.duo_note, st.ink);
            v.setTextColor(R.id.duo_photo, st.ink);
            v.setOnClickPendingIntent(R.id.duo_note, QuickNoteWidget.open(c, "quick", 41));
            v.setOnClickPendingIntent(R.id.duo_photo, QuickNoteWidget.open(c, "photo", 42));
            m.updateAppWidget(id, v);
        }
    }

    static void refresh(Context c) {
        Context app = c.getApplicationContext();
        AppWidgetManager m = AppWidgetManager.getInstance(app);
        int[] ids = m.getAppWidgetIds(new ComponentName(app, DuoWidget.class));
        if (ids.length > 0) new DuoWidget().onUpdate(app, m, ids);
    }
}
