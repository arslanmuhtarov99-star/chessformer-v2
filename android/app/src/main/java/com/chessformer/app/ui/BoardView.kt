package com.chessformer.app.ui

import android.graphics.Paint
import android.graphics.Typeface
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.ui.res.painterResource
import com.chessformer.app.R
import com.chessformer.app.analysis.MoveBadge
import com.chessformer.app.engine.Tactics
import com.chessformer.app.game.Arrow
import com.chessformer.app.game.BoardTheme
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

private data class RookAnim(val from: Square, val to: Square, val piece: Piece)

@Composable
fun rememberPiecePainters(): Map<Piece, Painter> {
    val wp = painterResource(R.drawable.piece_wp)
    val wn = painterResource(R.drawable.piece_wn)
    val wb = painterResource(R.drawable.piece_wb)
    val wr = painterResource(R.drawable.piece_wr)
    val wq = painterResource(R.drawable.piece_wq)
    val wk = painterResource(R.drawable.piece_wk)
    val bp = painterResource(R.drawable.piece_bp)
    val bn = painterResource(R.drawable.piece_bn)
    val bb = painterResource(R.drawable.piece_bb)
    val br = painterResource(R.drawable.piece_br)
    val bq = painterResource(R.drawable.piece_bq)
    val bk = painterResource(R.drawable.piece_bk)
    return remember(wp, wn, wb, wr, wq, wk, bp, bn, bb, br, bq, bk) {
        mapOf(
            Piece.WHITE_PAWN to wp, Piece.WHITE_KNIGHT to wn, Piece.WHITE_BISHOP to wb,
            Piece.WHITE_ROOK to wr, Piece.WHITE_QUEEN to wq, Piece.WHITE_KING to wk,
            Piece.BLACK_PAWN to bp, Piece.BLACK_KNIGHT to bn, Piece.BLACK_BISHOP to bb,
            Piece.BLACK_ROOK to br, Piece.BLACK_QUEEN to bq, Piece.BLACK_KING to bk
        )
    }
}

