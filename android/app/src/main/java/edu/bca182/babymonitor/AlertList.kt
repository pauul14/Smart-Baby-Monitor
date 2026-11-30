package edu.bca182.babymonitor

import android.content.res.ColorStateList
import android.view.LayoutInflater
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.annotation.ColorRes
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Open alerts with Acknowledge (idle → Sending… → ✓ Done / Retry). The per-alert state survives the 5 s refresh,
 *  so a request in flight can't be sent twice. */
class AlertList(private val a: AppCompatActivity) {
    private val acks = AckTracker()
    private var redraw: (() -> Unit)? = null

    private fun color(@ColorRes id: Int) = ContextCompat.getColor(a, id)

    fun render(box: LinearLayout, alerts: List<Alert>, api: ApiClient?, empty: String, allowBulk: Boolean = false) {
        val open = alerts.filter { it.status == "open" }
        acks.retain(open.map { it.id })
        redraw = { render(box, alerts, api, empty, allowBulk) }
        box.removeAllViews()
        val inflater = LayoutInflater.from(a)
        if (allowBulk) bulk(box, open, api)
        if (open.isEmpty()) {
            box.addView((inflater.inflate(R.layout.item_note, box, false) as TextView).apply { text = empty })
            return
        }
        for (al in open.sortedBy { if (Dashboard.alertTone(it) == Tone.DANGER) 0 else 1 }) {
            val row = inflater.inflate(R.layout.item_alert_ack, box, false)
            row.findViewById<TextView>(R.id.alert_title).text = al.title
            row.findViewById<View>(R.id.alert_dot).backgroundTintList = ColorStateList.valueOf(color(Ui.ink(Dashboard.alertTone(al))))
            row.findViewById<TextView>(R.id.alert_time).text =
                Format.time(al.createdAtMs) + if (al.occurrences > 1) "  ·  ${al.occurrences}×" else ""
            val b = row.findViewById<Button>(R.id.alert_ack)
            show(b, al, acks.state(al.id), api != null)
            b.setOnClickListener {
                if (api == null || !acks.startSingle(al.id)) return@setOnClickListener
                redraw?.invoke()
                a.lifecycleScope.launch {
                    val ok = withContext(Dispatchers.IO) { runCatching { api.ack(al.id) }.isSuccess }
                    acks.complete(al.id, ok)
                    redraw?.invoke()
                }
            }
            box.addView(row)
        }
    }

    private fun bulk(box: LinearLayout, alerts: List<Alert>, api: ApiClient?) {
        val row = LayoutInflater.from(a).inflate(R.layout.item_ack_all, box, false)
        val button = row.findViewById<Button>(R.id.ack_all)
        button.setText(if (acks.batchRunning) R.string.acknowledge_all_sending else R.string.acknowledge_all)
        button.isEnabled = api != null && !acks.batchRunning && acks.pending(alerts.map { it.id }).isNotEmpty()
        val result = row.findViewById<TextView>(R.id.ack_all_result)
        if (acks.lastBatch.isNotEmpty()) {
            result.visibility = View.VISIBLE
            result.text = when {
                acks.batchRunning -> a.resources.getQuantityString(R.plurals.acknowledge_all_progress, acks.lastBatch.size, acks.batchDone(), acks.lastBatch.size)
                acks.batchFailed() > 0 -> a.resources.getQuantityString(R.plurals.acknowledge_all_partial, acks.batchFailed(), acks.batchDone(), acks.batchFailed())
                else -> a.resources.getQuantityString(R.plurals.acknowledge_all_done, acks.batchDone(), acks.batchDone())
            }
            result.setTextColor(color(if (acks.batchFailed() > 0) R.color.warn else R.color.text_secondary))
        }
        button.setOnClickListener {
            if (api == null) return@setOnClickListener
            // Reserve the current page's IDs before launching. Later arrivals need a separate tap.
            val targets = acks.startBatch(alerts.map { it.id })
            if (targets.isEmpty()) return@setOnClickListener
            redraw?.invoke()
            a.lifecycleScope.launch {
                try {
                    for (id in targets) {
                        val ok = withContext(Dispatchers.IO) { runCatching { api.ack(id) }.isSuccess }
                        acks.complete(id, ok)
                        redraw?.invoke()
                    }
                } finally {
                    acks.finishBatch()
                    redraw?.invoke()
                }
            }
        }
        box.addView(row)
    }

    private fun show(b: Button, al: Alert, s: AckTracker.State?, available: Boolean) {
        b.text = when (s) { AckTracker.State.SENDING -> "Sending…"; AckTracker.State.DONE -> "✓ Done"; AckTracker.State.FAILED -> "Retry"; null -> a.getString(R.string.acknowledge) }
        b.isEnabled = available && s != AckTracker.State.SENDING && s != AckTracker.State.DONE
        b.setTextColor(color(if (s == AckTracker.State.DONE) R.color.ok else if (b.isEnabled) R.color.danger else R.color.text_secondary))
        b.backgroundTintList = ColorStateList.valueOf(color(if (s == AckTracker.State.DONE) R.color.accent_tint else R.color.danger_tint))
        b.contentDescription = when (s) {
            AckTracker.State.SENDING -> "Sending acknowledgement for ${al.title}"; AckTracker.State.DONE -> "${al.title} acknowledged"
            AckTracker.State.FAILED -> "Acknowledge failed for ${al.title}, retry"; null -> "Acknowledge ${al.title}"
        }
    }
}
