package com.chessformer.app.analysis

import com.chessformer.app.engine.OnnxChessEngine
import com.chessformer.app.engine.OpeningData
import com.chessformer.app.engine.Tactics
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.move.Move
import kotlin.math.max
import kotlin.math.tanh

data class MoveBadge(
    val code: String,
    val label: String,
    val color: Long
)

data class AnalysisResult(
    val badge: MoveBadge,
    val evalWhite: Float,
    val drop: Float,
    val matLossCp: Int,
    val bestBefore: Move?,
    val punish: Move?,
    val opening: String,
    val explanation: String
)

/**
 * Kotlin port of move_analyzer.analyze_move. Uses the same tactical quiescence
 * score, the same neural value combination and the same badge thresholds as desktop.
 */
object MoveAnalyzer {
    private fun color(hex: Long): Long = 0xFF000000L or hex

    val BADGE_BOOK = MoveBadge("BOOK", "Теория", color(0xA88865))
    val BADGE_BRILLIANT = MoveBadge("!!", "Бриллиантовый", color(0x1BACA6))
    val BADGE_GREAT = MoveBadge("!", "Отличный", color(0x5C8BB0))
    val BADGE_BEST = MoveBadge("★", "Лучший", color(0x81B64C))
    val BADGE_GOOD = MoveBadge("✓", "Хороший", color(0x96BC4B))
    val BADGE_INACCURACY = MoveBadge("?!", "Неточность", color(0xF0C15C))
    val BADGE_MISTAKE = MoveBadge("?", "Ошибка", color(0xE58F2A))
    val BADGE_BLUNDER = MoveBadge("??", "Зевок", color(0xCA3431))
    val BADGE_MATE_MISSED = MoveBadge("??", "Зевок мата!", color(0xCA3431))
    val BADGE_MATE_ALLOWED = MoveBadge("??", "Упущенный мат", color(0xCA3431))
    val BADGE_QUEEN_LOST = MoveBadge("??", "Зевок фигуры", color(0xCA3431))
    val BADGE_MATE = MoveBadge("#", "Мат", color(0x81B64C))
    val BADGE_BRILLIANT_MATE = MoveBadge("!!", "Бриллиантовый мат", color(0x1BACA6))

    fun lookupOpening(board: Board): String = OpeningData.openingNames[Tactics.openingKey(board)] ?: ""

