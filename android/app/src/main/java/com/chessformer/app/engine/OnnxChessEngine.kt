package com.chessformer.app.engine

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.CastleRight
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import java.io.File
import java.nio.LongBuffer
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.sqrt
import kotlin.random.Random

data class Wdl(val loss: Float, val draw: Float, val win: Float) {
    /** Expected score for the side to move, in [0, 1]. */
    val expected: Float get() = win + 0.5f * draw
    /** Value in [-1, 1] for the side to move. */
    val value: Float get() = win - loss

    fun expectedWhite(sideToMove: Side): Float =
        if (sideToMove == Side.WHITE) expected else 1f - expected
}

data class MovePrior(val move: Move, val prior: Float)

data class BoardEval(
    val wdl: Wdl,
    val value: Float,
    val priors: List<MovePrior>,
    val legal: List<Move>
)

data class SearchCandidate(
    val move: Move,
    /** Visit share after MCTS, or policy probability for 0-ply/book. */
    val probability: Float,
    val prior: Float,
    val value: Float
)

data class SearchResult(
    val move: Move,
    val candidates: List<SearchCandidate>,
    val rootWdl: Wdl,
    /** Value in [-1, 1] for the side to move at the root. */
    val value: Float,
    val simsDone: Int,
    val elapsedMs: Long,
    val usedBook: Boolean = false,
    val tactical: Boolean = false
)

data class SearchConfig(
    val sims: Int,
    val temperature: Float,
    val maxTimeMs: Long = 8_000L,
    val batchSize: Int = 16,
    val cPuct: Float = 1.6f,
    val useBook: Boolean = true,
    val tacticalGuard: Boolean = true,
    val seed: Long? = null
)

/**
 * ONNX ChessFormer engine.
 *
 * Encoding is kept bit-for-bit compatible with the desktop Python implementation
 * (chess_utils.encode_board / encode_move): 65 uint8 tokens, side-to-move canonical
 * board (black is mirrored), and UCI move indices from uci_moves.txt.
 *
 * The bundled ONNX is exported with a dynamic batch dimension, so MCTS evaluates
 * multiple leaves in one inference call.
 */
class OnnxChessEngine(private val uciMoves: List<String>) : AutoCloseable {

    private val uciToIdx: Map<String, Int> = HashMap<String, Int>(uciMoves.size * 2).apply {
        uciMoves.forEachIndexed { index, uci -> put(uci.trim(), index) }
    }

    private var env: OrtEnvironment? = null
    private var session: OrtSession? = null
    private var ownedEnv = false
    var isLoaded: Boolean = false
        private set

