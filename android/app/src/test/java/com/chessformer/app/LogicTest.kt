package com.chessformer.app

import com.chessformer.app.engine.OpeningData
import com.chessformer.app.engine.Tactics
import com.chessformer.app.game.Notation
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LogicTest {
    private fun board(fen: String) = Board().apply { loadFromFen(fen) }
    private fun play(board: Board, uci: String) {
        val mv = Tactics.findMoveByUci(board, uci)
        assertNotNull("move $uci must be legal in ${board.fen}", mv)
        board.doMove(mv)
    }

    @Test
    fun russianAndSanNotation() {
        val b = Board()
        val e4 = Tactics.findMoveByUci(b, "e2e4")!!
        assertEquals("e2-e4", Notation.russian(b, e4))
        assertEquals("e4", Notation.san(b, e4))

        val captureBoard = board("4k3/8/2n5/8/3P4/8/8/4K3 b - - 0 1")
        val capture = Tactics.findMoveByUci(captureBoard, "c6d4")!!
        assertEquals("Кc6xd4", Notation.russian(captureBoard, capture))
        assertEquals("Nxd4", Notation.san(captureBoard, capture))

        val castleBoard = board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        val oo = Tactics.findMoveByUci(castleBoard, "e1g1")!!
        assertEquals("0-0", Notation.russian(castleBoard, oo))
        assertEquals("O-O", Notation.san(castleBoard, oo))
        val ooo = Tactics.findMoveByUci(castleBoard, "e1c1")!!
        assertEquals("0-0-0", Notation.russian(castleBoard, ooo))
        assertEquals("O-O-O", Notation.san(castleBoard, ooo))
    }

    @Test
    fun promotionNotationAndMoveParsing() {
        val b = board("7k/P7/8/8/8/8/8/7K w - - 0 1")
        val promo = b.legalMoves().first { it.from == Square.A7 && it.to == Square.A8 && it.promotion.pieceType == PieceType.QUEEN }
        assertEquals("a7-a8=Ф", Notation.russian(b, promo))
        assertEquals("a8=Q+", Notation.san(b, promo))
        val parsed = Notation.moveFromUci("a7a8q")!!
        assertEquals(Square.A7, parsed.from)
        assertEquals(Square.A8, parsed.to)
        assertEquals(PieceType.QUEEN, parsed.promotion.pieceType)
    }

    @Test
    fun checkAndMateSuffixes() {
        val b = board("6k1/5ppp/8/8/8/8/8/R6K w - - 0 1")
        val mate = Tactics.findMoveByUci(b, "a1a8")!!
        assertEquals("Ra8#", Notation.san(b, mate))
        assertEquals("Лa1-a8", Notation.russian(b, mate))
    }

    @Test
    fun materialAndCaptures() {
        val b = board("rnbqkb1r/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        // Black is missing the g8 knight: White is +3 and has captured a black knight.
        val m = Notation.material(b)
        assertEquals(3, m.diff)
        assertEquals(listOf(Piece.BLACK_KNIGHT), m.capturedByWhite)
        assertTrue(m.capturedByBlack.isEmpty())
    }

    @Test
    fun attackersAndHangingRadar() {
        val b = board("4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1")
        val atk = Tactics.attackers(b, Square.E4, Side.BLACK)
        assertEquals(listOf(Square.D5), atk)
        val hanging = Tactics.getHangingSquares(b, Side.WHITE)
        assertTrue(hanging.contains(Square.E4))
    }

    @Test
    fun mateInOneAndBlunderLoss() {
        val mateBoard = board("6k1/5ppp/8/8/8/8/8/R6K w - - 0 1")
        assertEquals("a1a8", Tactics.findMateIn1(mateBoard)?.let { Tactics.uci(it) })
        val blunderBoard = board("4k3/8/2q5/8/8/2Q5/8/4K3 w - - 0 1")
        // Moving the king hangs the queen; trading queens Qxc6+ is safe.
        val kf1 = Tactics.findMoveByUci(blunderBoard, "e1f1")!!
        assertTrue(Tactics.estimateBlunderLoss(blunderBoard, kf1) >= 8.0)
        val trade = Tactics.findMoveByUci(blunderBoard, "c3c6")!!
        assertTrue(Tactics.estimateBlunderLoss(blunderBoard, trade) < 2.5)
    }

    @Test
    fun openingLookupDetectsSpanishAndClearsOutsideTheory() {
        val b = Board()
        play(b, "e2e4"); play(b, "e7e5"); play(b, "g1f3"); play(b, "b8c6"); play(b, "f1b5")
        val key = Tactics.openingKey(b)
        val name = OpeningData.openingNames[key]
        assertNotNull(name)
        assertTrue(name!!.contains("Испан", ignoreCase = true))
        // A random non-book position must not be reported as an opening.
        val odd = board("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")
        assertEquals(null, OpeningData.openingNames[Tactics.openingKey(odd)])
    }

    @Test
    fun openingBookHasStartPositionMoves() {
        val start = OpeningData.bookMoves["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w"]
        assertNotNull(start)
        assertTrue(start!!.containsAll(listOf("e2e4", "d2d4")))
    }

    @Test
    fun pgnContainsHeadersMovesAndResult() {
        val b = Board()
        val sans = ArrayList<String>()
        for (u in listOf("e2e4", "e7e5", "g1f3", "b8c6", "f1b5")) {
            val mv = Tactics.findMoveByUci(b, u)!!
            sans.add(Notation.san(b, mv))
            b.doMove(mv)
        }
        val pgn = Notation.pgn(sans, Side.WHITE, b)
        assertTrue(pgn.contains("[Event \"ChessFormer Android\"]"))
        assertTrue(pgn.contains("[White \"Player\"]"))
        assertTrue(pgn.contains("[Black \"ChessFormer AI\"]"))
        assertTrue(pgn.contains("1. e4 e5 2. Nf3 Nc6 3. Bb5"))
        assertTrue(pgn.trimEnd().endsWith("*"))
    }

    @Test
    fun gameOverDetection() {
        val realMate = board("R5k1/5ppp/8/8/8/8/8/7K b - - 0 1")
        assertTrue(Tactics.isGameOver(realMate))
        assertTrue(realMate.isMated)
        assertEquals("1-0", Notation.resultString(realMate))
        val stalemate = board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        assertTrue(Tactics.isGameOver(stalemate))
        assertEquals("1/2-1/2", Notation.resultString(stalemate))
        assertFalse(Tactics.isGameOver(Board()))
    }
}
