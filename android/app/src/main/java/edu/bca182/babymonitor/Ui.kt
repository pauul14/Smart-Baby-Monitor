package edu.bca182.babymonitor

import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.res.Configuration
import android.animation.ArgbEvaluator
import android.animation.ValueAnimator
import android.content.res.ColorStateList
import androidx.core.view.WindowCompat
import android.graphics.drawable.GradientDrawable
import android.view.View
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.TextView
import androidx.core.widget.TextViewCompat
import androidx.annotation.ColorRes
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.google.android.material.bottomnavigation.BottomNavigationView
import com.google.android.material.dialog.MaterialAlertDialogBuilder

/** Shared presentation helpers: tab bar navigation, system-bar insets, About sheet, tone colours. */
object Ui {
    /** Layout test hook, DEBUG BUILDS ONLY: `am start -n edu.bca182.babymonitor/.MainActivity --ef font_scale 1.3`
     *  applies that font scale to this app's own configuration (exactly what the system Font size setting does),
     *  because realme blocks changing the system font scale over USB. Never touches phone settings. */
    var testFontScale: Float? = null

    fun wrap(base: Context): Context {
        val s = testFontScale ?: return base
        val c = Configuration(base.resources.configuration).apply { fontScale = s }
        return base.createConfigurationContext(c)
    }

    /** Returns true when the activity must be recreated to apply a new test font scale (debuggable builds only). */
    fun takeTestFontScale(a: AppCompatActivity): Boolean {
        if (a.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0) return false
        val s = a.intent?.getFloatExtra("font_scale", 0f)?.takeIf { it in 0.8f..2.0f } ?: return false
        a.intent.removeExtra("font_scale")
        if (s == (testFontScale ?: 1f)) return false
        testFontScale = if (s == 1f) null else s
        return true
    }

    @ColorRes fun ink(t: Tone) = when (t) {
        Tone.OK -> R.color.ok; Tone.WARN -> R.color.warn; Tone.DANGER -> R.color.danger; Tone.NEUTRAL -> R.color.text_secondary
    }

    @ColorRes fun tint(t: Tone) = when (t) {
        Tone.OK -> R.color.ok_tint; Tone.WARN -> R.color.warn_tint; Tone.DANGER -> R.color.danger_tint; Tone.NEUTRAL -> R.color.neutral_tint
    }

    fun color(v: View, @ColorRes id: Int) = ContextCompat.getColor(v.context, id)

    fun isLight(c: Context) =
        (c.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) != Configuration.UI_MODE_NIGHT_YES

