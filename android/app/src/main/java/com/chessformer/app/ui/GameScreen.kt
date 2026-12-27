package com.chessformer.app.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ChevronLeft
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.FirstPage
import androidx.compose.material.icons.rounded.LastPage
import androidx.compose.material.icons.rounded.Lightbulb
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.SwapVert
import androidx.compose.material.icons.rounded.Undo
import androidx.compose.material.icons.rounded.VolumeOff
import androidx.compose.material.icons.rounded.VolumeUp
import androidx.compose.material3.AlertDialogDefaults
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.chessformer.app.analysis.MoveBadge
import com.chessformer.app.engine.Tactics
import com.chessformer.app.game.BOARD_THEMES
import com.chessformer.app.game.BoardTheme
import com.chessformer.app.game.BusyKind
import com.chessformer.app.game.Difficulty
import com.chessformer.app.game.EngineStatus
import com.chessformer.app.game.GameActions
import com.chessformer.app.game.GameViewModel
import com.chessformer.app.game.MoveRecord
import com.chessformer.app.game.Notation
import com.chessformer.app.game.Settings
import com.chessformer.app.game.UiEvent
import com.chessformer.app.game.UiState
import com.chessformer.app.ui.theme.Accent
import com.chessformer.app.ui.theme.AccentBright
import com.chessformer.app.ui.theme.AccentDark
import com.chessformer.app.ui.theme.Bg
import com.chessformer.app.ui.theme.BgDeep
import com.chessformer.app.ui.theme.BorderColor
import com.chessformer.app.ui.theme.Card
import com.chessformer.app.ui.theme.CardInner
import com.chessformer.app.ui.theme.Danger
import com.chessformer.app.ui.theme.EvalDark
import com.chessformer.app.ui.theme.EvalLight
import com.chessformer.app.ui.theme.Plate
import com.chessformer.app.ui.theme.PlateActive
import com.chessformer.app.ui.theme.TextDim
import com.chessformer.app.ui.theme.TextMuted
import com.chessformer.app.ui.theme.TextPrimary
import com.chessformer.app.ui.theme.Warn
import com.github.bhlangonijr.chesslib.Board
import com.github.bhlangonijr.chesslib.Piece
import com.github.bhlangonijr.chesslib.PieceType
import com.github.bhlangonijr.chesslib.Side
import com.github.bhlangonijr.chesslib.Square
import com.github.bhlangonijr.chesslib.move.Move
import kotlin.math.max
import kotlin.math.min

private val BoardFrame = Color(0xFF161513)
private val ButtonSecondary = Color(0xFF383530)
private val ButtonBorder = Color(0xFF46423C)

@Composable
fun ChessFormerApp(viewModel: GameViewModel) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }

    LaunchedEffect(viewModel) {
        viewModel.events.collect { event ->
            if (event is UiEvent.Message) {
                snackbarHostState.currentSnackbarData?.dismiss()
                snackbarHostState.showSnackbar(event.text)
            }
        }
    }
    ChessFormerContent(state, viewModel, snackbarHostState)
}

/** Stateless UI entry point (used by the app and by JVM screenshot tests). */
@Composable
internal fun ChessFormerContent(
    state: UiState,
    actions: GameActions,
    snackbarHostState: SnackbarHostState = remember { SnackbarHostState() }
) {
    val piecePainters = rememberPiecePainters()
    var showSettings by remember { mutableStateOf(false) }

    Scaffold(
        containerColor = Bg,
        contentWindowInsets = WindowInsets.safeDrawing,
        snackbarHost = { SnackbarHost(snackbarHostState) }
    ) { inner ->
        BoxWithConstraints(Modifier.fillMaxSize().padding(inner)) {
            val wide = maxWidth >= 700.dp
            if (wide) {
                WideLayout(
                    state = state,
                    actions = actions,
                    painters = piecePainters,
                    onOpenSettings = { showSettings = true }
                )
            } else {
                NarrowLayout(
                    state = state,
                    actions = actions,
                    painters = piecePainters,
                    onOpenSettings = { showSettings = true }
                )
            }
        }
    }

    if (showSettings) {
        SettingsSheet(
            settings = state.settings,
            onChange = actions::updateSettings,
            onDismiss = { showSettings = false }
        )
    }

    state.promotion?.let {
        PromotionDialog(
            side = state.playerSide,
            painters = piecePainters,
            onPick = actions::choosePromotion,
            onDismiss = actions::dismissPromotion
        )
    }
}

// -------------------------------------------------------------------------
// Layouts
// -------------------------------------------------------------------------

@Composable
private fun NarrowLayout(
    state: UiState,
    actions: GameActions,
    painters: Map<Piece, Painter>,
    onOpenSettings: () -> Unit
) {
    val clipboard = LocalClipboardManager.current
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState())
            .padding(horizontal = 10.dp)
    ) {
        Spacer(Modifier.height(4.dp))
        TopBar(state, actions, painters, onOpenSettings)
        Spacer(Modifier.height(6.dp))
        PlayerPlates(state, painters)
        Spacer(Modifier.height(8.dp))
        NarrowBoardCard(state, actions, painters)
        Spacer(Modifier.height(8.dp))
        ActionBar(state, actions)
        Spacer(Modifier.height(8.dp))
        CoachCard(state, actions)
        Spacer(Modifier.height(8.dp))
        MoveHistoryCard(
            state = state,
            actions = actions,
            onCopyPgn = {
                val pgn = actions.pgnText()
                if (pgn == null) actions.notify("Пока нет ходов для PGN")
                else {
                    clipboard.setText(AnnotatedString(pgn))
                    actions.notify("PGN скопирован в буфер обмена")
                }
            },
            onCopyFen = {
                clipboard.setText(AnnotatedString(actions.fenText()))
                actions.notify("FEN скопирован в буфер обмена")
            }
        )
        Spacer(Modifier.height(18.dp))
    }
}

