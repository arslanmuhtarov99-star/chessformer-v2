package com.chessformer.app.engine

import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/**
 * Tactical helpers ported from the desktop engine (engine.py / move_analyzer.py).
 * They protect the neural network from obvious blunders and drive the coach.
 */
object Tactics {
    val PAWN_VALUES = mapOf(
        PieceType.PAWN to 1,
        PieceType.KNIGHT to 3,
        PieceType.BISHOP to 3,
        PieceType.ROOK to 5,
        PieceType.QUEEN to 9,
        PieceType.KING to 0
    )

    val CP_VALUES = mapOf(
        PieceType.PAWN to 100,
        PieceType.KNIGHT to 310,
        PieceType.BISHOP to 325,
        PieceType.ROOK to 500,
        PieceType.QUEEN to 900,
        PieceType.KING to 0
    )

    private val KNIGHT_D = arrayOf(
        intArrayOf(-2, -1), intArrayOf(-2, 1), intArrayOf(-1, -2), intArrayOf(-1, 2),
        intArrayOf(1, -2), intArrayOf(1, 2), intArrayOf(2, -1), intArrayOf(2, 1)
    )
    private val KING_D = arrayOf(
        intArrayOf(-1, -1), intArrayOf(-1, 0), intArrayOf(-1, 1), intArrayOf(0, -1),
        intArrayOf(0, 1), intArrayOf(1, -1), intArrayOf(1, 0), intArrayOf(1, 1)
    )
    private val ROOK_DIRS = arrayOf(intArrayOf(-1, 0), intArrayOf(1, 0), intArrayOf(0, -1), intArrayOf(0, 1))
    private val BISHOP_DIRS = arrayOf(intArrayOf(-1, -1), intArrayOf(-1, 1), intArrayOf(1, -1), intArrayOf(1, 1))

    fun sqFile(sq: Square): Int = sq.ordinal and 7
    fun sqRank(sq: Square): Int = sq.ordinal ushr 3
    fun square(rank: Int, file: Int): Square = Square.squareAt(rank * 8 + file)

    fun isEnPassant(board: Board, move: Move): Boolean {
        val moving = board.getPiece(move.from)
        if (moving.pieceType != PieceType.PAWN) return false
        val ep = board.enPassantTarget
        return ep != Square.NONE && move.to == ep && sqFile(move.from) != sqFile(move.to) && board.getPiece(move.to) == Piece.NONE
    }

    fun isCapture(board: Board, move: Move): Boolean =
        board.getPiece(move.to) != Piece.NONE || isEnPassant(board, move)

    fun isCastle(board: Board, move: Move): Boolean {
        val p = board.getPiece(move.from)
        return p.pieceType == PieceType.KING && abs(sqFile(move.to) - sqFile(move.from)) == 2
    }

    fun isPromotion(move: Move): Boolean = move.promotion != Piece.NONE

    fun uci(move: Move): String = move.from.value().lowercase() + move.to.value().lowercase() +
        if (move.promotion != Piece.NONE) move.promotion.fenSymbol.lowercase() else ""

    fun pieceValue(piece: Piece): Int = PAWN_VALUES[piece.pieceType] ?: 0
    fun pieceCp(piece: Piece): Int = CP_VALUES[piece.pieceType] ?: 0

    /** All pieces of [bySide] that attack [target]. */
    fun attackers(board: Board, target: Square, bySide: Side): List<Square> {
        val out = ArrayList<Square>(4)
        val tr = sqRank(target)
        val tf = sqFile(target)

        // Pawns
        val pawnRank = if (bySide == Side.WHITE) tr - 1 else tr + 1
        if (pawnRank in 0..7) {
            for (df in intArrayOf(-1, 1)) {
                val f = tf + df
                if (f in 0..7) {
                    val s = square(pawnRank, f)
                    val p = board.getPiece(s)
                    if (p.pieceSide == bySide && p.pieceType == PieceType.PAWN) out.add(s)
                }
            }
        }
        // Knights
        for (d in KNIGHT_D) {
            val r = tr + d[0]; val f = tf + d[1]
            if (r in 0..7 && f in 0..7) {
                val s = square(r, f); val p = board.getPiece(s)
                if (p.pieceSide == bySide && p.pieceType == PieceType.KNIGHT) out.add(s)
            }
        }
        // King
        for (d in KING_D) {
            val r = tr + d[0]; val f = tf + d[1]
            if (r in 0..7 && f in 0..7) {
                val s = square(r, f); val p = board.getPiece(s)
                if (p.pieceSide == bySide && p.pieceType == PieceType.KING) out.add(s)
            }
        }
        // Sliding pieces
        for (dirs in arrayOf(ROOK_DIRS, BISHOP_DIRS)) {
            val straight = dirs === ROOK_DIRS
            for (d in dirs) {
                var r = tr + d[0]; var f = tf + d[1]
                while (r in 0..7 && f in 0..7) {
                    val s = square(r, f); val p = board.getPiece(s)
                    if (p != Piece.NONE) {
                        if (p.pieceSide == bySide) {
                            val type = p.pieceType
                            if ((straight && (type == PieceType.ROOK || type == PieceType.QUEEN)) ||
                                (!straight && (type == PieceType.BISHOP || type == PieceType.QUEEN))
                            ) out.add(s)
                        }
                        break
                    }
                    r += d[0]; f += d[1]
                }
            }
        }
        return out
    }

