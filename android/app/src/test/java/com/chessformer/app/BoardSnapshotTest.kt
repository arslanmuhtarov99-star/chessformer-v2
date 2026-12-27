package com.chessformer.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import app.cash.paparazzi.DeviceConfig
import app.cash.paparazzi.Paparazzi
import com.chessformer.app.analysis.MoveBadge
import com.chessformer.app.engine.Tactics
import com.chessformer.app.game.Arrow
import com.chessformer.app.game.BOARD_THEMES
import com.chessformer.app.ui.ChessBoardView
import com.chessformer.app.ui.rememberPiecePainters
import com.chessformer.app.ui.theme.Bg
import com.chessformer.app.ui.theme.ChessFormerTheme
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Square
import org.junit.Rule
import org.junit.Test

/** JVM-rendered visual smoke shots for the vector pieces, highlights, arrows and badge. */
class BoardSnapshotTest {
    @get:Rule
    val paparazzi = Paparazzi(
        deviceConfig = DeviceConfig.PIXEL_5.copy(softButtons = false),
        theme = "android:Theme.Material.NoActionBar"
    )

    @Test
    fun boardMidgame() {
        val fen = "r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 7"
        val mv = com.github.bhlangonijr.chesslib.move.Move(Square.C4, Square.B5)
        paparazzi.snapshot {
            ChessFormerTheme {
                Box(
                    Modifier.size(400.dp).background(Bg).padding(16.dp)
                ) {
                    val painters = rememberPiecePainters()
                    Box(
                        Modifier.fillMaxSize().clip(RoundedCornerShape(10.dp)).background(Color(0xFF161513)).padding(6.dp)
                    ) {
                        ChessBoardView(
                            fen = fen, ply = 13, flipped = false, theme = BOARD_THEMES[0],
                            interactive = false,
                            selectedSquare = Square.D2,
                            legalTargets = setOf(Square.D3, Square.D4),
                            lastMove = mv,
                            lastBadge = MoveBadge("!", "Отличный", 0xFF5C8BB0),
                            arrows = listOf(Arrow(Square.F3, Square.G5, 0xFF81B64C, 0.8f), Arrow(Square.C1, Square.G5, 0xFF38BDF8, 0.4f)),
                            hangingSquares = setOf(Square.B2),
                            piecePainters = painters,
                            onTapSquare = {}, onDragDrop = { _, _ -> },
                            modifier = Modifier.fillMaxSize()
                        )
                    }
                }
            }
        }
    }
}
