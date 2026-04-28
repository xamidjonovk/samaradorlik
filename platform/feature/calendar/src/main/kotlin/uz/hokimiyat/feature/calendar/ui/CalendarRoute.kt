package uz.hokimiyat.feature.calendar.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/**
 * Stateful entry point for [CalendarScreen]. Owns [CalendarViewModel] and
 * forwards day taps + task taps to the navigator. Wired into the NavHost in
 * `app:nav` (see HokimiyatNavHost).
 */
@Composable
fun CalendarRoute(
    onTaskClick: (taskId: String) -> Unit,
    viewModel: CalendarViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    CalendarScreen(
        state = state,
        onPrevMonth = viewModel::onPrevMonth,
        onNextMonth = viewModel::onNextMonth,
        onSelectDay = viewModel::onSelectDay,
        onDismissSheet = viewModel::onDismissSheet,
        onTaskClick = { id ->
            viewModel.onDismissSheet()
            onTaskClick(id)
        },
    )
}
