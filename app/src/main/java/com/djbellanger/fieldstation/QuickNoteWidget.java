package com.djbellanger.fieldstation;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;

/** Home screen button: one tap opens a new note. */
public class QuickNoteWidget extends AppWidgetProvider {
    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_quick);
            v.setOnClickPendingIntent(R.id.quick_problem, open(c, "problem", 11));
            v.setOnClickPendingIntent(R.id.quick_note, open(c, "quick", 12));
            m.updateAppWidget(id, v);
        }
    }

    static PendingIntent open(Context c, String what, int code) {
        Intent i = new Intent(c, MainActivity.class);
        i.putExtra("open", what);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(c, code, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
