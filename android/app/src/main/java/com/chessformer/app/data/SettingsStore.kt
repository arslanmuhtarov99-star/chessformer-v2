package com.chessformer.app.data

import android.content.Context
import com.chessformer.app.analysis.MoveBadge
import com.chessformer.app.game.MoveRecord
import com.chessformer.app.game.Settings
import com.chessformer.app.engine.Tactics
import com.chessformer.app.game.Notation
import com.github.bhlangonijr.chesslib.Side
import org.json.JSONArray
import org.json.JSONObject

data class SavedGame(
    val playerSide: Side,
    val records: List<MoveRecord>,
    val flipped: Boolean
)

class SettingsStore(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("chessformer", Context.MODE_PRIVATE)

    fun loadSettings(): Settings = Settings(
        playerSide = if (prefs.getString("side", "w") == "b") Side.BLACK else Side.WHITE,
        difficultyIndex = prefs.getInt("difficulty", Settings().difficultyIndex).coerceIn(0, 4),
        themeIndex = prefs.getInt("theme", 0).coerceIn(0, 3),
        soundEnabled = prefs.getBoolean("sound", true),
        coachEnabled = prefs.getBoolean("coach", true),
        radarEnabled = prefs.getBoolean("radar", true),
        arrowsEnabled = prefs.getBoolean("arrows", true),
        bookEnabled = prefs.getBoolean("book", true)
    )

    fun saveSettings(s: Settings) {
        prefs.edit()
            .putString("side", if (s.playerSide == Side.WHITE) "w" else "b")
            .putInt("difficulty", s.difficultyIndex)
            .putInt("theme", s.themeIndex)
            .putBoolean("sound", s.soundEnabled)
            .putBoolean("coach", s.coachEnabled)
            .putBoolean("radar", s.radarEnabled)
            .putBoolean("arrows", s.arrowsEnabled)
            .putBoolean("book", s.bookEnabled)
            .apply()
    }

    fun saveGame(playerSide: Side, flipped: Boolean, records: List<MoveRecord>) {
        try {
            val arr = JSONArray()
            for (r in records) {
                val o = JSONObject()
                o.put("uci", Tactics.uci(r.move))
                o.put("san", r.san)
                o.put("ru", r.ru)
                o.put("fen", r.fenAfter)
                o.put("eval", r.evalWhite.toDouble())
                o.put("opening", r.opening)
                r.badge?.let { b ->
                    o.put("badgeCode", b.code)
                    o.put("badgeLabel", b.label)
                    o.put("badgeColor", b.color)
                }
                arr.put(o)
            }
            prefs.edit()
                .putString("game_side", if (playerSide == Side.WHITE) "w" else "b")
                .putBoolean("game_flipped", flipped)
                .putString("game_records", arr.toString())
                .apply()
        } catch (_: Exception) {
        }
    }

    fun loadGame(): SavedGame? {
        val raw = prefs.getString("game_records", null) ?: return null
        return try {
            val arr = JSONArray(raw)
            val records = ArrayList<MoveRecord>(arr.length())
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                val move = Notation.moveFromUci(o.getString("uci")) ?: continue
                val badge = if (o.has("badgeCode")) {
                    MoveBadge(o.getString("badgeCode"), o.getString("badgeLabel"), o.getLong("badgeColor"))
                } else null
                records.add(
                    MoveRecord(
                        move = move,
                        san = o.optString("san"),
                        ru = o.optString("ru"),
                        fenAfter = o.getString("fen"),
                        evalWhite = o.optDouble("eval", 0.5).toFloat(),
                        badge = badge,
                        opening = o.optString("opening", "")
                    )
                )
            }
            SavedGame(
                playerSide = if (prefs.getString("game_side", "w") == "b") Side.BLACK else Side.WHITE,
                records = records,
                flipped = prefs.getBoolean("game_flipped", false)
            )
        } catch (_: Exception) {
            null
        }
    }

    fun clearGame() {
        prefs.edit().remove("game_records").apply()
    }
}
