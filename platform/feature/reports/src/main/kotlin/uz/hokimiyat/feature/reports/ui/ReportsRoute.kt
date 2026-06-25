package uz.hokimiyat.feature.reports.ui

import android.content.Context
import android.content.Intent
import android.widget.Toast
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.core.content.FileProvider
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.io.File
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateful Reports entry. Owns the [ReportsViewModel] and translates
 * [ExportEvent] emissions into an `ACTION_SEND` chooser via FileProvider.
 *
 * The screen itself stays stateless (and Hilt-free) so previews and tests
 * don't need a real Android runtime.
 */
@Composable
fun ReportsRoute(viewModel: ReportsViewModel = hiltViewModel()) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val savedTitle = stringResource(I18nR.string.reports_saved_title)

    LaunchedEffect(state.exportEvent) {
        val event = state.exportEvent ?: return@LaunchedEffect
        viewModel.consumeExportEvent()
        shareXlsx(context, File(event.filePath), savedTitle)
    }

    ReportsScreen(
        state = state,
        onPreset = viewModel::applyPreset,
        onDepartmentSelect = viewModel::setDepartmentId,
        onExport = viewModel::exportXlsx,
        onRetry = viewModel::retry,
    )
}

private fun shareXlsx(context: Context, file: File, chooserTitle: String) {
    val authority = "${context.packageName}.reportsfileprovider"
    val uri = try {
        FileProvider.getUriForFile(context, authority, file)
    } catch (e: IllegalArgumentException) {
        // Misconfigured FileProvider authorities/paths are easy to miss in
        // multi-module builds; surface it instead of silently swallowing.
        Toast.makeText(context, e.message ?: "Share failed", Toast.LENGTH_LONG).show()
        return
    }
    val send = Intent(Intent.ACTION_SEND).apply {
        type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        putExtra(Intent.EXTRA_STREAM, uri)
        putExtra(Intent.EXTRA_SUBJECT, file.name)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    val chooser = Intent.createChooser(send, chooserTitle).apply {
        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
    context.startActivity(chooser)
}
