package com.chessformer.app.game

import com.chessformer.app.analysis.MoveBadge
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move

enum class Difficulty(
    val title: String,
    val subtitle: String,
    val sims: Int,
    val temperature: Float,
    val maxTimeMs: Long
) {
    NOVICE("Новичок", "0-ply · интуиция", 0, 0.85f, 2_500L),
    AMATEUR("Любитель", "0-ply · точнее", 0, 0.15f, 2_500L),
    CLUB("Средний", "MCTS 60", 60, 0.12f, 5_000L),
    STRONG("Сильный", "MCTS 180", 180, 0.08f, 9_000L),
    EXPERT("Эксперт", "MCTS 400", 400, 0.05f, 15_000L);

    companion object {
        fun fromIndex(index: Int): Difficulty = entries[index.coerceIn(0, entries.lastIndex)]
    }
}

data class BoardTheme(
    val name: String,
    val light: Long,
    val dark: Long,
    val coordOnLight: Long,
    val coordOnDark: Long
)

val BOARD_THEMES = listOf(
    BoardTheme("Chess.com Зелёная", 0xFFEBECD0, 0xFF739552, 0xFF739552, 0xFFEBECD0),
    BoardTheme("Турнирный Орех", 0xFFF0D9B5, 0xFFB58863, 0xFFB58863, 0xFFF0D9B5),
    BoardTheme("Ледяной Сланец", 0xFFDEE3E6, 0xFF788A99, 0xFF788A99, 0xFFDEE3E6),
    BoardTheme("Ночной Графит", 0xFF9AA5B1, 0xFF4B5563, 0xFF374151, 0xFFCBD5E1)
)

data class Settings(
    val playerSide: Side = Side.WHITE,
    val difficultyIndex: Int = Difficulty.CLUB.ordinal,
    val themeIndex: Int = 0,
    val soundEnabled: Boolean = true,
    val coachEnabled: Boolean = true,
    val radarEnabled: Boolean = true,
    val arrowsEnabled: Boolean = true,
    val bookEnabled: Boolean = true
) {
    val difficulty: Difficulty get() = Difficulty.fromIndex(difficultyIndex)
    val theme: BoardTheme get() = BOARD_THEMES[themeIndex.coerceIn(0, BOARD_THEMES.lastIndex)]
}

data class MoveRecord(
    val move: Move,
    val san: String,
    val ru: String,
    val fenAfter: String,
    val evalWhite: Float,
    val badge: MoveBadge?,
    val opening: String
)

data class Arrow(
    val from: Square,
    val to: Square,
    val color: Long,
    val alpha: Float = 0.8f
)

data class PromotionRequest(val from: Square, val to: Square)

enum class EngineStatus { LOADING, READY, ERROR }
enum class BusyKind { ANALYZING, THINKING, HINT }

data class UiState(
    val settings: Settings = Settings(),
    val positionFen: String = START_FEN,
    val liveFen: String = START_FEN,
    val history: List<MoveRecord> = emptyList(),
    val viewPly: Int = 0,
    val playerSide: Side = Side.WHITE,
    val flipped: Boolean = false,
    val engineStatus: EngineStatus = EngineStatus.LOADING,
    val engineError: String? = null,
    val busy: BusyKind? = null,
    val selectedSquare: Square? = null,
    val legalTargets: Set<Square> = emptySet(),
    val arrows: List<Arrow> = emptyList(),
    val hangingSquares: List<Square> = emptyList(),
    val evalWhite: Float = 0.5f,
    val coachTitle: String = "ChessFormer",
    val coachText: String = "Загружаю нейросеть и готовлю доску…",
    val coachPv: String = "",
    val pausedOnBlunder: Boolean = false,
    val promotion: PromotionRequest? = null,
    val gameOver: Boolean = false,
    val resultText: String? = null
) {
    val isReview: Boolean get() = viewPly != history.size
    val displayLastMove: Move? get() = if (viewPly > 0) history.getOrNull(viewPly - 1)?.move else null
    val displayBadge: MoveBadge? get() = if (viewPly > 0) history.getOrNull(viewPly - 1)?.badge else null
    val currentOpening: String
        get() = (0 until viewPly).mapNotNull { history.getOrNull(it)?.opening }.lastOrNull { it.isNotEmpty() } ?: ""
    val canInteract: Boolean
        get() = engineStatus == EngineStatus.READY && !isReview && busy == null && !pausedOnBlunder &&
            !gameOver && promotion == null
}

const val START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

/** All user actions the UI can trigger; implemented by GameViewModel and easy to fake in previews/tests. */
interface GameActions {
    fun newGame()
    fun updateSettings(settings: Settings)
    fun flipBoard()
    fun tapSquare(sq: Square)
    fun dragDrop(from: Square, to: Square)
    fun choosePromotion(type: PieceType)
    fun dismissPromotion()
    fun undoMove()
    fun requestHint()
    fun continueAfterBlunder()
    fun retryEngine()
    fun goToPly(ply: Int)
    fun navFirst()
    fun navPrev()
    fun navNext()
    fun navLast()
    fun pgnText(): String?
    fun fenText(): String
    fun notify(message: String)
}
