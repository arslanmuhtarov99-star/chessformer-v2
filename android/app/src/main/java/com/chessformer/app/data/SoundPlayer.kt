package com.chessformer.app.data

import android.content.Context
import android.media.AudioAttributes
import android.media.SoundPool
import com.chessformer.app.R

class SoundPlayer(context: Context) {
    private val pool: SoundPool = SoundPool.Builder()
        .setMaxStreams(4)
        .setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_GAME)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
        )
        .build()

    private val sounds = mapOf(
        "move" to pool.load(context, R.raw.snd_move, 1),
        "capture" to pool.load(context, R.raw.snd_capture, 1),
        "check" to pool.load(context, R.raw.snd_check, 1)
    )

    fun play(kind: String) {
        val id = sounds[kind] ?: return
        try {
            pool.play(id, 0.85f, 0.85f, 1, 0, 1f)
        } catch (_: Exception) {
        }
    }

    fun release() {
        try { pool.release() } catch (_: Exception) {}
    }
}
