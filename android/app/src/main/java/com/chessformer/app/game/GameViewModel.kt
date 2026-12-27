package com.chessformer.app.game

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.chessformer.app.analysis.AnalysisResult
import com.chessformer.app.analysis.MoveAnalyzer
import com.chessformer.app.data.SavedGame
import com.chessformer.app.data.SettingsStore
import com.chessformer.app.engine.OnnxChessEngine
import com.chessformer.app.engine.SearchConfig
import com.chessformer.app.engine.SearchResult
import com.chessformer.app.engine.Tactics
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import kotlin.math.roundToInt

sealed interface UiEvent {
    data class PlaySound(val kind: String) : UiEvent
    data class Message(val text: String) : UiEvent
}

class GameViewModel(application: Application) : AndroidViewModel(application), GameActions {
    private val store = SettingsStore(application)
    private val _state = MutableStateFlow(UiState())
    val state = _state.asStateFlow()
    private val _events = MutableSharedFlow<UiEvent>(extraBufferCapacity = 16)
    val events = _events.asSharedFlow()

    @Volatile
    private var engine: OnnxChessEngine? = null
    @Volatile
    private var engineReady = false
    private var gameBoard: Board = Board()
    private var gamePlayerSide: Side = Side.WHITE
    @Volatile
    private var generation: Int = 0
    private var loadToken: Int = 0
    private var loadJob: Job? = null
    private var analysisJob: Job? = null
    private var botJob: Job? = null
    private var hintJob: Job? = null
    private val engineDispatcher = Dispatchers.Default.limitedParallelism(1)

    private var liveArrows: List<Arrow> = emptyList()
    private var liveHanging: List<Square> = emptyList()

    private class BotOutcome(val search: SearchResult, val analysis: AnalysisResult)

    init {
        val settings = store.loadSettings()
        val saved = store.loadGame()
        var restored: SavedGame? = null
        if (saved != null && saved.records.isNotEmpty()) {
            val parsedBoard = runCatching { boardFromFen(saved.records.last().fenAfter) }.getOrNull()
            if (parsedBoard != null) {
                restored = saved
                gamePlayerSide = saved.playerSide
                gameBoard = parsedBoard
            } else {
                store.clearGame()
            }
        }
        if (restored == null) {
            gamePlayerSide = settings.playerSide
            gameBoard = Board()
        }
        val initialHistory = restored?.records ?: emptyList()
        val initialFen = if (initialHistory.isEmpty()) START_FEN else initialHistory.last().fenAfter
        val initialBoard = gameBoard.clone()
        liveArrows = emptyList()
        liveHanging = if (settings.radarEnabled) Tactics.getHangingSquares(initialBoard, gamePlayerSide) else emptyList()
        val gameOver = Tactics.isGameOver(initialBoard)
        _state.value = UiState(
            settings = settings,
            positionFen = initialFen,
            liveFen = initialFen,
            history = initialHistory,
            viewPly = initialHistory.size,
            playerSide = gamePlayerSide,
            flipped = restored?.flipped ?: (gamePlayerSide == Side.BLACK),
            evalWhite = initialHistory.lastOrNull()?.evalWhite ?: 0.5f,
            arrows = emptyList(),
            hangingSquares = if (gameOver) emptyList() else liveHanging,
            coachTitle = "Загрузка ChessFormer…",
            coachText = "Первый запуск может занять несколько секунд: нейросеть копируется и загружается в память.",
            coachPv = "",
            gameOver = gameOver,
            resultText = if (gameOver) Notation.resultString(initialBoard) else null
        )
        loadEngineAsync()
    }

    // ---------------------------------------------------------------------
    // Engine loading
    // ---------------------------------------------------------------------

