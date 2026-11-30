package uz.hokimiyat.platform

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.core.content.ContextCompat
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

    @Volatile private var permissionAsked = false

    // Set when we route the user to system settings; cleared on the next
    // configuration change / process restart so the next cold-start can
    // re-prompt. Prevents an open-settings → onResume → open-settings loop
    // when the user comes back without changing the toggle.
    @Volatile private var settingsRedirectFired = false

    private val notificationPermissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) return@registerForActivityResult
            // System swallows future requestPermission() calls once the user
            // has denied twice (or picked "Don't allow" + "Don't ask again").
            // shouldShowRequestPermissionRationale becomes false in that
            // terminal state, so route the user to the system settings page
            // for the only path left to enable notifications.
            val canAskAgain = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS)
            } else true
            if (!canAskAgain) openAppNotificationSettings()
        }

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
            AuthGuard(viewModel = bootViewModel) { authenticated, userRole, permissions ->
                val navController = rememberNavController()
                val startDestination = if (authenticated) Route.Tasks else Route.Login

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
                            permissions = permissions,
                            navController = navController,
                            pendingDeepLink = pendingDeepLink,
                        )
                    }
                } else {
                    HokimiyatNavHost(
                        startDestination = startDestination,
                        userRole = userRole,
                        permissions = permissions,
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

    // onResume (not onCreate) so we re-prompt every time the user comes back
    // from the system settings page or background — cheapest way to enforce
    // "ask until granted" without a custom dialog.
    override fun onResume() {
        super.onResume()
        ensureNotificationsPermission()
    }

    // Without POST_NOTIFICATIONS Android 13+ silently drops every tray post,
    // so FCM `onMessageReceived` runs but the user sees nothing. Re-asks on
    // every resume; once the system stops showing the prompt (permanent deny)
    // the launcher callback redirects to app notification settings.
    private fun ensureNotificationsPermission() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
        val granted = ContextCompat.checkSelfPermission(
            this,
            Manifest.permission.POST_NOTIFICATIONS,
        ) == PackageManager.PERMISSION_GRANTED
        if (granted) {
            permissionAsked = false
            settingsRedirectFired = false
            return
        }
        // shouldShow… is false in two states: never-asked AND permanently-denied.
        // Track an in-process "asked" flag to disambiguate: first launch we
        // call launch() (system shows the dialog); on subsequent resumes after
        // a denial that left us permanently denied, route to settings instead.
        val canAskInline = !permissionAsked ||
            shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS)
        if (canAskInline) {
            permissionAsked = true
            notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else if (!settingsRedirectFired) {
            settingsRedirectFired = true
            openAppNotificationSettings()
        }
    }

    private fun openAppNotificationSettings() {
        settingsRedirectFired = true
        val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
        } else {
            Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
                .setData(Uri.fromParts("package", packageName, null))
        }
        runCatching { startActivity(intent) }
    }
}
