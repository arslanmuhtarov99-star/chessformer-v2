import io
import json
import math
import struct
import sys
import time
import wave
from datetime import date
from pathlib import Path

import chess
import chess.pgn
import numpy as np
import torch
import torch.nn.functional as F
from PySide6.QtCore import (
    QByteArray,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from engine import (
    PIECE_VALUES,
    ChessEngine,
    SelfPlayLearner,
    explain_move,
    get_hanging_squares,
    move_to_ru,
    run_arena_match,
)
from model import ChessFormer, PRESETS
from move_analyzer import analyze_move
from prepare_data import build_dataset_from_pgn
from train import (
    evaluate,
    get_step_weights,
    make_scaler,
    run_tactics_suite,
)
from ui_widgets import (
    AnimatedEvalBar,
    MetricsChartWidget,
    SidebarNav,
    ToastBanner,
    load_app_config,
    save_app_config,
)

# =============================================================================
# ТЕМЫ ДОСКИ И СТИЛЬ CHESS.COM PRO
# =============================================================================
BOARD_THEMES = {
    "Chess.com Зелёная": ("#ebecd0", "#739552", "#739552", "#ebecd0"),
    "Турнирный Орех":    ("#f0d9b5", "#b58863", "#b58863", "#f0d9b5"),
    "Ледяной Сланец":    ("#dee3e6", "#788a99", "#788a99", "#dee3e6"),
    "Ночной Графит":     ("#9aa5b1", "#4b5563", "#374151", "#cbd5e1"),
}

APP_QSS = """
QMainWindow, QWidget {
    background-color: #1b1a17;
    color: #eceae4;
    font-family: "Bahnschrift", "Segoe UI Variable Display", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#SidebarNav {
    background-color: #151412;
    border-right: 1px solid #2d2a26;
}
QFrame#SidebarStatus {
    background-color: #21201c;
    border: 1px solid #33302b;
    border-radius: 10px;
}
QPushButton#NavItem {
    background-color: transparent;
    color: #a9a49b;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 8px;
    padding: 10px 12px;
    text-align: left;
    font-size: 13.5px;
    font-weight: 600;
}
QPushButton#NavItem:hover {
    background-color: #23211e;
    color: #f3f1eb;
}
QPushButton#NavItem:checked {
    background-color: #262922;
    color: #ffffff;
    border-left: 3px solid #81b64c;
    font-weight: 700;
}
QFrame#SidePanel {
    background-color: #24221f;
    border: 1px solid #35322d;
    border-radius: 12px;
}
QFrame#LabCard {
    background-color: #1e1d1a;
    border: 1px solid #322f2a;
    border-radius: 10px;
}
QFrame#BoardFrame {
    background-color: #161513;
    border: 1px solid #33302b;
    border-radius: 12px;
}
QFrame#PlayerPlate {
    background-color: #292724;
    border: 1px solid #393632;
    border-radius: 8px;
}
QFrame#PlayerPlate[active="true"] {
    border: 1px solid #81b64c;
    background-color: #2d2c26;
}
QFrame#ThoughtWhite {
    background-color: #2f2d29;
    border: 1px solid #47433d;
    border-left: 4px solid #ebecd0;
    border-radius: 7px;
}
QFrame#ThoughtBlack {
    background-color: #23211e;
    border: 1px solid #47433d;
    border-left: 4px solid #81b64c;
    border-radius: 7px;
}
QFrame#CoachBanner {
    background-color: #22201d;
    border: 1px solid #3f3c37;
    border-left: 4px solid #81b64c;
    border-radius: 7px;
}
QFrame#ReviewBanner {
    background-color: #362c1b;
    border: 1px solid #b87a1c;
    border-radius: 6px;
}
QTabWidget::pane {
    border: 1px solid #393632;
    background: #24221f;
    border-radius: 8px;
    top: -1px;
}
QTabBar::tab {
    background: #1d1c19;
    color: #9c9891;
    padding: 9px 14px;
    margin-right: 3px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    font-weight: 600;
    letter-spacing: 0.4px;
}
QTabBar::tab:hover {
    color: #e4e2dc;
    background: #252320;
}
QTabBar::tab:selected {
    background: #24221f;
    color: #ffffff;
    border-top: 2px solid #81b64c;
}
QPushButton {
    background-color: #383530;
    color: #f2f0ea;
    border: 1px solid #46423c;
    border-radius: 6px;
    padding: 7px 12px;
    font-weight: 600;
    letter-spacing: 0.3px;
}
QPushButton:hover {
    background-color: #46423c;
    border-color: #5a554e;
}
QPushButton:pressed {
    background-color: #2b2926;
}
QPushButton:disabled {
    background-color: #282623;
    color: #63605b;
    border-color: #312f2b;
}
QPushButton#PrimaryBtn {
    background-color: #81b64c;
    color: #ffffff;
    border: none;
    border-bottom: 3px solid #5c8831;
    font-size: 13.5px;
    font-weight: 700;
}
QPushButton#PrimaryBtn:hover {
    background-color: #93ca5c;
}
QPushButton#PrimaryBtn:pressed {
    background-color: #70a040;
}
QPushButton#DangerBtn {
    background-color: #bd3834;
    color: #ffffff;
    border: none;
    border-bottom: 3px solid #882421;
    font-weight: 700;
}
QPushButton#DangerBtn:hover {
    background-color: #d44440;
}
QPushButton#WarnBtn {
    background-color: #d4891a;
    color: #ffffff;
    border: none;
    border-bottom: 3px solid #9c620d;
    font-weight: 700;
}
QPushButton#NavBtn {
    background-color: #2f2d29;
    border: 1px solid #413e39;
    padding: 5px 8px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 12.5px;
    font-weight: 700;
}
QPushButton#NavBtn:hover {
    background-color: #403d38;
    border-color: #81b64c;
}
QComboBox, QSpinBox {
    background-color: #1b1a17;
    color: #f0eee9;
    border: 1px solid #423f3a;
    border-radius: 5px;
    padding: 5px 8px;
}
QComboBox:hover, QSpinBox:hover {
    border-color: #615d55;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QCheckBox {
    spacing: 7px;
    color: #dcd9d3;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #57534c;
    background: #1b1a17;
}
QCheckBox::indicator:checked {
    background: #81b64c;
    border-color: #81b64c;
}
QTableWidget#MoveTable {
    background-color: #1b1a18;
    alternate-background-color: #22201d;
    border: 1px solid #393632;
    border-radius: 6px;
    gridline-color: transparent;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 12.5px;
    selection-background-color: #4d6b30;
    selection-color: #ffffff;
    outline: 0;
}
QTableWidget#MoveTable::item {
    padding: 3px 8px;
    border-radius: 3px;
}
QTableWidget#MoveTable::item:hover {
    background-color: #32302b;
}
QHeaderView::section {
    background-color: #262421;
    color: #9e9b95;
    border: none;
    border-bottom: 1px solid #393632;
    padding: 4px 6px;
    font-family: "Bahnschrift", "Segoe UI", sans-serif;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
}
QTextEdit {
    background-color: #1b1a18;
    color: #dcd9d4;
    border: 1px solid #393632;
    border-radius: 6px;
    padding: 6px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 11.5px;
}
QProgressBar {
    background-color: #191816;
    border: 1px solid #3c3934;
    border-radius: 5px;
    text-align: center;
    color: #ffffff;
    height: 19px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 11px;
}
QProgressBar::chunk {
    background-color: #81b64c;
    border-radius: 4px;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #191816;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #81b64c;
    width: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
QScrollBar:vertical {
    background: #1b1a18;
    width: 8px;
    margin: 2px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #43403b;
    min-height: 24px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #5b5750;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QLabel#Muted {
    color: #9c9891;
    font-size: 12px;
}
"""


# =============================================================================
# ВЕКТОРНЫЕ SVG-ФИГУРЫ
# =============================================================================
def _build_piece_svgs():
    w_fill, w_stroke = "#ffffff", "#1e1c19"
    b_fill, b_stroke, b_hi = "#262421", "#0f0e0d", "#cfccc6"

    def wrap(inner):
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 45 45">{inner}</svg>'

    svgs = {}
    for color in ("w", "b"):
        fill = w_fill if color == "w" else b_fill
        stroke = w_stroke if color == "w" else b_stroke
        detail = w_stroke if color == "w" else b_hi

        svgs[f"{color}P"] = wrap(
            f'<path d="M22.5 9c-2.21 0-4 1.79-4 4 0 .89.29 1.71.78 2.38C17.33 16.5 16 18.59 16 21c0 2.03.94 3.84 2.41 5.03-3 1.06-7.41 5.55-7.41 13.47h23c0-7.92-4.41-12.41-7.41-13.47 1.47-1.19 2.41-3 2.41-5.03 0-2.41-1.33-4.5-3.28-5.62.49-.67.78-1.49.78-2.38 0-2.21-1.79-4-4-4z" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.6" stroke-linecap="round"/>'
        )
        svgs[f"{color}R"] = wrap(
            f'<g fill="{fill}" stroke="{stroke}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M9 39h27v-3H9v3zM12 36v-4h21v4H12zM11 14V9h4v2h5V9h5v2h5V9h4v5"/>'
            f'<path d="M34 14l-3 3H14l-3-3"/><path d="M31 17v12.5H14V17"/>'
            f'<path d="M31 29.5l1.5 2.5h-20l1.5-2.5"/></g>'
            f'<path d="M12 35.5h21M13 31.5h19M14 29.5h17M14 16.5h17M11 14h23" stroke="{detail}" stroke-width="1.1" fill="none"/>'
        )
        svgs[f"{color}N"] = wrap(
            f'<g fill="{fill}" stroke="{stroke}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M22 10c10.5 1 16.5 8 16 29H15c0-9 10-6.5 8-21"/>'
            f'<path d="M24 18c.38 2.91-5.55 7.37-8 9-3 2-2.82 4.34-5 4-1.04-.94 1.41-3.04 0-3-1 0 .19 1.23-1 2-1 0-4 1-4-4 0-2 6-12 6-12s1.89-1.9 2-3.5c-.73-.99-.5-2-.5-3 1-1 3 2.5 3 2.5h2s.78-1.99 2.5-3c1 0 1 3 1 3"/></g>'
            f'<circle cx="15" cy="15.5" r="1.1" fill="{detail}"/>'
            f'<path d="M9.5 25.5a.5.5 0 1 1-1 0 .5.5 0 1 1 1 0z" fill="{detail}"/>'
            f'<path d="M24.55 10.4l-.45 1.45.5.15c3.15 1 5.65 2.49 7.9 6.75S35.75 29.06 35.25 39l-.05.5h2.25l.05-.5c.5-10.06-.88-16.85-3.25-21.34-2.37-4.49-5.79-6.64-9.19-7.16l-.51-.1z" fill="{detail}" opacity="0.22"/>'
        )
        svgs[f"{color}B"] = wrap(
            f'<g fill="{fill}" stroke="{stroke}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M9 36c3.39-.97 10.11.43 13.5-2 3.39 2.43 10.11 1.03 13.5 2 0 0 1.65.54 3 2-.68.97-1.65.99-3 .5-3.39-.97-10.11.46-13.5-1-3.39 1.46-10.11.03-13.5 1-1.35.49-2.32.47-3-.5 1.35-1.46 3-2 3-2z"/>'
            f'<path d="M15 32c2.5 2.5 12.5 2.5 15 0 .5-1.5 0-2 0-2 0-2.5-2.5-4-2.5-4 5.5-1.5 6-11.5-5-15.5-11 4-10.5 14-5 15.5 0 0-2.5 1.5-2.5 4 0 0-.5.5 0 2z"/>'
            f'<circle cx="22.5" cy="8" r="2.5"/></g>'
            f'<path d="M17.5 26h10M15 30h15M22.5 15.5v5M20 18h5" stroke="{detail}" stroke-width="1.5" stroke-linecap="round" fill="none"/>'
        )
        svgs[f"{color}Q"] = wrap(
            f'<g fill="{fill}" stroke="{stroke}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
            f'<circle cx="6" cy="12" r="2.3"/><circle cx="14" cy="9" r="2.3"/><circle cx="22.5" cy="8" r="2.3"/>'
            f'<circle cx="31" cy="9" r="2.3"/><circle cx="39" cy="12" r="2.3"/>'
            f'<path d="M9 26c8.5-1.5 21-1.5 27 0l2.5-12.5L31 25l-.3-14.1-5.2 13.6-3-14.5-3 14.5-5.2-13.6L14 25 6.5 13.5 9 26z"/>'
            f'<path d="M9 26c0 2 1.5 2 2.5 4 1 1.5 1 1 .5 3.5-1.5 1-1.5 2.5-1.5 2.5-1.5 1.5.5 2.5.5 2.5 6.5 1 16.5 1 23 0 0 0 1.5-1 0-2.5 0 0 .5-1.5-1-2.5-.5-2.5-.5-2 .5-3.5 1-2 2.5-2 2.5-4-8.5-1.5-18.5-1.5-27 0z"/></g>'
            f'<path d="M11.5 30c3.5-1 18.5-1 22 0M12 33.5c6-1 15-1 21 0" stroke="{detail}" stroke-width="1.2" fill="none"/>'
        )
        svgs[f"{color}K"] = wrap(
            f'<g fill="{fill}" stroke="{stroke}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M22.5 11.63V6M20 8h5" fill="none"/>'
            f'<path d="M22.5 25s4.5-7.5 3-10.5c0 0-1-2.5-3-2.5s-3 2.5-3 2.5c-1.5 3 3 10.5 3 10.5"/>'
            f'<path d="M11.5 37c5.5 3.5 15.5 3.5 21 0v-7s9-4.5 6-10.5c-4-6.5-13.5-3.5-16 4V27v-3.5c-3.5-7.5-13-10.5-16-4-3 6 5 10 5 10V37z"/></g>'
            f'<path d="M11.5 30c5.5-3 15.5-3 21 0M11.5 33.5c5.5-3 15.5-3 21 0M11.5 37c5.5-3 15.5-3 21 0" stroke="{detail}" stroke-width="1.2" fill="none"/>'
        )
    return svgs


def compute_material_and_captures(board: chess.Board):
    start_counts = {chess.QUEEN: 1, chess.ROOK: 2, chess.BISHOP: 2, chess.KNIGHT: 2, chess.PAWN: 8}
    code_map = {chess.QUEEN: "Q", chess.ROOK: "R", chess.BISHOP: "B", chess.KNIGHT: "N", chess.PAWN: "P"}
    order = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)

    w_cur = {pt: 0 for pt in order}
    b_cur = {pt: 0 for pt in order}
    w_mat = b_mat = 0

    for piece in board.piece_map().values():
        if piece.piece_type == chess.KING:
            continue
        val = PIECE_VALUES[piece.piece_type]
        if piece.color == chess.WHITE:
            w_cur[piece.piece_type] += 1
            w_mat += val
        else:
            b_cur[piece.piece_type] += 1
            b_mat += val

    cap_by_white = []
    cap_by_black = []
    for pt in order:
        cap_by_white.extend(["b" + code_map[pt]] * max(0, start_counts[pt] - b_cur[pt]))
        cap_by_black.extend(["w" + code_map[pt]] * max(0, start_counts[pt] - w_cur[pt]))

    return cap_by_white, cap_by_black, (w_mat - b_mat)


# =============================================================================
# ПРОЦЕДУРНЫЕ ЗВУКИ ХОДОВ
# =============================================================================
class SoundEngine:
    def __init__(self):
        self.enabled = True
        self._sounds = {}
        try:
            import winsound
            self._ws = winsound
            self._sounds["move"] = self._make_knock(195, 0.042, 0.44)
            self._sounds["capture"] = self._make_knock(310, 0.062, 0.65)
            self._sounds["check"] = self._make_knock(640, 0.11, 0.40, chime=True)
        except Exception:
            self._ws = None

    @staticmethod
    def _make_knock(freq, dur, amp, chime=False):
        sr = 22050
        n = int(sr * dur)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            frames = bytearray()
            for i in range(n):
                t = i / sr
                env = math.exp(-t * (28 if chime else 78))
                sig = math.sin(2 * math.pi * freq * t)
                sig += (0.35 if chime else 0.45) * math.sin(2 * math.pi * freq * (1.5 if chime else 1.9) * t)
                val = max(-32767, min(32767, int(sig * env * amp * 32767)))
                frames += struct.pack("<h", val)
            wf.writeframes(bytes(frames))
        return buf.getvalue()

    def play(self, kind: str):
        if not self.enabled or not self._ws or kind not in self._sounds:
            return
        try:
            self._ws.PlaySound(self._sounds[kind], self._ws.SND_MEMORY | self._ws.SND_ASYNC)
        except Exception:
            pass


