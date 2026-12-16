import math
import random
import threading
import time
from pathlib import Path

import chess
import numpy as np
import torch
import torch.nn.functional as F

from chess_utils import (
    IDX_TO_UCI,
    NUM_MOVES,
    encode_board,
    encode_move,
    legal_move_mask,
    mirror_move,
)
from model import ChessFormer

# Предвычисленные объекты ходов (убирает парсинг строк UCI внутри MCTS)
IDX_TO_MOVE_WHITE = [chess.Move.from_uci(u) for u in IDX_TO_UCI]
IDX_TO_MOVE_BLACK = [mirror_move(m) for m in IDX_TO_MOVE_WHITE]

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}

PIECE_RU_NOM = {
    chess.PAWN: "пешка",
    chess.KNIGHT: "конь",
    chess.BISHOP: "слон",
    chess.ROOK: "ладья",
    chess.QUEEN: "ферзь",
    chess.KING: "король",
}

PIECE_RU_ACC = {
    chess.PAWN: "пешку",
    chess.KNIGHT: "коня",
    chess.BISHOP: "слона",
    chess.ROOK: "ладью",
    chess.QUEEN: "ферзя",
    chess.KING: "короля",
}

PIECE_SHORT = {
    chess.PAWN: "",
    chess.KNIGHT: "К",
    chess.BISHOP: "С",
    chess.ROOK: "Л",
    chess.QUEEN: "Ф",
    chess.KING: "Кр",
}

CENTER_SQUARES = {chess.E4, chess.D4, chess.E5, chess.D5, chess.C4, chess.C5, chess.F4, chess.F5}


def move_to_ru(board: chess.Board, move: chess.Move) -> str:
    if board.is_kingside_castling(move):
        return "0-0"
    if board.is_queenside_castling(move):
        return "0-0-0"
    piece = board.piece_at(move.from_square)
    prefix = PIECE_SHORT.get(piece.piece_type, "") if piece else ""
    sep = "x" if board.is_capture(move) else "-"
    s = f"{prefix}{chess.square_name(move.from_square)}{sep}{chess.square_name(move.to_square)}"
    if move.promotion:
        s += f"={PIECE_SHORT.get(move.promotion, 'Ф')}"
    return s


def get_hanging_squares(board: chess.Board, color: chess.Color):
    opp = not color
    hanging = []
    for sq, piece in board.piece_map().items():
        if piece.color != color or piece.piece_type == chess.KING:
            continue
        attackers = board.attackers(opp, sq)
        if not attackers:
            continue
        defenders = board.attackers(color, sq)
        my_val = PIECE_VALUES[piece.piece_type]
        min_atk_val = min(PIECE_VALUES[board.piece_at(a).piece_type] for a in attackers)
        if len(defenders) == 0 or min_atk_val < my_val:
            hanging.append(sq)
    return hanging


def find_mate_in_1(board: chess.Board):
    """Мгновенный поиск мата в 1 ход (проверяет только шахи)."""
    for m in board.legal_moves:
        if board.gives_check(m):
            board.push(m)
            is_mate = board.is_checkmate()
            board.pop()
            if is_mate:
                return m
    return None


def allows_mate_in_1(board: chess.Board, move: chess.Move) -> bool:
    """Проверяет, позволяет ли наш ход сопернику поставить мат в 1 ход."""
    board.push(move)
    mate = find_mate_in_1(board) is not None
    board.pop()
    return mate


def find_mate_in_2(board: chess.Board, max_checks: int = 12):
    """Быстрый поиск форсированного мата в 2 хода через шахи."""
    checked = 0
    for m in board.legal_moves:
        if not board.gives_check(m):
            continue
        checked += 1
        if checked > max_checks:
            break
        board.push(m)
        if board.is_checkmate():
            board.pop()
            return m
        if board.is_game_over():
            board.pop()
            continue
        replies = list(board.legal_moves)
        if replies and len(replies) <= 12:
            all_mate = True
            for r in replies:
                board.push(r)
                has_m1 = find_mate_in_1(board) is not None
                board.pop()
                if not has_m1:
                    all_mate = False
                    break
            if all_mate:
                board.pop()
                return m
        board.pop()
    return None


