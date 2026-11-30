package edu.bca182.babymonitor

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** JVM unit tests (SYNTHETIC data) for the Home overview and detail pages: unknown never reads as normal. */
class HomeTest {
    private fun reading(q: String = "ok") = Reading(195_000, 27.04, 61.6, 12.0, 3, 4.4, q, q, q, q, q)
    private fun dev(online: Boolean = true, last: Long? = 195_000, cry: Boolean = false, faults: List<String> = emptyList(),
                    r: Reading? = reading(), state: String? = "normal") =
        DeviceStatus("rtspark-01", online, last, 5.0, false, 20, state, faults, -55, "0.2.0", r, cry)
    private fun st(vararg d: DeviceStatus) = StatusResponse(200_000, d.toList(), emptyList())
    private fun alert(id: Long, kind: String, title: String) = Alert(id, kind, "high", title, "b", 0, "open", 1, null)
    private val settings = JSONObject("""{"device_alert_settings":{"rtspark-01":{"temp_high_c":30.0,"temp_low_c":16.0,
        "rh_high_pct":70.0,"rh_low_pct":30.0,"cry_threshold":0.94,"cry_confirm_windows":2,"cry_suppress_s":60}},
        "server_policy":{"offline_after_s":30,"stale_after_s":20,"cry_suppress_s":60}}""")

    @Test fun waitingIsNeutralNotNormal() {
        val d = Dashboard.from(st())
        assertEquals("Server connected · no board yet", Home.connection(d).first)
        assertEquals(CardText("Waiting", "Listening starts when the board connects", Tone.NEUTRAL, waiting = true), Home.sound(d))
        assertEquals("Waiting", Home.room(d, emptyList()).headline)
        assertTrue(Detail.roomRows(d, null).all { it.value == Dashboard.DASH && it.tone != Tone.OK })
    }

    @Test fun unreachableIsUnknown() {
        val d = Dashboard.unreachable("x")
        assertEquals("Server not answering" to Tone.WARN, Home.connection(d))
        assertEquals("Unknown", Home.sound(d).headline)
        assertEquals("Unknown", Home.room(d, emptyList()).headline)
    }

    @Test fun connectedNormalSummaries() {
        val d = Dashboard.from(st(dev()))
        assertEquals("Server connected · board online" to Tone.OK, Home.connection(d))
        assertEquals(CardText("Listening", "No crying detected", Tone.OK), Home.sound(d))
        assertEquals(CardText("27.0 °C · 62 %", "No room alerts", Tone.OK, readings = true), Home.room(d, emptyList()))
    }

    @Test fun staleAndOfflineNeverShowReadings() {
        for (d in listOf(Dashboard.from(st(dev(last = 100_000))), Dashboard.from(st(dev(online = false))))) {
            assertFalse(Home.room(d, emptyList()).headline.contains("°C"))
            assertTrue(Home.sound(d).tone != Tone.OK)
            assertTrue(Detail.roomRows(d, settings).all { it.value == Dashboard.DASH })
        }
        assertEquals("Server connected · board data stale", Home.connection(Dashboard.from(st(dev(last = 100_000)))).first)
    }

    @Test fun faultAndRoomAlertNeedAttention() {
        val f = Dashboard.from(st(dev(faults = listOf("rh"), r = reading().copy(qRh = "fault"), state = "fault")))
        assertEquals(CardText("27.0 °C", "Humidity sensor fault", Tone.WARN, readings = true), Home.room(f, emptyList()))
        val rows = Detail.roomRows(f, settings)
        assertEquals("Sensor fault", rows.first { it.label == "Humidity" }.status)
        assertEquals("Alert above 30.0 °C · below 16.0 °C", rows.first { it.label == "Temperature" }.threshold)
        val d = Dashboard.from(st(dev()))
        assertEquals("Room temperature above 27.0 °C", Home.room(d, listOf(alert(2, "env", "Room temperature above 27.0 °C"))).sub)
    }

    @Test fun historyResetIsPhoneLocalFilter() {
        val rows = listOf(HistoryRow(100, "a", "", Tone.NEUTRAL), HistoryRow(200, "b", "", Tone.NEUTRAL), HistoryRow(300, "c", "", Tone.NEUTRAL))
        assertEquals(3, History.visible(rows, 0).size)          // no reset: everything
        assertEquals(listOf("c"), History.visible(rows, 200).map { it.title })
        assertTrue(History.visible(rows, 300).isEmpty())
    }

    @Test fun alertCountIsRealAndUrgentFirst() {
        assertEquals(AlertsSummary(0, "No active alerts", Tone.NEUTRAL), Home.alerts(emptyList()))
        val s = Home.alerts(listOf(alert(2, "env", "Room temperature high"), alert(1, "cry", "Possible baby crying detected")))
        assertEquals(2, s.count)
        assertEquals(Tone.DANGER, s.tone)
        assertTrue(s.text.startsWith("Possible baby crying detected"))
    }

    @Test fun soundAndConnectionRowsUseExistingData() {
        val d = Dashboard.from(st(dev(cry = true)))
        val rows = Detail.soundRows(d, dev(cry = true), settings)
        assertEquals(CardText("Possible crying", "Check the baby now", Tone.DANGER), Home.sound(d))
        assertEquals("OK", rows.first { it.label == "Audio input" }.value)
        assertEquals("0.94", rows.first { it.label == "Crying threshold" }.value)
        val (server, board, mon) = Detail.connectionRows(d, dev(), "https://192.168.0.104:8443", false, null)
        assertEquals("Connected", server.first().value)
        assertEquals("-55 dBm", board.first { it.label == "Board Wi-Fi" }.value)
        assertEquals("Off", mon.single().value)
        // the token is never part of the connection rows
        assertTrue((server + board + mon).none { it.label.contains("token", ignoreCase = true) })
    }
}
