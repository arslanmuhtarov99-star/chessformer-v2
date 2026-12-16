import csv
import json
import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


CONFIG_PATH = Path("chess_studio_config.json")

DEFAULT_CONFIG = {
    "last_checkpoint": "checkpoints/best.pt",
    "board_theme": "Chess.com Зелёная",
    "sound_enabled": True,
    "player_color": "Белые",
    "strength_idx": 3,
    "loops": 3,
    "coach_enabled": True,
    "radar_enabled": True,
    "arrows_enabled": True,
    "use_book": True,
    "dataset_dir": "dataset_pro",
    "preset": "loop_base",
    "epochs": 3,
    "batch_size": 128,
    "sp_sims": 48,
    "sp_temp": 45,
    "sp_delay": 14,
}


def load_app_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
        except Exception:
            pass
    return cfg


def save_app_config(cfg: dict):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


class AnimatedEvalBar(QWidget):
    """Плавная 60fps шкала оценки позиции."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(32)
        self.target_score = 0.0
        self.display_score = 0.0
        self.mate_text = ""
        self.flipped = False
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def set_eval(self, white_score: float, mate_text: str = ""):
        self.target_score = max(-1.0, min(1.0, float(white_score)))
        self.mate_text = mate_text
        if abs(self.target_score - self.display_score) > 0.002:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self.display_score = self.target_score
            self.update()

    def set_flipped(self, flipped: bool):
        self.flipped = flipped
        self.update()

    def _tick(self):
        diff = self.target_score - self.display_score
        if abs(diff) <= 0.004:
            self.display_score = self.target_score
            self._timer.stop()
        else:
            self.display_score += diff * 0.18
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), 6, 6)
        p.setClipPath(clip)

        white_pct = 0.5 + 0.46 * self.display_score
        white_h = int(round(h * white_pct))

        p.fillRect(0, 0, w, h, QColor("#2c2a27"))
        w_grad = QLinearGradient(0, 0, w, 0)
        w_grad.setColorAt(0.0, QColor("#f4f2ec"))
        w_grad.setColorAt(1.0, QColor("#e2dfd7"))

        if not self.flipped:
            p.fillRect(0, h - white_h, w, white_h, w_grad)
        else:
            p.fillRect(0, 0, w, white_h, w_grad)

        p.setPen(QPen(QColor(129, 182, 76, 170), 1.5))
        p.drawLine(0, h // 2, w, h // 2)

        txt = self.mate_text if self.mate_text else f"{abs(self.display_score * 5.0):.1f}"
        p.setFont(QFont("Cascadia Code", 8, QFont.Weight.Bold))
        if self.display_score >= 0:
            p.setPen(QColor("#201e1b"))
            y = h - 12 if not self.flipped else 13
        else:
            p.setPen(QColor("#f4f2ec"))
            y = 13 if not self.flipped else h - 12
        p.drawText(QRectF(0, y - 8, w, 16), Qt.AlignmentFlag.AlignCenter, txt)


class MetricsChartWidget(QWidget):
    """Живой график метрик обучения (Эло / Loss / Top-1) из metrics.csv и онлайн-сигналов."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(185)
        self.mode = "elo"  # 'elo' | 'loss' | 'acc'
        self.rows = []
        self.reload_csv()

    def set_mode(self, mode: str):
        self.mode = mode
        self.update()

    def reload_csv(self, csv_path: str = "checkpoints/metrics.csv"):
        self.rows = []
        p = Path(csv_path)
        if not p.exists():
            self.update()
            return
        try:
            with open(p, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for r in reader:
                    self.rows.append({
                        "label": f"E{r.get('epoch', '?')}.{r.get('step', '?')}",
                        "elo_raw": float(r.get("est_elo_raw") or 0),
                        "elo_mcts": float(r.get("est_elo_mcts") or 0),
                        "train_loss": float(r.get("train_policy") or 0),
                        "test_loss": float(r.get("test_policy") or 0),
                        "top1": float(r.get("test_top1") or 0),
                        "top3": float(r.get("test_top3") or 0),
                    })
        except Exception:
            pass
        self.update()

    def append_live_point(self, label: str, elo_raw: float = 0, elo_mcts: float = 0,
                          train_loss: float = 0, test_loss: float = 0, top1: float = 0, top3: float = 0):
        self.rows.append({
            "label": label,
            "elo_raw": float(elo_raw),
            "elo_mcts": float(elo_mcts),
            "train_loss": float(train_loss),
            "test_loss": float(test_loss),
            "top1": float(top1),
            "top3": float(top3),
        })
        if len(self.rows) > 80:
            self.rows = self.rows[-80:]
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        bg = QPainterPath()
        bg.addRoundedRect(QRectF(0, 0, w, h), 10, 10)
        p.fillPath(bg, QColor("#181714"))
        p.setPen(QPen(QColor("#34312d"), 1))
        p.drawPath(bg)

        if not self.rows:
            p.setPen(QColor("#8e8a80"))
            p.setFont(QFont("Segoe UI", 10))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "Нет данных метрик (запустите обучение или тест)")
            return

        pad_l, pad_r, pad_t, pad_b = 46, 16, 28, 24
        plot_w = max(40, w - pad_l - pad_r)
        plot_h = max(40, h - pad_t - pad_b)

        if self.mode == "elo":
            s1 = [r["elo_raw"] for r in self.rows]
            s2 = [r["elo_mcts"] for r in self.rows]
            n1, n2 = "Raw Эло", "MCTS Эло"
            c1, c2 = QColor("#60a5fa"), QColor("#81b64c")
        elif self.mode == "loss":
            s1 = [r["train_loss"] for r in self.rows]
            s2 = [r["test_loss"] for r in self.rows]
            n1, n2 = "Train Policy", "Test Policy"
            c1, c2 = QColor("#f59e0b"), QColor("#ef4444")
        else:
            s1 = [r["top1"] for r in self.rows]
            s2 = [r["top3"] for r in self.rows]
            n1, n2 = "Top-1 %", "Top-3 %"
            c1, c2 = QColor("#38bdf8"), QColor("#a78bfa")

        all_vals = [v for v in (s1 + s2) if v > 0] or [0.0, 1.0]
        v_min = min(all_vals)
        v_max = max(all_vals)
        if abs(v_max - v_min) < 1e-4:
            v_min -= 1.0
            v_max += 1.0
        span = v_max - v_min
        v_min -= span * 0.08
        v_max += span * 0.10

        # Сетка
        p.setFont(QFont("Cascadia Code", 8))
        for i in range(4):
            frac = i / 3.0
            y = pad_t + plot_h * (1.0 - frac)
            p.setPen(QPen(QColor("#282622"), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(pad_l, y), QPointF(w - pad_r, y))
            val = v_min + (v_max - v_min) * frac
            lbl = f"{int(round(val))}" if self.mode == "elo" else f"{val:.1f}"
            p.setPen(QColor("#8e8a80"))
            p.drawText(QRectF(4, y - 8, pad_l - 8, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, lbl)

        def draw_series(vals, col):
            pts = []
            n = len(vals)
            for idx, val in enumerate(vals):
                x = pad_l + (plot_w * idx / max(1, n - 1)) if n > 1 else pad_l + plot_w * 0.5
                norm = (val - v_min) / max(1e-6, (v_max - v_min))
                y = pad_t + plot_h * (1.0 - norm)
                pts.append(QPointF(x, y))
            if len(pts) >= 2:
                path = QPainterPath(pts[0])
                for pt in pts[1:]:
                    path.lineTo(pt)
                p.setPen(QPen(col, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(path)
            for pt in pts:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawEllipse(pt, 3.2, 3.2)

        draw_series(s1, c1)
        draw_series(s2, c2)

        # Легенда сверху
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        last1 = f"{int(round(s1[-1]))}" if self.mode == "elo" else f"{s1[-1]:.2f}"
        last2 = f"{int(round(s2[-1]))}" if self.mode == "elo" else f"{s2[-1]:.2f}"
        p.setPen(c1)
        p.drawText(QRectF(pad_l, 5, 160, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"● {n1}: {last1}")
        p.setPen(c2)
        p.drawText(QRectF(pad_l + 150, 5, 170, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"● {n2}: {last2}")


class ToastBanner(QFrame):
    """Всплывающее уведомление внутри окна."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("ToastBanner")
        self.setStyleSheet("""
            QFrame#ToastBanner {
                background-color: #2f332c;
                border: 1px solid #81b64c;
                border-radius: 10px;
                padding: 8px 14px;
            }
            QLabel { color: #f3f1eb; font-weight: 600; background: transparent; }
        """)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        self.lbl = QLabel("")
        lay.addWidget(self.lbl)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, duration_ms: int = 2800):
        self.lbl.setText(text)
        self.adjustSize()
        pw = self.parentWidget().width() if self.parentWidget() else 900
        self.move(max(16, pw - self.width() - 24), 18)
        self.raise_()
        self.show()
        self._timer.start(duration_ms)


class SidebarNav(QFrame):
    """Современная левая боковая панель навигации."""

    page_changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("SidebarNav")
        self.setFixedWidth(182)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 14, 10, 14)
        lay.setSpacing(6)

        brand = QLabel("♛ ChessStudio")
        brand.setStyleSheet("font-size: 16px; font-weight: 800; color: #f4f2ec; padding: 4px 6px;")
        sub = QLabel("ChessFormer AI Pro")
        sub.setStyleSheet("font-size: 11px; color: #81b64c; font-weight: 700; padding: 0 6px 10px 6px;")
        lay.addWidget(brand)
        lay.addWidget(sub)

        self.buttons = []
        items = [
            ("♟  Игра и Тренер", 0),
            ("⚔  Арена (ИИ vs ИИ)", 1),
            ("🧪  Лаборатория ИИ", 2),
            ("⚙  Настройки", 3),
        ]
        for label, idx in items:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setObjectName("NavItem")
            btn.clicked.connect(lambda checked, i=idx: self.set_active(i))
            lay.addWidget(btn)
            self.buttons.append(btn)

        lay.addStretch()

        self.status_card = QFrame()
        self.status_card.setObjectName("SidebarStatus")
        sc_lay = QVBoxLayout(self.status_card)
        sc_lay.setContentsMargins(9, 8, 9, 8)
        sc_lay.setSpacing(3)
        self.lbl_model_name = QLabel("Модель не загружена")
        self.lbl_model_name.setWordWrap(True)
        self.lbl_model_name.setStyleSheet("font-size: 11px; font-weight: 700; color: #eceae4;")
        self.lbl_model_elo = QLabel("Эло: —")
        self.lbl_model_elo.setStyleSheet("font-size: 11px; color: #93ca5c; font-weight: 700;")
        self.lbl_device = QLabel("Device: —")
        self.lbl_device.setStyleSheet("font-size: 10px; color: #a7a39a;")
        sc_lay.addWidget(self.lbl_model_name)
        sc_lay.addWidget(self.lbl_model_elo)
        sc_lay.addWidget(self.lbl_device)
        lay.addWidget(self.status_card)

        self.set_active(0)

    def set_active(self, idx: int):
        for i, b in enumerate(self.buttons):
            b.setChecked(i == idx)
        self.page_changed.emit(idx)

    def update_model_status(self, name: str, elo_str: str, device_str: str):
        self.lbl_model_name.setText(name)
        self.lbl_model_elo.setText(elo_str)
        self.lbl_device.setText(device_str)
