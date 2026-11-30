package edu.bca182.babymonitor

import org.json.JSONObject
import java.util.Locale

/** Quiet overview (Home) and the detail pages, as pure functions (unit-tested). Built on [DashState] so the
 *  truth rules are shared: no invented readings, and unknown / not current / offline never read as normal. */
/** [readings] = the headline is measured values (kept neutral); otherwise it is a state and carries the tone. */
data class CardText(val headline: String, val sub: String, val tone: Tone, val readings: Boolean = false,
                    val waiting: Boolean = false)

data class AlertsSummary(val count: Int, val text: String, val tone: Tone)

data class RoomRow(val label: String, val value: String, val unit: String, val status: String, val tone: Tone,
                   val threshold: String)

data class KV(val label: String, val value: String, val tone: Tone = Tone.NEUTRAL)

object Home {
    /** One line: server first, then the board. Monitoring is shown by its own control. */
    fun connection(d: DashState): Pair<String, Tone> = when (d.cryState) {
        CryState.CHECKING -> "Checking connection…" to Tone.NEUTRAL
        CryState.SETUP -> "Not set up · open Settings" to Tone.NEUTRAL
        CryState.NO_SERVER -> "Server not answering" to Tone.WARN
        CryState.WAITING -> "Server connected · no board yet" to Tone.NEUTRAL
        CryState.OFFLINE -> "Server connected · board offline" to Tone.DANGER
        CryState.STALE -> "Server connected · board data stale" to Tone.WARN
        else -> if (d.board == "Fault") "Server connected · board fault" to Tone.WARN
                else "Server connected · board online" to Tone.OK
    }

    fun sound(d: DashState): CardText = when (d.cryState) {
        CryState.CHECKING -> CardText("Checking…", "Connecting to the server", Tone.NEUTRAL)
        CryState.SETUP -> CardText("Not set up", "Add the server in Settings", Tone.NEUTRAL)
        CryState.NO_SERVER -> CardText("Unknown", "Server not answering", Tone.WARN)
        CryState.WAITING -> CardText("Waiting", "Listening starts when the board connects", Tone.NEUTRAL, waiting = true)
        CryState.LISTENING -> CardText("Listening", "No crying detected", Tone.OK)
        CryState.CRY -> CardText("Possible crying", "Check the baby now", Tone.DANGER)
        CryState.STALE -> CardText("Not current", "No new data from the board", Tone.WARN)
        CryState.OFFLINE -> CardText("Board offline", "Can't hear the room", Tone.DANGER)
        CryState.FAULT -> CardText("Audio fault", "The board can't listen", Tone.WARN)
    }

    private fun isRoomAlert(a: Alert) = a.kind != "cry" && a.kind != "offline"

    fun room(d: DashState, alerts: List<Alert>): CardText {
        when (d.cryState) {
            CryState.CHECKING -> return CardText("Checking…", "Connecting to the server", Tone.NEUTRAL)
            CryState.SETUP -> return CardText("Not set up", "Add the server in Settings", Tone.NEUTRAL)
            CryState.NO_SERVER -> return CardText("Unknown", "Server not answering", Tone.WARN)
            CryState.WAITING -> return CardText("Waiting", "Readings appear when the board connects", Tone.NEUTRAL, waiting = true)
            CryState.STALE -> return CardText("Not current", "No new data from the board", Tone.WARN)
            CryState.OFFLINE -> return CardText("Board offline", "Readings not current", Tone.DANGER)
            else -> {}
        }
        val t = d.tiles
        val parts = listOfNotNull(
            t["temp"]?.takeIf { it.value != Dashboard.DASH }?.let { "${it.value} °C" },
            t["rh"]?.takeIf { it.value != Dashboard.DASH }?.let { "${it.value} %" },
        )
        val headline = parts.joinToString(" · ").ifEmpty { Dashboard.DASH }
        val names = mapOf("temp" to "Temperature", "rh" to "Humidity", "light" to "Light", "tilt" to "Tilt", "prox" to "Sensor cover")
        val faulty = names.filterKeys { t[it]?.note == "Sensor fault" }.values
        val roomAlert = alerts.firstOrNull(::isRoomAlert)
        return when {
            faulty.isNotEmpty() -> CardText(headline, faulty.joinToString() + " sensor fault", Tone.WARN, readings = parts.isNotEmpty())
            roomAlert != null -> CardText(headline, roomAlert.title, Tone.WARN, readings = parts.isNotEmpty())
            parts.isEmpty() -> CardText(headline, "No room readings yet", Tone.NEUTRAL)
            else -> CardText(headline, "No room alerts", Tone.OK, readings = true)
        }
    }

    /** Real count of open alerts; urgent ones (crying, board offline) first and red. */
    fun alerts(alerts: List<Alert>): AlertsSummary {
        if (alerts.isEmpty()) return AlertsSummary(0, "No active alerts", Tone.NEUTRAL)
        val top = alerts.sortedBy { if (Dashboard.alertTone(it) == Tone.DANGER) 0 else 1 }.first()
        val tone = if (alerts.any { Dashboard.alertTone(it) == Tone.DANGER }) Tone.DANGER else Tone.WARN
        val more = if (alerts.size > 1) " · +${alerts.size - 1} more" else ""
        return AlertsSummary(alerts.size, top.title + more, tone)
    }
}