@Composable
fun ChessBoardView(
    fen: String,
    ply: Int,
    flipped: Boolean,
    theme: BoardTheme,
    interactive: Boolean,
    selectedSquare: Square?,
    legalTargets: Set<Square>,
    lastMove: Move?,
    lastBadge: MoveBadge?,
    arrows: List<Arrow>,
    hangingSquares: Set<Square>,
    piecePainters: Map<Piece, Painter>,
    onTapSquare: (Square) -> Unit,
    onDragDrop: (Square, Square) -> Unit,
    modifier: Modifier = Modifier
) {
    val board = remember(fen) { Board().apply { loadFromFen(fen) } }

    // ---------------------------------------------------------------------
    // Move animation (detects a forward ply step and animates the last move)
    // ---------------------------------------------------------------------
    var previousBoard by remember { mutableStateOf(board) }
    var previousPly by remember { mutableStateOf(ply) }
    val animProgress = remember { Animatable(1f) }
    var animFrom by remember { mutableStateOf<Square?>(null) }
    var animTo by remember { mutableStateOf<Square?>(null) }
    var animPiece by remember { mutableStateOf(Piece.NONE) }
    var animRook by remember { mutableStateOf<RookAnim?>(null) }
    var animCaptured by remember { mutableStateOf(Piece.NONE) }
    var animCapturedSq by remember { mutableStateOf<Square?>(null) }

    LaunchedEffect(fen, ply) {
        val old = previousBoard
        val oldPly = previousPly
        previousBoard = board
        previousPly = ply
        val mv = lastMove
        if (old.fen == board.fen || mv == null || ply != oldPly + 1) {
            if (ply <= oldPly) animProgress.snapTo(1f)
            return@LaunchedEffect
        }
        val mover = old.getPiece(mv.from)
        if (mover == Piece.NONE) return@LaunchedEffect
        val landed = board.getPiece(mv.to)
        if (landed == Piece.NONE || landed.pieceSide != mover.pieceSide) return@LaunchedEffect

        animFrom = mv.from
        animTo = mv.to
        animPiece = mover

        // Captured piece (including en passant).
        val onTarget = old.getPiece(mv.to)
        if (onTarget != Piece.NONE && onTarget.pieceSide != mover.pieceSide) {
            animCaptured = onTarget
            animCapturedSq = mv.to
        } else if (mover.pieceType == PieceType.PAWN && mv.to == old.enPassantTarget) {
            val capRank = Tactics.sqRank(mv.to) + if (mover.pieceSide == com.github.bhlangonijr.chesslib.Side.WHITE) -1 else 1
            val capSq = Tactics.square(capRank, Tactics.sqFile(mv.to))
            val cap = old.getPiece(capSq)
            if (cap != Piece.NONE) {
                animCaptured = cap
                animCapturedSq = capSq
            }
        } else {
            animCaptured = Piece.NONE
            animCapturedSq = null
        }

        // Castling rook.
        animRook = if (mover.pieceType == PieceType.KING && abs(Tactics.sqFile(mv.to) - Tactics.sqFile(mv.from)) == 2) {
            val rank = Tactics.sqRank(mv.from)
            val rookFrom = Tactics.square(rank, if (Tactics.sqFile(mv.to) == 6) 7 else 0)
            val rookTo = Tactics.square(rank, if (Tactics.sqFile(mv.to) == 6) 5 else 3)
            val rp = old.getPiece(rookFrom)
            if (rp != Piece.NONE) RookAnim(rookFrom, rookTo, rp) else null
        } else null

        animProgress.snapTo(0f)
        animProgress.animateTo(1f, tween(durationMillis = 190, easing = CubicBezierEasing(0.2f, 0f, 0.2f, 1f)))
        animFrom = null
        animTo = null
        animPiece = Piece.NONE
        animRook = null
        animCaptured = Piece.NONE
        animCapturedSq = null
    }

    // ---------------------------------------------------------------------
    // Drag state
    // ---------------------------------------------------------------------
    var dragging by remember { mutableStateOf(false) }
    var dragFrom by remember { mutableStateOf<Square?>(null) }
    var dragPiece by remember { mutableStateOf(Piece.NONE) }
    var dragPos by remember { mutableStateOf(Offset.Zero) }

    val currentBoard by rememberUpdatedState(board)
    val currentFlipped by rememberUpdatedState(flipped)
    val currentInteractive by rememberUpdatedState(interactive)
    val currentOnTap by rememberUpdatedState(onTapSquare)
    val currentOnDrop by rememberUpdatedState(onDragDrop)

    val pulse by rememberInfiniteTransition(label = "check-pulse").animateFloat(
        initialValue = 0.78f, targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(900), RepeatMode.Reverse), label = "check-pulse-value"
    )

    // Native paints for text drawn directly on the board.
    val coordPaint = remember {
        Paint(Paint.ANTI_ALIAS_FLAG).apply {
            typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
            textAlign = Paint.Align.LEFT
        }
    }
    val badgePaint = remember {
        Paint(Paint.ANTI_ALIAS_FLAG).apply {
            typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
            textAlign = Paint.Align.CENTER
            color = android.graphics.Color.WHITE
        }
    }

    Canvas(
        modifier = modifier.pointerInput(Unit) {
            awaitEachGesture {
                val down = awaitFirstDown(requireUnconsumed = false)
                if (!currentInteractive) return@awaitEachGesture
                val sizeF = Size(size.width.toFloat(), size.height.toFloat())
                val downSq = squareAt(down.position, sizeF, currentFlipped) ?: return@awaitEachGesture
                currentOnTap(downSq)
                val piece = currentBoard.getPiece(downSq)
                val ownPiece = piece != Piece.NONE && piece.pieceSide == currentBoard.sideToMove
                if (!ownPiece) return@awaitEachGesture

                var moved = false
                dragging = false
                dragFrom = downSq
                dragPiece = piece
                dragPos = down.position
                try {
                    while (true) {
                        val event = awaitPointerEvent()
                        val change = event.changes.firstOrNull { it.id == down.id } ?: break
                        if (!change.pressed) {
                            if (moved) {
                                val to = squareAt(change.position, sizeF, currentFlipped)
                                if (to != null && to != downSq) currentOnDrop(downSq, to)
                            }
                            break
                        }
                        if (change.positionChanged()) {
                            if (!moved && (change.position - down.position).getDistance() > viewConfiguration.touchSlop) {
                                moved = true
                                dragging = true
                            }
                            if (moved) {
                                dragPos = change.position
                                change.consume()
                            }
                        }
                    }
                } finally {
                    dragging = false
                    dragFrom = null
                    dragPiece = Piece.NONE
                }
            }
        }
    ) {
        val side = min(size.width, size.height)
        if (side <= 0f) return@Canvas
        val cell = side / 8f
        val origin = Offset((size.width - side) / 2f, (size.height - side) / 2f)
        val lightColor = Color(theme.light)
        val darkColor = Color(theme.dark)
        val lightCoord = Color(theme.coordOnLight)
        val darkCoord = Color(theme.coordOnDark)

        fun squareTopLeft(sq: Square): Offset {
            val f = Tactics.sqFile(sq)
            val r = Tactics.sqRank(sq)
            val col = if (flipped) 7 - f else f
            val row = if (flipped) r else 7 - r
            return Offset(origin.x + col * cell, origin.y + row * cell)
        }

        fun drawPiece(piece: Piece, x: Float, y: Float, sz: Float, alpha: Float = 1f) {
            val painter = piecePainters[piece] ?: return
            translate(left = x, top = y) {
                with(painter) {
                    draw(size = Size(sz, sz), alpha = alpha)
                }
            }
        }

        // 1. Squares
        for (drawRow in 0 until 8) {
            for (drawCol in 0 until 8) {
                val rank = if (flipped) drawRow else 7 - drawRow
                val file = if (flipped) 7 - drawCol else drawCol
                val isLight = ((rank + file) and 1) == 1
                val x = origin.x + drawCol * cell
                val y = origin.y + drawRow * cell
                drawRect(color = if (isLight) lightColor else darkColor, topLeft = Offset(x, y), size = Size(cell + 0.6f, cell + 0.6f))
            }
        }

        // 2. Last move highlight (colour follows the move-quality badge on desktop).
        lastMove?.let { lm ->
            val hl = when (lastBadge?.code) {
                "!!" -> Color(0x9B1BACA6)
                "??" -> Color(0x82CA3431)
                "BOOK" -> Color(0x7DBA966C)
                else -> Color(0x91F5F682)
            }
            for (sq in listOf(lm.from, lm.to)) {
                val p = squareTopLeft(sq)
                drawRect(hl, p, Size(cell, cell))
            }
        }

        // 3. Selected square
        selectedSquare?.let { sq ->
            val p = squareTopLeft(sq)
            drawRect(Color(0xB9F5F682), p, Size(cell, cell))
        }

        // 4. Check pulse around the king
        if (board.isKingAttacked) {
            val ksq = board.getKingSquare(board.sideToMove)
            if (ksq != Square.NONE) {
                val p = squareTopLeft(ksq)
                val center = Offset(p.x + cell / 2f, p.y + cell / 2f)
                val radius = cell * 0.64f * pulse
                val brush = Brush.radialGradient(
                    colors = listOf(
                        Color(240, 45, 45).copy(alpha = 0.94f * pulse),
                        Color(220, 35, 35).copy(alpha = 0.52f * pulse),
                        Color.Transparent
                    ),
                    center = center, radius = radius
                )
                drawRect(brush = brush, topLeft = p, size = Size(cell, cell))
            }
        }

        // 5. Coordinates
        coordPaint.textSize = max(8f, cell * 0.185f)
        for (i in 0 until 8) {
            val rankIdx = if (flipped) i else 7 - i
            val fileLeft = if (flipped) 7 else 0
            val isLightCoord = ((fileLeft + rankIdx) and 1) == 1
            coordPaint.color = (if (isLightCoord) lightCoord else darkCoord).toArgb()
            coordPaint.textAlign = Paint.Align.LEFT
            drawContext.canvas.nativeCanvas.drawText(
                (rankIdx + 1).toString(),
                origin.x + cell * 0.035f, origin.y + i * cell + cell * 0.215f, coordPaint
            )

            val fileIdx = if (flipped) 7 - i else i
            val rankBot = if (flipped) 7 else 0
            val isLightFile = ((fileIdx + rankBot) and 1) == 1
            coordPaint.color = (if (isLightFile) lightCoord else darkCoord).toArgb()
            coordPaint.textAlign = Paint.Align.RIGHT
            drawContext.canvas.nativeCanvas.drawText(
                ('a' + fileIdx).toString(),
                origin.x + (i + 1) * cell - cell * 0.045f, origin.y + 8 * cell - cell * 0.045f, coordPaint
            )
        }

        // 6. Pieces
        val pad = cell * 0.055f
        val pieceSize = cell - 2 * pad
        val animating = animFrom != null && animProgress.value < 1f
        val skipDest = if (animating) animTo else null
        val skipRook = if (animating) animRook?.to else null
        for (i in 0 until 64) {
            val sq = Square.squareAt(i)
            val piece = board.getPiece(sq)
            if (piece == Piece.NONE) continue
            if (sq == skipDest || sq == skipRook) continue
            if (dragging && sq == dragFrom) continue
            val p = squareTopLeft(sq)
            drawPiece(piece, p.x + pad, p.y + pad, pieceSize)
        }

        // 7. Legal move markers
        if (selectedSquare != null) {
            for (tsq in legalTargets) {
                val p = squareTopLeft(tsq)
                val center = Offset(p.x + cell / 2f, p.y + cell / 2f)
                val occupied = board.getPiece(tsq) != Piece.NONE ||
                    (board.getPiece(selectedSquare)?.pieceType == PieceType.PAWN && tsq == board.enPassantTarget)
                if (occupied) {
                    drawCircle(Color(0x38000000), radius = cell * 0.42f, center = center, style = Stroke(width = cell * 0.095f))
                } else {
                    drawCircle(Color(0x34000000), radius = cell * 0.155f, center = center)
                }
            }
        }

        // 8. Hanging-piece radar
        for (hsq in hangingSquares) {
            val p = squareTopLeft(hsq)
            val inset = cell * 0.045f
            drawRoundRect(
                color = Color(0xE1EF4444),
                topLeft = Offset(p.x + inset, p.y + inset),
                size = Size(cell - 2 * inset, cell - 2 * inset),
                cornerRadius = CornerRadius(cell * 0.09f, cell * 0.09f),
                style = Stroke(width = max(2f, cell * 0.045f))
            )
        }

        // 9. Drag hover frame
        if (dragging) {
            val sq = squareAtScreenPos(dragPos, side, origin, cell, flipped)
            if (sq != null) {
                val p = squareTopLeft(sq)
                val inset = cell * 0.03f
                drawRect(
                    color = Color(255, 255, 255, 195),
                    topLeft = Offset(p.x + inset, p.y + inset),
                    size = Size(cell - 2 * inset, cell - 2 * inset),
                    style = Stroke(width = max(2.5f, cell * 0.055f))
                )
            }
        }

        // 10. Arrows (hint, AI candidates, blunder explanation)
        for (arrow in arrows) {
            drawBoardArrow(arrow, ::squareTopLeft, cell)
        }

        // 11. Animated move
        if (animating) {
            val fromSq = animFrom
            val toSq = animTo
            if (fromSq != null && toSq != null) {
                val p = animProgress.value
                val ease = 1f - (1f - p) * (1f - p) * (1f - p)

                // Captured piece fades out with an expanding ring.
                val capSq = animCapturedSq
                if (capSq != null && animCaptured != Piece.NONE) {
                    val cp = squareTopLeft(capSq)
                    val fade = max(0f, 1f - max(0f, (p - 0.65f) / 0.35f))
                    drawPiece(animCaptured, cp.x + pad, cp.y + pad, pieceSize, alpha = fade)
                    val ringAlpha = (160 * (1f - p)).toInt().coerceIn(0, 255)
                    if (ringAlpha > 0) {
                        val center = Offset(cp.x + cell / 2f, cp.y + cell / 2f)
                        drawCircle(
                            color = Color(245, 158, 11, ringAlpha),
                            radius = cell * (0.18f + 0.34f * p), center = center,
                            style = Stroke(width = max(2f, cell * 0.05f))
                        )
                    }
                }

                // Castling rook.
                animRook?.let { rook ->
                    val a = squareTopLeft(rook.from)
                    val b = squareTopLeft(rook.to)
                    val rx = a.x + (b.x - a.x) * ease + pad
                    val ry = a.y + (b.y - a.y) * ease + pad
                    drawPiece(rook.piece, rx, ry, pieceSize)
                }

                // Moving piece with a subtle arc + shadow.
                val a = squareTopLeft(fromSq)
                val b = squareTopLeft(toSq)
                val cx = a.x + (b.x - a.x) * ease + cell / 2f
                val cy = a.y + (b.y - a.y) * ease + cell / 2f
                val pop = 1f + 0.07f * sin(Math.PI * p).toFloat()
                val sz = cell * 0.89f * pop
                val arc = cell * 0.04f * sin(Math.PI * p).toFloat()
                drawOval(
                    color = Color(0, 0, 0, (55 * sin(Math.PI * p)).toInt().coerceIn(0, 255)),
                    topLeft = Offset(cx - sz * 0.33f, cy + cell * 0.34f - sz * 0.11f),
                    size = Size(sz * 0.66f, sz * 0.22f)
                )
                drawPiece(animPiece, cx - sz / 2f, cy - sz / 2f - arc, sz)
            }
        }

        // 12. Move quality badge on the destination square
        if (lastMove != null && lastBadge != null && !animating) {
            val p = squareTopLeft(lastMove.to)
            val r = max(9f, cell * 0.215f)
            val cx = p.x + cell - r * 0.95f
            val cy = p.y + r * 0.95f
            drawCircle(Color(0, 0, 0, 108), radius = r, center = Offset(cx + 1.4f, cy + 2f))
            drawCircle(Color(lastBadge.color), radius = r, center = Offset(cx, cy))
            drawCircle(Color(255, 255, 255, 55), radius = r, center = Offset(cx, cy), style = Stroke(width = 1.2f))
            val code = if (lastBadge.code == "BOOK") "≡" else lastBadge.code
            badgePaint.textSize = max(8f, r * if (code.length > 1) 0.95f else 1.1f)
            val fm = badgePaint.fontMetrics
            val baseline = cy - (fm.ascent + fm.descent) / 2f
            drawContext.canvas.nativeCanvas.drawText(code, cx, baseline, badgePaint)
        }

        // 13. Lifted dragged piece above the finger
        if (dragging && dragFrom != null && dragPiece != Piece.NONE) {
            val sz = cell * 1.28f
            val liftY = dragPos.y - cell * 0.42f
            drawOval(
                color = Color(0, 0, 0, 88),
                topLeft = Offset(dragPos.x - sz * 0.32f, liftY + sz * 0.25f),
                size = Size(sz * 0.64f, sz * 0.22f)
            )
            drawPiece(dragPiece, dragPos.x - sz / 2f, liftY - sz / 2f, sz)
        }
    }
}

