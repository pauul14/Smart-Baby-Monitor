package edu.bca182.babymonitor

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.annotation.ColorRes
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** One detail page (Sound / Room / Connection / Alerts) opened from Home. Back (button or Android Back) returns to
 *  Home. Uses only existing endpoints: /status (every 5 s), /settings (thresholds) and /events (recent crying). */
class DetailActivity : AppCompatActivity() {
    companion object {
        const val EXTRA_PAGE = "page"
        const val SOUND = "sound"; const val ROOM = "room"; const val CONNECTION = "connection"; const val ALERTS = "alerts"
    }

    private lateinit var prefs: Prefs
    private lateinit var page: String
    private lateinit var box: LinearLayout
    private val alertList by lazy { AlertList(this) }
    private var settings: JSONObject? = null
    private var cryEvents: List<HistoryEvent>? = null

    override fun attachBaseContext(newBase: android.content.Context) = super.attachBaseContext(Ui.wrap(newBase))

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_detail)
        Ui.applyInsets(this)
        prefs = Prefs(this)
        page = intent.getStringExtra(EXTRA_PAGE) ?: ALERTS
        box = findViewById(R.id.detail_box)
        findViewById<TextView>(R.id.detail_title).setText(when (page) {
            SOUND -> R.string.page_sound; ROOM -> R.string.page_room; CONNECTION -> R.string.page_connection
            else -> R.string.page_alerts
        })
        findViewById<View>(R.id.btn_back).setOnClickListener { finish() }
        render(if (prefs.configured()) Dashboard.loading() else Dashboard.notConfigured(), null, emptyList(), null, null)
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) { refresh(); delay(5000) }
            }
        }
    }

    override fun finish() {
        super.finish()
        @Suppress("DEPRECATION") overridePendingTransition(R.anim.hold, R.anim.detail_exit)
    }

    private fun color(@ColorRes id: Int) = ContextCompat.getColor(this, id)

    private suspend fun refresh() {
        if (!prefs.configured()) { render(Dashboard.notConfigured(), null, emptyList(), null, null); return }
        val api = prefs.api(this)
        val r = withContext(Dispatchers.IO) {
            runCatching {
                val s = api.status()
                if (settings == null && (page == SOUND || page == ROOM)) settings = runCatching { api.settingsJson() }.getOrNull()
                if (cryEvents == null && page == SOUND)
                    cryEvents = runCatching { api.events(300).filter { it.type.startsWith("cry") }.take(5) }.getOrNull()
                s
            }
        }
        r.onFailure { render(Dashboard.unreachable(Dashboard.reason(it)), null, emptyList(), null, Dashboard.reason(it)) }
        r.onSuccess { s -> render(Dashboard.from(s), s.devices.firstOrNull(), s.openAlerts, api, null) }
    }

    private fun render(d: DashState, dev: DeviceStatus?, alerts: List<Alert>, api: ApiClient?, reason: String?) {
        box.removeAllViews()
        val sub = findViewById<TextView>(R.id.detail_sub)
        when (page) {
            SOUND -> {
                sub.text = d.update.ifEmpty { Home.connection(d).first }
                hero(R.string.card_sound, Home.sound(d))
                group("Audio"); kv(Detail.soundRows(d, dev, settings))
                group("Crying alerts")
                alertList.render(listBox(), alerts.filter { it.kind == "cry" }, api, "No open crying alerts", allowBulk = true)
                group("Recent crying events")
                val ev = cryEvents
                if (ev.isNullOrEmpty()) note(if (ev == null) Dashboard.DASH + "  Not loaded" else "No crying events recorded yet")
                else kv(ev.map { val h = History.event(it); KV(h.title, Format.time(it.capturedAtMs), h.tone) })
            }
            ROOM -> {
                sub.text = d.update.ifEmpty { Home.connection(d).first }
                hero(R.string.card_room, Home.room(d, alerts))
                group("Sensors"); roomRows(Detail.roomRows(d, settings))
                if (settings == null && d.cryState != CryState.NO_SERVER) footnote("Thresholds not loaded yet.")
                group("Room alerts")
                alertList.render(listBox(), alerts.filter { it.kind != "cry" && it.kind != "offline" }, api, "No open room alerts")
            }
            CONNECTION -> {
                sub.text = Home.connection(d).first
                val (server, board, mon) = Detail.connectionRows(d, dev, prefs.serverUrl, prefs.monitoring, reason)
                group("Server (laptop)"); kv(server)
                group("Board (RT-Spark)"); kv(board)
                group("This phone"); kv(mon)
                footnote("Background monitoring is switched on or off on Home.")
            }
            else -> {
                val s = Home.alerts(alerts)
                sub.text = if (d.cryState == CryState.NO_SERVER) "Server not answering · list not current"
                           else if (s.count == 0) "No active alerts" else "${s.count} active"
                group("Open alerts")
                alertList.render(listBox(), alerts, api, if (d.cryState == CryState.NO_SERVER) "Unknown · server not answering" else "No active alerts", allowBulk = true)
            }
        }
    }

    // ---- small builders ------------------------------------------------------------------------------------
    private fun group(t: String) {
        box.addView((LayoutInflater.from(this).inflate(R.layout.view_group_header, box, false) as TextView).apply { text = t })
    }

    private fun listBox(): LinearLayout =
        (LayoutInflater.from(this).inflate(R.layout.view_list_card, box, false) as LinearLayout).also { box.addView(it) }

    private fun note(t: String) {
        val c = listBox()
        c.addView((LayoutInflater.from(this).inflate(R.layout.item_note, c, false) as TextView).apply { text = t })
    }

    private fun footnote(t: String) {
        box.addView((LayoutInflater.from(this).inflate(R.layout.view_footnote, box, false) as TextView).apply { text = t })
    }

    private fun kv(rows: List<KV>) {
        val c = listBox()
        for (r in rows) {
            val v = LayoutInflater.from(this).inflate(R.layout.item_kv_row, c, false)
            v.findViewById<TextView>(R.id.kv_label).text = r.label
            v.findViewById<TextView>(R.id.kv_value).apply {
                text = r.value
                setTextColor(color(if (r.tone == Tone.NEUTRAL || r.tone == Tone.OK && r.value != "On") R.color.text_secondary else Ui.ink(r.tone)))
            }
            c.addView(v)
        }
    }

    private fun roomRows(rows: List<RoomRow>) {
        val c = listBox()
        val icons = mapOf("Temperature" to R.drawable.ic_temp, "Humidity" to R.drawable.ic_humidity, "Light" to R.drawable.ic_light,
            "Tilt" to R.drawable.ic_tilt, "Sensor cover" to R.drawable.ic_cover)
        for (r in rows) {
            val v = LayoutInflater.from(this).inflate(R.layout.item_detail_row, c, false)
            val warn = r.tone == Tone.WARN
            v.findViewById<ImageView>(R.id.dr_icon).apply {
                setImageResource(icons.getValue(r.label))
                imageTintList = android.content.res.ColorStateList.valueOf(color(if (warn) R.color.warn else R.color.text_secondary))
            }
            v.findViewById<TextView>(R.id.dr_label).text = r.label
            v.findViewById<TextView>(R.id.dr_status).apply {
                text = r.status; visibility = if (r.status.isEmpty()) View.GONE else View.VISIBLE; setTextColor(color(if (warn) R.color.warn else if (r.tone == Tone.OK) R.color.ok else R.color.text_secondary))
            }
            v.findViewById<TextView>(R.id.dr_threshold).text = r.threshold
            v.findViewById<TextView>(R.id.dr_value).apply {
                text = r.value; setTextColor(color(if (r.value == Dashboard.DASH) R.color.text_tertiary else R.color.text_primary))
            }
            v.findViewById<TextView>(R.id.dr_unit).apply { text = r.unit; visibility = if (r.unit.isEmpty()) View.GONE else View.VISIBLE }
            v.contentDescription = "${r.label}: ${if (r.value == Dashboard.DASH) "no value" else "${r.value} ${r.unit}"}. ${r.status}. ${r.threshold}"
            c.addView(v)
        }
    }

    private fun hero(label: Int, t: CardText) {
        val v = LayoutInflater.from(this).inflate(R.layout.view_main_card, box, false)
        (v.layoutParams as LinearLayout.LayoutParams).topMargin = (16 * resources.displayMetrics.density).toInt()
        v.minimumHeight = (132 * resources.displayMetrics.density).toInt()
        v.isClickable = false; v.foreground = null
        Ui.cardLabel(v, label, if (label == R.string.card_sound) R.drawable.ic_wave else R.drawable.ic_temp)
        Ui.renderCard(v, getString(label), t, showGo = false, animate = false)
        v.findViewById<View>(R.id.card_label).visibility = View.GONE      // the page title already names it
        box.addView(v)
    }
}
