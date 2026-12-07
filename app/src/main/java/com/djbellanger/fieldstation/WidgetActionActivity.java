package com.djbellanger.fieldstation;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.widget.Toast;

/** Invisible stop for to-do widget taps: checks a note off in place, or opens it in the app. */
public class WidgetActionActivity extends Activity {
    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        Intent i = getIntent();
        String op = i.getStringExtra("op");
        String file = i.getStringExtra("file");
        if ("check".equals(op) && file != null) {
            if (Notes.markDone(this, file)) {
                String title = i.getStringExtra("title");
                Toast.makeText(this, "Checked off" + (title == null ? "" : ": " + title), Toast.LENGTH_SHORT).show();
                ProblemsWidget.refresh(this);
            } else {
                Toast.makeText(this, "Couldn't check that off. Open the app and try there.", Toast.LENGTH_LONG).show();
            }
        } else if ("open".equals(op) && file != null) {
            Intent app = new Intent(this, MainActivity.class);
            app.putExtra("open", "note:" + file);
            app.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            startActivity(app);
        }
        finish();
        overridePendingTransition(0, 0);
    }
}