@Composable
private fun WideLayout(
    state: UiState,
    actions: GameActions,
    painters: Map<Piece, Painter>,
    onOpenSettings: () -> Unit
) {
    val clipboard = LocalClipboardManager.current
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val panelWidth = if (maxWidth >= 1100.dp) 390.dp else 344.dp
        Row(Modifier.fillMaxSize()) {
            Column(
                Modifier.weight(1f).fillMaxHeight().padding(start = 10.dp, top = 8.dp, bottom = 8.dp, end = 6.dp),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                PlayerPlateForSide(state, topSide(state), painters, compact = true)
                Spacer(Modifier.height(5.dp))
                WideBoardCard(state, actions, painters, Modifier.weight(1f).fillMaxWidth())
                Spacer(Modifier.height(5.dp))
                PlayerPlateForSide(state, bottomSide(state), painters, compact = true)
            }
            Column(
                Modifier.width(panelWidth).fillMaxHeight().padding(start = 4.dp, end = 10.dp, top = 4.dp, bottom = 8.dp)
            ) {
                TopBar(state, actions, painters, onOpenSettings)
                Spacer(Modifier.height(6.dp))
                Column(Modifier.fillMaxWidth().weight(1f).verticalScroll(rememberScrollState())) {
                    ActionBar(state, actions)
                    Spacer(Modifier.height(8.dp))
                    CoachCard(state, actions)
                    Spacer(Modifier.height(8.dp))
                    MoveHistoryCard(
                        state = state,
                        actions = actions,
                        onCopyPgn = {
                            val pgn = actions.pgnText()
                            if (pgn == null) actions.notify("Пока нет ходов для PGN")
                            else {
                                clipboard.setText(AnnotatedString(pgn))
                                actions.notify("PGN скопирован в буфер обмена")
                            }
                        },
                        onCopyFen = {
                            clipboard.setText(AnnotatedString(actions.fenText()))
                            actions.notify("FEN скопирован в буфер обмена")
                        }
                    )
                    Spacer(Modifier.height(12.dp))
                }
            }
        }
    }
}

// -------------------------------------------------------------------------
// Top bar
// -------------------------------------------------------------------------

