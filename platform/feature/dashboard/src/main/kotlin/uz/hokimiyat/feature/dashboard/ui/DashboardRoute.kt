package uz.hokimiyat.feature.dashboard.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/**
 * Stateful entry for the Dashboard screen — owns the [DashboardViewModel]
 * and exposes only an `onTaskClick` callback to the nav graph. Keeps
 * [DashboardScreen] stateless so previews and tests don't need Hilt.
 */
@Composable
fun DashboardRoute(
    onTaskClick: (String) -> Unit,
    viewModel: DashboardViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    DashboardScreen(state = state, onTaskClick = onTaskClick)
}
