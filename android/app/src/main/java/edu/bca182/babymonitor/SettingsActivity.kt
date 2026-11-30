package edu.bca182.babymonitor

import android.os.Bundle
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import androidx.core.widget.addTextChangedListener
import android.view.LayoutInflater
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.google.android.material.materialswitch.MaterialSwitch
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.util.Locale

/** Server address + app token (token field is always masked), room-alert notification preference, and a
 *  read-only view of the thresholds the monitor reported and the server rules. Save also tests the connection. */
class SettingsActivity : AppCompatActivity() {
    private lateinit var prefs: Prefs
    private var saving = false

    override fun attachBaseContext(newBase: android.content.Context) = super.attachBaseContext(Ui.wrap(newBase))

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_settings)
        findViewById<View>(R.id.btn_back).setOnClickListener { Ui.backToDashboard(this) }
        Ui.applyInsets(this, findViewById(R.id.scroll))
        Ui.setupTabs(this, R.id.nav_settings)
        prefs = Prefs(this)
        val server = findViewById<EditText>(R.id.et_server)
        val token = findViewById<EditText>(R.id.et_token)
        val env = findViewById<MaterialSwitch>(R.id.sw_env)
        // Unsaved edits survive tab switches (kept in memory only, see Drafts); the cursor goes to the end.
        server.setText(Drafts.server ?: prefs.serverUrl); server.setSelection(server.text.length)
        token.setText(Drafts.token ?: prefs.token); token.setSelection(token.text.length)
        server.addTextChangedListener { t -> Drafts.server = t?.toString()?.takeIf { it != prefs.serverUrl } }
        token.addTextChangedListener { t -> Drafts.token = t?.toString()?.takeIf { it != prefs.token } }
        token.setOnEditorActionListener { v, action, _ ->
            if (action == EditorInfo.IME_ACTION_DONE) { hideKeyboard(v); v.clearFocus(); true } else false
        }
        env.isChecked = prefs.notifyEnvironment
        env.setOnCheckedChangeListener { _, on -> prefs.notifyEnvironment = on }
        val save = findViewById<Button>(R.id.btn_save)
        save.setOnClickListener {
            if (saving) return@setOnClickListener          // no duplicate submissions
            hideKeyboard(save)
            prefs.serverUrl = server.text.toString()
            prefs.token = token.text.toString()
            Drafts.server = null; Drafts.token = null
            load(fromSave = true)
        }
        findViewById<View>(R.id.row_about).setOnClickListener { Ui.showAbout(this) }
        findViewById<TextView>(R.id.tv_version).text =
            runCatching { packageManager.getPackageInfo(packageName, 0).versionName }.getOrNull() ?: Dashboard.DASH
        load(fromSave = false)
    }

    private fun hideKeyboard(v: View) {
        getSystemService(InputMethodManager::class.java)?.hideSoftInputFromWindow(v.windowToken, 0)
    }

    /** Save button + result line: idle, loading (disabled, spinner), success (mint), failure (amber). */
    private fun result(text: String, @androidx.annotation.ColorRes color: Int, loading: Boolean = false) {
        saving = loading
        findViewById<Button>(R.id.btn_save).apply {
            isEnabled = !loading
            setText(if (loading) "Testing connection…" else getString(R.string.save))
        }
        findViewById<View>(R.id.row_conn_result).visibility = View.VISIBLE
        findViewById<View>(R.id.pb_conn).visibility = if (loading) View.VISIBLE else View.GONE
        findViewById<TextView>(R.id.tv_conn_result).apply {
            this.text = text; setTextColor(ContextCompat.getColor(context, color))
        }
    }

    private fun load(fromSave: Boolean) {
        if (!prefs.configured()) {
            fill(null)
            if (fromSave) result("Enter an https:// address and the app token.", R.color.warn)
            return
        }
        if (fromSave) result("Saved. Testing the connection…", R.color.text_secondary, loading = true)
        lifecycleScope.launch {
            val r = withContext(Dispatchers.IO) { runCatching { prefs.api(this@SettingsActivity).settingsJson() } }
            r.onSuccess { fill(it); if (fromSave) result("✓ Saved. Connected to the server.", R.color.ok) }
            r.onFailure {
                fill(null)
                if (fromSave) result("Saved. " + Dashboard.reason(it), R.color.warn)
            }
        }
    }

    private fun fill(j: JSONObject?) {
        val thr = findViewById<LinearLayout>(R.id.box_thresholds)
        val pol = findViewById<LinearLayout>(R.id.box_policy)
        val note = findViewById<TextView>(R.id.tv_thresholds_note)
        thr.removeAllViews(); pol.removeAllViews()
        val c = j?.optJSONObject("device_alert_settings")?.let { d -> d.keys().asSequence().mapNotNull { d.optJSONObject(it) }.firstOrNull() }
        fun n(o: JSONObject?, k: String, unit: String, dec: Int = 1): String =
            if (o == null || !o.has(k) || o.isNull(k)) Dashboard.DASH
            else String.format(Locale.US, "%.${dec}f", o.optDouble(k)) + if (unit.isEmpty()) "" else " $unit"
        for ((label, value) in Settings.thresholdRows(c, ::n)) row(thr, label, value)
        note.visibility = View.VISIBLE
        note.text = when {
            j == null -> "Not loaded: the server can't be reached or is not set up."
            c == null -> "${Dashboard.WAITING}. The monitor reports its thresholds when it connects."
            else -> "Reported by the monitor. Change them in the firmware, not here."
        }
        val p = j?.optJSONObject("server_policy")
        row(pol, "Monitor offline after", n(p, "offline_after_s", "s", 0))
        row(pol, "Data stale after", n(p, "stale_after_s", "s", 0))
        row(pol, "Crying alerts merged within", n(p, "cry_suppress_s", "s", 0))
    }

    private fun row(box: LinearLayout, label: String, value: String) {
        val v = LayoutInflater.from(this).inflate(R.layout.item_kv_row, box, false)
        v.findViewById<TextView>(R.id.kv_label).text = label
        v.findViewById<TextView>(R.id.kv_value).text = value
        box.addView(v)
    }
}

/** Threshold rows (pure). [n] formats one JSON number, or "—" when missing. */
object Settings {
    fun thresholdRows(c: JSONObject?, n: (JSONObject?, String, String, Int) -> String): List<Pair<String, String>> {
        val windows = if (c == null || !c.has("cry_confirm_windows")) Dashboard.DASH else "${c.optInt("cry_confirm_windows")} of 3 windows"
        return listOf(
            "Temperature high" to n(c, "temp_high_c", "°C", 1),
            "Temperature low" to n(c, "temp_low_c", "°C", 1),
            "Humidity high" to n(c, "rh_high_pct", "%", 0),
            "Humidity low" to n(c, "rh_low_pct", "%", 0),
            "Crying threshold" to n(c, "cry_threshold", "", 2),
            "Crying confirmation" to windows,
            "Repeat suppression" to n(c, "cry_suppress_s", "s", 0),
        )
    }
}
