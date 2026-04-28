package uz.hokimiyat.platform

import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.fragment.app.FragmentActivity
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.rememberNavController
import dagger.hilt.android.AndroidEntryPoint
import uz.hokimiyat.feature.auth.ui.biometric.BiometricGate
import uz.hokimiyat.platform.auth.AuthGuard
import uz.hokimiyat.platform.auth.BootBridgeViewModel
import uz.hokimiyat.platform.auth.BootState
import uz.hokimiyat.platform.navigation.HokimiyatNavHost
import uz.hokimiyat.platform.navigation.Route

// FragmentActivity (not ComponentActivity) so AndroidX BiometricPrompt can
// host its dialog fragment for the biometric gate (P3.4). LocaleManager's
// pre-API 33 recreate path still works because FragmentActivity is not
// AppCompat — see core:i18n LocaleManager kdoc.
@AndroidEntryPoint
class MainActivity : FragmentActivity() {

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
                val navController = rememberNavController()
                val startDestination = if (authenticated) Route.Home else Route.Login

                if (authenticated) {
                    BiometricGate(
                        onLockedOut = {
                            navController.navigate(Route.Login) {
                                popUpTo(navController.graph.findStartDestination().id) {
                                    inclusive = true
                                }
                                launchSingleTop = true
                            }
                        },
                    ) {
                        HokimiyatNavHost(
                            startDestination = startDestination,
                            userRole = userRole,
                            navController = navController,
                        )
                    }
                } else {
                    HokimiyatNavHost(
                        startDestination = startDestination,
                        userRole = userRole,
                        navController = navController,
                    )
                }
            }
        }
    }
}
