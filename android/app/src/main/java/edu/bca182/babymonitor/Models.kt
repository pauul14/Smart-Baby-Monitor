package edu.bca182.babymonitor

import org.json.JSONObject

/** Parsed backend responses (backend/app/main.py). Pure Kotlin + org.json: unit-testable. */
data class Reading(
    val capturedAtMs: Long,
    val tempC: Double?, val rhPct: Double?, val lux: Double?, val prox: Int?, val tiltDeg: Double?,
    val qTemp: String, val qRh: String, val qLight: String, val qProx: String, val qImu: String,
)

data class Alert(
    val id: Long, val kind: String, val priority: String, val title: String, val body: String,
    val createdAtMs: Long, val status: String, val occurrences: Int, val ackedBy: String?,
)

data class DeviceStatus(
    val deviceId: String, val online: Boolean, val lastUpdateMs: Long?, val ageS: Double?, val stale: Boolean,
    val staleAfterS: Int, val state: String?, val faults: List<String>, val wifiRssi: Int?, val fw: String?,
    val latest: Reading?, val cryActive: Boolean,
)

data class StatusResponse(val serverTimeMs: Long, val devices: List<DeviceStatus>, val openAlerts: List<Alert>)

data class HistoryEvent(val capturedAtMs: Long, val type: String, val state: String, val value: Double?,
                        val confidence: Double?, val detail: String)

private fun JSONObject.optDoubleOrNull(k: String): Double? = if (isNull(k) || !has(k)) null else optDouble(k)
private fun JSONObject.optIntOrNull(k: String): Int? = if (isNull(k) || !has(k)) null else optInt(k)
private fun JSONObject.optLongOrNull(k: String): Long? = if (isNull(k) || !has(k)) null else optLong(k)
private fun JSONObject.optStringOrNull(k: String): String? = if (isNull(k) || !has(k)) null else optString(k)

object Parse {
    fun reading(o: JSONObject) = Reading(
        o.optLong("captured_at_ms"), o.optDoubleOrNull("temp_c"), o.optDoubleOrNull("rh_pct"), o.optDoubleOrNull("lux"),
        o.optIntOrNull("prox"), o.optDoubleOrNull("tilt_deg"), o.optString("q_temp", "unknown"),
        o.optString("q_rh", "unknown"), o.optString("q_light", "unknown"), o.optString("q_prox", "unknown"),
        o.optString("q_imu", "unknown"),
    )

    fun alert(o: JSONObject) = Alert(
        o.getLong("id"), o.optString("kind"), o.optString("priority"), o.optString("title"), o.optString("body"),
        o.optLong("created_at_ms"), o.optString("status"), o.optInt("occurrences", 1), o.optStringOrNull("acked_by"),
    )

    fun status(text: String): StatusResponse {
        val o = JSONObject(text)
        val devs = o.getJSONArray("devices")
        val list = (0 until devs.length()).map { i ->
            val d = devs.getJSONObject(i)
            val faults = d.optJSONArray("faults")
            DeviceStatus(
                d.optString("device_id"), d.optBoolean("online"), d.optLongOrNull("last_update_ms"),
                d.optDoubleOrNull("age_s"), d.optBoolean("stale", true), d.optInt("stale_after_s", 20),
                d.optStringOrNull("state"), (0 until (faults?.length() ?: 0)).map { faults!!.getString(it) },
                d.optIntOrNull("wifi_rssi"), d.optStringOrNull("fw"),
                d.optJSONObject("latest_reading")?.let { reading(it) },
                d.optJSONObject("cry")?.optBoolean("active") ?: false,
            )
        }
        val al = o.optJSONArray("open_alerts")
        return StatusResponse(o.getLong("server_time_ms"), list, (0 until (al?.length() ?: 0)).map { alert(al!!.getJSONObject(it)) })
    }

    fun alerts(text: String): Pair<Long, List<Alert>> {
        val o = JSONObject(text)
        val a = o.getJSONArray("items")
        return o.getLong("server_time_ms") to (0 until a.length()).map { alert(a.getJSONObject(it)) }
    }

    fun events(text: String): List<HistoryEvent> {
        val a = JSONObject(text).getJSONArray("items")
        return (0 until a.length()).map {
            val e = a.getJSONObject(it)
            HistoryEvent(e.optLong("captured_at_ms"), e.optString("type"), e.optString("state"),
                e.optDoubleOrNull("value"), e.optDoubleOrNull("confidence"), e.optString("detail", ""))
        }
    }
}
