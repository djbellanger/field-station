package com.djbellanger.fieldstation;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;
import android.widget.RemoteViewsService;

import java.util.ArrayList;
import java.util.List;

/** Supplies the rows of the to-do widget. */
public class TodoService extends RemoteViewsService {
    @Override
    public RemoteViewsFactory onGetViewFactory(Intent intent) {
        return new Factory(getApplicationContext(),
                intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID));
    }

    static final class Factory implements RemoteViewsFactory {
        final Context c;
        final int widgetId;
        List<Notes.Item> items = new ArrayList<>();
        WidgetStyle st;

        Factory(Context c, int widgetId) { this.c = c; this.widgetId = widgetId; }

        @Override public void onCreate() {}

        @Override public void onDataSetChanged() {
            items = Notes.tree(c) == null ? new ArrayList<>() : Notes.openItems(c);
            st = WidgetStyle.get(c);
            // Header count comes from the same read as the rows, so the two always agree
            if (widgetId != AppWidgetManager.INVALID_APPWIDGET_ID && Notes.tree(c) != null) {
                RemoteViews h = new RemoteViews(c.getPackageName(), R.layout.widget_todo);
                h.setTextViewText(R.id.todo_header, "TO DO  ·  " + items.size() + " open");
                AppWidgetManager.getInstance(c).partiallyUpdateAppWidget(widgetId, h);
            }
        }

        @Override public void onDestroy() { items.clear(); }

        @Override public int getCount() { return items.size(); }

        @Override
        public RemoteViews getViewAt(int pos) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_todo_row);
            if (pos < 0 || pos >= items.size()) return v;
            Notes.Item it = items.get(pos);
            if (st == null) st = WidgetStyle.get(c);
            WidgetStyle.tint(v, R.id.row_check, st.ink);
            v.setTextColor(R.id.row_title, st.ink);
            v.setTextColor(R.id.row_sub, st.mid);
            v.setTextViewText(R.id.row_title, it.title);
            v.setTextViewText(R.id.row_sub, it.sub);
            Intent check = new Intent();
            check.putExtra("op", "check");
            check.putExtra("file", it.file);
            check.putExtra("title", it.title);
            v.setOnClickFillInIntent(R.id.row_check, check);
            Intent open = new Intent();
            open.putExtra("op", "open");
            open.putExtra("file", it.file);
            v.setOnClickFillInIntent(R.id.row_text, open);
            return v;
        }

        @Override public RemoteViews getLoadingView() { return null; }
        @Override public int getViewTypeCount() { return 1; }
        @Override public long getItemId(int pos) { return pos; }
        @Override public boolean hasStableIds() { return false; }
    }
}