    private val evalCache = object : LinkedHashMap<String, BoardEval>(4096, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, BoardEval>?): Boolean = size > 6000
    }

    fun load(modelPath: String, threads: Int = 4) {
        close()
        val ortEnv = OrtEnvironment.getEnvironment()
        val opts = OrtSession.SessionOptions().apply {
            setIntraOpNumThreads(threads.coerceIn(1, 6))
            setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
        }
        env = ortEnv
        ownedEnv = false
        session = ortEnv.createSession(modelPath, opts)
        isLoaded = true
    }

    fun load(modelFile: File, threads: Int = 4) = load(modelFile.absolutePath, threads)

    /**
     * Mirror of python-chess board.mirror() + encode_board.
     * Returns 65 tokens: 0=empty, 1..6 own P,N,B,R,Q,K, 7..12 opponent pieces,
     * token 64 = castling rights (bits 0..3) + en-passant file + 1 (bits 4..7).
     */
    fun encodeBoard(board: Board): LongArray {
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
            // The file is unchanged by a vertical mirror.
            meta = meta or ((ep.file.ordinal + 1) shl 4)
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

    fun encodeMoveIndex(board: Board, move: Move): Int? {
        val flip = board.sideToMove == Side.BLACK
        val from = if (flip) Square.squareAt(move.from.ordinal xor 56) else move.from
        val to = if (flip) Square.squareAt(move.to.ordinal xor 56) else move.to
        val promo = when (move.promotion.pieceType) {
            PieceType.QUEEN -> "q"
            PieceType.ROOK -> "r"
            PieceType.BISHOP -> "b"
            PieceType.KNIGHT -> "n"
            else -> ""
        }
        return uciToIdx[from.value().lowercase() + to.value().lowercase() + promo]
    }

    @Synchronized
    fun evaluateBatch(boards: List<Board>): List<BoardEval> {
        if (boards.isEmpty()) return emptyList()
        val sess = session ?: error("ONNX model is not loaded")
        val ortEnv = env ?: error("ONNX environment is not loaded")

        val out = arrayOfNulls<BoardEval>(boards.size)
        val needEval = ArrayList<Int>()
        val needKeys = ArrayList<String>()
        val needBoards = ArrayList<Board>()
        val seenMissing = HashSet<String>()
        for (i in boards.indices) {
            val key = Tactics.positionKey(boards[i])
            val cached = evalCache[key]
            if (cached != null) {
                out[i] = cached
            } else if (seenMissing.add(key)) {
                needEval.add(i)
                needKeys.add(key)
                needBoards.add(boards[i])
            }
        }
        if (needEval.isEmpty()) return out.map { it!! }

        val bs = needEval.size
        val flat = LongArray(bs * 65)
        for (k in 0 until bs) {
            val enc = encodeBoard(needBoards[k])
            System.arraycopy(enc, 0, flat, k * 65, 65)
        }
        val tensor = OnnxTensor.createTensor(ortEnv, LongBuffer.wrap(flat), longArrayOf(bs.toLong(), 65L))
        tensor.use { input ->
            sess.run(mapOf("boards" to input)).use { results ->
                val policyTensor = results[0] as OnnxTensor
                val wdlTensor = results[1] as OnnxTensor
                val pBuf = policyTensor.floatBuffer
                val wBuf = wdlTensor.floatBuffer
                val allP = FloatArray(pBuf.remaining()).also { pBuf.get(it) }
                val allW = FloatArray(wBuf.remaining()).also { wBuf.get(it) }
                val numMoves = uciMoves.size
                if (allP.size < bs * numMoves || allW.size < bs * 3) {
                    error("Unexpected ONNX output shape: policy=${allP.size}, wdl=${allW.size}, batch=$bs")
                }
                for (k in 0 until bs) {
                    val b = needBoards[k]
                    val policy = allP.copyOfRange(k * numMoves, (k + 1) * numMoves)
                    val wdl = softmax3(allW[k * 3], allW[k * 3 + 1], allW[k * 3 + 2])
                    val eval = boardEvalFromRaw(b, policy, wdl)
                    evalCache[needKeys[k]] = eval
                    out[needEval[k]] = eval
                    // Duplicate boards inside the same batch.
                    for (j in 0 until boards.size) {
                        if (out[j] == null && Tactics.positionKey(boards[j]) == needKeys[k]) out[j] = eval
                    }
                }
            }
        }
        return out.map { it!! }
    }

    private fun boardEvalFromRaw(board: Board, policy: FloatArray, wdl: Wdl): BoardEval {
        val legal = board.legalMoves().toList()
        if (legal.isEmpty()) return BoardEval(wdl, wdl.value, emptyList(), legal)
        val rawScores = FloatArray(legal.size)
        var maxLogit = Float.NEGATIVE_INFINITY
        for (i in legal.indices) {
            val idx = encodeMoveIndex(board, legal[i])
            val sc = if (idx != null && idx in policy.indices) policy[idx] else -30f
            rawScores[i] = sc
            if (sc > maxLogit) maxLogit = sc
        }
        var sumExp = 0.0
        for (i in rawScores.indices) {
            rawScores[i] = exp((rawScores[i] - maxLogit).toDouble()).toFloat()
            sumExp += rawScores[i]
        }
        val priors = ArrayList<MovePrior>(legal.size)
        val inv = if (sumExp > 0.0) (1.0 / sumExp).toFloat() else 1f / legal.size
        for (i in legal.indices) priors.add(MovePrior(legal[i], rawScores[i] * inv))
        priors.sortByDescending { it.prior }
        return BoardEval(wdl, wdl.value, priors, legal)
    }

    @Synchronized
    fun evaluateBoard(board: Board): BoardEval = evaluateBatch(listOf(board))[0]

    private fun softmax3(a: Float, b: Float, c: Float): Wdl {
        val m = max(a, max(b, c))
        val ea = exp((a - m).toDouble())
        val eb = exp((b - m).toDouble())
        val ec = exp((c - m).toDouble())
        val sum = ea + eb + ec
        return Wdl((ea / sum).toFloat(), (eb / sum).toFloat(), (ec / sum).toFloat())
    }

    // ---------------------------------------------------------------------
    // Search
    // ---------------------------------------------------------------------

    private class MctsNode(val prior: Float) {
        var visits: Int = 0
        var valueSum: Double = 0.0
        var expanded: Boolean = false
        val children = LinkedHashMap<Move, MctsNode>(8)
        fun q(): Double = if (visits > 0) valueSum / visits else 0.0
    }

    private class PendingPath(val pathIndex: Int, val path: List<MctsNode>, val leaf: MctsNode)

    @Synchronized
    fun search(
        board: Board,
        config: SearchConfig,
        stopCheck: () -> Boolean = { false }
    ): SearchResult? {
        val t0 = System.currentTimeMillis()
        val legal = board.legalMoves().toList()
        if (legal.isEmpty()) return null
        val rng = if (config.seed != null) Random(config.seed) else Random.Default

        if (legal.size == 1) {
            val ev = evaluateBoard(board)
            val mv = legal[0]
            return SearchResult(
                mv, listOf(SearchCandidate(mv, 1f, 1f, ev.value)), ev.wdl, ev.value, 1, elapsed(t0), tactical = true
            )
        }

        // 1. Tactical guard: never miss mate in 1.
        if (config.tacticalGuard) {
            val mate = Tactics.findMateIn1(board)
            if (mate != null) {
                val wdl = Wdl(0f, 0f, 1f)
                return SearchResult(
                    mate, listOf(SearchCandidate(mate, 1f, 1f, 1f)), wdl, 1f, 1, elapsed(t0), tactical = true
                )
            }
        }

        // 2. Opening book (desktop engine.py OPENING_BOOK).
        if (config.useBook && config.sims >= 30 && board.moveCounter <= 8) {
            val key = board.fen.split(" ").take(2).joinToString(" ")
            val ucis = OpeningData.bookMoves[key]
            if (!ucis.isNullOrEmpty()) {
                val legalByUci = legal.associateBy { Tactics.uci(it) }
                val bookMoves = ucis.mapNotNull { legalByUci[it] }
                if (bookMoves.isNotEmpty()) {
                    val chosen = if (config.temperature > 0.02f) bookMoves[rng.nextInt(bookMoves.size)] else bookMoves[0]
                    val ev = evaluateBoard(board)
                    val share = 1f / bookMoves.size
                    val cands = bookMoves.take(5).map { SearchCandidate(it, share, share, ev.value) }
                    return SearchResult(chosen, cands, ev.wdl, ev.value, 1, elapsed(t0), usedBook = true)
                }
            }
        }

        // 3. Mate in 2 for serious levels.
        if (config.tacticalGuard && config.sims >= 40) {
            val mate2 = Tactics.findMateIn2(board)
            if (mate2 != null) {
                val wdl = Wdl(0f, 0.01f, 0.99f)
                return SearchResult(
                    mate2, listOf(SearchCandidate(mate2, 1f, 1f, 0.99f)), wdl, 0.99f, 1, elapsed(t0), tactical = true
                )
            }
        }

        val blunderMap: Map<Move, Double> =
            if (config.tacticalGuard) legal.associateWith { Tactics.estimateBlunderLoss(board, it) } else emptyMap()

        // 4. 0-ply (raw network intuition).
        if (config.sims <= 0) {
            val ev = evaluateBoard(board)
            val chosen = chooseZeroPly(ev, blunderMap, config, rng)
            val ordered = ArrayList<MovePrior>()
            ev.priors.firstOrNull { it.move == chosen }?.let { ordered.add(it) }
            for (p in ev.priors) {
                if (ordered.size >= 5) break
                if (p.move != chosen) ordered.add(p)
            }
            val cands = ordered.map { SearchCandidate(it.move, it.prior, it.prior, ev.value) }
            return SearchResult(chosen, cands, ev.wdl, ev.value, 0, elapsed(t0), tactical = config.tacticalGuard)
        }

        // 5. Batched MCTS with virtual loss.
        val root = MctsNode(1f)
        val rootEval = evaluateBoard(board)
        root.expanded = true
        root.visits = 1
        root.valueSum = rootEval.value.toDouble()

        val hasNonMateBlunder = rootEval.priors.any { (blunderMap[it.move] ?: 0.0) < 100.0 }
        val adj = ArrayList<Pair<MovePrior, Float>>(rootEval.priors.size)
        var adjSum = 0f
        for (p in rootEval.priors) {
            val bl = blunderMap[p.move] ?: 0.0
            val w = when {
                bl >= 100.0 && hasNonMateBlunder -> p.prior * 1e-4f
                bl >= 2.5 -> p.prior * 0.20f
                else -> p.prior
            }
            adj.add(p to w)
            adjSum += w
        }
        val norm = if (adjSum > 0f) adjSum else 1f
        for ((p, w) in adj) root.children[p.move] = MctsNode(w / norm)

        var done = 0
        val effBatch = config.batchSize.coerceIn(1, config.sims)
        val simsTarget = config.sims

        while (done < simsTarget) {
            if (stopCheck()) return null
            if (done > 0 && config.maxTimeMs > 0 && elapsed(t0) >= config.maxTimeMs) break
            val curBatch = minOf(effBatch, simsTarget - done)
            val pending = ArrayList<PendingPath>(curBatch)
            val uniqueLeaves = LinkedHashMap<MctsNode, Board>()
            val terminalVals = HashMap<Int, Double>()

            for (pIdx in 0 until curBatch) {
                var node = root
                val sim = board.clone()
                val path = ArrayList<MctsNode>(12)
                path.add(node)

                while (node.expanded && node.children.isNotEmpty()) {
                    val sqrtN = sqrt(node.visits.coerceAtLeast(1).toDouble())
                    var bestScore = Double.NEGATIVE_INFINITY
                    var bestMove: Move? = null
                    var bestChild: MctsNode? = null
                    for ((mv, ch) in node.children) {
                        val q = if (ch.visits > 0) -ch.q() else -0.05
                        val u = config.cPuct * ch.prior * sqrtN / (1.0 + ch.visits)
                        val sc = q + u
                        if (sc > bestScore) {
                            bestScore = sc; bestMove = mv; bestChild = ch
                        }
                    }
                    if (bestMove == null || bestChild == null) break
                    sim.doMove(bestMove)
                    node = bestChild
                    path.add(node)
                }

                // Virtual loss on the traversed edges.
                for (i in 1 until path.size) {
                    path[i].visits += 1
                    path[i].valueSum += 1.0
                }

                if (Tactics.isGameOver(sim)) {
                    terminalVals[pIdx] = if (sim.isMated) -1.0 else 0.0
                } else {
                    if (!uniqueLeaves.containsKey(node)) uniqueLeaves[node] = sim
                }
                pending.add(PendingPath(pIdx, path, node))
            }

            val leafValues = HashMap<MctsNode, Double>()
            if (uniqueLeaves.isNotEmpty()) {
                val leafNodes = uniqueLeaves.keys.toList()
                val leafBoards = uniqueLeaves.values.toList()
                val evals = evaluateBatch(leafBoards)
                for (k in leafNodes.indices) {
                    val ln = leafNodes[k]
                    val ev = evals[k]
                    if (!ln.expanded) {
                        ln.expanded = true
                        for (p in ev.priors) ln.children[p.move] = MctsNode(p.prior)
                    }
                    leafValues[ln] = ev.value.toDouble()
                }
            }

            for (pp in pending) {
                for (i in 1 until pp.path.size) {
                    pp.path[i].visits -= 1
                    pp.path[i].valueSum -= 1.0
                }
                var v = terminalVals[pp.pathIndex] ?: leafValues[pp.leaf] ?: 0.0
                for (i in pp.path.size - 1 downTo 0) {
                    val n = pp.path[i]
                    n.visits += 1
                    n.valueSum += v
                    v = -v
                }
            }
            done += curBatch
        }

        if (stopCheck()) return null

        val items = root.children.entries.sortedWith(
            compareByDescending<Map.Entry<Move, MctsNode>> { it.value.visits }
                .thenByDescending { -it.value.q() }
                .thenByDescending { it.value.prior }
        )
        if (items.isEmpty()) {
            // Should not happen (legal moves exist), but keep the engine safe.
            return SearchResult(
                rootEval.priors.first().move,
                rootEval.priors.take(5).map { SearchCandidate(it.move, it.prior, it.prior, rootEval.value) },
                rootEval.wdl, rootEval.value, done, elapsed(t0)
            )
        }

        val chosenEntry = if (config.temperature <= 0.05f) {
            items[0]
        } else {
            val weights = DoubleArray(items.size) { idx ->
                max(items[idx].value.visits.toDouble(), 1e-6).pow(1.0 / config.temperature)
            }
            val sumW = weights.sum()
            var r = rng.nextDouble() * sumW
            var picked = items[0]
            for (i in items.indices) {
                r -= weights[i]
                if (r <= 0.0) { picked = items[i]; break }
            }
            picked
        }

        val totalVisits = items.sumOf { it.value.visits }.coerceAtLeast(1).toFloat()
        val cands = items.take(5).map {
            SearchCandidate(
                move = it.key,
                probability = it.value.visits / totalVisits,
                prior = it.value.prior,
                value = if (it.value.visits > 0) -it.value.q().toFloat() else rootEval.value
            )
        }
        val bestVal = if (chosenEntry.value.visits > 0) -chosenEntry.value.q().toFloat() else rootEval.value

        return SearchResult(
            move = chosenEntry.key,
            candidates = cands,
            rootWdl = rootEval.wdl,
            value = bestVal,
            simsDone = done,
            elapsedMs = elapsed(t0),
            tactical = config.tacticalGuard
        )
    }

    private fun chooseZeroPly(
        ev: BoardEval,
        blunderMap: Map<Move, Double>,
        config: SearchConfig,
        rng: Random
    ): Move {
        val moves = ev.priors
        if (config.tacticalGuard && config.temperature <= 0.25f) {
            val safe = moves.filter { (blunderMap[it.move] ?: 0.0) < 100.0 }
            if (safe.isNotEmpty()) {
                val nonBlunder = safe.filter { (blunderMap[it.move] ?: 0.0) < 2.5 }
                val pool = if (nonBlunder.isNotEmpty()) nonBlunder else safe
                return pool.first().move
            }
        }
        if (config.temperature <= 0.05f) return moves.first().move
        val logits = DoubleArray(moves.size) {
            ln(max(moves[it].prior.toDouble(), 1e-9)) / config.temperature
        }
        val mx = logits.max()
        val exps = DoubleArray(moves.size) { exp(logits[it] - mx) }
        val sum = exps.sum()
        var r = rng.nextDouble() * sum
        for (i in moves.indices) {
            r -= exps[i]
            if (r <= 0.0) return moves[i].move
        }
        return moves.first().move
    }

    private fun elapsed(t0: Long): Long = System.currentTimeMillis() - t0

    @Synchronized
    override fun close() {
        try { session?.close() } catch (_: Exception) {}
        session = null
        if (ownedEnv) {
            try { env?.close() } catch (_: Exception) {}
        }
        env = null
        isLoaded = false
    }
}
