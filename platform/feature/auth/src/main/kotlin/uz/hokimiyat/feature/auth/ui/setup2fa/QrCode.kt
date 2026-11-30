package uz.hokimiyat.feature.auth.ui.setup2fa

import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Dp
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter

private const val BLACK = 0xFF000000.toInt()
private const val WHITE = 0xFFFFFFFF.toInt()

/**
 * Encodes [content] to a QR code at [sizeDp] square. Renders the matrix into
 * a software ARGB Bitmap once per `(content, sizeDp)` pair via [remember]
 * so recompositions don't re-encode. Mirrors the role of `react-native-
 * qrcode-svg` in `mobile/app/setup-2fa.tsx`.
 */
@Composable
fun QrCodeImage(
    content: String,
    sizeDp: Dp,
    modifier: Modifier = Modifier,
) {
    val sizePx = with(LocalDensity.current) { sizeDp.roundToPx() }
    val bitmap: ImageBitmap = remember(content, sizePx) { encodeQr(content, sizePx) }
    Image(
        bitmap = bitmap,
        contentDescription = null,
        modifier = modifier,
        contentScale = ContentScale.Fit,
    )
}

private fun encodeQr(content: String, size: Int): ImageBitmap {
    val writer = QRCodeWriter()
    val matrix = writer.encode(content, BarcodeFormat.QR_CODE, size, size)
    val pixels = IntArray(size * size)
    for (y in 0 until size) {
        val row = y * size
        for (x in 0 until size) {
            pixels[row + x] = if (matrix[x, y]) BLACK else WHITE
        }
    }
    val bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
    bmp.setPixels(pixels, 0, size, 0, 0, size, size)
    return bmp.asImageBitmap()
}