    fun getHangingSquares(board: Board, color: Side): List<Square> {
        val opp = color.flip()
        val hanging = ArrayList<Square>()
        for (i in 0 until 64) {
            val sq = Square.squareAt(i)
            val piece = board.getPiece(sq)
            if (piece == Piece.NONE || piece.pieceSide != color || piece.pieceType == PieceType.KING) continue
            val atk = attackers(board, sq, opp)
            if (atk.isEmpty()) continue
            val def = attackers(board, sq, color)
            val myVal = pieceValue(piece)
            val minAtk = atk.minOf { pieceValue(board.getPiece(it)) }
            if (def.isEmpty() || minAtk < myVal) hanging.add(sq)
        }
        return hanging
    }

    fun findMateIn1(board: Board): Move? {
        val b = board.clone()
        val moves = b.legalMoves().toList()
        for (m in moves) {
            b.doMove(m)
            val mate = b.isMated
            b.undoMove()
            if (mate) return m
        }
        return null
    }

    fun allowsMateIn1(board: Board, move: Move): Boolean {
        val b = board.clone()
        b.doMove(move)
        val res = findMateIn1(b) != null
        b.undoMove()
        return res
    }

    fun findMateIn2(board: Board, maxChecks: Int = 12): Move? {
        val b = board.clone()
        val moves = b.legalMoves().toList()
        var checked = 0
        for (m in moves) {
            b.doMove(m)
            if (b.isMated) { b.undoMove(); return m }
            val givesCheck = b.isKingAttacked
            if (!givesCheck || b.isDraw || b.isStaleMate) { b.undoMove(); continue }
            checked++
            if (checked > maxChecks) { b.undoMove(); break }
            val replies = b.legalMoves().toList()
            if (replies.isNotEmpty() && replies.size <= 12) {
                var allMate = true
                for (r in replies) {
                    b.doMove(r)
                    val hasMate = findMateIn1(b) != null
                    b.undoMove()
                    if (!hasMate) { allMate = false; break }
                }
                if (allMate) { b.undoMove(); return m }
            }
            b.undoMove()
        }
        return null
    }

    /**
     * Estimate material loss (in pawns) after [move]. >= 100 means the move allows
     * an immediate mate or hangs a queen/major piece for free.
     */
    fun estimateBlunderLoss(board: Board, move: Move): Double {
        var capVal = 0.0
        if (isCapture(board, move)) {
            capVal = if (isEnPassant(board, move)) 1.0 else pieceValue(board.getPiece(move.to)).toDouble()
        }
        val b = board.clone()
        b.doMove(move)
        if (b.isMated) return -100.0
        if (findMateIn1(b) != null) return 100.0

        val opp = b.sideToMove
        val us = opp.flip()
        var maxThreat = 0.0

        if (b.isKingAttacked) {
            // Opponent is in check: evaluate captures they can make while responding.
            for (r in b.legalMoves().toList()) {
                if (!isCapture(b, r)) continue
                val target = b.getPiece(r.to)
                if (target != Piece.NONE && target.pieceSide == us) {
                    val tVal = pieceValue(target).toDouble()
                    val atkVal = pieceValue(b.getPiece(r.from)).toDouble()
                    val loss = if (attackers(b, r.to, us).isNotEmpty()) tVal - atkVal else tVal
                    if (loss > maxThreat) maxThreat = loss
                }
            }
        } else {
            for (i in 0 until 64) {
                val sq = Square.squareAt(i)
                val piece = b.getPiece(sq)
                if (piece == Piece.NONE || piece.pieceSide != us || piece.pieceType == PieceType.KING) continue
                val atk = attackers(b, sq, opp)
                if (atk.isEmpty()) continue
                val myVal = pieceValue(piece).toDouble()
                val def = attackers(b, sq, us)
                if (def.isEmpty()) {
                    if (myVal > maxThreat) maxThreat = myVal
                } else {
                    val minAtk = atk.minOf { pieceValue(b.getPiece(it)).toDouble() }
                    if (minAtk < myVal) maxThreat = max(maxThreat, myVal - minAtk)
                }
            }
        }
        return max(0.0, maxThreat - capVal)
    }

