package edu.bca182.babymonitor

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.ImageView
import android.widget.TextView
import androidx.annotation.ColorRes
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.google.android.material.bottomnavigation.BottomNavigationView
import com.google.android.material.materialswitch.MaterialSwitch
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Home: a quiet overview. One connection line, two main cards (Sound, Room), the alert count and the monitoring
 *  switch; each opens a detail page (DetailActivity). Polls /api/v1/status every 5 s while visible. */
class MainActivity : AppCompatActivity() {
    private lateinit var prefs: Prefs
    private lateinit var monitorSwitch: MaterialSwitch

    override fun attachBaseContext(newBase: android.content.Context) = super.attachBaseContext(Ui.wrap(newBase))

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Ui.takeTestFontScale(this)) { recreate(); return }
        setContentView(R.layout.activity_main)
        Ui.applyInsets(this, findViewById(R.id.scroll))
        Ui.setupTabs(this, R.id.nav_dashboard)
        prefs = Prefs(this)
        Notifier.createChannels(this)
        Ui.cardLabel(findViewById(R.id.card_sound), R.string.card_sound, R.drawable.ic_wave)
        Ui.cardLabel(findViewById(R.id.card_room), R.string.card_room, R.drawable.ic_temp)
        findViewById<View>(R.id.row_connection).setOnClickListener { open(DetailActivity.CONNECTION) }
        findViewById<View>(R.id.card_sound).setOnClickListener { open(DetailActivity.SOUND) }
        findViewById<View>(R.id.card_room).setOnClickListener { open(DetailActivity.ROOM) }
        findViewById<View>(R.id.btn_alerts).setOnClickListener { open(DetailActivity.ALERTS) }
        // Light / dark toggle (appearance only; remembered; the screens are recreated by AppCompat)
        val light = Ui.isLight(this)
        findViewById<android.widget.ImageView>(R.id.theme_icon).setImageResource(if (light) R.drawable.ic_moon else R.drawable.ic_sun)
        findViewById<View>(R.id.btn_theme).apply {
            contentDescription = if (light) "Switch to dark mode" else "Switch to light mode"
            setOnClickListener { prefs.lightMode = !light; App.applyMode(!light) }
        }
        monitorSwitch = findViewById(R.id.sw_monitor)
        monitorSwitch.setOnCheckedChangeListener { _, on ->
            if (on != prefs.monitoring) {
                prefs.monitoring = on
                if (on) MonitorService.start(this) else MonitorService.stop(this)
            }
            showMonitoring()
        }
        findViewById<View>(R.id.tv_footer).setOnClickListener { Ui.showAbout(this) }
        askNotificationPermission()
        render(if (prefs.configured()) Dashboard.loading() else Dashboard.notConfigured(), emptyList())
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    refresh()
                    delay(5000)
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        if (::monitorSwitch.isInitialized) Ui.setCardsAnimating(findViewById(R.id.card_sound), findViewById(R.id.card_room), on = true)
    }

    override fun onStop() {
        super.onStop()
        if (::monitorSwitch.isInitialized) Ui.setCardsAnimating(findViewById(R.id.card_sound), findViewById(R.id.card_room), on = false)
    }

    override fun onResume() {
        super.onResume()
        if (!::monitorSwitch.isInitialized) return     // being recreated for a test font scale
        findViewById<BottomNavigationView>(R.id.bottom_nav).selectedItemId = R.id.nav_dashboard
        monitorSwitch.isChecked = prefs.monitoring
        showMonitoring()
    }

    private fun open(page: String) {
        startActivity(Intent(this, DetailActivity::class.java).putExtra(DetailActivity.EXTRA_PAGE, page))
        @Suppress("DEPRECATION") overridePendingTransition(R.anim.detail_enter, R.anim.hold)
    }

    private fun color(@ColorRes id: Int) = ContextCompat.getColor(this, id)

    /** The switch label says what it is; the line under it starts with the plain state ("On." / "Off."). */
    private fun showMonitoring() {
        monitorSwitch.text = getString(R.string.monitoring_switch) + if (prefs.monitoring) ": On" else ": Off"
        findViewById<TextView>(R.id.tv_monitor_note).setText(if (prefs.monitoring) R.string.monitoring_on_note else R.string.monitoring_off_note)
    }

    private fun askNotificationPermission() {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        }
    }

    private suspend fun refresh() {
        if (!prefs.configured()) { render(Dashboard.notConfigured(), emptyList()); return }
        val api = prefs.api(this)
        val result = withContext(Dispatchers.IO) { runCatching { api.status() } }
        result.onFailure { render(Dashboard.unreachable(Dashboard.reason(it)), emptyList()) }
        result.onSuccess { s -> render(Dashboard.from(s), s.openAlerts) }
    }

    private fun render(d: DashState, alerts: List<Alert>) {
        val (conn, connTone) = Home.connection(d)
        findViewById<View>(R.id.conn_dot).backgroundTintList = ColorStateList.valueOf(color(Ui.ink(connTone)))
        findViewById<TextView>(R.id.conn_text).apply {
            text = conn
            setTextColor(color(if (connTone == Tone.WARN || connTone == Tone.DANGER) Ui.ink(connTone) else R.color.text_primary))
        }
        findViewById<View>(R.id.row_connection).contentDescription = "Connection: $conn. Opens connection details."
        Ui.renderCard(findViewById(R.id.card_sound), getString(R.string.card_sound), Home.sound(d), showGo = true)
        Ui.renderCard(findViewById(R.id.card_room), getString(R.string.card_room), Home.room(d, alerts), showGo = true)
        // Header bell: real open-alert count; red if any is urgent, amber otherwise; "?" when the server is not
        // answering (the list is not current, so it must not look like zero); no badge only when truly none.
        val unknown = d.cryState == CryState.NO_SERVER || d.cryState == CryState.SETUP
        val s = Home.alerts(alerts)
        val tone = if (unknown) Tone.WARN else s.tone
        findViewById<TextView>(R.id.alerts_badge).apply {
            visibility = if (unknown || s.count > 0) View.VISIBLE else View.GONE
            text = if (unknown) "?" else if (s.count > 99) "99+" else s.count.toString()
            backgroundTintList = ColorStateList.valueOf(color(Ui.ink(tone)))
        }
        findViewById<ImageView>(R.id.alerts_icon).imageTintList =
            ColorStateList.valueOf(color(if (unknown || s.count > 0) Ui.ink(tone) else R.color.text_primary))
        findViewById<View>(R.id.btn_alerts).contentDescription = when {
            unknown -> "Alerts: unknown, server not answering. Opens the alert list."
            s.count == 0 -> "Alerts: none active. Opens the alert list."
            else -> "Alerts: ${s.count} active. ${s.text}. Opens the alert list."
        }
    }
}
