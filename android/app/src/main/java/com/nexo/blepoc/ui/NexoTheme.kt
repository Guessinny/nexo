package com.nexo.blepoc.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val NexoNavy = Color(0xFF0B132B)
val NexoNavyCard = Color(0xFF121C3A)
val NexoNavySoft = Color(0xFF1A274D)
val NexoTeal = Color(0xFF00C2A8)
val NexoAmber = Color(0xFFF59E0B)
val NexoCold = Color(0xFF38BDF8)
val NexoCoral = Color(0xFFF43F5E)
val NexoText = Color(0xFFF1F5F9)
val NexoMuted = Color(0xFF94A3B8)

private val NexoColorScheme = darkColorScheme(
    primary = NexoTeal,
    onPrimary = NexoNavy,
    background = NexoNavy,
    onBackground = NexoText,
    surface = NexoNavyCard,
    onSurface = NexoText,
    surfaceVariant = NexoNavySoft,
    onSurfaceVariant = NexoMuted,
)

@Composable
fun NexoTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = NexoColorScheme,
        content = content,
    )
}
