package uz.hokimiyat.feature.auth.ui.login

import androidx.compose.foundation.background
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
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Language
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.VoicelyBrush
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless login screen. ViewModel-free — the route binds [state] +
 * callbacks. Mirrors `mobile/app/login.tsx`: brand header, username + password
 * fields, conditional TOTP input that appears after the API replies with
 * "2FA required", server-error banner, primary submit button.
 */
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

    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        Box(modifier = Modifier.fillMaxSize()) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    // imePadding shrinks the column height by the keyboard
                    // inset; combined with verticalScroll, the focused
                    // TextField's built-in BringIntoViewRequester can scroll
                    // it into the visible (post-IME) viewport.
                    .imePadding()
                    .verticalScroll(rememberScrollState()),
            ) {
                // Voicely M6: radial purple hero band, rounded at the bottom,
                // with the gradient logo tile + welcome copy. Edge-to-edge.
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

                Spacer(Modifier.height(18.dp))

                Text(
                    text = stringResource(I18nR.string.auth_login_2fa_note),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.fillMaxWidth(),
                )

                Spacer(Modifier.height(24.dp))
                } // fields column
            }

            LocaleSwitcher(
                activeTag = state.activeLocaleTag,
                onSelect = onLocaleChange,
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(top = 12.dp, end = 12.dp),
            )
        }
    }
}

private data class LocaleOption(
    val tag: String,
    val flagRes: Int,
    val labelRes: Int,
)

private val LocaleOptions: List<LocaleOption> = listOf(
    LocaleOption("uz", I18nR.string.auth_login_locale_uzbek_flag, I18nR.string.auth_login_locale_uzbek),
    LocaleOption("en", I18nR.string.auth_login_locale_english_flag, I18nR.string.auth_login_locale_english),
)

@Composable
private fun LocaleSwitcher(
    activeTag: String,
    onSelect: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    var expanded by rememberSaveable { mutableStateOf(false) }
    Box(modifier = modifier.testTag("login-locale-switcher")) {
        IconButton(onClick = { expanded = true }) {
            Icon(
                imageVector = Icons.Outlined.Language,
                contentDescription = stringResource(I18nR.string.auth_login_change_language),
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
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
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                        ) {
                            Text(
                                text = stringResource(option.flagRes),
                                style = MaterialTheme.typography.titleMedium,
                            )
                            Text(
                                text = stringResource(option.labelRes),
                                fontWeight = if (isActive) FontWeight.SemiBold else FontWeight.Normal,
                            )
                        }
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

@Composable
private fun UsernameField(
    value: String,
    error: FieldError?,
    enabled: Boolean,
    onChange: (String) -> Unit,
    onNext: () -> Unit,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        enabled = enabled,
        label = { Text(stringResource(I18nR.string.auth_login_username)) },
        placeholder = { Text(stringResource(I18nR.string.auth_login_username_placeholder)) },
        isError = error != null,
        singleLine = true,
        keyboardOptions = KeyboardOptions(
            keyboardType = KeyboardType.Ascii,
            imeAction = ImeAction.Next,
        ),
        keyboardActions = KeyboardActions(onNext = { onNext() }),
        supportingText = if (error != null) {
            { Text(stringResource(error.messageRes())) }
        } else null,
        modifier = Modifier.fillMaxWidth(),
    )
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
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        enabled = enabled,
        label = { Text(stringResource(I18nR.string.auth_login_password)) },
        isError = error != null,
        singleLine = true,
        visualTransformation = if (visible) VisualTransformation.None else PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(
            keyboardType = KeyboardType.Password,
            imeAction = imeAction,
        ),
        keyboardActions = KeyboardActions(
            onNext = { onImeAction() },
            onDone = { onImeAction() },
        ),
        trailingIcon = {
            IconButton(onClick = onToggleVisibility) {
                Icon(
                    imageVector = if (visible) Icons.Outlined.VisibilityOff
                    else Icons.Outlined.Visibility,
                    contentDescription = null,
                )
            }
        },
        supportingText = if (error != null) {
            { Text(stringResource(error.messageRes())) }
        } else null,
        modifier = Modifier
            .fillMaxWidth()
            .focusRequester(focusRequester),
    )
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
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        enabled = enabled,
        label = { Text(stringResource(I18nR.string.auth_login_totp)) },
        placeholder = { Text("000000") },
        isError = error != null,
        singleLine = true,
        keyboardOptions = KeyboardOptions(
            keyboardType = KeyboardType.NumberPassword,
            imeAction = ImeAction.Done,
        ),
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        supportingText = {
            Text(
                text = stringResource(
                    error?.messageRes() ?: I18nR.string.auth_login_totp_help,
                ),
            )
        },
        modifier = Modifier
            .fillMaxWidth()
            .focusRequester(focusRequester),
    )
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

@Preview(showBackground = true)
@Composable
private fun LoginScreenIdlePreview() {
    HokimiyatTheme {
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