def estimate_blunder_loss(board: chess.Board, move: chess.Move) -> float:
    """
    Оценивает немедленную потерю материала (в пешках) после хода `move`.
    Возвращает >= 100.0, если ход зевает мат в 1 ход.
    """
    cap_val = 0.0
    if board.is_capture(move):
        if board.is_en_passant(move):
            cap_val = 1.0
        else:
            cp = board.piece_at(move.to_square)
            if cp:
                cap_val = float(PIECE_VALUES.get(cp.piece_type, 0))

    board.push(move)
    if board.is_checkmate():
        board.pop()
        return -100.0

    if find_mate_in_1(board) is not None:
        board.pop()
        return 100.0

    opp = board.turn
    us = not opp
    max_threat = 0.0

    if board.is_check():
        # При шахе соперник может побить только легальным взятием, снимающим шах
        for r in board.legal_moves:
            if board.is_capture(r):
                target = board.piece_at(r.to_square)
                if target and target.color == us:
                    t_val = float(PIECE_VALUES.get(target.piece_type, 0))
                    atk_p = board.piece_at(r.from_square)
                    atk_val = float(PIECE_VALUES.get(atk_p.piece_type, 0)) if atk_p else 0.0
                    # Если клетка защищена, соперник теряет свою фигуру (кроме короля)
                    if board.attackers(us, r.to_square):
                        loss = t_val - atk_val
                    else:
                        loss = t_val
                    if loss > max_threat:
                        max_threat = loss
    else:
        for sq, piece in board.piece_map().items():
            if piece.color != us or piece.piece_type == chess.KING:
                continue
            attackers = board.attackers(opp, sq)
            if not attackers:
                continue
            my_val = float(PIECE_VALUES.get(piece.piece_type, 0))
            defenders = board.attackers(us, sq)
            if not defenders:
                if my_val > max_threat:
                    max_threat = my_val
            else:
                min_atk = min(float(PIECE_VALUES.get(board.piece_at(a).piece_type, 9)) for a in attackers)
                if min_atk < my_val:
                    diff = my_val - min_atk
                    if diff > max_threat:
                        max_threat = diff

    board.pop()
    net_loss = max_threat - cap_val
    return max(0.0, net_loss)


# Компактная дебютная книга (ключ: 'fen_board side', значение: список хороших UCI-ходов)
OPENING_BOOK = {
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w": ["e2e4", "d2d4", "c2c4", "g1f3"],
    "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b": ["c7c5", "e7e5", "e7e6", "c7c6"],
    "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR b": ["d7d5", "g8f6", "e7e6"],
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w": ["g1f3", "b1c3", "f1c4"],
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b": ["b8c6", "g8f6"],
    "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w": ["f1b5", "f1c4", "d2d4"],
    "r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R b": ["a7a6", "g8f6", "f8c5"],
    "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b": ["f8c5", "g8f6"],
    "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w": ["g1f3", "b1c3", "c2c3"],
    "rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b": ["d7d6", "b8c6", "e7e6"],
    "rnbqkbnr/ppp1pppp/8/3p4/3P4/8/PPP1PPPP/RNBQKBNR w": ["c2c4", "g1f3", "c1f4"],
    "rnbqkbnr/ppp1pppp/8/3p4/2PP4/8/PP2PPPP/RNBQKBNR b": ["e7e6", "c7c6", "d5c4"],
    "rnbqkb1r/pppppppp/5n2/8/3P4/8/PPP1PPPP/RNBQKBNR w": ["c2c4", "g1f3", "c1f4"],
    "rnbqkb1r/pppppppp/5n2/8/2PP4/8/PP2PPPP/RNBQKBNR b": ["e7e6", "g7g6", "c7c5"],
    "rnbqkbnr/pppp1ppp/4p3/8/4P3/8/PPPP1PPP/RNBQKBNR w": ["d2d4", "d2d3"],
    "rnbqkbnr/pp1ppppp/2p5/8/4P3/8/PPPP1PPP/RNBQKBNR w": ["d2d4", "b1c3"],
}


class MCTSNode:
    __slots__ = ("prior", "visits", "value_sum", "children", "expanded")

    def __init__(self, prior: float = 0.0):
        self.prior = prior
        self.visits = 0
        self.value_sum = 0.0
        self.children = {}
        self.expanded = False

    def q_value(self) -> float:
        return (self.value_sum / self.visits) if self.visits > 0 else 0.0


class CUDAGraphRunner:
    """Ленивый FP32 CUDAGraph-инференс с бакетами по размеру батча.

    На CPU, при batch > 32 или ошибке захвата/повтора тихо откатывается на eager FP32.
    Вызовы должны сериализоваться снаружи (ChessEngine делает это под self.lock).
    """

    BUCKETS = (1, 4, 8, 16, 32)
    WARMUP_STEPS = 3

    def __init__(self, model, device):
        self.model = model
        self.device = torch.device(device)
        self._graphs = {}
        self._failed = set()
        self._capture_lock = threading.Lock()

    def clear(self):
        with self._capture_lock:
            self._graphs.clear()
            self._failed.clear()

    @staticmethod
    def bucket_for(batch_size: int):
        for bucket in CUDAGraphRunner.BUCKETS:
            if batch_size <= bucket:
                return bucket
        return None

    @torch.inference_mode()
    def _eager(self, xb, loops):
        return self.model(xb, loops=loops)

    def _capture(self, bucket: int, loops: int):
        static_input = torch.zeros((bucket, 65), dtype=torch.uint8, device=self.device)
        stream = torch.cuda.Stream(device=self.device)
        stream.wait_stream(torch.cuda.current_stream(self.device))

        with torch.inference_mode():
            with torch.cuda.stream(stream):
                for _ in range(self.WARMUP_STEPS):
                    self.model(static_input, loops=loops)
            torch.cuda.current_stream(self.device).wait_stream(stream)
            torch.cuda.synchronize(self.device)

            graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(graph, stream=stream):
                policy, wdl = self.model(static_input, loops=loops)
            torch.cuda.synchronize(self.device)

        return graph, static_input, policy, wdl

    def _get_graph(self, bucket: int, loops: int):
        key = (bucket, loops)
        entry = self._graphs.get(key)
        if entry is not None:
            return entry
        with self._capture_lock:
            entry = self._graphs.get(key)
            if entry is None:
                entry = self._capture(bucket, loops)
                self._graphs[key] = entry
        return entry

    def run(self, xb, loops: int = None):
        """Возвращает копии (policy_logits, wdl_logits), не перезаписываемые следующим replay."""
        if loops is None:
            loops = self.model.n_loops

        batch_size = int(xb.shape[0])
        bucket = self.bucket_for(batch_size) if self.device.type == "cuda" else None
        if bucket is None:
            return self._eager(xb, loops)

        key = (bucket, loops)
        if key in self._failed:
            return self._eager(xb, loops)

        try:
            graph, static_input, policy, wdl = self._get_graph(bucket, loops)
            if xb.device != self.device:
                xb = xb.to(self.device, non_blocking=True)
            static_input[:batch_size].copy_(xb)
            graph.replay()
            return policy[:batch_size].clone(), wdl[:batch_size].clone()
        except Exception:
            self._failed.add(key)
            self._graphs.pop(key, None)
            try:
                torch.cuda.synchronize(self.device)
            except Exception:
                pass
            return self._eager(xb, loops)


