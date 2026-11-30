package uz.hokimiyat.feature.auth.ui.login

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ExpandMore
import androidx.compose.material.icons.outlined.Language
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.Pin
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.VoicelyBrush
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless login screen — Voicely "M6 · Kirish" design. Dark hero band with the
 * gradient logo tile + welcome copy, then dark filled field rows (leading icon +
 * uppercase label + focus glow), an inline locale-picker row, and the gradient
 * "Kirish" CTA. The TOTP row only appears after the API replies with
 * "2FA required". The standalone 2FA hint from the web is intentionally excluded.
 *
 * Light + dark: the hero band stays the branded purple radial in both modes, but
 * the body surface and field rows follow the resolved app theme (which itself
 * honors the cached theme preference, falling back to the system setting when the
 * user has never chosen one). See [rememberLoginColors].
 */

// ─── Theme-aware login palette ──────────────────────────────────────────────
// The M6 comp is dark-only; these tokens give it a faithful light twin. The
// hero band is deliberately excluded — it stays the branded purple radial in
// both modes. Everything below the hero swaps with the resolved app theme.
private data class LoginColors(
    val background: Color,
    val fieldBg: Color,
    val fieldBorder: Color,
    val label: Color,
    val text: Color,
    val placeholder: Color,
    val trailingIcon: Color,
    val focusIcon: Color,
    val focusBorder: Color,
    val focusGlow: Color,
)

private val DarkLoginColors = LoginColors(
    background = Palette.DarkBg,
    fieldBg = Palette.DarkCard,
    fieldBorder = Palette.DarkBorder,
    label = Palette.DarkTextFaint,
    text = Palette.DarkTextHi,
    placeholder = Palette.DarkTextFaint,
    trailingIcon = Palette.DarkTextFaint,
    focusIcon = Palette.AccentLight,
    focusBorder = Palette.Accent,
    focusGlow = Palette.Accent.copy(alpha = 0.14f),
)

private val LightLoginColors = LoginColors(
    background = Palette.LightBg,
    fieldBg = Palette.LightCard,
    fieldBorder = Palette.LightBorder,
    label = Palette.LightTextMuted,
    text = Palette.LightTextHi,
    placeholder = Palette.LightTextFaint,
    trailingIcon = Palette.LightTextMuted,
    focusIcon = Palette.Accent,
    focusBorder = Palette.Accent,
    focusGlow = Palette.Accent.copy(alpha = 0.10f),
)

private val LocalLoginColors = staticCompositionLocalOf { DarkLoginColors }

/**
 * Picks light vs dark login tokens off the *resolved* theme rather than the raw
 * system flag, so a user who forced Light (or Dark) via settings — a choice cached
 * in datastore and applied by HokimiyatTheme — sees the matching login. When no
 * preference was ever set, the resolved theme is the system setting, satisfying
 * "theme must be from system if not set before".
 */
@Composable
private fun rememberLoginColors(): LoginColors {
    // MaterialTheme.background is Palette.DarkBg only in the dark scheme, so it is
    // an exact, allocation-free readout of what HokimiyatTheme resolved.
    val dark = MaterialTheme.colorScheme.background == Palette.DarkBg
    return if (dark) DarkLoginColors else LightLoginColors
}

