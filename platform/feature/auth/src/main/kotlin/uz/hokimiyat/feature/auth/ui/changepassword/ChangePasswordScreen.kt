package uz.hokimiyat.feature.auth.ui.changepassword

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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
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
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless change-password screen. Mirrors the frontend
 * `app/(auth)/change-password/page.tsx`: header, two password fields,
 * server-error banner, cancel + save action row.
 */
@Composable
fun ChangePasswordScreen(
    state: ChangePasswordUiState,
    onNewPasswordChange: (String) -> Unit,
    onConfirmChange: (String) -> Unit,
    onCancel: () -> Unit,
    onSubmit: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val confirmFocus = remember { FocusRequester() }
    var newVisible by rememberSaveable { mutableStateOf(false) }
    var confirmVisible by rememberSaveable { mutableStateOf(false) }

    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 24.dp, vertical = 32.dp),
        ) {
            Header()
            Spacer(Modifier.height(24.dp))

            Text(
                text = stringResource(I18nR.string.auth_change_password_new_label),
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(8.dp))
            OutlinedTextField(
                value = state.newPassword,
                onValueChange = onNewPasswordChange,
                enabled = !state.isSubmitting,
                singleLine = true,
                visualTransformation = if (newVisible) {
                    VisualTransformation.None
                } else {
                    PasswordVisualTransformation()
                },
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.Password,
                    imeAction = ImeAction.Next,
                ),
                trailingIcon = {
                    val icon = if (newVisible) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility
                    IconButton(onClick = { newVisible = !newVisible }) {
                        Icon(imageVector = icon, contentDescription = null)
                    }
                },
                isError = state.newPasswordError != null,
                supportingText = state.newPasswordError?.let { err ->
                    { Text(stringResource(err.messageRes())) }
                },
                modifier = Modifier.fillMaxWidth(),
            )

            Spacer(Modifier.height(16.dp))

            Text(
                text = stringResource(I18nR.string.auth_change_password_confirm_label),
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(8.dp))
            OutlinedTextField(
                value = state.confirmPassword,
                onValueChange = onConfirmChange,
                enabled = !state.isSubmitting,
                singleLine = true,
                visualTransformation = if (confirmVisible) {
                    VisualTransformation.None
                } else {
                    PasswordVisualTransformation()
                },
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.Password,
                    imeAction = ImeAction.Done,
                ),
                keyboardActions = KeyboardActions(onDone = { onSubmit() }),
                trailingIcon = {
                    val icon = if (confirmVisible) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility
                    IconButton(onClick = { confirmVisible = !confirmVisible }) {
                        Icon(imageVector = icon, contentDescription = null)
                    }
                },
                isError = state.confirmError != null,
                supportingText = state.confirmError?.let { err ->
                    { Text(stringResource(err.messageRes())) }
                },
                modifier = Modifier
                    .fillMaxWidth()
                    .focusRequester(confirmFocus),
            )

            if (state.serverError != null) {
                Spacer(Modifier.height(16.dp))
                ErrorBanner(text = stringResource(state.serverError.messageRes()))
            }

            Spacer(Modifier.height(24.dp))

            Row(
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                OutlinedButton(
                    onClick = onCancel,
                    enabled = !state.isSubmitting,
                    modifier = Modifier
                        .weight(1f)
                        .heightIn(min = 48.dp),
                ) {
                    Text(stringResource(I18nR.string.common_cancel))
                }
                Button(
                    onClick = onSubmit,
                    enabled = state.canSubmit,
                    modifier = Modifier
                        .weight(1f)
                        .heightIn(min = 48.dp),
                ) {
                    if (state.isSubmitting) {
                        CircularProgressIndicator(
                            color = MaterialTheme.colorScheme.onPrimary,
                            strokeWidth = 2.dp,
                            modifier = Modifier.size(20.dp),
                        )
                    } else {
                        Text(stringResource(I18nR.string.auth_change_password_save))
                    }
                }
            }
        }
    }
}

@Composable
private fun Header() {
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier
                .size(56.dp)
                .clip(scaledRadius(14.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = Icons.Outlined.Key,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(28.dp),
            )
        }
        Spacer(Modifier.height(12.dp))
        Text(
            text = stringResource(I18nR.string.auth_change_password_title),
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onBackground,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            text = stringResource(I18nR.string.auth_change_password_subtitle),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun ErrorBanner(text: String) {
    val danger = HokimiyatColors.semantic.danger
    val container = HokimiyatColors.semantic.dangerContainer
    Surface(
        color = container,
        shape = scaledRadius(8.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.bodySmall,
            color = danger,
            modifier = Modifier.padding(PaddingValues(horizontal = 12.dp, vertical = 10.dp)),
        )
    }
}

private fun PasswordFieldError.messageRes(): Int = when (this) {
    PasswordFieldError.TooShort -> I18nR.string.auth_change_password_too_short
    PasswordFieldError.Mismatch -> I18nR.string.auth_change_password_mismatch
}

private fun ChangePasswordServerError.messageRes(): Int = when (this) {
    ChangePasswordServerError.SameAsTemp -> I18nR.string.auth_change_password_same_as_temp
    ChangePasswordServerError.Invalid -> I18nR.string.auth_change_password_invalid
    ChangePasswordServerError.SessionExpired -> I18nR.string.auth_change_password_session_expired
    ChangePasswordServerError.Generic -> I18nR.string.auth_change_password_generic_error
}

@Preview(showBackground = true)
@Composable
private fun ChangePasswordEmptyPreview() {
    HokimiyatTheme {
        ChangePasswordScreen(
            state = ChangePasswordUiState(),
            onNewPasswordChange = {},
            onConfirmChange = {},
            onCancel = {},
            onSubmit = {},
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun ChangePasswordErrorPreview() {
    HokimiyatTheme {
        ChangePasswordScreen(
            state = ChangePasswordUiState(
                newPassword = "newpass1",
                confirmPassword = "newpass1",
                serverError = ChangePasswordServerError.SameAsTemp,
            ),
            onNewPasswordChange = {},
            onConfirmChange = {},
            onCancel = {},
            onSubmit = {},
        )
    }
}
