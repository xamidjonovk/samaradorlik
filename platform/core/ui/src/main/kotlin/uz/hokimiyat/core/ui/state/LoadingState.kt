package uz.hokimiyat.core.ui.state

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.tooling.preview.Preview
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme

/**
 * Full-screen loading state. Mirrors mobile/src/components/ScreenStatus.tsx
 * `LoadingState` — centered indicator on the slate-50 background.
 */
@Composable
fun LoadingState(
    modifier: Modifier = Modifier,
    backgroundColor: Color = MaterialTheme.colorScheme.background,
    tint: Color = MaterialTheme.colorScheme.primary,
) {
    Box(
        modifier = modifier
            .fillMaxSize()
            .background(backgroundColor),
        contentAlignment = Alignment.Center,
    ) {
        CircularProgressIndicator(color = tint)
    }
}

@Preview(showBackground = true)
@Composable
private fun LoadingStatePreview() {
    HokimiyatTheme { LoadingState() }
}
