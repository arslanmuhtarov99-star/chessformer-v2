package com.chessformer.app.game

import com.chessformer.app.engine.Tactics
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class MaterialInfo(
    /** Black pieces captured by White. */
    val capturedByWhite: List<Piece>,
    /** White pieces captured by Black. */
    val capturedByBlack: List<Piece>,
    /** Positive = White is ahead in pawns. */
    val diff: Int
)

object Notation {
    private val pieceRu = mapOf(
        PieceType.KING to "Кр",
        PieceType.QUEEN to "Ф",
        PieceType.ROOK to "Л",
        PieceType.BISHOP to "С",
        PieceType.KNIGHT to "К",
        PieceType.PAWN to ""
    )

    /** Desktop notation: "Крe2-e4", "Сf1xc4", "e7-e8=Ф", "0-0". */
    fun russian(boardBefore: Board, move: Move): String {
        if (Tactics.isCastle(boardBefore, move)) {
            val file = Tactics.sqFile(move.to)
            return if (file == 6) "0-0" else "0-0-0"
        }
        val piece = boardBefore.getPiece(move.from)
        val prefix = pieceRu[piece.pieceType] ?: ""
        val sep = if (Tactics.isCapture(boardBefore, move)) "x" else "-"
        val sb = StringBuilder(prefix)
        sb.append(move.from.value().lowercase()).append(sep).append(move.to.value().lowercase())
        if (move.promotion != Piece.NONE) {
            sb.append('=').append(pieceRu[move.promotion.pieceType] ?: "Ф")
        }
        return sb.toString()
    }

    /** Standard algebraic notation for PGN. */
    fun san(boardBefore: Board, move: Move): String {
        if (Tactics.isCastle(boardBefore, move)) {
            val base = if (Tactics.sqFile(move.to) == 6) "O-O" else "O-O-O"
            return base + checkSuffix(boardBefore, move)
        }
        val piece = boardBefore.getPiece(move.from)
        val sb = StringBuilder()
        val isCapture = Tactics.isCapture(boardBefore, move)
        if (piece.pieceType == PieceType.PAWN) {
            if (isCapture) sb.append(('a' + Tactics.sqFile(move.from)))
            sb.append(move.to.value().lowercase())
            if (move.promotion != Piece.NONE) {
                sb.append('=').append('A' + promoLetter(move.promotion.pieceType).code - 'A'.code)
            }
        } else {
            sb.append(promoLetter(piece.pieceType))
            val rivals = boardBefore.legalMoves().filter {
                it.to == move.to && it.from != move.from && !Tactics.isCastle(boardBefore, it) &&
                    boardBefore.getPiece(it.from).pieceType == piece.pieceType
            }
            if (rivals.isNotEmpty()) {
                val sameFile = rivals.any { Tactics.sqFile(it.from) == Tactics.sqFile(move.from) }
                val sameRank = rivals.any { Tactics.sqRank(it.from) == Tactics.sqRank(move.from) }
                if (!sameFile) sb.append(('a' + Tactics.sqFile(move.from)))
                else if (!sameRank) sb.append(('1' + Tactics.sqRank(move.from)))
                else sb.append(move.from.value().lowercase())
            }
            if (isCapture) sb.append('x')
            sb.append(move.to.value().lowercase())
        }
        sb.append(checkSuffix(boardBefore, move))
        return sb.toString()
    }

    private fun promoLetter(type: PieceType): Char = when (type) {
        PieceType.QUEEN -> 'Q'
        PieceType.ROOK -> 'R'
        PieceType.BISHOP -> 'B'
        PieceType.KNIGHT -> 'N'
        else -> 'Q'
    }

    private fun checkSuffix(boardBefore: Board, move: Move): String {
        val after = boardBefore.clone()
        after.doMove(move)
        return when {
            after.isMated -> "#"
            after.isKingAttacked -> "+"
            else -> ""
        }
    }

    fun moveText(boardBefore: Board, move: Move): String = russian(boardBefore, move)

    fun resultString(board: Board): String = when {
        board.isMated -> if (board.sideToMove == Side.WHITE) "0-1" else "1-0"
        board.isDraw || board.isStaleMate -> "1/2-1/2"
        else -> "*"
    }

