package uz.hokimiyat.platform

import android.content.Intent
import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.fragment.app.FragmentActivity
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.rememberNavController
import dagger.hilt.android.AndroidEntryPoint
import kotlinx.coroutines.flow.MutableStateFlow
import uz.hokimiyat.feature.auth.ui.biometric.BiometricGate
import uz.hokimiyat.platform.auth.AuthGuard
import uz.hokimiyat.platform.auth.BootBridgeViewModel
import uz.hokimiyat.platform.auth.BootState
import uz.hokimiyat.platform.navigation.HokimiyatNavHost
import uz.hokimiyat.platform.navigation.PushRoute
import uz.hokimiyat.platform.navigation.Route

// FragmentActivity (not ComponentActivity) so AndroidX BiometricPrompt can
// host its dialog fragment for the biometric gate (P3.4). LocaleManager's
// pre-API 33 recreate path still works because FragmentActivity is not
// AppCompat — see core:i18n LocaleManager kdoc.
@AndroidEntryPoint
class MainActivity : FragmentActivity() {

    private val bootViewModel: BootBridgeViewModel by viewModels()

    // Deep-link queue for FCM taps. Cold-start: seeded from the launch intent
    // in onCreate; background→foreground reopen: refreshed from onNewIntent.
    // Consumed once by HokimiyatNavHost when authentication has resolved —
    // unauthenticated taps are held until login completes so we don't drop
    // the route.
    private val pendingDeepLink = MutableStateFlow<Route?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        val splash = installSplashScreen()
        // Hold the native splash until the boot bridge resolves the cached
        // session — same gate as mobile/app/_layout.tsx, plus the 4s safety
        // timeout owned by BootBridgeViewModel.
        splash.setKeepOnScreenCondition { bootViewModel.state.value is BootState.Loading }
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        pendingDeepLink.value = PushRoute.fromIntent(intent)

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
                            pendingDeepLink = pendingDeepLink,
                        )
                    }
                } else {
                    HokimiyatNavHost(
                        startDestination = startDestination,
                        userRole = userRole,
                        navController = navController,
                        pendingDeepLink = pendingDeepLink,
                    )
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        PushRoute.fromIntent(intent)?.let { pendingDeepLink.value = it }
    }
}
