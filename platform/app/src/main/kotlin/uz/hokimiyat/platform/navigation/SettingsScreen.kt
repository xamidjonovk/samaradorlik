package uz.hokimiyat.platform.navigation

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlin.math.roundToInt
import androidx.compose.foundation.isSystemInDarkTheme
import uz.hokimiyat.core.datastore.preferences.ThemeMode
import uz.hokimiyat.core.designsystem.theme.AccentPreset
import uz.hokimiyat.core.designsystem.theme.BorderPreset
import uz.hokimiyat.core.designsystem.theme.SurfacePreset
import uz.hokimiyat.core.designsystem.theme.UiCustomization
import uz.hokimiyat.core.designsystem.theme.WeightOption
import uz.hokimiyat.core.designsystem.theme.WeightRole
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.i18n.R as I18nR

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    // samaradorlik-47k: null hides the Telegram entry (e.g. in previews).
    onLinkTelegram: (() -> Unit)? = null,
    viewModel: SettingsViewModel = hiltViewModel(),
) {
    val themeMode by viewModel.themeMode.collectAsStateWithLifecycle()
    val localeOverride by viewModel.localeOverride.collectAsStateWithLifecycle()
    val ui by viewModel.uiCustomization.collectAsStateWithLifecycle()

    Scaffold(
        modifier = modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = stringResource(I18nR.string.settings_title),
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Outlined.ArrowBack,
                            contentDescription = stringResource(I18nR.string.common_go_back),
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                ),
                windowInsets = WindowInsets(0),
            )
        },
    ) { padding ->
        LazyColumn(
            contentPadding = PaddingValues(
                start = 16.dp,
                end = 16.dp,
                top = 8.dp,
                bottom = 120.dp,
            ),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
        ) {
            // samaradorlik-47k: link/relink entry, parity with the web
            // Profil → Telegram tab.
            if (onLinkTelegram != null) {
                item {
                    Text(
                        text = "Telegram",
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontWeight = biasedWeight(FontWeight.Medium),
                    )
                }
                item {
                    Surface(
                        onClick = onLinkTelegram,
                        shape = RoundedCornerShape(12.dp),
                        color = MaterialTheme.colorScheme.surface,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(
                            text = "Telegramni bog'lash",
                            style = MaterialTheme.typography.bodyLarge,
                            modifier = Modifier.padding(16.dp),
                        )
                    }
                }
            }

            item {
                Text(
                    text = stringResource(I18nR.string.settings_theme),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontWeight = biasedWeight(FontWeight.Medium),
                )
            }
            item {
                ThemeModeCard(
                    selected = themeMode,
                    onSelect = viewModel::setThemeMode,
                )
            }
            item {
                Text(
                    text = stringResource(I18nR.string.settings_language),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontWeight = biasedWeight(FontWeight.Medium),
                )
            }
            item {
                LanguageCard(
                    selected = localeOverride,
                    onSelect = viewModel::setLocale,
                )
            }

            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = stringResource(I18nR.string.settings_ui_section),
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontWeight = biasedWeight(FontWeight.Medium),
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(onClick = viewModel::resetUiCustomization) {
                        Text(stringResource(I18nR.string.settings_ui_reset))
                    }
                }
            }
            item {
                UiCustomizationCard(
                    ui = ui,
                    onFontScale = viewModel::setFontScale,
                    onWeight = viewModel::setWeight,
                    onRadiusScale = viewModel::setRadiusScale,
                    onBorderScale = viewModel::setBorderScale,
                    onAccent = viewModel::setAccent,
                    onSurface = viewModel::setSurface,
                    onBorder = viewModel::setBorder,
                )
            }
        }
    }
}

@Composable
private fun LanguageCard(
    selected: String?,
    onSelect: (String?) -> Unit,
) {
    Surface(
        shape = scaledRadius(16.dp),
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
        shadowElevation = 1.dp,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.padding(vertical = 4.dp)) {
            LanguageRow(
                labelRes = I18nR.string.settings_language_system,
                selected = selected == null,
                onClick = { onSelect(null) },
            )
            LanguageRow(
                labelRes = I18nR.string.settings_language_uzbek,
                selected = selected == "uz",
                onClick = { onSelect("uz") },
            )
            LanguageRow(
                labelRes = I18nR.string.settings_language_english,
                selected = selected == "en",
                onClick = { onSelect("en") },
            )
        }
    }
}

