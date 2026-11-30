package edu.bca182.babymonitor

/** Main-thread acknowledgement state shared by single-row and bulk actions. */
internal class AckTracker {
    enum class State { SENDING, DONE, FAILED }
    private val states = mutableMapOf<Long, State>()
    var batchRunning = false
        private set
    var lastBatch: List<Long> = emptyList()
        private set

    fun state(id: Long): State? = states[id]
    fun pending(ids: List<Long>): List<Long> = ids.distinct().filter {
        states[it] != State.SENDING && states[it] != State.DONE
    }
    fun retain(ids: List<Long>) {
        val keep = ids.toSet() + lastBatch + states.filterValues { it == State.SENDING }.keys
        states.keys.retainAll(keep)
    }
    fun startSingle(id: Long): Boolean {
        if (pending(listOf(id)).isEmpty()) return false
        states[id] = State.SENDING
        return true
    }
    fun startBatch(ids: List<Long>): List<Long> {
        if (batchRunning) return emptyList()
        val targets = pending(ids)
        if (targets.isEmpty()) return emptyList()
        lastBatch = targets.toList()
        batchRunning = true
        targets.forEach { states[it] = State.SENDING }
        return targets
    }
    fun complete(id: Long, succeeded: Boolean) {
        states[id] = if (succeeded) State.DONE else State.FAILED
    }
    fun finishBatch() { batchRunning = false }
    fun batchDone(): Int = lastBatch.count { states[it] == State.DONE }
    fun batchFailed(): Int = lastBatch.count { states[it] == State.FAILED }
}
