package uz.hokimiyat.feature.auth.ui.setup2fa

import androidx.compose.foundation.BorderStroke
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
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless 2FA-setup screen. Renders one of three layouts driven by
 * [Setup2faUiState.status]: a centered spinner while the bootstrap challenge
 * is fetched, a "back to login" fallback when setup fails terminally, and
 * the steps + QR + verify form once the otpauth URI + secret are in hand.
 */
@Composable
fun Setup2faScreen(
    state: Setup2faUiState,
    onCodeChange: (String) -> Unit,
    onVerify: () -> Unit,
    onCancel: () -> Unit,
    onRetryStart: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        when (val status = state.status) {
            Setup2faStatus.Loading -> LoadingLayout()
            Setup2faStatus.SetupFailed -> SetupFailedLayout(onRetry = onRetryStart, onBack = onCancel)
            is Setup2faStatus.Ready -> ReadyLayout(
                qrUri = status.qrUri,
                secret = status.secret,
                code = state.code,
                isVerifying = state.isVerifying,
                canVerify = state.canVerify,
                verifyError = state.verifyError,
                onCodeChange = onCodeChange,
                onVerify = onVerify,
                onCancel = onCancel,
            )
        }
    }
}

@Composable
private fun LoadingLayout() {
    Column(
        modifier = Modifier.fillMaxSize(),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        CircularProgressIndicator()
        Spacer(Modifier.height(12.dp))
        Text(
            text = stringResource(I18nR.string.auth_setup2fa_loading),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun SetupFailedLayout(onRetry: () -> Unit, onBack: () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 24.dp, vertical = 32.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        ErrorBanner(text = stringResource(I18nR.string.auth_setup2fa_setup_failed))
        Spacer(Modifier.height(20.dp))
        Button(onClick = onRetry, modifier = Modifier.fillMaxWidth()) {
            Text(stringResource(I18nR.string.common_retry))
        }
        Spacer(Modifier.height(8.dp))
        TextButton(onClick = onBack, modifier = Modifier.fillMaxWidth()) {
            Text(stringResource(I18nR.string.auth_setup2fa_back_to_login))
        }
    }
}

@Composable
private fun ReadyLayout(
    qrUri: String,
    secret: String,
    code: String,
    isVerifying: Boolean,
    canVerify: Boolean,
    verifyError: VerifyError?,
    onCodeChange: (String) -> Unit,
    onVerify: () -> Unit,
    onCancel: () -> Unit,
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
        StepsList()
        Spacer(Modifier.height(20.dp))
        QrCard(qrUri = qrUri, secret = secret)
        Spacer(Modifier.height(20.dp))

        Text(
            text = stringResource(I18nR.string.auth_setup2fa_code_label),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(8.dp))

        OutlinedTextField(
            value = code,
            onValueChange = onCodeChange,
            enabled = !isVerifying,
            singleLine = true,
            placeholder = { Text("000000") },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
            isError = verifyError != null,
            supportingText = if (verifyError != null) {
                { Text(stringResource(verifyError.messageRes())) }
            } else null,
            modifier = Modifier.fillMaxWidth(),
        )

        Spacer(Modifier.height(20.dp))

        ActionRow(
            isVerifying = isVerifying,
            canVerify = canVerify,
            onCancel = onCancel,
            onVerify = onVerify,
        )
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
                imageVector = Icons.Outlined.Lock,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(28.dp),
            )
        }
        Spacer(Modifier.height(12.dp))
        Text(
            text = stringResource(I18nR.string.auth_setup2fa_title),
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onBackground,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            text = stringResource(I18nR.string.auth_setup2fa_subtitle),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun StepsList() {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        listOf(
            I18nR.string.auth_setup2fa_step1,
            I18nR.string.auth_setup2fa_step2,
            I18nR.string.auth_setup2fa_step3,
        ).forEach { res ->
            Text(
                text = stringResource(res),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface,
            )
        }
    }
}

@Composable
private fun QrCard(qrUri: String, secret: String) {
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Surface(
            color = Color.White,
            shape = scaledRadius(12.dp),
            border = BorderStroke(
                width = 1.dp,
                color = MaterialTheme.colorScheme.outlineVariant,
            ),
        ) {
            QrCodeImage(
                content = qrUri,
                sizeDp = 192.dp,
                modifier = Modifier
                    .padding(12.dp)
                    .size(192.dp),
            )
        }
        Spacer(Modifier.height(10.dp))
        Text(
            text = secret,
            style = MaterialTheme.typography.bodySmall,
            fontFamily = FontFamily.Monospace,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
            modifier = Modifier.widthIn(max = 280.dp),
        )
    }
}

@Composable
private fun ActionRow(
    isVerifying: Boolean,
    canVerify: Boolean,
    onCancel: () -> Unit,
    onVerify: () -> Unit,
) {
    Row(
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        OutlinedButton(
            onClick = onCancel,
            enabled = !isVerifying,
            modifier = Modifier
                .weight(1f)
                .heightIn(min = 48.dp),
        ) {
            Text(stringResource(I18nR.string.common_cancel))
        }
        Button(
            onClick = onVerify,
            enabled = canVerify,
            modifier = Modifier
                .weight(1f)
                .heightIn(min = 48.dp),
        ) {
            if (isVerifying) {
                CircularProgressIndicator(
                    color = MaterialTheme.colorScheme.onPrimary,
                    strokeWidth = 2.dp,
                    modifier = Modifier.size(20.dp),
                )
            } else {
                Text(stringResource(I18nR.string.common_confirm))
            }
        }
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

private fun VerifyError.messageRes(): Int = when (this) {
    VerifyError.WrongCode -> I18nR.string.auth_setup2fa_wrong_code
    VerifyError.SessionExpired -> I18nR.string.auth_setup2fa_session_expired
    VerifyError.Generic -> I18nR.string.auth_setup2fa_verify_failed
}

@Preview(showBackground = true)
@Composable
private fun Setup2faLoadingPreview() {
    HokimiyatTheme {
        Setup2faScreen(
            state = Setup2faUiState(),
            onCodeChange = {},
            onVerify = {},
            onCancel = {},
            onRetryStart = {},
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun Setup2faReadyPreview() {
    HokimiyatTheme {
        Setup2faScreen(
            state = Setup2faUiState(
                status = Setup2faStatus.Ready(
                    qrUri = "otpauth://totp/Hokimiyat:user@hokimiyat.uz?secret=JBSWY3DPEHPK3PXP&issuer=Hokimiyat",
                    secret = "JBSW Y3DP EHPK 3PXP",
                ),
                code = "123",
                verifyError = VerifyError.WrongCode,
            ),
            onCodeChange = {},
            onVerify = {},
            onCancel = {},
            onRetryStart = {},
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun Setup2faFailedPreview() {
    HokimiyatTheme {
        Setup2faScreen(
            state = Setup2faUiState(status = Setup2faStatus.SetupFailed),
            onCodeChange = {},
            onVerify = {},
            onCancel = {},
            onRetryStart = {},
        )
    }
}