class ChessEngine:
    def __init__(self, checkpoint_path: str = None, device: str = None):
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.use_amp = self.device.type == "cuda"
        self.lock = threading.Lock()
        self.model = None
        self.meta = {}
        self.checkpoint_path = ""
        self._cache = {}
        self._cache_limit = 16000
        self._graph_runner = None
        if checkpoint_path and Path(checkpoint_path).exists():
            self.load(checkpoint_path)

    def clear_cache(self):
        # Кэш оценок позиций не влияет на веса/графы: CUDA-графы сбрасываются
        # только при load() или изменении весов, а не при очистке кэша.
        self._cache.clear()

    def load(self, path: str):
        with self.lock:
            ckpt = torch.load(path, map_location=self.device, weights_only=False)
            raw_cfg = ckpt.get("config", {})
            cfg = {k: v for k, v in raw_cfg.items() if k != "arch_version"}
            model = ChessFormer(**cfg).to(self.device)
            model.load_state_dict(ckpt["model"])
            model.eval()
            self.model = model
            self._graph_runner = CUDAGraphRunner(model, self.device)
            self.checkpoint_path = str(path)
            self.clear_cache()
            self.meta = {
                "epoch": ckpt.get("epoch", 0),
                "step": ckpt.get("step", 0),
                "preset": ckpt.get("preset", "custom"),
                "top1": ckpt.get("top1", 0.0),
                "top3": ckpt.get("top3", 0.0),
                "est_elo_raw": ckpt.get("est_elo_raw", 0),
                "est_elo_mcts": ckpt.get("est_elo_mcts", 0),
                "n_loops": model.n_loops,
                "params_m": model.count_params() / 1e6,
            }
            return self.meta

    def is_loaded(self) -> bool:
        return self.model is not None

    @torch.inference_mode()
    def evaluate_boards_batch(self, boards: list, loops: int = None):
        """Оценивает сразу пачку досок за один вызов GPU + использует кэш позиций."""
        if not boards:
            return []

        if self.model is None:
            out = []
            for b in boards:
                moves = list(b.legal_moves)
                p = 1.0 / max(1, len(moves))
                out.append(([(m, p) for m in moves], (0.33, 0.34, 0.33), 0.0))
            return out

        if loops is None:
            loops = self.model.n_loops

        results_raw = [None] * len(boards)
        miss_indices = []
        miss_encs = []
        miss_keys = []
        miss_boards = []

        for i, b in enumerate(boards):
            enc = encode_board(b)
            key = (enc.tobytes(), loops)
            cached = self._cache.get(key)
            if cached is not None:
                results_raw[i] = cached
            else:
                miss_indices.append(i)
                miss_encs.append(enc)
                miss_keys.append(key)
                miss_boards.append(b)

        if miss_indices:
            batch_np = np.stack(miss_encs, axis=0)
            with self.lock:
                self.model.eval()
                xb = torch.from_numpy(batch_np).to(self.device, non_blocking=True)
                if self._graph_runner is None:
                    self._graph_runner = CUDAGraphRunner(self.model, self.device)
                p_logits_t, wdl_logits_t = self._graph_runner.run(xb, loops)
                p_logits_all = p_logits_t.float().cpu().numpy()
                wdl_all = wdl_logits_t.float().cpu()

            if len(self._cache) > self._cache_limit:
                self._cache.clear()

            for k, orig_i in enumerate(miss_indices):
                b = miss_boards[k]
                wdl_raw = wdl_all[k]
                if wdl_raw.ndim == 0:
                    val = float(wdl_raw.item())
                    win_p = max(0.0, min(1.0, (val + 1.0) * 0.5))
                    wdl = (1.0 - win_p, 0.0, win_p)
                else:
                    probs_wdl = F.softmax(wdl_raw, dim=-1).numpy()
                    wdl = (float(probs_wdl[0]), float(probs_wdl[1]), float(probs_wdl[2]))
                    val = wdl[2] - wdl[0]

                mask = legal_move_mask(b)
                legal_idx = np.flatnonzero(mask)
                if len(legal_idx) == 0:
                    entry = (np.empty(0, dtype=np.int32), np.empty(0, dtype=np.float32), wdl, val)
                else:
                    sub_logits = p_logits_all[k, legal_idx]
                    sub_logits = sub_logits - np.max(sub_logits)
                    exp_p = np.exp(sub_logits)
                    s = float(exp_p.sum())
                    probs = (exp_p / s) if s > 0 else np.full(len(legal_idx), 1.0 / len(legal_idx), dtype=np.float32)
                    order = np.argsort(-probs)
                    entry = (legal_idx[order], probs[order].astype(np.float32), wdl, val)

                self._cache[miss_keys[k]] = entry
                results_raw[orig_i] = entry

        final_out = []
        for b, (legal_idx, probs, wdl, val) in zip(boards, results_raw):
            tbl = IDX_TO_MOVE_WHITE if b.turn == chess.WHITE else IDX_TO_MOVE_BLACK
            pairs = [(tbl[int(idx)], float(pr)) for idx, pr in zip(legal_idx, probs)]
            final_out.append((pairs, wdl, val))
        return final_out

    def evaluate_board(self, board: chess.Board, loops: int = None):
        return self.evaluate_boards_batch([board], loops=loops)[0]

    def choose_move(
        self,
        board: chess.Board,
        mcts_sims: int = 100,
        temperature: float = 0.15,
        loops: int = None,
        add_noise: bool = False,
        c_puct: float = 1.6,
        contempt: float = 0.0,
        batch_size: int = 8,
        max_time: float = 6.0,
        stop_check=None,
        use_book: bool = True,
        tactical_guard: bool = True,
    ):
        t0 = time.time()
        legal = list(board.legal_moves)
        if not legal:
            return None

        if len(legal) == 1:
            _, wdl, val = self.evaluate_board(board, loops=loops)
            m = legal[0]
            return {
                "move": m,
                "candidates": [(m, 1.0, val, 1)],
                "policy_dist": {encode_move(board, m): 1.0},
                "wdl": wdl,
                "value": val,
                "pv": [m],
                "ms": int((time.time() - t0) * 1000),
            }

        # Дебютная книга для сильных и разнообразных дебютов
        if use_book and not add_noise and mcts_sims >= 30 and board.fullmove_number <= 8:
            book_key = " ".join(board.fen().split(" ")[:2])
            book_ucis = OPENING_BOOK.get(book_key)
            if book_ucis:
                book_moves = [chess.Move.from_uci(u) for u in book_ucis if chess.Move.from_uci(u) in legal]
                if book_moves:
                    chosen = random.choice(book_moves) if temperature > 0.02 else book_moves[0]
                    _, wdl, val = self.evaluate_board(board, loops=loops)
                    return {
                        "move": chosen,
                        "candidates": [(m, 1.0 / len(book_moves), val, 1) for m in book_moves[:5]],
                        "policy_dist": {encode_move(board, chosen): 1.0},
                        "wdl": wdl,
                        "value": val,
                        "pv": [chosen],
                        "ms": int((time.time() - t0) * 1000),
                        "book": True,
                    }

        # Мгновенный тактический поиск мата в 1 и 2 хода
        if tactical_guard:
            m1 = find_mate_in_1(board)
            if m1 is not None:
                return {
                    "move": m1,
                    "candidates": [(m1, 1.0, 1.0, 1)],
                    "policy_dist": {encode_move(board, m1): 1.0},
                    "wdl": (0.0, 0.0, 1.0),
                    "value": 1.0,
                    "pv": [m1],
                    "ms": int((time.time() - t0) * 1000),
                }
            if mcts_sims >= 40:
                m2 = find_mate_in_2(board)
                if m2 is not None:
                    return {
                        "move": m2,
                        "candidates": [(m2, 1.0, 0.99, 1)],
                        "policy_dist": {encode_move(board, m2): 1.0},
                        "wdl": (0.0, 0.01, 0.99),
                        "value": 0.99,
                        "pv": [m2],
                        "ms": int((time.time() - t0) * 1000),
                    }

        blunder_map = {}
        if tactical_guard:
            blunder_map = {m: estimate_blunder_loss(board, m) for m in legal}

        # Режим 0-ply (мгновенная интуиция нейросети)
        if mcts_sims <= 0 or self.model is None:
            pairs, wdl, val = self.evaluate_board(board, loops=loops)
            moves = [m for m, _ in pairs]
            probs = np.array([p for _, p in pairs], dtype=np.float64)

            if tactical_guard and temperature <= 0.25:
                safe_moves = [m for m in moves if blunder_map.get(m, 0.0) < 100.0]
                if safe_moves:
                    non_blunder = [m for m in safe_moves if blunder_map.get(m, 0.0) < 2.5]
                    pool = non_blunder if non_blunder else safe_moves
                    chosen = pool[0]
                else:
                    chosen = moves[0]
            elif temperature <= 0.05:
                chosen = moves[0]
            else:
                logits = np.log(np.clip(probs, 1e-9, 1.0)) / temperature
                logits -= logits.max()
                sp = np.exp(logits)
                sp /= sp.sum()
                chosen = moves[int(np.random.choice(len(moves), p=sp))]

            policy_dist = {}
            for m, p in pairs[:12]:
                idx = encode_move(board, m)
                if idx is not None:
                    policy_dist[idx] = float(p)
            total_pd = sum(policy_dist.values()) or 1.0
            policy_dist = {k: v / total_pd for k, v in policy_dist.items()}

            return {
                "move": chosen,
                "candidates": [(m, p, val, 0) for m, p in pairs[:5]],
                "policy_dist": policy_dist,
                "wdl": wdl,
                "value": val,
                "pv": [chosen],
                "ms": int((time.time() - t0) * 1000),
            }

        # Батчевый MCTS (PUCT + Virtual Loss + защита от тактических зевков)
        root = MCTSNode(prior=1.0)
        root_pairs, root_wdl, root_val = self.evaluate_board(board, loops=loops)
        root.expanded = True

        has_non_mate_blunder = any(blunder_map.get(m, 0.0) < 100.0 for m, _ in root_pairs)
        adj_pairs = []
        for m, p in root_pairs:
            bl = blunder_map.get(m, 0.0) if tactical_guard else 0.0
            if bl >= 100.0 and has_non_mate_blunder:
                adj_p = p * 1e-4
            elif bl >= 2.5 and not add_noise:
                adj_p = p * 0.20
            else:
                adj_p = p
            adj_pairs.append((m, adj_p))
        s_adj = sum(p for _, p in adj_pairs) or 1.0
        adj_pairs = [(m, p / s_adj) for m, p in adj_pairs]

        if add_noise and len(adj_pairs) > 1:
            noise = np.random.dirichlet([0.35] * len(adj_pairs))
            for (m, p), n_val in zip(adj_pairs, noise):
                root.children[m] = MCTSNode(prior=0.75 * p + 0.25 * float(n_val))
        else:
            for m, p in adj_pairs:
                root.children[m] = MCTSNode(prior=p)

        root.visits = 1
        root.value_sum = root_val

        done = 0
        eff_batch = max(1, min(batch_size, mcts_sims))

        while done < mcts_sims:
            if stop_check is not None and stop_check():
                return None
            if max_time and max_time > 0 and done > 0 and (time.time() - t0) >= max_time:
                break

            cur_batch = min(eff_batch, mcts_sims - done)
            pending_paths = []
            unique_leaves = {}  # id(node) -> (node, sim_board)
            terminal_vals = {}  # path_idx -> leaf_val

            # 1. Выбираем сразу пачку листьев с виртуальным проигрышем (Virtual Loss)
            for p_idx in range(cur_batch):
                node = root
                sim_board = board.copy(stack=False)
                path = [node]

                while node.expanded and node.children:
                    sqrt_n = math.sqrt(node.visits)
                    best_score = -1e9
                    best_move = None
                    best_child = None
                    for mv, ch in node.children.items():
                        q = -ch.q_value() if ch.visits > 0 else -0.05
                        u = c_puct * ch.prior * sqrt_n / (1.0 + ch.visits)
                        sc = q + u
                        if sc > best_score:
                            best_score = sc
                            best_move = mv
                            best_child = ch
                    sim_board.push(best_move)
                    node = best_child
                    path.append(node)

                # Накладываем Virtual Loss, чтобы другие ветки пачки искали альтернативы
                for n in path[1:]:
                    n.visits += 1
                    n.value_sum += 1.0

                if sim_board.is_game_over(claim_draw=True):
                    if sim_board.is_checkmate():
                        terminal_vals[p_idx] = -1.0
                    else:
                        terminal_vals[p_idx] = -contempt if sim_board.turn == board.turn else contempt
                else:
                    nid = id(node)
                    if nid not in unique_leaves:
                        unique_leaves[nid] = (node, sim_board)

                pending_paths.append((p_idx, path, node))

            # 2. Один общий прогон GPU для всех уникальных листьев пачки
            leaf_eval_map = {}
            if unique_leaves:
                leaf_items = list(unique_leaves.items())
                leaf_boards = [sb for _, (_, sb) in leaf_items]
                evals = self.evaluate_boards_batch(leaf_boards, loops=loops)
                for (nid, (lnode, _)), (pairs, _, leaf_val) in zip(leaf_items, evals):
                    if not lnode.expanded:
                        lnode.expanded = True
                        for mv, pr in pairs:
                            lnode.children[mv] = MCTSNode(prior=pr)
                    leaf_eval_map[nid] = leaf_val

            # 3. Снимаем Virtual Loss и пробрасываем реальные оценки вверх по дереву
            for p_idx, path, leaf_node in pending_paths:
                for n in path[1:]:
                    n.visits -= 1
                    n.value_sum -= 1.0

                v = terminal_vals[p_idx] if p_idx in terminal_vals else leaf_eval_map[id(leaf_node)]
                for n in reversed(path):
                    n.visits += 1
                    n.value_sum += v
                    v = -v

            done += cur_batch

        if stop_check is not None and stop_check():
            return None

        items = list(root.children.items())
        items.sort(key=lambda kv: (kv[1].visits, -kv[1].q_value(), kv[1].prior), reverse=True)
        total_v = sum(ch.visits for _, ch in items) or 1

        visits_arr = np.array([ch.visits for _, ch in items], dtype=np.float64)
        if temperature <= 0.05:
            chosen = items[0][0]
        else:
            scaled = np.power(np.maximum(visits_arr, 1e-6), 1.0 / temperature)
            scaled /= scaled.sum()
            chosen = items[int(np.random.choice(len(items), p=scaled))][0]

        # Финальная страховка от зевка мата в 1 ход или бесплатной фигуры при низкой температуре
        if tactical_guard and temperature <= 0.25 and blunder_map.get(chosen, 0.0) >= 2.5:
            safe_cands = [
                (mv, ch) for mv, ch in items
                if blunder_map.get(mv, 0.0) < 2.0 and ch.visits > 0
            ]
            if not safe_cands:
                safe_cands = [
                    (mv, ch) for mv, ch in items
                    if blunder_map.get(mv, 0.0) < 100.0
                ]
            if safe_cands:
                best_safe, safe_ch = max(
                    safe_cands,
                    key=lambda kv: (-kv[1].q_value() if kv[1].visits > 0 else root_val, kv[1].visits),
                )
                chosen_q = -root.children[chosen].q_value() if root.children[chosen].visits > 0 else root_val
                safe_q = -safe_ch.q_value() if safe_ch.visits > 0 else root_val
                if blunder_map.get(chosen, 0.0) >= 100.0 or safe_q >= chosen_q - 0.35:
                    chosen = best_safe

        policy_dist = {}
        for mv, ch in items:
            if ch.visits > 0:
                idx = encode_move(board, mv)
                if idx is not None:
                    policy_dist[idx] = ch.visits / total_v

        candidates = [
            (mv, ch.visits / total_v, -ch.q_value() if ch.visits > 0 else root_val, ch.visits)
            for mv, ch in items[:5]
        ]

        pv = []
        cur = root
        for _ in range(4):
            if not cur.children:
                break
            if len(pv) == 0:
                nxt_mv = chosen
            else:
                nxt_mv = max(cur.children.items(), key=lambda kv: kv[1].visits)[0]
                if cur.children[nxt_mv].visits == 0:
                    break
            pv.append(nxt_mv)
            cur = cur.children[nxt_mv]

        best_val = -root.children[chosen].q_value() if root.children[chosen].visits > 0 else root_val
        return {
            "move": chosen,
            "candidates": candidates,
            "policy_dist": policy_dist,
            "wdl": root_wdl,
            "value": best_val,
            "pv": pv,
            "ms": int((time.time() - t0) * 1000),
            "sims_done": done,
        }


