package uz.hokimiyat.core.ui.state

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme

/**
 * Full-screen error display. Port of mobile/src/components/ScreenStatus.tsx
 * `ErrorState`. Strings stay in caller scope so each screen can override
 * via i18n keys (placeholder fallbacks supplied here).
 */
@Composable
fun ErrorState(
    modifier: Modifier = Modifier,
    title: String = "Xatolik yuz berdi", // common.loadError
    message: String? = null,
    detail: String? = null,
    onRetry: (() -> Unit)? = null,
    retryLabel: String = "Qayta urinish", // common.retry
    onBack: (() -> Unit)? = null,
    backLabel: String = "Orqaga", // common.goBack
    contentPadding: PaddingValues = PaddingValues(horizontal = 24.dp),
) {
    val danger = HokimiyatColors.semantic.danger
    val dangerContainer = HokimiyatColors.semantic.dangerContainer

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .padding(contentPadding),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier
                .size(64.dp)
                .clip(CircleShape)
                .background(dangerContainer),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = Icons.Outlined.WarningAmber,
                contentDescription = null,
                tint = danger,
                modifier = Modifier.size(28.dp),
            )
        }

        Text(
            text = title,
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onBackground,
            textAlign = TextAlign.Center,
            modifier = Modifier.padding(top = 12.dp),
        )

        if (!message.isNullOrBlank()) {
            Text(
                text = message,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
                modifier = Modifier.padding(top = 6.dp),
            )
        }

        if (!detail.isNullOrBlank()) {
            Text(
                text = detail,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.outline,
                textAlign = TextAlign.Center,
                maxLines = 3,
                modifier = Modifier.padding(top = 4.dp),
            )
        }

        if (onBack != null || onRetry != null) {
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.padding(top = 20.dp),
            ) {
                if (onBack != null) {
                    OutlinedButton(
                        onClick = onBack,
                        colors = ButtonDefaults.outlinedButtonColors(
                            contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                        ),
                    ) {
                        Text(backLabel)
                    }
                }
                if (onRetry != null) {
                    Button(onClick = onRetry) {
                        Text(retryLabel)
                    }
                }
            }
        }
    }
}

@Preview(showBackground = true)
@Composable
private fun ErrorStatePreview() {
    HokimiyatTheme {
        ErrorState(
            message = "Server javob bermadi",
            detail = "java.net.SocketTimeoutException: timeout after 30000ms",
            onRetry = {},
            onBack = {},
        )
    }
}