@Composable
private fun TopBar(
    state: UiState,
    actions: GameActions,
    painters: Map<Piece, Painter>,
    onOpenSettings: () -> Unit
) {
    Row(
        Modifier.fillMaxWidth().height(52.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Surface(
            color = Color(0xFF26351C),
            shape = RoundedCornerShape(9.dp),
            border = BorderStroke(1.dp, Accent.copy(alpha = 0.45f)),
            modifier = Modifier.size(34.dp)
        ) {
            Image(
                painter = painters.getValue(Piece.WHITE_KING),
                contentDescription = null,
                modifier = Modifier.padding(3.dp)
            )
        }
        Spacer(Modifier.width(9.dp))
        Column(Modifier.weight(1f)) {
            Text(
                "ChessFormer",
                style = MaterialTheme.typography.titleLarge.copy(fontSize = 17.sp, lineHeight = 20.sp),
                maxLines = 1
            )
            Text(
                "Studio · Android",
                style = MaterialTheme.typography.labelSmall.copy(letterSpacing = 0.9.sp),
                maxLines = 1
            )
        }
        ModelChip(state)
        Spacer(Modifier.width(2.dp))
        IconButton(
            onClick = { actions.updateSettings(state.settings.copy(soundEnabled = !state.settings.soundEnabled)) },
            modifier = Modifier.size(38.dp)
        ) {
            Icon(
                if (state.settings.soundEnabled) Icons.Rounded.VolumeUp else Icons.Rounded.VolumeOff,
                contentDescription = if (state.settings.soundEnabled) "Выключить звук" else "Включить звук",
                tint = if (state.settings.soundEnabled) TextPrimary else TextDim,
                modifier = Modifier.size(21.dp)
            )
        }
        IconButton(onClick = onOpenSettings, modifier = Modifier.size(38.dp)) {
            Icon(Icons.Rounded.Settings, contentDescription = "Настройки", tint = TextPrimary, modifier = Modifier.size(21.dp))
        }
    }
}

@Composable
private fun ModelChip(state: UiState) {
    val (label, color) = when (state.engineStatus) {
        EngineStatus.LOADING -> "Загрузка" to Warn
        EngineStatus.READY -> "ONNX" to Accent
        EngineStatus.ERROR -> "Ошибка" to Danger
    }
    Surface(
        color = Color(0xFF21201C),
        shape = RoundedCornerShape(20.dp),
        border = BorderStroke(1.dp, BorderColor)
    ) {
        Row(
            Modifier.padding(horizontal = 8.dp, vertical = 5.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (state.engineStatus == EngineStatus.LOADING) {
                CircularProgressIndicator(
                    modifier = Modifier.size(9.dp), strokeWidth = 1.5.dp, color = color
                )
            } else {
                Box(Modifier.size(7.dp).clip(CircleShape).background(color))
            }
            Spacer(Modifier.width(5.dp))
            Text(label, fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Bold, fontSize = 10.sp, color = color)
        }
    }
}

// -------------------------------------------------------------------------
// Player plates
// -------------------------------------------------------------------------

private fun topSide(state: UiState): Side = if (state.flipped) Side.WHITE else Side.BLACK
private fun bottomSide(state: UiState): Side = topSide(state).flip()

@Composable
private fun PlayerPlates(state: UiState, painters: Map<Piece, Painter>) {
    Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
        PlayerPlateForSide(state, topSide(state), painters, compact = false)
        PlayerPlateForSide(state, bottomSide(state), painters, compact = false)
    }
}

@Composable
private fun PlayerPlateForSide(
    state: UiState,
    side: Side,
    painters: Map<Piece, Painter>,
    compact: Boolean
) {
    val boardAndMaterial = remember(state.positionFen) {
        val b = Board().apply { loadFromFen(state.positionFen) }
        b to Notation.material(b)
    }
    val board = boardAndMaterial.first
    val material = boardAndMaterial.second
    val isPlayer = state.playerSide == side
    val isWhite = side == Side.WHITE
    val name = if (isPlayer) "Вы" else "ChessFormer AI"
    val tag = if (isWhite) "Белые" else "Чёрные"
    val active = board.sideToMove == side && !Tactics.isGameOver(board)
    val captured = if (isWhite) material.capturedByWhite else material.capturedByBlack
    val adv = if (isWhite) max(material.diff, 0) else max(-material.diff, 0)

    Surface(
        color = if (active) PlateActive else Plate,
        shape = RoundedCornerShape(10.dp),
        border = BorderStroke(1.dp, if (active) Accent else BorderColor),
        modifier = Modifier.fillMaxWidth()
    ) {
        Row(
            Modifier.fillMaxWidth().heightIn(min = if (compact) 42.dp else 52.dp)
                .padding(horizontal = 9.dp, vertical = if (compact) 4.dp else 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            AvatarBadge(isAi = !isPlayer, isWhite = isWhite, size = if (compact) 28.dp else 34.dp)
            Spacer(Modifier.width(9.dp))
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        name,
                        color = TextPrimary,
                        fontWeight = FontWeight.Bold,
                        fontSize = if (compact) 12.5.sp else 14.sp,
                        maxLines = 1, overflow = TextOverflow.Ellipsis
                    )
                    Spacer(Modifier.width(7.dp))
                    Text(
                        tag,
                        color = TextMuted,
                        fontFamily = FontFamily.Monospace,
                        fontSize = 10.sp,
                        maxLines = 1
                    )
                    if (active) {
                        Spacer(Modifier.width(6.dp))
                        Box(Modifier.size(6.dp).clip(CircleShape).background(AccentBright))
                    }
                }
                if (captured.isNotEmpty() || adv > 0) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.height(if (compact) 18.dp else 21.dp)) {
                        for (piece in captured.take(14)) {
                            Image(
                                painter = painters.getValue(piece),
                                contentDescription = null,
                                modifier = Modifier.size(if (compact) 15.dp else 18.dp)
                            )
                        }
                        if (adv > 0) {
                            Spacer(Modifier.width(5.dp))
                            Text(
                                "+$adv",
                                color = AccentBright,
                                fontFamily = FontFamily.Monospace,
                                fontWeight = FontWeight.Bold,
                                fontSize = 11.sp
                            )
                        }
                    }
                } else if (!compact) {
                    Text("Взятых фигур пока нет", color = TextDim, fontSize = 11.sp, lineHeight = 15.sp)
                }
            }
            state.resultText?.let { result ->
                Surface(
                    color = Color(0xFF1D1C19),
                    shape = RoundedCornerShape(5.dp),
                    border = BorderStroke(1.dp, Color(0xFF3C3934))
                ) {
                    Text(
                        result,
                        color = AccentBright,
                        fontFamily = FontFamily.Monospace,
                        fontWeight = FontWeight.Bold,
                        fontSize = 11.sp,
                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
                    )
                }
            }
        }
    }
}

@Composable
private fun AvatarBadge(isAi: Boolean, isWhite: Boolean, size: Dp) {
    val bg = if (isWhite) Color(0xFFE8E6E0) else Color(0xFF181715)
    val fg = if (isWhite) Color(0xFF21201D) else Accent
    val border = if (isAi) Accent else Color(0xFF57534C)
    val shape = RoundedCornerShape(7.dp)
    Canvas(
        Modifier.size(size).clip(shape).background(bg).border(1.6.dp, border, shape)
    ) {
        val s = this.size.minDimension / 36f
        if (isAi) {
            drawRoundRect(
                color = fg,
                topLeft = Offset(10f * s, 10f * s),
                size = Size(16f * s, 16f * s),
                cornerRadius = CornerRadius(3f * s, 3f * s)
            )
            drawCircle(bg, radius = 1.8f * s, center = Offset(15f * s, 16f * s))
            drawCircle(bg, radius = 1.8f * s, center = Offset(21f * s, 16f * s))
            drawRect(bg, topLeft = Offset(14f * s, 21f * s), size = Size(8f * s, 1.8f * s))
        } else {
            drawCircle(fg, radius = 4.8f * s, center = Offset(18f * s, 13.5f * s))
            val path = Path().apply {
                moveTo(9.5f * s, 28f * s)
                quadraticBezierTo(18f * s, 19f * s, 26.5f * s, 28f * s)
                close()
            }
            drawPath(path, fg)
        }
    }
}

// -------------------------------------------------------------------------
// Board cards and eval bar
// -------------------------------------------------------------------------

