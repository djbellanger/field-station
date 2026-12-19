package com.djbellanger.fieldstation.watch;

import com.google.android.gms.wearable.CapabilityInfo;
import com.google.android.gms.wearable.DataEvent;
import com.google.android.gms.wearable.DataEventBuffer;
import com.google.android.gms.wearable.WearableListenerService;

/** Runs with the watch app closed (#38): answers from the phone, and resends when the phone shows up again. */
public class SyncService extends WearableListenerService {
    @Override
    public void onDataChanged(DataEventBuffer events) {
        for (DataEvent e : events) {
            if (e.getType() == DataEvent.TYPE_CHANGED) Sync.onAck(this, e.getDataItem());
        }
    }

    /** The phone app advertises "fieldstation_phone"; this fires when it connects or drops. */
    @Override
    public void onCapabilityChanged(CapabilityInfo info) {
        if (info.getNodes().isEmpty()) return;
        Sync.catchUpAcks(this);
        Sync.resendAll(this);
    }
}
