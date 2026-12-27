package com.chessformer.app

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.chessformer.app.data.SoundPlayer
import com.chessformer.app.game.GameViewModel
import com.chessformer.app.game.UiEvent
import com.chessformer.app.ui.ChessFormerApp
import com.chessformer.app.ui.theme.ChessFormerTheme
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val viewModel: GameViewModel by viewModels()
    private lateinit var soundPlayer: SoundPlayer

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        window.statusBarColor = Color.TRANSPARENT
        window.navigationBarColor = Color.TRANSPARENT
        WindowInsetsControllerCompat(window, window.decorView).apply {
            isAppearanceLightStatusBars = false
            isAppearanceLightNavigationBars = false
        }
        soundPlayer = SoundPlayer(this)

        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                viewModel.events.collect { event ->
                    if (event is UiEvent.PlaySound && viewModel.state.value.settings.soundEnabled) {
                        soundPlayer.play(event.kind)
                    }
                }
            }
        }

        setContent {
            ChessFormerTheme {
                ChessFormerApp(viewModel)
            }
        }
    }

    override fun onDestroy() {
        if (::soundPlayer.isInitialized) soundPlayer.release()
        super.onDestroy()
    }
}
