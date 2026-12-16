import shutil
from pathlib import Path

ROOT = Path("ChessStudioAndroid")
ASSETS_SRC = Path("android_assets")


def write_file(rel_path: str, content: str):
    path = ROOT / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.lstrip("\n"), encoding="utf-8", newline="\n")


# =============================================================================
# 1. GITHUB ACTIONS WORKFLOW (ОБЛАЧНАЯ СБОРКА APK БЕЗ ANDROID STUDIO)
# =============================================================================
BUILD_YML = r"""
name: Build ChessStudio APK

on:
  push:
    branches: [ main, master ]
  workflow_dispatch:

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up JDK 17
        uses: actions/setup-java@v4
        with:
          java-version: '17'
          distribution: 'temurin'

      - name: Setup Gradle
        uses: gradle/actions/setup-gradle@v4
        with:
          gradle-version: '8.7'

      - name: Build Debug APK
        run: gradle assembleDebug --no-daemon

      - name: Upload APK
        uses: actions/upload-artifact@v4
        with:
          name: ChessStudio-APK
          path: app/build/outputs/apk/debug/app-debug.apk
"""

# =============================================================================
# 2. КОНФИГИ GRADLE И МАНИФЕСТ
# =============================================================================
SETTINGS_GRADLE = r"""
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "ChessStudioAndroid"
include(":app")
"""

ROOT_BUILD_GRADLE = r"""
plugins {
    id("com.android.application") version "8.5.2" apply false
    id("org.jetbrains.kotlin.android") version "1.9.24" apply false
}
"""

GRADLE_PROPERTIES = r"""
org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.useAndroidX=true
kotlin.code.style=official
android.nonTransitiveRClass=true
"""

APP_BUILD_GRADLE = r"""
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.chessstudio.ai"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.chessstudio.ai"
        minSdk = 26
        targetSdk = 34
        versionCode = 1
        versionName = "1.0"

        // Собираем под ARM64 (Dimensity 8400 Ultra и все современные Android) — APK легче на ~50 МБ
        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    androidResources {
        noCompress += "onnx"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.19.2")
}
"""

ANDROID_MANIFEST = r"""
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application
        android:allowBackup="true"
        android:label="ChessStudio AI"
        android:supportsRtl="true"
        android:theme="@style/Theme.ChessStudio">
        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:screenOrientation="portrait">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""

THEMES_XML = r"""
<resources>
    <style name="Theme.ChessStudio" parent="Theme.MaterialComponents.DayNight.NoActionBar">
        <item name="colorPrimary">#81B64C</item>
        <item name="colorPrimaryVariant">#5C8831</item>
        <item name="colorOnPrimary">#FFFFFF</item>
        <item name="android:windowBackground">#21201D</item>
        <item name="android:statusBarColor">#191816</item>
        <item name="android:navigationBarColor">#191816</item>
    </style>
</resources>
"""

# =============================================================================
# 3. ВЕКТОРНЫЕ ФИГУРЫ ANDROID (СТАУНТОН, ЧЁТКИЕ НА ЛЮБОМ ЭКРАНЕ)
# =============================================================================
def build_piece_drawables():
    drawables = {}
    for color in ("w", "b"):
        fill = "#FFFFFF" if color == "w" else "#262421"
        stroke = "#1E1C19" if color == "w" else "#0F0E0D"
        detail = "#1E1C19" if color == "w" else "#CFCCC6"

        def wrap(paths: str) -> str:
            return (
                '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
                '    android:width="45dp" android:height="45dp"\n'
                '    android:viewportWidth="45" android:viewportHeight="45">\n'
                f'{paths}\n'
                '</vector>\n'
            )

        drawables[f"piece_{color}p.xml"] = wrap(
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.6" '
            'android:strokeLineCap="round" '
            'android:pathData="M22.5,9 C20.29,9 18.5,10.79 18.5,13 C18.5,13.89 18.79,14.71 19.28,15.38 '
            'C17.33,16.5 16,18.59 16,21 C16,23.03 16.94,24.84 18.41,26.03 '
            'C15.41,27.09 11,31.58 11,39.5 L34,39.5 C34,31.58 29.59,27.09 26.59,26.03 '
            'C28.06,24.84 29,23.03 29,21 C29,18.59 27.67,16.5 25.72,15.38 '
            'C26.21,14.71 26.5,13.89 26.5,13 C26.5,10.79 24.71,9 22.5,9 Z"/>'
        )

        drawables[f"piece_{color}r.xml"] = wrap(
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M9,39 L36,39 L36,36 L9,36 Z M12,36 L12,32 L33,32 L33,36 Z '
            'M11,14 L11,9 L15,9 L15,11 L20,11 L20,9 L25,9 L25,11 L30,11 L30,9 L34,9 L34,14 Z '
            'M34,14 L31,17 L14,17 L11,14 Z M31,17 L31,29.5 L14,29.5 L14,17 Z '
            'M31,29.5 L32.5,32 L12.5,32 L14,29.5 Z"/>\n'
            f'    <path android:strokeColor="{detail}" android:strokeWidth="1.1" '
            'android:pathData="M12,35.5 L33,35.5 M13,31.5 L32,31.5 M14,29.5 L31,29.5 M14,16.5 L31,16.5 M11,14 L34,14"/>'
        )

        drawables[f"piece_{color}n.xml"] = wrap(
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M22,10 C32.5,11 38.5,18 38,39 L15,39 C15,30 25,32.5 23,18 Z"/>\n'
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M24,18 C24.38,20.91 18.45,25.37 16,27 C13,29 13.18,31.34 11,31 '
            'C9.96,30.06 12.41,27.96 11,28 C10,28 11.19,29.23 10,30 C9,30 6,31 6,26 '
            'C6,24 12,14 12,14 C12,14 13.89,12.1 14,10.5 C13.27,9.51 13.5,8.5 13.5,7.5 '
            'C14.5,6.5 16.5,10 16.5,10 L18.5,10 C18.5,10 19.28,8.01 21,7 C22,7 22,10 22,10"/>\n'
            f'    <path android:fillColor="{detail}" '
            'android:pathData="M15,14.3 A1.2,1.2 0 1,0 15,16.7 A1.2,1.2 0 1,0 15,14.3 Z"/>'
        )

        drawables[f"piece_{color}b.xml"] = wrap(
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M9,36 C12.39,35.03 19.11,36.43 22.5,34 C25.89,36.43 32.61,35.03 36,36 '
            'C36,36 37.65,36.54 39,38 C38.32,38.97 37.35,38.99 36,38.5 C32.61,37.53 25.89,38.96 22.5,37.5 '
            'C19.11,38.96 12.39,37.53 9,38.5 C7.65,38.99 6.68,38.97 6,38 C7.35,36.54 9,36 9,36 Z"/>\n'
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M15,32 C17.5,34.5 27.5,34.5 30,32 C30.5,30.5 30,30 30,30 '
            'C30,27.5 27.5,26 27.5,26 C33,24.5 33.5,14.5 22.5,10.5 C11.5,14.5 12,24.5 17.5,26 '
            'C17.5,26 15,27.5 15,30 C15,30 14.5,30.5 15,32 Z"/>\n'
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:pathData="M22.5,5.5 A2.5,2.5 0 1,0 22.5,10.5 A2.5,2.5 0 1,0 22.5,5.5 Z"/>\n'
            f'    <path android:strokeColor="{detail}" android:strokeWidth="1.5" android:strokeLineCap="round" '
            'android:pathData="M17.5,26 L27.5,26 M15,30 L30,30 M22.5,15.5 L22.5,20.5 M20,18 L25,18"/>'
        )

        drawables[f"piece_{color}q.xml"] = wrap(
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M6,9.7 A2.3,2.3 0 1,0 6,14.3 A2.3,2.3 0 1,0 6,9.7 Z '
            'M14,6.7 A2.3,2.3 0 1,0 14,11.3 A2.3,2.3 0 1,0 14,6.7 Z '
            'M22.5,5.7 A2.3,2.3 0 1,0 22.5,10.3 A2.3,2.3 0 1,0 22.5,5.7 Z '
            'M31,6.7 A2.3,2.3 0 1,0 31,11.3 A2.3,2.3 0 1,0 31,6.7 Z '
            'M39,9.7 A2.3,2.3 0 1,0 39,14.3 A2.3,2.3 0 1,0 39,9.7 Z"/>\n'
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M9,26 C17.5,24.5 30,24.5 36,26 L38.5,13.5 L31,25 L30.7,10.9 L25.5,24.5 '
            'L22.5,10 L19.5,24.5 L14.3,10.9 L14,25 L6.5,13.5 L9,26 Z"/>\n'
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M9,26 C9,28 10.5,28 11.5,30 C12.5,31.5 12.5,31 12,33.5 '
            'C10.5,34.5 10.5,36 10.5,36 C9,37.5 11,38.5 11,38.5 C17.5,39.5 27.5,39.5 34,38.5 '
            'C34,38.5 35.5,37.5 34,36 C34,36 34.5,34.5 33,33.5 C32.5,31 32.5,31.5 33.5,30 '
            'C34.5,28 36,28 36,26 C27.5,24.5 17.5,24.5 9,26 Z"/>\n'
            f'    <path android:strokeColor="{detail}" android:strokeWidth="1.2" '
            'android:pathData="M11.5,30 C15,29 30,29 33.5,30 M12,33.5 C18,32.5 27,32.5 33,33.5"/>'
        )

        drawables[f"piece_{color}k.xml"] = wrap(
            f'    <path android:strokeColor="{stroke}" android:strokeWidth="1.8" android:strokeLineCap="round" '
            'android:pathData="M22.5,11.63 L22.5,6 M20,8 L25,8"/>\n'
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M22.5,25 C22.5,25 27,17.5 25.5,14.5 C25.5,14.5 24.5,12 22.5,12 '
            'C20.5,12 19.5,14.5 19.5,14.5 C18,17.5 22.5,25 22.5,25 Z"/>\n'
            f'    <path android:fillColor="{fill}" android:strokeColor="{stroke}" android:strokeWidth="1.5" '
            'android:strokeLineCap="round" android:strokeLineJoin="round" '
            'android:pathData="M11.5,37 C17,40.5 27,40.5 32.5,37 L32.5,30 C32.5,30 41.5,25.5 38.5,19.5 '
            'C34.5,13 25,16 22.5,23.5 L22.5,27 L22.5,23.5 C19,16 9.5,13 6.5,19.5 '
            'C3.5,25.5 11.5,29.5 11.5,29.5 L11.5,37 Z"/>\n'
            f'    <path android:strokeColor="{detail}" android:strokeWidth="1.2" '
            'android:pathData="M11.5,30 C17,27 27,27 32.5,30 M11.5,33.5 C17,30.5 27,30.5 32.5,33.5"/>'
        )
    return drawables


# =============================================================================
# 4. CHESSBOARD.KT — ПОЛНЫЕ ПРАВИЛА ШАХМАТ + ТОЧНЫЙ ПОРТ CHESS_UTILS.PY
# =============================================================================
CHESS_BOARD_KT = r"""
package com.chessstudio.ai

