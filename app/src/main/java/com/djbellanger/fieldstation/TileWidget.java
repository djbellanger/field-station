package com.djbellanger.fieldstation;

import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.widget.RemoteViews;

/** One-tap 1x1 home screen tiles. Each nested class is its own entry in the widget picker. */
public abstract class TileWidget extends AppWidgetProvider {
    abstract String what();
    abstract String icon();
    abstract String label();
    abstract int code();
    boolean warnIcon() { return false; }

    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        WidgetStyle st = WidgetStyle.get(c);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_tile);
            WidgetStyle.tint(v, R.id.tile_root, st.bg);
            v.setTextViewText(R.id.tile_icon, icon());
            v.setTextViewText(R.id.tile_label, label());
            v.setTextColor(R.id.tile_icon, warnIcon() ? st.warn : st.ink);
            v.setTextColor(R.id.tile_label, st.mid);
            v.setOnClickPendingIntent(R.id.tile_root, QuickNoteWidget.open(c, what(), code()));
            m.updateAppWidget(id, v);
        }
    }

    public static class Note extends TileWidget {
        String what() { return "quick"; }
        String icon() { return "+"; }
        String label() { return "NOTE"; }
        int code() { return 51; }
    }

    public static class Problem extends TileWidget {
        String what() { return "problem"; }
        String icon() { return "!"; }
        String label() { return "PROBLEM"; }
        int code() { return 52; }
        boolean warnIcon() { return true; }
    }

    public static class Talk extends TileWidget {
        String what() { return "voice"; }
        String icon() { return "●"; }
        String label() { return "TALK"; }
        int code() { return 53; }
        boolean warnIcon() { return true; }
    }

    public static class Photo extends TileWidget {
        String what() { return "photo"; }
        String icon() { return "▣"; }
        String label() { return "PHOTO"; }
        int code() { return 55; }
    }

    /** Opens the JASPER tab and starts listening. */
    public static class Jasper extends TileWidget {
        String what() { return "jasper-talk"; }
        String icon() { return "J"; }
        String label() { return "JASPER"; }
        int code() { return 56; }
    }

    public static class List extends TileWidget {
        String what() { return "open"; }
        String icon() { return "☰"; }
        String label() { return "TO DO"; }
        int code() { return 54; }
    }

    static void refreshAll(Context c) {
        Context app = c.getApplicationContext();
        AppWidgetManager m = AppWidgetManager.getInstance(app);
        TileWidget[] all = {new Note(), new Problem(), new Talk(), new Photo(), new List(), new Jasper()};
        for (TileWidget t : all) {
            int[] ids = m.getAppWidgetIds(new ComponentName(app, t.getClass()));
            if (ids.length > 0) t.onUpdate(app, m, ids);
        }
    }
}