@Composable
private fun rememberBoardInteractive(state: UiState): Boolean {
    val turn = remember(state.positionFen) {
        Board().apply { loadFromFen(state.positionFen) }.sideToMove
    }
    return state.canInteract && turn == state.playerSide
}

@Composable
private fun BoardSurface(
    state: UiState,
    actions: GameActions,
    painters: Map<Piece, Painter>,
    width: Dp,
    height: Dp,
    boardSide: Dp
) {
    val interactive = rememberBoardInteractive(state)
    Surface(
        color = BoardFrame,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, BorderColor),
        modifier = Modifier.width(width).height(height)
    ) {
        Row(
            Modifier.fillMaxSize().padding(6.dp),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically
        ) {
            EvalBar(
                expectedWhite = state.evalWhite,
                flipped = state.flipped,
                modifier = Modifier.width(12.dp).height(boardSide)
            )
            Spacer(Modifier.width(5.dp))
            Box(Modifier.size(boardSide).clip(RoundedCornerShape(6.dp))) {
                ChessBoardView(
                    fen = state.positionFen,
                    ply = state.viewPly,
                    flipped = state.flipped,
                    theme = state.settings.theme,
                    interactive = interactive,
                    selectedSquare = state.selectedSquare,
                    legalTargets = state.legalTargets,
                    lastMove = state.displayLastMove,
                    lastBadge = state.displayBadge,
                    arrows = state.arrows,
                    hangingSquares = state.hangingSquares.toSet(),
                    piecePainters = painters,
                    onTapSquare = actions::tapSquare,
                    onDragDrop = actions::dragDrop,
                    modifier = Modifier.fillMaxSize()
                )
            }
        }
    }
}

@Composable
private fun NarrowBoardCard(state: UiState, actions: GameActions, painters: Map<Piece, Painter>) {
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val pad = 6.dp
        val evalW = 12.dp
        val gap = 5.dp
        val side = (maxWidth - pad * 2 - evalW - gap).coerceAtLeast(120.dp)
        BoardSurface(state, actions, painters, width = maxWidth, height = side + pad * 2, boardSide = side)
    }
}

@Composable
private fun WideBoardCard(
    state: UiState,
    actions: GameActions,
    painters: Map<Piece, Painter>,
    modifier: Modifier = Modifier
) {
    BoxWithConstraints(modifier, contentAlignment = Alignment.Center) {
        val pad = 6.dp
        val evalW = 14.dp
        val gap = 6.dp
        val side = minOf(maxWidth - pad * 2 - evalW - gap, maxHeight - pad * 2).coerceAtLeast(120.dp)
        BoardSurface(
            state, actions, painters,
            width = side + pad * 2 + evalW + gap,
            height = side + pad * 2,
            boardSide = side
        )
    }
}

@Composable
private fun EvalBar(expectedWhite: Float, flipped: Boolean, modifier: Modifier = Modifier) {
    val target = ((expectedWhite.coerceIn(0f, 1f) - 0.5f) * 2f)
    val score by animateFloatAsState(targetValue = target, animationSpec = tween(450), label = "eval-bar")
    val shape = RoundedCornerShape(5.dp)
    Canvas(modifier.clip(shape).border(1.dp, BorderColor, shape)) {
        drawRect(EvalDark)
        val whitePct = 0.5f + 0.46f * score
        val whiteH = size.height * whitePct
        if (!flipped) {
            drawRect(EvalLight, topLeft = Offset(0f, size.height - whiteH), size = Size(size.width, whiteH))
        } else {
            drawRect(EvalLight, topLeft = Offset.Zero, size = Size(size.width, whiteH))
        }
        drawLine(
            color = Accent.copy(alpha = 0.67f),
            start = Offset(0f, size.height / 2f),
            end = Offset(size.width, size.height / 2f),
            strokeWidth = 1.5.dp.toPx()
        )
    }
}

// -------------------------------------------------------------------------
// Actions and coach
// -------------------------------------------------------------------------

@Composable
private fun ActionBar(state: UiState, actions: GameActions) {
    val board = remember(state.positionFen) { Board().apply { loadFromFen(state.positionFen) } }
    val ready = state.engineStatus == EngineStatus.READY
    val canHint = ready && !state.isReview && state.busy == null && !state.pausedOnBlunder &&
        !state.gameOver && state.promotion == null && board.sideToMove == state.playerSide
    Row(
        Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        ChessButton(
            text = "Новая",
            icon = { Icon(Icons.Rounded.Refresh, null, Modifier.size(17.dp)) },
            primary = true,
            enabled = true,
            onClick = actions::newGame,
            modifier = Modifier.weight(1.25f)
        )
        ChessButton(
            text = "Совет",
            icon = { Icon(Icons.Rounded.Lightbulb, null, Modifier.size(17.dp)) },
            primary = false,
            enabled = canHint,
            onClick = actions::requestHint,
            modifier = Modifier.weight(1f)
        )
        ChessButton(
            text = "Назад",
            icon = { Icon(Icons.Rounded.Undo, null, Modifier.size(17.dp)) },
            primary = false,
            enabled = state.history.isNotEmpty() && state.promotion == null,
            onClick = actions::undoMove,
            modifier = Modifier.weight(1f)
        )
        ChessButton(
            text = "",
            icon = { Icon(Icons.Rounded.SwapVert, "Перевернуть доску", Modifier.size(19.dp)) },
            primary = false,
            enabled = true,
            onClick = actions::flipBoard,
            modifier = Modifier.width(44.dp),
            contentDescription = "Перевернуть доску"
        )
    }
}

