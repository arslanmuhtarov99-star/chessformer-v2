package com.chessformer.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

val Bg = Color(0xFF1B1A17)
val BgDeep = Color(0xFF151412)
val Card = Color(0xFF24221F)
val CardInner = Color(0xFF1E1D1A)
val Plate = Color(0xFF292724)
val PlateActive = Color(0xFF2D2C26)
val BorderColor = Color(0xFF35322D)
val BorderSoft = Color(0xFF2C2925)
val Accent = Color(0xFF81B64C)
val AccentBright = Color(0xFF93CA5C)
val AccentDark = Color(0xFF5C8831)
val TextPrimary = Color(0xFFECEAE4)
val TextMuted = Color(0xFF9C9891)
val TextDim = Color(0xFF77736C)
val Danger = Color(0xFFCA3431)
val Warn = Color(0xFFD4891A)
val InfoBlue = Color(0xFF38BDF8)
val EvalDark = Color(0xFF3E3B37)
val EvalLight = Color(0xFFF0EEE8)

private val ChessColors = darkColorScheme(
    primary = Accent,
    onPrimary = Color.White,
    primaryContainer = AccentDark,
    onPrimaryContainer = Color.White,
    secondary = AccentBright,
    onSecondary = Color(0xFF16200D),
    background = Bg,
    onBackground = TextPrimary,
    surface = Card,
    onSurface = TextPrimary,
    surfaceVariant = Plate,
    onSurfaceVariant = TextMuted,
    outline = BorderColor,
    outlineVariant = BorderSoft,
    error = Danger,
    onError = Color.White
)

private val ChessTypography = Typography(
    headlineSmall = TextStyle(
        fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.Bold,
        fontSize = 22.sp, lineHeight = 26.sp, color = TextPrimary
    ),
    titleLarge = TextStyle(
        fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.Bold,
        fontSize = 18.sp, lineHeight = 22.sp, color = TextPrimary, letterSpacing = 0.1.sp
    ),
    titleMedium = TextStyle(
        fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.SemiBold,
        fontSize = 15.sp, lineHeight = 20.sp, color = TextPrimary
    ),
    titleSmall = TextStyle(
        fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.Bold,
        fontSize = 13.sp, lineHeight = 18.sp, color = TextPrimary
    ),
    bodyMedium = TextStyle(
        fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.Normal,
        fontSize = 13.sp, lineHeight = 19.sp, color = TextPrimary
    ),
    bodySmall = TextStyle(
        fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.Normal,
        fontSize = 12.sp, lineHeight = 17.sp, color = TextMuted
    ),
    labelMedium = TextStyle(
        fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.SemiBold,
        fontSize = 12.sp, lineHeight = 16.sp, color = TextPrimary, letterSpacing = 0.2.sp
    ),
    labelSmall = TextStyle(
        fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.Bold,
        fontSize = 10.sp, lineHeight = 14.sp, color = TextMuted, letterSpacing = 0.5.sp
    )
)

private val ChessShapes = Shapes(
    extraSmall = RoundedCornerShape(6.dp),
    small = RoundedCornerShape(8.dp),
    medium = RoundedCornerShape(12.dp),
    large = RoundedCornerShape(16.dp),
    extraLarge = RoundedCornerShape(24.dp)
)

@Composable
fun ChessFormerTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = ChessColors,
        typography = ChessTypography,
        shapes = ChessShapes,
        content = content
    )
}
