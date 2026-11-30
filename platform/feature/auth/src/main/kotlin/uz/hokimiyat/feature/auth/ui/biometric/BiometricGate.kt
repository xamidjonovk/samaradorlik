package uz.hokimiyat.feature.auth.ui.biometric

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.launch
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Mirrors `mobile/src/providers/BiometricGate.tsx`. Wrap authenticated app
 * content; the gate locks on every background→foreground transition past
 * [BIOMETRIC_LOCK_THRESHOLD_MS] and shows a system biometric prompt before
 * letting [content] render again. After [BIOMETRIC_MAX_UNLOCK_FAILS] failed
 * unlocks the session is wiped and [onLockedOut] fires so the host can
 * navigate back to Login.
 */
@Composable
fun BiometricGate(
    onLockedOut: () -> Unit,
    viewModel: BiometricGateViewModel = hiltViewModel(),
    content: @Composable () -> Unit,
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val activity = remember(context) { context.findFragmentActivity() }
    val lifecycleOwner = LocalLifecycleOwner.current
    val coroutineScope = rememberCoroutineScope()

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_PAUSE -> viewModel.onBackgrounded(System.currentTimeMillis())
                Lifecycle.Event.ON_RESUME -> viewModel.onForegrounded(System.currentTimeMillis())
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    LaunchedEffect(viewModel) {
        viewModel.events.collect { event ->
            if (event is BiometricGateEvent.LoggedOut) onLockedOut()
        }
    }

    var authInProgress by remember { mutableStateOf(false) }

    val tryUnlock: () -> Unit = unlock@{
        if (authInProgress) return@unlock
        val target = activity ?: return@unlock
        authInProgress = true
        coroutineScope.launch {
            try {
                val title = context.getString(I18nR.string.auth_biometric_unlock_prompt)
                when (authenticateBiometric(target, title)) {
                    BiometricAuthResult.Success -> viewModel.onUnlockSuccess()
                    BiometricAuthResult.UserCancel,
                    BiometricAuthResult.Failed,
                    is BiometricAuthResult.Error -> viewModel.onUnlockFail()
                }
            } finally {
                authInProgress = false
            }
        }
    }

    // Auto-trigger when the lock first engages. We don't auto-retry after a
    // fail — the user must tap "Confirm" to invoke the prompt again, matching
    // mobile and avoiding a tight retry loop on hardware lockout errors.
    LaunchedEffect(state.locked, state.shouldGate) {
        if (state.locked && state.shouldGate) tryUnlock()
    }

    if (state.locked && state.shouldGate) {
        LockedScreen(
            fails = state.fails,
            maxFails = BIOMETRIC_MAX_UNLOCK_FAILS,
            onRetry = tryUnlock,
            biometricAvailable = activity != null,
        )
    } else {
        content()
    }
}

@Composable
private fun LockedScreen(
    fails: Int,
    maxFails: Int,
    onRetry: () -> Unit,
    biometricAvailable: Boolean,
) {
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = Modifier.fillMaxSize(),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(horizontal = 24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            Box(
                modifier = Modifier
                    .size(72.dp)
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.surfaceVariant),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Outlined.Lock,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(36.dp),
                )
            }
            Spacer(Modifier.height(16.dp))
            Text(
                text = stringResource(
                    if (biometricAvailable) I18nR.string.auth_biometric_locked_title
                    else I18nR.string.auth_biometric_unavailable_title,
                ),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                color = MaterialTheme.colorScheme.onBackground,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                text = stringResource(
                    if (biometricAvailable) I18nR.string.auth_biometric_locked_message
                    else I18nR.string.auth_biometric_unavailable_message,
                ),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )

            if (fails > 0) {
                Spacer(Modifier.height(12.dp))
                FailsCounter(fails = fails, maxFails = maxFails)
            }

            if (biometricAvailable) {
                Spacer(Modifier.height(20.dp))
                Button(
                    onClick = onRetry,
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 48.dp),
                ) {
                    Text(stringResource(I18nR.string.common_confirm))
                }
            }
        }
    }
}

@Composable
private fun FailsCounter(fails: Int, maxFails: Int) {
    val danger = HokimiyatColors.semantic.danger
    val remaining = (maxFails - fails).coerceAtLeast(0)

    val counterTemplate = stringResource(I18nR.string.auth_biometric_fails_counter)
    val remainingTemplate = stringResource(I18nR.string.auth_biometric_fails_remaining)

    val counter = counterTemplate
        .replace("{fails}", fails.toString())
        .replace("{max}", maxFails.toString())
    val tail = if (remaining > 0) remainingTemplate.replace("{remaining}", remaining.toString()) else ""

    Text(
        text = counter + tail,
        style = MaterialTheme.typography.bodySmall,
        color = danger,
        textAlign = TextAlign.Center,
    )
}