@Composable
private fun ChessButton(
    text: String,
    icon: @Composable () -> Unit,
    primary: Boolean,
    enabled: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    contentDescription: String? = null
) {
    val shape = RoundedCornerShape(10.dp)
    val container = when {
        primary && enabled -> Accent
        primary -> Accent.copy(alpha = 0.35f)
        enabled -> ButtonSecondary
        else -> Color(0xFF2A2825)
    }
    val content = when {
        primary && enabled -> Color.White
        !enabled -> TextDim
        else -> TextPrimary
    }
    Surface(
        onClick = onClick,
        enabled = enabled,
        shape = shape,
        color = container,
        contentColor = content,
        border = if (primary) null else BorderStroke(1.dp, if (enabled) ButtonBorder else Color(0xFF33302C)),
        modifier = modifier.height(44.dp)
    ) {
        Row(
            Modifier.fillMaxSize().padding(horizontal = if (text.isEmpty()) 0.dp else 8.dp),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically
        ) {
            icon()
            if (text.isNotEmpty()) {
                Spacer(Modifier.width(5.dp))
                Text(text, fontSize = 12.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
            }
        }
    }
}

@Composable
private fun CoachCard(state: UiState, actions: GameActions) {
    val isError = state.engineStatus == EngineStatus.ERROR
    val isPaused = state.pausedOnBlunder
    val accent = when {
        isError -> Danger
        isPaused -> Danger
        state.gameOver -> Warn
        state.busy != null -> Warn
        else -> Accent
    }
    val header = when {
        isError -> "ТРЕНЕР · ОШИБКА"
        isPaused -> "ТРЕНЕР · ПАУЗА"
        state.gameOver -> "ТРЕНЕР · ПАРТИЯ ОКОНЧЕНА"
        state.isReview -> "ТРЕНЕР · ПРОСМОТР"
        state.busy == BusyKind.THINKING -> "ТРЕНЕР · ХОД СОПЕРНИКА"
        state.busy == BusyKind.ANALYZING -> "ТРЕНЕР · АНАЛИЗ"
        state.busy == BusyKind.HINT -> "ТРЕНЕР · ПОДСКАЗКА"
        else -> "ТРЕНЕР"
    }
    Surface(
        color = Color(0xFF201F1C),
        shape = RoundedCornerShape(10.dp),
        border = BorderStroke(1.dp, BorderColor),
        modifier = Modifier.fillMaxWidth()
    ) {
        Row(Modifier.height(IntrinsicSize.Min)) {
            Box(Modifier.width(4.dp).fillMaxHeight().background(accent))
            Column(Modifier.weight(1f).padding(horizontal = 11.dp, vertical = 9.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        header,
                        color = accent,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 0.9.sp
                    )
                    if (state.busy == BusyKind.THINKING || state.busy == BusyKind.ANALYZING || state.busy == BusyKind.HINT) {
                        Spacer(Modifier.width(7.dp))
                        CircularProgressIndicator(Modifier.size(11.dp), strokeWidth = 1.6.dp, color = accent)
                    }
                    Spacer(Modifier.weight(1f))
                    if (state.currentOpening.isNotEmpty()) {
                        Text(
                            state.currentOpening,
                            color = Color(0xFF79C0FF),
                            fontSize = 10.5.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.widthIn(max = 160.dp)
                        )
                    }
                }
                Spacer(Modifier.height(4.dp))
                Text(state.coachTitle, color = TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Bold, lineHeight = 19.sp)
                Spacer(Modifier.height(2.dp))
                Text(state.coachText, color = Color(0xFFC9C4BB), fontSize = 12.5.sp, lineHeight = 18.sp)
                if (state.coachPv.isNotEmpty()) {
                    Spacer(Modifier.height(4.dp))
                    Text(
                        state.coachPv,
                        color = TextMuted,
                        fontFamily = FontFamily.Monospace,
                        fontSize = 10.5.sp,
                        lineHeight = 15.sp
                    )
                }
                if (isError) {
                    Spacer(Modifier.height(8.dp))
                    Button(
                        onClick = actions::retryEngine,
                        colors = ButtonDefaults.buttonColors(containerColor = Danger, contentColor = Color.White),
                        shape = RoundedCornerShape(8.dp),
                        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp)
                    ) {
                        Text("Повторить загрузку", fontWeight = FontWeight.Bold, fontSize = 12.5.sp)
                    }
                }
                if (isPaused) {
                    Spacer(Modifier.height(8.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Button(
                            onClick = actions::continueAfterBlunder,
                            colors = ButtonDefaults.buttonColors(containerColor = Accent, contentColor = Color.White),
                            shape = RoundedCornerShape(8.dp),
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
                        ) {
                            Text("Всё равно сыграть", fontWeight = FontWeight.Bold, fontSize = 12.5.sp)
                        }
                        Surface(
                            onClick = actions::undoMove,
                            shape = RoundedCornerShape(8.dp),
                            color = ButtonSecondary,
                            border = BorderStroke(1.dp, ButtonBorder)
                        ) {
                            Text(
                                "Отменить ход",
                                color = TextPrimary,
                                fontSize = 12.5.sp,
                                fontWeight = FontWeight.Bold,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp)
                            )
                        }
                    }
                }
            }
        }
    }
}

// -------------------------------------------------------------------------
// Move history
// -------------------------------------------------------------------------

