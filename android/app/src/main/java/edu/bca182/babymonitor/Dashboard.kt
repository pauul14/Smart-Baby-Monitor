package edu.bca182.babymonitor

import java.util.Locale

/** What the dashboard shows for each situation (pure Kotlin, unit-tested). Rules:
 *  - a number is shown only for a current, quality-"ok" reading; otherwise the value is "—" and a note says why;
 *  - when every tile is missing for the same reason, the reason is said once under "Room" instead of six times;
 *  - server connection, board connection and the cry state are separate facts; nothing is ever invented and
 *    "unknown"/"not current" never look like a safe state. */
enum class Tone { OK, WARN, DANGER, NEUTRAL }

enum class CryState { CHECKING, SETUP, NO_SERVER, WAITING, LISTENING, CRY, STALE, OFFLINE, FAULT }

data class TileText(val value: String, val unit: String, val note: String, val tone: Tone)

data class DashState(
    val server: String, val serverTone: Tone,
    val board: String, val boardTone: Tone,
    val update: String, val updateStale: Boolean,
    val banner: String, val bannerTone: Tone,
    val cryState: CryState, val cry: String, val cryNote: String, val cryTone: Tone,
    val tiles: Map<String, TileText>, val roomNote: String, val roomTone: Tone,
)

object Dashboard {
    const val DASH = "—"
    const val WAITING = "Waiting for monitor"
    val TILE_KEYS = listOf("temp", "rh", "light", "tilt", "prox", "wifi")

    private fun allTiles(note: String, tone: Tone = Tone.NEUTRAL) = TILE_KEYS.associateWith { TileText(DASH, "", note, tone) }

    fun tile(v: Double?, quality: String, unit: String, decimals: Int = 1): TileText = when {
        quality == "fault" -> TileText(DASH, "", "Sensor fault", Tone.WARN)
        quality == "stale" -> TileText(DASH, "", "Not current", Tone.WARN)
        quality != "ok" || v == null -> TileText(DASH, "", "No reading", Tone.NEUTRAL)
        else -> TileText(String.format(Locale.US, "%.${decimals}f", v), unit, "", Tone.OK)
    }

    /** Crying and board-offline alerts are red; room-condition and other alerts are amber. */
    fun alertTone(a: Alert): Tone = if (a.kind == "cry" || a.kind == "offline") Tone.DANGER else Tone.WARN

    /** If all tiles are "—" for the same reason, say it once (returns note, tone, tiles without per-tile notes). */
    fun collapse(tiles: Map<String, TileText>): Triple<String, Tone, Map<String, TileText>> {
        val notes = tiles.values.map { it.note }.toSet()
        if (notes.size != 1 || notes.first().isEmpty() || tiles.values.any { it.value != DASH }) return Triple("", Tone.NEUTRAL, tiles)
        val n = notes.first()
        val sentence = when (n) {
            WAITING -> "No board connected yet. Readings appear when it connects."
            "No connection" -> "No connection to the server, so no readings."
            "Not current" -> "Not current: no new data from the board."
            "Not set up" -> "Set up the server in Settings to see readings."
            "No reading yet" -> "The board has not sent a reading yet."
            "Checking…" -> "Checking the server…"
            else -> n
        }
        return Triple(sentence, tiles.values.first().tone, tiles.mapValues { it.value.copy(note = "") })
    }

    private fun make(server: String, serverTone: Tone, board: String, boardTone: Tone, update: String, updateStale: Boolean,
                     banner: String, bannerTone: Tone, cryState: CryState, cry: String, cryNote: String, cryTone: Tone,
                     tiles: Map<String, TileText>): DashState {
        val (note, tone, t) = collapse(tiles)
        return DashState(server, serverTone, board, boardTone, update, updateStale, banner, bannerTone,
            cryState, cry, cryNote, cryTone, t, note, tone)
    }

    fun loading() = make("Checking…", Tone.NEUTRAL, "Checking…", Tone.NEUTRAL, "", false, "", Tone.NEUTRAL,
        CryState.CHECKING, "Checking…", "Connecting to the server", Tone.NEUTRAL, allTiles("Checking…"))

    fun notConfigured() = make("Not set up", Tone.NEUTRAL, "Unknown", Tone.NEUTRAL, "", false,
        "Open Settings and enter the server address and app token.", Tone.NEUTRAL,
        CryState.SETUP, "Not set up", "Add the server in Settings", Tone.NEUTRAL, allTiles("Not set up"))