import kotlin.math.abs

data class ChessMove(val from: Int, val to: Int, val promo: Int = 0) {
    fun toUci(): String {
        val sb = StringBuilder(5)
        sb.append(('a'.code + (from and 7)).toChar())
        sb.append(('1'.code + (from ushr 3)).toChar())
        sb.append(('a'.code + (to and 7)).toChar())
        sb.append(('1'.code + (to ushr 3)).toChar())
        when (promo) {
            ChessBoard.QUEEN -> sb.append('q')
            ChessBoard.ROOK -> sb.append('r')
            ChessBoard.BISHOP -> sb.append('b')
            ChessBoard.KNIGHT -> sb.append('n')
        }
        return sb.toString()
    }

    fun mirrored(): ChessMove = ChessMove(from xor 56, to xor 56, promo)

    companion object {
        fun fromUci(u: String): ChessMove {
            val f = (u[0] - 'a') + ((u[1] - '1') * 8)
            val t = (u[2] - 'a') + ((u[3] - '1') * 8)
            val p = if (u.length >= 5) {
                when (u[4]) {
                    'q' -> ChessBoard.QUEEN
                    'r' -> ChessBoard.ROOK
                    'b' -> ChessBoard.BISHOP
                    'n' -> ChessBoard.KNIGHT
                    else -> 0
                }
            } else 0
            return ChessMove(f, t, p)
        }
    }
}

