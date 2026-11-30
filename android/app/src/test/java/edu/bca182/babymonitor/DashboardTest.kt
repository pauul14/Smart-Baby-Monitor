package edu.bca182.babymonitor

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** JVM unit tests (SYNTHETIC data): the dashboard never shows a number that is not a current, valid reading,
 *  and server / board / cry states are reported separately. */
class DashboardTest {
    private fun reading(q: String = "ok") = Reading(195_000, 27.04, 61.6, 12.0, 3, 4.4, q, q, q, q, q)
    private fun dev(online: Boolean = true, last: Long? = 195_000, cry: Boolean = false, faults: List<String> = emptyList(),
                    r: Reading? = reading(), state: String? = "normal") =
        DeviceStatus("rtspark-01", online, last, 5.0, false, 20, state, faults, -55, "0.2.0", r, cry)
    private fun st(vararg d: DeviceStatus) = StatusResponse(200_000, d.toList(), emptyList())

    @Test fun noDeviceMeansServerConnectedBoardWaiting() {
        val s = Dashboard.from(st())
        assertEquals("Connected" to Tone.OK, s.server to s.serverTone)
        assertEquals("Waiting", s.board)
        assertEquals(CryState.WAITING, s.cryState)
        assertEquals(Dashboard.WAITING, s.cry)
        // the reason is said once under "Room"; every tile is "—" without repeating it
        assertTrue(s.tiles.values.all { it.value == Dashboard.DASH && it.note.isEmpty() })
        assertTrue(s.roomNote.startsWith("No board connected"))
    }

    @Test fun unreachableNotConfiguredAndLoadingShowNoValues() {
        for (s in listOf(Dashboard.unreachable("timeout"), Dashboard.notConfigured(), Dashboard.loading())) {
            assertTrue(s.tiles.values.all { it.value == Dashboard.DASH })
            assertTrue(s.roomNote.isNotEmpty())
            assertEquals(Dashboard.TILE_KEYS.toSet(), s.tiles.keys)
        }
        val u = Dashboard.unreachable("x")
        assertEquals("No answer" to Tone.WARN, u.server to u.serverTone)
        assertEquals("Unknown", u.board)
        assertEquals(CryState.NO_SERVER, u.cryState)
    }

    @Test fun currentReadingsAreFormattedWithUnits() {
        val s = Dashboard.from(st(dev()))
        assertEquals(TileText("27.0", "°C", "", Tone.OK), s.tiles["temp"])
        assertEquals(TileText("62", "%", "", Tone.OK), s.tiles["rh"])
        assertEquals(TileText("-55", "dBm", "", Tone.OK), s.tiles["wifi"])
        assertEquals(CryState.LISTENING, s.cryState)
        assertEquals("No crying detected", s.cry)
        assertEquals("Online" to Tone.OK, s.board to s.boardTone)
        assertEquals("", s.banner)
        assertEquals("", s.roomNote)
    }

    @Test fun staleAndOfflineAreDistinctAndHideValues() {
        val off = Dashboard.from(st(dev(online = false)))
        assertEquals(CryState.OFFLINE, off.cryState)
        assertEquals("Offline" to Tone.DANGER, off.board to off.boardTone)
        val stale = Dashboard.from(st(dev(last = 100_000)))
        assertEquals(CryState.STALE, stale.cryState)
        assertEquals("Stale" to Tone.WARN, stale.board to stale.boardTone)
        for (s in listOf(off, stale)) {
            assertTrue(s.tiles.values.all { it.value == Dashboard.DASH })
            assertTrue(s.roomNote.startsWith("Not current"))
            assertTrue(s.banner.isNotEmpty())
        }
    }

    @Test fun sensorFaultKeepsPerTileNoteAndCryWins() {
        val s = Dashboard.from(st(dev(cry = true, faults = listOf("rh"), r = reading("fault"))))
        assertEquals(CryState.CRY, s.cryState)
        assertEquals(Tone.DANGER, s.cryTone)
        assertEquals("Fault", s.board)
        assertTrue(s.banner.startsWith("Sensor fault"))
        // all tiles fault but Wi-Fi has a value -> notes stay on the tiles
        assertEquals(TileText(Dashboard.DASH, "", "Sensor fault", Tone.WARN), s.tiles["temp"])
        assertEquals("", s.roomNote)
    }

    @Test fun audioFaultIsACryState() {
        val s = Dashboard.from(st(dev(faults = listOf("audio"), state = "fault")))
        assertEquals(CryState.FAULT, s.cryState)
        assertEquals("Audio fault", s.cry)
    }

    @Test fun alertStateIsRedFaultAmber() {
        assertEquals(Tone.DANGER, Dashboard.from(st(dev(state = "alert"))).boardTone)
        assertEquals(Tone.WARN, Dashboard.from(st(dev(state = "fault"))).boardTone)
        assertTrue(History.reading(reading("fault")).detail.contains("humidity fault"))
    }

    @Test fun deviceWithoutReadingYet() {
        val s = Dashboard.from(st(dev(r = null)))
        assertTrue(s.tiles.values.all { it.value == Dashboard.DASH && it.note.isEmpty() })
        assertTrue(s.roomNote.startsWith("The board has not sent"))
    }

    @Test fun historyRowsUseDashForMissing() {
        val row = History.reading(reading("unknown"))
        assertTrue(row.detail.contains(Dashboard.DASH))
        val e = History.event(HistoryEvent(1, "cry", "start", null, 0.97, ""))
        assertEquals("Cry · start", e.title)
        assertEquals(Tone.DANGER, e.tone)
    }

    @Test fun draftsAreMemoryOnly() {
        Drafts.historyQuery = "cry"
        assertEquals("cry", Drafts.historyQuery)
        Drafts.historyQuery = ""
    }
}

class DashboardAlertToneTest {
    private fun a(kind: String) = Alert(1, kind, "high", "t", "b", 0, "open", 1, null)
    @Test fun cryAndOfflineAreRedOthersAmber() {
        assertEquals(Tone.DANGER, Dashboard.alertTone(a("cry")))
        assertEquals(Tone.DANGER, Dashboard.alertTone(a("offline")))
        assertEquals(Tone.WARN, Dashboard.alertTone(a("env")))
    }
}

class DashboardReasonTest {
    @Test fun failuresAreExplainedPlainly() {
        assertTrue(Dashboard.reason(java.net.SocketTimeoutException("failed to connect to /192.168.0.104")).startsWith("No answer"))
        assertTrue(Dashboard.reason(java.net.ConnectException("x")).contains("same Wi-Fi"))
        assertEquals("Unauthorized: check the app token in Settings",
            Dashboard.reason(ApiException("Unauthorized: check the app token in Settings", 401)))
        assertTrue(Dashboard.reason(javax.net.ssl.SSLHandshakeException("x")).contains("certificate"))
    }
}
