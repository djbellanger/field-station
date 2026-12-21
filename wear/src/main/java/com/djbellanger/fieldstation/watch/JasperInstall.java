package com.djbellanger.fieldstation.watch;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.MessageDigest;

/**
 * Puts the JASPER watch app on the watch the first time, with no computer: Field Station's phone app sends it
 * here at /jasper/<sha256>, the same way it sends Field Station's own updates. After that, JASPER updates
 * itself from the JASPER phone app. Only JASPER's app, signed with JASPER's key, is accepted.
 */
final class JasperInstall {
    static final String PKG = "com.djbellanger.jasper";
    /** SHA-256 of the certificate JASPER's releases are signed with. */
    static final String CERT = "aa111e40bae21d95e91a8442b8d7ba785ce6c18e21c342c2e716182b01a08998";

    private JasperInstall() { }

    static File file(Context c) { return new File(UpdateService.dir(c), "jasper.apk"); }

    /** Null if f is JASPER's watch app, signed by JASPER, else what is wrong in words for the phone's screen. */
    static String check(Context c, File f, String sha) {
        try {
            if (!f.exists() || f.length() == 0) return "JASPER didn't arrive. Try again.";
            if (!sha.equalsIgnoreCase(UpdateService.sha256(f))) return "JASPER arrived damaged. Try again.";
            PackageInfo got = c.getPackageManager().getPackageArchiveInfo(f.getPath(), PackageManager.GET_SIGNING_CERTIFICATES);
            if (got == null) return "That file isn't an app.";
            if (!PKG.equals(got.packageName)) return "That file isn't the JASPER watch app.";
            if (got.signingInfo == null) return "The JASPER app isn't signed.";
            for (Signature s : got.signingInfo.getApkContentsSigners()) {
                MessageDigest md = MessageDigest.getInstance("SHA-256");
                StringBuilder hex = new StringBuilder();
                for (byte b : md.digest(s.toByteArray())) hex.append(String.format("%02x", b));
                if (!CERT.equals(hex.toString())) return "That JASPER app isn't signed with JASPER's key.";
            }
            return null;
        } catch (Exception e) {
            return "The watch couldn't check JASPER.";
        }
    }

    /** Starts the install; Android asks for a tap on the watch (a first install always does). Blocks. */
    static void commit(Context c, File f) {
        WatchInfo.update(c, "installing", "Installing JASPER on the watch...");
        PackageInstaller pi = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(PKG);
        params.setSize(f.length());
        try {
            int id = pi.createSession(params);
            try (PackageInstaller.Session s = pi.openSession(id)) {
                try (InputStream in = new FileInputStream(f); OutputStream out = s.openWrite("base.apk", 0, f.length())) {
                    byte[] buf = new byte[65536];
                    int r;
                    while ((r = in.read(buf)) > 0) out.write(buf, 0, r);
                    s.fsync(out);
                }
                Intent done = new Intent(c, InstallReceiver.class).putExtra("jasper", true);
                PendingIntent cb = PendingIntent.getBroadcast(c, 4, done,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE);
                s.commit(cb.getIntentSender());
            }
        } catch (Exception e) {
            WatchInfo.update(c, "error", "The watch couldn't start installing JASPER: " + e.getClass().getSimpleName()
                    + (e.getMessage() == null ? "" : " " + e.getMessage()));
        }
    }
}
