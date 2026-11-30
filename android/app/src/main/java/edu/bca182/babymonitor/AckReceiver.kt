package edu.bca182.babymonitor

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationManagerCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/** "Acknowledge" action on an alert notification: POSTs the ack off the main thread. */
class AckReceiver : BroadcastReceiver() {
    companion object { const val EXTRA_ALERT_ID = "alert_id" }

    override fun onReceive(ctx: Context, intent: Intent) {
        val id = intent.getLongExtra(EXTRA_ALERT_ID, -1)
        if (id <= 0) return
        val pending = goAsync()
        CoroutineScope(Dispatchers.IO).launch {
            try {
                val prefs = Prefs(ctx)
                if (prefs.configured()) {
                    prefs.api(ctx).ack(id)
                    NotificationManagerCompat.from(ctx).cancel(id.toInt())
                }
            } catch (_: Exception) {
                // left visible: the user can acknowledge from the app when the server is reachable
            } finally {
                pending.finish()
            }
        }
    }
}