@Composable
private fun MoveHistoryCard(
    state: UiState,
    actions: GameActions,
    onCopyPgn: () -> Unit,
    onCopyFen: () -> Unit
) {
    val navEnabled = state.busy == null
    Surface(
        color = CardInner,
        shape = RoundedCornerShape(10.dp),
        border = BorderStroke(1.dp, BorderColor),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(Modifier.fillMaxWidth().padding(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Ходы партии", color = TextPrimary, fontWeight = FontWeight.Bold, fontSize = 13.5.sp)
                Spacer(Modifier.weight(1f))
                SmallToolButton("PGN", enabled = state.history.isNotEmpty(), onClick = onCopyPgn)
                Spacer(Modifier.width(5.dp))
                SmallToolButton("FEN", enabled = true, onClick = onCopyFen)
            }

            if (state.isReview) {
                Spacer(Modifier.height(7.dp))
                Surface(
                    color = Color(0xFF362C1B),
                    shape = RoundedCornerShape(7.dp),
                    border = BorderStroke(1.dp, Color(0xFFB87A1C)),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(
                        Modifier.fillMaxWidth().padding(horizontal = 9.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            "Просмотр хода ${state.viewPly} из ${state.history.size}",
                            color = Color(0xFFF6C46B),
                            fontWeight = FontWeight.Bold,
                            fontSize = 11.5.sp,
                            modifier = Modifier.weight(1f)
                        )
                        Surface(
                            onClick = actions::navLast,
                            enabled = navEnabled,
                            shape = RoundedCornerShape(6.dp),
                            color = Color(0xFF4A3B22),
                            border = BorderStroke(1.dp, Color(0xFFB87A1C))
                        ) {
                            Text(
                                "К партии",
                                color = Color(0xFFF6C46B),
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                            )
                        }
                    }
                }
            }

            Spacer(Modifier.height(8.dp))
            Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp)) {
                Text("#", color = TextMuted, fontSize = 10.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(30.dp), textAlign = TextAlign.Center)
                Text("Белые", color = TextMuted, fontSize = 10.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f).padding(start = 6.dp))
                Text("Чёрные", color = TextMuted, fontSize = 10.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f).padding(start = 6.dp))
            }
            Spacer(Modifier.height(3.dp))

            if (state.history.isEmpty()) {
                Text(
                    "История появится после первого хода. Нажмите на фигуру или перетащите её, чтобы сыграть.",
                    color = TextDim,
                    fontSize = 12.sp,
                    lineHeight = 17.sp,
                    modifier = Modifier.padding(horizontal = 4.dp, vertical = 10.dp)
                )
            } else {
                val rows = (state.history.size + 1) / 2
                for (row in 0 until rows) {
                    val whitePly = row * 2 + 1
                    val blackPly = row * 2 + 2
                    val white = state.history.getOrNull(row * 2)
                    val black = state.history.getOrNull(row * 2 + 1)
                    Row(
                        Modifier.fillMaxWidth().padding(vertical = 2.dp).clip(RoundedCornerShape(6.dp))
                            .background(if (row % 2 == 0) Color(0xFF201E1B) else Color(0xFF1B1A17))
                            .padding(vertical = 2.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            "${row + 1}.",
                            color = TextDim,
                            fontFamily = FontFamily.Monospace,
                            fontSize = 11.sp,
                            modifier = Modifier.width(30.dp),
                            textAlign = TextAlign.Center
                        )
                        MoveCell(white, state.viewPly == whitePly, navEnabled) { actions.goToPly(whitePly) }
                        MoveCell(black, state.viewPly == blackPly, navEnabled) { actions.goToPly(blackPly) }
                    }
                }
            }

            Spacer(Modifier.height(8.dp))
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp)
            ) {
                NavButton(Icons.Rounded.FirstPage, "В начало", state.viewPly > 0 && navEnabled) { actions.navFirst() }
                NavButton(Icons.Rounded.ChevronLeft, "Назад на ход", state.viewPly > 0 && navEnabled) { actions.navPrev() }
                Text(
                    "${state.viewPly} / ${state.history.size}",
                    color = TextMuted,
                    fontFamily = FontFamily.Monospace,
                    fontWeight = FontWeight.Bold,
                    fontSize = 12.sp,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.weight(1f)
                )
                NavButton(Icons.Rounded.ChevronRight, "Вперёд на ход", state.viewPly < state.history.size && navEnabled) { actions.navNext() }
                NavButton(Icons.Rounded.LastPage, "В конец", state.viewPly < state.history.size && navEnabled) { actions.navLast() }
            }
        }
    }
}

@Composable
private fun RowScope.MoveCell(record: MoveRecord?, selected: Boolean, enabled: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.weight(1f).padding(horizontal = 3.dp).clip(RoundedCornerShape(5.dp))
            .background(if (selected) Color(0xFF4D6B30) else Color.Transparent)
            .clickable(enabled = enabled && record != null) { onClick() }
            .padding(horizontal = 5.dp, vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        if (record == null) return@Row
        Text(
            record.ru,
            color = if (selected) Color.White else Color(0xFFDCD9D4),
            fontFamily = FontFamily.Monospace,
            fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal,
            fontSize = 11.sp,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f, fill = false)
        )
        record.badge?.let { badge ->
            Spacer(Modifier.width(3.dp))
            Text(
                if (badge.code == "BOOK") "≡" else badge.code,
                color = if (selected) Color.White else Color(badge.color),
                fontWeight = FontWeight.Black,
                fontSize = 10.5.sp,
                maxLines = 1
            )
        }
    }
}