    // ---------------------------------------------------------------------
    // Quiescence / tactical evaluation (centipawns, from side-to-move POV)
    // ---------------------------------------------------------------------
    fun materialCp(board: Board): Int {
        var score = 0
        val side = board.sideToMove
        for (i in 0 until 64) {
            val p = board.getPiece(Square.squareAt(i))
            if (p == Piece.NONE) continue
            val v = pieceCp(p)
            score += if (p.pieceSide == side) v else -v
        }
        return score
    }

    private fun capturePriority(board: Board, move: Move): Int {
        var score = 0
        if (move.promotion != Piece.NONE) score += CP_VALUES[move.promotion.pieceType] ?: 900
        if (isCapture(board, move)) {
            val victim = if (isEnPassant(board, move)) 100 else pieceCp(board.getPiece(move.to))
            val attacker = pieceCp(board.getPiece(move.from)).coerceAtLeast(100)
            score += victim * 10 - attacker
        }
        return score
    }

    private fun qsearch(board: Board, alphaIn: Int, beta: Int, depth: Int): Int {
        if (board.isMated) return -9900 - depth * 10
        if (board.isStaleMate || board.isInsufficientMaterial) return 0
        var alpha = alphaIn
        val inCheck = board.isKingAttacked
        val moves: List<Move>
        if (!inCheck) {
            val stand = materialCp(board)
            if (depth <= 0) return stand
            if (stand >= beta) return beta
            if (stand > alpha) alpha = stand
            moves = board.legalMoves().let { all ->
                all.asSequence().filter { isCapture(board, it) || isPromotion(it) }
                    .sortedByDescending { capturePriority(board, it) }.take(8).toList()
            }
        } else {
            if (depth <= 0) return materialCp(board)
            moves = board.legalMoves().sortedByDescending { capturePriority(board, it) }.take(10)
        }
        for (mv in moves) {
            board.doMove(mv)
            val sc = -qsearch(board, -beta, -alpha, depth - 1)
            board.undoMove()
            if (sc >= beta) return beta
            if (sc > alpha) alpha = sc
        }
        return alpha
    }

    fun tacticalEvalCp(board: Board, depth: Int = 4): Int {
        val b = board.clone()
        return qsearch(b, -10000, 10000, depth)
    }

    fun findBestTacticalReply(board: Board): Pair<Move?, Int> {
        val b = board.clone()
        findMateIn1(b)?.let { return it to 9900 }
        val cands = b.legalMoves().filter { isCapture(b, it) || isPromotion(it) }
            .sortedByDescending { capturePriority(b, it) }.take(10)
        if (cands.isEmpty()) return null to materialCp(b)
        var bestMove: Move? = null
        var bestScore = -10000
        for (mv in cands) {
            b.doMove(mv)
            val sc = -qsearch(b, -10000, 10000, 3)
            b.undoMove()
            if (sc > bestScore) { bestScore = sc; bestMove = mv }
        }
        return bestMove to bestScore
    }

    fun isTacticalSacrifice(boardBefore: Board, boardAfter: Board, move: Move): Boolean {
        val piece = boardBefore.getPiece(move.from)
        if (piece == Piece.NONE || piece.pieceType == PieceType.PAWN || piece.pieceType == PieceType.KING) return false
        val mover = boardBefore.sideToMove
        val opp = mover.flip()
        val atk = attackers(boardAfter, move.to, opp)
        if (atk.isEmpty()) return false
        val myVal = pieceValue(piece)
        var capVal = 0
        if (isCapture(boardBefore, move)) {
            capVal = if (isEnPassant(boardBefore, move)) 1 else pieceValue(boardBefore.getPiece(move.to))
        }
        if (capVal >= myVal) return false
        val def = attackers(boardAfter, move.to, mover)
        val minAtk = atk.minOf { pieceValue(boardAfter.getPiece(it)) }
        return def.isEmpty() || minAtk < myVal
    }

    fun isGameOver(board: Board): Boolean = board.isMated || board.isDraw || board.isStaleMate

    fun isCheckmate(board: Board): Boolean = board.isMated

    fun findMoveByUci(board: Board, uci: String): Move? {
        val target = uci.lowercase()
        return board.legalMoves().firstOrNull { uci(it) == target }
    }

    fun positionKey(board: Board): String {
        val parts = board.fen.split(" ")
        return parts.take(4).joinToString(" ")
    }

    fun openingKey(board: Board): String = buildString {
        append(board.fen.substringBefore(" "))
        append(' ')
        append(if (board.sideToMove == Side.WHITE) 'w' else 'b')
    }
}
