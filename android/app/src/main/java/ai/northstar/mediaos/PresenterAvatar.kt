package ai.northstar.mediaos

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.dp

/** Lightweight animated presenter artwork; no network or image service required. */
@Composable
fun PresenterAvatar(
    isSpeaking: Boolean,
    isLive: Boolean,
    modifier: Modifier = Modifier,
) {
    val transition = rememberInfiniteTransition(label = "northstar-presenter")
    val pulse by transition.animateFloat(
        initialValue = 0.18f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(420), RepeatMode.Reverse),
        label = "mouth-pulse",
    )
    Box(modifier = modifier.size(176.dp), contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(164.dp)) {
            val c = Offset(size.width / 2f, size.height / 2f)
            val radius = size.minDimension * 0.43f
            drawCircle(
                color = if (isLive) Color(0xFF168B70) else Color(0xFF64748B),
                radius = radius + 8f,
                center = c,
                style = Stroke(width = 5f),
            )
            drawCircle(color = Color(0xFFE7B995), radius = radius, center = c)
            val eyeY = c.y - radius * 0.16f
            drawCircle(Color(0xFF202938), radius * 0.055f, Offset(c.x - radius * 0.32f, eyeY))
            drawCircle(Color(0xFF202938), radius * 0.055f, Offset(c.x + radius * 0.32f, eyeY))
            val mouthWidth = radius * 0.34f
            val mouthHeight = if (isSpeaking) radius * (0.07f + 0.20f * pulse) else radius * 0.07f
            drawOval(
                color = Color(0xFF743E43),
                topLeft = Offset(c.x - mouthWidth / 2f, c.y + radius * 0.34f - mouthHeight / 2f),
                size = Size(mouthWidth, mouthHeight.coerceAtLeast(3f)),
            )
        }
    }
}