@Composable
private fun SmallToolButton(text: String, enabled: Boolean, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        enabled = enabled,
        shape = RoundedCornerShape(6.dp),
        color = ButtonSecondary.copy(alpha = if (enabled) 1f else 0.4f),
        border = BorderStroke(1.dp, ButtonBorder),
        modifier = Modifier.height(28.dp)
    ) {
        Row(Modifier.padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(
                Icons.Rounded.ContentCopy,
                contentDescription = null,
                tint = if (enabled) TextPrimary else TextDim,
                modifier = Modifier.size(12.dp)
            )
            Spacer(Modifier.width(4.dp))
            Text(text, color = if (enabled) TextPrimary else TextDim, fontSize = 10.5.sp, fontWeight = FontWeight.Bold)
        }
    }
}

@Composable
private fun NavButton(icon: androidx.compose.ui.graphics.vector.ImageVector, description: String, enabled: Boolean, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        enabled = enabled,
        shape = RoundedCornerShape(7.dp),
        color = if (enabled) Color(0xFF2F2D29) else Color(0xFF262421),
        border = BorderStroke(1.dp, if (enabled) Color(0xFF413E39) else Color(0xFF312E2A)),
        modifier = Modifier.size(34.dp)
    ) {
        Box(contentAlignment = Alignment.Center) {
            Icon(
                icon,
                contentDescription = description,
                tint = if (enabled) TextPrimary else TextDim,
                modifier = Modifier.size(18.dp)
            )
        }
    }
}

// -------------------------------------------------------------------------
// Promotion dialog
// -------------------------------------------------------------------------

@Composable
private fun PromotionDialog(
    side: Side,
    painters: Map<Piece, Painter>,
    onPick: (PieceType) -> Unit,
    onDismiss: () -> Unit
) {
    val options = listOf(
        Triple(PieceType.QUEEN, "Ферзь", if (side == Side.WHITE) Piece.WHITE_QUEEN else Piece.BLACK_QUEEN),
        Triple(PieceType.ROOK, "Ладья", if (side == Side.WHITE) Piece.WHITE_ROOK else Piece.BLACK_ROOK),
        Triple(PieceType.BISHOP, "Слон", if (side == Side.WHITE) Piece.WHITE_BISHOP else Piece.BLACK_BISHOP),
        Triple(PieceType.KNIGHT, "Конь", if (side == Side.WHITE) Piece.WHITE_KNIGHT else Piece.BLACK_KNIGHT)
    )
    Dialog(onDismissRequest = onDismiss) {
        Surface(
            color = Card,
            shape = RoundedCornerShape(16.dp),
            border = BorderStroke(1.dp, BorderColor)
        ) {
            Column(Modifier.padding(18.dp)) {
                Text("Превращение пешки", color = TextPrimary, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(4.dp))
                Text("Выберите фигуру", color = TextMuted, fontSize = 12.5.sp)
                Spacer(Modifier.height(12.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for ((type, label, piece) in options) {
                        Surface(
                            onClick = { onPick(type) },
                            color = Color(0xFF2F2D29),
                            shape = RoundedCornerShape(10.dp),
                            border = BorderStroke(1.dp, ButtonBorder),
                            modifier = Modifier.width(68.dp)
                        ) {
                            Column(
                                Modifier.padding(vertical = 8.dp, horizontal = 4.dp),
                                horizontalAlignment = Alignment.CenterHorizontally
                            ) {
                                Image(
                                    painter = painters.getValue(piece),
                                    contentDescription = label,
                                    modifier = Modifier.size(46.dp)
                                )
                                Spacer(Modifier.height(3.dp))
                                Text(label, color = TextPrimary, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
                            }
                        }
                    }
                }
            }
        }
    }
}

// -------------------------------------------------------------------------
// Settings sheet
// -------------------------------------------------------------------------

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SettingsSheet(
    settings: Settings,
    onChange: (Settings) -> Unit,
    onDismiss: () -> Unit
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = Card,
        contentColor = TextPrimary,
        dragHandle = { BottomSheetDefaults.DragHandle(color = Color(0xFF5B5750)) }
    ) {
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp).padding(bottom = 26.dp)
        ) {
            Text("Настройки", color = TextPrimary, fontSize = 20.sp, fontWeight = FontWeight.Bold)
            Text(
                "Сохраняются автоматически. Цвет и сила соперника применяются со следующей партии или хода ИИ.",
                color = TextMuted, fontSize = 12.sp, lineHeight = 17.sp, modifier = Modifier.padding(top = 4.dp)
            )

            SettingsSection("ВАШ ЦВЕТ")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                SideOption(
                    title = "Белые", subtitle = "Первый ход", white = true,
                    selected = settings.playerSide == Side.WHITE,
                    onClick = { onChange(settings.copy(playerSide = Side.WHITE)) },
                    modifier = Modifier.weight(1f)
                )
                SideOption(
                    title = "Чёрные", subtitle = "ИИ начнёт партию", white = false,
                    selected = settings.playerSide == Side.BLACK,
                    onClick = { onChange(settings.copy(playerSide = Side.BLACK)) },
                    modifier = Modifier.weight(1f)
                )
            }

            SettingsSection("СИЛА СОПЕРНИКА")
            Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                for (d in Difficulty.entries) {
                    OptionRow(
                        title = d.title,
                        subtitle = d.subtitle,
                        selected = settings.difficulty == d,
                        onClick = { onChange(settings.copy(difficultyIndex = d.ordinal)) }
                    )
                }
            }

            SettingsSection("ТЕМА ДОСКИ")
            val themes = BOARD_THEMES
            for (pair in themes.chunked(2)) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(bottom = 6.dp)) {
                    for (theme in pair) {
                        ThemeOption(
                            theme = theme,
                            selected = settings.themeIndex == themes.indexOf(theme),
                            onClick = { onChange(settings.copy(themeIndex = themes.indexOf(theme))) },
                            modifier = Modifier.weight(1f)
                        )
                    }
                    if (pair.size == 1) Spacer(Modifier.weight(1f))
                }
            }

            SettingsSection("ПОМОЩНИК")
            ToggleRow("Звук ходов", "Ход, взятие и шах", settings.soundEnabled) {
                onChange(settings.copy(soundEnabled = it))
            }
            ToggleRow("Тренер и пауза на зевке", "Оценка ходов и остановка перед грубой ошибкой", settings.coachEnabled) {
                onChange(settings.copy(coachEnabled = it))
            }
            ToggleRow("Радар висящих фигур", "Красная рамка вокруг незащищённых фигур", settings.radarEnabled) {
                onChange(settings.copy(radarEnabled = it))
            }
            ToggleRow("Стрелки вариантов ИИ", "Лучшие продолжения после хода соперника", settings.arrowsEnabled) {
                onChange(settings.copy(arrowsEnabled = it))
            }
            ToggleRow("Дебютная книга", "ИИ выбирает проверенные дебютные ходы", settings.bookEnabled) {
                onChange(settings.copy(bookEnabled = it))
            }

            Spacer(Modifier.height(14.dp))
            Button(
                onClick = onDismiss,
                colors = ButtonDefaults.buttonColors(containerColor = Accent, contentColor = Color.White),
                shape = RoundedCornerShape(10.dp),
                modifier = Modifier.fillMaxWidth().height(46.dp)
            ) {
                Text("Готово", fontWeight = FontWeight.Bold, fontSize = 14.sp)
            }
        }
    }
}

