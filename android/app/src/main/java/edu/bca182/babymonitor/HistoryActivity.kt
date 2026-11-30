package edu.bca182.babymonitor

import android.content.res.ColorStateList
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.ListView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.widget.addTextChangedListener
import androidx.lifecycle.lifecycleScope
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

/** Newest-first history of events and recent readings, with a text search and explicit empty/error states. */
class HistoryActivity : AppCompatActivity() {
    private var all: List<HistoryRow> = emptyList()
    private lateinit var prefs: Prefs
    private lateinit var adapter: RowAdapter
    private lateinit var status: TextView

    override fun attachBaseContext(newBase: android.content.Context) = super.attachBaseContext(Ui.wrap(newBase))

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_history)
        findViewById<View>(R.id.btn_back).setOnClickListener { Ui.backToDashboard(this) }
        Ui.applyInsets(this, findViewById(R.id.history_list))
        Ui.setupTabs(this, R.id.nav_history)
        status = findViewById(R.id.history_status)
        adapter = RowAdapter()
        findViewById<ListView>(R.id.history_list).adapter = adapter
        findViewById<EditText>(R.id.history_filter).apply {
            setText(Drafts.historyQuery); setSelection(text.length)              // search survives tab switches
            addTextChangedListener { t -> Drafts.historyQuery = t?.toString().orEmpty(); show(Drafts.historyQuery) }
        }
        prefs = Prefs(this)
        findViewById<View>(R.id.btn_reset).setOnClickListener { confirmReset() }
        status.setOnClickListener { if (prefs.historyResetAtMs > 0) { prefs.historyResetAtMs = 0; show(Drafts.historyQuery) } }
        if (!prefs.configured()) {
            empty("Not set up", "Open Settings and enter the server address and app token.")
            return
        }
        empty(getString(R.string.loading), "Fetching events and readings from the laptop server.")
        lifecycleScope.launch {
            val api = prefs.api(this@HistoryActivity)
            val r = withContext(Dispatchers.IO) {
                runCatching {
                    val ev = api.events(300).map { History.event(it) }
                    val rd = api.readings(100).map { History.reading(it) }
                    (ev + rd).sortedByDescending { it.timeMs }
                }
            }
            r.onSuccess { all = it; show(findViewById<EditText>(R.id.history_filter).text.toString()) }
            r.onFailure { empty("Can't load history", Dashboard.reason(it)) }
        }
    }

    /** Reset = hide everything up to now on THIS phone (server records, i.e. project evidence, are kept). */
    private fun confirmReset() {
        MaterialAlertDialogBuilder(this)
            .setBackground(ContextCompat.getDrawable(this, R.drawable.bg_card))
            .setTitle("Reset history?")
            .setMessage("Events and readings up to now will be hidden on this phone. New ones keep appearing.\n\n" +
                "The laptop server keeps every record (they are project evidence). Use \"Show all\" to bring them back.")
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Reset") { _, _ ->
                prefs.historyResetAtMs = maxOf(System.currentTimeMillis(), all.maxOfOrNull { it.timeMs } ?: 0L)
                show(Drafts.historyQuery)
            }
            .show()
    }

    private fun show(filter: String) {
        val f = filter.lowercase(Locale.getDefault()).trim()
        val resetAt = prefs.historyResetAtMs
        val shown = History.visible(all, resetAt)
        val hidden = all.size - shown.size
        val rows = shown.filter { f.isEmpty() || it.searchText.contains(f) }
        adapter.clear(); adapter.addAll(rows)
        when {
            all.isEmpty() -> empty("No history yet", "Events and readings appear here once the monitor sends data.")
            shown.isEmpty() -> empty("History reset", "Entries up to ${Format.time(resetAt)} are hidden on this phone. " +
                "New events and readings appear here.")
            rows.isEmpty() -> empty("No matches", "Nothing matches \"$filter\".")
            else -> {
                findViewById<View>(R.id.history_empty).visibility = View.GONE
                findViewById<View>(R.id.history_card).visibility = View.VISIBLE
                findViewById<View>(R.id.history_spacer).visibility = View.GONE
                status.text = if (f.isEmpty()) "${shown.size} entries · newest first" else "${rows.size} of ${shown.size} entries"
            }
        }
        // after a reset the status line offers the undo
        if (hidden > 0) {
            status.text = (status.text.toString().ifEmpty { "Reset on this phone" }) + " · Show all ($hidden hidden)"
            status.setTextColor(ContextCompat.getColor(this, R.color.accent))
        } else status.setTextColor(ContextCompat.getColor(this, R.color.text_secondary))
        status.isClickable = hidden > 0
        findViewById<View>(R.id.btn_reset).isEnabled = shown.isNotEmpty()   // something visible to reset
        status.contentDescription = if (hidden > 0) "${status.text}. Double-tap to show all entries again." else null
    }

    private fun empty(title: String, body: String) {
        findViewById<View>(R.id.history_card).visibility = View.GONE
        findViewById<View>(R.id.history_spacer).visibility = View.VISIBLE
        findViewById<View>(R.id.history_empty).visibility = View.VISIBLE
        findViewById<TextView>(R.id.empty_title).text = title
        findViewById<TextView>(R.id.empty_body).text = body
        status.text = ""
        findViewById<View>(R.id.btn_reset).isEnabled = History.visible(all, prefs.historyResetAtMs).isNotEmpty()
    }

    private inner class RowAdapter : ArrayAdapter<HistoryRow>(this, R.layout.item_history_row) {
        override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
            val v = convertView ?: LayoutInflater.from(context).inflate(R.layout.item_history_row, parent, false)
            val row = getItem(position)!!
            v.findViewById<TextView>(R.id.row_title).text = row.title
            v.findViewById<TextView>(R.id.row_detail).text = row.detail
            v.findViewById<View>(R.id.row_dot).backgroundTintList =
                ColorStateList.valueOf(ContextCompat.getColor(context, Ui.ink(row.tone)))
            return v
        }
    }
}