    /** Plain-language cause for a failed request (no stack-trace text on the dashboard). */
    fun reason(t: Throwable): String = when (t) {
        is ApiException -> t.message ?: "Server error."
        is java.net.SocketTimeoutException, is java.net.ConnectException, is java.net.NoRouteToHostException ->
            "No answer from the laptop server. Check that it is running and the phone is on the same Wi-Fi."
        is java.net.UnknownHostException -> "Server address not found. Check it in Settings."
        is javax.net.ssl.SSLException -> "Secure connection failed (server certificate not trusted)."
        else -> "Can't reach the laptop server (${t.javaClass.simpleName})."
    }

    fun unreachable(reason: String) = make("No answer", Tone.WARN, "Unknown", Tone.NEUTRAL, "", false,
        "$reason Readings are not current. Check the baby in person.", Tone.WARN,
        CryState.NO_SERVER, "Unknown", "No connection to the server", Tone.WARN, allTiles("No connection", Tone.WARN))

    fun from(s: StatusResponse): DashState {
        val d = s.devices.firstOrNull() ?: return make("Connected", Tone.OK, "Waiting", Tone.NEUTRAL, "", false, "", Tone.NEUTRAL,
            CryState.WAITING, WAITING, "No board is connected to the server yet", Tone.NEUTRAL, allTiles(WAITING))
        val (upd, staleLocal) = Format.lastUpdate(d.lastUpdateMs, s.serverTimeMs, d.staleAfterS)
        val stale = staleLocal || d.stale
        val current = d.online && !stale
        val audioFault = d.faults.any { f -> f.lowercase(Locale.US).let { "audio" in it || "mic" in it } }
        val (board, boardTone) = when {
            !d.online -> "Offline" to Tone.DANGER
            stale -> "Stale" to Tone.WARN
            d.state == "fault" || d.faults.isNotEmpty() -> "Fault" to Tone.WARN
            d.state == "alert" -> "Alert" to Tone.DANGER
            else -> "Online" to Tone.OK
        }
        val (banner, bannerTone) = when {
            !d.online -> "The board is offline. Readings are not current. Check the baby in person." to Tone.DANGER
            stale -> "No new data from the board. Readings are not current. Check the baby in person." to Tone.WARN
            d.faults.isNotEmpty() -> "Sensor fault: ${d.faults.joinToString()}." to Tone.WARN
            else -> "" to Tone.NEUTRAL
        }
        val cry = when {
            !d.online -> listOf(CryState.OFFLINE, "Board offline", "Crying can't be detected remotely", Tone.DANGER)
            stale -> listOf(CryState.STALE, "Not current", "No new data from the board", Tone.WARN)
            d.cryActive -> listOf(CryState.CRY, "Possible crying", "Detected by the board. Check the baby.", Tone.DANGER)
            audioFault -> listOf(CryState.FAULT, "Audio fault", "The board can't listen. Check the baby in person.", Tone.WARN)
            else -> listOf(CryState.LISTENING, "No crying detected", "Listening on the board", Tone.OK)
        }
        val r = d.latest
        val tiles = when {
            !current -> allTiles("Not current", Tone.WARN)
            r == null -> allTiles("No reading yet")
            else -> mapOf(
                "temp" to tile(r.tempC, r.qTemp, "°C"),
                "rh" to tile(r.rhPct, r.qRh, "%", 0),
                "light" to tile(r.lux, r.qLight, "lx", 0),
                "tilt" to tile(r.tiltDeg, r.qImu, "°", 0),
                "prox" to tile(r.prox?.toDouble(), r.qProx, "raw", 0),
                "wifi" to (d.wifiRssi?.let { TileText(it.toString(), "dBm", "", Tone.OK) }
                    ?: TileText(DASH, "", "No reading", Tone.NEUTRAL)),
            )
        }
        return make("Connected", Tone.OK, board, boardTone, upd, stale, banner, bannerTone,
            cry[0] as CryState, cry[1] as String, cry[2] as String, cry[3] as Tone, tiles)
    }
}

/** Unsaved text kept in memory while the user moves between tabs (never written to storage). */
object Drafts {
    var server: String? = null
    var token: String? = null
    var historyQuery: String = ""
}