@Composable
private fun SettingsSection(title: String) {
    Text(
        title,
        color = TextMuted,
        fontSize = 10.5.sp,
        fontWeight = FontWeight.Bold,
        letterSpacing = 1.sp,
        modifier = Modifier.padding(top = 16.dp, bottom = 7.dp)
    )
}

@Composable
private fun SideOption(title: String, subtitle: String, white: Boolean, selected: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(10.dp),
        color = if (selected) Color(0xFF26301F) else CardInner,
        border = BorderStroke(1.dp, if (selected) Accent else BorderColor),
        modifier = modifier
    ) {
        Row(Modifier.padding(10.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.size(22.dp).clip(CircleShape)
                    .background(if (white) Color(0xFFF0EEE8) else Color(0xFF181715))
                    .border(1.5.dp, if (selected) Accent else BorderColor, CircleShape)
            )
            Spacer(Modifier.width(9.dp))
            Column(Modifier.weight(1f)) {
                Text(title, color = TextPrimary, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                Text(subtitle, color = TextMuted, fontSize = 10.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            SelectionDot(selected)
        }
    }
}

@Composable
private fun OptionRow(title: String, subtitle: String, selected: Boolean, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(9.dp),
        color = if (selected) Color(0xFF26301F) else CardInner,
        border = BorderStroke(1.dp, if (selected) Accent else BorderColor),
        modifier = Modifier.fillMaxWidth()
    ) {
        Row(Modifier.padding(horizontal = 12.dp, vertical = 9.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(title, color = TextPrimary, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                Text(subtitle, color = TextMuted, fontSize = 11.sp)
            }
            SelectionDot(selected)
        }
    }
}

@Composable
private fun SelectionDot(selected: Boolean) {
    Box(
        Modifier.size(18.dp).clip(CircleShape)
            .border(1.8.dp, if (selected) Accent else Color(0xFF57534C), CircleShape),
        contentAlignment = Alignment.Center
    ) {
        if (selected) Box(Modifier.size(9.dp).clip(CircleShape).background(Accent))
    }
}

@Composable
private fun ThemeOption(theme: BoardTheme, selected: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(10.dp),
        color = if (selected) Color(0xFF26301F) else CardInner,
        border = BorderStroke(1.dp, if (selected) Accent else BorderColor),
        modifier = modifier
    ) {
        Column(Modifier.padding(8.dp)) {
            Row(Modifier.fillMaxWidth().height(26.dp).clip(RoundedCornerShape(4.dp))) {
                Box(Modifier.weight(1f).fillMaxHeight().background(Color(theme.light)))
                Box(Modifier.weight(1f).fillMaxHeight().background(Color(theme.dark)))
                Box(Modifier.weight(1f).fillMaxHeight().background(Color(theme.light)))
                Box(Modifier.weight(1f).fillMaxHeight().background(Color(theme.dark)))
            }
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    theme.name,
                    color = TextPrimary,
                    fontSize = 11.5.sp,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f)
                )
                if (selected) {
                    Spacer(Modifier.width(4.dp))
                    Text("✓", color = Accent, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                }
            }
        }
    }
}

@Composable
private fun ToggleRow(title: String, subtitle: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(9.dp))
            .clickable { onChange(!checked) }
            .padding(horizontal = 4.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, color = TextPrimary, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
            Text(subtitle, color = TextMuted, fontSize = 11.sp, lineHeight = 15.sp)
        }
        Spacer(Modifier.width(10.dp))
        Switch(
            checked = checked,
            onCheckedChange = onChange,
            colors = SwitchDefaults.colors(
                checkedThumbColor = Color.White,
                checkedTrackColor = Accent,
                uncheckedThumbColor = TextMuted,
                uncheckedTrackColor = Color(0xFF3A3833),
                uncheckedBorderColor = BorderColor
            )
        )
    }
}
