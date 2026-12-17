package com.chessformer.app

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.MotionEvent
import android.view.View
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import kotlin.math.min

class ChessBoardView(context: Context) : View(context) {
    var board: Board = Board()
    var onMoveSelected: ((Move) -> Unit)? = null
    var inputEnabled: Boolean = true
    var flipped: Boolean = false
    var lastMove: Move? = null

    private var selectedSquare: Square? = null
    private var legalTargets: Set<Square> = emptySet()

    private val lightPaint = Paint().apply { color = Color.parseColor("#E8D8B9") }
    private val darkPaint = Paint().apply { color = Color.parseColor("#9E7755") }
    private val lastMovePaint = Paint().apply { color = Color.parseColor("#66F6F669") }
    private val selectPaint = Paint().apply { color = Color.parseColor("#8858A6FF") }
    private val checkPaint = Paint().apply { color = Color.parseColor("#99E53935") }
    private val hintPaint = Paint().apply { color = Color.parseColor("#772EA043") }
    private val coordPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textSize = 24f
        isFakeBoldText = true
    }
    private val piecePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#111111")
        textAlign = Paint.Align.CENTER
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val w = MeasureSpec.getSize(widthMeasureSpec)
        val h = MeasureSpec.getSize(heightMeasureSpec)
        val size = min(w, h)
        setMeasuredDimension(size, size)
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val sqSize = width / 8f
        piecePaint.textSize = sqSize * 0.72f
        coordPaint.textSize = sqSize * 0.20f
        val fm = piecePaint.fontMetrics
        val yOffset = -(fm.ascent + fm.descent) / 2f

        val kingInCheckSq = if (board.isKingAttacked) {
            board.getKingSquare(board.sideToMove)
        } else null

        for (drawRow in 0 until 8) {
            for (drawCol in 0 until 8) {
                val rank = if (flipped) drawRow else (7 - drawRow)
                val file = if (flipped) (7 - drawCol) else drawCol
                val left = drawCol * sqSize
                val top = drawRow * sqSize
                val isLight = (rank + file) % 2 == 1
                canvas.drawRect(left, top, left + sqSize, top + sqSize, if (isLight) lightPaint else darkPaint)

                val sq = Square.squareAt(rank * 8 + file)
                val lm = lastMove
                if (lm != null && (sq == lm.from || sq == lm.to)) {
                    canvas.drawRect(left, top, left + sqSize, top + sqSize, lastMovePaint)
                }
                if (sq == kingInCheckSq) {
                    canvas.drawRect(left, top, left + sqSize, top + sqSize, checkPaint)
                }
                if (sq == selectedSquare) {
                    canvas.drawRect(left, top, left + sqSize, top + sqSize, selectPaint)
                }
                if (sq in legalTargets) {
                    canvas.drawCircle(left + sqSize / 2f, top + sqSize / 2f, sqSize * 0.17f, hintPaint)
                }

                if (drawCol == 0) {
                    coordPaint.color = if (isLight) darkPaint.color else lightPaint.color
                    canvas.drawText((rank + 1).toString(), left + 4f, top + coordPaint.textSize + 2f, coordPaint)
                }
                if (drawRow == 7) {
                    coordPaint.color = if (isLight) darkPaint.color else lightPaint.color
                    val fChar = ('a' + file).toString()
                    canvas.drawText(fChar, left + sqSize - coordPaint.measureText(fChar) - 4f, top + sqSize - 4f, coordPaint)
                }

                val piece = board.getPiece(sq)
                if (piece != Piece.NONE) {
                    canvas.drawText(pieceUnicode(piece), left + sqSize / 2f, top + sqSize / 2f + yOffset, piecePaint)
                }
            }
        }
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        if (!inputEnabled || event.action != MotionEvent.ACTION_DOWN) return super.onTouchEvent(event)
        val sqSize = width / 8f
        val drawCol = (event.x / sqSize).toInt().coerceIn(0, 7)
        val drawRow = (event.y / sqSize).toInt().coerceIn(0, 7)
        val rank = if (flipped) drawRow else (7 - drawRow)
        val file = if (flipped) (7 - drawCol) else drawCol
        val tapped = Square.squareAt(rank * 8 + file)

        val currentSel = selectedSquare
        if (currentSel != null && tapped in legalTargets) {
            val candidates = board.legalMoves().filter { it.from == currentSel && it.to == tapped }
            val mv = candidates.firstOrNull { it.promotion.pieceType == PieceType.QUEEN } ?: candidates.firstOrNull()
            selectedSquare = null
            legalTargets = emptySet()
            invalidate()
            if (mv != null) onMoveSelected?.invoke(mv)
            return true
        }

        val movesFrom = board.legalMoves().filter { it.from == tapped }
        if (movesFrom.isNotEmpty()) {
            selectedSquare = tapped
            legalTargets = movesFrom.map { it.to }.toSet()
        } else {
            selectedSquare = null
            legalTargets = emptySet()
        }
        invalidate()
        return true
    }

    fun clearSelection() {
        selectedSquare = null
        legalTargets = emptySet()
    }

    private fun pieceUnicode(piece: Piece): String = when (piece) {
        Piece.WHITE_KING -> "♔"
        Piece.WHITE_QUEEN -> "♕"
        Piece.WHITE_ROOK -> "♖"
        Piece.WHITE_BISHOP -> "♗"
        Piece.WHITE_KNIGHT -> "♘"
        Piece.WHITE_PAWN -> "♙"
        Piece.BLACK_KING -> "♚"
        Piece.BLACK_QUEEN -> "♛"
        Piece.BLACK_ROOK -> "♜"
        Piece.BLACK_BISHOP -> "♝"
        Piece.BLACK_KNIGHT -> "♞"
        Piece.BLACK_PAWN -> "♟"
        else -> ""
    }
}
