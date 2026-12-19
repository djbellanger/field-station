package com.djbellanger.fieldstation;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.SharedPreferences;

import com.google.android.gms.wearable.Node;

import org.json.JSONObject;

/**
 * Auto-update for the watch (#38). Every 6 hours, with internet: if GitHub has a newer watch build and the watch
 * is near (Bluetooth), the phone sends it. The watch installs it, or asks for one tap if Android wants that.
 * The same build is sent at most once a day, so a watch that keeps refusing isn't sent it over and over.
 * Settings come from the Watch card: auto on/off and the shared Test builds switch.
 */
public class WatchAutoJob extends JobService {
    static final int ID = 7702;
    static final String PREFS = "watch_auto";
    static final long EVERY = 6L * 3600 * 1000;
    static final long RESEND = 20L * 3600 * 1000;

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static boolean on(Context c) { return prefs(c).getBoolean("on", true); }

    /** From the Watch card. */
    static void set(Context c, boolean on, boolean includeTest) {
        prefs(c).edit().putBoolean("on", on).putBoolean("test", includeTest).apply();
        schedule(c);
    }

    /** Safe to call often: keeps the job that is already scheduled. */
    static void schedule(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (js == null) return;
        if (!on(c)) { js.cancel(ID); return; }
        if (js.getPendingJob(ID) != null) return;
        JobInfo job = new JobInfo.Builder(ID, new ComponentName(c, WatchAutoJob.class))
                .setPeriodic(EVERY)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPersisted(true)
                .build();
        try {
            js.schedule(job);
        } catch (Exception ignored) { }
    }

    @Override
    public boolean onStartJob(JobParameters p) {
        Context c = getApplicationContext();
        new Thread(() -> {
            try { run(c); } catch (Exception ignored) { }
            jobFinished(p, false);
        }).start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters p) {
        return false;   // the next run tries again
    }

    /** One auto-update pass. Blocks. */
    static void run(Context c) throws Exception {
        if (!on(c)) return;
        Node n = WatchUpdate.watch(c);
        if (n == null || !n.isNearby()) return;   // big transfer: only over Bluetooth
        JSONObject info = new JSONObject(WatchUpdate.check(c, prefs(c).getBoolean("test", true)));
        if (!info.optBoolean("available")) return;
        String tag = info.optString("tag");
        SharedPreferences p = prefs(c);
        if (tag.equals(p.getString("sent", "")) && System.currentTimeMillis() - p.getLong("sentAt", 0) < RESEND) return;
        p.edit().putString("sent", tag).putLong("sentAt", System.currentTimeMillis()).apply();
        WatchUpdate.send(c, info.optString("url"), (phase, pct) -> { });
    }
}
