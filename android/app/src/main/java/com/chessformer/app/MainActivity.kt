package com.chessformer.app

import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.move.Move
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {
    private lateinit var boardView: ChessBoardView
    private lateinit var statusText: TextView
    private lateinit var openingText: TextView
    private lateinit var moveBadgeText: TextView
    private lateinit var evalText: TextView
    private lateinit var evalBarWhite: View
    private lateinit var evalBarBlack: View
    private lateinit var strengthBtn: Button
    private lateinit var engine: OnnxChessEngine

    private var board = Board()
    private val moveHistory = ArrayList<Move>()
    private val uciHistory = ArrayList<String>()
    private var simCount = 96
    private var lastWhiteScore = 0.5f

    private val openings = listOf(
        "e2e4 c7c5" to "Сицилианская защита",
        "e2e4 e7e5 g1f3 b8c6 f1b5" to "Испанская партия",
        "e2e4 e7e5 g1f3 b8c6 f1c4" to "Итальянская партия",
        "e2e4 e7e5" to "Открытый дебют",
        "e2e4 e7e6" to "Французская защита",
        "e2e4 c7c6" to "Защита Каро-Канн",
        "e2e4 d7d5" to "Скандинавская защита",
        "d2d4 d7d5 c2c4" to "Ферзевый гамбит",
        "d2d4 g8f6 c2c4 g7g6" to "Староиндийская защита",
        "d2d4 g8f6 c2c4 e7e6" to "Защита Нимцовича / Новоиндийская",
        "d2d4 d7d5 c1f4" to "Лондонская система",
        "c2c4" to "Английское начало",
        "g1f3" to "Дебют Рети"
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        engine = OnnxChessEngine(this)

        val bgDark = Color.parseColor("#12151C")
        val cardDark = Color.parseColor("#1A1F29")
        val textPrimary = Color.parseColor("#E6EDF3")
        val textMuted = Color.parseColor("#8B949E")
        val accentBlue = Color.parseColor("#2F81F7")

        window.statusBarColor = bgDark
        window.navigationBarColor = bgDark

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setBackgroundColor(bgDark)
            setPadding(28, 42, 28, 28)
        }

        val headerCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = roundedBg(cardDark, 24f)
            setPadding(24, 18, 24, 18)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { bottomMargin = 16 }
        }

        val titleText = TextView(this).apply {
            text = "ChessFormer Studio"
            textSize = 19f
            setTextColor(textPrimary)
        }

        openingText = TextView(this).apply {
            text = "Дебют: Начальная позиция"
            textSize = 13f
            setTextColor(Color.parseColor("#79C0FF"))
            setPadding(0, 4, 0, 4)
        }

        statusText = TextView(this).apply {
            textSize = 14f
            setTextColor(textMuted)
            setPadding(0, 2, 0, 10)
        }

        val evalContainer = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                14
            ).apply { bottomMargin = 8 }
        }
        evalBarWhite = View(this).apply {
            setBackgroundColor(Color.parseColor("#E6EDF3"))
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 0.5f)
        }
        evalBarBlack = View(this).apply {
            setBackgroundColor(Color.parseColor("#30363D"))
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 0.5f)
        }
        evalContainer.addView(evalBarWhite)
        evalContainer.addView(evalBarBlack)

        val infoRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }

        evalText = TextView(this).apply {
            text = "WDL: 50% / 0% / 50%"
            textSize = 12f
            setTextColor(textMuted)
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
        }

        moveBadgeText = TextView(this).apply {
            text = "Готов к игре"
            textSize = 12f
            setTextColor(textPrimary)
            background = roundedBg(Color.parseColor("#21262D"), 14f)
            setPadding(16, 6, 16, 6)
        }

        infoRow.addView(evalText)
        infoRow.addView(moveBadgeText)

        headerCard.addView(titleText)
        headerCard.addView(openingText)
        headerCard.addView(statusText)
        headerCard.addView(evalContainer)
        headerCard.addView(infoRow)

        boardView = ChessBoardView(this).apply {
            board = this@MainActivity.board
            onMoveSelected = { mv ->
                val scoreBefore = lastWhiteScore
                val moverIsWhite = this@MainActivity.board.sideToMove == Side.WHITE
                this@MainActivity.board.doMove(mv)
                moveHistory.add(mv)
                uciHistory.add(mv.toString().lowercase())
                lastMove = mv
                invalidate()
                updateOpening()
                updateStatus()

                val snap = this@MainActivity.board.clone()
                thread {
                    val scoreAfter = engine.evaluatePosition(snap)
                    lastWhiteScore = scoreAfter
                    val delta = if (moverIsWhite) (scoreAfter - scoreBefore) else (scoreBefore - scoreAfter)
                    runOnUiThread {
                        updateEvalBar(scoreAfter.coerceIn(0.05f, 0.95f))
                        showMoveQuality(delta)
                        if (!isGameOver()) {
                            playAiMove()
                        }
                    }
                }
            }
        }

        val btnRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            setPadding(0, 22, 0, 0)
        }

        fun makeBtn(label: String, bg: Int = cardDark, onClick: () -> Unit): Button {
            return Button(this).apply {
                text = label
                textSize = 13f
                setTextColor(textPrimary)
                background = roundedBg(bg, 18f)
                setPadding(24, 14, 24, 14)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply { setMargins(8, 0, 8, 0) }
                setOnClickListener { onClick() }
            }
        }

        val newBtn = makeBtn("Новая", accentBlue) {
            board = Board()
            moveHistory.clear()
            uciHistory.clear()
            lastWhiteScore = 0.5f
            boardView.board = board
            boardView.lastMove = null
            boardView.clearSelection()
            boardView.inputEnabled = true
            boardView.invalidate()
            openingText.text = "Дебют: Начальная позиция"
            moveBadgeText.text = "Готов к игре"
            moveBadgeText.background = roundedBg(Color.parseColor("#21262D"), 14f)
            evalText.text = "WDL: 50% / 0% / 50%"
            updateEvalBar(0.5f)
            updateStatus()
        }

        val undoBtn = makeBtn("Назад") {
            if (!boardView.inputEnabled || moveHistory.isEmpty()) return@makeBtn
            val steps = if (moveHistory.size >= 2) 2 else 1
            repeat(steps) {
                if (moveHistory.isNotEmpty()) {
                    board.undoMove()
                    moveHistory.removeAt(moveHistory.lastIndex)
                    uciHistory.removeAt(uciHistory.lastIndex)
                }
            }
            boardView.lastMove = moveHistory.lastOrNull()
            boardView.clearSelection()
            boardView.invalidate()
            updateOpening()
            updateStatus()
        }

        val flipBtn = makeBtn("Перевернуть") {
            boardView.flipped = !boardView.flipped
            boardView.invalidate()
        }

        strengthBtn = makeBtn("MCTS: 96") {
            simCount = when (simCount) {
                48 -> 96
                96 -> 192
                else -> 48
            }
            strengthBtn.text = "MCTS: $simCount"
        }

        btnRow.addView(newBtn)
        btnRow.addView(undoBtn)
        btnRow.addView(flipBtn)
        btnRow.addView(strengthBtn)

        root.addView(headerCard)
        root.addView(boardView)
        root.addView(btnRow)
        setContentView(root)
        updateStatus()
    }

    private fun roundedBg(color: Int, radius: Float): GradientDrawable {
        return GradientDrawable().apply {
            setColor(color)
            cornerRadius = radius
        }
    }

    private fun updateOpening() {
        val line = uciHistory.joinToString(" ")
        val found = openings.firstOrNull { line.startsWith(it.first) }
        if (found != null) {
            openingText.text = "Дебют: ${found.second}"
        }
    }

    private fun showMoveQuality(delta: Float) {
        val (label, bg) = when {
            delta >= 0.08f -> "Бриллиантовый !!" to "#1F6FEB"
            delta >= 0.02f -> "Отличный !" to "#238636"
            delta >= -0.03f -> "Хороший" to "#2EA043"
            delta >= -0.08f -> "Неточность ?!" to "#D29922"
            delta >= -0.18f -> "Ошибка ?" to "#DB6D28"
            else -> "Зевок ??" to "#DA3633"
        }
        moveBadgeText.text = label
        moveBadgeText.background = roundedBg(Color.parseColor(bg), 14f)
    }

    private fun playAiMove() {
        boardView.inputEnabled = false
        statusText.text = "ChessFormer думает ($simCount MCTS)..."
        val boardSnapshot = board.clone()
        val sims = simCount
        thread {
            val res = engine.search(boardSnapshot, sims)
            runOnUiThread {
                val mv = res.move
                if (mv != null) {
                    board.doMove(mv)
                    moveHistory.add(mv)
                    uciHistory.add(mv.toString().lowercase())
                    boardView.lastMove = mv
                }
                val whiteWin = if (boardSnapshot.sideToMove == Side.WHITE) res.winProb else res.lossProb
                lastWhiteScore = whiteWin + 0.5f * res.drawProb
                updateEvalBar(lastWhiteScore.coerceIn(0.05f, 0.95f))
                evalText.text = String.format(
                    "W %.0f%% | D %.0f%% | L %.0f%% (%d sims)",
                    res.winProb * 100f, res.drawProb * 100f, res.lossProb * 100f, res.sims
                )
                updateOpening()
                boardView.inputEnabled = !isGameOver()
                boardView.invalidate()
                updateStatus()
            }
        }
    }

    private fun updateEvalBar(whiteShare: Float) {
        (evalBarWhite.layoutParams as LinearLayout.LayoutParams).weight = whiteShare
        (evalBarBlack.layoutParams as LinearLayout.LayoutParams).weight = 1f - whiteShare
        evalBarWhite.requestLayout()
        evalBarBlack.requestLayout()
    }

    private fun isGameOver(): Boolean = board.isMated || board.isDraw || board.isStaleMate

    private fun updateStatus() {
        val mode = if (engine.isModelLoaded) "ONNX" else "Fallback"
        val turn = if (board.sideToMove == Side.WHITE) "Белые" else "Чёрные"
        statusText.text = when {
            board.isMated -> "Мат! Победили ${if (board.sideToMove == Side.WHITE) "Чёрные" else "Белые"} ($mode)"
            board.isDraw || board.isStaleMate -> "Ничья ($mode)"
            else -> "Ход: $turn ($mode)"
        }
    }

    override fun onDestroy() {
        engine.close()
        super.onDestroy()
    }
}