class ChessBoard(
    val sq: IntArray = IntArray(64),
    var turn: Int = WHITE,
    var castling: Int = 15,      // 1=WK, 2=WQ, 4=BK, 8=BQ
    var epSquare: Int = -1,
    var halfMoveClock: Int = 0,
    var fullMoveNumber: Int = 1
) {
    companion object {
        const val WHITE = 0
        const val BLACK = 1

        const val EMPTY = 0
        const val PAWN = 1
        const val KNIGHT = 2
        const val BISHOP = 3
        const val ROOK = 4
        const val QUEEN = 5
        const val KING = 6

        val PIECE_VALUES = intArrayOf(0, 1, 3, 3, 5, 9, 0)
        private val PIECE_RU = arrayOf("", "", "К", "С", "Л", "Ф", "Кр")
        private val KNIGHT_DR = intArrayOf(-2, -2, -1, -1, 1, 1, 2, 2)
        private val KNIGHT_DF = intArrayOf(-1, 1, -2, 2, -2, 2, -1, 1)
        private val BISHOP_DR = intArrayOf(-1, -1, 1, 1)
        private val BISHOP_DF = intArrayOf(-1, 1, -1, 1)
        private val ROOK_DR = intArrayOf(-1, 1, 0, 0)
        private val ROOK_DF = intArrayOf(0, 0, -1, 1)

        fun pieceColor(p: Int): Int = if (p in 1..6) WHITE else BLACK
        fun pieceType(p: Int): Int = if (p == 0) 0 else if (p <= 6) p else p - 6
        fun makePiece(color: Int, type: Int): Int = if (color == WHITE) type else type + 6

        fun starting(): ChessBoard {
            val b = ChessBoard()
            val back = intArrayOf(ROOK, KNIGHT, BISHOP, QUEEN, KING, BISHOP, KNIGHT, ROOK)
            for (f in 0..7) {
                b.sq[f] = makePiece(WHITE, back[f])
                b.sq[8 + f] = makePiece(WHITE, PAWN)
                b.sq[48 + f] = makePiece(BLACK, PAWN)
                b.sq[56 + f] = makePiece(BLACK, back[f])
            }
            return b
        }
    }

    fun copy(): ChessBoard = ChessBoard(sq.copyOf(), turn, castling, epSquare, halfMoveClock, fullMoveNumber)

    fun kingSquare(color: Int): Int {
        val k = makePiece(color, KING)
        for (i in 0..63) if (sq[i] == k) return i
        return -1
    }

    fun isSquareAttacked(target: Int, byColor: Int): Boolean {
        val tr = target ushr 3
        val tf = target and 7

        // Пешки
        val pawn = makePiece(byColor, PAWN)
        val pRank = if (byColor == WHITE) tr - 1 else tr + 1
        if (pRank in 0..7) {
            if (tf > 0 && sq[(pRank shl 3) or (tf - 1)] == pawn) return true
            if (tf < 7 && sq[(pRank shl 3) or (tf + 1)] == pawn) return true
        }

        // Кони
        val knight = makePiece(byColor, KNIGHT)
        for (i in 0..7) {
            val nr = tr + KNIGHT_DR[i]
            val nf = tf + KNIGHT_DF[i]
            if (nr in 0..7 && nf in 0..7 && sq[(nr shl 3) or nf] == knight) return true
        }

        // Король
        val king = makePiece(byColor, KING)
        for (dr in -1..1) {
            for (df in -1..1) {
                if (dr == 0 && df == 0) continue
                val nr = tr + dr
                val nf = tf + df
                if (nr in 0..7 && nf in 0..7 && sq[(nr shl 3) or nf] == king) return true
            }
        }

        // Слоны + Ферзи
        val bishop = makePiece(byColor, BISHOP)
        val queen = makePiece(byColor, QUEEN)
        for (d in 0..3) {
            var nr = tr + BISHOP_DR[d]
            var nf = tf + BISHOP_DF[d]
            while (nr in 0..7 && nf in 0..7) {
                val p = sq[(nr shl 3) or nf]
                if (p != EMPTY) {
                    if (p == bishop || p == queen) return true
                    break
                }
                nr += BISHOP_DR[d]
                nf += BISHOP_DF[d]
            }
        }

        // Ладьи + Ферзи
        val rook = makePiece(byColor, ROOK)
        for (d in 0..3) {
            var nr = tr + ROOK_DR[d]
            var nf = tf + ROOK_DF[d]
            while (nr in 0..7 && nf in 0..7) {
                val p = sq[(nr shl 3) or nf]
                if (p != EMPTY) {
                    if (p == rook || p == queen) return true
                    break
                }
                nr += ROOK_DR[d]
                nf += ROOK_DF[d]
            }
        }
        return false
    }

    fun isInCheck(color: Int = turn): Boolean {
        val ksq = kingSquare(color)
        return ksq >= 0 && isSquareAttacked(ksq, color xor 1)
    }

    fun isCapture(move: ChessMove): Boolean {
        if (sq[move.to] != EMPTY) return true
        return pieceType(sq[move.from]) == PAWN && move.to == epSquare
    }

    fun push(move: ChessMove) {
        val piece = sq[move.from]
        val type = pieceType(piece)
        val captured = sq[move.to]
        val oldEp = epSquare
        epSquare = -1

        // Взятие на проходе
        if (type == PAWN && move.to == oldEp) {
            val capSq = if (turn == WHITE) move.to - 8 else move.to + 8
            sq[capSq] = EMPTY
        }

        // Двойной ход пешкой -> выставляем поле ep (как в python-chess)
        if (type == PAWN && abs(move.to - move.from) == 16) {
            epSquare = (move.from + move.to) / 2
        }

        // Перемещаем фигуру (с превращением)
        sq[move.from] = EMPTY
        sq[move.to] = if (move.promo != 0) makePiece(turn, move.promo) else piece

        // Рокировка — двигаем ладью
        if (type == KING && abs(move.to - move.from) == 2) {
            when (move.to) {
                6 -> { sq[5] = sq[7]; sq[7] = EMPTY }
                2 -> { sq[3] = sq[0]; sq[0] = EMPTY }
                62 -> { sq[61] = sq[63]; sq[63] = EMPTY }
                58 -> { sq[59] = sq[56]; sq[56] = EMPTY }
            }
        }

        // Обновляем права рокировки
        if (move.from == 4 || move.to == 4) castling = castling and 3.inv()
        if (move.from == 7 || move.to == 7) castling = castling and 1.inv()
        if (move.from == 0 || move.to == 0) castling = castling and 2.inv()
        if (move.from == 60 || move.to == 60) castling = castling and 12.inv()
        if (move.from == 63 || move.to == 63) castling = castling and 4.inv()
        if (move.from == 56 || move.to == 56) castling = castling and 8.inv()

        halfMoveClock = if (type == PAWN || captured != EMPTY || (type == PAWN && move.to == oldEp)) 0 else halfMoveClock + 1
        if (turn == BLACK) fullMoveNumber++
        turn = turn xor 1
    }

    fun legalMoves(): List<ChessMove> {
        val pseudo = ArrayList<ChessMove>(40)
        val opp = turn xor 1
        val pawnDir = if (turn == WHITE) 1 else -1
        val startRank = if (turn == WHITE) 1 else 6
        val promoRank = if (turn == WHITE) 7 else 0

        for (from in 0..63) {
            val p = sq[from]
            if (p == EMPTY || pieceColor(p) != turn) continue
            val r = from ushr 3
            val f = from and 7
            when (pieceType(p)) {
                PAWN -> {
                    val nr = r + pawnDir
                    if (nr in 0..7) {
                        val one = (nr shl 3) or f
                        if (sq[one] == EMPTY) {
                            addPawnMoves(pseudo, from, one, nr == promoRank)
                            if (r == startRank) {
                                val two = ((r + 2 * pawnDir) shl 3) or f
                                if (sq[two] == EMPTY) pseudo.add(ChessMove(from, two))
                            }
                        }
                        for (df in intArrayOf(-1, 1)) {
                            val nf = f + df
                            if (nf in 0..7) {
                                val capSq = (nr shl 3) or nf
                                val tp = sq[capSq]
                                if ((tp != EMPTY && pieceColor(tp) == opp) || capSq == epSquare) {
                                    addPawnMoves(pseudo, from, capSq, nr == promoRank)
                                }
                            }
                        }
                    }
                }
                KNIGHT -> {
                    for (i in 0..7) {
                        val nr = r + KNIGHT_DR[i]
                        val nf = f + KNIGHT_DF[i]
                        if (nr in 0..7 && nf in 0..7) {
                            val to = (nr shl 3) or nf
                            if (sq[to] == EMPTY || pieceColor(sq[to]) == opp) pseudo.add(ChessMove(from, to))
                        }
                    }
                }
                BISHOP -> addSliderMoves(pseudo, from, r, f, BISHOP_DR, BISHOP_DF, opp)
                ROOK -> addSliderMoves(pseudo, from, r, f, ROOK_DR, ROOK_DF, opp)
                QUEEN -> {
                    addSliderMoves(pseudo, from, r, f, BISHOP_DR, BISHOP_DF, opp)
                    addSliderMoves(pseudo, from, r, f, ROOK_DR, ROOK_DF, opp)
                }
                KING -> {
                    for (dr in -1..1) {
                        for (df in -1..1) {
                            if (dr == 0 && df == 0) continue
                            val nr = r + dr
                            val nf = f + df
                            if (nr in 0..7 && nf in 0..7) {
                                val to = (nr shl 3) or nf
                                if (sq[to] == EMPTY || pieceColor(sq[to]) == opp) pseudo.add(ChessMove(from, to))
                            }
                        }
                    }
                    // Рокировки
                    if (turn == WHITE && from == 4 && !isSquareAttacked(4, BLACK)) {
                        if ((castling and 1) != 0 && sq[5] == EMPTY && sq[6] == EMPTY &&
                            !isSquareAttacked(5, BLACK) && !isSquareAttacked(6, BLACK)
                        ) pseudo.add(ChessMove(4, 6))
                        if ((castling and 2) != 0 && sq[3] == EMPTY && sq[2] == EMPTY && sq[1] == EMPTY &&
                            !isSquareAttacked(3, BLACK) && !isSquareAttacked(2, BLACK)
                        ) pseudo.add(ChessMove(4, 2))
                    } else if (turn == BLACK && from == 60 && !isSquareAttacked(60, WHITE)) {
                        if ((castling and 4) != 0 && sq[61] == EMPTY && sq[62] == EMPTY &&
                            !isSquareAttacked(61, WHITE) && !isSquareAttacked(62, WHITE)
                        ) pseudo.add(ChessMove(60, 62))
                        if ((castling and 8) != 0 && sq[59] == EMPTY && sq[58] == EMPTY && sq[57] == EMPTY &&
                            !isSquareAttacked(59, WHITE) && !isSquareAttacked(58, WHITE)
                        ) pseudo.add(ChessMove(60, 58))
                    }
                }
            }
        }

        val legal = ArrayList<ChessMove>(pseudo.size)
        for (m in pseudo) {
            val tmp = copy()
            tmp.push(m)
            if (!tmp.isInCheck(turn)) legal.add(m)
        }
        return legal
    }

    private fun addPawnMoves(out: MutableList<ChessMove>, from: Int, to: Int, isPromo: Boolean) {
        if (isPromo) {
            out.add(ChessMove(from, to, QUEEN))
            out.add(ChessMove(from, to, ROOK))
            out.add(ChessMove(from, to, BISHOP))
            out.add(ChessMove(from, to, KNIGHT))
        } else {
            out.add(ChessMove(from, to))
        }
    }

    private fun addSliderMoves(
        out: MutableList<ChessMove>, from: Int, r: Int, f: Int,
        drs: IntArray, dfs: IntArray, opp: Int
    ) {
        for (d in 0..3) {
            var nr = r + drs[d]
            var nf = f + dfs[d]
            while (nr in 0..7 && nf in 0..7) {
                val to = (nr shl 3) or nf
                val p = sq[to]
                if (p == EMPTY) {
                    out.add(ChessMove(from, to))
                } else {
                    if (pieceColor(p) == opp) out.add(ChessMove(from, to))
                    break
                }
                nr += drs[d]
                nf += dfs[d]
            }
        }
    }

    fun isInsufficientMaterial(): Boolean {
        var minors = 0
        for (p in sq) {
            if (p == EMPTY) continue
            val t = pieceType(p)
            if (t == PAWN || t == ROOK || t == QUEEN) return false
            if (t == KNIGHT || t == BISHOP) minors++
        }
        return minors <= 1
    }

    fun isCheckmate(): Boolean = isInCheck() && legalMoves().isEmpty()
    fun isStalemate(): Boolean = !isInCheck() && legalMoves().isEmpty()
    fun isDraw(): Boolean = halfMoveClock >= 100 || isInsufficientMaterial() || isStalemate()
    fun isGameOver(): Boolean = legalMoves().isEmpty() || halfMoveClock >= 100 || isInsufficientMaterial()

    /**
     * Точная копия encode_board + enc65_to_enc69 из chess_utils.py и export_onnx.py:
     *   [0..63] — фигуры канонической доски (0=пусто, 1..6=свои, 7..12=чужие)
     *   [64..67] — рокировки (свои K, Q, чужие K, Q)
     *   [68] — столбец en passant (0=нет, 1..8=a..h)
     */
    fun encode69(): LongArray {
        val out = LongArray(69)
        if (turn == WHITE) {
            for (i in 0..63) out[i] = sq[i].toLong()
            out[64] = if ((castling and 1) != 0) 1L else 0L
            out[65] = if ((castling and 2) != 0) 1L else 0L
            out[66] = if ((castling and 4) != 0) 1L else 0L
            out[67] = if ((castling and 8) != 0) 1L else 0L
        } else {
            for (i in 0..63) {
                val p = sq[i]
                if (p != EMPTY) {
                    val flippedPiece = if (p <= 6) p + 6 else p - 6
                    out[i xor 56] = flippedPiece.toLong()
                }
            }
            out[64] = if ((castling and 4) != 0) 1L else 0L
            out[65] = if ((castling and 8) != 0) 1L else 0L
            out[66] = if ((castling and 1) != 0) 1L else 0L
            out[67] = if ((castling and 2) != 0) 1L else 0L
        }
        out[68] = if (epSquare == -1) 0L else ((epSquare and 7) + 1).toLong()
        return out
    }

    fun cacheKey(): String {
        val enc = encode69()
        val sb = StringBuilder(69)
        for (v in enc) sb.append((48 + v.toInt()).toChar())
        return sb.toString()
    }

    fun moveToRu(move: ChessMove): String {
        val p = sq[move.from]
        val t = pieceType(p)
        if (t == KING && abs(move.to - move.from) == 2) {
            return if ((move.to and 7) == 6) "0-0" else "0-0-0"
        }
        val sep = if (isCapture(move)) "x" else "-"
        val u = move.toUci()
        var s = "${PIECE_RU[t]}${u.substring(0, 2)}$sep${u.substring(2, 4)}"
        if (move.promo != 0) s += "=${PIECE_RU[move.promo]}"
        return s
    }

    fun computeMaterialAndCaptures(): Triple<List<Int>, List<Int>, Int> {
        val start = intArrayOf(0, 8, 2, 2, 2, 1, 1)
        val wCur = IntArray(7)
        val bCur = IntArray(7)
        var wMat = 0
        var bMat = 0
        for (p in sq) {
            if (p == EMPTY) continue
            val t = pieceType(p)
            if (pieceColor(p) == WHITE) {
                wCur[t]++
                wMat += PIECE_VALUES[t]
            } else {
                bCur[t]++
                bMat += PIECE_VALUES[t]
            }
        }
        val order = intArrayOf(QUEEN, ROOK, BISHOP, KNIGHT, PAWN)
        val capByWhite = ArrayList<Int>()
        val capByBlack = ArrayList<Int>()
        for (t in order) {
            repeat((start[t] - bCur[t]).coerceAtLeast(0)) { capByWhite.add(makePiece(BLACK, t)) }
            repeat((start[t] - wCur[t]).coerceAtLeast(0)) { capByBlack.add(makePiece(WHITE, t)) }
        }
        return Triple(capByWhite, capByBlack, wMat - bMat)
    }
}
"""

# =============================================================================
# 5. ONNXCHESSENGINE.KT — ИНФЕРЕНС ONNX + БАТЧЕВЫЙ MCTS (VIRTUAL LOSS)
# =============================================================================
ONNX_ENGINE_KT = r"""
package com.chessstudio.ai

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import org.json.JSONObject
import java.io.File
import java.nio.LongBuffer
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.sqrt
import kotlin.random.Random

data class EvalOutput(
    val moveProbs: List<Pair<ChessMove, Float>>,
    val wdl: FloatArray, // [loss, draw, win] для стороны на ходу
    val value: Float     // [-1, +1] для стороны на ходу
)

data class MoveResult(
    val move: ChessMove,
    val value: Float,
    val wdl: FloatArray,
    val candidates: List<Pair<ChessMove, Float>>,
    val ms: Long,
    val simsDone: Int
)

