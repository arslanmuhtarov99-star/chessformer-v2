package com.chessformer.app

import android.graphics.Color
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
    private lateinit var evalText: TextView
    private lateinit var evalBarWhite: View
    private lateinit var evalBarBlack: View
    private lateinit var strengthBtn: Button
    private lateinit var engine: OnnxChessEngine

    private var board = Board()
    private val moveHistory = ArrayList<Move>()
    private var simCount = 96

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
            setPadding(28, 48, 28, 28)
        }

        val titleText = TextView(this).apply {
            text = "ChessFormer Studio"
            textSize = 20f
            setTextColor(textPrimary)
            setPadding(0, 0, 0, 6)
        }

        statusText = TextView(this).apply {
            textSize = 15f
            setTextColor(textMuted)
            setPadding(0, 0, 0, 12)
        }

        val evalContainer = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                16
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

        evalText = TextView(this).apply {
            text = "WDL: —"
            textSize = 13f
            setTextColor(textMuted)
            setPadding(0, 0, 0, 16)
        }

        boardView = ChessBoardView(this).apply {
            board = this@MainActivity.board
            onMoveSelected = { mv ->
                this@MainActivity.board.doMove(mv)
                moveHistory.add(mv)
                lastMove = mv
                invalidate()
                updateStatus()
                if (!isGameOver()) {
                    playAiMove()
                }
            }
        }

        val btnRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            setPadding(0, 24, 0, 0)
        }

        fun makeBtn(label: String, bg: Int = cardDark, onClick: () -> Unit): Button {
            return Button(this).apply {
                text = label
                textSize = 13f
                setTextColor(textPrimary)
                setBackgroundColor(bg)
                setPadding(24, 16, 24, 16)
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
            boardView.board = board
            boardView.lastMove = null
            boardView.clearSelection()
            boardView.inputEnabled = true
            boardView.invalidate()
            evalText.text = "WDL: —"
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
                }
            }
            boardView.lastMove = moveHistory.lastOrNull()
            boardView.clearSelection()
            boardView.invalidate()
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

        root.addView(titleText)
        root.addView(statusText)
        root.addView(evalContainer)
        root.addView(evalText)
        root.addView(boardView)
        root.addView(btnRow)
        setContentView(root)
        updateStatus()
    }

    private fun playAiMove() {
        boardView.inputEnabled = false
        statusText.text = "ChessFormer думает (${simCount} MCTS)..."
        val boardSnapshot = board.clone()
        val sims = simCount
        thread {
            val res = engine.search(boardSnapshot, sims)
            runOnUiThread {
                val mv = res.move
                if (mv != null) {
                    board.doMove(mv)
                    moveHistory.add(mv)
                    boardView.lastMove = mv
                }
                val whiteWin = if (boardSnapshot.sideToMove == Side.WHITE) res.winProb else res.lossProb
                updateEvalBar(whiteWin.coerceIn(0.05f, 0.95f))
                evalText.text = String.format(
                    "W %.0f%% | D %.0f%% | L %.0f%% (%d sims)",
                    res.winProb * 100f, res.drawProb * 100f, res.lossProb * 100f, res.sims
                )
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