    /** Pads the root view by the system bars (needed when Android 15+ draws apps edge to edge), sets light/dark
     *  system-bar icons for the current mode, and wires the floating dock (see [Dock]). */
    fun applyInsets(a: AppCompatActivity, scroller: View? = null) {
        val root = a.findViewById<View>(R.id.root)
        WindowCompat.getInsetsController(a.window, a.window.decorView).apply {
            isAppearanceLightStatusBars = isLight(a); isAppearanceLightNavigationBars = isLight(a)
        }
        val dock = a.findViewById<View>(R.id.bottom_nav)?.let { Dock(it, scroller) }
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            v.setPadding(b.left, b.top, b.right, b.bottom)
            dock?.imeInset = insets.isVisible(WindowInsetsCompat.Type.ime())
            WindowInsetsCompat.CONSUMED
        }
        if (dock == null) return
        // Android 10 resizes the window for the keyboard without reporting an IME inset: compare the visible frame.
        val frame = android.graphics.Rect()
        root.viewTreeObserver.addOnGlobalLayoutListener {
            root.getWindowVisibleDisplayFrame(frame)
            val full = root.rootView.height
            dock.keyboard = dock.imeInset || full - frame.bottom > full * 0.15
            dock.update()
        }
    }

    /** Floating dock, iOS-style: scrolling DOWN hides it, scrolling UP (even briefly, anywhere on the page) shows it
     *  again. It is also shown on opening a page, at the very top, and when the page can't scroll, so the
     *  tabs are never unreachable; always hidden while the keyboard is open. A 6 dp threshold ignores jitter.
     *  Slide + fade 180 ms follows the system animation scale; a hidden dock is INVISIBLE so it can't take touches. */
    class Dock(private val bar: View, private val scroller: View?) {
        var imeInset = false
        var keyboard = false
        private var shown: Boolean? = null
        private var wantByScroll = true
        private val slop = 6 * bar.resources.displayMetrics.density
        private var acc = 0f                      // accumulated movement in the current direction
        private var lastPos = -1; private var lastTop = 0

        init {
            when (scroller) {
                is android.widget.AbsListView -> scroller.setOnScrollListener(object : android.widget.AbsListView.OnScrollListener {
                    override fun onScrollStateChanged(v: android.widget.AbsListView, s: Int) {}
                    override fun onScroll(v: android.widget.AbsListView, first: Int, n: Int, total: Int) {
                        val top = v.getChildAt(0)?.top ?: 0
                        if (lastPos >= 0) {
                            // list "scroll delta": positive = content moved up = user scrolled down
                            val d = if (first == lastPos) (lastTop - top).toFloat() else if (first > lastPos) slop * 2 else -slop * 2
                            moved(d)
                        }
                        lastPos = first; lastTop = top
                        update()
                    }
                })
                null -> {}
                else -> scroller.setOnScrollChangeListener { _, _, y, _, oldY -> moved((y - oldY).toFloat()); update() }
            }
        }

        private fun moved(d: Float) {
            if (d == 0f) return
            acc = if ((d > 0) == (acc > 0)) acc + d else d
            if (acc > slop) wantByScroll = false          // scrolling down -> hide
            else if (acc < -slop) wantByScroll = true     // scrolling up (even a little) -> show
        }

        private fun edgeOrShort(): Boolean {
            val sc = scroller ?: return true
            // at the very top, or a page that can't scroll at all (then the dock must stay reachable)
            return !sc.isShown || !sc.canScrollVertically(-1)
        }

        fun update() {
            val want = !keyboard && (wantByScroll || edgeOrShort())
            if (want == shown) return
            shown = want
            val dy = (bar.height + 40 * bar.resources.displayMetrics.density)
            bar.animate().cancel()
            if (want) {
                bar.visibility = View.VISIBLE
                bar.animate().translationY(0f).alpha(1f).setDuration(180).withEndAction(null).start()
            } else if (keyboard) {
                bar.translationY = dy; bar.alpha = 0f; bar.visibility = View.INVISIBLE
            } else {
                bar.animate().translationY(dy).alpha(0f).setDuration(180).withEndAction { bar.visibility = View.INVISIBLE }.start()
            }
        }
    }

    /** Back arrow on the History / Settings tabs: returns to Dashboard (same as Android Back). */
    fun backToDashboard(a: AppCompatActivity) {
        a.startActivity(Intent(a, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP))
        a.finish()
        @Suppress("DEPRECATION") a.overridePendingTransition(R.anim.hold, R.anim.detail_exit)
    }

    /** Dashboard is always the root activity; History and Settings sit on top of it and replace each other. */
    fun setupTabs(a: AppCompatActivity, current: Int) {
        val bar = a.findViewById<BottomNavigationView>(R.id.bottom_nav)
        bar.selectedItemId = current
        bar.setOnItemSelectedListener { item ->
            if (item.itemId == current) return@setOnItemSelectedListener true
            val target = when (item.itemId) {
                R.id.nav_history -> HistoryActivity::class.java
                R.id.nav_settings -> SettingsActivity::class.java
                else -> MainActivity::class.java
            }
            a.startActivity(Intent(a, target).addFlags(
                if (target == MainActivity::class.java) Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP else 0))
            if (current != R.id.nav_dashboard) a.finish()
            // brief cross-fade; Android scales/removes it with the system "Transition animation scale"
            @Suppress("DEPRECATION") a.overridePendingTransition(R.anim.tab_fade_in, R.anim.tab_fade_out)
            false
        }
    }

    /** Label + line icon on a main card. */
    fun cardLabel(v: View, label: Int, icon: Int) {
        val tv = v.findViewById<TextView>(R.id.card_label)
        tv.setText(label)
        val px = (20 * v.resources.displayMetrics.density).toInt()
        val d = ContextCompat.getDrawable(v.context, icon)!!.mutate().apply { setBounds(0, 0, px, px) }
        tv.setCompoundDrawablesRelative(d, null, null, null)
        TextViewCompat.setCompoundDrawableTintList(tv, ColorStateList.valueOf(color(v, R.color.text_secondary)))
    }

    /** Main card: state-coloured gradient that gently "breathes" (start colour eases between two shades; faster
     *  for possible crying) so the state is easy to see at a glance. No sound-level imitation. Static when Android's
     *  animations are switched off; paused with [setCardsAnimating]. */
    fun renderCard(v: View, label: String, t: CardText, showGo: Boolean, animate: Boolean = true) {
        val dp = v.resources.displayMetrics.density
        val (lo, hi) = when {
            t.waiting -> R.color.grad_wait to R.color.grad_wait_hi
            t.tone == Tone.OK -> R.color.grad_ok to R.color.grad_ok_hi
            t.tone == Tone.WARN -> R.color.grad_warn to R.color.grad_warn_hi
            t.tone == Tone.DANGER -> R.color.grad_danger to R.color.grad_danger_hi
            else -> R.color.grad_neutral to R.color.grad_neutral_hi
        }
        val key = "$lo/${t.tone}/$animate"
        if (v.getTag(R.id.card_go) != key) {
            (v.getTag(R.id.card_headline) as? ValueAnimator)?.cancel()
            val g = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(color(v, lo), color(v, R.color.card))).apply {
                cornerRadius = 24 * dp; setStroke(dp.toInt().coerceAtLeast(1), color(v, R.color.card_stroke))
            }
            v.background = g
            if (animate && ValueAnimator.areAnimatorsEnabled()) {
                val card = color(v, R.color.card)
                val anim = ValueAnimator.ofObject(ArgbEvaluator(), color(v, lo), color(v, hi)).apply {
                    duration = if (t.tone == Tone.DANGER && !t.readings) 900 else 2600
                    repeatMode = ValueAnimator.REVERSE; repeatCount = ValueAnimator.INFINITE
                    interpolator = android.view.animation.AccelerateDecelerateInterpolator()
                    addUpdateListener { g.colors = intArrayOf(it.animatedValue as Int, card) }
                }
                v.setTag(R.id.card_headline, anim)
                if (v.isAttachedToWindow) anim.start()
                v.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
                    override fun onViewAttachedToWindow(x: View) {}
                    override fun onViewDetachedFromWindow(x: View) { anim.cancel() }
                })
            } else v.setTag(R.id.card_headline, null)
            v.setTag(R.id.card_go, key)
        }
        val alarm = t.tone == Tone.DANGER || t.tone == Tone.WARN
        v.findViewById<TextView>(R.id.card_headline).apply {
            text = t.headline
            setTextColor(color(v, if (alarm && !t.readings) ink(t.tone) else R.color.text_primary))
        }
        v.findViewById<TextView>(R.id.card_sub).apply {
            text = t.sub      // when the headline is readings, the attention line carries the colour
            setTextColor(color(v, if (alarm && t.readings) ink(t.tone) else R.color.text_secondary))
        }
        val go = v.findViewById<FrameLayout>(R.id.card_go)
        go.visibility = if (showGo) View.VISIBLE else View.GONE
        go.backgroundTintList = ColorStateList.valueOf(color(v, R.color.bg))
        val goInk = when { t.waiting -> R.color.wait; t.tone == Tone.NEUTRAL -> R.color.text_secondary; t.tone == Tone.OK -> R.color.accent; else -> ink(t.tone) }
        (go.getChildAt(0) as ImageView).imageTintList = ColorStateList.valueOf(color(v, goInk))
        TextViewCompat.setCompoundDrawableTintList(v.findViewById(R.id.card_label), ColorStateList.valueOf(color(v, if (t.waiting) R.color.wait else R.color.text_secondary)))
        v.contentDescription = "$label: ${t.headline}. ${t.sub}." + if (showGo) " Opens details." else ""
    }

    /** Pause / resume the card breathing (no animation work while the screen is not visible). */
    fun setCardsAnimating(vararg cards: View, on: Boolean) {
        for (c in cards) (c.getTag(R.id.card_headline) as? ValueAnimator)?.let { if (on && ValueAnimator.areAnimatorsEnabled()) { if (!it.isStarted) it.start() else it.resume() } else it.pause() }
    }

    fun showAbout(a: AppCompatActivity) {
        MaterialAlertDialogBuilder(a)
            .setBackground(ContextCompat.getDrawable(a, R.drawable.bg_card))
            .setTitle(R.string.about)
            .setMessage(R.string.about_body)
            .setPositiveButton(R.string.ok, null)
            .show()
    }
}