private fun Color.toArgb(): Int = android.graphics.Color.argb(
    (alpha * 255f + 0.5f).toInt().coerceIn(0, 255),
    (red * 255f + 0.5f).toInt().coerceIn(0, 255),
    (green * 255f + 0.5f).toInt().coerceIn(0, 255),
    (blue * 255f + 0.5f).toInt().coerceIn(0, 255)
)

private fun DrawScope.drawBoardArrow(
    arrow: Arrow,
    squareTopLeft: (Square) -> Offset,
    cell: Float
) {
    val from = squareTopLeft(arrow.from)
    val to = squareTopLeft(arrow.to)
    val x1 = from.x + cell / 2f
    val y1 = from.y + cell / 2f
    val x2 = to.x + cell / 2f
    val y2 = to.y + cell / 2f
    val dx = x2 - x1
    val dy = y2 - y1
    val dist = hypot(dx, dy)
    if (dist < 5f) return
    val ux = dx / dist
    val uy = dy / dist
    val px = -uy
    val py = ux

    val headLen = cell * 0.36f
    val headW = cell * 0.24f
    val shaftW = cell * 0.105f
    val sx = x1 + ux * cell * 0.16f
    val sy = y1 + uy * cell * 0.16f
    val nx = x2 - ux * headLen
    val ny = y2 - uy * headLen
    val path = Path().apply {
        moveTo(sx + px * shaftW, sy + py * shaftW)
        lineTo(nx + px * shaftW, ny + py * shaftW)
        lineTo(nx + px * headW, ny + py * headW)
        lineTo(x2, y2)
        lineTo(nx - px * headW, ny - py * headW)
        lineTo(nx - px * shaftW, ny - py * shaftW)
        lineTo(sx - px * shaftW, sy - py * shaftW)
        close()
    }
    drawPath(path, color = Color(arrow.color).copy(alpha = arrow.alpha))
}

private fun squareAt(pos: Offset, canvasSize: Size, flipped: Boolean): Square? {
    val side = min(canvasSize.width, canvasSize.height)
    if (side <= 0f) return null
    val cell = side / 8f
    val originX = (canvasSize.width - side) / 2f
    val originY = (canvasSize.height - side) / 2f
    val col = ((pos.x - originX) / cell).toInt()
    val row = ((pos.y - originY) / cell).toInt()
    if (pos.x < originX || pos.y < originY || col !in 0..7 || row !in 0..7) return null
    val file = if (flipped) 7 - col else col
    val rank = if (flipped) row else 7 - row
    return Tactics.square(rank, file)
}

private fun squareAtScreenPos(pos: Offset, side: Float, origin: Offset, cell: Float, flipped: Boolean): Square? {
    val col = ((pos.x - origin.x) / cell).toInt()
    val row = ((pos.y - origin.y) / cell).toInt()
    if (pos.x < origin.x || pos.y < origin.y || col !in 0..7 || row !in 0..7) return null
    val file = if (flipped) 7 - col else col
    val rank = if (flipped) row else 7 - row
    return Tactics.square(rank, file)
}
