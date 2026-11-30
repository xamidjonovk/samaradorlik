package uz.hokimiyat.platform.navigation

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch
import uz.hokimiyat.core.designsystem.theme.biasedWeight

/**
 * Telegram account linking screen (samaradorlik-47k.5 / TG-5).
 *
 * Parity with the web panel, minus the QR code: on mobile the deeplink is
 * handed straight to the Telegram app via an ACTION_VIEW intent, so there is
 * nothing to scan.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LinkTelegramScreen(
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    onLinked: (() -> Unit)? = null,
    viewModel: LinkTelegramViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    LaunchedEffect(state.error) {
        state.error?.let { snackbarHostState.showSnackbar(it) }
    }

    LaunchedEffect(state.linked) {
        if (state.linked) onLinked?.invoke()
    }

    Scaffold(
        modifier = modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        snackbarHost = { SnackbarHost(snackbarHostState) },
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        "Telegramni bog'lash",
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            Icons.AutoMirrored.Outlined.ArrowBack,
                            contentDescription = "Orqaga",
                        )
                    }
                },
                windowInsets = WindowInsets(0),
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            when {
                state.loading -> CircularProgressIndicator()

                state.linked -> {
                    Text(
                        "✅ Telegram hisobingiz bog'langan",
                        style = MaterialTheme.typography.titleMedium,
                    )
                    state.linkedPhone?.let {
                        Text("Raqam: $it", style = MaterialTheme.typography.bodyMedium)
                    }
                    OutlinedButton(onClick = viewModel::relink) {
                        Text("Qayta bog'lash")
                    }
                }

                state.deeplink == null -> {
                    Text(
                        "Vazifalar bo'yicha bildirishnomalarni Telegram orqali olish " +
                            "uchun hisobingizni bog'lang.",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    OutlinedTextField(
                        value = formatUzPhone(state.phoneDigits),
                        onValueChange = viewModel::onPhoneChange,
                        label = { Text("Telefon raqamingiz") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Text(
                        "Telegramda ulashadigan raqamingiz bilan bir xil bo'lishi kerak.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Button(
                        onClick = viewModel::submit,
                        enabled = state.phoneComplete && !state.submitting,
                    ) {
                        Text(if (state.submitting) "Yuborilmoqda..." else "Davom etish")
                    }
                }

                else -> {
                    Text(
                        "Telegramni oching va «📱 Raqamni ulashish» tugmasini bosing.",
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    Button(onClick = {
                        openTelegram(context, state.deeplink!!)?.let { msg ->
                            scope.launch { snackbarHostState.showSnackbar(msg) }
                        }
                    }) {
                        Text("Telegramda ochish")
                    }
                    if (state.status == "pending") {
                        Text(
                            "Tasdiqlash kutilmoqda...",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    TextButton(onClick = viewModel::reset) {
                        Text("Raqamni o'zgartirish")
                    }
                }
            }

            if (state.status == "expired") {
                Text(
                    "Havola muddati tugagan. Yangi havola oling.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.error,
                )
            }
        }
    }
}

/**
 * Hands the t.me deeplink to Telegram. Without the app installed the intent
 * still resolves in a browser, which redirects to the same chat — so only a
 * total absence of any handler (no Telegram, no browser) reaches the catch.
 *
 * @return null on success, or the message to show the user.
 */
private fun openTelegram(context: android.content.Context, deeplink: String): String? {
    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(deeplink)).apply {
        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
    return try {
        context.startActivity(intent)
        null
    } catch (e: ActivityNotFoundException) {
        "Telegram ilovasi topilmadi. Uni o'rnating yoki havolani brauzerda oching."
    }
}