object Detail {
    private val SENSORS = listOf(
        Triple("temp", "Temperature", "°C"), Triple("rh", "Humidity", "%"), Triple("light", "Light", "lx"),
        Triple("tilt", "Tilt", "°"), Triple("prox", "Sensor cover", ""),
    )

    private fun num(o: JSONObject?, k: String, dec: Int): String? =
        if (o == null || !o.has(k) || o.isNull(k)) null else String.format(Locale.US, "%.${dec}f", o.optDouble(k))

    /** The thresholds the board reported for its first device (null until reported). */
    fun deviceSettings(settings: JSONObject?): JSONObject? =
        settings?.optJSONObject("device_alert_settings")?.let { d -> d.keys().asSequence().mapNotNull { d.optJSONObject(it) }.firstOrNull() }

    fun threshold(key: String, c: JSONObject?): String {
        fun range(hi: String?, lo: String?, unit: String) = when {
            hi == null && lo == null -> "Threshold not reported yet"
            else -> "Alert above ${hi ?: Dashboard.DASH} $unit · below ${lo ?: Dashboard.DASH} $unit"
        }
        return when (key) {
            "temp" -> range(num(c, "temp_high_c", 1), num(c, "temp_low_c", 1), "°C")
            "rh" -> range(num(c, "rh_high_pct", 0), num(c, "rh_low_pct", 0), "%")
            "prox" -> "Raw proximity count · no alert threshold"
            else -> "No alert threshold"
        }
    }

    fun roomRows(d: DashState, settings: JSONObject?): List<RoomRow> {
        val c = deviceSettings(settings)
        return SENSORS.map { (key, label, unit) ->
            val t = d.tiles.getValue(key)
            val status = when {
                t.value != Dashboard.DASH -> "Current"
                t.note.isNotEmpty() -> t.note
                d.roomNote.isNotEmpty() -> ""          // shared reason: stated once on the page
                else -> "No reading"
            }
            val tone = if (t.value != Dashboard.DASH) Tone.OK else if (t.tone == Tone.WARN) Tone.WARN else Tone.NEUTRAL
            RoomRow(label, t.value, if (t.value == Dashboard.DASH) "" else unit, status, tone, threshold(key, c))
        }
    }

    fun soundRows(d: DashState, dev: DeviceStatus?, settings: JSONObject?): List<KV> {
        val c = deviceSettings(settings)
        val audio = when {
            dev == null -> Dashboard.DASH
            dev.faults.any { f -> f.lowercase(Locale.US).let { "audio" in it || "mic" in it } } -> "Fault"
            d.cryState == CryState.LISTENING || d.cryState == CryState.CRY -> "OK"
            else -> "Not current"
        }
        val windows = if (c == null || !c.has("cry_confirm_windows")) Dashboard.DASH else "${c.optInt("cry_confirm_windows")} of 3 windows"
        return listOf(
            KV("Audio input", audio, if (audio == "Fault") Tone.WARN else Tone.NEUTRAL),
            KV("Last update", d.update.removePrefix("Last update ").ifEmpty { Dashboard.DASH }, if (d.updateStale) Tone.WARN else Tone.NEUTRAL),
            KV("Crying threshold", num(c, "cry_threshold", 2) ?: Dashboard.DASH),
            KV("Confirmation", windows),
            KV("Repeat suppression", num(c, "cry_suppress_s", 0)?.let { "$it s" } ?: Dashboard.DASH),
        )
    }

    fun connectionRows(d: DashState, dev: DeviceStatus?, serverUrl: String, monitoring: Boolean, reason: String?): Triple<List<KV>, List<KV>, List<KV>> {
        val server = listOf(
            KV("Status", d.server, d.serverTone),
            KV("Address", serverUrl.ifEmpty { Dashboard.DASH }),
        ) + (reason?.let { listOf(KV("Problem", it, Tone.WARN)) } ?: emptyList())
        val board = listOf(
            KV("Status", d.board, d.boardTone),
            KV("Last update", d.update.removePrefix("Last update ").ifEmpty { Dashboard.DASH }, if (d.updateStale) Tone.WARN else Tone.NEUTRAL),
            KV("Board Wi-Fi", dev?.wifiRssi?.takeIf { d.cryState !in setOf(CryState.OFFLINE, CryState.STALE) }?.let { "$it dBm" } ?: Dashboard.DASH),
            KV("Firmware", dev?.fw ?: Dashboard.DASH),
            KV("Device", dev?.deviceId ?: Dashboard.DASH),
        ) + (dev?.faults?.takeIf { it.isNotEmpty() }?.let { listOf(KV("Faults", it.joinToString(), Tone.WARN)) } ?: emptyList())
        val mon = listOf(KV("Background monitoring", if (monitoring) "On" else "Off", if (monitoring) Tone.OK else Tone.NEUTRAL))
        return Triple(server, board, mon)
    }
}
