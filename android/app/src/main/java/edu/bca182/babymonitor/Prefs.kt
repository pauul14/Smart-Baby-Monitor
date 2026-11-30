package edu.bca182.babymonitor

import android.content.Context
import androidx.core.content.edit
import java.util.UUID

/** Local settings. The app token is a LAN secret stored in app-private storage (not backed up:
 *  android:allowBackup="false"). Alert-sound preferences are local to this phone. */
class Prefs(ctx: Context) {
    private val p = ctx.getSharedPreferences("bm", Context.MODE_PRIVATE)
    var serverUrl: String
        get() = p.getString("server", "") ?: ""
        set(v) = p.edit { putString("server", v.trim()) }
    var token: String
        get() = p.getString("token", "") ?: ""
        set(v) = p.edit { putString("token", v.trim()) }
    var lastNotifiedAlertId: Long
        get() = p.getLong("last_alert", 0)
        set(v) = p.edit { putLong("last_alert", v) }
    var monitoring: Boolean
        get() = p.getBoolean("monitoring", false)
        set(v) = p.edit { putBoolean("monitoring", v) }
    /** History reset point on THIS phone only (entries up to it are hidden here; the server keeps them). 0 = none. */
    var historyResetAtMs: Long
        get() = p.getLong("history_reset_at", 0)
        set(v) = p.edit { putLong("history_reset_at", v) }
    /** Appearance only (Home header toggle); dark by default. */
    var lightMode: Boolean
        get() = p.getBoolean("light_mode", false)
        set(v) = p.edit { putBoolean("light_mode", v) }
    var notifyEnvironment: Boolean
        get() = p.getBoolean("notify_env", true)
        set(v) = p.edit { putBoolean("notify_env", v) }
    val clientId: String
        get() = p.getString("client_id", null) ?: ("phone-" + UUID.randomUUID().toString().take(8)).also {
            p.edit { putString("client_id", it) }
        }
    fun configured() = serverUrl.startsWith("https://") && token.isNotEmpty()
    fun api(ctx: Context) = ApiClient(ctx.applicationContext, serverUrl, token)
}