@Composable
fun LoginScreen(
    state: LoginUiState,
    onUsernameChange: (String) -> Unit,
    onPasswordChange: (String) -> Unit,
    onTotpChange: (String) -> Unit,
    onLocaleChange: (String) -> Unit,
    onSubmit: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val passwordFocus = remember { FocusRequester() }
    val totpFocus = remember { FocusRequester() }
    var passwordVisible by rememberSaveable { mutableStateOf(false) }

    LaunchedEffect(state.needsTotp) {
        if (state.needsTotp) totpFocus.requestFocus()
    }

    val submit: () -> Unit = { if (state.canSubmit && !state.isSubmitting) onSubmit() }

    // Body surface + field rows follow the resolved theme; the hero band is always
    // the branded purple radial. rememberLoginColors reads the theme MaterialTheme
    // already resolved from the cached pref / system setting.
    val colors = rememberLoginColors()

    CompositionLocalProvider(LocalLoginColors provides colors) {
        Surface(
            color = colors.background,
            modifier = modifier.fillMaxSize(),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    // imePadding shrinks the column height by the keyboard inset;
                    // combined with verticalScroll, the focused field's built-in
                    // BringIntoViewRequester can scroll it into the visible viewport.
                    .imePadding()
                    .verticalScroll(rememberScrollState()),
            ) {
                // Voicely M6: radial purple hero band, rounded at the bottom, with
                // the gradient logo tile + welcome copy. Edge-to-edge.
                BrandHeader()

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 26.dp),
            ) {
                Spacer(Modifier.height(26.dp))

                UsernameField(
                    value = state.username,
                    error = state.usernameError,
                    enabled = !state.isSubmitting,
                    onChange = onUsernameChange,
                    onNext = { passwordFocus.requestFocus() },
                )
                Spacer(Modifier.height(16.dp))

                PasswordField(
                    value = state.password,
                    error = state.passwordError,
                    enabled = !state.isSubmitting,
                    visible = passwordVisible,
                    onToggleVisibility = { passwordVisible = !passwordVisible },
                    onChange = onPasswordChange,
                    imeAction = if (state.needsTotp) ImeAction.Next else ImeAction.Done,
                    onImeAction = {
                        if (state.needsTotp) totpFocus.requestFocus() else submit()
                    },
                    focusRequester = passwordFocus,
                )

                if (state.needsTotp) {
                    Spacer(Modifier.height(16.dp))
                    TotpField(
                        value = state.totpCode,
                        error = state.totpError,
                        enabled = !state.isSubmitting,
                        onChange = onTotpChange,
                        onDone = submit,
                        focusRequester = totpFocus,
                    )
                }

                Spacer(Modifier.height(16.dp))
                LocaleRow(
                    activeTag = state.activeLocaleTag,
                    onSelect = onLocaleChange,
                )

                if (state.serverError != null) {
                    Spacer(Modifier.height(16.dp))
                    ServerErrorBanner(state.serverError)
                }

                Spacer(Modifier.height(24.dp))

                SubmitButton(
                    isSubmitting = state.isSubmitting,
                    enabled = state.canSubmit,
                    isConfirmStep = state.needsTotp,
                    onClick = onSubmit,
                )

                Spacer(Modifier.height(24.dp))
                }
            }
        }
    }
}

@Composable
private fun BrandHeader() {
    // Radial purple hero band, rounded at the bottom (30dp), edge-to-edge.
    // Reproduces the design's `radial-gradient(120% 90% at 50% 0%, ...)`.
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(bottomStart = 30.dp, bottomEnd = 30.dp))
            .background(
                Brush.radialGradient(
                    0.0f to Color(0xFF2A1F55),
                    0.6f to Color(0xFF16123A),
                    1.0f to Color(0xFF0D0B1F),
                    center = Offset(0.5f, 0f) * 1400f,
                    radius = 1300f,
                ),
            )
            .statusBarsPadding()
            .padding(start = 26.dp, end = 26.dp, top = 40.dp, bottom = 34.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            // Gradient logo tile — 64dp, 20dp radius, white "S".
            Box(
                modifier = Modifier
                    .size(64.dp)
                    .clip(scaledRadius(20.dp))
                    .background(VoicelyBrush.accent()),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "S",
                    style = MaterialTheme.typography.headlineSmall,
                    fontWeight = biasedWeight(FontWeight.W800),
                    color = Color.White,
                )
            }
            Spacer(Modifier.height(18.dp))
            Text(
                text = stringResource(I18nR.string.auth_login_title),
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = biasedWeight(FontWeight.W800),
                color = Palette.DarkTextHi,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                text = stringResource(I18nR.string.auth_login_subtitle),
                style = MaterialTheme.typography.bodyMedium,
                color = Palette.DarkTextMuted,
                textAlign = TextAlign.Center,
            )
        }
    }
}

// ─── Field row ──────────────────────────────────────────────────────────────
// Voicely M6 fields are a filled row (14dp radius) with a leading icon, an
// uppercase caption label above, and an accent border + soft glow when focused.
// Surface/border/text follow the resolved theme via LocalLoginColors; built on
// BasicTextField so the row chrome is fully custom.

@Composable
private fun FieldLabel(text: String) {
    Text(
        text = text.uppercase(),
        fontSize = 12.sp,
        fontWeight = FontWeight.Bold,
        letterSpacing = 0.3.sp,
        color = LocalLoginColors.current.label,
        modifier = Modifier.padding(bottom = 8.dp),
    )
}