    fun analyze(engine: OnnxChessEngine, boardBefore: Board, move: Move): AnalysisResult {
        val before = boardBefore.clone()
        val after = before.clone()
        after.doMove(move)
        val moverWhite = before.sideToMove == com.github.bhlangonijr.chesslib.Side.WHITE

        // 1. Tactical quiescence evaluation.
        val qBefore = Tactics.tacticalEvalCp(before, 4)
        val qAfterMover = -Tactics.tacticalEvalCp(after, 4)
        val matLossCp = max(0, qBefore - qAfterMover)
        val ply = (before.moveCounter - 1) * 2 + if (before.sideToMove == com.github.bhlangonijr.chesslib.Side.BLACK) 1 else 0

        // 2. Opening book: no badge noise in known theory.
        val openingName = if (ply < 14 && matLossCp < 140) lookupOpening(after) else ""
        val evalAfterOpp = engine.evaluateBoard(after)
        val nnAfter = -evalAfterOpp.value
        if (openingName.isNotEmpty()) {
            val comb = 0.6f * nnAfter + 0.4f * tanh(qAfterMover / 420.0).toFloat()
            val evalWhite = if (moverWhite) comb else -comb
            return AnalysisResult(
                badge = MoveBadge("BOOK", "Теория: $openingName", color(0xA88865)),
                evalWhite = evalWhite,
                drop = 0f,
                matLossCp = 0,
                bestBefore = move,
                punish = null,
                opening = openingName,
                explanation = "Теория: «$openingName». Ход из дебютной книги."
            )
        }

        // 3. Checkmate on the board.
        if (after.isMated) {
            val sac = Tactics.isTacticalSacrifice(before, after, move)
            return AnalysisResult(
                badge = if (sac) BADGE_BRILLIANT_MATE else BADGE_MATE,
                evalWhite = if (moverWhite) 1f else -1f,
                drop = 0f,
                matLossCp = 0,
                bestBefore = move,
                punish = null,
                opening = "",
                explanation = if (sac) "Мат с жертвой — блестящее завершение партии!" else "Мат! Партия завершена."
            )
        }

        // 4. Allowed mate in one.
        val mateReply = Tactics.findMateIn1(after)
        if (mateReply != null) {
            val bestBefore = Tactics.findMateIn1(before) ?: evaluateBefore(engine, before).priors.firstOrNull()?.move
            return AnalysisResult(
                badge = BADGE_MATE_MISSED,
                evalWhite = if (moverWhite) -1f else 1f,
                drop = 1f,
                matLossCp = 9900,
                bestBefore = bestBefore,
                punish = mateReply,
                opening = "",
                explanation = "После этого хода соперник ставит мат в 1 ход."
            )
        }

        // 5. Neural + tactical expected score.
        val evalBefore = evaluateBefore(engine, before)
        val nnBefore = evalBefore.value
        val topProb = evalBefore.priors.getOrNull(0)?.prior ?: 0f
        val secondProb = evalBefore.priors.getOrNull(1)?.prior ?: 0f
        val missedMate = Tactics.findMateIn1(before)
        var bestBefore: Move? = missedMate ?: evalBefore.priors.firstOrNull()?.move
        var punish: Move? = evalAfterOpp.priors.firstOrNull()?.move
        if (matLossCp >= 150) {
            val (tacMv, tacSc) = Tactics.findBestTacticalReply(after)
            if (tacMv != null && tacSc >= 0) punish = tacMv
        }
        if (missedMate == null && matLossCp >= 180) {
            val (tacB, tacBSc) = Tactics.findBestTacticalReply(before)
            if (tacB != null && tacBSc >= qBefore - 40 && tacBSc - Tactics.materialCp(before) >= 150) bestBefore = tacB
        }

        val qNormB = tanh(qBefore / 420.0).toFloat()
        val qNormA = tanh(qAfterMover / 420.0).toFloat()
        val combB = 0.50f * nnBefore + 0.50f * qNormB
        val combA = 0.50f * nnAfter + 0.50f * qNormA
        val evalWhite = if (moverWhite) combA else -combA
        val epLoss = max(0f, (combB - combA) * 0.5f)
        val drop = max(0f, combB - combA)
        val isBest = bestBefore != null && Tactics.uci(move) == Tactics.uci(bestBefore)

        // 6. Classification (thresholds mirror desktop move_analyzer.py).
        val (badge, explanation) = when {
            missedMate != null && !isBest ->
                BADGE_MATE_ALLOWED to "У вас был мат в 1 ход, но вы его не заметили."
            matLossCp >= 260 && nnAfter < 0.45f ->
                BADGE_QUEEN_LOST to "Материальный ущерб около ${"%.1f".format(matLossCp / 100.0)} пешки."
            matLossCp >= 160 && nnAfter < 0.35f ->
                if (epLoss < 0.22f) BADGE_MISTAKE to "Серьёзная потеря материала."
                else BADGE_BLUNDER to "Потеря материала ставит партию под угрозу."
            isBest && Tactics.isTacticalSacrifice(before, after, move) && nnAfter >= 0.20f && nnBefore < 0.72f &&
                (matLossCp < 220 || nnAfter >= 0.55f) ->
                BADGE_BRILLIANT to "Жертва материала ради решающего перевеса."
            isBest && topProb >= 0.55f && (topProb - secondProb) >= 0.32f && epLoss <= 0.025f && matLossCp < 100 ->
                BADGE_GREAT to "Единственный сильный ход в позиции."
            (isBest || epLoss <= 0.025f) && matLossCp < 90 ->
                BADGE_BEST to "Точное попадание в замысел нейросети."
            epLoss <= 0.065f && matLossCp < 130 ->
                BADGE_GOOD to "Надёжный ход, почти не уступает лучшему."
            epLoss <= 0.125f && matLossCp < 190 ->
                BADGE_INACCURACY to "Позиция немного ухудшилась."
            epLoss <= 0.21f ->
                BADGE_MISTAKE to "Заметная потеря темпа или материала."
            else ->
                BADGE_BLUNDER to "Резкое ухудшение позиции."
        }

        return AnalysisResult(
            badge = badge,
            evalWhite = evalWhite,
            drop = drop,
            matLossCp = matLossCp,
            bestBefore = bestBefore,
            punish = punish,
            opening = "",
            explanation = explanation
        )
    }

    private fun evaluateBefore(engine: OnnxChessEngine, board: Board) = engine.evaluateBoard(board)
}