@Composable
private fun LanguageRow(
    labelRes: Int,
    selected: Boolean,
    onClick: () -> Unit,
) {
    Surface(
        onClick = onClick,
        color = MaterialTheme.colorScheme.surface,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            RadioButton(selected = selected, onClick = onClick)
            Text(
                text = stringResource(labelRes),
                style = MaterialTheme.typography.bodyLarge,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

@Composable
private fun ThemeModeCard(
    selected: ThemeMode,
    onSelect: (ThemeMode) -> Unit,
) {
    Surface(
        shape = scaledRadius(16.dp),
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
        shadowElevation = 1.dp,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.padding(vertical = 4.dp)) {
            ThemeModeRow(
                labelRes = I18nR.string.settings_theme_system,
                selected = selected == ThemeMode.System,
                onClick = { onSelect(ThemeMode.System) },
            )
            ThemeModeRow(
                labelRes = I18nR.string.settings_theme_light,
                selected = selected == ThemeMode.Light,
                onClick = { onSelect(ThemeMode.Light) },
            )
            ThemeModeRow(
                labelRes = I18nR.string.settings_theme_dark,
                selected = selected == ThemeMode.Dark,
                onClick = { onSelect(ThemeMode.Dark) },
            )
        }
    }
}

@Composable
private fun ThemeModeRow(
    labelRes: Int,
    selected: Boolean,
    onClick: () -> Unit,
) {
    Surface(
        onClick = onClick,
        color = MaterialTheme.colorScheme.surface,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            RadioButton(selected = selected, onClick = onClick)
            Text(
                text = stringResource(labelRes),
                style = MaterialTheme.typography.bodyLarge,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// UI / theme customization card — font size + weight + radius sliders and
// accent + surface preset chip rows. Applies live app-wide because the values
// feed HokimiyatTheme in HokimiyatNavHost.
// ─────────────────────────────────────────────────────────────────────────────

@Composable
private fun UiCustomizationCard(
    ui: UiCustomization,
    onFontScale: (Float) -> Unit,
    onWeight: (WeightRole, WeightOption) -> Unit,
    onRadiusScale: (Float) -> Unit,
    onBorderScale: (Float) -> Unit,
    onAccent: (AccentPreset) -> Unit,
    onSurface: (SurfacePreset) -> Unit,
    onBorder: (BorderPreset) -> Unit,
) {
    Surface(
        shape = scaledRadius(16.dp),
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
        shadowElevation = 1.dp,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp),
        ) {
            SliderSetting(
                labelRes = I18nR.string.settings_ui_font_size,
                value = ui.fontScale,
                valueRange = UiCustomization.MIN_FONT_SCALE..UiCustomization.MAX_FONT_SCALE,
                valueLabel = "${(ui.fontScale * 100).toInt()}%",
                onValueChange = onFontScale,
            )
            // Per-role text weights — each a 4-option segmented control.
            SettingLabel(I18nR.string.settings_ui_font_weight)
            WeightRoleRow(I18nR.string.settings_ui_role_headers, ui.weights.headers) {
                onWeight(WeightRole.Headers, it)
            }
            WeightRoleRow(I18nR.string.settings_ui_role_titles, ui.weights.titles) {
                onWeight(WeightRole.Titles, it)
            }
            WeightRoleRow(I18nR.string.settings_ui_role_context, ui.weights.context) {
                onWeight(WeightRole.Context, it)
            }
            WeightRoleRow(I18nR.string.settings_ui_role_badges, ui.weights.badges) {
                onWeight(WeightRole.Badges, it)
            }
            WeightRoleRow(I18nR.string.settings_ui_role_times, ui.weights.times) {
                onWeight(WeightRole.Times, it)
            }

            SliderSetting(
                labelRes = I18nR.string.settings_ui_radius,
                value = ui.radiusScale,
                valueRange = UiCustomization.MIN_RADIUS_SCALE..UiCustomization.MAX_RADIUS_SCALE,
                valueLabel = "${(ui.radiusScale * 100).toInt()}%",
                onValueChange = onRadiusScale,
            )
            SliderSetting(
                labelRes = I18nR.string.settings_ui_border_width,
                value = ui.borderScale,
                valueRange = UiCustomization.MIN_BORDER_SCALE..UiCustomization.MAX_BORDER_SCALE,
                valueLabel = "${"%.1f".format(ui.borderScale)}×",
                onValueChange = onBorderScale,
            )

            SettingLabel(I18nR.string.settings_ui_border_color)
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                BorderPreset.entries.forEach { preset ->
                    BorderChip(
                        preset = preset,
                        selected = ui.border == preset,
                        onClick = { onBorder(preset) },
                    )
                }
            }

            // Swatch previews follow the ACTIVE light/dark mode so what you see
            // in Settings matches how the accent/surface will render right now.
            val dark = isSystemInDarkTheme()

            SettingLabel(I18nR.string.settings_ui_accent)
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                AccentPreset.entries.forEach { preset ->
                    SwatchDot(
                        color = if (dark) preset.solidDark else preset.solid,
                        selected = ui.accent == preset,
                        onClick = { onAccent(preset) },
                    )
                }
            }

            SettingLabel(I18nR.string.settings_ui_surface)
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                SurfacePreset.entries.forEach { preset ->
                    SurfaceSwatch(
                        bg = if (dark) preset.darkBg else preset.lightBg,
                        card = if (dark) preset.darkCard else preset.lightCard,
                        selected = ui.surface == preset,
                        onClick = { onSurface(preset) },
                    )
                }
            }
        }
    }
}

