package edu.bca182.babymonitor

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** JVM unit tests (SYNTHETIC data) for display and notification rules. */
class FormatTest {
    @Test fun valueNeverShownUnlessQualityOk() {
        assertEquals("27.5 °C", Format.value(27.5, "ok", "°C"))
        assertEquals("STALE", Format.value(27.5, "stale", "°C"))
        assertEquals("SENSOR FAULT", Format.value(27.5, "fault", "°C"))
        assertEquals("--", Format.value(null, "ok", "°C"))
        assertEquals("--", Format.value(27.5, "unknown", "°C"))
    }

    @Test fun staleAfterThreshold() {
        assertFalse(Format.lastUpdate(100_000, 110_000, 20).second)
        assertTrue(Format.lastUpdate(100_000, 121_000, 20).second)
        assertTrue(Format.lastUpdate(null, 0, 20).second)
    }

    @Test fun newAlertsOnlyOpenAndAboveLastId() {
        fun a(id: Long, st: String = "open") = Alert(id, "cry", "high", "t", "b", 0, st, 1, null)
        val got = Format.newAlerts(listOf(a(3), a(1), a(5, "acknowledged"), a(4)), 2)
        assertEquals(listOf(3L, 4L), got.map { it.id })
    }

    @Test fun parsesBackendStatus() {
        val json = """{"server_time_ms":200000,"devices":[{"device_id":"rtspark-01","online":true,
            "last_update_ms":195000,"age_s":5.0,"stale":false,"stale_after_s":20,"state":"normal","faults":[],
            "wifi_rssi":-55,"fw":"0.2.0","boot_id":7,"latest_reading":{"captured_at_ms":194000,"temp_c":27.0,
            "rh_pct":60.0,"lux":null,"prox":3,"tilt_deg":0.0,"q_temp":"ok","q_rh":"ok","q_light":"fault",
            "q_prox":"ok","q_imu":"ok"},"cry":{"active":true,"last_alert":null}}],"open_alerts":[{"id":9,
            "kind":"cry","priority":"high","title":"Possible baby crying detected","body":"x","created_at_ms":1,
            "status":"open","occurrences":1,"acked_by":null}]}"""
        val s = Parse.status(json)
        val d = s.devices.single()
        assertTrue(d.cryActive)
        assertEquals(null, d.latest!!.lux)
        assertEquals("fault", d.latest!!.qLight)
        assertEquals(9L, s.openAlerts.single().id)
    }
}