# =============================================================================
# ВИДЖЕТЫ ИГРОКОВ И СЪЕДЕННЫХ ФИГУР
# =============================================================================
class CapturedStripWidget(QWidget):
    def __init__(self, renderers: dict):
        super().__init__()
        self.renderers = renderers
        self.pieces = []
        self.advantage = 0
        self.setFixedHeight(22)
        self.setMinimumWidth(140)

    def set_data(self, pieces: list, advantage: int):
        self.pieces = pieces
        self.advantage = advantage
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = 0.0
        sz = 20.0
        prev_type = None

        for key in self.pieces:
            if prev_type is not None:
                x += 9.5 if key == prev_type else 17.5
            r = self.renderers.get(key)
            if r:
                r.render(p, QRectF(x, 1.0, sz, sz))
            prev_type = key

        if self.pieces:
            x += sz + 6.0

        if self.advantage > 0:
            txt = f"+{self.advantage}"
            p.setFont(QFont("Cascadia Code", 9, QFont.Weight.Bold))
            tw = p.fontMetrics().horizontalAdvance(txt) + 12
            rect = QRectF(x, 2.0, tw, 18.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#3c4b2b"))
            p.drawRoundedRect(rect, 4, 4)
            p.setPen(QColor("#a5df69"))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, txt)


class AvatarBadge(QWidget):
    def __init__(self, is_ai: bool = False, is_white: bool = True):
        super().__init__()
        self.setFixedSize(36, 36)
        self.is_ai = is_ai
        self.is_white = is_white

    def set_style(self, is_ai: bool, is_white: bool):
        self.is_ai = is_ai
        self.is_white = is_white
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor("#e8e6e0") if self.is_white else QColor("#181715")
        fg = QColor("#21201d") if self.is_white else QColor("#81b64c")
        border = QColor("#81b64c") if self.is_ai else QColor("#57534c")

        p.setBrush(bg)
        p.setPen(QPen(border, 1.8))
        p.drawRoundedRect(QRectF(1.5, 1.5, 33, 33), 7, 7)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        if self.is_ai:
            p.drawRoundedRect(QRectF(10, 10, 16, 16), 3, 3)
            p.setBrush(bg)
            p.drawEllipse(QPointF(15, 16), 1.8, 1.8)
            p.drawEllipse(QPointF(21, 16), 1.8, 1.8)
            p.drawRect(QRectF(14, 21, 8, 1.8))
        else:
            p.drawEllipse(QPointF(18, 13.5), 4.8, 4.8)
            path = QPainterPath()
            path.moveTo(9.5, 28)
            path.quadTo(18, 19, 26.5, 28)
            path.closeSubpath()
            p.drawPath(path)


class PlayerPlateWidget(QFrame):
    def __init__(self, renderers: dict):
        super().__init__()
        self.setObjectName("PlayerPlate")
        self.setFixedHeight(54)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(10)

        self.avatar = AvatarBadge()
        lay.addWidget(self.avatar)

        mid = QVBoxLayout()
        mid.setSpacing(1)
        mid.setContentsMargins(0, 0, 0, 0)

        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        self.lbl_name = QLabel("Игрок")
        self.lbl_name.setStyleSheet("font-weight:700; font-size:13.5px; color:#f4f2ec;")
        self.lbl_tag = QLabel("")
        self.lbl_tag.setStyleSheet(
            "font-family:'Cascadia Code','Consolas',monospace; font-size:10.5px; color:#a4a099;"
        )
        name_row.addWidget(self.lbl_name)
        name_row.addWidget(self.lbl_tag)
        name_row.addStretch()
        mid.addLayout(name_row)

        self.captured = CapturedStripWidget(renderers)
        mid.addWidget(self.captured)
        lay.addLayout(mid, 1)

        self.lbl_right = QLabel("")
        self.lbl_right.setStyleSheet(
            "background:#1d1c19; border:1px solid #3c3934; border-radius:5px; "
            "padding:3px 8px; color:#93ca5c; font-family:'Cascadia Code','Consolas',monospace; font-size:11px; font-weight:700;"
        )
        self.lbl_right.setVisible(False)
        lay.addWidget(self.lbl_right)

    def update_plate(self, name: str, tag: str, is_ai: bool, is_white: bool, active: bool, captured_keys: list, adv: int, badge: str = ""):
        self.lbl_name.setText(name)
        self.lbl_tag.setText(tag)
        self.avatar.set_style(is_ai, is_white)
        self.captured.set_data(captured_keys, adv)
        self.lbl_right.setVisible(bool(badge))
        if badge:
            self.lbl_right.setText(badge)

        if self.property("active") != active:
            self.setProperty("active", active)
            self.style().unpolish(self)
            self.style().polish(self)