@Composable
private fun FieldRow(
    leading: ImageVector,
    focused: Boolean,
    isError: Boolean,
    content: @Composable androidx.compose.foundation.layout.RowScope.() -> Unit,
) {
    val colors = LocalLoginColors.current
    val borderColor = when {
        isError -> HokimiyatColors.semantic.danger
        focused -> colors.focusBorder
        else -> colors.fieldBorder
    }
    val glow = if (focused && !isError) 4.dp else 0.dp
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        modifier = Modifier
            .fillMaxWidth()
            .clip(scaledRadius(14.dp))
            .then(
                if (glow > 0.dp) {
                    Modifier.background(colors.focusGlow)
                } else Modifier,
            )
            .background(colors.fieldBg, scaledRadius(14.dp))
            .border(1.dp, borderColor, scaledRadius(14.dp))
            .padding(horizontal = 16.dp, vertical = 14.dp),
    ) {
        Icon(
            imageVector = leading,
            contentDescription = null,
            tint = if (focused) colors.focusIcon else colors.placeholder,
            modifier = Modifier.size(20.dp),
        )
        content()
    }
}

@Composable
private fun rowTextField(
    value: String,
    onChange: (String) -> Unit,
    enabled: Boolean,
    placeholder: String,
    keyboardOptions: KeyboardOptions,
    keyboardActions: KeyboardActions,
    visualTransformation: VisualTransformation,
    onFocusChange: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
    letterSpacing: androidx.compose.ui.unit.TextUnit = androidx.compose.ui.unit.TextUnit.Unspecified,
) {
    val colors = LocalLoginColors.current
    // Share one TextStyle between the field and its placeholder so the cursor
    // height, baseline, and vertical position all match the 14sp row text — an
    // unset lineHeight makes BasicTextField's cursor render short and top-aligned.
    val fieldStyle = TextStyle(
        color = colors.text,
        fontSize = 14.sp,
        lineHeight = 20.sp,
        letterSpacing = letterSpacing,
    )
    Box(
        modifier = modifier,
        contentAlignment = Alignment.CenterStart,
    ) {
        BasicTextField(
            value = value,
            onValueChange = onChange,
            enabled = enabled,
            singleLine = true,
            textStyle = fieldStyle,
            cursorBrush = SolidColor(colors.focusBorder),
            keyboardOptions = keyboardOptions,
            keyboardActions = keyboardActions,
            visualTransformation = visualTransformation,
            modifier = Modifier
                .fillMaxWidth()
                .onFocusChanged { onFocusChange(it.isFocused) },
        )
        if (value.isEmpty()) {
            Text(
                text = placeholder,
                style = fieldStyle.copy(color = colors.placeholder),
            )
        }
    }
}

@Composable
private fun UsernameField(
    value: String,
    error: FieldError?,
    enabled: Boolean,
    onChange: (String) -> Unit,
    onNext: () -> Unit,
) {
    var focused by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth()) {
        FieldLabel(stringResource(I18nR.string.auth_login_username))
        FieldRow(Icons.Outlined.Person, focused, error != null) {
            rowTextField(
                value = value,
                onChange = onChange,
                enabled = enabled,
                placeholder = stringResource(I18nR.string.auth_login_username_placeholder),
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.Ascii,
                    imeAction = ImeAction.Next,
                ),
                keyboardActions = KeyboardActions(onNext = { onNext() }),
                visualTransformation = VisualTransformation.None,
                onFocusChange = { focused = it },
                modifier = Modifier.weight(1f),
            )
        }
        FieldError(error)
    }
}

@Composable
private fun PasswordField(
    value: String,
    error: FieldError?,
    enabled: Boolean,
    visible: Boolean,
    onToggleVisibility: () -> Unit,
    onChange: (String) -> Unit,
    imeAction: ImeAction,
    onImeAction: () -> Unit,
    focusRequester: FocusRequester,
) {
    var focused by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth()) {
        FieldLabel(stringResource(I18nR.string.auth_login_password))
        FieldRow(Icons.Outlined.Lock, focused, error != null) {
            rowTextField(
                value = value,
                onChange = onChange,
                enabled = enabled,
                placeholder = "••••••••",
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.Password,
                    imeAction = imeAction,
                ),
                keyboardActions = KeyboardActions(
                    onNext = { onImeAction() },
                    onDone = { onImeAction() },
                ),
                visualTransformation = if (visible) VisualTransformation.None
                else PasswordVisualTransformation(),
                onFocusChange = { focused = it },
                letterSpacing = if (visible) androidx.compose.ui.unit.TextUnit.Unspecified else 3.sp,
                modifier = Modifier
                    .weight(1f)
                    .focusRequester(focusRequester),
            )
            Icon(
                imageVector = if (visible) Icons.Outlined.VisibilityOff
                else Icons.Outlined.Visibility,
                contentDescription = null,
                tint = LocalLoginColors.current.trailingIcon,
                modifier = Modifier
                    .size(20.dp)
                    .clip(scaledRadius(4.dp))
                    .clickableNoRipple(onToggleVisibility),
            )
        }
        FieldError(error)
    }
}