private class MctsNode(val prior: Float) {
    var visits: Int = 0
    var valueSum: Float = 0f
    var expanded: Boolean = false
    val children = HashMap<ChessMove, MctsNode>()
    fun qValue(): Float = if (visits > 0) valueSum / visits else 0f
}

class OnnxChessEngine(private val context: Context) {
    private val env = OrtEnvironment.getEnvironment()
    private var session: OrtSession? = null
    private lateinit var uciMoves: List<String>
    private lateinit var uciToIdx: HashMap<String, Int>
    var estEloRaw: Int = 0
    var estEloMcts: Int = 0
    var isReady: Boolean = false
        private set

    private val evalCache = object : LinkedHashMap<String, Pair<FloatArray, FloatArray>>(2048, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, Pair<FloatArray, FloatArray>>?): Boolean {
            return size > 6000
        }
    }

    fun load() {
        uciMoves = context.assets.open("uci_moves.txt").bufferedReader().readLines()
            .map { it.trim() }.filter { it.isNotEmpty() }
        uciToIdx = HashMap(uciMoves.size * 2)
        uciMoves.forEachIndexed { idx, u -> uciToIdx[u] = idx }

        runCatching {
            val txt = context.assets.open("model_meta.json").bufferedReader().readText()
            val obj = JSONObject(txt)
            estEloRaw = obj.optInt("est_elo_raw", 0)
            estEloMcts = obj.optInt("est_elo_mcts", 0)
        }

        // Копируем ONNX один раз во внутренний кэш, чтобы загружать с диска без дублирования в RAM
        val modelFile = File(context.filesDir, "chessformer_fp32.onnx")
        val assetFd = context.assets.openFd("chessformer_fp32.onnx")
        val assetSize = assetFd.length
        assetFd.close()

        if (!modelFile.exists() || modelFile.length() != assetSize) {
            context.assets.open("chessformer_fp32.onnx").use { inp ->
                modelFile.outputStream().use { out -> inp.copyTo(out, 256 * 1024) }
            }
        }

        val opts = OrtSession.SessionOptions().apply {
            setIntraOpNumThreads(4)
            setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
        }
        session = env.createSession(modelFile.absolutePath, opts)
        isReady = true
    }

    @Synchronized
    fun evaluateBatch(boards: List<ChessBoard>): List<EvalOutput> {
        val sess = session ?: error("Model not loaded")
        if (boards.isEmpty()) return emptyList()

        val rawOut = arrayOfNulls<Pair<FloatArray, FloatArray>>(boards.size)
        val missIdx = ArrayList<Int>()
        val missKeys = ArrayList<String>()
        val missEncs = ArrayList<LongArray>()

        for (i in boards.indices) {
            val key = boards[i].cacheKey()
            val cached = evalCache[key]
            if (cached != null) {
                rawOut[i] = cached
            } else {
                missIdx.add(i)
                missKeys.add(key)
                missEncs.add(boards[i].encode69())
            }
        }

        if (missIdx.isNotEmpty()) {
            val bs = missIdx.size
            val flat = LongArray(bs * 69)
            for (k in 0 until bs) {
                System.arraycopy(missEncs[k], 0, flat, k * 69, 69)
            }
            val tensor = OnnxTensor.createTensor(env, LongBuffer.wrap(flat), longArrayOf(bs.toLong(), 69L))
            tensor.use { inp ->
                sess.run(mapOf("board_input" to inp)).use { res ->
                    val pBuf = (res[0] as OnnxTensor).floatBuffer
                    val wBuf = (res[1] as OnnxTensor).floatBuffer
                    val allP = FloatArray(pBuf.remaining()).also { pBuf.get(it) }
                    val allW = FloatArray(wBuf.remaining()).also { wBuf.get(it) }
                    val numMoves = uciMoves.size

                    for (k in 0 until bs) {
                        val pSlice = allP.copyOfRange(k * numMoves, (k + 1) * numMoves)
                        val wSlice = allW.copyOfRange(k * 3, (k + 1) * 3)
                        val entry = Pair(pSlice, wSlice)
                        evalCache[missKeys[k]] = entry
                        rawOut[missIdx[k]] = entry
                    }
                }
            }
        }

        val out = ArrayList<EvalOutput>(boards.size)
        for (i in boards.indices) {
            val b = boards[i]
            val (pLogits, wdl) = rawOut[i]!!
            val legal = b.legalMoves()
            val value = wdl[2] - wdl[0]
            if (legal.isEmpty()) {
                out.add(EvalOutput(emptyList(), wdl, value))
                continue
            }

            val scores = FloatArray(legal.size)
            var maxLogit = Float.NEGATIVE_INFINITY
            for (j in legal.indices) {
                val cm = if (b.turn == ChessBoard.BLACK) legal[j].mirrored() else legal[j]
                val idx = uciToIdx[cm.toUci()]
                val lg = if (idx != null) pLogits[idx] else -20f
                scores[j] = lg
                if (lg > maxLogit) maxLogit = lg
            }

            var sumExp = 0.0
            val exps = FloatArray(legal.size)
            for (j in legal.indices) {
                val e = exp((scores[j] - maxLogit).toDouble()).toFloat()
                exps[j] = e
                sumExp += e
            }
            val inv = if (sumExp > 0.0) (1.0 / sumExp).toFloat() else (1f / legal.size)
            val pairs = ArrayList<Pair<ChessMove, Float>>(legal.size)
            for (j in legal.indices) {
                pairs.add(Pair(legal[j], exps[j] * inv))
            }
            pairs.sortByDescending { it.second }
            out.add(EvalOutput(pairs, wdl, value))
        }
        return out
    }

    fun evaluateBoard(board: ChessBoard): EvalOutput = evaluateBatch(listOf(board))[0]

    fun chooseMove(
        board: ChessBoard,
        mctsSims: Int = 64,
        temperature: Float = 0.12f,
        cPuct: Float = 1.6f,
        batchSize: Int = 8,
        maxTimeMs: Long = 5000L,
        stopCheck: () -> Boolean = { false }
    ): MoveResult? {
        val t0 = System.currentTimeMillis()
        val legal = board.legalMoves()
        if (legal.isEmpty()) return null

        if (legal.size == 1) {
            val ev = evaluateBoard(board)
            return MoveResult(legal[0], ev.value, ev.wdl, listOf(legal[0] to 1f), System.currentTimeMillis() - t0, 1)
        }

        // Режим 0-ply (чистая интуиция нейросети)
        if (mctsSims <= 0) {
            val ev = evaluateBoard(board)
            val chosen = sampleFromPairs(ev.moveProbs, temperature)
            return MoveResult(chosen, ev.value, ev.wdl, ev.moveProbs.take(4), System.currentTimeMillis() - t0, 0)
        }

        // Батчевый MCTS (Virtual Loss)
        val root = MctsNode(1f)
        val rootEv = evaluateBoard(board)
        root.expanded = true
        for ((m, pr) in rootEv.moveProbs) {
            root.children[m] = MctsNode(pr)
        }
        root.visits = 1
        root.valueSum = rootEv.value

        var done = 0
        val effBatch = batchSize.coerceIn(1, mctsSims)

        while (done < mctsSims) {
            if (stopCheck()) return null
            if (done > 0 && (System.currentTimeMillis() - t0) >= maxTimeMs) break

            val curBatch = minOf(effBatch, mctsSims - done)
            val pendingPaths = ArrayList<Triple<Int, List<MctsNode>, MctsNode>>(curBatch)
            val uniqueLeaves = LinkedHashMap<MctsNode, ChessBoard>()
            val terminalVals = HashMap<Int, Float>()

            for (pIdx in 0 until curBatch) {
                var node = root
                val sim = board.copy()
                val path = ArrayList<MctsNode>(12)
                path.add(node)

                while (node.expanded && node.children.isNotEmpty()) {
                    val sqrtN = sqrt(node.visits.toFloat())
                    var bestSc = Float.NEGATIVE_INFINITY
                    var bestMv: ChessMove? = null
                    var bestCh: MctsNode? = null
                    for ((mv, ch) in node.children) {
                        val q = if (ch.visits > 0) -ch.qValue() else -0.05f
                        val u = cPuct * ch.prior * sqrtN / (1f + ch.visits)
                        val sc = q + u
                        if (sc > bestSc) {
                            bestSc = sc
                            bestMv = mv
                            bestCh = ch
                        }
                    }
                    sim.push(bestMv!!)
                    node = bestCh!!
                    path.add(node)
                }

                // Virtual Loss
                for (i in 1 until path.size) {
                    path[i].visits += 1
                    path[i].valueSum += 1f
                }

                if (sim.isGameOver()) {
                    terminalVals[pIdx] = if (sim.isCheckmate()) -1f else 0f
                } else if (!uniqueLeaves.containsKey(node)) {
                    uniqueLeaves[node] = sim
                }
                pendingPaths.add(Triple(pIdx, path, node))
            }

            val leafValMap = HashMap<MctsNode, Float>()
            if (uniqueLeaves.isNotEmpty()) {
                val leafNodes = uniqueLeaves.keys.toList()
                val leafBoards = uniqueLeaves.values.toList()
                val evals = evaluateBatch(leafBoards)
                for (k in leafNodes.indices) {
                    val lnNode = leafNodes[k]
                    val ev = evals[k]
                    if (!lnNode.expanded) {
                        lnNode.expanded = true
                        for ((mv, pr) in ev.moveProbs) {
                            lnNode.children[mv] = MctsNode(pr)
                        }
                    }
                    leafValMap[lnNode] = ev.value
                }
            }

            for ((pIdx, path, leafNode) in pendingPaths) {
                for (i in 1 until path.size) {
                    path[i].visits -= 1
                    path[i].valueSum -= 1f
                }
                var v = terminalVals[pIdx] ?: leafValMap[leafNode] ?: 0f
                for (i in path.size - 1 downTo 0) {
                    path[i].visits += 1
                    path[i].valueSum += v
                    v = -v
                }
            }
            done += curBatch
        }

        if (stopCheck()) return null

        val items = root.children.entries.sortedWith(
            compareByDescending> { it.value.visits }
                .thenByDescending { -it.value.qValue() }
                .thenByDescending { it.value.prior }
        )
        val totalV = items.sumOf { it.value.visits }.coerceAtLeast(1).toFloat()

        val chosen = if (temperature <= 0.05f) {
            items[0].key
        } else {
            val weights = DoubleArray(items.size) { idx ->
                max(items[idx].value.visits.toDouble(), 1e-6).pow(1.0 / temperature)
            }
            val sumW = weights.sum()
            var r = Random.nextDouble() * sumW
            var picked = items[0].key
            for (i in items.indices) {
                r -= weights[i]
                if (r <= 0.0) {
                    picked = items[i].key
                    break
                }
            }
            picked
        }

        val cands = items.take(4).map { it.key to (it.value.visits / totalV) }
        val chosenNode = root.children[chosen]!!
        val bestVal = if (chosenNode.visits > 0) -chosenNode.qValue() else rootEv.value

        return MoveResult(chosen, bestVal, rootEv.wdl, cands, System.currentTimeMillis() - t0, done)
    }

    private fun sampleFromPairs(pairs: List<Pair<ChessMove, Float>>, temperature: Float): ChessMove {
        if (temperature <= 0.05f || pairs.size == 1) return pairs[0].first
        val logits = DoubleArray(pairs.size) { ln(max(pairs[it].second.toDouble(), 1e-9)) / temperature }
        val mx = logits.max()
        val exps = DoubleArray(pairs.size) { exp(logits[it] - mx) }
        val s = exps.sum()
        var r = Random.nextDouble() * s
        for (i in pairs.indices) {
            r -= exps[i]
            if (r <= 0.0) return pairs[i].first
        }
        return pairs[0].first
    }

    fun close() {
        session?.close()
    }
}
"""

# =============================================================================
# 6. CHESSBOARDVIEW.KT — ДОСКА CHESS.COM + DRAG&DROP + АНИМАЦИИ 60 FPS
# =============================================================================
CHESS_BOARD_VIEW_KT = r"""
package com.chessstudio.ai

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.*
import android.graphics.drawable.Drawable
import android.util.AttributeSet
import android.view.MotionEvent
import android.view.View
import android.view.animation.DecelerateInterpolator
import androidx.core.content.ContextCompat
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.min
import kotlin.math.sin

