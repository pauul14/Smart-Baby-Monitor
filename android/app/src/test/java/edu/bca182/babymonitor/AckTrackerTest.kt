package edu.bca182.babymonitor

import org.junit.Assert.*
import org.junit.Test

class AckTrackerTest {
    @Test fun batchReservesSnapshotAndIgnoresNewArrivals() {
        val t = AckTracker()
        assertEquals(listOf(1L, 2L), t.startBatch(listOf(1L, 2L, 1L)))
        t.retain(listOf(1L, 2L, 3L))
        assertFalse(t.startSingle(2L))
        assertTrue(t.startBatch(listOf(3L)).isEmpty())
        assertEquals(listOf(3L), t.pending(listOf(1L, 2L, 3L)))
        assertEquals(listOf(1L, 2L), t.lastBatch)
    }

    @Test fun partialFailureRetriesOnlyFailedAlerts() {
        val t = AckTracker()
        t.startBatch(listOf(1L, 2L))
        t.complete(1L, true); t.complete(2L, false); t.finishBatch()
        assertEquals(1, t.batchDone()); assertEquals(1, t.batchFailed())
        assertEquals(listOf(2L), t.startBatch(listOf(1L, 2L)))
        t.complete(2L, true); t.finishBatch()
        assertTrue(t.pending(listOf(1L, 2L)).isEmpty())
    }

    @Test fun individualRequestIsNotDuplicatedByBatch() {
        val t = AckTracker()
        assertTrue(t.startSingle(1L))
        assertFalse(t.startSingle(1L))
        assertEquals(listOf(2L), t.startBatch(listOf(1L, 2L)))
        t.complete(1L, true)
        assertFalse(t.startSingle(1L))
    }

    @Test fun refreshKeepsInFlightStateAndBatchSummary() {
        val t = AckTracker()
        t.startBatch(listOf(1L, 2L))
        t.complete(1L, true)
        t.retain(emptyList())
        assertEquals(AckTracker.State.DONE, t.state(1L))
        assertEquals(AckTracker.State.SENDING, t.state(2L))
        t.complete(2L, true); t.finishBatch()
        assertEquals(2, t.batchDone())
    }

    @Test fun emptyListCannotStartAnAcknowledgement() {
        val t = AckTracker()
        assertTrue(t.startBatch(emptyList()).isEmpty())
        assertFalse(t.batchRunning)
    }
}
