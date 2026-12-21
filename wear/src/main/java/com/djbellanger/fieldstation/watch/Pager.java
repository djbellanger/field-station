package com.djbellanger.fieldstation.watch;

import android.annotation.SuppressLint;
import android.content.Context;
import android.os.SystemClock;
import android.view.HapticFeedbackConstants;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.VelocityTracker;
import android.view.View;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;

/**
 * Full-screen pages you swipe between, left and right (#38, Part B: one screen per item).
 * Snaps to the nearest page, or the next one on a quick flick. Swiping right on the first page closes the app,
 * the way Wear OS apps normally close (the system swipe is off so it doesn't fight the pages).
 * The rotating bezel turns pages too: each click is one whole page, with a tick you feel.
 */
class Pager extends HorizontalScrollView {
    interface Listener {
        void onPage(int page);
        void onSwipeOutLeftEdge();
    }

    private final LinearLayout row;
    private final int pageWidth;
    private VelocityTracker vt;
    private int page;
    private Listener listener;
    private long lastClick;
    private static final long CLICK_GAP_MS = 90;     // one bezel click can arrive as a burst of small turns

    Pager(Context c) {
        super(c);
        pageWidth = c.getResources().getDisplayMetrics().widthPixels;
        setHorizontalScrollBarEnabled(false);
        setOverScrollMode(OVER_SCROLL_NEVER);
        row = new LinearLayout(c);
        row.setOrientation(LinearLayout.HORIZONTAL);
        addView(row, new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.MATCH_PARENT));
    }

    void setListener(Listener l) { listener = l; }

    void addPage(View v) {
        row.addView(v, new LinearLayout.LayoutParams(pageWidth, LinearLayout.LayoutParams.MATCH_PARENT));
    }

    int page() { return page; }

    void go(int p, boolean smooth) {
        p = Math.max(0, Math.min(row.getChildCount() - 1, p));
        page = p;
        if (smooth) smoothScrollTo(p * pageWidth, 0);
        else post(() -> scrollTo(page * pageWidth, 0));
        if (listener != null) listener.onPage(p);
    }

    /** A bezel (or crown) turn: one click is one full page. Clockwise goes forward. True if it was a turn. */
    boolean rotary(MotionEvent ev) {
        if (ev.getAction() != MotionEvent.ACTION_SCROLL || !ev.isFromSource(InputDevice.SOURCE_ROTARY_ENCODER)) return false;
        float turn = -ev.getAxisValue(MotionEvent.AXIS_SCROLL);
        long now = SystemClock.uptimeMillis();
        if (turn == 0 || now - lastClick < CLICK_GAP_MS) return true;
        lastClick = now;
        int target = page + (turn > 0 ? 1 : -1);
        if (target < 0 || target >= row.getChildCount()) return true;   // the ends: nothing to turn to
        performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
        go(target, true);
        return true;
    }

    @SuppressLint("ClickableViewAccessibility")
    @Override
    public boolean onTouchEvent(MotionEvent ev) {
        if (vt == null) vt = VelocityTracker.obtain();
        vt.addMovement(ev);
        boolean handled = super.onTouchEvent(ev);
        int a = ev.getActionMasked();
        if (a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_CANCEL) {
            vt.computeCurrentVelocity(1000);
            float vx = vt.getXVelocity();
            vt.recycle();
            vt = null;
            int x = getScrollX();
            int base = x / pageWidth;
            int target;
            float fast = 600 * getResources().getDisplayMetrics().density;
            if (vx < -fast) target = base + 1;
            else if (vx > fast) target = (x % pageWidth == 0) ? base - 1 : base;
            else target = Math.round((float) x / pageWidth);
            if (target < 0 && page == 0 && listener != null) {
                listener.onSwipeOutLeftEdge();
                return true;
            }
            go(target, true);
            return true;
        }
        return handled;
    }
}