    private fun loadEngineAsync() {
        val token = ++loadToken
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            try {
                val loaded = withContext(Dispatchers.IO) { buildEngine() }
                if (token != loadToken) {
                    loaded.close()
                    return@launch
                }
                engine?.close()
                engine = loaded
                engineReady = true
                _state.update { it.copy(engineStatus = EngineStatus.READY, engineError = null) }
                onEngineReady()
            } catch (t: Throwable) {
                if (token != loadToken) return@launch
                engineReady = false
                _state.update {
                    it.copy(
                        engineStatus = EngineStatus.ERROR,
                        engineError = t.message ?: t.javaClass.simpleName,
                        coachTitle = "Не удалось загрузить нейросеть",
                        coachText = "Проверьте целостность APK и попробуйте ещё раз. Модель не запущена, чтобы не играть случайными ходами.",
                        coachPv = ""
                    )
                }
            }
        }
    }

    private fun buildEngine(): OnnxChessEngine {
        val app = getApplication<Application>()
        val uciLines = app.assets.open("uci_moves.txt").bufferedReader().use { it.readLines() }
            .map { it.trim() }.filter { it.isNotEmpty() }
        require(uciLines.size == 1880) { "uci_moves.txt повреждён: ${uciLines.size} ходов вместо 1880" }
        val modelFile = File(app.filesDir, "chessformer_batch_v1.onnx")
        if (!modelFile.exists() || modelFile.length() < 50_000_000L) {
            val tmp = File(app.filesDir, "chessformer_batch_v1.onnx.tmp")
            if (tmp.exists()) tmp.delete()
            app.assets.open("chessformer.onnx").use { input ->
                tmp.outputStream().use { output -> input.copyTo(output, 256 * 1024) }
            }
            if (!tmp.renameTo(modelFile)) {
                tmp.copyTo(modelFile, overwrite = true)
                tmp.delete()
            }
        }
        require(modelFile.length() > 50_000_000L) { "Файл модели скопирован не полностью" }
        val threads = Runtime.getRuntime().availableProcessors().coerceIn(2, 4)
        return OnnxChessEngine(uciLines).also { it.load(modelFile, threads) }
    }

    private fun onEngineReady() {
        val s = _state.value
        if (s.gameOver) {
            val winnerWon = gameBoard.isMated
            _state.update {
                it.copy(
                    coachTitle = if (winnerWon) "Мат! Победа: ${if (gameBoard.sideToMove == Side.WHITE) "Чёрные" else "Белые"}" else "Ничья",
                    coachText = "Партия завершена (${Notation.resultString(gameBoard)}). Нажмите «Новая партия», чтобы сыграть ещё раз.",
                    coachPv = "Результат: ${Notation.resultString(gameBoard)}"
                )
            }
            return
        }
        val gen = generation
        if (gameBoard.sideToMove != gamePlayerSide) {
            triggerBotMove(gen)
        } else {
            _state.update {
                it.copy(
                    coachTitle = if (historyIsEmpty(it)) "Ваш ход" else "Партия восстановлена",
                    coachText = welcomeText(gamePlayerSide, historyIsEmpty(it)),
                    coachPv = ""
                )
            }
        }
    }

    private fun historyIsEmpty(s: UiState): Boolean = s.history.isEmpty()

    private fun welcomeText(side: Side, fresh: Boolean): String = when {
        side == Side.WHITE && fresh -> "Вы играете белыми. Тяните фигуру или нажмите на неё, чтобы сделать ход."
        side == Side.WHITE -> "Ваш ход. Партия восстановлена с последней позиции."
        fresh -> "Вы играете чёрными — ChessFormer начнёт партию."
        else -> "Ваш ход. Партия восстановлена с последней позиции."
    }

    override fun retryEngine() {
        if (engineReady) return
        _state.update {
            it.copy(
                engineStatus = EngineStatus.LOADING,
                engineError = null,
                coachTitle = "Загрузка ChessFormer…",
                coachText = "Повторная загрузка нейросети…",
                coachPv = ""
            )
        }
        loadEngineAsync()
    }

    // ---------------------------------------------------------------------
    // User actions
    // ---------------------------------------------------------------------

    private fun beginNewTask(): Int {
        generation++
        analysisJob?.cancel(); analysisJob = null
        botJob?.cancel(); botJob = null
        hintJob?.cancel(); hintJob = null
        return generation
    }

    private fun canHumanAct(s: UiState): Boolean =
        engineReady && s.engineStatus == EngineStatus.READY && !s.isReview && s.busy == null &&
            !s.pausedOnBlunder && !s.gameOver && s.promotion == null &&
            gameBoard.sideToMove == gamePlayerSide

    override fun newGame() {
        val gen = beginNewTask()
        val s = _state.value
        val side = s.settings.playerSide
        gamePlayerSide = side
        gameBoard = Board()
        liveArrows = emptyList()
        liveHanging = emptyList()
        store.clearGame()
        val fresh = s.copy(
            positionFen = START_FEN, liveFen = START_FEN,
            history = emptyList(), viewPly = 0,
            playerSide = side, flipped = side == Side.BLACK,
            busy = null, selectedSquare = null, legalTargets = emptySet(),
            arrows = emptyList(), hangingSquares = emptyList(),
            evalWhite = 0.5f, pausedOnBlunder = false, promotion = null,
            gameOver = false, resultText = null,
            coachTitle = if (engineReady) "Новая партия" else "Загрузка ChessFormer…",
            coachText = if (engineReady) welcomeText(side, true)
            else "Партия начнётся сразу после загрузки нейросети.",
            coachPv = ""
        )
        _state.value = fresh
        store.saveGame(side, fresh.flipped, emptyList())
        if (engineReady && side == Side.BLACK) triggerBotMove(gen)
    }

    override fun updateSettings(settings: Settings) {
        val s = _state.value
        _state.value = s.copy(settings = settings)
        store.saveSettings(settings)
        liveHanging = if (settings.radarEnabled && !s.gameOver) {
            Tactics.getHangingSquares(gameBoard, gamePlayerSide)
        } else emptyList()
        _state.update { cur ->
            val live = !cur.isReview
            cur.copy(
                hangingSquares = if (live) liveHanging else emptyList(),
                arrows = when {
                    !live -> emptyList()
                    cur.pausedOnBlunder -> cur.arrows
                    cur.busy != null -> cur.arrows
                    settings.arrowsEnabled -> liveArrows
                    else -> emptyList()
                }
            )
        }
    }

    override fun flipBoard() {
        val flipped = !_state.value.flipped
        _state.update { it.copy(flipped = flipped) }
        val s = _state.value
        store.saveGame(gamePlayerSide, flipped, s.history)
    }

    override fun tapSquare(sq: Square) {
        val s = _state.value
        if (!canHumanAct(s)) return
        val selected = s.selectedSquare
        if (selected != null && sq in s.legalTargets) {
            attemptMove(selected, sq)
            return
        }
        val piece = gameBoard.getPiece(sq)
        if (piece != Piece.NONE && piece.pieceSide == gamePlayerSide) {
            val targets = gameBoard.legalMoves().filter { it.from == sq }.map { it.to }.toSet()
            _state.update { it.copy(selectedSquare = sq, legalTargets = targets) }
        } else {
            _state.update { it.copy(selectedSquare = null, legalTargets = emptySet()) }
        }
    }

    override fun dragDrop(from: Square, to: Square) {
        val s = _state.value
        if (!canHumanAct(s) || from == to) return
        if (s.selectedSquare != from) {
            val piece = gameBoard.getPiece(from)
            if (piece == Piece.NONE || piece.pieceSide != gamePlayerSide) return
        }
        val legal = gameBoard.legalMoves().any { it.from == from && it.to == to }
        if (legal) attemptMove(from, to) else _state.update { it.copy(selectedSquare = null, legalTargets = emptySet()) }
    }

    private fun attemptMove(from: Square, to: Square) {
        if (!canHumanAct(_state.value)) return
        val candidates = gameBoard.legalMoves().filter { it.from == from && it.to == to }
        when {
            candidates.isEmpty() -> _state.update { it.copy(selectedSquare = null, legalTargets = emptySet()) }
            candidates.size > 1 -> _state.update {
                it.copy(promotion = PromotionRequest(from, to), selectedSquare = null, legalTargets = emptySet())
            }
            else -> performHumanMove(candidates[0])
        }
    }

    override fun choosePromotion(type: PieceType) {
        val s = _state.value
        val req = s.promotion ?: return
        val mv = gameBoard.legalMoves().firstOrNull {
            it.from == req.from && it.to == req.to && it.promotion.pieceType == type
        } ?: return
        _state.update { it.copy(promotion = null) }
        performHumanMove(mv)
    }

    override fun dismissPromotion() {
        _state.update { it.copy(promotion = null, selectedSquare = null, legalTargets = emptySet()) }
    }

    private fun performHumanMove(mv: Move) {
        if (!canHumanAct(_state.value)) return
        val s0 = _state.value
        val gen = beginNewTask()
        val before = gameBoard.clone()
        val wasCapture = Tactics.isCapture(before, mv)
        val after = before.clone()
        after.doMove(mv)
        gameBoard = after
        val san = Notation.san(before, mv)
        val ru = Notation.russian(before, mv)
        val prevEval = s0.evalWhite
        val rec = MoveRecord(mv, san, ru, after.fen, prevEval, null, "")
        val history = s0.history + rec
        val sound = soundFor(after, wasCapture)
        _events.tryEmit(UiEvent.PlaySound(sound))
        liveArrows = emptyList()
        liveHanging = emptyList()

        _state.value = s0.copy(
            positionFen = after.fen, liveFen = after.fen,
            history = history, viewPly = history.size,
            settings = s0.settings,
            busy = BusyKind.ANALYZING, selectedSquare = null, legalTargets = emptySet(),
            arrows = emptyList(), hangingSquares = emptyList(),
            pausedOnBlunder = false, promotion = null, gameOver = false, resultText = null,
            coachTitle = "Анализ хода…",
            coachText = "Оцениваю $ru: тактика, материал и оценка нейросети.",
            coachPv = ""
        )
        store.saveGame(gamePlayerSide, s0.flipped, history)

        analysisJob = viewModelScope.launch {
            val result = withContext(engineDispatcher) {
                if (gen != generation) return@withContext null
                try {
                    val eng = engine
                    if (eng == null || !engineReady) null else MoveAnalyzer.analyze(eng, before, mv)
                } catch (t: Throwable) {
                    if (gen == generation) _events.tryEmit(UiEvent.Message("Ошибка анализа: ${t.message}"))
                    null
                }
            }
            withContext(Dispatchers.Main.immediate) {
                if (gen == generation) onHumanAnalyzed(gen, before, mv, result)
            }
        }
    }

    private fun onHumanAnalyzed(gen: Int, before: Board, mv: Move, result: AnalysisResult?) {
        if (gen != generation) return
        val s = _state.value
        val idx = s.history.lastIndex
        if (idx < 0 || Tactics.uci(s.history[idx].move) != Tactics.uci(mv)) return
        val rec0 = s.history[idx]
        val after = boardFromFen(rec0.fenAfter)
        val opening = MoveAnalyzer.lookupOpening(after)
        val rec = rec0.copy(
            // MoveAnalyzer returns a desktop-style score in [-1, 1]; UI state uses expected points [0, 1].
            evalWhite = result?.let { ((it.evalWhite + 1f) / 2f).coerceIn(0f, 1f) } ?: rec0.evalWhite,
            badge = result?.badge,
            opening = opening
        )
        val history = s.history.toMutableList().also { it[idx] = rec }
        val gameOver = Tactics.isGameOver(after)
        val paused = !gameOver && result != null && result.badge.code == "??" && s.settings.coachEnabled
        val arrows = ArrayList<Arrow>()
        if (paused && result != null) {
            result.bestBefore?.let {
                if (Tactics.uci(it) != Tactics.uci(mv)) arrows.add(Arrow(it.from, it.to, 0xFF81B64C, 0.85f))
            }
            result.punish?.let { arrows.add(Arrow(it.from, it.to, 0xFFEF4444, 0.9f)) }
        }
        liveArrows = arrows
        liveHanging = if (s.settings.radarEnabled && !gameOver) Tactics.getHangingSquares(after, gamePlayerSide) else emptyList()

        val badgeText = result?.let { " ${it.badge.code} ${it.badge.label}" } ?: ""
        val title = if (paused) "Зевок: ${rec.ru} ??" else "Ваш ход: ${rec.ru}$badgeText"
        val textBuilder = StringBuilder()
        if (opening.isNotEmpty()) textBuilder.append("Дебют: «$opening». ")
        textBuilder.append(result?.explanation ?: "Ход сделан. Оценка анализа недоступна.")
        if (paused && result?.punish != null) {
            textBuilder.append(" Соперник может ответить ${Notation.russian(after, result.punish)}.")
        }
        val pv = if (paused && result != null) {
            "Потеря оценки: ${"%.2f".format(result.drop)} · оценка белых ${pct(rec.evalWhite)}%"
        } else {
            "Оценка белых: ${pct(rec.evalWhite)}%"
        }

        var ns = s.copy(
            history = history, viewPly = history.size,
            positionFen = rec0.fenAfter, liveFen = rec0.fenAfter,
            evalWhite = rec.evalWhite, busy = null,
            selectedSquare = null, legalTargets = emptySet(),
            arrows = arrows, hangingSquares = liveHanging,
            pausedOnBlunder = paused,
            coachTitle = title, coachText = textBuilder.toString(), coachPv = pv
        )
        if (gameOver) {
            liveArrows = emptyList()
            liveHanging = emptyList()
            ns = applyGameOver(ns, after)
        }
        _state.value = ns
        store.saveGame(gamePlayerSide, ns.flipped, history)
        if (!gameOver && !paused) triggerBotMove(gen, keepCoach = true)
    }

    override fun continueAfterBlunder() {
        val s = _state.value
        if (!s.pausedOnBlunder || s.busy != null || s.gameOver) return
        liveArrows = emptyList()
        _state.update { it.copy(pausedOnBlunder = false, arrows = emptyList()) }
        triggerBotMove(generation)
    }

    private fun triggerBotMove(gen: Int, keepCoach: Boolean = false) {
        val s = _state.value
        if (gen != generation || !engineReady || s.gameOver) return
        val snap = gameBoard.clone()
        val before = snap.clone()
        val difficulty = s.settings.difficulty
        val cfg = SearchConfig(
            sims = difficulty.sims,
            temperature = difficulty.temperature,
            maxTimeMs = difficulty.maxTimeMs,
            batchSize = 16,
            useBook = s.settings.bookEnabled,
            tacticalGuard = true
        )
        liveArrows = emptyList()
        liveHanging = emptyList()
        val base = s.copy(
            busy = BusyKind.THINKING,
            selectedSquare = null, legalTargets = emptySet(), promotion = null,
            arrows = emptyList(), hangingSquares = emptyList(), pausedOnBlunder = false
        )
        _state.value = if (keepCoach) base.copy(coachPv = "ChessFormer думает…")
        else base.copy(
            coachTitle = "ChessFormer думает…",
            coachText = "${difficulty.title} · ${difficulty.subtitle}. Ход за ${if (gameBoard.sideToMove == Side.WHITE) "белыми" else "чёрными"}.",
            coachPv = ""
        )

        botJob = viewModelScope.launch {
            val outcome = withContext(engineDispatcher) {
                if (gen != generation) return@withContext null
                try {
                    val eng = engine ?: return@withContext null
                    val res = eng.search(before, cfg) { gen != generation } ?: return@withContext null
                    if (gen != generation) return@withContext null
                    val analysis = MoveAnalyzer.analyze(eng, before, res.move)
                    BotOutcome(res, analysis)
                } catch (t: Throwable) {
                    if (gen == generation) _events.tryEmit(UiEvent.Message("Ошибка поиска ИИ: ${t.message}"))
                    null
                }
            }
            withContext(Dispatchers.Main.immediate) {
                if (gen != generation) return@withContext
                if (outcome == null) {
                    _state.update {
                        it.copy(
                            busy = null,
                            coachTitle = "Поиск не удался",
                            coachText = "ChessFormer не смог выбрать ход. Попробуйте нажать «Подсказка» или начать новую партию.",
                            coachPv = ""
                        )
                    }
                } else {
                    onAiMove(gen, before, outcome, cfg)
                }
            }
        }
    }

    private fun onAiMove(gen: Int, before: Board, outcome: BotOutcome, cfg: SearchConfig) {
        if (gen != generation) return
        val s = _state.value
        val res = outcome.search
        val mv = res.move
        val after = before.clone()
        val wasCapture = Tactics.isCapture(before, mv)
        after.doMove(mv)
        gameBoard = after

        val ru = Notation.russian(before, mv)
        val san = Notation.san(before, mv)
        val opening = MoveAnalyzer.lookupOpening(after)
        val badge = outcome.analysis.badge
        val evalExpectedWhite = ((outcome.analysis.evalWhite + 1f) / 2f).coerceIn(0f, 1f)
        val rec = MoveRecord(mv, san, ru, after.fen, evalExpectedWhite, badge, opening)
        val history = s.history + rec
        val gameOver = Tactics.isGameOver(after)
        val arrows = if (s.settings.arrowsEnabled) buildAiArrows(res) else emptyList()
        liveArrows = arrows
        liveHanging = if (s.settings.radarEnabled && !gameOver) Tactics.getHangingSquares(after, gamePlayerSide) else emptyList()
        _events.tryEmit(UiEvent.PlaySound(soundFor(after, wasCapture)))

        val wdl = res.rootWdl
        val pv = buildString {
            append("ИИ: победа ${pct(wdl.win)}% · ничья ${pct(wdl.draw)}% · поражение ${pct(wdl.loss)}%")
            append(" · ${res.simsDone} узлов за ${res.elapsedMs} мс")
        }
        val text = buildString {
            if (opening.isNotEmpty()) append("Дебют: «$opening». ")
            append(outcome.analysis.explanation)
            if (res.usedBook) append(" Ход взят из дебютной книги.")
            if (res.tactical && !res.usedBook) append(" Сработала тактическая защита.")
        }
        val title = "ChessFormer: $ru ${badge.code} ${badge.label} (${res.elapsedMs} мс)"
        var ns = s.copy(
            positionFen = after.fen, liveFen = after.fen,
            history = history, viewPly = history.size,
            busy = null, selectedSquare = null, legalTargets = emptySet(),
            promotion = null, pausedOnBlunder = false,
            evalWhite = evalExpectedWhite,
            arrows = arrows, hangingSquares = liveHanging,
            coachTitle = title, coachText = text, coachPv = pv,
            gameOver = false, resultText = null
        )
        if (gameOver) {
            liveArrows = emptyList()
            liveHanging = emptyList()
            ns = ns.copy(arrows = emptyList(), hangingSquares = emptyList())
            ns = applyGameOver(ns, after)
        }
        _state.value = ns
        store.saveGame(gamePlayerSide, ns.flipped, history)
    }

    private fun buildAiArrows(res: SearchResult): List<Arrow> {
        val out = ArrayList<Arrow>(3)
        val chosen = res.move
        out.add(Arrow(chosen.from, chosen.to, 0xFF81B64C, 0.80f))
        for (c in res.candidates) {
            if (out.size >= 3) break
            if (Tactics.uci(c.move) == Tactics.uci(chosen)) continue
            out.add(Arrow(c.move.from, c.move.to, 0xFF38BDF8, 0.40f))
        }
        return out
    }

    private fun applyGameOver(state: UiState, board: Board): UiState {
        val result = Notation.resultString(board)
        val title: String
        val text: String
        if (board.isMated) {
            val winner = if (board.sideToMove == Side.WHITE) "Чёрные" else "Белые"
            title = "Мат! Победа: $winner"
            text = "Партия завершена со счётом $result. Нажмите «Новая партия», чтобы сыграть ещё раз."
        } else {
            title = "Ничья"
            text = "Партия завершена вничью ($result). Нажмите «Новая партия», чтобы сыграть ещё раз."
        }
        return state.copy(
            gameOver = true, resultText = result, busy = null,
            arrows = emptyList(), hangingSquares = emptyList(),
            selectedSquare = null, legalTargets = emptySet(), promotion = null,
            coachTitle = title, coachText = text, coachPv = "Результат: $result"
        )
    }

    override fun requestHint() {
        val s = _state.value
        if (!engineReady || s.engineStatus != EngineStatus.READY || s.isReview || s.busy != null ||
            s.pausedOnBlunder || s.gameOver || s.promotion != null || gameBoard.sideToMove != gamePlayerSide
        ) return
        val gen = beginNewTask()
        val snap = gameBoard.clone()
        val cfg = SearchConfig(
            sims = 48, temperature = 0f, maxTimeMs = 3_000L, batchSize = 16,
            useBook = s.settings.bookEnabled, tacticalGuard = true
        )
        liveArrows = emptyList()
        _state.value = s.copy(
            busy = BusyKind.HINT, arrows = emptyList(), selectedSquare = null, legalTargets = emptySet(),
            coachTitle = "Подсказка…", coachText = "Ищу сильный ход (MCTS 48).", coachPv = ""
        )
        hintJob = viewModelScope.launch {
            val res = withContext(engineDispatcher) {
                if (gen != generation) return@withContext null
                try {
                    engine?.search(snap, cfg) { gen != generation }
                } catch (t: Throwable) {
                    if (gen == generation) _events.tryEmit(UiEvent.Message("Ошибка подсказки: ${t.message}"))
                    null
                }
            }
            withContext(Dispatchers.Main.immediate) {
                if (gen != generation) return@withContext
                if (res == null) {
                    _state.update { it.copy(busy = null, coachTitle = "Подсказка", coachText = "Не удалось найти ход.", coachPv = "") }
                } else {
                    val ru = Notation.russian(snap, res.move)
                    val arrow = Arrow(res.move.from, res.move.to, 0xFF81B64C, 0.9f)
                    liveArrows = listOf(arrow)
                    _state.update {
                        it.copy(
                            busy = null, arrows = listOf(arrow),
                            coachTitle = "Подсказка: $ru" + if (res.usedBook) " (книга)" else "",
                            coachText = if (res.usedBook) "Ход из дебютной книги." else "Лучший ход по версии MCTS.",
                            coachPv = "Узлов: ${res.simsDone} · ${res.elapsedMs} мс · оценка белых ${pct(res.rootWdl.expectedWhite(snap.sideToMove))}%"
                        )
                    }
                }
            }
        }
    }

    override fun undoMove() {
        val s = _state.value
        if (s.history.isEmpty()) return
        val gen = beginNewTask()
        var records = s.history.dropLast(1)
        var b = boardForHistory(records)
        if (b.sideToMove != gamePlayerSide && records.isNotEmpty()) {
            records = records.dropLast(1)
            b = boardForHistory(records)
        }
        gameBoard = b
        liveArrows = emptyList()
        liveHanging = if (s.settings.radarEnabled) Tactics.getHangingSquares(b, gamePlayerSide) else emptyList()
        val ev = records.lastOrNull()?.evalWhite ?: 0.5f
        var ns = s.copy(
            positionFen = b.fen, liveFen = b.fen, history = records, viewPly = records.size,
            busy = null, selectedSquare = null, legalTargets = emptySet(), arrows = emptyList(),
            hangingSquares = liveHanging, evalWhite = ev,
            pausedOnBlunder = false, promotion = null, gameOver = false, resultText = null,
            coachTitle = "Ход отменён",
            coachText = if (records.isEmpty()) "Позиция в начале партии." else "Партия возвращена к ходу ${records.size}.",
            coachPv = ""
        )
        _state.value = ns
        store.saveGame(gamePlayerSide, ns.flipped, records)
        if (engineReady && !Tactics.isGameOver(b) && b.sideToMove != gamePlayerSide) {
            triggerBotMove(gen)
        }
    }

    override fun goToPly(ply: Int) {
        val s = _state.value
        if (s.busy != null) return
        val target = ply.coerceIn(0, s.history.size)
        if (target == s.viewPly) return
        val fen = if (target == 0) START_FEN else s.history[target - 1].fenAfter
        val ev = if (target == 0) 0.5f else s.history[target - 1].evalWhite
        val live = target == s.history.size
        _state.value = s.copy(
            viewPly = target, positionFen = fen, evalWhite = ev,
            selectedSquare = null, legalTargets = emptySet(),
            arrows = if (live) liveArrows else emptyList(),
            hangingSquares = if (live && !s.gameOver) liveHanging else emptyList()
        )
    }

    override fun navFirst() = goToPly(0)
    override fun navPrev() = goToPly(_state.value.viewPly - 1)
    override fun navNext() = goToPly(_state.value.viewPly + 1)
    override fun navLast() = goToPly(_state.value.history.size)

    // ---------------------------------------------------------------------
    // Helpers
    // ---------------------------------------------------------------------

    override fun pgnText(): String? {
        val s = _state.value
        if (s.history.isEmpty()) return null
        return Notation.pgn(s.history.map { it.san }, gamePlayerSide, gameBoard)
    }

    override fun fenText(): String = gameBoard.fen

    override fun notify(message: String) {
        _events.tryEmit(UiEvent.Message(message))
    }

    private fun soundFor(after: Board, wasCapture: Boolean): String = when {
        after.isMated || after.isKingAttacked -> "check"
        wasCapture -> "capture"
        else -> "move"
    }

    private fun boardFromFen(fen: String): Board = Board().apply { loadFromFen(fen) }

    private fun boardForHistory(records: List<MoveRecord>): Board =
        boardFromFen(if (records.isEmpty()) START_FEN else records.last().fenAfter)

    private fun pct(x: Float): Int = (x.coerceIn(0f, 1f) * 100f).roundToInt()

    override fun onCleared() {
        generation++
        analysisJob?.cancel(); botJob?.cancel(); hintJob?.cancel(); loadJob?.cancel()
        engine?.close()
        engine = null
        super.onCleared()
    }
}