def explain_move(board_before: chess.Board, result: dict, is_player: bool = False) -> dict:
    move = result["move"]
    piece = board_before.piece_at(move.from_square)
    mover_color = board_before.turn
    opp_color = not mover_color

    board_after = board_before.copy(stack=False)
    board_after.push(move)

    reasons = []

    if board_after.is_checkmate():
        reasons.append("Ставит МАТ королю соперника — партия решена.")
    elif board_after.is_check():
        reasons.append("Объявляет шах, заставляя соперника срочно защищать короля.")

    if board_before.is_capture(move):
        if board_before.is_en_passant(move):
            cap_type = chess.PAWN
        else:
            cap_piece = board_before.piece_at(move.to_square)
            cap_type = cap_piece.piece_type if cap_piece else chess.PAWN
        my_val = PIECE_VALUES.get(piece.piece_type, 1) if piece else 1
        cap_val = PIECE_VALUES.get(cap_type, 1)
        defended = bool(board_after.attackers(opp_color, move.to_square))

        if not defended:
            reasons.append(f"Забирает незащищённую фигуру ({PIECE_RU_ACC[cap_type]}).")
        elif cap_val > my_val:
            reasons.append(f"Выгодное взятие: выигрывает {PIECE_RU_ACC[cap_type]} за меньшую цену.")
        elif cap_val == my_val:
            reasons.append(f"Идёт на равный размен ({PIECE_RU_ACC[cap_type]}), упрощая позицию.")
        else:
            reasons.append(f"Острая жертва ради прорыва и инициативы (бьёт {PIECE_RU_ACC[cap_type]}).")

    if board_before.is_castling(move):
        reasons.append("Уводит короля в безопасную рокировку и подключает ладью в игру.")
    if move.promotion:
        reasons.append(f"Превращает пешку в новую фигуру ({PIECE_RU_ACC[move.promotion]}).")

    if piece and piece.piece_type != chess.KING:
        was_attacked = bool(board_before.attackers(opp_color, move.from_square))
        now_attacked = bool(board_after.attackers(opp_color, move.to_square))
        if was_attacked and not now_attacked and not board_before.is_capture(move):
            reasons.append(f"Уводит {PIECE_RU_ACC[piece.piece_type]} из-под вражеского удара.")

    if piece and not board_after.is_checkmate():
        attacked_targets = []
        for sq in board_after.attacks(move.to_square):
            tp = board_after.piece_at(sq)
            if tp and tp.color == opp_color and tp.piece_type != chess.PAWN:
                attacked_targets.append((PIECE_VALUES[tp.piece_type], tp.piece_type, sq))
        valuable = [t for t in attacked_targets if t[0] >= 3 or t[1] == chess.KING]
        if len(valuable) >= 2:
            reasons.append("Создаёт двойной удар (вилку) сразу на несколько ценных целей.")
        elif len(valuable) == 1 and not board_before.is_capture(move):
            t_type = valuable[0][1]
            if t_type != chess.KING:
                reasons.append(f"Создаёт давление и угрозу на вражеского {PIECE_RU_ACC[t_type]}.")

    if not reasons and piece:
        back_rank = 0 if mover_color == chess.WHITE else 7
        if board_before.fullmove_number <= 12 and piece.piece_type in (chess.KNIGHT, chess.BISHOP):
            if chess.square_rank(move.from_square) == back_rank:
                reasons.append(f"Развивает {PIECE_RU_ACC[piece.piece_type]} с начальной линии в активную борьбу.")
        if move.to_square in CENTER_SQUARES:
            reasons.append("Борется за контроль над ключевыми центральными полями.")
        elif piece.piece_type == chess.PAWN:
            r = chess.square_rank(move.to_square)
            if (mover_color == chess.WHITE and r >= 5) or (mover_color == chess.BLACK and r <= 2):
                reasons.append("Толкает опасную пешку ближе к полю превращения.")

    if not reasons:
        reasons.append("Улучшает расположение фигур и готовит стратегический манёвр.")

    cands = result.get("candidates", [])
    alts = []
    for m_alt, prob_alt, _, _ in cands:
        if m_alt != move and prob_alt >= 0.06:
            alts.append(f"{move_to_ru(board_before, m_alt)} ({int(prob_alt * 100)}%)")
        if len(alts) >= 2:
            break

    pv_str = ""
    pv = result.get("pv", [])
    if len(pv) >= 2:
        tmp = board_before.copy(stack=False)
        pv_parts = []
        for pm in pv:
            if pm in tmp.legal_moves:
                pv_parts.append(move_to_ru(tmp, pm))
                tmp.push(pm)
        if len(pv_parts) >= 2:
            pv_str = " → ".join(pv_parts)

    top_prob = 0.0
    for m_c, p_c, _, _ in cands:
        if m_c == move:
            top_prob = p_c
            break

    wdl = result.get("wdl", (0.33, 0.34, 0.33))
    summary = " ".join(reasons[:2])
    if alts:
        summary += f" Альтернативы: {', '.join(alts)}."

    return {
        "move_ru": move_to_ru(board_before, move),
        "reason": summary,
        "pv": pv_str,
        "confidence": int(round(top_prob * 100)),
        "wdl": (int(round(wdl[2] * 100)), int(round(wdl[1] * 100)), int(round(wdl[0] * 100))),
        "ms": result.get("ms", 0),
    }


