package com.djbellanger.fieldstation;

import android.Manifest;
import android.app.AlarmManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.ContentUris;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.CalendarContract;
import android.view.View;
import android.widget.RemoteViews;

import java.time.DayOfWeek;
import java.time.Instant;
import java.time.LocalDate;
import java.time.YearMonth;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.time.format.TextStyle;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;
import java.util.Locale;

/** Month view of the phone's calendars (Google Calendar included), in the Field Station theme. */
public class CalendarWidget extends AppWidgetProvider {
    static final String PREV = "com.djbellanger.fieldstation.CAL_PREV";
    static final String NEXT = "com.djbellanger.fieldstation.CAL_NEXT";
    static final String HOME = "com.djbellanger.fieldstation.CAL_HOME";
    static final String TICK = "com.djbellanger.fieldstation.CAL_TICK";

    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        redraw(c, m, ids);
    }

    @Override
    public void onAppWidgetOptionsChanged(Context c, AppWidgetManager m, int id, Bundle opts) {
        redraw(c, m, new int[]{id});   // resized: fit more or fewer events per day
    }

    @Override
    public void onReceive(Context c, Intent i) {
        String a = i.getAction();
        int id = i.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, -1);
        if ((PREV.equals(a) || NEXT.equals(a) || HOME.equals(a)) && id != -1) {
            String key = "cal_off_" + id;
            int off = Notes.prefs(c).getInt(key, 0);
            off = HOME.equals(a) ? 0 : off + (NEXT.equals(a) ? 1 : -1);
            Notes.prefs(c).edit().putInt(key, off).apply();
            redraw(c, AppWidgetManager.getInstance(c), new int[]{id});
            return;
        }
        if (TICK.equals(a) || Intent.ACTION_TIME_CHANGED.equals(a) || Intent.ACTION_TIMEZONE_CHANGED.equals(a)) {
            refresh(c);
            return;
        }
        super.onReceive(c, i);
    }

    @Override
    public void onDeleted(Context c, int[] ids) {
        android.content.SharedPreferences.Editor e = Notes.prefs(c).edit();
        for (int id : ids) e.remove("cal_off_" + id);
        e.apply();
    }

    @Override
    public void onDisabled(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am != null) am.cancel(tick(c));
        CalendarJob.cancel(c);
    }

    void redraw(Context c, AppWidgetManager m, int[] ids) {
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

    static void refresh(Context c) {
        final Context app = c.getApplicationContext();
        AppWidgetManager m = AppWidgetManager.getInstance(app);
        int[] ids = m.getAppWidgetIds(new ComponentName(app, CalendarWidget.class));
        if (ids.length == 0) return;
        new Thread(() -> draw(app, m, ids)).start();
    }

    static boolean allowed(Context c) {
        return c.checkSelfPermission(Manifest.permission.READ_CALENDAR) == PackageManager.PERMISSION_GRANTED;
    }

    /** One event as it shows in a day cell. */
    static final class Ev {
        final String title;
        final long begin;
        final boolean allDay;
        final int color;

        Ev(String title, long begin, boolean allDay, int color) {
            this.title = title;
            this.begin = begin;
            this.allDay = allDay;
            this.color = color;
        }
    }

    static synchronized void draw(Context c, AppWidgetManager m, int[] ids) {
        WidgetStyle st = WidgetStyle.get(c);
        boolean ok = allowed(c);
        LocalDate today = LocalDate.now();
        DayOfWeek first = DayOfWeek.of(((Calendar.getInstance().getFirstDayOfWeek() + 5) % 7) + 1);   // Sun=1 -> SUNDAY
        for (int id : ids) {
            int off = Notes.prefs(c).getInt("cal_off_" + id, 0);
            YearMonth ym = YearMonth.from(today).plusMonths(off);
            LocalDate start = ym.atDay(1);
            while (start.getDayOfWeek() != first) start = start.minusDays(1);
            int weeks = (int) Math.ceil((java.time.temporal.ChronoUnit.DAYS.between(start, ym.atEndOfMonth()) + 1) / 7.0);
            int days = weeks * 7;
            List<Ev>[] ev = ok ? events(c, start, days) : null;

            // How many event rows fit in a day, from the widget's height on screen
            Bundle o = m.getAppWidgetOptions(id);
            int h = o.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT, 300);
            int per = Math.max(1, Math.min(5, ((h - 100) / weeks - 20) / 15));   // launchers report a bit more height than they give

            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_cal);
            WidgetStyle.tint(v, R.id.cal_root, st.bg);
            String name = ym.getMonth().getDisplayName(TextStyle.FULL, Locale.getDefault());
            if (ym.getYear() != today.getYear()) name += " " + ym.getYear();
            v.setTextViewText(R.id.cal_month, name);
            v.setTextColor(R.id.cal_month, off == 0 ? st.ink : st.warn);
            v.setTextColor(R.id.cal_prev, st.mid);
            v.setTextColor(R.id.cal_next, st.mid);
            v.setTextColor(R.id.cal_add, st.bg);
            WidgetStyle.tint(v, R.id.cal_add, st.ink);
            v.setOnClickPendingIntent(R.id.cal_prev, nav(c, PREV, id, 1));
            v.setOnClickPendingIntent(R.id.cal_next, nav(c, NEXT, id, 2));
            v.setOnClickPendingIntent(R.id.cal_month, nav(c, HOME, id, 3));
            v.setTextColor(R.id.cal_set, st.mid);
            v.setOnClickPendingIntent(R.id.cal_set, QuickNoteWidget.open(c, "calendars", 52));
            Intent add = new Intent(Intent.ACTION_INSERT).setData(CalendarContract.Events.CONTENT_URI)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            v.setOnClickPendingIntent(R.id.cal_add, PendingIntent.getActivity(c, code(id, 0), add,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));

            if (ok) {
                v.setViewVisibility(R.id.cal_msg, View.GONE);
            } else {
                v.setViewVisibility(R.id.cal_msg, View.VISIBLE);
                v.setTextColor(R.id.cal_msg, st.warn);
                Intent ask = new Intent(c, MainActivity.class).putExtra("ask", "calendar")
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                v.setOnClickPendingIntent(R.id.cal_msg, PendingIntent.getActivity(c, 50, ask,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
            }

            // Day-of-week letters
            v.removeAllViews(R.id.cal_dow);
            for (int d = 0; d < 7; d++) {
                RemoteViews t = new RemoteViews(c.getPackageName(), R.layout.widget_cal_dow);
                t.setTextViewText(R.id.cal_dow_t, first.plus(d).getDisplayName(TextStyle.NARROW, Locale.getDefault()));
                t.setTextColor(R.id.cal_dow_t, st.mid);
                v.addView(R.id.cal_dow, t);
            }

            v.setInt(R.id.cal_grid, "setBackgroundColor", st.line);
            v.removeAllViews(R.id.cal_grid);
            for (int w = 0; w < weeks; w++) {
                RemoteViews row = new RemoteViews(c.getPackageName(), R.layout.widget_cal_week);
                for (int d = 0; d < 7; d++) {
                    int i = w * 7 + d;
                    LocalDate day = start.plusDays(i);
                    boolean inMonth = YearMonth.from(day).equals(ym);
                    RemoteViews cell = new RemoteViews(c.getPackageName(), R.layout.widget_cal_day);
                    cell.setInt(R.id.cal_day, "setBackgroundColor", st.bg);
                    cell.setTextViewText(R.id.cal_num, String.valueOf(day.getDayOfMonth()));
                    if (day.equals(today)) {
                        cell.setInt(R.id.cal_num, "setBackgroundResource", R.drawable.widget_dot);
                        WidgetStyle.tint(cell, R.id.cal_num, st.ink);
                        cell.setTextColor(R.id.cal_num, st.bg);
                    } else {
                        cell.setTextColor(R.id.cal_num, inMonth ? st.ink : st.line);
                    }
                    List<Ev> list = ev != null ? ev[i] : null;
                    if (list != null) {
                        int n = list.size();
                        int show = n > per ? per - 1 : n;   // keep the last row for "+N more"
                        for (int k = 0; k < show; k++) {
                            Ev e = list.get(k);
                            RemoteViews chip = new RemoteViews(c.getPackageName(), R.layout.widget_cal_chip);
                            WidgetStyle.tint(chip, R.id.cal_chip, st.panel);
                            chip.setInt(R.id.cal_bar, "setBackgroundColor", e.color != 0 ? e.color : st.mid);
                            chip.setTextViewText(R.id.cal_title, e.title);
                            chip.setTextColor(R.id.cal_title, inMonth ? st.ink : st.mid);
                            cell.addView(R.id.cal_chips, chip);
                        }
                        if (n > show) {
                            RemoteViews more = new RemoteViews(c.getPackageName(), R.layout.widget_cal_more);
                            more.setTextViewText(R.id.cal_more, "+" + (n - show));
                            more.setTextColor(R.id.cal_more, st.mid);
                            cell.addView(R.id.cal_chips, more);
                        }
                    }
                    cell.setOnClickPendingIntent(R.id.cal_day, PendingIntent.getActivity(c, code(id, 1 + i),
                            openDay(day), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
                    row.addView(R.id.cal_week, cell);
                }
                v.addView(R.id.cal_grid, row);
            }
            m.updateAppWidget(id, v);
        }
        if (ids.length > 0) {
            scheduleMidnight(c);
            CalendarJob.schedule(c);
        }
    }

    /** Events from every visible calendar on the phone, sorted into the grid's days. */
    @SuppressWarnings("unchecked")
    static List<Ev>[] events(Context c, LocalDate start, int days) {
        List<Ev>[] out = new List[days];
        for (int i = 0; i < days; i++) out[i] = new ArrayList<>();
        ZoneId zone = ZoneId.systemDefault();
        long from = start.atStartOfDay(zone).toInstant().toEpochMilli();
        long to = start.plusDays(days).atStartOfDay(zone).toInstant().toEpochMilli();
        Uri.Builder b = CalendarContract.Instances.CONTENT_URI.buildUpon();
        ContentUris.appendId(b, from - 86400000L);   // all-day events are stored in UTC, so look a day wider
        ContentUris.appendId(b, to + 86400000L);
        String[] cols = {CalendarContract.Instances.TITLE, CalendarContract.Instances.BEGIN,
                CalendarContract.Instances.END, CalendarContract.Instances.ALL_DAY,
                CalendarContract.Instances.DISPLAY_COLOR, CalendarContract.Instances.CALENDAR_ID};
        java.util.Set<Long> hidden = hidden(c);
        String where = CalendarContract.Instances.SELF_ATTENDEE_STATUS + "!=" + CalendarContract.Attendees.ATTENDEE_STATUS_DECLINED;
        try (Cursor q = c.getContentResolver().query(b.build(), cols, where, null,
                CalendarContract.Instances.ALL_DAY + " DESC, " + CalendarContract.Instances.BEGIN + " ASC")) {
            if (q == null) return out;
            while (q.moveToNext()) {
                if (hidden.contains(q.getLong(5))) continue;
                String title = q.getString(0);
                if (title == null || title.trim().isEmpty()) title = "(No title)";
                long begin = q.getLong(1);
                long end = Math.max(begin, q.getLong(2));
                boolean allDay = q.getInt(3) != 0;
                ZoneId z = allDay ? ZoneOffset.UTC : zone;
                LocalDate d0 = Instant.ofEpochMilli(begin).atZone(z).toLocalDate();
                LocalDate d1 = Instant.ofEpochMilli(end > begin ? end - 1 : end).atZone(z).toLocalDate();
                Ev e = new Ev(title.trim(), begin, allDay, q.getInt(4));
                for (LocalDate d = d0; !d.isAfter(d1); d = d.plusDays(1)) {
                    long i = java.time.temporal.ChronoUnit.DAYS.between(start, d);
                    if (i >= 0 && i < days) out[(int) i].add(e);
                }
            }
        } catch (SecurityException e) {
            // permission taken away: show the month without events
        } catch (Exception e) {
            // a calendar provider hiccup shouldn't break the widget
        }
        return out;
    }

    // ----- which calendars show (Setup tab > Calendar widget). Saved as the ids that are turned off.
    static final String HIDDEN = "cal_hidden";

    /** Calendars turned off. The first time, that's the ones hidden in the phone's calendar app. */
    static java.util.Set<Long> hidden(Context c) {
        android.content.SharedPreferences p = Notes.prefs(c);
        if (!p.contains(HIDDEN)) {
            java.util.Set<Long> off = new java.util.HashSet<>();
            try (Cursor q = c.getContentResolver().query(CalendarContract.Calendars.CONTENT_URI,
                    new String[]{CalendarContract.Calendars._ID}, CalendarContract.Calendars.VISIBLE + "=0", null, null)) {
                while (q != null && q.moveToNext()) off.add(q.getLong(0));
            } catch (Exception e) {
                return off;   // no permission yet: decide later
            }
            saveHidden(c, off);
            return off;
        }
        java.util.Set<Long> out = new java.util.HashSet<>();
        for (String id : p.getString(HIDDEN, "").split(",")) {
            try { if (!id.isEmpty()) out.add(Long.parseLong(id)); } catch (NumberFormatException ignored) { }
        }
        return out;
    }

    static void saveHidden(Context c, java.util.Set<Long> off) {
        StringBuilder b = new StringBuilder();
        for (Long id : off) b.append(b.length() > 0 ? "," : "").append(id);
        Notes.prefs(c).edit().putString(HIDDEN, b.toString()).apply();
    }

    static void setShown(Context c, long id, boolean on) {
        java.util.Set<Long> off = hidden(c);
        if (on) off.remove(id); else off.add(id);
        saveHidden(c, off);
        refresh(c);
    }

    /** Every calendar on the phone, for the Setup tab: [{id, name, account, color, on}], sorted by account. */
    static String calendars(Context c) {
        org.json.JSONArray out = new org.json.JSONArray();
        if (!allowed(c)) return out.toString();
        java.util.Set<Long> off = hidden(c);
        String[] cols = {CalendarContract.Calendars._ID, CalendarContract.Calendars.CALENDAR_DISPLAY_NAME,
                CalendarContract.Calendars.ACCOUNT_NAME, CalendarContract.Calendars.CALENDAR_COLOR};
        try (Cursor q = c.getContentResolver().query(CalendarContract.Calendars.CONTENT_URI, cols, null, null,
                CalendarContract.Calendars.ACCOUNT_NAME + " ASC, " + CalendarContract.Calendars.CALENDAR_DISPLAY_NAME + " ASC")) {
            while (q != null && q.moveToNext()) {
                org.json.JSONObject o = new org.json.JSONObject();
                o.put("id", q.getLong(0));
                o.put("name", q.getString(1) == null ? "Calendar" : q.getString(1));
                o.put("account", q.getString(2) == null ? "" : q.getString(2));
                o.put("color", String.format(Locale.ROOT, "#%06x", q.getInt(3) & 0xFFFFFF));
                o.put("on", !off.contains(q.getLong(0)));
                out.put(o);
            }
        } catch (Exception e) {
            // empty list: the card says no calendars found
        }
        return out.toString();
    }

    /** Opens the phone's calendar app on that day. */
    static Intent openDay(LocalDate day) {
        long t = day.atTime(9, 0).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli();
        Uri u = CalendarContract.CONTENT_URI.buildUpon().appendPath("time").appendPath(String.valueOf(t)).build();
        return new Intent(Intent.ACTION_VIEW).setData(u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    }

    static PendingIntent nav(Context c, String action, int id, int k) {
        Intent i = new Intent(c, CalendarWidget.class).setAction(action)
                .putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        return PendingIntent.getBroadcast(c, code(id, 60 + k), i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Unique request codes per widget so taps don't mix between two calendar widgets. */
    static int code(int id, int k) {
        return 100000 + (id % 20000) * 64 + k;
    }

    /** Redraw just after midnight so "today" moves. */
    static void scheduleMidnight(Context c) {
        Calendar at = Calendar.getInstance();
        at.add(Calendar.DAY_OF_MONTH, 1);
        at.set(Calendar.HOUR_OF_DAY, 0);
        at.set(Calendar.MINUTE, 0);
        at.set(Calendar.SECOND, 10);
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am != null) am.set(AlarmManager.RTC, at.getTimeInMillis(), tick(c));
    }

    static PendingIntent tick(Context c) {
        Intent i = new Intent(c, CalendarWidget.class).setAction(TICK);
        return PendingIntent.getBroadcast(c, 51, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
