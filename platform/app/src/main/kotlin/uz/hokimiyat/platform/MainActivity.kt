package uz.hokimiyat.platform

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import dagger.hilt.android.AndroidEntryPoint
import uz.hokimiyat.platform.auth.AuthGuard
import uz.hokimiyat.platform.auth.BootBridgeViewModel
import uz.hokimiyat.platform.auth.BootState
import uz.hokimiyat.platform.navigation.HokimiyatNavHost
import uz.hokimiyat.platform.navigation.Route

@AndroidEntryPoint
class MainActivity : ComponentActivity() {

    private val bootViewModel: BootBridgeViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        val splash = installSplashScreen()
        // Hold the native splash until the boot bridge resolves the cached
        // session — same gate as mobile/app/_layout.tsx, plus the 4s safety
        // timeout owned by BootBridgeViewModel.
        splash.setKeepOnScreenCondition { bootViewModel.state.value is BootState.Loading }
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            AuthGuard(viewModel = bootViewModel) { authenticated, userRole ->
                HokimiyatNavHost(
                    startDestination = if (authenticated) Route.Home else Route.Login,
                    userRole = userRole,
                )
            }
        }
    }
}
