package com.chessformer.app

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import java.nio.LongBuffer

class OnnxChessEngine(context: Context) {
    private var env: OrtEnvironment? = null
    private var session: OrtSession? = null
    val isModelLoaded: Boolean

    init {
        var loaded = false
        try {
            val assetList = context.assets.list("") ?: emptyArray()
            if (assetList.contains("chessformer.onnx")) {
                val bytes = context.assets.open("chessformer.onnx").use { it.readBytes() }
                env = OrtEnvironment.getEnvironment()
                session = env?.createSession(bytes)
                loaded = session != null
            }
        } catch (_: Exception) {
            loaded = false
        }
        isModelLoaded = loaded
    }

    fun pickMove(board: Board): Move? {
        val legal = board.legalMoves()
        if (legal.isEmpty()) return null

        val s = session
        val e = env
        if (s != null && e != null) {
            try {
                val encoded = encodeBoard(board)
                val tensor = OnnxTensor.createTensor(e, LongBuffer.wrap(encoded), longArrayOf(1, 65))
                tensor.use { input ->
                    s.run(mapOf("boards" to input)).use { results ->
                        val logits = (results[0].value as Array<FloatArray>)[0]
                        var bestMove = legal[0]
                        var bestScore = Float.NEGATIVE_INFINITY
                        for (mv in legal) {
                            val idx = encodeMove(board, mv)
                            if (idx in logits.indices && logits[idx] > bestScore) {
                                bestScore = logits[idx]
                                bestMove = mv
                            }
                        }
                        return bestMove
                    }
                }
            } catch (_: Exception) {
                // Fallback to heuristic if ONNX inference fails
            }
        }

        // Lightweight fallback: prefer captures/promotions, otherwise first legal move
        return legal.maxByOrNull { mv ->
            var score = 0
            if (board.getPiece(mv.to) != Piece.NONE) score += 10
            if (mv.promotion != Piece.NONE) score += 8
            score
        }
    }

    private fun encodeBoard(board: Board): LongArray {
        val out = LongArray(65)
        val flip = board.sideToMove == Side.BLACK
        for (sqIdx in 0 until 64) {
            val sq = Square.squareAt(sqIdx)
            val piece = board.getPiece(sq)
            val targetIdx = if (flip) (sqIdx xor 56) else sqIdx
            out[targetIdx] = pieceToToken(piece, flip).toLong()
        }
        out[64] = if (board.sideToMove == Side.WHITE) 13L else 14L
        return out
    }

    private fun pieceToToken(piece: Piece, flip: Boolean): Int {
        if (piece == Piece.NONE) return 0
        val isWhite = piece.pieceSide == Side.WHITE
        val own = if (flip) !isWhite else isWhite
        val base = when (piece.pieceType) {
            com.github.bhlangonijr.chesslib.PieceType.PAWN -> 1
            com.github.bhlangonijr.chesslib.PieceType.KNIGHT -> 2
            com.github.bhlangonijr.chesslib.PieceType.BISHOP -> 3
            com.github.bhlangonijr.chesslib.PieceType.ROOK -> 4
            com.github.bhlangonijr.chesslib.PieceType.QUEEN -> 5
            com.github.bhlangonijr.chesslib.PieceType.KING -> 6
            else -> 0
        }
        return if (base == 0) 0 else if (own) base else base + 6
    }

    private fun encodeMove(board: Board, mv: Move): Int {
        val flip = board.sideToMove == Side.BLACK
        val from = if (flip) (mv.from.ordinal xor 56) else mv.from.ordinal
        val to = if (flip) (mv.to.ordinal xor 56) else mv.to.ordinal
        return from * 64 + to
    }

    fun close() {
        session?.close()
        env?.close()
    }
}
