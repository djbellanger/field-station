package com.djbellanger.fieldstation;

import android.content.Context;
import android.content.res.ColorStateList;
import android.os.Build;
import android.widget.RemoteViews;

import java.util.HashMap;
import java.util.Map;

/** Gives the home screen widgets the theme picked on the app's Style tab. */
final class WidgetStyle {
    /** Per theme and mode: background, panel, text, mid, outline, warning, alert. Same palettes as the app and the Pi. */
    static final Map<String, int[]> T = new HashMap<>();
    static {
        T.put("wasteland_d", new int[]{0xFF050B06, 0xFF0A180D, 0xFF50FF8C, 0xFF2DAA5A, 0xFF195A32, 0xFFFFC346, 0xFFFF5F4B});
        T.put("wasteland_l", new int[]{0xFFD6E8C8, 0xFFC4DAB6, 0xFF12461E, 0xFF286E37, 0xFF78A06E, 0xFF965F00, 0xFFAA281E});
        T.put("cyber_d", new int[]{0xFF0A0412, 0xFF1A0A28, 0xFF00F0FF, 0xFFFF3CC8, 0xFF5A2878, 0xFFFAEB28, 0xFFFF285A});
        T.put("cyber_l", new int[]{0xFFF5ECFF, 0xFFE6D7FA, 0xFF78008C, 0xFF0082A0, 0xFFBEA0DC, 0xFFAA7800, 0xFFC80046});
        T.put("medic_d", new int[]{0xFF0E1624, 0xFF162236, 0xFFE1EBF8, 0xFF6EAAEB, 0xFF3C5578, 0xFFFFBE50, 0xFFFF5F5F});
        T.put("medic_l", new int[]{0xFFFAFCFF, 0xFFEAF1FA, 0xFF102A50, 0xFF1E64BE, 0xFFAABED7, 0xFFBE6E00, 0xFFC81E28});
        T.put("amber_d", new int[]{0xFF0E0800, 0xFF1E1202, 0xFFFFB000, 0xFFC87800, 0xFF643C00, 0xFFFFE696, 0xFFFF5A3C});
        T.put("amber_l", new int[]{0xFFFAEED2, 0xFFF0E0BE, 0xFF6E3C00, 0xFFA05F00, 0xFFD2B482, 0xFFAA5A00, 0xFFB42814});
        T.put("bunker_d", new int[]{0xFF060E22, 0xFF0E1C3C, 0xFFFFD23C, 0xFF5A96E6, 0xFF284678, 0xFFFF9632, 0xFFFF5A50});
        T.put("bunker_l", new int[]{0xFFE8EEFA, 0xFFD6E0F4, 0xFF143278, 0xFFB48200, 0xFFA0AFD2, 0xFFBE6400, 0xFFBE2828});
        T.put("arctic_d", new int[]{0xFF08121C, 0xFF10202E, 0xFFC8F0FF, 0xFF6EC8F0, 0xFF325A78, 0xFFFFC878, 0xFFFF6E78});
        T.put("arctic_l", new int[]{0xFFF0F8FC, 0xFFDEEEF6, 0xFF144664, 0xFF288CBE, 0xFFAACDDE, 0xFFB46E14, 0xFFBE283C});
        T.put("tactical_d", new int[]{0xFF14160E, 0xFF222618, 0xFFD2C896, 0xFF8C965A, 0xFF464C2E, 0xFFE6AA3C, 0xFFDC5A3C});
        T.put("tactical_l", new int[]{0xFFE8E2C8, 0xFFDCD4B4, 0xFF373C1E, 0xFF646E37, 0xFFB4AF8C, 0xFFA06400, 0xFFAA321E});
        T.put("blueprint_d", new int[]{0xFF0A285A, 0xFF10346E, 0xFFEBF5FF, 0xFF96C8FF, 0xFF466EAA, 0xFFFFDC78, 0xFFFF8282});
        T.put("blueprint_l", new int[]{0xFFECF4FF, 0xFFDCEAFC, 0xFF0A3278, 0xFF2864BE, 0xFFAAC3E6, 0xFFAA6E00, 0xFFBE2828});
        T.put("hazard_d", new int[]{0xFF101010, 0xFF201E1C, 0xFFFF8C00, 0xFFE6E6DC, 0xFF504C46, 0xFFFFD700, 0xFFFF4632});
        T.put("hazard_l", new int[]{0xFFF5F3EE, 0xFFE8E4DC, 0xFF1E1E1E, 0xFFDC6E00, 0xFFBEB9AF, 0xFFBE7800, 0xFFC82814});
        T.put("night_d", new int[]{0xFF0A0000, 0xFF1A0404, 0xFFFF3C32, 0xFFB42823, 0xFF5A1412, 0xFFFF783C, 0xFFFFA078});
        T.put("night_l", new int[]{0xFFFAE8E6, 0xFFF0D7D4, 0xFF780A0A, 0xFFAA2823, 0xFFD7AAA5, 0xFFAA4600, 0xFFC81E14});
        T.put("jasper_d", new int[]{0xFF0B1220, 0xFF121C2E, 0xFF4FD1FF, 0xFF8FB3D9, 0xFF2A3B55, 0xFFFFC857, 0xFFFF6B6B});
        T.put("jasper_l", new int[]{0xFFF3F7FC, 0xFFE2EBF6, 0xFF00648C, 0xFF3C5A7D, 0xFFAFC3DC, 0xFFAA6E00, 0xFFBE2832});
    }

    final int bg, panel, ink, mid, line, warn;

    private WidgetStyle(int[] p) {
        bg = p[0]; panel = p[1]; ink = p[2]; mid = p[3]; line = p[4]; warn = p[5];
    }

    static WidgetStyle get(Context c) {
        // Custom colors from the app (synced with the Pi's .state.json), if set: "#rrggbb" x 7, comma separated
        String custom = Notes.prefs(c).getString("colors", null);
        if (custom != null) {
            try {
                String[] h = custom.split(",");
                int[] p = new int[7];
                for (int i = 0; i < 7; i++) p[i] = 0xFF000000 | Integer.parseInt(h[i].trim().substring(1), 16);
                return new WidgetStyle(p);
            } catch (Exception e) {
                // fall back to the theme's own palette
            }
        }
        String theme = Notes.prefs(c).getString("theme", "wasteland");
        boolean dark = Notes.prefs(c).getBoolean("dark", true);
        int[] p = T.get(theme + (dark ? "_d" : "_l"));
        return new WidgetStyle(p != null ? p : T.get("wasteland_d"));
    }

    /** Saves the exact colors the app is showing (overrides and outline included), for the widgets. */
    static void saveColors(Context c, String csv) {
        Notes.prefs(c).edit().putString("colors", csv).apply();
    }

    /** Recolours a view's rounded background (Android 12+; older phones keep the default green). */
    static void tint(RemoteViews v, int viewId, int color) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            v.setColorStateList(viewId, "setBackgroundTintList", ColorStateList.valueOf(color));
        }
    }

    static void save(Context c, String theme, boolean dark) {
        Notes.prefs(c).edit().putString("theme", theme).putBoolean("dark", dark).apply();
    }
}
