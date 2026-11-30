package uz.hokimiyat.feature.initiative.ui.list

import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.ui.graphics.Color
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.feature.initiative.domain.InitiativeStatus

/**
 * Status colour + label helpers for initiative chips.
 * Colour mapping mirrors the frontend `StatusBadge.tsx` spec:
 *   draft    → gray (Slate)
 *   new      → blue (Indigo)
 *   approved → emerald (Success)
 *   rejected → red (Danger)
 */
data class ChipColors(val background: Color, val foreground: Color)

@Composable
@ReadOnlyComposable
fun initiativeStatusChipColors(status: InitiativeStatus): ChipColors {
    val sem = HokimiyatColors.semantic
    return when (status) {
        InitiativeStatus.Draft -> ChipColors(Palette.Slate100, Palette.Slate700)
        InitiativeStatus.New -> ChipColors(Palette.Indigo100, Palette.Indigo700)
        InitiativeStatus.Approved -> ChipColors(sem.successContainer, sem.success)
        InitiativeStatus.Rejected -> ChipColors(sem.dangerContainer, sem.danger)
    }
}

/** Human-readable status label in Uzbek. Kept inline (no i18n dependency) per spec convention. */
fun initiativeStatusLabel(status: InitiativeStatus): String = when (status) {
    InitiativeStatus.Draft -> "Qoralama"
    InitiativeStatus.New -> "Ko'rib chiqilmoqda"
    InitiativeStatus.Approved -> "Tasdiqlangan"
    InitiativeStatus.Rejected -> "Rad etilgan"
}