class ChessBoardView @JvmOverloads constructor(
    context: Context, attrs: AttributeSet? = null
) : View(context, attrs) {

    var onMoveAttempt: ((ChessMove, Boolean) -> Unit)? = null
    var onPromotionNeeded: ((Int, Int, Int, Boolean) -> Unit)? = null

    private var board: ChessBoard = ChessBoard.starting()
    private var legalMoves: List<ChessMove> = board.legalMoves()
    var flipped: Boolean = false
        set(value) { field = value; invalidate() }
    var interactive: Boolean = true

    private var selectedSq: Int = -1
    private var dragging: Boolean = false
    private var dragX: Float = 0f
    private var dragY: Float = 0f
    private var hoverSq: Int = -1
    private var lastMove: ChessMove? = null
    private var arrows: List<Triple<Int, Int, Int>> = emptyList()

    // Анимация скольжения хода
    private var animProgress: Float = 1f
    private var animFrom: Int = -1
    private var animTo: Int = -1
    private var animPiece: Int = 0
    private var animRook: Triple<Int, Int, Int>? = null
    private var animator: ValueAnimator? = null

    private val lightPaint = Paint().apply { color = Color.parseColor("#EBECD0") }
    private val darkPaint = Paint().apply { color = Color.parseColor("#739552") }
    private val lastMovePaint = Paint().apply { color = Color.argb(150, 245, 246, 130) }
    private val selectPaint = Paint().apply { color = Color.argb(190, 245, 246, 130) }
    private val hoverPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(200, 255, 255, 255)
        style = Paint.Style.STROKE
        strokeWidth = 6f
    }
    private val dotPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.argb(58, 0, 0, 0) }
    private val ringPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(62, 0, 0, 0)
        style = Paint.Style.STROKE
    }
    private val shadowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.argb(85, 0, 0, 0) }
    private val coordPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.DEFAULT_BOLD
    }
    private val arrowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }

    private val pieceDrawables: Array<Drawable?> = Array(13) { null }

    init {
        val ids = intArrayOf(
            0,
            R.drawable.piece_wp, R.drawable.piece_wn, R.drawable.piece_wb,
            R.drawable.piece_wr, R.drawable.piece_wq, R.drawable.piece_wk,
            R.drawable.piece_bp, R.drawable.piece_bn, R.drawable.piece_bb,
            R.drawable.piece_br, R.drawable.piece_bq, R.drawable.piece_bk
        )
        for (i in 1..12) pieceDrawables[i] = ContextCompat.getDrawable(context, ids[i])
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val w = MeasureSpec.getSize(widthMeasureSpec)
        val maxH = (resources.displayMetrics.heightPixels * 0.56f).toInt()
        val side = min(w, maxH)
        setMeasuredDimension(side, side)
    }

    fun setState(
        newBoard: ChessBoard,
        lastMv: ChessMove? = null,
        newArrows: List<Triple<Int, Int, Int>> = emptyList(),
        animateMove: ChessMove? = null
    ) {
        val oldBoard = board
        animator?.cancel()
        animProgress = 1f
        animRook = null

        if (animateMove != null) {
            val mp = oldBoard.sq[animateMove.from]
            if (mp != ChessBoard.EMPTY) {
                animFrom = animateMove.from
                animTo = animateMove.to
                animPiece = mp
                if (ChessBoard.pieceType(mp) == ChessBoard.KING && abs(animateMove.to - animateMove.from) == 2) {
                    val rank = animateMove.from ushr 3
                    val rFrom = if ((animateMove.to and 7) == 6) (rank shl 3) or 7 else (rank shl 3)
                    val rTo = if ((animateMove.to and 7) == 6) (rank shl 3) or 5 else (rank shl 3) or 3
                    animRook = Triple(rFrom, rTo, oldBoard.sq[rFrom])
                }
                animProgress = 0f
                animator = ValueAnimator.ofFloat(0f, 1f).apply {
                    duration = 190L
                    interpolator = DecelerateInterpolator(2.2f)
                    addUpdateListener {
                        animProgress = it.animatedValue as Float
                        invalidate()
                    }
                    start()
                }
            }
        }

        board = newBoard.copy()
        legalMoves = board.legalMoves()
        lastMove = lastMv
        arrows = newArrows
        selectedSq = -1
        dragging = false
        hoverSq = -1
        invalidate()
    }

    private fun sqToXY(sq: Int, cell: Float): Pair<Float, Float> {
        val f = sq and 7
        val r = sq ushr 3
        val col = if (flipped) 7 - f else f
        val row = if (flipped) r else 7 - r
        return Pair(col * cell, row * cell)
    }

    private fun xyToSq(x: Float, y: Float): Int {
        val cell = width / 8f
        if (cell <= 0f) return -1
        val col = (x / cell).toInt()
        val row = (y / cell).toInt()
        if (col !in 0..7 || row !in 0..7) return -1
        val f = if (flipped) 7 - col else col
        val r = if (flipped) row else 7 - row
        return (r shl 3) or f
    }

    private fun tryMove(fromSq: Int, toSq: Int, wasDrag: Boolean): Boolean {
        if (fromSq == toSq) return false
        val matches = legalMoves.filter { it.from == fromSq && it.to == toSq }
        if (matches.isEmpty()) return false
        selectedSq = -1
        dragging = false
        hoverSq = -1
        if (matches.size > 1) {
            onPromotionNeeded?.invoke(fromSq, toSq, board.turn, wasDrag)
        } else {
            onMoveAttempt?.invoke(matches[0], wasDrag)
        }
        return true
    }

    override fun performClick(): Boolean = super.performClick()

    override fun onTouchEvent(event: MotionEvent): Boolean {
        if (!interactive) return true
        val sq = xyToSq(event.x, event.y)

        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                if (sq == -1) return false
                if (selectedSq != -1 && tryMove(selectedSq, sq, false)) {
                    invalidate()
                    return true
                }
                val p = board.sq[sq]
                if (p != ChessBoard.EMPTY && ChessBoard.pieceColor(p) == board.turn) {
                    selectedSq = sq
                    dragging = true
                    dragX = event.x
                    dragY = event.y
                    hoverSq = sq
                } else {
                    selectedSq = -1
                    dragging = false
                }
                invalidate()
                return true
            }
            MotionEvent.ACTION_MOVE -> {
                if (dragging) {
                    dragX = event.x
                    dragY = event.y
                    hoverSq = sq
                    invalidate()
                }
                return true
            }
            MotionEvent.ACTION_UP -> {
                performClick()
                if (dragging) {
                    dragging = false
                    hoverSq = -1
                    if (sq != -1 && selectedSq != -1 && sq != selectedSq) {
                        tryMove(selectedSq, sq, true)
                    }
                    invalidate()
                }
                return true
            }
            MotionEvent.ACTION_CANCEL -> {
                dragging = false
                hoverSq = -1
                invalidate()
                return true
            }
        }
        return super.onTouchEvent(event)
    }

    override fun onDraw(canvas: Canvas) {
        val side = min(width, height).toFloat()
        val cell = side / 8f
        if (cell <= 0f) return

        // 1. Клетки
        for (sq in 0..63) {
            val (x, y) = sqToXY(sq, cell)
            val isLight = ((sq and 7) + (sq ushr 3)) % 2 == 1
            canvas.drawRect(x, y, x + cell + 0.5f, y + cell + 0.5f, if (isLight) lightPaint else darkPaint)
        }

        // 2. Последний ход
        lastMove?.let { lm ->
            for (s in intArrayOf(lm.from, lm.to)) {
                val (x, y) = sqToXY(s, cell)
                canvas.drawRect(x, y, x + cell, y + cell, lastMovePaint)
            }
        }

        // 3. Выбранная клетка
        if (selectedSq != -1) {
            val (x, y) = sqToXY(selectedSq, cell)
            canvas.drawRect(x, y, x + cell, y + cell, selectPaint)
        }

        // 4. Подсветка клетки под пальцем
        if (dragging && hoverSq != -1) {
            val (hx, hy) = sqToXY(hoverSq, cell)
            canvas.drawRect(hx + 3f, hy + 3f, hx + cell - 3f, hy + cell - 3f, hoverPaint)
        }

        // 5. Шах на короле
        if (board.isInCheck()) {
            val ksq = board.kingSquare(board.turn)
            if (ksq != -1) {
                val (kx, ky) = sqToXY(ksq, cell)
                val rad = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                    shader = RadialGradient(
                        kx + cell / 2f, ky + cell / 2f, cell * 0.62f,
                        Color.argb(230, 235, 45, 45), Color.TRANSPARENT, Shader.TileMode.CLAMP
                    )
                }
                canvas.drawRect(kx, ky, kx + cell, ky + cell, rad)
            }
        }

        // 6. Координаты
        coordPaint.textSize = cell * 0.20f
        for (i in 0..7) {
            val rIdx = if (flipped) i else 7 - i
            val fLeft = if (flipped) 7 else 0
            coordPaint.color = if ((fLeft + rIdx) % 2 == 1) darkPaint.color else lightPaint.color
            canvas.drawText("${rIdx + 1}", 5f, i * cell + coordPaint.textSize + 3f, coordPaint)

            val fBot = if (flipped) 7 - i else i
            val rBot = if (flipped) 7 else 0
            coordPaint.color = if ((fBot + rBot) % 2 == 1) darkPaint.color else lightPaint.color
            val ch = ('a'.code + fBot).toChar().toString()
            canvas.drawText(ch, (i + 1) * cell - coordPaint.measureText(ch) - 5f, side - 6f, coordPaint)
        }

        // 7. Фигуры
        val pad = (cell * 0.05f).toInt()
        for (sq in 0..63) {
            val p = board.sq[sq]
            if (p == ChessBoard.EMPTY) continue
            if (animProgress < 1f && (sq == animTo || sq == animRook?.second)) continue
            val (x, y) = sqToXY(sq, cell)
            val d = pieceDrawables[p] ?: continue
            d.setBounds(x.toInt() + pad, y.toInt() + pad, (x + cell).toInt() - pad, (y + cell).toInt() - pad)
            if (dragging && sq == selectedSq) {
                d.alpha = 70
                d.draw(canvas)
                d.alpha = 255
            } else {
                d.alpha = 255
                d.draw(canvas)
            }
        }

        // 8. Точки легальных ходов
        if (selectedSq != -1) {
            ringPaint.strokeWidth = cell * 0.095f
            val targets = legalMoves.filter { it.from == selectedSq }.map { it.to }.toSet()
            for (tsq in targets) {
                val (tx, ty) = sqToXY(tsq, cell)
                val cx = tx + cell / 2f
                val cy = ty + cell / 2f
                if (board.sq[tsq] != ChessBoard.EMPTY) {
                    canvas.drawCircle(cx, cy, cell * 0.42f, ringPaint)
                } else {
                    canvas.drawCircle(cx, cy, cell * 0.16f, dotPaint)
                }
            }
        }

        // 9. Стрелки вариантов ИИ
        for ((fSq, tSq, col) in arrows) {
            drawArrow(canvas, fSq, tSq, col, cell)
        }

        // 10. Скользящая фигура
        if (animProgress < 1f) {
            animRook?.let { (rf, rt, rp) ->
                val (rx1, ry1) = sqToXY(rf, cell)
                val (rx2, ry2) = sqToXY(rt, cell)
                val rx = rx1 + (rx2 - rx1) * animProgress
                val ry = ry1 + (ry2 - ry1) * animProgress
                pieceDrawables[rp]?.let { d ->
                    d.alpha = 255
                    d.setBounds(rx.toInt() + pad, ry.toInt() + pad, (rx + cell).toInt() - pad, (ry + cell).toInt() - pad)
                    d.draw(canvas)
                }
            }
            val (fx, fy) = sqToXY(animFrom, cell)
            val (tx, ty) = sqToXY(animTo, cell)
            val cx = fx + (tx - fx) * animProgress + cell / 2f
            val cy = fy + (ty - fy) * animProgress + cell / 2f
            val pop = 1f + 0.08f * sin(Math.PI * animProgress).toFloat()
            val sz = cell * 0.90f * pop
            pieceDrawables[animPiece]?.let { d ->
                d.alpha = 255
                d.setBounds((cx - sz / 2f).toInt(), (cy - sz / 2f).toInt(), (cx + sz / 2f).toInt(), (cy + sz / 2f).toInt())
                d.draw(canvas)
            }
        }

        // 11. Поднятая пальцем фигура (чуть выше пальца, чтобы не перекрывать обзор)
        if (dragging && selectedSq != -1) {
            val p = board.sq[selectedSq]
            pieceDrawables[p]?.let { d ->
                val sz = cell * 1.32f
                val liftY = dragY - cell * 0.45f
                canvas.drawOval(
                    dragX - sz * 0.30f, liftY + sz * 0.25f,
                    dragX + sz * 0.30f, liftY + sz * 0.42f, shadowPaint
                )
                d.alpha = 255
                d.setBounds(
                    (dragX - sz / 2f).toInt(), (liftY - sz / 2f).toInt(),
                    (dragX + sz / 2f).toInt(), (liftY + sz / 2f).toInt()
                )
                d.draw(canvas)
            }
        }
    }

    private fun drawArrow(canvas: Canvas, fromSq: Int, toSq: Int, color: Int, cell: Float) {
        val (fx, fy) = sqToXY(fromSq, cell)
        val (tx, ty) = sqToXY(toSq, cell)
        val x1 = fx + cell / 2f
        val y1 = fy + cell / 2f
        val x2 = tx + cell / 2f
        val y2 = ty + cell / 2f
        val dx = x2 - x1
        val dy = y2 - y1
        val dist = hypot(dx.toDouble(), dy.toDouble()).toFloat()
        if (dist < 6f) return
        val ux = dx / dist
        val uy = dy / dist
        val px = -uy
        val py = ux

        val headLen = cell * 0.36f
        val headW = cell * 0.24f
        val shaftW = cell * 0.105f
        val sx = x1 + ux * cell * 0.16f
        val sy = y1 + uy * cell * 0.16f
        val nx = x2 - ux * headLen
        val ny = y2 - uy * headLen

        val path = Path().apply {
            moveTo(sx + px * shaftW, sy + py * shaftW)
            lineTo(nx + px * shaftW, ny + py * shaftW)
            lineTo(nx + px * headW, ny + py * headW)
            lineTo(x2, y2)
            lineTo(nx - px * headW, ny - py * headW)
            lineTo(nx - px * shaftW, ny - py * shaftW)
            lineTo(sx - px * shaftW, sy - py * shaftW)
            close()
        }
        arrowPaint.color = color
        canvas.drawPath(path, arrowPaint)
    }
}
"""

# =============================================================================
# 7. EVALBARVIEW.KT — ГОРИЗОНТАЛЬНАЯ ПОЛОСКА ОЦЕНКИ ДЛЯ ТЕЛЕФОНА
# =============================================================================
EVAL_BAR_VIEW_KT = r"""
package com.chessstudio.ai

