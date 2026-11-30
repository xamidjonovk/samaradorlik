package uz.hokimiyat.platform.auth

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.i18n.R

/**
 * Native parity for `mobile/app/_layout.tsx` AuthGuard. Holds the splash until
 * [BootBridgeViewModel] resolves the cached session, then hands `(authenticated,
 * userRole, permissions)` to the navigation host so it can pick the start
 * destination and gate permission-scoped destinations (e.g. virtual office).
 */
@Composable
fun AuthGuard(
    viewModel: BootBridgeViewModel = hiltViewModel(),
    content: @Composable (authenticated: Boolean, userRole: String?, permissions: Set<String>) -> Unit,
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    when (val s = state) {
        is BootState.Loading -> BootSplash()
        is BootState.Ready -> content(s.authenticated, s.userRole, s.permissions)
    }
}

@Composable
private fun BootSplash() {
    HokimiyatTheme {
        Surface(
            color = Palette.Slate900,
            modifier = Modifier.fillMaxSize(),
        ) {
            Box(
                modifier = Modifier.fillMaxSize(),
                contentAlignment = Alignment.Center,
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(
                        text = stringResource(R.string.brand_name),
                        style = MaterialTheme.typography.titleLarge,
                        color = Color.White,
                    )
                    Text(
                        text = stringResource(R.string.brand_tagline),
                        style = MaterialTheme.typography.labelMedium,
                        color = Palette.Slate400,
                        modifier = Modifier.padding(top = 4.dp, bottom = 24.dp),
                    )
                    CircularProgressIndicator(
                        color = Palette.Slate400,
                        modifier = Modifier.size(32.dp),
                    )
                }
            }
        }
    }
}
