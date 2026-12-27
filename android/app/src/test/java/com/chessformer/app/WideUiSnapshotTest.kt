package com.chessformer.app

import app.cash.paparazzi.DeviceConfig
import app.cash.paparazzi.Paparazzi
import com.chessformer.app.ui.ChessFormerContent
import com.chessformer.app.ui.theme.ChessFormerTheme
import org.junit.Rule
import org.junit.Test

class WideUiSnapshotTest {
    @get:Rule
    val paparazzi = Paparazzi(
        deviceConfig = DeviceConfig.NEXUS_10.copy(softButtons = false),
        theme = "android:Theme.Material.NoActionBar"
    )

    @Test
    fun tabletWideMidgame() {
        paparazzi.snapshot {
            ChessFormerTheme {
                ChessFormerContent(UiSnapshotTest.sampleState(), NoopActions)
            }
        }
    }

    @Test
    fun tabletWideBlunderPause() {
        val base = UiSnapshotTest.sampleState()
        paparazzi.snapshot {
            ChessFormerTheme {
                ChessFormerContent(
                    base.copy(
                        pausedOnBlunder = true,
                        coachTitle = "Зевок: Кf6-g4 ??",
                        coachText = "После этого хода соперник ставит мат в 1 ход.",
                        coachPv = "Потеря оценки: 0.74 · оценка белых 91%"
                    ),
                    NoopActions
                )
            }
        }
    }
}