/** One history line (pure, unit-tested). */
data class HistoryRow(val timeMs: Long, val title: String, val detail: String, val tone: Tone) {
    val searchText: String get() = "$title $detail".lowercase(Locale.getDefault())
}

object History {
    /** Rows newer than the phone-local reset point (0 = show everything). */
    fun visible(rows: List<HistoryRow>, resetAtMs: Long): List<HistoryRow> = rows.filter { it.timeMs > resetAtMs }

    /** One value of a reading row: number + unit, "<name> fault", or "—". */
    private fun part(v: Double?, q: String, unit: String, dec: Int, name: String): String {
        val t = Dashboard.tile(v, q, unit, dec)
        return when {
            t.value != Dashboard.DASH -> "${t.value} $unit"
            q == "fault" -> "$name fault"
            else -> "$name ${Dashboard.DASH}"
        }
    }

    fun event(e: HistoryEvent): HistoryRow {
        val what = e.type.replace('_', ' ').replaceFirstChar { it.titlecase(Locale.getDefault()) }
        val title = if (e.state == "point") what else "$what · ${e.state}"
        val extra = buildList {
            e.value?.let { add(String.format(Locale.US, "value %.2f", it)) }
            e.confidence?.let { add(String.format(Locale.US, "confidence %.2f", it)) }
            if (e.detail.isNotEmpty()) add(e.detail)
        }
        val tone = when {
            e.type.startsWith("cry") -> Tone.DANGER
            e.type.contains("fault") || e.type.contains("offline") -> Tone.WARN
            e.type.contains("ack") -> Tone.OK
            else -> Tone.NEUTRAL
        }
        return HistoryRow(e.capturedAtMs, title, (listOf(Format.time(e.capturedAtMs)) + extra).joinToString("  ·  "), tone)
    }

    fun reading(r: Reading): HistoryRow = HistoryRow(
        r.capturedAtMs, "Reading",
        Format.time(r.capturedAtMs) + "  ·  " + listOf(
            part(r.tempC, r.qTemp, "°C", 1, "temperature"), part(r.rhPct, r.qRh, "%", 0, "humidity"),
            part(r.lux, r.qLight, "lx", 0, "light"),
        ).joinToString("  ·  "),
        Tone.NEUTRAL,
    )
}
