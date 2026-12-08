package com.djbellanger.fieldstation;

import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.widget.RemoteViews;

/** One-tap 1x1 home screen tiles. Each subclass is its own widget in the picker. */
public abstract class TileWidget extends AppWidgetProvider {
    abstract String glyph();
    abstract String label();
    abstract String action();
    abstract int code();

    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        WidgetStyle st = WidgetStyle.get(c);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_tile);
            WidgetStyle.tint(v, R.id.tile_root, st.bg);
            v.setTextViewText(R.id.tile_glyph, glyph());
            v.setTextViewText(R.id.tile_label, label());
            v.setTextColor(R.id.tile_glyph, st.ink);
            v.setTextColor(R.id.tile_label, st.mid);
            v.setOnClickPendingIntent(R.id.tile_root, QuickNoteWidget.open(c, action(), code()));
            m.updateAppWidget(id, v);
        }
    }

    static final Class<?>[] ALL = {TileProblem.class, TileQuick.class, TileVoice.class, TilePhoto.class};

    /** Redraws every placed tile, e.g. after the theme changes. */
    static void refreshAll(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        for (Class<?> k : ALL) {
            int[] ids = m.getAppWidgetIds(new ComponentName(c, k));
            if (ids.length == 0) continue;
            try {
                ((TileWidget) k.getDeclaredConstructor().newInstance()).onUpdate(c, m, ids);
            } catch (Exception e) {
                // skip that tile
            }
        }
    }
}
