package edu.bca182.babymonitor

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** JVM unit tests (SYNTHETIC JSON shaped like backend/app/main.py responses) for the remaining parsers. */
class ParseTest {
    @Test fun alertsListKeepsServerTimeAndAckedBy() {
        val (t, items) = Parse.alerts("""{"server_time_ms":5000,"items":[
            {"id":1,"kind":"temp_high","priority":"medium","title":"Room too warm","body":"b","created_at_ms":10,
             "status":"acknowledged","occurrences":3,"acked_by":"phone-1234"},
            {"id":2,"kind":"cry","priority":"high","title":"Possible baby crying detected","body":"b",
             "created_at_ms":20,"status":"open","acked_by":null}]}""")
        assertEquals(5000L, t)
        assertEquals("phone-1234", items[0].ackedBy)
        assertEquals(3, items[0].occurrences)
        assertNull(items[1].ackedBy)
        assertEquals(1, items[1].occurrences)          // missing -> default 1
    }

    @Test fun eventsAllowNullValueAndConfidence() {
        val ev = Parse.events("""{"server_time_ms":1,"items":[
            {"captured_at_ms":100,"type":"cry","state":"active","value":null,"confidence":0.93},
            {"captured_at_ms":200,"type":"temp","state":"fault","value":null,"confidence":null,"detail":"crc"}]}""")
        assertEquals(2, ev.size)
        assertEquals(0.93, ev[0].confidence!!, 1e-9)
        assertNull(ev[1].value)
        assertEquals("crc", ev[1].detail)
        assertEquals("", ev[0].detail)
    }

    @Test fun offlineDeviceWithoutReadingIsStaleAndNotCrying() {
        val s = Parse.status("""{"server_time_ms":9,"devices":[{"device_id":"rtspark-01","online":false,
            "last_update_ms":null,"faults":["wifi"]}],"open_alerts":[]}""")
        val d = s.devices.single()
        assertFalse(d.online)
        assertTrue(d.stale)                            // missing "stale" -> treated as stale
        assertNull(d.latest)
        assertFalse(d.cryActive)
        assertEquals(listOf("wifi"), d.faults)
        assertTrue(s.openAlerts.isEmpty())
    }
}
