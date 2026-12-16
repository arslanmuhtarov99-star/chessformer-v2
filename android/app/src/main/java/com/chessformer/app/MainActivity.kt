package com.chessformer.app

import android.os.Bundle
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.github.bhlangonijr.chesslib.Board
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {
    private lateinit var boardView: ChessBoardView
    private lateinit var statusText: TextView
    private lateinit var engine: OnnxChessEngine
    private var board = Board()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        engine = OnnxChessEngine(this)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(24, 48, 24, 24)
        }

        statusText = TextView(this).apply {
            textSize = 18f
            setPadding(0, 0, 0, 24)
        }

        boardView = ChessBoardView(this).apply {
            board = this@MainActivity.board
            onMoveSelected = { mv ->
                this@MainActivity.board.doMove(mv)
                invalidate()
                updateStatus()
                if (!isGameOver()) {
                    playAiMove()
                }
            }
        }

        val resetBtn = Button(this).apply {
            text = "New Game"
            setOnClickListener {
                board = Board()
                boardView.board = board
                boardView.inputEnabled = true
                boardView.invalidate()
                updateStatus()
            }
        }

        root.addView(statusText)
        root.addView(boardView)
        root.addView(resetBtn)
        setContentView(root)
        updateStatus()
    }

    private fun playAiMove() {
        boardView.inputEnabled = false
        statusText.text = "ChessFormer thinking..."
        thread {
            val aiMove = engine.pickMove(board)
            runOnUiThread {
                if (aiMove != null) {
                    board.doMove(aiMove)
                }
                boardView.inputEnabled = !isGameOver()
                boardView.invalidate()
                updateStatus()
            }
        }
    }

    private fun isGameOver(): Boolean = board.isMated || board.isDraw || board.isStaleMate

    private fun updateStatus() {
        val mode = if (engine.isModelLoaded) "ONNX" else "Fallback"
        statusText.text = when {
            board.isMated -> "Checkmate! (${mode})"
            board.isDraw || board.isStaleMate -> "Draw (${mode})"
            else -> "${board.sideToMove} to move (${mode})"
        }
    }

    override fun onDestroy() {
        engine.close()
        super.onDestroy()
    }
}