import android.content.Context
import android.graphics.*
import android.util.AttributeSet
import android.view.View

class EvalBarView @JvmOverloads constructor(
    context: Context, attrs: AttributeSet? = null
) : View(context, attrs) {

    private var whiteScore = 0f
    private val darkBg = Paint().apply { color = Color.parseColor("#3E3B37") }
    private val lightFg = Paint().apply { color = Color.parseColor("#F0EEE8") }
    private val midLine = Paint().apply { color = Color.parseColor("#81B64C"); strokeWidth = 3f }
    private val txtPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.MONOSPACE
        isFakeBoldText = true
    }

    fun setEval(score: Float) {
        whiteScore = score.coerceIn(-1f, 1f)
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val w = width.toFloat()
        val h = height.toFloat()
        val whitePct = 0.5f + 0.46f * whiteScore
        val whiteW = w * whitePct

        canvas.drawRoundRect(0f, 0f, w, h, 8f, 8f, darkBg)
        canvas.drawRoundRect(0f, 0f, whiteW, h, 8f, 8f, lightFg)
        canvas.drawLine(w / 2f, 0f, w / 2f, h, midLine)

        val cp = whiteScore * 5f
        val label = String.format("%+.1f", cp)
        txtPaint.textSize = h * 0.68f
        val baseline = h / 2f + txtPaint.textSize * 0.34f
        if (whiteScore >= 0f) {
            txtPaint.color = Color.parseColor("#21201D")
            canvas.drawText(label, 14f, baseline, txtPaint)
        } else {
            txtPaint.color = Color.parseColor("#F0EEE8")
            canvas.drawText(label, w - txtPaint.measureText(label) - 14f, baseline, txtPaint)
        }
    }
}
"""

# =============================================================================
# 8. ACTIVITY_MAIN.XML И MAINACTIVITY.KT
# =============================================================================
ACTIVITY_MAIN_XML = r"""
<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:background="#21201D"
    android:orientation="vertical"
    android:padding="10dp">

    <!-- Верхний игрок -->
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:background="#292724"
        android:gravity="center_vertical"
        android:orientation="horizontal"
        android:paddingHorizontal="10dp"
        android:paddingVertical="7dp">

        <TextView
            android:id="@+id/tvTopName"
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:text="ChessFormer AI"
            android:textColor="#F4F2EC"
            android:textSize="14sp"
            android:textStyle="bold" />

        <TextView
            android:id="@+id/tvTopCaptured"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textColor="#A5DF69"
            android:textSize="13sp"
            android:textStyle="bold" />
    </LinearLayout>

    <!-- Полоска оценки -->
    <com.chessstudio.ai.EvalBarView
        android:id="@+id/evalBar"
        android:layout_width="match_parent"
        android:layout_height="18dp"
        android:layout_marginTop="6dp"
        android:layout_marginBottom="6dp" />

    <!-- Шахматная доска -->
    <FrameLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:background="#191816"
        android:padding="4dp">

        <com.chessstudio.ai.ChessBoardView
            android:id="@+id/boardView"
            android:layout_width="match_parent"
            android:layout_height="wrap_content"
            android:layout_gravity="center" />
    </FrameLayout>

    <!-- Нижний игрок -->
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="6dp"
        android:background="#292724"
        android:gravity="center_vertical"
        android:orientation="horizontal"
        android:paddingHorizontal="10dp"
        android:paddingVertical="7dp">

        <TextView
            android:id="@+id/tvBotName"
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:text="Вы (Белые)"
            android:textColor="#F4F2EC"
            android:textSize="14sp"
            android:textStyle="bold" />

        <TextView
            android:id="@+id/tvBotCaptured"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textColor="#A5DF69"
            android:textSize="13sp"
            android:textStyle="bold" />
    </LinearLayout>

    <!-- Плашка статуса и мыслей бота -->
    <TextView
        android:id="@+id/tvStatus"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="6dp"
        android:background="#262421"
        android:padding="8dp"
        android:text="Загрузка нейросети ChessFormer..."
        android:textColor="#93CA5C"
        android:textSize="12.5sp"
        android:textStyle="bold" />

    <!-- Настройки: сила + цвет -->
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="6dp"
        android:orientation="horizontal">

        <Spinner
            android:id="@+id/spnStrength"
            android:layout_width="0dp"
            android:layout_height="40dp"
            android:layout_marginEnd="6dp"
            android:layout_weight="1.5"
            android:background="#2F2D29" />

        <Spinner
            android:id="@+id/spnSide"
            android:layout_width="0dp"
            android:layout_height="40dp"
            android:layout_weight="1"
            android:background="#2F2D29" />
    </LinearLayout>

    <!-- Кнопки управления -->
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="6dp"
        android:orientation="horizontal">

        <Button
            android:id="@+id/btnNew"
            android:layout_width="0dp"
            android:layout_height="42dp"
            android:layout_marginEnd="4dp"
            android:layout_weight="1.2"
            android:backgroundTint="#81B64C"
            android:padding="0dp"
            android:text="Новая"
            android:textAllCaps="false"
            android:textColor="#FFFFFF"
            android:textSize="12.5sp" />

        <Button
            android:id="@+id/btnUndo"
            android:layout_width="0dp"
            android:layout_height="42dp"
            android:layout_marginEnd="4dp"
            android:layout_weight="1"
            android:backgroundTint="#383530"
            android:padding="0dp"
            android:text="Назад"
            android:textAllCaps="false"
            android:textColor="#F2F0EA"
            android:textSize="12.5sp" />

        <Button
            android:id="@+id/btnHint"
            android:layout_width="0dp"
            android:layout_height="42dp"
            android:layout_marginEnd="4dp"
            android:layout_weight="1.1"
            android:backgroundTint="#383530"
            android:padding="0dp"
            android:text="Совет"
            android:textAllCaps="false"
            android:textColor="#F2F0EA"
            android:textSize="12.5sp" />

        <Button
            android:id="@+id/btnFlip"
            android:layout_width="0dp"
            android:layout_height="42dp"
            android:layout_marginEnd="4dp"
            android:layout_weight="0.8"
            android:backgroundTint="#383530"
            android:padding="0dp"
            android:text="⇅"
            android:textColor="#F2F0EA"
            android:textSize="15sp" />

        <Button
            android:id="@+id/btnCopy"
            android:layout_width="0dp"
            android:layout_height="42dp"
            android:layout_weight="0.9"
            android:backgroundTint="#383530"
            android:padding="0dp"
            android:text="PGN"
            android:textColor="#F2F0EA"
            android:textSize="12sp" />
    </LinearLayout>

    <!-- История ходов -->
    <ScrollView
        android:id="@+id/svHistory"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_marginTop="6dp"
        android:layout_weight="1"
        android:background="#1B1A18"
        android:padding="8dp">

        <TextView
            android:id="@+id/tvHistory"
            android:layout_width="match_parent"
            android:layout_height="wrap_content"
            android:fontFamily="monospace"
            android:text="История ходов появится здесь."
            android:textColor="#DCD9D4"
            android:textSize="12sp" />
    </ScrollView>
