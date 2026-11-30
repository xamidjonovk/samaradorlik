package uz.hokimiyat.platform.navigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import uz.hokimiyat.core.datastore.preferences.AppPreferences
import uz.hokimiyat.core.datastore.preferences.ThemeMode
import uz.hokimiyat.core.designsystem.theme.AccentPreset
import uz.hokimiyat.core.designsystem.theme.BorderPreset
import uz.hokimiyat.core.designsystem.theme.RoleWeights
import uz.hokimiyat.core.designsystem.theme.SurfacePreset
import uz.hokimiyat.core.designsystem.theme.UiCustomization
import uz.hokimiyat.core.designsystem.theme.WeightOption
import uz.hokimiyat.core.designsystem.theme.WeightRole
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

    // Numeric sliders (font/radius/border scales).
    private val numericFlow = combine(
        prefs.uiFontScale, prefs.uiRadiusScale, prefs.uiBorderScale,
    ) { font, radius, border -> Numeric(font, radius, border) }

    // Per-role weights.
    private val weightsFlow = combine(
        prefs.uiWeightHeaders, prefs.uiWeightTitles, prefs.uiWeightContext,
        prefs.uiWeightBadges, prefs.uiWeightTimes,
    ) { h, t, c, b, ti ->
        val d = RoleWeights()
        RoleWeights(
            headers = WeightOption.fromTag(h, d.headers),
            titles = WeightOption.fromTag(t, d.titles),
            context = WeightOption.fromTag(c, d.context),
            badges = WeightOption.fromTag(b, d.badges),
            times = WeightOption.fromTag(ti, d.times),
        )
    }

    // Color/border presets.
    private val presetsFlow = combine(
        prefs.uiAccent, prefs.uiSurface, prefs.uiBorder,
    ) { accent, surface, border -> Triple(accent, surface, border) }

    /** Assembled UI/theme customization applied app-wide by HokimiyatTheme. */
    val uiCustomization: StateFlow<UiCustomization> = combine(
        numericFlow, weightsFlow, presetsFlow,
    ) { n, weights, presets ->
        UiCustomization(
            fontScale = n.font,
            weights = weights,
            radiusScale = n.radius,
            borderScale = n.border,
            accent = AccentPreset.fromTag(presets.first),
            surface = SurfacePreset.fromTag(presets.second),
            border = BorderPreset.fromTag(presets.third),
        ).sanitized()
    }.stateIn(viewModelScope, SharingStarted.Eagerly, UiCustomization.Default)

    private data class Numeric(val font: Float, val radius: Float, val border: Float)

    fun setThemeMode(mode: ThemeMode) {
        viewModelScope.launch { prefs.setThemeMode(mode) }
    }

    fun setLocale(tag: String?) {
        viewModelScope.launch { localeManager.setOverride(tag) }
    }

    fun setFontScale(scale: Float) {
        viewModelScope.launch { prefs.setUiFontScale(scale) }
    }

    fun setWeight(role: WeightRole, option: WeightOption) {
        val roleTag = when (role) {
            WeightRole.Headers -> "headers"
            WeightRole.Titles -> "titles"
            WeightRole.Context -> "context"
            WeightRole.Badges -> "badges"
            WeightRole.Times -> "times"
        }
        viewModelScope.launch { prefs.setUiWeight(roleTag, option.tag) }
    }

    fun setRadiusScale(scale: Float) {
        viewModelScope.launch { prefs.setUiRadiusScale(scale) }
    }

    fun setAccent(preset: AccentPreset) {
        viewModelScope.launch { prefs.setUiAccent(preset.tag) }
    }

    fun setSurface(preset: SurfacePreset) {
        viewModelScope.launch { prefs.setUiSurface(preset.tag) }
    }

    fun setBorderScale(scale: Float) {
        viewModelScope.launch { prefs.setUiBorderScale(scale) }
    }

    fun setBorder(preset: BorderPreset) {
        viewModelScope.launch { prefs.setUiBorder(preset.tag) }
    }

    fun resetUiCustomization() {
        viewModelScope.launch { prefs.resetUiCustomization() }
    }
}