# =============================================================================
# ПОЛОСКА ОЦЕНКИ (EVAL BAR)
# =============================================================================
class EvalBarWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedWidth(30)
        self.white_score = 0.0
        self.flipped = False

    def set_eval(self, white_score: float):
        self.white_score = max(-1.0, min(1.0, float(white_score)))
        self.update()

    def set_flipped(self, flipped: bool):
        self.flipped = flipped
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), 5, 5)
        p.setClipPath(clip)

        white_pct = 0.5 + 0.46 * self.white_score
        white_h = int(h * white_pct)

        p.fillRect(0, 0, w, h, QColor("#3e3b37"))
        if not self.flipped:
            p.fillRect(0, h - white_h, w, white_h, QColor("#f0eee8"))
        else:
            p.fillRect(0, 0, w, white_h, QColor("#f0eee8"))

        p.setPen(QPen(QColor("#81b64c"), 1.5))
        p.drawLine(0, h // 2, w, h // 2)

        cp = self.white_score * 5.0
        txt = f"{abs(cp):.1f}"
        p.setFont(QFont("Cascadia Code", 8, QFont.Weight.Bold))
        if self.white_score >= 0:
            p.setPen(QColor("#24221f"))
            y = h - 11 if not self.flipped else 13
        else:
            p.setPen(QColor("#f0eee8"))
            y = 13 if not self.flipped else h - 11
        p.drawText(QRectF(0, y - 8, w, 16), Qt.AlignmentFlag.AlignCenter, txt)


# =============================================================================
# ДИАЛОГ ПРЕВРАЩЕНИЯ ПЕШКИ С SVG-ИКОНКАМИ
# =============================================================================
class PromotionDialog(QDialog):
    def __init__(self, is_white: bool, renderers: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Превращение пешки")
        self.setModal(True)
        self.chosen = chess.QUEEN

        lay = QHBoxLayout(self)
        lay.setSpacing(8)
        prefix = "w" if is_white else "b"
        for p_type, code, name in [
            (chess.QUEEN, "Q", "Ферзь"),
            (chess.ROOK, "R", "Ладья"),
            (chess.BISHOP, "B", "Слон"),
            (chess.KNIGHT, "N", "Конь"),
        ]:
            pix = QPixmap(46, 46)
            pix.fill(Qt.GlobalColor.transparent)
            pt = QPainter(pix)
            renderers[prefix + code].render(pt, QRectF(2, 2, 42, 42))
            pt.end()

            btn = QPushButton(name)
            btn.setIcon(QIcon(pix))
            btn.setIconSize(QSize(34, 34))
            btn.setMinimumSize(102, 54)
            btn.clicked.connect(lambda _, pt_v=p_type: self._pick(pt_v))
            lay.addWidget(btn)

    def _pick(self, pt):
        self.chosen = pt
        self.accept()


# =============================================================================
# ИНТЕРАКТИВНАЯ ДОСКА (PIXMAP КЭШ + 60 FPS АНИМАЦИИ + ЗНАЧКИ + ВЕКТОРНАЯ КНИГА)
# =============================================================================
class ChessBoardWidget(QWidget):
    move_attempted = Signal(object)

    def __init__(self, renderers: dict):
        super().__init__()
        self.setMinimumSize(460, 460)
        self.setMouseTracking(True)
        self.renderers = renderers

        self._pix_cache = {}
        self._pix_cache_bucket = 0

        self.board = chess.Board()
        self.flipped = False
        self.interactive = True
        self.theme_name = "Chess.com Зелёная"

        self.selected_sq = None
        self.hover_sq = None
        self.dragging = False
        self.drag_pos = QPointF()
        self.drag_scale = 1.0
        self._last_move_was_drag = False

        self.last_move = None
        self.move_badge = None
        self.arrows = []
        self.hanging_squares = []

        self.anim_active = False
        self.anim_start = 0.0
        self.anim_duration = 0.18
        self.anim_from = None
        self.anim_to = None
        self.anim_piece_key = None
        self.anim_rook = None
        self.anim_captured = None

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._on_anim_tick)

    def _get_piece_pixmap(self, key: str, size_px: int) -> QPixmap:
        bucket = max(24, int(round(size_px / 4.0) * 4))
        if abs(bucket - self._pix_cache_bucket) > 12:
            self._pix_cache.clear()
            self._pix_cache_bucket = bucket
        cache_key = (key, bucket)
        pix = self._pix_cache.get(cache_key)
        if pix is None:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            real_sz = int(round(bucket * dpr))
            pix = QPixmap(real_sz, real_sz)
            pix.fill(Qt.GlobalColor.transparent)
            pt = QPainter(pix)
            pt.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.renderers[key].render(pt, QRectF(0, 0, real_sz, real_sz))
            pt.end()
            pix.setDevicePixelRatio(dpr)
            self._pix_cache[cache_key] = pix
        return pix

    def _draw_piece(self, p: QPainter, key: str, rect: QRectF):
        pix = self._get_piece_pixmap(key, int(round(rect.width())))
        p.drawPixmap(rect, pix, QRectF(0, 0, pix.width(), pix.height()))

    def consume_drag_flag(self) -> bool:
        val = self._last_move_was_drag
        self._last_move_was_drag = False
        return val

    def _piece_key(self, piece: chess.Piece) -> str:
        c = "w" if piece.color == chess.WHITE else "b"
        m = {chess.PAWN: "P", chess.KNIGHT: "N", chess.BISHOP: "B", chess.ROOK: "R", chess.QUEEN: "Q", chess.KING: "K"}
        return c + m[piece.piece_type]

    def _board_rect(self) -> QRectF:
        margin = 10.0
        side = max(100.0, min(self.width(), self.height()) - 2.0 * margin)
        return QRectF((self.width() - side) / 2.0, (self.height() - side) / 2.0, side, side)

    def _sq_to_xy(self, sq: int, rect: QRectF):
        f = chess.square_file(sq)
        r = chess.square_rank(sq)
        col = (7 - f) if self.flipped else f
        row = r if self.flipped else (7 - r)
        cell = rect.width() / 8.0
        return rect.x() + col * cell, rect.y() + row * cell, cell

    def _pos_to_sq(self, pt: QPointF):
        rect = self._board_rect()
        if not rect.contains(pt):
            return None
        cell = rect.width() / 8.0
        col = int((pt.x() - rect.x()) // cell)
        row = int((pt.y() - rect.y()) // cell)
        if not (0 <= col < 8 and 0 <= row < 8):
            return None
        f = (7 - col) if self.flipped else col
        r = row if self.flipped else (7 - row)
        return chess.square(f, r)

    def _ensure_timer(self):
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _on_anim_tick(self):
        need_more = False

        if self.dragging:
            diff = 1.22 - self.drag_scale
            if abs(diff) > 0.005:
                self.drag_scale += diff * 0.34
                need_more = True
            else:
                self.drag_scale = 1.22
        else:
            self.drag_scale = 1.0

        if self.anim_active:
            t = (time.perf_counter() - self.anim_start) / self.anim_duration
            if t >= 1.0:
                self.anim_active = False
                self.anim_rook = None
                self.anim_captured = None
            else:
                need_more = True

        if self.board.is_check():
            need_more = True

        self.update()
        if not need_more and not self.dragging and not self.anim_active:
            self._anim_timer.stop()

    def set_state(self, board: chess.Board, last_move=None, arrows=None, hanging=None, animate_move=None, badge=None):
        old_board = self.board
        self.anim_active = False
        self.anim_rook = None
        self.anim_captured = None

        if animate_move is not None:
            mover = old_board.piece_at(animate_move.from_square)
            if mover is not None:
                self.anim_active = True
                self.anim_start = time.perf_counter()
                self.anim_from = animate_move.from_square
                self.anim_to = animate_move.to_square
                self.anim_piece_key = self._piece_key(mover)

                cap_piece = old_board.piece_at(animate_move.to_square)
                if cap_piece is not None:
                    self.anim_captured = (animate_move.to_square, self._piece_key(cap_piece))

                if old_board.is_castling(animate_move):
                    rank = chess.square_rank(animate_move.from_square)
                    if chess.square_file(animate_move.to_square) == 6:
                        r_from, r_to = chess.square(7, rank), chess.square(5, rank)
                    else:
                        r_from, r_to = chess.square(0, rank), chess.square(3, rank)
                    rp = old_board.piece_at(r_from)
                    if rp is not None:
                        self.anim_rook = (r_from, r_to, self._piece_key(rp))

                self._ensure_timer()

        self.board = board.copy(stack=False)
        self.last_move = last_move
        self.move_badge = badge
        self.arrows = arrows if arrows is not None else []
        self.hanging_squares = hanging if hanging is not None else []
        self.selected_sq = None
        self.dragging = False
        self.drag_scale = 1.0
        self.setCursor(Qt.CursorShape.ArrowCursor)
        if self.board.is_check():
            self._ensure_timer()
        self.update()

    def _try_make_move(self, from_sq: int, to_sq: int, from_drag: bool):
        if from_sq == to_sq:
            return False
        promo_moves = [m for m in self.board.legal_moves if m.from_square == from_sq and m.to_square == to_sq]
        if not promo_moves:
            return False
        if len(promo_moves) > 1:
            dlg = PromotionDialog(self.board.turn == chess.WHITE, self.renderers, self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                mv = chess.Move(from_sq, to_sq, promotion=dlg.chosen)
            else:
                return False
        else:
            mv = promo_moves[0]
        self._last_move_was_drag = from_drag
        self.selected_sq = None
        self.dragging = False
        self.drag_scale = 1.0
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.move_attempted.emit(mv)
        return True

    def mousePressEvent(self, event):
        if not self.interactive or event.button() != Qt.MouseButton.LeftButton:
            return
        sq = self._pos_to_sq(event.position())
        if sq is None:
            return
        if self.selected_sq is not None and self._try_make_move(self.selected_sq, sq, from_drag=False):
            return
        piece = self.board.piece_at(sq)
        if piece and piece.color == self.board.turn:
            self.selected_sq = sq
            self.dragging = True
            self.drag_pos = event.position()
            self.hover_sq = sq
            self.drag_scale = 1.02
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._ensure_timer()
        else:
            self.selected_sq = None
            self.dragging = False
        self.update()

    def mouseMoveEvent(self, event):
        sq = self._pos_to_sq(event.position())
        if self.dragging:
            self.drag_pos = event.position()
            self.hover_sq = sq
            self.update()
            return

        self.hover_sq = sq
        if self.interactive and sq is not None:
            piece = self.board.piece_at(sq)
            if piece and piece.color == self.board.turn:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if not self.interactive or not self.dragging:
            return
        self.dragging = False
        self.drag_scale = 1.0
        self.setCursor(Qt.CursorShape.ArrowCursor)
        to_sq = self._pos_to_sq(event.position())
        if to_sq is not None and self.selected_sq is not None and to_sq != self.selected_sq:
            self._try_make_move(self.selected_sq, to_sq, from_drag=True)
        self.update()

    def leaveEvent(self, event):
        self.hover_sq = None
        if not self.dragging:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = self._board_rect()
        cell = rect.width() / 8.0
        light_c, dark_c, coord_on_light, coord_on_dark = BOARD_THEMES[self.theme_name]

        clip = QPainterPath()
        clip.addRoundedRect(rect, 6, 6)
        p.save()
        p.setClipPath(clip)

        # 1. Клетки
        for sq in range(64):
            x, y, _ = self._sq_to_xy(sq, rect)
            is_light = (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
            p.fillRect(QRectF(x, y, cell + 0.5, cell + 0.5), QColor(light_c if is_light else dark_c))

        # 2. Подсветка последнего хода
        if self.last_move:
            hl = QColor(245, 246, 130, 145)
            if self.move_badge:
                code = self.move_badge["code"]
                if code == "!!":
                    hl = QColor(27, 172, 166, 155)
                elif code == "??":
                    hl = QColor(202, 52, 49, 130)
                elif code == "BOOK":
                    hl = QColor(186, 150, 108, 125)
            for sq in (self.last_move.from_square, self.last_move.to_square):
                x, y, _ = self._sq_to_xy(sq, rect)
                p.fillRect(QRectF(x, y, cell, cell), hl)

        # 3. Выбранная клетка
        if self.selected_sq is not None:
            x, y, _ = self._sq_to_xy(self.selected_sq, rect)
            p.fillRect(QRectF(x, y, cell, cell), QColor(245, 246, 130, 185))

        # 4. Белая рамка клетки под курсором при перетаскивании
        if self.dragging and self.hover_sq is not None:
            hx, hy, _ = self._sq_to_xy(self.hover_sq, rect)
            p.setPen(QPen(QColor(255, 255, 255, 195), max(2.5, cell * 0.055)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            inset = max(1.5, cell * 0.03)
            p.drawRect(QRectF(hx + inset, hy + inset, cell - 2 * inset, cell - 2 * inset))

        # 5. Пульсирующая подсветка шаха / мата
        if self.board.is_check():
            ksq = self.board.king(self.board.turn)
            if ksq is not None:
                x, y, _ = self._sq_to_xy(ksq, rect)
                pulse = 0.78 + 0.22 * math.sin(time.perf_counter() * 5.5)
                grad = QRadialGradient(x + cell / 2, y + cell / 2, cell * (0.64 * pulse))
                grad.setColorAt(0.0, QColor(240, 45, 45, int(240 * pulse)))
                grad.setColorAt(0.7, QColor(220, 35, 35, int(135 * pulse)))
                grad.setColorAt(1.0, QColor(220, 35, 35, 0))
                p.fillRect(QRectF(x, y, cell, cell), grad)

        # 6. Радар висящих фигур
        for hsq in self.hanging_squares:
            x, y, _ = self._sq_to_xy(hsq, rect)
            p.setPen(QPen(QColor(239, 68, 68, 225), 3.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(x + 2.5, y + 2.5, cell - 5, cell - 5), 4, 4)

        # 7. Координаты
        p.setFont(QFont("Bahnschrift", max(8, int(cell * 0.165)), QFont.Weight.Bold))
        for i in range(8):
            rank_idx = i if self.flipped else (7 - i)
            file_idx = 7 if self.flipped else 0
            is_light = (file_idx + rank_idx) % 2 == 1
            p.setPen(QColor(coord_on_light if is_light else coord_on_dark))
            p.drawText(
                QRectF(rect.x() + 4, rect.y() + i * cell + 2, cell * 0.3, cell * 0.3),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                str(rank_idx + 1),
            )
            col_file = (7 - i) if self.flipped else i
            bot_rank = 7 if self.flipped else 0
            is_light_b = (col_file + bot_rank) % 2 == 1
            p.setPen(QColor(coord_on_light if is_light_b else coord_on_dark))
            p.drawText(
                QRectF(rect.x() + i * cell, rect.y() + 7 * cell + cell * 0.68, cell - 4, cell * 0.3),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                "abcdefgh"[col_file],
            )

        skip_squares = set()
        anim_t = 1.0
        if self.anim_active:
            anim_t = max(0.0, min(1.0, (time.perf_counter() - self.anim_start) / self.anim_duration))
            skip_squares.add(self.anim_to)
            if self.anim_rook is not None:
                skip_squares.add(self.anim_rook[1])

        # 8. Статичные фигуры
        pad = cell * 0.055
        piece_sz = cell - 2 * pad
        for sq, piece in self.board.piece_map().items():
            if sq in skip_squares:
                continue
            x, y, _ = self._sq_to_xy(sq, rect)
            key = self._piece_key(piece)
            if self.dragging and sq == self.selected_sq:
                p.save()
                p.setOpacity(0.28)
                self._draw_piece(p, key, QRectF(x + pad, y + pad, piece_sz, piece_sz))
                p.restore()
                continue
            self._draw_piece(p, key, QRectF(x + pad, y + pad, piece_sz, piece_sz))

        # 9. Сбитая фигура плавно исчезает + волна взятия
        if self.anim_active and self.anim_captured is not None:
            csq, ckey = self.anim_captured
            cx, cy, _ = self._sq_to_xy(csq, rect)
            fade = max(0.0, 1.0 - max(0.0, (anim_t - 0.65) / 0.35))
            p.save()
            p.setOpacity(fade)
            self._draw_piece(p, ckey, QRectF(cx + pad, cy + pad, piece_sz, piece_sz))
            ring_alpha = int(160 * (1.0 - anim_t))
            if ring_alpha > 0:
                p.setPen(QPen(QColor(245, 158, 11, ring_alpha), max(2.0, cell * 0.05)))
                p.setBrush(Qt.BrushStyle.NoBrush)
                rad = cell * (0.18 + 0.34 * anim_t)
                p.drawEllipse(QPointF(cx + cell / 2, cy + cell / 2), rad, rad)
            p.restore()

        # 10. Маркеры легальных ходов
        if self.selected_sq is not None:
            targets = {m.to_square for m in self.board.legal_moves if m.from_square == self.selected_sq}
            for tsq in targets:
                x, y, _ = self._sq_to_xy(tsq, rect)
                cx, cy = x + cell / 2, y + cell / 2
                if self.board.piece_at(tsq) is not None:
                    p.setPen(QPen(QColor(0, 0, 0, 56), cell * 0.095))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawEllipse(QPointF(cx, cy), cell * 0.42, cell * 0.42)
                else:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(0, 0, 0, 52))
                    p.drawEllipse(QPointF(cx, cy), cell * 0.155, cell * 0.155)

        # 11. Стрелки ИИ / тренера
        for f_sq, t_sq, col, alpha in self.arrows:
            self._draw_arrow(p, rect, f_sq, t_sq, col, alpha)

        # 12. Скользящая фигура
        if self.anim_active:
            ease = 1.0 - (1.0 - anim_t) ** 3
            if self.anim_rook is not None:
                rf, rt, rk = self.anim_rook
                rx1, ry1, _ = self._sq_to_xy(rf, rect)
                rx2, ry2, _ = self._sq_to_xy(rt, rect)
                rx = rx1 + (rx2 - rx1) * ease
                ry = ry1 + (ry2 - ry1) * ease
                self._draw_piece(p, rk, QRectF(rx + pad, ry + pad, piece_sz, piece_sz))

            fx, fy, _ = self._sq_to_xy(self.anim_from, rect)
            tx, ty, _ = self._sq_to_xy(self.anim_to, rect)
            cx = fx + (tx - fx) * ease + cell / 2
            cy = fy + (ty - fy) * ease + cell / 2
            pop = 1.0 + 0.07 * math.sin(math.pi * anim_t)
            sz = (cell * 0.89) * pop
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, int(55 * math.sin(math.pi * anim_t))))
            p.drawEllipse(QPointF(cx, cy + cell * 0.34), sz * 0.33, sz * 0.11)
            self._draw_piece(
                p, self.anim_piece_key,
                QRectF(cx - sz / 2, cy - sz / 2 - cell * 0.04 * math.sin(math.pi * anim_t), sz, sz)
            )

        p.restore()

        # 13. Круглый значок оценки хода в правом верхнем углу клетки (включая книгу дебютов)
        if self.last_move and self.move_badge and not self.anim_active:
            self._draw_move_badge(p, rect, self.last_move.to_square, self.move_badge)

        # 14. Поднятая мышкой фигура поверх всего
        if self.dragging and self.selected_sq is not None:
            piece = self.board.piece_at(self.selected_sq)
            if piece:
                sz = cell * self.drag_scale
                lift_y = cell * 0.08 * (self.drag_scale - 1.0) / 0.22
                cx = self.drag_pos.x()
                cy = self.drag_pos.y()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(0, 0, 0, 88))
                p.drawEllipse(QPointF(cx, cy + sz * 0.34), sz * 0.32, sz * 0.12)
                self._draw_piece(p, self._piece_key(piece), QRectF(cx - sz / 2, cy - sz / 2 - lift_y, sz, sz))

    def _draw_move_badge(self, p: QPainter, rect: QRectF, sq: int, badge: dict):
        x, y, cell = self._sq_to_xy(sq, rect)
        r = max(10.0, cell * 0.215)
        cx = x + cell - r * 0.28
        cy = y + r * 0.28

        # Тень
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 108))
        p.drawEllipse(QPointF(cx + 1.4, cy + 2.0), r, r)

        # Круг
        p.setBrush(QColor(badge["color"]))
        p.setPen(QPen(QColor(255, 255, 255, 55), 1.1))
        p.drawEllipse(QPointF(cx, cy), r, r)

        code = badge["code"]
        if code == "BOOK":
            # Чёткая векторная иконка открытой книги (как дебютный ход в Chess.com)
            w = r * 0.56
            h = r * 0.42
            p.setPen(QPen(QColor("#ffffff"), max(1.5, r * 0.12), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(QColor(255, 255, 255, 40))

            left_page = QPainterPath()
            left_page.moveTo(cx, cy - h * 0.72)
            left_page.quadTo(cx - w * 0.55, cy - h * 1.05, cx - w, cy - h * 0.70)
            left_page.lineTo(cx - w, cy + h * 0.78)
            left_page.quadTo(cx - w * 0.55, cy + h * 0.48, cx, cy + h * 0.85)
            left_page.closeSubpath()
            p.drawPath(left_page)

            right_page = QPainterPath()
            right_page.moveTo(cx, cy - h * 0.72)
            right_page.quadTo(cx + w * 0.55, cy - h * 1.05, cx + w, cy - h * 0.70)
            right_page.lineTo(cx + w, cy + h * 0.78)
            right_page.quadTo(cx + w * 0.55, cy + h * 0.48, cx, cy + h * 0.85)
            right_page.closeSubpath()
            p.drawPath(right_page)
        else:
            pt_size = max(8, int(r * (0.92 if len(code) > 1 else 1.08)))
            p.setFont(QFont("Segoe UI", pt_size, QFont.Weight.Black))
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(cx - r, cy - r, r * 2, r * 2), Qt.AlignmentFlag.AlignCenter, code)

    def _draw_arrow(self, p: QPainter, rect: QRectF, f_sq: int, t_sq: int, color: QColor, alpha: int):
        fx, fy, cell = self._sq_to_xy(f_sq, rect)
        tx, ty, _ = self._sq_to_xy(t_sq, rect)
        p1 = QPointF(fx + cell / 2, fy + cell / 2)
        p2 = QPointF(tx + cell / 2, ty + cell / 2)

        dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
        dist = math.hypot(dx, dy)
        if dist < 5:
            return
        ux, uy = dx / dist, dy / dist
        px, py = -uy, ux

        head_len = cell * 0.36
        head_w = cell * 0.23
        shaft_w = cell * 0.105

        start = QPointF(p1.x() + ux * cell * 0.16, p1.y() + uy * cell * 0.16)
        neck = QPointF(p2.x() - ux * head_len, p2.y() - uy * head_len)

        poly = QPolygonF([
            QPointF(start.x() + px * shaft_w, start.y() + py * shaft_w),
            QPointF(neck.x() + px * shaft_w, neck.y() + py * shaft_w),
            QPointF(neck.x() + px * head_w, neck.y() + py * head_w),
            p2,
            QPointF(neck.x() - px * head_w, neck.y() - py * head_w),
            QPointF(neck.x() - px * shaft_w, neck.y() - py * shaft_w),
            QPointF(start.x() - px * shaft_w, start.y() - py * shaft_w),
        ])
        c = QColor(color)
        c.setAlpha(alpha)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPolygon(poly)


# =============================================================================
# ФОНОВЫЕ ПОТОКИ (НИ ОДНОГО ПРОГОНА GPU НА ГЛАВНОМ ПОТОКЕ UI)
# =============================================================================
class MoveEvalWorker(QThread):
    eval_ready = Signal(int, object, dict)

    def __init__(self, gen: int, engine: ChessEngine, board_before: chess.Board, move: chess.Move, loops: int):
        super().__init__()
        self.gen = gen
        self.engine = engine
        self.board_before = board_before.copy(stack=False)
        self.move = move
        self.loops = loops
        self.stop_flag = False

    def run(self):
        if self.stop_flag:
            return
        info = analyze_move(self.engine, self.board_before, self.move, loops=self.loops, mcts_sims=20)
        if not self.stop_flag:
            self.eval_ready.emit(self.gen, self.move, info)


class HintWorker(QThread):
    hint_ready = Signal(int, dict, dict)

    def __init__(self, gen: int, engine: ChessEngine, board: chess.Board, loops: int):
        super().__init__()
        self.gen = gen
        self.engine = engine
        self.board = board.copy(stack=False)
        self.loops = loops
        self.stop_flag = False

    def run(self):
        res = self.engine.choose_move(
            self.board,
            mcts_sims=80,
            temperature=0.0,
            loops=self.loops,
            batch_size=8,
            max_time=4.0,
            stop_check=lambda: self.stop_flag,
        )
        if res and not self.stop_flag:
            thought = explain_move(self.board, res)
            self.hint_ready.emit(self.gen, res, thought)


class BotMoveWorker(QThread):
    finished_move = Signal(int, object, dict, dict, dict)

    def __init__(self, gen: int, engine: ChessEngine, board: chess.Board, sims: int, temp: float, loops: int, max_time: float = 6.0, use_book: bool = True):
        super().__init__()
        self.gen = gen
        self.engine = engine
        self.board = board.copy(stack=False)
        self.sims = sims
        self.temp = temp
        self.loops = loops
        self.max_time = max_time
        self.use_book = use_book
        self.stop_flag = False

    def run(self):
        res = self.engine.choose_move(
            self.board,
            mcts_sims=self.sims,
            temperature=self.temp,
            loops=self.loops,
            batch_size=8,
            max_time=self.max_time,
            stop_check=lambda: self.stop_flag,
            use_book=self.use_book,
        )
        if not res or self.stop_flag:
            return

        mv = res["move"]
        analysis = analyze_move(
            self.engine,
            self.board,
            mv,
            loops=self.loops,
            mcts_sims=16,
            precomputed_before=res if self.sims > 0 else None,
        )
        thought = explain_move(self.board, res)
        if not self.stop_flag:
            self.finished_move.emit(self.gen, mv, res, thought, analysis)


class SelfPlayWorker(QThread):
    move_event = Signal(str, str, bool, dict, float, list, object)
    stats_event = Signal(dict)
    log_event = Signal(str)

    def __init__(self, engine_w: ChessEngine, engine_b: ChessEngine, learner: SelfPlayLearner):
        super().__init__()
        self.engine_w = engine_w
        self.engine_b = engine_b
        self.learner = learner
        self.stop_flag = False
        self.fast_mode = False
        self.delay_sec = 1.4
        self.sims = 48
        self.temp = 0.45
        self.loops = 3
        self.enable_rl = False

    def run(self):
        games = w_wins = b_wins = draws = 0
        while not self.stop_flag:
            board = chess.Board()
            trajectory = []
            ply = 0

            while not self.stop_flag and not board.is_game_over(claim_draw=True) and ply < 160:
                is_white = board.turn == chess.WHITE
                eng = self.engine_w if is_white else self.engine_b
                cur_temp = max(self.temp, 0.75) if ply < 12 else self.temp
                cur_sims = min(self.sims, 24) if self.fast_mode else self.sims
                contempt = 0.12 if is_white else -0.05

                res = eng.choose_move(
                    board,
                    mcts_sims=cur_sims,
                    temperature=cur_temp,
                    loops=self.loops,
                    add_noise=True,
                    contempt=contempt,
                    batch_size=8,
                    stop_check=lambda: self.stop_flag,
                )
                if not res or self.stop_flag:
                    break

                mv = res["move"]
                if self.enable_rl:
                    from chess_utils import encode_board as _enc
                    trajectory.append((_enc(board), res["policy_dist"], board.turn))

                if not self.fast_mode:
                    analysis = analyze_move(
                        eng, board, mv, loops=self.loops, mcts_sims=12, precomputed_before=res if cur_sims > 0 else None
                    )
                    badge = analysis["badge"]
                    eval_white = analysis["eval_white"]
                    thought = explain_move(board, res)
                    if analysis.get("opening"):
                        thought["reason"] = f"Теория: {analysis['opening']}. " + thought["reason"]

                    arrows = []
                    for i, (cm, _, _, _) in enumerate(res.get("candidates", [])[:3]):
                        col = QColor("#81b64c") if cm == mv else QColor("#38bdf8")
                        arrows.append((cm.from_square, cm.to_square, col, 200 if i == 0 else 105))
                    board.push(mv)
                    self.move_event.emit(board.fen(), mv.uci(), is_white, thought, eval_white, arrows, badge)

                    slept = 0.0
                    while slept < self.delay_sec and not self.stop_flag and not self.fast_mode:
                        time.sleep(0.05)
                        slept += 0.05
                else:
                    eval_white = res["value"] if is_white else -res["value"]
                    board.push(mv)
                    if ply % 6 == 0:
                        self.move_event.emit(board.fen(), mv.uci(), is_white, {}, eval_white, [], None)
                ply += 1

            if self.stop_flag:
                break

            outcome_white = (-1 if board.turn == chess.WHITE else 1) if board.is_checkmate() else 0
            games += 1
            if outcome_white == 1:
                w_wins += 1
                res_txt = "1-0 (Белые)"
            elif outcome_white == -1:
                b_wins += 1
                res_txt = "0-1 (Чёрные)"
            else:
                draws += 1
                res_txt = "½-½ (Ничья)"

            if self.enable_rl and trajectory:
                self.learner.add_game(trajectory, outcome_white)
                if len(self.learner.buffer) >= 64 and games % 2 == 0:
                    loss = self.learner.train_steps(batch_size=64, steps=4)
                    self.log_event.emit(f"Партия #{games}: {res_txt} ({ply} п/х) | RL #{self.learner.updates} loss={loss:.3f}")
                else:
                    self.log_event.emit(f"Партия #{games}: {res_txt} ({ply} п/х) | буфер RL: {len(self.learner.buffer)}")
            else:
                self.log_event.emit(f"Партия #{games}: {res_txt} ({ply} п/х)")

            self.stats_event.emit({
                "games": games, "w": w_wins, "d": draws, "b": b_wins,
                "buf": len(self.learner.buffer), "rl_steps": self.learner.updates, "rl_loss": self.learner.last_loss,
            })

            if not self.fast_mode:
                for _ in range(25):
                    if self.stop_flag or self.fast_mode:
                        break
                    time.sleep(0.05)


class DatasetTrainWorker(QThread):
    progress_sig = Signal(int, str)
    metrics_sig = Signal(dict)
    log_sig = Signal(str)
    done_sig = Signal(str)

    def __init__(self, data_dir: str, out_dir: str, preset: str, resume_path: str, epochs: int, batch_size: int, lr: float):
        super().__init__()
        self.data_dir = Path(data_dir)
        self.out_dir = Path(out_dir)
        self.preset = preset
        self.resume_path = resume_path
        self.epochs = epochs
        self.batch_size = batch_size
        self.lr = lr
        self.stop_flag = False

    def run(self):
        try:
            meta_file = self.data_dir / "meta.json"
            if not meta_file.exists():
                self.log_sig.emit(f"Ошибка: не найден {meta_file}")
                self.done_sig.emit("")
                return

            with open(meta_file, "r", encoding="utf-8") as f:
                meta = json.load(f)
            N = meta["count"]
            boards = np.memmap(self.data_dir / "boards.bin", dtype=np.uint8, mode="r", shape=(N, 65))
            moves = np.memmap(self.data_dir / "moves.bin", dtype=np.uint16, mode="r", shape=(N,))
            values = np.memmap(self.data_dir / "values.bin", dtype=np.int8, mode="r", shape=(N,))

            val_size = max(2048, min(30_000, int(N * 0.02)))
            train_n = N - val_size
            fast_val_end = min(N, train_n + min(val_size, 4096))

            device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            use_amp = device.type == "cuda"

            start_epoch = 1
            best_loss = float("inf")
            if self.resume_path and Path(self.resume_path).exists():
                ckpt = torch.load(self.resume_path, map_location=device, weights_only=False)
                cfg = {k: v for k, v in ckpt["config"].items() if k != "arch_version"}
                model = ChessFormer(**cfg).to(device)
                model.load_state_dict(ckpt["model"])
                start_epoch = ckpt.get("epoch", 0) + 1
                best_loss = ckpt.get("val_policy_loss", float("inf"))
                self.log_sig.emit(f"Продолжение с {Path(self.resume_path).name} (эпоха {start_epoch})")
            else:
                model = ChessFormer(**PRESETS[self.preset]).to(device)
                self.log_sig.emit(f"Старт новой модели ({self.preset}, {model.count_params()/1e6:.1f}M) на {device}")

            optimizer = torch.optim.AdamW(model.parameters(), lr=self.lr, weight_decay=0.01, betas=(0.9, 0.95))
            scaler = make_scaler(use_amp)
            step_weights = get_step_weights(model.n_loops)

            self.out_dir.mkdir(parents=True, exist_ok=True)
            rng = np.random.default_rng(42)
            num_batches = train_n // self.batch_size
            global_step = 0
            best_path = str(self.out_dir / "best.pt")

            for epoch in range(start_epoch, start_epoch + self.epochs):
                if self.stop_flag:
                    break
                model.train()
                perm = rng.permutation(train_n)
                win_lp = win_t1 = win_n = 0

                for b_idx in range(num_batches):
                    if self.stop_flag:
                        break
                    idx = perm[b_idx * self.batch_size : (b_idx + 1) * self.batch_size]
                    xb = torch.from_numpy(np.array(boards[idx], copy=True)).to(device)
                    ym = torch.from_numpy(np.array(moves[idx], copy=True)).long().to(device)
                    yv = (torch.from_numpy(np.array(values[idx], copy=True)).long().to(device) + 1).clamp(0, 2)

                    optimizer.zero_grad(set_to_none=True)
                    with torch.amp.autocast(device_type=device.type, enabled=use_amp):
                        outputs = model(xb, return_all_steps=True)
                        loss = 0.0
                        for ws, (pl, wl) in zip(step_weights, outputs):
                            lp_s = F.cross_entropy(pl, ym)
                            lv_s = F.cross_entropy(wl, yv)
                            loss = loss + ws * (lp_s + 0.45 * lv_s)

                    scaler.scale(loss).backward()
                    scaler.unscale_(optimizer)
                    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                    scaler.step(optimizer)
                    scaler.update()

                    bs = ym.shape[0]
                    win_lp += lp_s.item() * bs
                    win_t1 += (pl.detach().argmax(-1) == ym).sum().item()
                    win_n += bs
                    global_step += 1

                    if global_step % 50 == 0:
                        pct = int(100 * (b_idx + 1) / max(1, num_batches))
                        self.progress_sig.emit(pct, f"Эпоха {epoch} | шаг {global_step} | policy={win_lp/win_n:.3f}")

                    if global_step % 400 == 0:
                        test_m = evaluate(model, boards, moves, values, train_n, fast_val_end, self.batch_size * 2, device, use_amp)
                        train_t1 = 100.0 * win_t1 / max(1, win_n)
                        train_p = win_lp / max(1, win_n)
                        is_best = test_m["policy_loss"] < best_loss
                        if is_best:
                            best_loss = test_m["policy_loss"]
                            if Path(best_path).exists() and not Path(self.out_dir / "best_prev.pt").exists():
                                import shutil
                                shutil.copy2(best_path, str(self.out_dir / "best_prev.pt"))
                            torch.save({
                                "epoch": epoch, "step": global_step, "preset": self.preset,
                                "config": model.config, "model": model.state_dict(),
                                "val_policy_loss": test_m["policy_loss"],
                                "top1": test_m["top1"], "top3": test_m["top3"],
                                "est_elo_raw": test_m["raw_elo"], "est_elo_mcts": test_m["mcts_elo"],
                                "dataset_meta": meta,
                            }, best_path)
                        self.metrics_sig.emit({
                            "epoch": epoch, "step": global_step,
                            "train_p": train_p, "train_t1": train_t1,
                            "test_p": test_m["policy_loss"], "test_t1": test_m["top1"],
                            "test_t3": test_m["top3"],
                            "tactics": f"{test_m['tactics']}/{test_m['tactics_total']}",
                            "raw_elo": test_m["raw_elo"], "mcts_elo": test_m["mcts_elo"],
                        })
                        self.log_sig.emit(
                            f"[Шаг {global_step}] Train Top1={train_t1:.1f}% | Test Top1={test_m['top1']:.1f}% | "
                            f"Тактика {test_m['tactics']}/20 | ~Эло {test_m['raw_elo']} (MCTS ~{test_m['mcts_elo']})"
                            + (" ★ best.pt" if is_best else "")
                        )
                        win_lp = win_t1 = win_n = 0
                        model.train()

            self.done_sig.emit(best_path)
        except Exception as e:
            self.log_sig.emit(f"Ошибка обучения: {e}")
            self.done_sig.emit("")


class DatasetBuildWorker(QThread):
    progress_sig = Signal(int, str)
    done_sig = Signal(bool, str)

    def __init__(self, input_path: str, out_dir: str, min_elo: int, max_positions: int, skip_plies: int):
        super().__init__()
        self.input_path = input_path
        self.out_dir = out_dir
        self.min_elo = min_elo
        self.max_positions = max_positions
        self.skip_plies = skip_plies
        self.stop_flag = False

    def run(self):
        try:
            def _cb(scanned, games, pos, max_p, msg):
                pct = int(min(99, 100 * pos / max(1, max_p)))
                self.progress_sig.emit(pct, msg)

            meta = build_dataset_from_pgn(
                input_path=self.input_path,
                out_dir_path=self.out_dir,
                min_elo=self.min_elo,
                max_elo=4000,
                max_positions=self.max_positions,
                skip_plies=self.skip_plies,
                min_plies=16,
                progress_cb=_cb,
                stop_check=lambda: self.stop_flag,
            )
            self.progress_sig.emit(100, f"Готово: {meta['count']:,} позиций из {meta['games']:,} партий")
            self.done_sig.emit(True, self.out_dir)
        except Exception as e:
            self.done_sig.emit(False, str(e))


class ArenaWorker(QThread):
    progress_sig = Signal(int, int, int, int, int)
    done_sig = Signal(dict)

    def __init__(self, ckpt_a: str, ckpt_b: str, games: int = 8, mcts_sims: int = 40):
        super().__init__()
        self.ckpt_a = ckpt_a
        self.ckpt_b = ckpt_b
        self.games = games
        self.mcts_sims = mcts_sims
        self.stop_flag = False

    def run(self):
        try:
            eng_a = ChessEngine(self.ckpt_a)
            eng_b = ChessEngine(self.ckpt_b)
            res = run_arena_match(
                eng_a, eng_b,
                games=self.games,
                mcts_sims=self.mcts_sims,
                progress_cb=lambda g, tot, wa, d, wb: self.progress_sig.emit(g, tot, wa, d, wb),
                stop_check=lambda: self.stop_flag,
            )
            self.done_sig.emit(res)
        except Exception as e:
            self.done_sig.emit({"error": str(e)})


# =============================================================================
# ГЛАВНОЕ ОКНО ПРИЛОЖЕНИЯ
# =============================================================================
class ChessStudioWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ChessStudio AI // ChessFormer Pro")
        if Path("chess_studio.ico").exists():
            self.setWindowIcon(QIcon("chess_studio.ico"))
        self.resize(1380, 860)

        self.app_cfg = load_app_config()

        svgs = _build_piece_svgs()
        self.renderers = {k: QSvgRenderer(QByteArray(v.encode("utf-8"))) for k, v in svgs.items()}

        self.sound = SoundEngine()
        self.sound.enabled = bool(self.app_cfg.get("sound_enabled", True))
        self.engine_main = ChessEngine()
        self.engine_black = ChessEngine()
        self.learner = SelfPlayLearner(self.engine_main)

        self.game_board = chess.Board()
        self.move_records = []
        self.view_ply = 0
        self.game_gen = 0

        self.player_color = chess.WHITE
        self.blunder_paused = False
        self.live_arrows = []

        self.bot_worker = None
        self.eval_worker = None
        self.hint_worker = None
        self._retired_workers = []
        self.sp_worker = None
        self.train_worker = None
        self.build_worker = None
        self.arena_worker = None

        self._build_ui()
        self._apply_saved_config()
        self._autoload_default_checkpoint()
        self._sync_player_plates(self.game_board)
        self._refresh_ckpt_list()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main_lay = QHBoxLayout(root)
        main_lay.setContentsMargins(0, 0, 14, 14)
        main_lay.setSpacing(14)

        # 1. Левое боковое меню
        self.sidebar = SidebarNav()
        main_lay.addWidget(self.sidebar)

        # 2. Центральная колонка с доской
        left_col = QVBoxLayout()
        left_col.setContentsMargins(0, 14, 0, 0)
        left_col.setSpacing(8)

        self.top_plate = PlayerPlateWidget(self.renderers)
        left_col.addWidget(self.top_plate)

        board_frame = QFrame()
        board_frame.setObjectName("BoardFrame")
        bf_lay = QHBoxLayout(board_frame)
        bf_lay.setContentsMargins(10, 10, 10, 10)
        bf_lay.setSpacing(10)

        self.eval_bar = AnimatedEvalBar()
        self.board_widget = ChessBoardWidget(self.renderers)
        self.board_widget.move_attempted.connect(self.on_human_move)
        bf_lay.addWidget(self.eval_bar)
        bf_lay.addWidget(self.board_widget, 1)
        left_col.addWidget(board_frame, 1)

        self.bot_plate = PlayerPlateWidget(self.renderers)
        left_col.addWidget(self.bot_plate)

        util_bar = QHBoxLayout()
        util_bar.setSpacing(8)
        self.cmb_theme = QComboBox()
        self.cmb_theme.addItems(list(BOARD_THEMES.keys()))
        self.cmb_theme.currentTextChanged.connect(self._on_theme_change)
        btn_flip = QPushButton("Перевернуть")
        btn_flip.clicked.connect(self._flip_board)
        self.btn_sound = QPushButton("Звук: ВКЛ")
        self.btn_sound.clicked.connect(self._toggle_sound)
        btn_fen = QPushButton("Загрузить FEN")
        btn_fen.clicked.connect(self._load_fen_dialog)
        self.lbl_hotkey_hint = QLabel("Стрелки ← → листают историю")
        self.lbl_hotkey_hint.setObjectName("Muted")
        util_bar.addWidget(self.lbl_hotkey_hint)
        util_bar.addStretch()
        util_bar.addWidget(btn_fen)
        util_bar.addWidget(self.cmb_theme)
        util_bar.addWidget(btn_flip)
        util_bar.addWidget(self.btn_sound)
        left_col.addLayout(util_bar)

        main_lay.addLayout(left_col, 3)

        # 3. Правая панель (QStackedWidget управляемый SidebarNav)
        right_panel = QFrame()
        right_panel.setObjectName("SidePanel")
        right_panel.setFixedWidth(470)
        r_lay = QVBoxLayout(right_panel)
        r_lay.setContentsMargins(12, 12, 12, 12)
        r_lay.setSpacing(10)
        main_lay.setContentsMargins(0, 0, 14, 14)

        top_wrapper = QVBoxLayout()
        top_wrapper.setContentsMargins(0, 14, 0, 0)
        top_wrapper.addWidget(right_panel)

        ckpt_row = QHBoxLayout()
        btn_load = QPushButton("Загрузить .pt")
        btn_load.clicked.connect(self._pick_main_checkpoint)
        btn_exam = QPushButton("Экзамен (20 задач)")
        btn_exam.clicked.connect(self._run_exam_dialog)
        ckpt_row.addWidget(btn_load)
        ckpt_row.addWidget(btn_exam)
        r_lay.addLayout(ckpt_row)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_play_tab())
        self.pages.addWidget(self._build_selfplay_tab())
        self.pages.addWidget(self._build_lab_tab())
        self.pages.addWidget(self._build_settings_tab())
        r_lay.addWidget(self.pages, 1)

        self.sidebar.page_changed.connect(self._on_sidebar_page_changed)
        main_lay.addLayout(top_wrapper)

        self.toast = ToastBanner(self)

    def _on_sidebar_page_changed(self, idx: int):
        self.pages.setCurrentIndex(idx)
        if idx == 2:
            self._refresh_ckpt_list()
            self.chart.reload_csv()

    def _apply_saved_config(self):
        cfg = self.app_cfg
        theme = cfg.get("board_theme", "Chess.com Зелёная")
        if theme in BOARD_THEMES:
            self.cmb_theme.setCurrentText(theme)
            self.board_widget.theme_name = theme
        self.btn_sound.setText("Звук: ВКЛ" if self.sound.enabled else "Звук: ВЫКЛ")
        self.cmb_side.setCurrentText(cfg.get("player_color", "Белые"))
        self.cmb_strength.setCurrentIndex(int(cfg.get("strength_idx", 3)))
        self.spn_loops.setValue(int(cfg.get("loops", 3)))
        self.chk_coach.setChecked(bool(cfg.get("coach_enabled", True)))
        self.chk_radar.setChecked(bool(cfg.get("radar_enabled", True)))
        self.chk_ai_arrows.setChecked(bool(cfg.get("arrows_enabled", True)))
        self.chk_book.setChecked(bool(cfg.get("use_book", True)))
        self.lbl_data_dir.setText(cfg.get("dataset_dir", "dataset_pro"))
        if cfg.get("preset") in PRESETS:
            self.cmb_preset.setCurrentText(cfg["preset"])
        self.spn_epochs.setValue(int(cfg.get("epochs", 3)))
        self.spn_batch.setValue(int(cfg.get("batch_size", 128)))
        self.spn_sp_sims.setValue(int(cfg.get("sp_sims", 48)))
        self.sld_temp.setValue(int(cfg.get("sp_temp", 45)))
        self.sld_delay.setValue(int(cfg.get("sp_delay", 14)))

    def _save_current_config(self):
        self.app_cfg.update({
            "last_checkpoint": self.engine_main.checkpoint_path or self.app_cfg.get("last_checkpoint", ""),
            "board_theme": self.cmb_theme.currentText(),
            "sound_enabled": self.sound.enabled,
            "player_color": self.cmb_side.currentText(),
            "strength_idx": self.cmb_strength.currentIndex(),
            "loops": self.spn_loops.value(),
            "coach_enabled": self.chk_coach.isChecked(),
            "radar_enabled": self.chk_radar.isChecked(),
            "arrows_enabled": self.chk_ai_arrows.isChecked(),
            "use_book": self.chk_book.isChecked(),
            "dataset_dir": self.lbl_data_dir.text(),
            "preset": self.cmb_preset.currentText(),
            "epochs": self.spn_epochs.value(),
            "batch_size": self.spn_batch.value(),
            "sp_sims": self.spn_sp_sims.value(),
            "sp_temp": self.sld_temp.value(),
            "sp_delay": self.sld_delay.value(),
        })
        save_app_config(self.app_cfg)

    # -------------------------------------------------------------------------
    # ВКЛАДКА 1: ИГРА И ТРЕНЕР
    # -------------------------------------------------------------------------
    def _build_play_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setSpacing(8)
        lay.setContentsMargins(9, 9, 9, 9)

        grid = QGridLayout()
        grid.setVerticalSpacing(6)
        grid.addWidget(QLabel("Ваш цвет:"), 0, 0)
        self.cmb_side = QComboBox()
        self.cmb_side.addItems(["Белые", "Чёрные"])
        grid.addWidget(self.cmb_side, 0, 1)

        grid.addWidget(QLabel("Сила бота:"), 1, 0)
        self.cmb_strength = QComboBox()
        self.cmb_strength.addItems([
            "Учебный (мягкий, 0-ply)",
            "Обычный (интуиция, 0-ply)",
            "Средний (MCTS 60 узлов)",
            "Сильный (MCTS 180 узлов)",
            "Босс (MCTS 400 узлов)",
        ])
        self.cmb_strength.setCurrentIndex(2)
        grid.addWidget(self.cmb_strength, 1, 1)

        grid.addWidget(QLabel("Кругов мышления:"), 2, 0)
        self.spn_loops = QSpinBox()
        self.spn_loops.setRange(1, 5)
        self.spn_loops.setValue(3)
        grid.addWidget(self.spn_loops, 2, 1)
        lay.addLayout(grid)

        coach_row = QHBoxLayout()
        self.chk_coach = QCheckBox("Тренер")
        self.chk_coach.setChecked(True)
        self.chk_radar = QCheckBox("Радар")
        self.chk_radar.setChecked(True)
        self.chk_radar.toggled.connect(self._refresh_current_view)
        self.chk_ai_arrows = QCheckBox("Стрелки")
        self.chk_ai_arrows.setChecked(True)
        self.chk_book = QCheckBox("Дебютная книга")
        self.chk_book.setChecked(True)
        coach_row.addWidget(self.chk_coach)
        coach_row.addWidget(self.chk_radar)
        coach_row.addWidget(self.chk_ai_arrows)
        coach_row.addWidget(self.chk_book)
        lay.addLayout(coach_row)

        act_row = QGridLayout()
        act_row.setSpacing(6)
        btn_new = QPushButton("Новая партия")
        btn_new.setObjectName("PrimaryBtn")
        btn_new.clicked.connect(self.start_new_human_game)
        btn_reset = QPushButton("Сброс доски")
        btn_reset.clicked.connect(self.reset_board_clean)
        btn_hint = QPushButton("Подсказка")
        btn_hint.clicked.connect(self.request_hint)
        self.btn_undo = QPushButton("Вернуть ход")
        self.btn_undo.clicked.connect(self.undo_move)
        act_row.addWidget(btn_new, 0, 0, 1, 2)
        act_row.addWidget(btn_reset, 0, 2)
        act_row.addWidget(btn_hint, 1, 0, 1, 2)
        act_row.addWidget(self.btn_undo, 1, 2)
        lay.addLayout(act_row)

        coach_box = QFrame()
        coach_box.setObjectName("CoachBanner")
        cb_lay = QVBoxLayout(coach_box)
        cb_lay.setContentsMargins(10, 7, 10, 7)
        cb_lay.setSpacing(3)
        self.lbl_coach_title = QLabel("МЫСЛИ БОТА И ТРЕНЕРА")
        self.lbl_coach_title.setStyleSheet("color:#93ca5c; font-weight:700; font-size:11px; letter-spacing:0.9px;")
        self.lbl_coach_text = QLabel("Сделайте ход на доске или нажмите «Новая партия».")
        self.lbl_coach_text.setWordWrap(True)
        self.lbl_coach_pv = QLabel("")
        self.lbl_coach_pv.setObjectName("Muted")
        self.lbl_coach_pv.setWordWrap(True)
        cb_lay.addWidget(self.lbl_coach_title)
        cb_lay.addWidget(self.lbl_coach_text)
        cb_lay.addWidget(self.lbl_coach_pv)
        lay.addWidget(coach_box)

        self.btn_continue_after_blunder = QPushButton("Всё равно продолжить с этим ходом")
        self.btn_continue_after_blunder.setObjectName("WarnBtn")
        self.btn_continue_after_blunder.setVisible(False)
        self.btn_continue_after_blunder.clicked.connect(self._continue_after_blunder)
        lay.addWidget(self.btn_continue_after_blunder)

        self.review_banner = QFrame()
        self.review_banner.setObjectName("ReviewBanner")
        self.review_banner.setVisible(False)
        rb_lay = QHBoxLayout(self.review_banner)
        rb_lay.setContentsMargins(9, 5, 7, 5)
        self.lbl_review_info = QLabel("Просмотр истории")
        self.lbl_review_info.setStyleSheet("color:#f6c46b; font-weight:700; font-size:12px;")
        btn_back_live = QPushButton("К партии")
        btn_back_live.setFixedHeight(26)
        btn_back_live.clicked.connect(self.nav_last)
        rb_lay.addWidget(self.lbl_review_info, 1)
        rb_lay.addWidget(btn_back_live)
        lay.addWidget(self.review_banner)

        self.tbl_moves = QTableWidget(0, 3)
        self.tbl_moves.setObjectName("MoveTable")
        self.tbl_moves.setHorizontalHeaderLabels(["#", "БЕЛЫЕ", "ЧЁРНЫЕ"])
        self.tbl_moves.verticalHeader().setVisible(False)
        self.tbl_moves.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_moves.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tbl_moves.setAlternatingRowColors(True)
        self.tbl_moves.setShowGrid(False)
        hh = self.tbl_moves.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.tbl_moves.setColumnWidth(0, 38)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tbl_moves.cellClicked.connect(self._on_move_table_clicked)
        lay.addWidget(self.tbl_moves, 1)

        nav_row = QHBoxLayout()
        nav_row.setSpacing(5)
        for text, tip, handler in [
            ("|<", "В начало партии (Home)", self.nav_first),
            ("<",  "Прошлый ход (←)",        self.nav_prev),
            (">",  "Следующий ход (→)",      self.nav_next),
            (">|", "Последний ход (End)",    self.nav_last),
        ]:
            b = QPushButton(text)
            b.setObjectName("NavBtn")
            b.setFixedWidth(44)
            b.setToolTip(tip)
            b.clicked.connect(handler)
            nav_row.addWidget(b)

        self.btn_copy_pgn = QPushButton("Копировать PGN")
        self.btn_copy_pgn.setToolTip("Скопировать историю партии в стандартном формате PGN")
        self.btn_copy_pgn.clicked.connect(self.copy_match_pgn)
        nav_row.addWidget(self.btn_copy_pgn, 1)
        lay.addLayout(nav_row)
        return tab

    # -------------------------------------------------------------------------
    # ВКЛАДКА 2: САМОИГРА ИИ vs ИИ (МЕДЛЕННЫЙ / БЫСТРЫЙ + RL)
    # -------------------------------------------------------------------------
    def _build_selfplay_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setSpacing(8)
        lay.setContentsMargins(9, 9, 9, 9)

        mode_row = QHBoxLayout()
        self.btn_sp_slow = QPushButton("Медленный (мысли)")
        self.btn_sp_slow.setObjectName("PrimaryBtn")
        self.btn_sp_fast = QPushButton("Быстрый (разгон)")
        self.btn_sp_slow.clicked.connect(lambda: self._set_selfplay_mode(False))
        self.btn_sp_fast.clicked.connect(lambda: self._set_selfplay_mode(True))
        mode_row.addWidget(self.btn_sp_slow)
        mode_row.addWidget(self.btn_sp_fast)
        lay.addLayout(mode_row)

        grid = QGridLayout()
        grid.addWidget(QLabel("Пауза (медл.):"), 0, 0)
        self.sld_delay = QSlider(Qt.Orientation.Horizontal)
        self.sld_delay.setRange(3, 40)
        self.sld_delay.setValue(14)
        self.sld_delay.valueChanged.connect(self._on_sp_params_changed)
        self.lbl_delay = QLabel("1.4с")
        d_box = QHBoxLayout()
        d_box.addWidget(self.sld_delay)
        d_box.addWidget(self.lbl_delay)
        grid.addLayout(d_box, 0, 1)

        grid.addWidget(QLabel("MCTS узлов:"), 1, 0)
        self.spn_sp_sims = QSpinBox()
        self.spn_sp_sims.setRange(0, 300)
        self.spn_sp_sims.setValue(48)
        self.spn_sp_sims.valueChanged.connect(self._on_sp_params_changed)
        grid.addWidget(self.spn_sp_sims, 1, 1)

        grid.addWidget(QLabel("Разнообразие (T):"), 2, 0)
        self.sld_temp = QSlider(Qt.Orientation.Horizontal)
        self.sld_temp.setRange(5, 120)
        self.sld_temp.setValue(45)
        self.sld_temp.valueChanged.connect(self._on_sp_params_changed)
        self.lbl_temp = QLabel("0.45")
        t_box = QHBoxLayout()
        t_box.addWidget(self.sld_temp)
        t_box.addWidget(self.lbl_temp)
        grid.addLayout(t_box, 2, 1)
        lay.addLayout(grid)

        btn_b_ckpt = QPushButton("Загрузить отдельный .pt для Чёрных (опционально)")
        btn_b_ckpt.clicked.connect(self._pick_black_checkpoint)
        lay.addWidget(btn_b_ckpt)

        self.chk_rl = QCheckBox("Включить RL-дообучение в процессе самоигры")
        self.chk_rl.toggled.connect(self._on_sp_params_changed)
        lay.addWidget(self.chk_rl)

        ctrl_row = QHBoxLayout()
        self.btn_sp_start = QPushButton("Запустить ИИ vs ИИ")
        self.btn_sp_start.setObjectName("PrimaryBtn")
        self.btn_sp_start.clicked.connect(self.toggle_selfplay)
        btn_rl_save = QPushButton("Сохранить RL-веса")
        btn_rl_save.clicked.connect(self._save_rl_weights)
        ctrl_row.addWidget(self.btn_sp_start)
        ctrl_row.addWidget(btn_rl_save)
        lay.addLayout(ctrl_row)

        btn_quick_arena = QPushButton("⚔  Быстрый матч Арены (8 партий: Основной vs Чёрный)")
        btn_quick_arena.clicked.connect(self._run_quick_arena_from_selfplay)
        lay.addWidget(btn_quick_arena)

        self.lbl_sp_stats = QLabel("Матчей: 0 | Б: 0 · Н: 0 · Ч: 0")
        self.lbl_sp_stats.setStyleSheet("font-weight:700; color:#93ca5c; font-family:'Cascadia Code','Consolas',monospace;")
        lay.addWidget(self.lbl_sp_stats)

        fw = QFrame()
        fw.setObjectName("ThoughtWhite")
        fw_l = QVBoxLayout(fw)
        fw_l.setContentsMargins(9, 6, 9, 6)
        self.lbl_tw_head = QLabel("БЕЛЫЕ — ожидание")
        self.lbl_tw_head.setStyleSheet("font-weight:700; color:#f5f5f5; font-size:12px;")
        self.lbl_tw_body = QLabel("В медленном режиме здесь показаны мысли и план Белых.")
        self.lbl_tw_body.setWordWrap(True)
        fw_l.addWidget(self.lbl_tw_head)
        fw_l.addWidget(self.lbl_tw_body)
        lay.addWidget(fw)

        fb = QFrame()
        fb.setObjectName("ThoughtBlack")
        fb_l = QVBoxLayout(fb)
        fb_l.setContentsMargins(9, 6, 9, 6)
        self.lbl_tb_head = QLabel("ЧЁРНЫЕ — ожидание")
        self.lbl_tb_head.setStyleSheet("font-weight:700; color:#93ca5c; font-size:12px;")
        self.lbl_tb_body = QLabel("Здесь показаны мысли, уверенность и альтернативы Чёрных.")
        self.lbl_tb_body.setWordWrap(True)
        fb_l.addWidget(self.lbl_tb_head)
        fb_l.addWidget(self.lbl_tb_body)
        lay.addWidget(fb)

        self.txt_sp_log = QTextEdit()
        self.txt_sp_log.setReadOnly(True)
        lay.addWidget(self.txt_sp_log, 1)
        return tab

    # -------------------------------------------------------------------------
    # ВКЛАДКА 3: ЛАБОРАТОРИЯ ИИ (ДАТАСЕТ -> ОБУЧЕНИЕ -> ЧЕКПОИНТЫ И АРЕНА)
    # -------------------------------------------------------------------------
    def _build_lab_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setSpacing(8)
        lay.setContentsMargins(6, 6, 6, 6)

        sub_tabs = QTabWidget()
        sub_tabs.addTab(self._build_lab_dataset_subtab(), "1. Датасет")
        sub_tabs.addTab(self._build_lab_train_subtab(), "2. Обучение")
        sub_tabs.addTab(self._build_lab_ckpt_subtab(), "3. Арена / Веса")
        lay.addWidget(sub_tabs, 1)
        return tab

    def _build_lab_dataset_subtab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(8)
        lay.setContentsMargins(9, 9, 9, 9)

        info = QLabel("Соберите чистый датасет из .pgn / .pgn.zst (фильтр по Эло убирает слабые зевки и поднимает потолок модели).")
        info.setWordWrap(True)
        info.setObjectName("Muted")
        lay.addWidget(info)

        grid = QGridLayout()
        grid.addWidget(QLabel("Источник PGN:"), 0, 0)
        self.lbl_pgn_src = QLabel("pgn")
        btn_pgn = QPushButton("Выбрать")
        btn_pgn.clicked.connect(self._pick_pgn_source)
        r0 = QHBoxLayout()
        r0.addWidget(self.lbl_pgn_src, 1)
        r0.addWidget(btn_pgn)
        grid.addLayout(r0, 0, 1)

        grid.addWidget(QLabel("Папка вывода:"), 1, 0)
        self.lbl_ds_out = QLabel("dataset_2200")
        btn_out = QPushButton("Папка")
        btn_out.clicked.connect(self._pick_ds_out_dir)
        r1 = QHBoxLayout()
        r1.addWidget(self.lbl_ds_out, 1)
        r1.addWidget(btn_out)
        grid.addLayout(r1, 1, 1)

        grid.addWidget(QLabel("Мин. Эло игроков:"), 2, 0)
        self.spn_min_elo = QSpinBox()
        self.spn_min_elo.setRange(0, 3200)
        self.spn_min_elo.setSingleStep(100)
        self.spn_min_elo.setValue(2200)
        grid.addWidget(self.spn_min_elo, 2, 1)

        grid.addWidget(QLabel("Макс. позиций:"), 3, 0)
        self.spn_max_pos = QSpinBox()
        self.spn_max_pos.setRange(50_000, 10_000_000)
        self.spn_max_pos.setSingleStep(250_000)
        self.spn_max_pos.setValue(2_500_000)
        grid.addWidget(self.spn_max_pos, 3, 1)

        grid.addWidget(QLabel("Пропуск полуходов:"), 4, 0)
        self.spn_skip_plies = QSpinBox()
        self.spn_skip_plies.setRange(0, 12)
        self.spn_skip_plies.setValue(0)
        grid.addWidget(self.spn_skip_plies, 4, 1)
        lay.addLayout(grid)

        self.btn_ds_build = QPushButton("Собрать датасет из PGN")
        self.btn_ds_build.setObjectName("PrimaryBtn")
        self.btn_ds_build.clicked.connect(self.toggle_dataset_build)
        lay.addWidget(self.btn_ds_build)

        self.pbar_ds = QProgressBar()
        self.pbar_ds.setValue(0)
        lay.addWidget(self.pbar_ds)

        self.lbl_ds_status = QLabel("Готов к сборке. После завершения папка автоматически подставится во вкладку «2. Обучение».")
        self.lbl_ds_status.setWordWrap(True)
        self.lbl_ds_status.setObjectName("Muted")
        lay.addWidget(self.lbl_ds_status)
        lay.addStretch()
        return w

    def _build_lab_train_subtab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setSpacing(7)
        lay.setContentsMargins(9, 9, 9, 9)

        grid = QGridLayout()
        grid.addWidget(QLabel("Папка датасета:"), 0, 0)
        self.lbl_data_dir = QLabel("dataset_pro")
        btn_pick_data = QPushButton("Выбрать")
        btn_pick_data.clicked.connect(self._pick_data_dir)
        d_row = QHBoxLayout()
        d_row.addWidget(self.lbl_data_dir, 1)
        d_row.addWidget(btn_pick_data)
        grid.addLayout(d_row, 0, 1)

        grid.addWidget(QLabel("Пресет:"), 1, 0)
        self.cmb_preset = QComboBox()
        self.cmb_preset.addItems(list(PRESETS.keys()))
        self.cmb_preset.setCurrentText("loop_base")
        grid.addWidget(self.cmb_preset, 1, 1)

        grid.addWidget(QLabel("Эпох / Батч:"), 2, 0)
        eb_row = QHBoxLayout()
        self.spn_epochs = QSpinBox()
        self.spn_epochs.setRange(1, 30)
        self.spn_epochs.setValue(3)
        self.spn_batch = QSpinBox()
        self.spn_batch.setRange(32, 512)
        self.spn_batch.setSingleStep(32)
        self.spn_batch.setValue(128)
        eb_row.addWidget(self.spn_epochs)
        eb_row.addWidget(self.spn_batch)
        grid.addLayout(eb_row, 2, 1)
        lay.addLayout(grid)

        self.chk_resume = QCheckBox("Продолжить с текущего загруженного .pt")
        self.chk_resume.setChecked(True)
        lay.addWidget(self.chk_resume)

        self.btn_train_toggle = QPushButton("Запустить обучение")
        self.btn_train_toggle.setObjectName("PrimaryBtn")
        self.btn_train_toggle.clicked.connect(self.toggle_dataset_train)
        lay.addWidget(self.btn_train_toggle)

        self.pbar_train = QProgressBar()
        self.pbar_train.setValue(0)
        lay.addWidget(self.pbar_train)

        # График метрик + переключатель режимов
        chart_hdr = QHBoxLayout()
        chart_hdr.addWidget(QLabel("График прогресса:"))
        chart_hdr.addStretch()
        for label, mode in [("Эло", "elo"), ("Loss", "loss"), ("Top-1%", "acc")]:
            b = QPushButton(label)
            b.setFixedHeight(24)
            b.clicked.connect(lambda checked, m=mode: self.chart.set_mode(m))
            chart_hdr.addWidget(b)
        lay.addLayout(chart_hdr)

        self.chart = MetricsChartWidget()
        lay.addWidget(self.chart)

        self.lbl_train_metrics = QLabel("Train / Test статистика появится после первого теста.")
        self.lbl_train_metrics.setWordWrap(True)
        self.lbl_train_metrics.setStyleSheet("color:#93ca5c; font-weight:600;")
        lay.addWidget(self.lbl_train_metrics)

        self.txt_train_log = QTextEdit()
        self.txt_train_log.setReadOnly(True)
        self.txt_train_log.setMaximumHeight(110)
        lay.addWidget(self.txt_train_log)
        return tab

    def _build_lab_ckpt_subtab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(8)
        lay.setContentsMargins(9, 9, 9, 9)

        top = QHBoxLayout()
        top.addWidget(QLabel("Чекпоинты в папке checkpoints/:"))
        btn_ref = QPushButton("Обновить")
        btn_ref.clicked.connect(self._refresh_ckpt_list)
        top.addWidget(btn_ref)
        lay.addLayout(top)

        self.lst_ckpts = QListWidget()
        self.lst_ckpts.setStyleSheet("background:#181714; border:1px solid #34312d; border-radius:8px; padding:4px;")
        lay.addWidget(self.lst_ckpts, 1)

        row1 = QHBoxLayout()
        btn_use = QPushButton("Загрузить выбранный")
        btn_use.setObjectName("PrimaryBtn")
        btn_use.clicked.connect(self._load_selected_ckpt)
        btn_arena = QPushButton("⚔ Арена vs Текущий")
        btn_arena.clicked.connect(self._arena_vs_selected_ckpt)
        row1.addWidget(btn_use)
        row1.addWidget(btn_arena)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        btn_rollback = QPushButton("Откатить best.pt ← best_prev.pt")
        btn_rollback.clicked.connect(self._rollback_best_ckpt)
        row2.addWidget(btn_rollback)
        lay.addLayout(row2)

        self.lbl_arena_status = QLabel("Арена: выберите чекпоинт и сравните силу в матче из 8 партий.")
        self.lbl_arena_status.setWordWrap(True)
        self.lbl_arena_status.setStyleSheet("color:#93ca5c; font-weight:600;")
        lay.addWidget(self.lbl_arena_status)
        return w

    # -------------------------------------------------------------------------
    # ВКЛАДКА 4: НАСТРОЙКИ
    # -------------------------------------------------------------------------
    def _build_settings_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        lay.setContentsMargins(9, 9, 9, 9)

        card = QFrame()
        card.setObjectName("LabCard")
        c_lay = QVBoxLayout(card)
        c_lay.setSpacing(6)
        c_lay.addWidget(QLabel("Оборудование и движок"))
        dev_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU (без CUDA)"
        lbl_hw = QLabel(f"Устройство: {dev_name}\nТактическая защита: Мат в 1-2 хода + Анти-зевок (SEE) + Дебютная книга")
        lbl_hw.setWordWrap(True)
        lbl_hw.setObjectName("Muted")
        c_lay.addWidget(lbl_hw)
        lay.addWidget(card)

        card2 = QFrame()
        card2.setObjectName("LabCard")
        c2_lay = QVBoxLayout(card2)
        c2_lay.setSpacing(8)
        c2_lay.addWidget(QLabel("Управление данными"))
        btn_save_cfg = QPushButton("Сохранить текущие настройки сейчас")
        btn_save_cfg.clicked.connect(lambda: (self._save_current_config(), self.toast.show_message("Настройки сохранены")))
        btn_copy_fen = QPushButton("Скопировать текущий FEN")
        btn_copy_fen.clicked.connect(self._copy_current_fen)
        c2_lay.addWidget(btn_save_cfg)
        c2_lay.addWidget(btn_copy_fen)
        lay.addWidget(card2)

        lay.addStretch()
        return w

    # -------------------------------------------------------------------------
    # КАРТОЧКИ ИГРОКОВ И УТИЛИТЫ
    # -------------------------------------------------------------------------
    def _model_badge_text(self, eng: ChessEngine) -> str:
        if not eng.is_loaded():
            return "Нет модели"
        m = eng.meta
        elo = f"~{m['est_elo_raw']} Эло" if m.get("est_elo_raw") else f"{m.get('params_m', 0):.1f}M"
        return f"{Path(eng.checkpoint_path).name} · {elo} · {eng.device.type.upper()}"

    def _sync_player_plates(self, board: chess.Board, selfplay_active: bool = False):
        cap_by_w, cap_by_b, w_adv = compute_material_and_captures(board)
        w_plus = w_adv if w_adv > 0 else 0
        b_plus = -w_adv if w_adv < 0 else 0

        white_turn = (board.turn == chess.WHITE) and not board.is_game_over()
        black_turn = (board.turn == chess.BLACK) and not board.is_game_over()

        if selfplay_active:
            w_info = ("ИИ Белые", "Self-Play", True, True, white_turn, cap_by_w, w_plus, self._model_badge_text(self.engine_main))
            b_info = ("ИИ Чёрные", "Self-Play", True, False, black_turn, cap_by_b, b_plus, self._model_badge_text(self.engine_black))
        else:
            ai_badge = self._model_badge_text(self.engine_main)
            if self.player_color == chess.WHITE:
                w_info = ("Вы", "Белые", False, True, white_turn, cap_by_w, w_plus, "")
                b_info = ("ChessFormer AI", "Чёрные", True, False, black_turn, cap_by_b, b_plus, ai_badge)
            else:
                w_info = ("ChessFormer AI", "Белые", True, True, white_turn, cap_by_w, w_plus, ai_badge)
                b_info = ("Вы", "Чёрные", False, False, black_turn, cap_by_b, b_plus, "")

        if self.board_widget.flipped:
            self.top_plate.update_plate(*w_info)
            self.bot_plate.update_plate(*b_info)
        else:
            self.top_plate.update_plate(*b_info)
            self.bot_plate.update_plate(*w_info)

    def _autoload_default_checkpoint(self):
        cands = []
        last_p = self.app_cfg.get("last_checkpoint", "")
        if last_p:
            cands.append(Path(last_p))
        cands.extend([Path("checkpoints/best.pt"), Path("checkpoints/selfplay_rl.pt"), Path("best.pt")])
        for cand in cands:
            if cand.exists():
                self._load_main_ckpt(str(cand))
                return

    def _load_main_ckpt(self, path: str):
        try:
            meta = self.engine_main.load(path)
            if not self.engine_black.is_loaded():
                self.engine_black.load(path)
            self.learner = SelfPlayLearner(self.engine_main)
            self.spn_loops.setValue(meta.get("n_loops", 3))
            self._sync_player_plates(self.game_board)

            elo_r = meta.get("est_elo_raw", 0)
            elo_m = meta.get("est_elo_mcts", 0)
            elo_str = f"Эло: ~{elo_r} / MCTS ~{elo_m}" if elo_r else f"{meta.get('params_m', 0):.1f}M"
            self.sidebar.update_model_status(
                Path(path).name,
                elo_str,
                f"{self.engine_main.device.type.upper()} · Ep {meta.get('epoch', 0)}",
            )
            self._save_current_config()
            self.toast.show_message(f"Загружен {Path(path).name} ({elo_str})")
            self.lbl_coach_text.setText(
                f"Модель загружена ({Path(path).name}, эпоха {meta['epoch']}, Top-1: {meta['top1']:.1f}%). Можно играть."
            )
        except Exception as e:
            QMessageBox.critical(self, "Ошибка загрузки", f"Не удалось загрузить чекпоинт:\n{e}")

    def _pick_main_checkpoint(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите чекпоинт модели", "checkpoints", "PyTorch (*.pt)")
        if path:
            self._load_main_ckpt(path)

    def _pick_black_checkpoint(self):
        path, _ = QFileDialog.getOpenFileName(self, "Чекпоинт для Чёрных", "checkpoints", "PyTorch (*.pt)")
        if path:
            try:
                self.engine_black.load(path)
                self.txt_sp_log.append(f"Чёрные используют: {Path(path).name}")
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    def _run_exam_dialog(self):
        if not self.engine_main.is_loaded():
            QMessageBox.warning(self, "Нет модели", "Сначала загрузите файл .pt (например checkpoints/best.pt).")
            return
        solved, total, raw_legal = run_tactics_suite(
            self.engine_main.model, self.engine_main.device, self.engine_main.use_amp
        )
        m = self.engine_main.meta
        QMessageBox.information(
            self,
            "Экзамен ChessFormer",
            f"Чекпоинт: {Path(self.engine_main.checkpoint_path).name}\n"
            f"Устройство: {self.engine_main.device.type.upper()} | Параметров: {m.get('params_m', 0):.2f}M | Кругов: {m.get('n_loops', 1)}\n\n"
            f"Решено тактических задач: {solved} из {total}\n"
            f"Легальных ходов БЕЗ маски правил: {raw_legal:.0f}%\n"
            f"Top-1 на тесте: {m.get('top1', 0):.2f}%\n"
            f"Ориентир Эло: ~{m.get('est_elo_raw', 0)} (с MCTS: ~{m.get('est_elo_mcts', 0)})",
        )

    def _on_theme_change(self, name):
        self.board_widget.theme_name = name
        self.board_widget.update()

    def _flip_board(self):
        self.board_widget.flipped = not self.board_widget.flipped
        self.eval_bar.set_flipped(self.board_widget.flipped)
        self.board_widget.update()
        sp_on = bool(self.sp_worker and self.sp_worker.isRunning())
        self._sync_player_plates(self.board_widget.board, selfplay_active=sp_on)

    def _toggle_sound(self):
        self.sound.enabled = not self.sound.enabled
        self.btn_sound.setText("Звук: ВКЛ" if self.sound.enabled else "Звук: ВЫКЛ")

    def _retire_worker(self, attr_name: str):
        w = getattr(self, attr_name, None)
        if w is not None:
            setattr(self, attr_name, None)
            w.stop_flag = True
            if w.isRunning():
                self._retired_workers.append(w)
                w.finished.connect(lambda wk=w: self._cleanup_worker(wk))

    def _cancel_game_workers(self):
        self._retire_worker("bot_worker")
        self._retire_worker("eval_worker")
        self._retire_worker("hint_worker")

    def _cleanup_worker(self, w):
        if w in self._retired_workers:
            self._retired_workers.remove(w)
        w.deleteLater()

    def _stop_background_modes(self):
        if self.sp_worker and self.sp_worker.isRunning():
            self.sp_worker.stop_flag = True
            self.sp_worker.wait(1500)
            self.btn_sp_start.setText("Запустить ИИ vs ИИ")
            self.btn_sp_start.setObjectName("PrimaryBtn")
            self.btn_sp_start.style().unpolish(self.btn_sp_start)
            self.btn_sp_start.style().polish(self.btn_sp_start)

    # -------------------------------------------------------------------------
    # КОПИРОВАНИЕ PGN И ТАБЛИЦА ХОДОВ СО ЗНАЧКАМИ
    # -------------------------------------------------------------------------
    def copy_match_pgn(self):
        if not self.game_board.move_stack:
            self.btn_copy_pgn.setText("Нет ходов")
            QTimer.singleShot(1200, lambda: self.btn_copy_pgn.setText("Копировать PGN"))
            return

        game = chess.pgn.Game.from_board(self.game_board)
        game.headers["Event"] = "ChessStudio AI"
        game.headers["Site"] = "Local"
        game.headers["Date"] = date.today().strftime("%Y.%m.%d")
        game.headers["White"] = "Player" if self.player_color == chess.WHITE else "ChessFormer AI"
        game.headers["Black"] = "ChessFormer AI" if self.player_color == chess.WHITE else "Player"
        game.headers["Result"] = self.game_board.result(claim_draw=True) if self.game_board.is_game_over(claim_draw=True) else "*"

        QApplication.clipboard().setText(str(game))
        self.btn_copy_pgn.setText("Скопировано ✓")
        QTimer.singleShot(1600, lambda: self.btn_copy_pgn.setText("Копировать PGN"))

    def _make_move_table_item(self, rec: dict) -> QTableWidgetItem:
        badge = rec.get("badge")
        txt = rec["ru"]
        if badge:
            sym = "📖" if badge["code"] == "BOOK" else badge["code"]
            txt = f"{txt}  {sym}"
        item = QTableWidgetItem(txt)
        if badge and badge["code"] in ("BOOK", "!!", "!", "?!", "?", "??"):
            item.setForeground(QColor(badge["color"]))
        return item

    def _rebuild_move_table(self):
        n = len(self.move_records)
        rows = math.ceil(n / 2)
        self.tbl_moves.setRowCount(rows)
        for r in range(rows):
            num_item = QTableWidgetItem(f"{r + 1}.")
            num_item.setForeground(QColor("#807c75"))
            num_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tbl_moves.setItem(r, 0, num_item)

            w_idx = r * 2
            self.tbl_moves.setItem(r, 1, self._make_move_table_item(self.move_records[w_idx]))

            b_idx = r * 2 + 1
            if b_idx < n:
                self.tbl_moves.setItem(r, 2, self._make_move_table_item(self.move_records[b_idx]))
            else:
                self.tbl_moves.setItem(r, 2, QTableWidgetItem(""))

        self._highlight_table_ply(self.view_ply)

    def _highlight_table_ply(self, ply: int):
        self.tbl_moves.clearSelection()
        if ply <= 0 or ply > len(self.move_records):
            return
        row = (ply - 1) // 2
        col = 1 if (ply % 2 == 1) else 2
        item = self.tbl_moves.item(row, col)
        if item:
            self.tbl_moves.setCurrentCell(row, col)
            self.tbl_moves.scrollToItem(item)

    def _on_move_table_clicked(self, row: int, col: int):
        ply = (row * 2 + 2) if col == 2 else (row * 2 + 1)
        if 1 <= ply <= len(self.move_records):
            self._jump_to_ply(ply)

    def _jump_to_ply(self, ply: int, animate_move=None):
        total = len(self.move_records)
        ply = max(0, min(total, ply))
        self.view_ply = ply
        self._highlight_table_ply(ply)

        is_live = (ply == total)
        self.review_banner.setVisible(not is_live)
        if not is_live:
            self.lbl_review_info.setText(f"Просмотр истории: полуход {ply} из {total}")

        if ply == 0:
            b = chess.Board()
            last_m = None
            ev = 0.0
            badge = None
        else:
            rec = self.move_records[ply - 1]
            b = chess.Board(rec["fen"])
            last_m = rec["move"]
            ev = rec["eval_white"]
            badge = rec.get("badge")

        arrows = self.live_arrows if is_live else []
        hanging = []
        if is_live and self.chk_radar.isChecked() and self.tabs.currentIndex() == 0:
            hanging = get_hanging_squares(self.game_board, self.player_color)

        self.board_widget.set_state(
            b, last_move=last_m, arrows=arrows, hanging=hanging, animate_move=animate_move, badge=badge
        )
        self.eval_bar.set_eval(ev)
        self._sync_player_plates(b)

        waiting_eval = bool(self.eval_worker and self.eval_worker.isRunning())
        can_play = (
            is_live
            and not waiting_eval
            and not self.blunder_paused
            and not self.game_board.is_game_over(claim_draw=True)
            and self.game_board.turn == self.player_color
        )
        self.board_widget.interactive = can_play

    def nav_first(self):
        self._jump_to_ply(0)

    def nav_prev(self):
        self._jump_to_ply(self.view_ply - 1)

    def nav_next(self):
        nxt = self.view_ply + 1
        anim = self.move_records[nxt - 1]["move"] if 1 <= nxt <= len(self.move_records) else None
        self._jump_to_ply(nxt, animate_move=anim)

    def nav_last(self):
        self._jump_to_ply(len(self.move_records))

    def keyPressEvent(self, event):
        if self.tabs.currentIndex() == 0 and self.move_records:
            k = event.key()
            if k == Qt.Key.Key_Left:
                self.nav_prev()
                return
            elif k == Qt.Key.Key_Right:
                self.nav_next()
                return
            elif k == Qt.Key.Key_Home:
                self.nav_first()
                return
            elif k == Qt.Key.Key_End:
                self.nav_last()
                return
        super().keyPressEvent(event)

    # -------------------------------------------------------------------------
    # ЛОГИКА ВКЛАДКИ 1: ИГРА ПРОТИВ БОТА + ЧЕСТНЫЙ АНАЛИЗ ХОДОВ
    # -------------------------------------------------------------------------
    def _current_bot_settings(self):
        table = [
            (0, 0.85),   # Учебный
            (0, 0.15),   # Обычный
            (60, 0.12),  # Средний
            (180, 0.08), # Сильный
            (400, 0.05), # Босс
        ]
        sims, temp = table[self.cmb_strength.currentIndex()]
        return sims, temp, self.spn_loops.value()

    def reset_board_clean(self):
        self._cancel_game_workers()
        self._stop_background_modes()
        self.game_gen += 1
        self.game_board = chess.Board()
        self.move_records = []
        self.view_ply = 0
        self.live_arrows = []
        self.blunder_paused = False
        self.btn_continue_after_blunder.setVisible(False)
        self.review_banner.setVisible(False)

        self.player_color = chess.WHITE if self.cmb_side.currentIndex() == 0 else chess.BLACK
        self.board_widget.flipped = (self.player_color == chess.BLACK)
        self.eval_bar.set_flipped(self.board_widget.flipped)

        self._rebuild_move_table()
        self.eval_bar.set_eval(0.0)
        self.board_widget.set_state(self.game_board, last_move=None, arrows=[], hanging=[], badge=None)
        self.board_widget.interactive = (self.player_color == chess.WHITE)
        self._sync_player_plates(self.game_board)

        self.lbl_coach_title.setText("ДОСКА ОБНУЛЕНА")
        self.lbl_coach_text.setText(
            "Готово к новой игре. Делайте ход белыми или нажмите «Новая партия»."
            if self.player_color == chess.WHITE
            else "Вы выбрали Чёрных — нажмите «Новая партия», чтобы бот сделал первый ход."
        )
        self.lbl_coach_pv.setText("")

    def start_new_human_game(self):
        self.reset_board_clean()
        self.lbl_coach_title.setText("ПАРТИЯ НАЧАЛАСЬ")
        self.lbl_coach_text.setText("Ходите мышкой. Дебютные ходы и тактические зевки оцениваются автоматически.")
        if self.player_color == chess.BLACK:
            self._trigger_bot_move()

    def _refresh_current_view(self):
        if self.tabs.currentIndex() == 0:
            self._jump_to_ply(self.view_ply)

    def on_human_move(self, move: chess.Move):
        if self.tabs.currentIndex() != 0 or self.blunder_paused:
            return
        if self.view_ply != len(self.move_records):
            return
        if self.game_board.turn != self.player_color or self.game_board.is_game_over():
            return

        self._retire_worker("hint_worker")
        was_drag = self.board_widget.consume_drag_flag()
        anim_mv = None if was_drag else move

        board_before = self.game_board.copy(stack=False)
        is_cap = self.game_board.is_capture(move)
        ru_txt = move_to_ru(self.game_board, move)
        self.game_board.push(move)
        self.sound.play("check" if self.game_board.is_check() else ("capture" if is_cap else "move"))

        self.move_records.append({
            "move": move,
            "ru": ru_txt,
            "fen": self.game_board.fen(),
            "eval_white": self.eval_bar.white_score,
            "badge": None,
        })
        self.view_ply = len(self.move_records)
        self.live_arrows = []
        self._rebuild_move_table()
        self.board_widget.interactive = False
        self._jump_to_ply(self.view_ply, animate_move=anim_mv)

        self._retire_worker("eval_worker")
        self.eval_worker = MoveEvalWorker(self.game_gen, self.engine_main, board_before, move, self.spn_loops.value())
        self.eval_worker.eval_ready.connect(self._on_human_eval_ready)
        self.eval_worker.start()

    def _on_human_eval_ready(self, gen: int, move: chess.Move, info: dict):
        if gen != self.game_gen or self.tabs.currentIndex() != 0 or not self.move_records:
            return

        rec = self.move_records[-1]
        rec["eval_white"] = info["eval_white"]
        rec["badge"] = info["badge"]
        self._rebuild_move_table()

        badge = info["badge"]
        if self._check_game_over():
            self._jump_to_ply(self.view_ply)
            return

        best_before = info["best_before"]
        punish = info["punish"]
        mat_loss = info.get("mat_loss_cp", 0)

        # Пауза тренера срабатывает на реальных зевках (??)
        if self.chk_coach.isChecked() and badge["code"] == "??":
            arrows = []
            if best_before and best_before != move:
                arrows.append((best_before.from_square, best_before.to_square, QColor("#81b64c"), 205))
            if punish:
                arrows.append((punish.from_square, punish.to_square, QColor("#ef4444"), 220))
            self.live_arrows = arrows
            self.blunder_paused = True
            self.btn_continue_after_blunder.setVisible(True)
            self._jump_to_ply(self.view_ply)

            self.lbl_coach_title.setText(f"ВАШ ХОД {rec['ru']}: ?? {badge['label'].upper()}")
            punish_txt = f" Соперник наказывает ходом {move_to_ru(self.game_board, punish)} (красная стрелка)." if punish else ""
            mat_txt = f"Потеря материала: ~{mat_loss / 100.0:.1f} п. | " if mat_loss >= 150 else ""
            self.lbl_coach_text.setText(
                f"Опасный зевок.{punish_txt} Зелёной стрелкой показана более сильная идея — нажмите «Вернуть ход» или продолжите."
            )
            self.lbl_coach_pv.setText(f"{mat_txt}Падение оценки: -{info['drop']:.2f}")
            return

        self._jump_to_ply(self.view_ply)
        sym = "📖" if badge["code"] == "BOOK" else badge["code"]
        self.lbl_coach_title.setText(f"ВАШ ХОД {rec['ru']}: {sym} {badge['label']}  ·  БОТ ДУМАЕТ...")
        if info.get("opening"):
            self.lbl_coach_text.setText(f"Теоретический ход дебюта «{info['opening']}».")
        self._trigger_bot_move(keep_title=True)

    def _continue_after_blunder(self):
        self.blunder_paused = False
        self.btn_continue_after_blunder.setVisible(False)
        self.live_arrows = []
        self._trigger_bot_move()

    def _trigger_bot_move(self, keep_title: bool = False):
        self._retire_worker("bot_worker")
        if not self.engine_main.is_loaded():
            self.lbl_coach_text.setText("Модель не загружена — нажмите «Загрузить .pt» сверху.")
            return
        self.board_widget.interactive = False
        if not keep_title:
            self.lbl_coach_title.setText("БОТ ДУМАЕТ...")
        sims, temp, loops = self._current_bot_settings()
        self.bot_worker = BotMoveWorker(
            self.game_gen, self.engine_main, self.game_board,
            sims, temp, loops, max_time=6.0, use_book=self.chk_book.isChecked()
        )
        self.bot_worker.finished_move.connect(self._on_bot_move_ready)
        self.bot_worker.start()

    def _on_bot_move_ready(self, gen: int, move: chess.Move, res: dict, thought: dict, analysis: dict):
        if gen != self.game_gen or self.tabs.currentIndex() != 0:
            return
        is_cap = self.game_board.is_capture(move)
        ru_txt = move_to_ru(self.game_board, move)
        self.game_board.push(move)
        self.sound.play("check" if self.game_board.is_check() else ("capture" if is_cap else "move"))

        badge = analysis["badge"]
        eval_white = analysis["eval_white"]
        self.move_records.append({
            "move": move,
            "ru": ru_txt,
            "fen": self.game_board.fen(),
            "eval_white": eval_white,
            "badge": badge,
        })
        self.view_ply = len(self.move_records)

        arrows = []
        if self.chk_ai_arrows.isChecked():
            for i, (cm, _, _, _) in enumerate(res.get("candidates", [])[:3]):
                col = QColor("#81b64c") if cm == move else QColor("#38bdf8")
                arrows.append((cm.from_square, cm.to_square, col, 185 if i == 0 else 95))
        self.live_arrows = arrows

        w_p, d_p, l_p = thought["wdl"]
        sym = "📖" if badge["code"] == "BOOK" else badge["code"]
        self.lbl_coach_title.setText(f"БОТ: {thought['move_ru']} [{sym} {badge['label']}] ({thought['ms']} мс)")
        reason_txt = thought["reason"]
        if analysis.get("opening"):
            reason_txt = f"Теория: «{analysis['opening']}». " + reason_txt
        self.lbl_coach_text.setText(reason_txt)
        pv_info = f"План: {thought['pv']}  |  " if thought["pv"] else ""
        self.lbl_coach_pv.setText(f"{pv_info}Шансы бота: Поб {w_p}% · Нич {d_p}% · Пор {l_p}%")

        self._rebuild_move_table()
        self._check_game_over()
        self._jump_to_ply(self.view_ply, animate_move=move)

    def request_hint(self):
        if self.tabs.currentIndex() != 0 or not self.engine_main.is_loaded() or self.game_board.is_game_over():
            return
        self.nav_last()
        self._retire_worker("hint_worker")
        self.lbl_coach_title.setText("ТРЕНЕР ИЩЕТ ПОДСКАЗКУ...")
        self.hint_worker = HintWorker(self.game_gen, self.engine_main, self.game_board, self.spn_loops.value())
        self.hint_worker.hint_ready.connect(self._on_hint_ready)
        self.hint_worker.start()

    def _on_hint_ready(self, gen: int, res: dict, thought: dict):
        if gen != self.game_gen or self.tabs.currentIndex() != 0:
            return
        mv = res["move"]
        self.live_arrows = [(mv.from_square, mv.to_square, QColor("#81b64c"), 220)]
        self._jump_to_ply(len(self.move_records))
        self.lbl_coach_title.setText(f"ПОДСКАЗКА ТРЕНЕРА: {thought['move_ru']}")
        self.lbl_coach_text.setText(thought["reason"])
        self.lbl_coach_pv.setText(f"План: {thought['pv']}" if thought["pv"] else "")

    def undo_move(self):
        if self.tabs.currentIndex() != 0 or not self.game_board.move_stack:
            return
        self._cancel_game_workers()
        self.game_gen += 1
        self.blunder_paused = False
        self.btn_continue_after_blunder.setVisible(False)
        self.live_arrows = []

        self.game_board.pop()
        if self.move_records:
            self.move_records.pop()
        if self.game_board.turn != self.player_color and self.game_board.move_stack:
            self.game_board.pop()
            if self.move_records:
                self.move_records.pop()

        self.view_ply = len(self.move_records)
        self._rebuild_move_table()
        self._jump_to_ply(self.view_ply)
        self.lbl_coach_title.setText("ХОД ВОЗВРАЩЁН")
        self.lbl_coach_text.setText("Попробуйте найти более сильное продолжение.")
        self.lbl_coach_pv.setText("")

    def _check_game_over(self) -> bool:
        if not self.game_board.is_game_over(claim_draw=True):
            return False
        if self.game_board.is_checkmate():
            winner = "Чёрные" if self.game_board.turn == chess.WHITE else "Белые"
            msg = f"МАТ! Победили {winner}."
        else:
            msg = "Партия завершилась вничью."
        self.lbl_coach_title.setText("ПАРТИЯ ЗАВЕРШЕНА")
        self.lbl_coach_text.setText(msg)
        return True

    # -------------------------------------------------------------------------
    # ЛОГИКА ВКЛАДКИ 2: САМОИГРА ИИ vs ИИ + RL
    # -------------------------------------------------------------------------
    def _set_selfplay_mode(self, fast: bool):
        self.btn_sp_slow.setObjectName("" if fast else "PrimaryBtn")
        self.btn_sp_fast.setObjectName("PrimaryBtn" if fast else "")
        for b in (self.btn_sp_slow, self.btn_sp_fast):
            b.style().unpolish(b)
            b.style().polish(b)
        if self.sp_worker:
            self.sp_worker.fast_mode = fast

    def _on_sp_params_changed(self):
        delay = self.sld_delay.value() / 10.0
        temp = self.sld_temp.value() / 100.0
        self.lbl_delay.setText(f"{delay:.1f}с")
        self.lbl_temp.setText(f"{temp:.2f}")
        if self.sp_worker:
            self.sp_worker.delay_sec = delay
            self.sp_worker.sims = self.spn_sp_sims.value()
            self.sp_worker.temp = temp
            self.sp_worker.enable_rl = self.chk_rl.isChecked()
            self.sp_worker.loops = self.spn_loops.value()

    def toggle_selfplay(self):
        if self.sp_worker and self.sp_worker.isRunning():
            self._stop_background_modes()
            self._jump_to_ply(self.view_ply)
            return

        if not self.engine_main.is_loaded():
            QMessageBox.warning(self, "Нет модели", "Сначала загрузите обученный файл .pt.")
            return

        self._cancel_game_workers()
        self.game_gen += 1
        self.board_widget.interactive = False
        self.board_widget.flipped = False
        self.eval_bar.set_flipped(False)
        self._sync_player_plates(chess.Board(), selfplay_active=True)

        self.sp_worker = SelfPlayWorker(self.engine_main, self.engine_black, self.learner)
        self.sp_worker.fast_mode = (self.btn_sp_fast.objectName() == "PrimaryBtn")
        self._on_sp_params_changed()
        self.sp_worker.move_event.connect(self._on_sp_move)
        self.sp_worker.stats_event.connect(self._on_sp_stats)
        self.sp_worker.log_event.connect(self.txt_sp_log.append)
        self.sp_worker.start()

        self.btn_sp_start.setText("Остановить самоигру")
        self.btn_sp_start.setObjectName("DangerBtn")
        self.btn_sp_start.style().unpolish(self.btn_sp_start)
        self.btn_sp_start.style().polish(self.btn_sp_start)

    def _on_sp_move(self, fen: str, move_uci: str, is_white: bool, thought: dict, eval_white: float, arrows: list, badge):
        b = chess.Board(fen)
        mv = chess.Move.from_uci(move_uci)
        anim = mv if thought else None
        self.board_widget.set_state(b, last_move=mv, arrows=arrows, hanging=[], animate_move=anim, badge=badge)
        self.eval_bar.set_eval(eval_white)
        self._sync_player_plates(b, selfplay_active=True)

        if thought:
            self.sound.play("check" if b.is_check() else "move")
            w_p, d_p, l_p = thought["wdl"]
            sym = ("📖" if badge["code"] == "BOOK" else badge["code"]) if badge else ""
            b_tag = f" [{sym}]" if sym else ""
            head = f"{'БЕЛЫЕ' if is_white else 'ЧЁРНЫЕ'}: {thought['move_ru']}{b_tag} ({thought['confidence']}%) · Поб {w_p}% / Нич {d_p}% / Пор {l_p}%"
            body = thought["reason"] + (f"\nПлан: {thought['pv']}" if thought["pv"] else "")
            if is_white:
                self.lbl_tw_head.setText(head)
                self.lbl_tw_body.setText(body)
            else:
                self.lbl_tb_head.setText(head)
                self.lbl_tb_body.setText(body)

    def _on_sp_stats(self, st: dict):
        rl_txt = f" | RL:{st['rl_steps']} ({st['rl_loss']:.2f})" if st["rl_steps"] else ""
        self.lbl_sp_stats.setText(f"Матчей: {st['games']} | Б:{st['w']} · Н:{st['d']} · Ч:{st['b']}{rl_txt}")

    def _save_rl_weights(self):
        if not self.engine_main.is_loaded():
            return
        Path("checkpoints").mkdir(exist_ok=True)
        out_path = "checkpoints/selfplay_rl.pt"
        self.learner.save_checkpoint(out_path)
        QMessageBox.information(self, "Сохранено", f"Обновлённые веса самоигры сохранены в:\n{out_path}")

    # -------------------------------------------------------------------------
    # ЛОГИКА ВКЛАДКИ 3: ОБУЧЕНИЕ НА ДАТАСЕТЕ
    # -------------------------------------------------------------------------
    def _pick_data_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Выберите папку датасета (с meta.json)")
        if d:
            self.lbl_data_dir.setText(d)

    def toggle_dataset_train(self):
        if self.train_worker and self.train_worker.isRunning():
            self.train_worker.stop_flag = True
            self.btn_train_toggle.setText("Остановка...")
            return

        self._cancel_game_workers()
        self._stop_background_modes()
        resume = self.engine_main.checkpoint_path if self.chk_resume.isChecked() else ""
        lr = 3e-4 if resume else 6e-4

        self.train_worker = DatasetTrainWorker(
            data_dir=self.lbl_data_dir.text(),
            out_dir="checkpoints",
            preset=self.cmb_preset.currentText(),
            resume_path=resume,
            epochs=self.spn_epochs.value(),
            batch_size=self.spn_batch.value(),
            lr=lr,
        )
        self.train_worker.progress_sig.connect(self._on_train_progress)
        self.train_worker.metrics_sig.connect(self._on_train_metrics)
        self.train_worker.log_sig.connect(self.txt_train_log.append)
        self.train_worker.done_sig.connect(self._on_train_done)
        self.train_worker.start()

        self.btn_train_toggle.setText("Остановить обучение")
        self.btn_train_toggle.setObjectName("DangerBtn")
        self.btn_train_toggle.style().unpolish(self.btn_train_toggle)
        self.btn_train_toggle.style().polish(self.btn_train_toggle)

    def _on_train_progress(self, pct: int, txt: str):
        self.pbar_train.setValue(pct)
        self.pbar_train.setFormat(f"{pct}% — {txt}")

    def _on_train_metrics(self, m: dict):
        self.lbl_train_metrics.setText(
            f"Train Top-1: {m['train_t1']:.1f}% | Test Top-1: {m['test_t1']:.1f}% | "
            f"Тактика: {m['tactics']} | ~Эло: {m['raw_elo']} (MCTS ~{m['mcts_elo']})"
        )
        self.chart.append_live_point(
            label=f"E{m.get('epoch', '?')}.{m.get('step', '?')}",
            elo_raw=m.get("raw_elo", 0),
            elo_mcts=m.get("mcts_elo", 0),
            train_loss=m.get("train_p", 0),
            test_loss=m.get("test_p", 0),
            top1=m.get("test_t1", 0),
            top3=m.get("test_t3", 0),
        )

    def _on_train_done(self, best_path: str):
        self.btn_train_toggle.setText("Запустить обучение")
        self.btn_train_toggle.setObjectName("PrimaryBtn")
        self.btn_train_toggle.style().unpolish(self.btn_train_toggle)
        self.btn_train_toggle.style().polish(self.btn_train_toggle)
        if best_path and Path(best_path).exists():
            self._load_main_ckpt(best_path)
            self._refresh_ckpt_list()
            self.txt_train_log.append("Обучение завершено. Новый best.pt автоматически загружен!")

    # -------------------------------------------------------------------------
    # ЛАБОРАТОРИЯ ИИ: ДАТАСЕТ, ЧЕКПОИНТЫ, АРЕНА, FEN
    # -------------------------------------------------------------------------
    def _load_fen_dialog(self):
        fen, ok = QInputDialog.getText(self, "Загрузить позицию FEN", "Вставьте строку FEN:", text=self.game_board.fen())
        if not ok or not fen.strip():
            return
        try:
            b = chess.Board(fen.strip())
        except Exception as e:
            QMessageBox.warning(self, "Неверный FEN", f"Ошибка разбора FEN:\n{e}")
            return
        self._cancel_game_workers()
        self._stop_background_modes()
        self.game_gen += 1
        self.game_board = b
        self.move_records = []
        self.view_ply = 0
        self.live_arrows = []
        self._rebuild_move_table()
        self._jump_to_ply(0)
        self.toast.show_message("Позиция FEN загружена")

    def _copy_current_fen(self):
        QApplication.clipboard().setText(self.game_board.fen())
        self.toast.show_message("FEN скопирован в буфер обмена")

    def _pick_pgn_source(self):
        d = QFileDialog.getExistingDirectory(self, "Выберите папку с .pgn / .pgn.zst")
        if d:
            self.lbl_pgn_src.setText(d)

    def _pick_ds_out_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Выберите папку для сохранения датасета")
        if d:
            self.lbl_ds_out.setText(d)

    def toggle_dataset_build(self):
        if self.build_worker and self.build_worker.isRunning():
            self.build_worker.stop_flag = True
            self.btn_ds_build.setText("Остановка...")
            return

        self.build_worker = DatasetBuildWorker(
            input_path=self.lbl_pgn_src.text(),
            out_dir=self.lbl_ds_out.text(),
            min_elo=self.spn_min_elo.value(),
            max_positions=self.spn_max_pos.value(),
            skip_plies=self.spn_skip_plies.value(),
        )
        self.build_worker.progress_sig.connect(self._on_ds_progress)
        self.build_worker.done_sig.connect(self._on_ds_done)
        self.build_worker.start()

        self.btn_ds_build.setText("Остановить сборку")
        self.btn_ds_build.setObjectName("DangerBtn")
        self.btn_ds_build.style().unpolish(self.btn_ds_build)
        self.btn_ds_build.style().polish(self.btn_ds_build)

    def _on_ds_progress(self, pct: int, msg: str):
        self.pbar_ds.setValue(pct)
        self.lbl_ds_status.setText(msg)

    def _on_ds_done(self, ok: bool, info: str):
        self.btn_ds_build.setText("Собрать датасет из PGN")
        self.btn_ds_build.setObjectName("PrimaryBtn")
        self.btn_ds_build.style().unpolish(self.btn_ds_build)
        self.btn_ds_build.style().polish(self.btn_ds_build)
        if ok:
            self.lbl_data_dir.setText(info)
            self._save_current_config()
            self.toast.show_message(f"Датасет готов: {info}")
        else:
            QMessageBox.warning(self, "Ошибка сборки датасета", info)

    def _refresh_ckpt_list(self):
        if not hasattr(self, "lst_ckpts"):
            return
        self.lst_ckpts.clear()
        ckpt_dir = Path("checkpoints")
        if not ckpt_dir.exists():
            return
        for fp in sorted(ckpt_dir.glob("*.pt"), key=lambda p: p.stat().st_mtime, reverse=True):
            mb = fp.stat().st_size / (1024 * 1024)
            tag = " ★ АКТИВНЫЙ" if Path(self.engine_main.checkpoint_path).resolve() == fp.resolve() else ""
            item = QListWidgetItem(f"{fp.name}  ({mb:.1f} МБ){tag}")
            item.setData(Qt.ItemDataRole.UserRole, str(fp))
            self.lst_ckpts.addItem(item)

    def _selected_ckpt_path(self) -> str:
        item = self.lst_ckpts.currentItem()
        if not item:
            return ""
        return item.data(Qt.ItemDataRole.UserRole) or ""

    def _load_selected_ckpt(self):
        p = self._selected_ckpt_path()
        if not p:
            QMessageBox.information(self, "Чекпоинт", "Выберите файл .pt из списка.")
            return
        self._load_main_ckpt(p)
        self._refresh_ckpt_list()

    def _rollback_best_ckpt(self):
        prev = Path("checkpoints/best_prev.pt")
        best = Path("checkpoints/best.pt")
        if not prev.exists():
            QMessageBox.information(self, "Откат", "Резервная копия checkpoints/best_prev.pt не найдена.")
            return
        import shutil
        shutil.copy2(str(prev), str(best))
        self._load_main_ckpt(str(best))
        self._refresh_ckpt_list()
        self.toast.show_message("Откат best.pt выполнен")

    def _arena_vs_selected_ckpt(self):
        opp = self._selected_ckpt_path()
        if not opp or not self.engine_main.is_loaded():
            QMessageBox.information(self, "Арена", "Загрузите основной чекпоинт и выберите соперника в списке.")
            return
        self._start_arena_match(self.engine_main.checkpoint_path, opp)

    def _run_quick_arena_from_selfplay(self):
        if not self.engine_main.is_loaded() or not self.engine_black.is_loaded():
            QMessageBox.information(self, "Арена", "Нужны загруженные модели Белых и Чёрных.")
            return
        self.sidebar.set_active(2)
        self._start_arena_match(self.engine_main.checkpoint_path, self.engine_black.checkpoint_path)

    def _start_arena_match(self, ckpt_a: str, ckpt_b: str):
        if self.arena_worker and self.arena_worker.isRunning():
            self.arena_worker.stop_flag = True
            return
        self.lbl_arena_status.setText(f"Арена запущена: {Path(ckpt_a).name} vs {Path(ckpt_b).name}...")
        self.arena_worker = ArenaWorker(ckpt_a, ckpt_b, games=8, mcts_sims=40)
        self.arena_worker.progress_sig.connect(
            lambda g, tot, wa, d, wb: self.lbl_arena_status.setText(
                f"Партия {g}/{tot} | Счёт: +{wa} ={d} -{wb}"
            )
        )
        self.arena_worker.done_sig.connect(self._on_arena_done)
        self.arena_worker.start()

    def _on_arena_done(self, res: dict):
        if "error" in res:
            self.lbl_arena_status.setText(f"Ошибка Арены: {res['error']}")
            return
        sign = "+" if res["elo_diff"] >= 0 else ""
        self.lbl_arena_status.setText(
            f"Итог Арены ({res['games_played']} игр): "
            f"+{res['wins_a']} ={res['draws']} -{res['wins_b']} | "
            f"Разница Эло: {sign}{res['elo_diff']}"
        )
        self.toast.show_message(f"Арена завершена: {sign}{res['elo_diff']} Эло")

    def closeEvent(self, event):
        self._save_current_config()
        self._cancel_game_workers()
        for w in list(self._retired_workers):
            w.stop_flag = True
            w.wait(2000)
        self._stop_background_modes()
        if self.train_worker and self.train_worker.isRunning():
            self.train_worker.stop_flag = True
            self.train_worker.wait(2000)
        if self.build_worker and self.build_worker.isRunning():
            self.build_worker.stop_flag = True
            self.build_worker.wait(2000)
        if self.arena_worker and self.arena_worker.isRunning():
            self.arena_worker.stop_flag = True
            self.arena_worker.wait(2000)
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(APP_QSS)
    win = ChessStudioWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()