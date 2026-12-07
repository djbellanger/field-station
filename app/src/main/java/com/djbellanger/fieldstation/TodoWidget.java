package com.djbellanger.fieldstation;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.widget.RemoteViews;

/** Home screen to-do list: every open note, tap the box to check it off, tap the text to open it. */
public class TodoWidget extends AppWidgetProvider {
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
        String header;
        if (Notes.tree(c) == null) header = "PICK FOLDER IN APP";
        else header = "TO DO  ·  " + Notes.openItems(c).size() + " open";
        WidgetStyle st = WidgetStyle.get(c);
        for (int id : ids) {
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_todo);
            WidgetStyle.tint(v, R.id.todo_root, st.bg);
            WidgetStyle.tint(v, R.id.todo_add, st.panel);
            v.setTextColor(R.id.todo_header, st.warn);
            v.setTextColor(R.id.todo_add, st.ink);
            v.setTextColor(R.id.todo_empty, st.mid);
            v.setTextViewText(R.id.todo_header, header);

            Intent svc = new Intent(c, TodoService.class);
            svc.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
            svc.setData(Uri.parse(svc.toUri(Intent.URI_INTENT_SCHEME)));
            v.setRemoteAdapter(R.id.todo_list, svc);
            v.setEmptyView(R.id.todo_list, R.id.todo_empty);

            Intent action = new Intent(c, WidgetActionActivity.class);
            v.setPendingIntentTemplate(R.id.todo_list, PendingIntent.getActivity(c, 21, action,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE));
            v.setOnClickPendingIntent(R.id.todo_add, QuickNoteWidget.open(c, "quick", 22));
            v.setOnClickPendingIntent(R.id.todo_header, QuickNoteWidget.open(c, "open", 23));
            v.setOnClickPendingIntent(R.id.todo_empty, QuickNoteWidget.open(c, "quick", 24));
            m.updateAppWidget(id, v);
        }
        m.notifyAppWidgetViewDataChanged(ids, R.id.todo_list);
    }

    static void refresh(Context c) {
        final Context app = c.getApplicationContext();
        AppWidgetManager m = AppWidgetManager.getInstance(app);
        int[] ids = m.getAppWidgetIds(new ComponentName(app, TodoWidget.class));
        if (ids.length == 0) return;
        new Thread(() -> draw(app, m, ids)).start();
    }
}
