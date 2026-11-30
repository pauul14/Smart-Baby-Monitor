package edu.bca182.babymonitor

import android.app.Application
import androidx.appcompat.app.AppCompatDelegate

/** Applies the saved light/dark choice before any screen is shown (dark is the default). */
class App : Application() {
    override fun onCreate() {
        super.onCreate()
        applyMode(Prefs(this).lightMode)
    }

    companion object {
        fun applyMode(light: Boolean) = AppCompatDelegate.setDefaultNightMode(
            if (light) AppCompatDelegate.MODE_NIGHT_NO else AppCompatDelegate.MODE_NIGHT_YES)
    }
}
