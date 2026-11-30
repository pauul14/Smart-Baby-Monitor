package edu.bca182.babymonitor

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat

/** System notification channels and posting. Every alert notification is labelled
 *  "Baby monitor (classroom prototype)" so it is never mistaken for a certified device. */
object Notifier {
    const val CH_CRY = "cry_alerts"
    const val CH_ENV = "environment_alerts"
    const val CH_FAULT = "device_faults"
    const val CH_SERVICE = "monitoring_service"
    const val SERVICE_ID = 1

    fun createChannels(ctx: Context) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH_CRY, "Crying alerts", NotificationManager.IMPORTANCE_HIGH)
            .apply { description = "Possible baby crying detected by the monitor" })
        nm.createNotificationChannel(NotificationChannel(CH_FAULT, "Monitor faults / offline", NotificationManager.IMPORTANCE_HIGH)
            .apply { description = "Sensor, microphone or connection problems: the room is NOT being monitored" })
        nm.createNotificationChannel(NotificationChannel(CH_ENV, "Room conditions", NotificationManager.IMPORTANCE_DEFAULT)
            .apply { description = "Temperature, humidity, sensor placement" })
        nm.createNotificationChannel(NotificationChannel(CH_SERVICE, "Monitoring active", NotificationManager.IMPORTANCE_LOW)
            .apply { description = "Shown while the app is checking the monitor" })
    }

    fun channelFor(a: Alert): String = when (a.kind) {
        "cry", "test" -> CH_CRY
        "offline", "sensor_fault", "audio_fault", "queue_overflow" -> CH_FAULT
        else -> CH_ENV
    }

    /** Returns true if the notification was posted (permission granted and channel enabled). */
    fun postAlert(ctx: Context, a: Alert): Boolean {
        val nmc = NotificationManagerCompat.from(ctx)
        if (!nmc.areNotificationsEnabled()) return false
        val open = PendingIntent.getActivity(ctx, a.id.toInt(), Intent(ctx, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)
        val ack = PendingIntent.getBroadcast(ctx, a.id.toInt(),
            Intent(ctx, AckReceiver::class.java).putExtra(AckReceiver.EXTRA_ALERT_ID, a.id), PendingIntent.FLAG_IMMUTABLE)
        val n = NotificationCompat.Builder(ctx, channelFor(a))
            .setSmallIcon(R.drawable.ic_monitor)
            .setColor(ContextCompat.getColor(ctx, if (channelFor(a) == CH_CRY) R.color.notif_alert else R.color.notif_accent))
            .setContentTitle(a.title)
            .setContentText(a.body)
            .setSubText("Baby monitor (classroom prototype)")
            .setStyle(NotificationCompat.BigTextStyle().bigText(a.body + "\nNot a medical device - check the baby in person."))
            .setPriority(if (a.priority == "high") NotificationCompat.PRIORITY_HIGH else NotificationCompat.PRIORITY_DEFAULT)
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setContentIntent(open)
            .setAutoCancel(true)
            .addAction(0, "Acknowledge", ack)
            .build()
        return try {
            nmc.notify(a.id.toInt(), n)
            true
        } catch (e: SecurityException) {
            false
        }
    }

    fun serviceNotification(ctx: Context, text: String) = NotificationCompat.Builder(ctx, CH_SERVICE)
        .setSmallIcon(R.drawable.ic_monitor)
        .setColor(ContextCompat.getColor(ctx, R.color.notif_accent))
        .setContentTitle("Baby monitor: monitoring active")
        .setContentText(text)
        .setOngoing(true)
        .setContentIntent(PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE))
        .build()
}
