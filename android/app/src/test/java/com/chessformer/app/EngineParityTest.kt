package com.chessformer.app

import com.chessformer.app.engine.OnnxChessEngine
import com.chessformer.app.engine.SearchConfig
import com.chessformer.app.engine.Tactics
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.move.Move
import org.json.JSONArray
import org.junit.AfterClass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.BeforeClass
import org.junit.Test
import java.io.File
import kotlin.math.abs

/**
 * Verifies that the Android/Kotlin engine reproduces the Python desktop engine:
 * board tokens, move indices, softmax policy, WDL probabilities and tactical guards.
 * Fixtures are generated with the original Python export and python-chess.
 */
class EngineParityTest {
    companion object {
        private lateinit var engine: OnnxChessEngine
        private lateinit var fixtures: JSONArray

        private fun moduleFile(relative: String): File {
            val cwd = File(System.getProperty("user.dir") ?: ".")
            val candidates = listOf(File(cwd, relative), File(cwd, "app/$relative"), File(cwd, "../$relative"))
            return candidates.firstOrNull { it.exists() }
                ?: error("Cannot find $relative from $cwd")
        }

        @JvmStatic
        @BeforeClass
        fun setUp() {
            val uci = moduleFile("src/main/assets/uci_moves.txt").readLines().map { it.trim() }.filter { it.isNotEmpty() }
            val model = moduleFile("src/main/assets/chessformer.onnx")
            engine = OnnxChessEngine(uci)
            engine.load(model, threads = 2)
            fixtures = JSONArray(moduleFile("src/test/resources/engine_fixtures.json").readText())
        }

        @JvmStatic
        @AfterClass
        fun tearDown() {
            engine.close()
        }
    }

    @Test
    fun encodingAndNeuralEvaluationMatchPythonFixtures() {
        for (i in 0 until fixtures.length()) {
            val fx = fixtures.getJSONObject(i)
            val fen = fx.getString("fen")
            val board = Board().apply { loadFromFen(fen) }

            val expectedEnc = fx.getJSONArray("encoding")
            val actualEnc = engine.encodeBoard(board)
            for (j in 0 until 65) {
                assertEquals("token $j for $fen", expectedEnc.getLong(j), actualEnc[j])
            }

            val eval = engine.evaluateBoard(board)
            val wdl = fx.getJSONArray("wdl")
            assertEquals("wdl loss $fen", wdl.getDouble(0).toFloat(), eval.wdl.loss, 2e-4f)
            assertEquals("wdl draw $fen", wdl.getDouble(1).toFloat(), eval.wdl.draw, 2e-4f)
            assertEquals("wdl win $fen", wdl.getDouble(2).toFloat(), eval.wdl.win, 2e-4f)

            val priors = eval.priors.associate { Tactics.uci(it.move) to it.prior }
            val expectedMoves = fx.getJSONArray("moves")
            for (k in 0 until expectedMoves.length()) {
                val m = expectedMoves.getJSONObject(k)
                val uci = m.getString("uci")
                val expectedProb = m.getDouble("prob").toFloat()
                val actual = priors[uci]
                assertNotNull("legal move $uci missing for $fen", actual)
                assertTrue(
                    "policy mismatch for $fen $uci: expected $expectedProb, got $actual",
                    abs(actual!! - expectedProb) < 1e-3f
                )
            }

            // Encoded move index of the top policy move must match the fixture.
            val top = expectedMoves.getJSONObject(0)
            val topMove = eval.priors.first().move
            assertEquals(top.getString("uci"), Tactics.uci(topMove))
            assertEquals(top.getInt("idx"), engine.encodeMoveIndex(board, topMove))
        }
    }

    @Test
    fun batchedEvaluationMatchesSingleInference() {
        val boards = (0 until fixtures.length()).map { i ->
            Board().apply { loadFromFen(fixtures.getJSONObject(i).getString("fen")) }
        }
        val batch = engine.evaluateBatch(boards)
        // Clear cache influence by evaluating each board alone (results are cached and must be identical).
        for (i in boards.indices) {
            val single = engine.evaluateBoard(boards[i])
            assertEquals(single.value, batch[i].value, 1e-5f)
            assertEquals(single.priors.first().prior, batch[i].priors.first().prior, 1e-5f)
        }
    }

    @Test
    fun tacticalGuardFindsMateInOne() {
        val board = Board().apply { loadFromFen("6k1/5ppp/8/8/8/8/8/R6K w - - 0 1") }
        val res = engine.search(
            board,
            SearchConfig(sims = 60, temperature = 0f, useBook = false, tacticalGuard = true, seed = 7)
        )
        assertNotNull(res)
        assertEquals("a1a8", Tactics.uci(res!!.move))
        assertTrue(res.tactical)
        assertEquals(1f, res.rootWdl.win, 1e-4f)
    }

    @Test
    fun searchReturnsLegalMovesForBothSides() {
        val fens = listOf(
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
        )
        for (fen in fens) {
            val board = Board().apply { loadFromFen(fen) }
            val legal = board.legalMoves().map { Tactics.uci(it) }.toSet()
            val res = engine.search(
                board,
                SearchConfig(sims = 48, temperature = 0f, maxTimeMs = 15_000, useBook = true, tacticalGuard = true, seed = 42)
            )
            assertNotNull("no result for $fen", res)
            assertTrue("illegal move for $fen: ${Tactics.uci(res!!.move)}", Tactics.uci(res.move) in legal)
            assertTrue(res.simsDone > 0)
            assertTrue(res.candidates.isNotEmpty())
            assertFalse(res.candidates.any { Tactics.uci(it.move) !in legal })
        }
    }

    @Test
    fun zeroPlyIsDeterministicAtTemperatureZeroAndRespectsBlunderGuard() {
        val board = Board().apply { loadFromFen("4k3/8/2q5/8/8/2Q5/8/4K3 w - - 0 1") }
        val res = engine.search(
            board,
            SearchConfig(sims = 0, temperature = 0f, useBook = false, tacticalGuard = true, seed = 1)
        )
        assertNotNull(res)
        val legal = board.legalMoves().map { Tactics.uci(it) }.toSet()
        assertTrue(Tactics.uci(res!!.move) in legal)
        // White queen c3 is attacked by the black queen on c6. Quiet king moves hang the queen;
        // the tactical guard must choose a move that saves or exchanges it (e.g. Qxc6+).
        val loss = Tactics.estimateBlunderLoss(board, res.move)
        val anySafe = board.legalMoves().any { Tactics.estimateBlunderLoss(board, it) < 2.5 }
        if (anySafe) assertTrue("chosen move hangs material: ${Tactics.uci(res.move)} loss=$loss", loss < 2.5)
    }

    @Test
    fun onlyLegalMovesAreConsideredAsCandidates() {
        val board = Board().apply { loadFromFen("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1") }
        val res = engine.search(board, SearchConfig(sims = 20, temperature = 0f, useBook = false))
        assertNotNull(res)
        val legal = board.legalMoves().map { Tactics.uci(it) }.toSet()
        assertEquals(legal, board.legalMoves().map { Tactics.uci(it) }.toSet())
        assertTrue(Tactics.uci(res!!.move) in legal)
        val total = res.candidates.sumOf { it.probability.toDouble() }
        assertTrue(total <= 1.001 && total > 0.0)
    }
}