class SelfPlayLearner:
    def __init__(self, engine: ChessEngine, lr: float = 5e-5, max_buffer: int = 8000):
        self.engine = engine
        self.lr = lr
        self.max_buffer = max_buffer
        self.buffer = []
        self.optimizer = None
        self.scaler = None
        self.updates = 0
        self.last_loss = 0.0

    def _ensure_opt(self):
        if self.optimizer is None and self.engine.model is not None:
            self.optimizer = torch.optim.AdamW(
                self.engine.model.parameters(), lr=self.lr, weight_decay=0.01, betas=(0.9, 0.95)
            )
            try:
                self.scaler = torch.amp.GradScaler("cuda", enabled=self.engine.use_amp)
            except TypeError:
                self.scaler = torch.cuda.amp.GradScaler(enabled=self.engine.use_amp)

    def add_game(self, trajectory: list, outcome_white: int):
        for enc, p_dict, turn in trajectory:
            if not p_dict:
                continue
            outcome_side = outcome_white if turn == chess.WHITE else -outcome_white
            wdl_cls = int(outcome_side + 1)
            self.buffer.append((enc, p_dict, wdl_cls))
        if len(self.buffer) > self.max_buffer:
            self.buffer = self.buffer[-self.max_buffer :]

    def train_steps(self, batch_size: int = 64, steps: int = 4) -> float:
        if self.engine.model is None or len(self.buffer) < batch_size:
            return self.last_loss

        with self.engine.lock:
            self._ensure_opt()
            model = self.engine.model
            device = self.engine.device
            model.train()

            n_loops = model.n_loops
            raw_w = [0.35 ** (n_loops - 1 - i) for i in range(n_loops)]
            s_w = sum(raw_w)
            step_weights = [w / s_w for w in raw_w]

            total_loss_val = 0.0
            for _ in range(steps):
                sample = random.sample(self.buffer, batch_size)
                xb_np = np.stack([x[0] for x in sample], axis=0)
                yv_np = np.array([x[2] for x in sample], dtype=np.int64)
                tp_np = np.zeros((batch_size, NUM_MOVES), dtype=np.float32)
                for row, (_, p_dict, _) in enumerate(sample):
                    for m_idx, prob in p_dict.items():
                        tp_np[row, m_idx] = prob

                xb = torch.from_numpy(xb_np).to(device)
                yv = torch.from_numpy(yv_np).to(device)
                tp = torch.from_numpy(tp_np).to(device)

                self.optimizer.zero_grad(set_to_none=True)
                with torch.amp.autocast(device_type=device.type, enabled=self.engine.use_amp):
                    outputs = model(xb, return_all_steps=True)
                    loss = 0.0
                    for w_s, (p_logits, wdl_logits) in zip(step_weights, outputs):
                        lp = -(tp * F.log_softmax(p_logits, dim=-1)).sum(dim=-1).mean()
                        lv = F.cross_entropy(wdl_logits, yv)
                        loss = loss + w_s * (lp + 0.45 * lv)

                self.scaler.scale(loss).backward()
                self.scaler.unscale_(self.optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 0.5)
                self.scaler.step(self.optimizer)
                self.scaler.update()

                total_loss_val += float(loss.item())
                self.updates += 1

            model.eval()
            self.engine.clear_cache()
            self.last_loss = total_loss_val / max(1, steps)
            return self.last_loss

    def save_checkpoint(self, out_path: str):
        with self.engine.lock:
            if self.engine.model is None:
                return
            torch.save(
                {
                    "epoch": self.engine.meta.get("epoch", 0),
                    "step": self.engine.meta.get("step", 0) + self.updates,
                    "preset": self.engine.meta.get("preset", "loop_base"),
                    "config": self.engine.model.config,
                    "model": self.engine.model.state_dict(),
                    "top1": self.engine.meta.get("top1", 0.0),
                    "top3": self.engine.meta.get("top3", 0.0),
                    "est_elo_raw": self.engine.meta.get("est_elo_raw", 0),
                    "est_elo_mcts": self.engine.meta.get("est_elo_mcts", 0),
                    "rl_updates": self.updates,
                },
                out_path,
            )


