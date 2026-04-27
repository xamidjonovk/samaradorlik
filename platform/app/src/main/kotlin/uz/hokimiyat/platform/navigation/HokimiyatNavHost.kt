package uz.hokimiyat.platform.navigation

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme

/**
 * Root nav host. Real graph (auth → home → tasks/kanban/dashboard/...) lands in
 * projects-yjc.3 once the navigation shell + floating tab bar are wired.
 */
@Composable
fun HokimiyatNavHost() {
    val nav = rememberNavController()
    HokimiyatTheme {
        Surface(modifier = Modifier.fillMaxSize()) {
            NavHost(navController = nav, startDestination = "boot") {
                composable("boot") { BootPlaceholder() }
            }
        }
    }
}

@Composable
private fun BootPlaceholder() {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Text(text = "Hokimiyat — boot", style = MaterialTheme.typography.titleLarge)
    }
}