@Composable
private fun TotpField(
    value: String,
    error: FieldError?,
    enabled: Boolean,
    onChange: (String) -> Unit,
    onDone: () -> Unit,
    focusRequester: FocusRequester,
) {
    var focused by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth()) {
        FieldLabel(stringResource(I18nR.string.auth_login_totp))
        FieldRow(Icons.Outlined.Pin, focused, error != null) {
            rowTextField(
                value = value,
                onChange = onChange,
                enabled = enabled,
                placeholder = "000000",
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.NumberPassword,
                    imeAction = ImeAction.Done,
                ),
                keyboardActions = KeyboardActions(onDone = { onDone() }),
                visualTransformation = VisualTransformation.None,
                onFocusChange = { focused = it },
                letterSpacing = 3.sp,
                modifier = Modifier
                    .weight(1f)
                    .focusRequester(focusRequester),
            )
        }
        Text(
            text = stringResource(error?.messageRes() ?: I18nR.string.auth_login_totp_help),
            fontSize = 12.sp,
            color = if (error != null) HokimiyatColors.semantic.danger else LocalLoginColors.current.placeholder,
            modifier = Modifier.padding(top = 6.dp),
        )
    }
}

@Composable
private fun FieldError(error: FieldError?) {
    if (error != null) {
        Text(
            text = stringResource(error.messageRes()),
            fontSize = 12.sp,
            color = HokimiyatColors.semantic.danger,
            modifier = Modifier.padding(top = 6.dp),
        )
    }
}

// ─── Inline locale row ──────────────────────────────────────────────────────
// The web put the language switcher top-right; the M6 mobile design makes it a
// full-width field row (globe + active locale + chevron) that opens a menu.

private data class LocaleOption(
    val tag: String,
    val labelRes: Int,
)

private val LocaleOptions: List<LocaleOption> = listOf(
    LocaleOption("uz", I18nR.string.auth_login_locale_uzbek_full),
    LocaleOption("en", I18nR.string.auth_login_locale_english_full),
)

@Composable
private fun LocaleRow(
    activeTag: String,
    onSelect: (String) -> Unit,
) {
    var expanded by rememberSaveable { mutableStateOf(false) }
    val active = LocaleOptions.firstOrNull { it.tag == activeTag } ?: LocaleOptions.first()
    val colors = LocalLoginColors.current
    Box(Modifier.testTag("login-locale-switcher")) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier
                .fillMaxWidth()
                .clip(scaledRadius(14.dp))
                .background(colors.fieldBg, scaledRadius(14.dp))
                .border(1.dp, colors.fieldBorder, scaledRadius(14.dp))
                .clickableNoRipple { expanded = true }
                .padding(horizontal = 16.dp, vertical = 13.dp),
        ) {
            Icon(
                imageVector = Icons.Outlined.Language,
                contentDescription = stringResource(I18nR.string.auth_login_change_language),
                tint = colors.placeholder,
                modifier = Modifier.size(20.dp),
            )
            Spacer(Modifier.size(10.dp))
            Text(
                text = stringResource(active.labelRes),
                fontSize = 14.sp,
                color = colors.text,
                modifier = Modifier.weight(1f),
            )
            Icon(
                imageVector = Icons.Outlined.ExpandMore,
                contentDescription = null,
                tint = colors.placeholder,
                modifier = Modifier.size(20.dp),
            )
        }
        DropdownMenu(
            expanded = expanded,
            onDismissRequest = { expanded = false },
        ) {
            LocaleOptions.forEach { option ->
                val isActive = option.tag == activeTag
                DropdownMenuItem(
                    text = {
                        Text(
                            text = stringResource(option.labelRes),
                            fontWeight = if (isActive) FontWeight.SemiBold else FontWeight.Normal,
                        )
                    },
                    onClick = {
                        expanded = false
                        onSelect(option.tag)
                    },
                )
            }
        }
    }
}

