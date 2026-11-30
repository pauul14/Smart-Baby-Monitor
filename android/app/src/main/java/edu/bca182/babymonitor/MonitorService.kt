package edu.bca182.babymonitor

import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

/**
 * Foreground service that polls the LAN backend every POLL_MS while the user has switched
 * monitoring ON, and posts system notifications for new alerts (debounced by the backend).
 * Lifecycle (documented and tested on the real phone): runs until the user stops monitoring.
 * It does NOT run after "Force stop", if the OS kills the app, or after a reboot (no boot
 * receiver); the ongoing notification shows that monitoring is active.
 */
class MonitorService : Service() {
    companion object {
        const val POLL_MS = 5000L
        fun start(ctx: Context) = ctx.startForegroundService(Intent(ctx, MonitorService::class.java))
        fun stop(ctx: Context) = ctx.stopService(Intent(ctx, MonitorService::class.java))
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var loopJob: Job? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        Notifier.createChannels(this)
        val n = Notifier.serviceNotification(this, "Checking the monitor every ${POLL_MS / 1000} s")
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(Notifier.SERVICE_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(Notifier.SERVICE_ID, n)
        }
        if (loopJob?.isActive != true) loopJob = scope.launch { loop() }
        return START_STICKY
    }

    private suspend fun loop() {
        val prefs = Prefs(this)
        while (scope.isActive && prefs.monitoring) {
            if (prefs.configured()) {
                try {
                    val api = prefs.api(this)
                    val items = api.alertsAfter(prefs.lastNotifiedAlertId)
                    for (a in Format.newAlerts(items, prefs.lastNotifiedAlertId)) {
                        val env = Notifier.channelFor(a) == Notifier.CH_ENV
                        if (!env || prefs.notifyEnvironment) {
                            if (Notifier.postAlert(this, a)) {
                                runCatching { api.deliveryReceipt(a.id, prefs.clientId, System.currentTimeMillis()) }
                            }
                        }
                        prefs.lastNotifiedAlertId = a.id
                    }
                    updateServiceText("Last check OK ${Format.time(System.currentTimeMillis())}")
                } catch (e: Exception) {
                    updateServiceText("Cannot reach the monitor server: ${e.message ?: e.javaClass.simpleName}")
                }
            } else {
                updateServiceText("Not configured: open Settings")
            }
            delay(POLL_MS)
        }
        stopSelf()
    }

    private fun updateServiceText(t: String) {
        val nm = getSystemService(android.app.NotificationManager::class.java)
        nm.notify(Notifier.SERVICE_ID, Notifier.serviceNotification(this, t))
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }
}