</LinearLayout>
"""

MAIN_ACTIVITY_KT = r"""
package com.chessstudio.ai

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Color
import android.os.Bundle
import android.view.View
import android.widget.*
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.concurrent.atomic.AtomicBoolean

class MainActivity : AppCompatActivity() {

    private lateinit var boardView: ChessBoardView
    private lateinit var evalBar: EvalBarView
    private lateinit var tvTopName: TextView
    private lateinit var tvBotName: TextView
    private lateinit var tvTopCaptured: TextView
    private lateinit var tvBotCaptured: TextView
    private lateinit var tvStatus: TextView
    private lateinit var tvHistory: TextView
    private lateinit var svHistory: ScrollView
    private lateinit var spnStrength: Spinner
    private lateinit var spnSide: Spinner

    private lateinit var engine: OnnxChessEngine
    private var gameBoard = ChessBoard.starting()
    private val undoStack = ArrayList<ChessBoard>()
    private val moveHistoryRu = ArrayList<String>()
    private val moveHistoryUci = ArrayList<String>()

    private var playerColor = ChessBoard.WHITE
    private var botJob: Job? = null
    private val cancelFlag = AtomicBoolean(false)

    private val strengthPresets = listOf(
        Triple("0-ply (Интуиция)", 0, 0.15f),
        Triple("Быстрый (32 узла)", 32, 0.12f),
        Triple("Средний (64 узла)", 64, 0.10f),
        Triple("Сильный (128 узлов)", 128, 0.06f)
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        boardView = findViewById(R.id.boardView)
        evalBar = findViewById(R.id.evalBar)
        tvTopName = findViewById(R.id.tvTopName)
        tvBotName = findViewById(R.id.tvBotName)
        tvTopCaptured = findViewById(R.id.tvTopCaptured)
        tvBotCaptured = findViewById(R.id.tvBotCaptured)
        tvStatus = findViewById(R.id.tvStatus)
        tvHistory = findViewById(R.id.tvHistory)
        svHistory = findViewById(R.id.svHistory)
        spnStrength = findViewById(R.id.spnStrength)
        spnSide = findViewById(R.id.spnSide)

        setupSpinners()
        setupButtons()

        boardView.interactive = false
        boardView.onMoveAttempt = { move, wasDrag -> onHumanMove(move, wasDrag) }
        boardView.onPromotionNeeded = { fromSq, toSq, _, wasDrag -> showPromoDialog(fromSq, toSq, wasDrag) }

        engine = OnnxChessEngine(this)
        lifecycleScope.launch {
            try {
                withContext(Dispatchers.IO) { engine.load() }
                val eloStr = if (engine.estEloRaw > 0) " (~${engine.estEloRaw} Эло)" else ""
                tvStatus.text = "ChessFormer загружен$eloStr. Ваш ход!"
                startNewGame()
            } catch (e: Exception) {
                tvStatus.text = "Ошибка загрузки ONNX: ${e.message}"
            }
        }
    }

    private fun setupSpinners() {
        val strAdapter = ArrayAdapter(this, android.R.layout.simple_spinner_item, strengthPresets.map { it.first })
        strAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        spnStrength.adapter = strAdapter
        spnStrength.setSelection(1)

        val sideAdapter = ArrayAdapter(this, android.R.layout.simple_spinner_item, listOf("Белые", "Чёрные"))
        sideAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        spnSide.adapter = sideAdapter
    }

    private fun setupButtons() {
        findViewById<Button>(R.id.btnNew).setOnClickListener { startNewGame() }
        findViewById<Button>(R.id.btnUndo).setOnClickListener { undoMove() }
        findViewById<Button>(R.id.btnHint).setOnClickListener { requestHint() }
        findViewById<Button>(R.id.btnFlip).setOnClickListener {
            boardView.flipped = !boardView.flipped
            syncPlates()
        }
        findViewById<Button>(R.id.btnCopy).setOnClickListener { copyHistory() }
    }

    private fun cancelRunningBot() {
        cancelFlag.set(true)
        botJob?.cancel()
        botJob = null
    }

    private fun startNewGame() {
        cancelRunningBot()
        gameBoard = ChessBoard.starting()
        undoStack.clear()
        moveHistoryRu.clear()
        moveHistoryUci.clear()

        playerColor = if (spnSide.selectedItemPosition == 0) ChessBoard.WHITE else ChessBoard.BLACK
        boardView.flipped = (playerColor == ChessBoard.BLACK)
        evalBar.setEval(0f)
        boardView.setState(gameBoard, null, emptyList())
        updateHistoryText()
        syncPlates()

        if (!engine.isReady) return
        if (playerColor == ChessBoard.BLACK) {
            boardView.interactive = false
            triggerBotMove()
        } else {
            boardView.interactive = true
            tvStatus.text = "Новая партия. Ваш ход за Белых."
        }
    }

    private fun onHumanMove(move: ChessMove, wasDrag: Boolean) {
        if (gameBoard.turn != playerColor || gameBoard.isGameOver()) return
        undoStack.add(gameBoard.copy())
        moveHistoryRu.add(gameBoard.moveToRu(move))
        moveHistoryUci.add(move.toUci())
        gameBoard.push(move)

        boardView.setState(gameBoard, move, emptyList(), if (wasDrag) null else move)
        updateHistoryText()
        syncPlates()

        if (checkGameOver()) return
        boardView.interactive = false
        triggerBotMove()
    }

