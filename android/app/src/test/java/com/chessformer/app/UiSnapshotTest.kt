package com.chessformer.app

import app.cash.paparazzi.DeviceConfig
import app.cash.paparazzi.Paparazzi
import com.chessformer.app.analysis.MoveAnalyzer
import com.chessformer.app.analysis.MoveBadge
import com.chessformer.app.engine.Tactics
import com.chessformer.app.game.Arrow
import com.chessformer.app.game.EngineStatus
import com.chessformer.app.game.GameActions
import com.chessformer.app.game.MoveRecord
import com.chessformer.app.game.Notation
import com.chessformer.app.game.Settings
import com.chessformer.app.game.UiState
import com.chessformer.app.ui.ChessFormerContent
import com.chessformer.app.ui.theme.ChessFormerTheme
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import org.junit.Rule
import org.junit.Test

class UiSnapshotTest {
    @get:Rule
    val paparazzi = Paparazzi(
        deviceConfig = DeviceConfig.PIXEL_5.copy(softButtons = false),
        theme = "android:Theme.Material.NoActionBar"
    )

    @Test
    fun phonePortraitMidgame() {
        paparazzi.snapshot {
            ChessFormerTheme {
                ChessFormerContent(sampleState(), NoopActions)
            }
        }
    }

    @Test
    fun phonePortraitBlunderPause() {
        val base = sampleState()
        val blunderState = base.copy(
            pausedOnBlunder = true,
            busy = null,
            coachTitle = "Зевок: Кf6-g4 ??",
            coachText = "После этого хода соперник ставит мат в 1 ход. Соперник может ответить Фd8-h4.",
            coachPv = "Потеря оценки: 0.74 · оценка белых 91%",
            arrows = listOf(
                Arrow(Square.C1, Square.G5, 0xFF81B64C, 0.85f),
                Arrow(Square.D8, Square.H4, 0xFFEF4444, 0.9f)
            )
        )
        paparazzi.snapshot {
            ChessFormerTheme {
                ChessFormerContent(blunderState, NoopActions)
            }
        }
    }

    companion object {
        fun sampleState(): UiState {
            val moves = listOf("e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "c2c3", "g8f6")
            val evals = listOf(0.54f, 0.52f, 0.56f, 0.55f, 0.60f, 0.58f, 0.61f, 0.63f)
            val badges = listOf<MoveBadge?>(
                MoveAnalyzer.BADGE_BOOK, MoveAnalyzer.BADGE_BOOK, MoveAnalyzer.BADGE_BOOK, MoveAnalyzer.BADGE_BOOK,
                MoveAnalyzer.BADGE_BEST, MoveAnalyzer.BADGE_GOOD, MoveAnalyzer.BADGE_GOOD, MoveAnalyzer.BADGE_BEST
            )
            val openings = listOf("", "Открытый дебют", "Открытый дебют", "Открытый дебют", "Итальянская партия", "Итальянская партия", "Итальянская партия", "Итальянская партия")
            val b = Board()
            val history = ArrayList<MoveRecord>()
            for (i in moves.indices) {
                val before = b.clone()
                val mv = Tactics.findMoveByUci(b, moves[i])!!
                b.doMove(mv)
                history.add(
                    MoveRecord(
                        move = mv, san = Notation.san(before, mv), ru = Notation.russian(before, mv),
                        fenAfter = b.fen, evalWhite = evals[i], badge = badges[i], opening = openings[i]
                    )
                )
            }
            return UiState(
                settings = Settings(playerSide = Side.WHITE, difficultyIndex = 3, themeIndex = 0),
                positionFen = b.fen, liveFen = b.fen,
                history = history, viewPly = history.size,
                playerSide = Side.WHITE, flipped = false,
                engineStatus = EngineStatus.READY,
                busy = null,
                evalWhite = 0.63f,
                arrows = listOf(
                    Arrow(Square.G8, Square.F6, 0xFF81B64C, 0.80f),
                    Arrow(Square.F8, Square.C5, 0xFF38BDF8, 0.40f),
                    Arrow(Square.D7, Square.D5, 0xFF38BDF8, 0.40f)
                ),
                hangingSquares = Tactics.getHangingSquares(b, Side.WHITE).filter { it == Square.B4 } + listOf(Square.C4),
                coachTitle = "ChessFormer: Кg8-f6 ★ Лучший (420 мс)",
                coachText = "Дебют: «Итальянская партия». Точное попадание в замысел нейросети.",
                coachPv = "ИИ: победа 44% · ничья 38% · поражение 18% · 180 узлов за 420 мс"
            )
        }

        fun sampleReviewState(): UiState {
            val s = sampleState()
            return s.copy(
                viewPly = 4,
                positionFen = s.history[3].fenAfter,
                evalWhite = s.history[3].evalWhite,
                arrows = emptyList(), hangingSquares = emptyList(),
                coachTitle = "Ваш ход: Сf1-c4 ★ Лучший",
                coachText = "Дебют: «Итальянская партия». Точное попадание в замысел нейросети.",
                coachPv = "Оценка белых: 60%"
            )
        }
    }
}

object NoopActions : GameActions {
    override fun newGame() {}
    override fun updateSettings(settings: Settings) {}
    override fun flipBoard() {}
    override fun tapSquare(sq: Square) {}
    override fun dragDrop(from: Square, to: Square) {}
    override fun choosePromotion(type: PieceType) {}
    override fun dismissPromotion() {}
    override fun undoMove() {}
    override fun requestHint() {}
    override fun continueAfterBlunder() {}
    override fun retryEngine() {}
    override fun goToPly(ply: Int) {}
    override fun navFirst() {}
    override fun navPrev() {}
    override fun navNext() {}
    override fun navLast() {}
    override fun pgnText(): String = "[Event \"ChessFormer Android\"]\n\n1. e4 e5 2. Nf3 Nc6 *"
    override fun fenText(): String = UiSnapshotTest.sampleState().positionFen
    override fun notify(message: String) {}
}
