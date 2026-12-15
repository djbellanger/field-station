package com.djbellanger.fieldstation;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.provider.CalendarContract;

/** Redraws the calendar widget soon after any calendar on the phone changes (a new event, a sync). */
public class CalendarJob extends JobService {
    static final int ID = 7701;

    static void schedule(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (js == null || !CalendarWidget.allowed(c)) return;
        JobInfo job = new JobInfo.Builder(ID, new ComponentName(c, CalendarJob.class))
                .addTriggerContentUri(new JobInfo.TriggerContentUri(CalendarContract.CONTENT_URI,
                        JobInfo.TriggerContentUri.FLAG_NOTIFY_FOR_DESCENDANTS))
                .setTriggerContentUpdateDelay(3000)
                .setTriggerContentMaxDelay(30000)
                .build();
        try {
            js.schedule(job);
        } catch (Exception e) {
            // the 30 minute widget update still keeps it fresh
        }
    }

    static void cancel(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (js != null) js.cancel(ID);
    }

    @Override
    public boolean onStartJob(JobParameters p) {
        CalendarWidget.refresh(this);   // draws on its own thread and schedules the next watch
        return false;
    }

    @Override
    public boolean onStopJob(JobParameters p) {
        return false;
    }
}