    private fun triggerBotMove() {
        if (!engine.isReady) return
        cancelRunningBot()
        cancelFlag.set(false)

        val (_, sims, temp) = strengthPresets[spnStrength.selectedItemPosition]
        tvStatus.text = "Бот думает ($sims узлов)..."
        val snap = gameBoard.copy()

        botJob = lifecycleScope.launch {
            val res = withContext(Dispatchers.Default) {
                engine.chooseMove(
                    snap,
                    mctsSims = sims,
                    temperature = temp,
                    batchSize = 8,
                    maxTimeMs = 5000L,
                    stopCheck = { cancelFlag.get() }
                )
            }
            if (res == null || cancelFlag.get()) return@launch

            val mv = res.move
            val wasWhite = (gameBoard.turn == ChessBoard.WHITE)
            undoStack.add(gameBoard.copy())
            val ru = gameBoard.moveToRu(mv)
            moveHistoryRu.add(ru)
            moveHistoryUci.add(mv.toUci())
            gameBoard.push(mv)

            val evalWhite = if (wasWhite) res.value else -res.value
            evalBar.setEval(evalWhite)

            val arrows = res.candidates.take(2).mapIndexed { idx, (cm, _) ->
                val col = if (idx == 0) Color.argb(175, 129, 182, 76) else Color.argb(95, 56, 189, 248)
                Triple(cm.from, cm.to, col)
            }
            boardView.setState(gameBoard, mv, arrows, mv)
            updateHistoryText()
            syncPlates()

            val wP = (res.wdl[2] * 100).toInt()
            val dP = (res.wdl[1] * 100).toInt()
            val lP = (res.wdl[0] * 100).toInt()
            tvStatus.text = "Бот: $ru (${res.ms} мс · ${res.simsDone} узл.) | П:$wP% Н:$dP% Пр:$lP%"

            if (!checkGameOver()) {
                boardView.interactive = true
            }
        }
    }

    private fun requestHint() {
        if (!engine.isReady || gameBoard.isGameOver() || gameBoard.turn != playerColor) return
        cancelRunningBot()
        cancelFlag.set(false)
        tvStatus.text = "Ищу лучший ход..."
        val snap = gameBoard.copy()

        botJob = lifecycleScope.launch {
            val res = withContext(Dispatchers.Default) {
                engine.chooseMove(snap, mctsSims = 48, temperature = 0f, batchSize = 8, maxTimeMs = 3000L, stopCheck = { cancelFlag.get() })
            }
            if (res == null || cancelFlag.get()) return@launch
            val ru = snap.moveToRu(res.move)
            val arrow = listOf(Triple(res.move.from, res.move.to, Color.argb(210, 129, 182, 76)))
            boardView.setState(gameBoard, null, arrow, null)
            tvStatus.text = "Подсказка: $ru (${res.ms} мс)"
        }
    }

    private fun undoMove() {
        if (undoStack.isEmpty()) return
        cancelRunningBot()
        gameBoard = undoStack.removeAt(undoStack.lastIndex)
        if (moveHistoryRu.isNotEmpty()) moveHistoryRu.removeAt(moveHistoryRu.lastIndex)
        if (moveHistoryUci.isNotEmpty()) moveHistoryUci.removeAt(moveHistoryUci.lastIndex)

        if (gameBoard.turn != playerColor && undoStack.isNotEmpty()) {
            gameBoard = undoStack.removeAt(undoStack.lastIndex)
            if (moveHistoryRu.isNotEmpty()) moveHistoryRu.removeAt(moveHistoryRu.lastIndex)
            if (moveHistoryUci.isNotEmpty()) moveHistoryUci.removeAt(moveHistoryUci.lastIndex)
        }
        boardView.setState(gameBoard, null, emptyList())
        boardView.interactive = true
        updateHistoryText()
        syncPlates()
        tvStatus.text = "Ход возвращён. Ваш ход."
    }

    private fun showPromoDialog(fromSq: Int, toSq: Int, wasDrag: Boolean) {
        val names = arrayOf("Ферзь", "Ладья", "Слон", "Конь")
        val types = intArrayOf(ChessBoard.QUEEN, ChessBoard.ROOK, ChessBoard.BISHOP, ChessBoard.KNIGHT)
        AlertDialog.Builder(this)
            .setTitle("Превращение пешки")
            .setItems(names) { _, which ->
                onHumanMove(ChessMove(fromSq, toSq, types[which]), wasDrag)
            }
            .show()
    }

    private fun checkGameOver(): Boolean {
        if (!gameBoard.isGameOver()) return false
        boardView.interactive = false
        tvStatus.text = if (gameBoard.isCheckmate()) {
            val win = if (gameBoard.turn == ChessBoard.WHITE) "Чёрные" else "Белые"
            "МАТ! Победили $win."
        } else {
            "Ничья!"
        }
        return true
    }

    private fun syncPlates() {
        val (capW, capB, wAdv) = gameBoard.computeMaterialAndCaptures()
        val wStr = formatCaptures(capW, if (wAdv > 0) wAdv else 0)
        val bStr = formatCaptures(capB, if (wAdv < 0) -wAdv else 0)

        val wLabel = if (playerColor == ChessBoard.WHITE) "Вы (Белые)" else "ChessFormer AI (Белые)"
        val bLabel = if (playerColor == ChessBoard.BLACK) "Вы (Чёрные)" else "ChessFormer AI (Чёрные)"

        if (boardView.flipped) {
            tvTopName.text = wLabel; tvTopCaptured.text = wStr
            tvBotName.text = bLabel; tvBotCaptured.text = bStr
        } else {
            tvTopName.text = bLabel; tvTopCaptured.text = bStr
            tvBotName.text = wLabel; tvBotCaptured.text = wStr
        }
    }

    private fun formatCaptures(pieces: List<Int>, adv: Int): String {
        val sym = arrayOf("", "♟", "♞", "♝", "♜", "♛", "")
        val sb = StringBuilder()
        for (p in pieces) sb.append(sym[ChessBoard.pieceType(p)])
        if (adv > 0) sb.append(" +$adv")
        return sb.toString()
    }

    private fun updateHistoryText() {
        if (moveHistoryRu.isEmpty()) {
            tvHistory.text = "История ходов появится здесь."
            return
        }
        val sb = StringBuilder()
        var i = 0
        while (i < moveHistoryRu.size) {
            val moveNo = (i / 2) + 1
            sb.append("$moveNo. ${moveHistoryRu[i]}")
            if (i + 1 < moveHistoryRu.size) sb.append("  ${moveHistoryRu[i + 1]}")
            sb.append("   ")
            i += 2
        }
        tvHistory.text = sb.toString().trim()
        svHistory.post { svHistory.fullScroll(View.FOCUS_DOWN) }
    }

    private fun copyHistory() {
        if (moveHistoryUci.isEmpty()) {
            Toast.makeText(this, "Нет ходов для копирования", Toast.LENGTH_SHORT).show()
            return
        }
        val text = moveHistoryUci.joinToString(" ")
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        cm.setPrimaryClip(ClipData.newPlainText("ChessStudio Moves", text))
        Toast.makeText(this, "Ходы (UCI) скопированы в буфер!", Toast.LENGTH_SHORT).show()
    }

    override fun onDestroy() {
        cancelRunningBot()
        engine.close()
        super.onDestroy()
    }
}
"""


def main():
    onnx_src = ASSETS_SRC / "chessformer_fp32.onnx"
    uci_src = ASSETS_SRC / "uci_moves.txt"
    meta_src = ASSETS_SRC / "model_meta.json"

    for req in (onnx_src, uci_src):
        if not req.exists():
            raise FileNotFoundError(f"Не найден файл {req}. Сначала выполни: python export_onnx.py")

    if ROOT.exists():
        shutil.rmtree(ROOT)

    write_file(".github/workflows/build_apk.yml", BUILD_YML)
    write_file("settings.gradle.kts", SETTINGS_GRADLE)
    write_file("build.gradle.kts", ROOT_BUILD_GRADLE)
    write_file("gradle.properties", GRADLE_PROPERTIES)
    write_file("app/build.gradle.kts", APP_BUILD_GRADLE)
    write_file("app/src/main/AndroidManifest.xml", ANDROID_MANIFEST)
    write_file("app/src/main/res/values/themes.xml", THEMES_XML)

    for fname, xml in build_piece_drawables().items():
        write_file(f"app/src/main/res/drawable/{fname}", xml)

    pkg = "app/src/main/java/com/chessstudio/ai"
    write_file(f"{pkg}/ChessBoard.kt", CHESS_BOARD_KT)
    write_file(f"{pkg}/OnnxChessEngine.kt", ONNX_ENGINE_KT)
    write_file(f"{pkg}/ChessBoardView.kt", CHESS_BOARD_VIEW_KT)
    write_file(f"{pkg}/EvalBarView.kt", EVAL_BAR_VIEW_KT)
    write_file(f"{pkg}/MainActivity.kt", MAIN_ACTIVITY_KT)
    write_file("app/src/main/res/layout/activity_main.xml", ACTIVITY_MAIN_XML)

    assets_dst = ROOT / "app/src/main/assets"
    assets_dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(onnx_src, assets_dst / "chessformer_fp32.onnx")
    shutil.copy2(uci_src, assets_dst / "uci_moves.txt")
    if meta_src.exists():
        shutil.copy2(meta_src, assets_dst / "model_meta.json")

    print(f"Готово! Android-проект создан в папке: {ROOT.resolve()}")
    print("Размер модели в assets:", f"{(assets_dst / 'chessformer_fp32.onnx').stat().st_size / 1024 / 1024:.1f} МБ")


if __name__ == "__main__":
    main()