    fun material(board: Board): MaterialInfo {
        val counts = HashMap<Long, Int>()
        var whiteMat = 0
        var blackMat = 0
        for (side in listOf(Side.WHITE, Side.BLACK)) {
            for (type in listOf(PieceType.QUEEN, PieceType.ROOK, PieceType.BISHOP, PieceType.KNIGHT, PieceType.PAWN)) {
                counts[key(side, type)] = 0
            }
        }
        for (i in 0 until 64) {
            val p = board.getPiece(Square.squareAt(i))
            if (p == Piece.NONE || p.pieceType == PieceType.KING) continue
            counts[key(p.pieceSide, p.pieceType)] = (counts[key(p.pieceSide, p.pieceType)] ?: 0) + 1
            val v = Tactics.pieceValue(p)
            if (p.pieceSide == Side.WHITE) whiteMat += v else blackMat += v
        }
        val start = mapOf(
            PieceType.QUEEN to 1, PieceType.ROOK to 2, PieceType.BISHOP to 2,
            PieceType.KNIGHT to 2, PieceType.PAWN to 8
        )
        val order = listOf(PieceType.QUEEN, PieceType.ROOK, PieceType.BISHOP, PieceType.KNIGHT, PieceType.PAWN)
        val capByWhite = ArrayList<Piece>()
        val capByBlack = ArrayList<Piece>()
        for (type in order) {
            val missingBlack = ((start[type] ?: 0) - (counts[key(Side.BLACK, type)] ?: 0)).coerceAtLeast(0)
            val missingWhite = ((start[type] ?: 0) - (counts[key(Side.WHITE, type)] ?: 0)).coerceAtLeast(0)
            repeat(missingBlack) { capByWhite.add(pieceOf(Side.BLACK, type)) }
            repeat(missingWhite) { capByBlack.add(pieceOf(Side.WHITE, type)) }
        }
        return MaterialInfo(capByWhite, capByBlack, whiteMat - blackMat)
    }

    private fun key(side: Side, type: PieceType): Long = (side.ordinal.toLong() shl 8) or type.ordinal.toLong()

    private fun pieceOf(side: Side, type: PieceType): Piece = when (side) {
        Side.WHITE -> when (type) {
            PieceType.PAWN -> Piece.WHITE_PAWN
            PieceType.KNIGHT -> Piece.WHITE_KNIGHT
            PieceType.BISHOP -> Piece.WHITE_BISHOP
            PieceType.ROOK -> Piece.WHITE_ROOK
            PieceType.QUEEN -> Piece.WHITE_QUEEN
            else -> Piece.WHITE_KING
        }
        else -> when (type) {
            PieceType.PAWN -> Piece.BLACK_PAWN
            PieceType.KNIGHT -> Piece.BLACK_KNIGHT
            PieceType.BISHOP -> Piece.BLACK_BISHOP
            PieceType.ROOK -> Piece.BLACK_ROOK
            PieceType.QUEEN -> Piece.BLACK_QUEEN
            else -> Piece.BLACK_KING
        }
    }

    fun pieceDrawableName(piece: Piece): String {
        val side = if (piece.pieceSide == Side.WHITE) "w" else "b"
        val letter = when (piece.pieceType) {
            PieceType.PAWN -> "p"
            PieceType.KNIGHT -> "n"
            PieceType.BISHOP -> "b"
            PieceType.ROOK -> "r"
            PieceType.QUEEN -> "q"
            else -> "k"
        }
        return "piece_$side$letter"
    }

    fun pgn(
        sans: List<String>,
        playerSide: Side,
        finalBoard: Board
    ): String {
        val result = resultString(finalBoard)
        val whiteName = if (playerSide == Side.WHITE) "Player" else "ChessFormer AI"
        val blackName = if (playerSide == Side.BLACK) "Player" else "ChessFormer AI"
        val date = SimpleDateFormat("yyyy.MM.dd", Locale.US).format(Date())
        val sb = StringBuilder()
        sb.append("[Event \"ChessFormer Android\"]\n")
        sb.append("[Site \"Local\"]\n")
        sb.append("[Date \"$date\"]\n")
        sb.append("[Round \"-\"]\n")
        sb.append("[White \"$whiteName\"]\n")
        sb.append("[Black \"$blackName\"]\n")
        sb.append("[Result \"$result\"]\n\n")
        var lineLen = 0
        for (i in sans.indices) {
            val token = if (i % 2 == 0) "${i / 2 + 1}. ${sans[i]}" else sans[i]
            if (lineLen > 0 && lineLen + token.length + 1 > 80) {
                sb.append('\n'); lineLen = 0
            } else if (lineLen > 0) {
                sb.append(' '); lineLen += 1
            }
            sb.append(token); lineLen += token.length
        }
        if (lineLen > 0) sb.append(' ')
        sb.append(result).append('\n')
        return sb.toString()
    }

    fun capturedAdvantageText(adv: Int): String = if (adv > 0) "+$adv" else ""

    /** Parse a UCI string back into a chesslib move. Promotion defaults to a white piece. */
    fun moveFromUci(uci: String): Move? {
        if (uci.length < 4) return null
        val f1 = uci[0] - 'a'; val r1 = uci[1] - '1'
        val f2 = uci[2] - 'a'; val r2 = uci[3] - '1'
        if (f1 !in 0..7 || r1 !in 0..7 || f2 !in 0..7 || r2 !in 0..7) return null
        val from = Square.squareAt(r1 * 8 + f1)
        val to = Square.squareAt(r2 * 8 + f2)
        if (uci.length < 5) return Move(from, to)
        val promo = when (uci[4].lowercaseChar()) {
            'q' -> Piece.WHITE_QUEEN
            'r' -> Piece.WHITE_ROOK
            'b' -> Piece.WHITE_BISHOP
            'n' -> Piece.WHITE_KNIGHT
            else -> return Move(from, to)
        }
        return Move(from, to, promo)
    }
}
