package edu.bca182.babymonitor

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Display rules (pure functions, unit-tested). A value is never shown as normal unless its quality is "ok". */
object Format {
    fun value(v: Double?, quality: String, unit: String, decimals: Int = 1): String = when {
        quality == "fault" -> "SENSOR FAULT"
        quality == "stale" -> "STALE"
        quality != "ok" || v == null -> "--"
        else -> String.format(Locale.US, "%.${decimals}f %s", v, unit).trim()
    }

    /** "Last device update" line; staleness is decided by the backend's stale flag and re-checked locally. */
    fun lastUpdate(lastUpdateMs: Long?, nowServerMs: Long, staleAfterS: Int): Pair<String, Boolean> {
        if (lastUpdateMs == null) return "No data received yet" to true
        val ageS = ((nowServerMs - lastUpdateMs).coerceAtLeast(0)) / 1000
        val stale = ageS > staleAfterS
        val t = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date(lastUpdateMs))
        val age = when {
            ageS < 60 -> "${ageS}s ago"
            ageS < 3600 -> "${ageS / 60} min ago"
            else -> "${ageS / 3600} h ago"
        }
        return ("Last update $t ($age)" + if (stale) " · not current" else "") to stale
    }

    fun time(ms: Long): String = SimpleDateFormat("MMM d HH:mm:ss", Locale.getDefault()).format(Date(ms))

    fun eventLine(e: HistoryEvent): String {
        val what = e.type.replace('_', ' ')
        val st = if (e.state == "point") "" else " ${e.state}"
        val extra = buildList {
            e.value?.let { add(String.format(Locale.US, "value %.2f", it)) }
            e.confidence?.let { add(String.format(Locale.US, "confidence %.2f", it)) }
            if (e.detail.isNotEmpty()) add(e.detail)
        }.joinToString(", ")
        return "${time(e.capturedAtMs)}  $what$st" + if (extra.isNotEmpty()) "  ($extra)" else ""
    }

    /** Alerts that should produce a new system notification: id above the last notified id. */
    fun newAlerts(items: List<Alert>, lastNotifiedId: Long): List<Alert> =
        items.filter { it.id > lastNotifiedId && it.status == "open" }.sortedBy { it.id }
}
