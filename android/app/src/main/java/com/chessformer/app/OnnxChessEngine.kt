package com.chessformer.app

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.CastleRight
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import java.nio.LongBuffer
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.sqrt

data class EngineResult(
    val move: Move?,
    val winProb: Float,
    val drawProb: Float,
    val lossProb: Float,
    val sims: Int
)

class OnnxChessEngine(context: Context) {
    private var env: OrtEnvironment? = null
    private var session: OrtSession? = null
    private val uciToIdx = HashMap<String, Int>(2048)
    val isModelLoaded: Boolean

    init {
        try {
            context.assets.open("uci_moves.txt").bufferedReader().useLines { lines ->
                lines.forEachIndexed { idx, line ->
                    val uci = line.trim()
                    if (uci.isNotEmpty()) uciToIdx[uci] = idx
                }
            }
        } catch (_: Exception) {
        }

        var loaded = false
        try {
            val assetList = context.assets.list("") ?: emptyArray()
            if (assetList.contains("chessformer.onnx") && uciToIdx.isNotEmpty()) {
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

    private class MctsNode(val prior: Float) {
        var visits = 0
        var valueSum = 0.0
        var children: MutableMap<Move, MctsNode>? = null
        var terminalValue: Double? = null

        val qValue: Double
            get() = if (visits == 0) 0.0 else valueSum / visits
    }

    fun evaluatePosition(board: Board): Float {
        if (board.isMated) return if (board.sideToMove == Side.WHITE) 0f else 1f
        if (board.isDraw || board.isStaleMate) return 0.5f
        val s = session ?: return 0.5f
        val e = env ?: return 0.5f
        return try {
            val encoded = encodeBoard(board)
            val tensor = OnnxTensor.createTensor(e, LongBuffer.wrap(encoded), longArrayOf(1, 65))
            tensor.use { input ->
                s.run(mapOf("boards" to input)).use { results ->
                    val wdlLogits = (results[1].value as Array<FloatArray>)[0]
                    val wdl = softmax3(wdlLogits[0], wdlLogits[1], wdlLogits[2])
                    val sideWin = wdl[2] + 0.5f * wdl[1]
                    if (board.sideToMove == Side.WHITE) sideWin else (1f - sideWin)
                }
            }
        } catch (_: Exception) {
            0.5f
        }
    }

    fun search(board: Board, simulations: Int = 96): EngineResult {
        val legal = board.legalMoves()
        if (legal.isEmpty()) return EngineResult(null, 0.33f, 0.34f, 0.33f, 0)

        if (!isModelLoaded) {
            val fallback = legal.maxByOrNull { mv ->
                var s = 0
                if (board.getPiece(mv.to) != Piece.NONE) s += 10
                if (mv.promotion != Piece.NONE) s += 8
                s
            }
            return EngineResult(fallback, 0.33f, 0.34f, 0.33f, 0)
        }

        val root = MctsNode(1f)
        val rootEval = evaluateAndExpand(board, root)

        val cPuct = 1.5
        val simCount = simulations.coerceAtLeast(1)
        for (i in 0 until simCount) {
            val simBoard = board.clone()
            val path = ArrayList<MctsNode>(16)
            var node = root
            path.add(node)

            while (true) {
                if (node.terminalValue != null) {
                    val v = node.terminalValue!!
                    backpropagate(path, v)
                    break
                }
                val children = node.children
                if (children == null || children.isEmpty()) {
                    val eval = evaluateAndExpand(simBoard, node)
                    backpropagate(path, eval.value)
                    break
                }

                val sqrtParent = sqrt(node.visits.coerceAtLeast(1).toDouble())
                var bestMove: Move? = null
                var bestChild: MctsNode? = null
                var bestScore = Double.NEGATIVE_INFINITY

                for ((mv, child) in children) {
                    val q = -child.qValue
                    val u = cPuct * child.prior * sqrtParent / (1.0 + child.visits)
                    val score = q + u
                    if (score > bestScore) {
                        bestScore = score
                        bestMove = mv
                        bestChild = child
                    }
                }

                if (bestMove == null || bestChild == null) break
                simBoard.doMove(bestMove)
                node = bestChild
                path.add(node)
            }
        }

        val bestEntry = root.children?.maxByOrNull { it.value.visits }
        val chosen = bestEntry?.key ?: legal[0]
        return EngineResult(
            move = chosen,
            winProb = rootEval.w,
            drawProb = rootEval.d,
            lossProb = rootEval.l,
            sims = simCount
        )
    }

    private fun backpropagate(path: List<MctsNode>, leafValue: Double) {
        var v = leafValue
        for (i in path.size - 1 downTo 0) {
            val n = path[i]
            n.visits += 1
            n.valueSum += v
            v = -v
        }
    }

    private data class EvalOut(val value: Double, val w: Float, val d: Float, val l: Float)

    private fun evaluateAndExpand(board: Board, node: MctsNode): EvalOut {
        if (board.isMated) {
            node.terminalValue = -1.0
            return EvalOut(-1.0, 0f, 0f, 1f)
        }
        if (board.isDraw || board.isStaleMate) {
            node.terminalValue = 0.0
            return EvalOut(0.0, 0f, 1f, 0f)
        }

        val legal = board.legalMoves()
        if (legal.isEmpty()) {
            node.terminalValue = 0.0
            return EvalOut(0.0, 0f, 1f, 0f)
        }

        val s = session ?: return EvalOut(0.0, 0.33f, 0.34f, 0.33f)
        val e = env ?: return EvalOut(0.0, 0.33f, 0.34f, 0.33f)

        val encoded = encodeBoard(board)
        val tensor = OnnxTensor.createTensor(e, LongBuffer.wrap(encoded), longArrayOf(1, 65))
        tensor.use { input ->
            s.run(mapOf("boards" to input)).use { results ->
                val policyLogits = (results[0].value as Array<FloatArray>)[0]
                val wdlLogits = (results[1].value as Array<FloatArray>)[0]

                val wdl = softmax3(wdlLogits[0], wdlLogits[1], wdlLogits[2])
                val value = (wdl[2] - wdl[0]).toDouble() // P(win) - P(loss)

                var maxLogit = Float.NEGATIVE_INFINITY
                val rawScores = FloatArray(legal.size)
                for (i in legal.indices) {
                    val idx = encodeMove(board, legal[i])
                    val sc = if (idx != null && idx in policyLogits.indices) policyLogits[idx] else -30f
                    rawScores[i] = sc
                    if (sc > maxLogit) maxLogit = sc
                }

                var sumExp = 0.0
                val priors = DoubleArray(legal.size)
                for (i in legal.indices) {
                    val p = exp((rawScores[i] - maxLogit).toDouble())
                    priors[i] = p
                    sumExp += p
                }

                val children = HashMap<Move, MctsNode>(legal.size * 2)
                for (i in legal.indices) {
                    val prior = if (sumExp > 0.0) (priors[i] / sumExp).toFloat() else (1f / legal.size)
                    children[legal[i]] = MctsNode(prior)
                }
                node.children = children
                return EvalOut(value, wdl[2], wdl[1], wdl[0])
            }
        }
    }

    private fun softmax3(a: Float, b: Float, c: Float): FloatArray {
        val m = maxOf(a, b, c)
        val ea = exp((a - m).toDouble())
        val eb = exp((b - m).toDouble())
        val ec = exp((c - m).toDouble())
        val sum = ea + eb + ec
        return floatArrayOf((ea / sum).toFloat(), (eb / sum).toFloat(), (ec / sum).toFloat())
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

        var meta = 0
        val wRight = board.getCastleRight(Side.WHITE)
        val bRight = board.getCastleRight(Side.BLACK)
        val ownRight = if (flip) bRight else wRight
        val oppRight = if (flip) wRight else bRight

        if (ownRight == CastleRight.KING_SIDE || ownRight == CastleRight.KING_AND_QUEEN_SIDE) meta = meta or 1
        if (ownRight == CastleRight.QUEEN_SIDE || ownRight == CastleRight.KING_AND_QUEEN_SIDE) meta = meta or 2
        if (oppRight == CastleRight.KING_SIDE || oppRight == CastleRight.KING_AND_QUEEN_SIDE) meta = meta or 4
        if (oppRight == CastleRight.QUEEN_SIDE || oppRight == CastleRight.KING_AND_QUEEN_SIDE) meta = meta or 8

        val ep = board.enPassantTarget
        if (ep != Square.NONE) {
            val epFile = ep.file.ordinal // 0..7
            meta = meta or ((epFile + 1) shl 4)
        }
        out[64] = meta.toLong()
        return out
    }

    private fun pieceToToken(piece: Piece, flip: Boolean): Int {
        if (piece == Piece.NONE) return 0
        val isWhite = piece.pieceSide == Side.WHITE
        val own = if (flip) !isWhite else isWhite
        val base = when (piece.pieceType) {
            PieceType.PAWN -> 1
            PieceType.KNIGHT -> 2
            PieceType.BISHOP -> 3
            PieceType.ROOK -> 4
            PieceType.QUEEN -> 5
            PieceType.KING -> 6
            else -> 0
        }
        return if (base == 0) 0 else if (own) base else base + 6
    }

    private fun encodeMove(board: Board, mv: Move): Int? {
        val flip = board.sideToMove == Side.BLACK
        val fromSq = if (flip) Square.squareAt(mv.from.ordinal xor 56) else mv.from
        val toSq = if (flip) Square.squareAt(mv.to.ordinal xor 56) else mv.to
        val promo = when (mv.promotion.pieceType) {
            PieceType.QUEEN -> "q"
            PieceType.ROOK -> "r"
            PieceType.BISHOP -> "b"
            PieceType.KNIGHT -> "n"
            else -> ""
        }
        val uci = fromSq.value().lowercase() + toSq.value().lowercase() + promo
        return uciToIdx[uci]
    }

    fun close() {
        session?.close()
        env?.close()
    }
}
