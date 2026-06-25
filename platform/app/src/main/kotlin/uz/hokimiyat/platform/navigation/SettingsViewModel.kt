package uz.hokimiyat.platform.navigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import uz.hokimiyat.core.datastore.preferences.AppPreferences
import uz.hokimiyat.core.datastore.preferences.ThemeMode
import uz.hokimiyat.core.i18n.LocaleManager

@HiltViewModel
class SettingsViewModel @Inject constructor(
    private val prefs: AppPreferences,
    private val localeManager: LocaleManager,
) : ViewModel() {

    val themeMode: StateFlow<ThemeMode> = prefs.themeMode
        .stateIn(viewModelScope, SharingStarted.Eagerly, ThemeMode.System)

    /** `null` = follow device locale, otherwise BCP-47 tag (`uz`, `en`). */
    val localeOverride: StateFlow<String?> = prefs.localeOverride
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)

    fun setThemeMode(mode: ThemeMode) {
        viewModelScope.launch { prefs.setThemeMode(mode) }
    }

    fun setLocale(tag: String?) {
        viewModelScope.launch { localeManager.setOverride(tag) }
    }
}