def run_arena_match(
    engine_a: ChessEngine,
    engine_b: ChessEngine,
    games: int = 8,
    mcts_sims: int = 40,
    max_plies: int = 160,
    progress_cb=None,
    stop_check=None,
):
    """
    Проводит матч между двумя движками (со сменой цвета и разнообразными дебютами).
    Возвращает словарь: wins_a, draws, wins_b, score_a, elo_diff, games_played.
    """
    opening_lines = [
        [],
        ["e2e4", "e7e5"],
        ["d2d4", "d7d5"],
        ["e2e4", "c7c5"],
        ["d2d4", "g8f6"],
        ["c2c4", "e7e5"],
        ["e2e4", "e7e6"],
        ["g1f3", "d7d5"],
    ]
    wins_a = 0
    draws = 0
    wins_b = 0

    for g_idx in range(games):
        if stop_check is not None and stop_check():
            break
        board = chess.Board()
        line = opening_lines[(g_idx // 2) % len(opening_lines)]
        for uci in line:
            mv = chess.Move.from_uci(uci)
            if mv in board.legal_moves:
                board.push(mv)

        a_is_white = (g_idx % 2 == 0)
        while not board.is_game_over(claim_draw=True) and board.ply() < max_plies:
            if stop_check is not None and stop_check():
                break
            cur_eng = engine_a if ((board.turn == chess.WHITE) == a_is_white) else engine_b
            res = cur_eng.choose_move(
                board,
                mcts_sims=mcts_sims,
                temperature=0.08 if board.ply() < 12 else 0.02,
                use_book=False,
                tactical_guard=True,
                max_time=3.0,
                stop_check=stop_check,
            )
            if res is None or res.get("move") is None:
                break
            board.push(res["move"])

        if stop_check is not None and stop_check():
            break

        outcome = board.outcome(claim_draw=True)
        if outcome is None or outcome.winner is None:
            draws += 1
        elif (outcome.winner == chess.WHITE and a_is_white) or (outcome.winner == chess.BLACK and not a_is_white):
            wins_a += 1
        else:
            wins_b += 1

        if progress_cb is not None:
            progress_cb(g_idx + 1, games, wins_a, draws, wins_b)

    total = wins_a + draws + wins_b
    score = (wins_a + 0.5 * draws) / total if total > 0 else 0.5
    score_clamped = max(0.01, min(0.99, score))
    elo_diff = int(round(-400.0 * math.log10(1.0 / score_clamped - 1.0)))
    return {
        "wins_a": wins_a,
        "draws": draws,
        "wins_b": wins_b,
        "score_a": score,
        "elo_diff": elo_diff,
        "games_played": total,
    }