@Composable
private fun SettingLabel(labelRes: Int) {
    Text(
        text = stringResource(labelRes),
        style = MaterialTheme.typography.labelLarge,
        fontWeight = biasedWeight(FontWeight.SemiBold),
        color = MaterialTheme.colorScheme.onSurface,
    )
}

@Composable
private fun SliderSetting(
    labelRes: Int,
    value: Float,
    valueRange: ClosedFloatingPointRange<Float>,
    valueLabel: String,
    onValueChange: (Float) -> Unit,
    steps: Int = 0,
) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = stringResource(labelRes),
                style = MaterialTheme.typography.labelLarge,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                modifier = Modifier.weight(1f),
            )
            Text(
                text = valueLabel,
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = biasedWeight(FontWeight.Bold),
            )
        }
        Slider(
            value = value,
            onValueChange = onValueChange,
            valueRange = valueRange,
            steps = steps,
        )
    }
}

@Composable
private fun SwatchDot(color: Color, selected: Boolean, onClick: () -> Unit) {
    val ring = if (selected) MaterialTheme.colorScheme.onSurface else Color.Transparent
    Box(
        modifier = Modifier
            .size(40.dp)
            .clip(CircleShape)
            .border(2.dp, ring, CircleShape)
            .padding(4.dp)
            .clip(CircleShape)
            .background(color)
            .clickable(onClick = onClick),
    )
}

@Composable
private fun SurfaceSwatch(
    bg: Color,
    card: Color,
    selected: Boolean,
    onClick: () -> Unit,
) {
    val ring = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant
    Box(
        modifier = Modifier
            .size(width = 54.dp, height = 40.dp)
            .clip(scaledRadius(12.dp))
            .border(2.dp, ring, scaledRadius(12.dp))
            .background(bg)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier = Modifier
                .size(width = 34.dp, height = 20.dp)
                .clip(scaledRadius(6.dp))
                .background(card),
        )
    }
}

@Composable
private fun WeightRoleRow(
    labelRes: Int,
    selected: WeightOption,
    onSelect: (WeightOption) -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(
            text = stringResource(labelRes),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontWeight = FontWeight.Medium,
        )
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant),
        ) {
            WeightOption.entries.forEach { option ->
                val active = option == selected
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(12.dp))
                        .background(
                            if (active) MaterialTheme.colorScheme.primary else Color.Transparent,
                        )
                        .clickable { onSelect(option) }
                        .padding(vertical = 9.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = stringResource(weightOptionLabel(option)),
                        style = MaterialTheme.typography.labelMedium,
                        // Preview the actual weight so the choice is legible.
                        fontWeight = option.weight,
                        color = if (active) {
                            MaterialTheme.colorScheme.onPrimary
                        } else {
                            MaterialTheme.colorScheme.onSurface
                        },
                    )
                }
            }
        }
    }
}

private fun weightOptionLabel(option: WeightOption): Int = when (option) {
    WeightOption.Thin -> I18nR.string.settings_ui_weight_thin
    WeightOption.Normal -> I18nR.string.settings_ui_weight_normal
    WeightOption.Bold -> I18nR.string.settings_ui_weight_bold
    WeightOption.ExtraBold -> I18nR.string.settings_ui_weight_extrabold
}

@Composable
private fun BorderChip(preset: BorderPreset, selected: Boolean, onClick: () -> Unit) {
    val bg = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface
    val fg = if (selected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant
    val ring = if (selected) Color.Transparent else MaterialTheme.colorScheme.outlineVariant
    Surface(
        color = bg,
        contentColor = fg,
        shape = RoundedCornerShape(50),
        border = androidx.compose.foundation.BorderStroke(1.dp, ring),
        modifier = Modifier.clickable(onClick = onClick),
    ) {
        Text(
            text = stringResource(borderPresetLabel(preset)),
            style = MaterialTheme.typography.labelMedium,
            fontWeight = biasedWeight(FontWeight.Medium),
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
        )
    }
}

private fun borderPresetLabel(preset: BorderPreset): Int = when (preset) {
    BorderPreset.None -> I18nR.string.settings_ui_border_none
    BorderPreset.Hairline -> I18nR.string.settings_ui_border_hairline
    BorderPreset.Accent -> I18nR.string.settings_ui_border_accent
    BorderPreset.Strong -> I18nR.string.settings_ui_border_strong
}