@Composable
private fun ServerErrorBanner(error: ServerError) {
    val danger = HokimiyatColors.semantic.danger
    val container = HokimiyatColors.semantic.dangerContainer
    Surface(
        color = container,
        shape = scaledRadius(8.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Text(
            text = stringResource(error.messageRes()),
            style = MaterialTheme.typography.bodySmall,
            color = danger,
            modifier = Modifier.padding(PaddingValues(horizontal = 12.dp, vertical = 10.dp)),
        )
    }
}

@Composable
private fun SubmitButton(
    isSubmitting: Boolean,
    enabled: Boolean,
    isConfirmStep: Boolean,
    onClick: () -> Unit,
) {
    // Voicely gradient CTA — 56dp, 16dp radius, purple gradient fill with a soft
    // accent glow. Disabled state dims via alpha so the gradient stays on-brand.
    val alpha = if (enabled || isSubmitting) 1f else 0.5f
    Surface(
        onClick = { if (enabled && !isSubmitting) onClick() },
        enabled = enabled && !isSubmitting,
        shape = scaledRadius(16.dp),
        color = Color.Transparent,
        modifier = Modifier
            .fillMaxWidth()
            .height(56.dp),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .background(VoicelyBrush.accent(), scaledRadius(16.dp))
                .graphicsLayer { this.alpha = alpha },
            contentAlignment = Alignment.Center,
        ) {
            if (isSubmitting) {
                CircularProgressIndicator(
                    color = Color.White,
                    strokeWidth = 2.dp,
                    modifier = Modifier.size(20.dp),
                )
            } else {
                Text(
                    text = stringResource(
                        if (isConfirmStep) I18nR.string.common_confirm
                        else I18nR.string.auth_login_submit,
                    ),
                    style = MaterialTheme.typography.labelLarge,
                    color = Color.White,
                )
            }
        }
    }
}

/** Tap handler with no ripple — the field rows carry their own chrome. */
private fun Modifier.clickableNoRipple(onClick: () -> Unit): Modifier = this.then(
    Modifier.clickable(
        interactionSource = androidx.compose.foundation.interaction.MutableInteractionSource(),
        indication = null,
        onClick = onClick,
    ),
)

private fun FieldError.messageRes(): Int = when (this) {
    FieldError.UsernameRequired -> I18nR.string.auth_login_username_required
    FieldError.UsernameInvalid -> I18nR.string.auth_login_username_invalid
    FieldError.PasswordRequired -> I18nR.string.auth_login_password_required
    FieldError.TotpRequired -> I18nR.string.auth_login_totp_required
    FieldError.TotpFormat -> I18nR.string.auth_login_totp_format
    FieldError.TotpInvalid -> I18nR.string.auth_login_totp_invalid
}

private fun ServerError.messageRes(): Int = when (this) {
    ServerError.InvalidCredentials -> I18nR.string.auth_login_invalid_credentials
    ServerError.RateLimited -> I18nR.string.auth_login_rate_limited
    ServerError.Generic -> I18nR.string.common_unexpected_error
}

@Preview(showBackground = true, name = "Idle · Dark")
@Composable
private fun LoginScreenIdleDarkPreview() {
    HokimiyatTheme(darkTheme = true) {
        LoginScreen(
            state = LoginUiState(),
            onUsernameChange = {},
            onPasswordChange = {},
            onTotpChange = {},
            onLocaleChange = {},
            onSubmit = {},
        )
    }
}

@Preview(showBackground = true, name = "Idle · Light")
@Composable
private fun LoginScreenIdleLightPreview() {
    HokimiyatTheme(darkTheme = false) {
        LoginScreen(
            state = LoginUiState(),
            onUsernameChange = {},
            onPasswordChange = {},
            onTotpChange = {},
            onLocaleChange = {},
            onSubmit = {},
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun LoginScreenWith2faPreview() {
    HokimiyatTheme {
        LoginScreen(
            state = LoginUiState(
                username = "user.one",
                password = "secret123",
                needsTotp = true,
                totpCode = "12",
                serverError = ServerError.InvalidCredentials,
            ),
            onUsernameChange = {},
            onPasswordChange = {},
            onTotpChange = {},
            onLocaleChange = {},
            onSubmit = {},
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun LoginScreenSubmittingPreview() {
    HokimiyatTheme {
        LoginScreen(
            state = LoginUiState(
                username = "user.one",
                password = "secret123",
                isSubmitting = true,
            ),
            onUsernameChange = {},
            onPasswordChange = {},
            onTotpChange = {},
            onLocaleChange = {},
            onSubmit = {},
        )
    }
}
