import math
import chess

from engine import PIECE_VALUES

CP_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 310,
    chess.BISHOP: 325,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}

# Базовые дебюты (сначала короткие общие ветки, потом глубокие варианты)
_BASE_OPENINGS = [
    ("e2e4", "Королевская пешка"),
    ("e2e4 e7e5", "Открытый дебют"),
    ("e2e4 e7e5 g1f3", "Дебют королевского коня"),
    ("e2e4 e7e5 g1f3 b8c6", "Открытый дебют"),
    ("e2e4 c7c5", "Сицилианская защита"),
    ("e2e4 e7e6", "Французская защита"),
    ("e2e4 c7c6", "Защита Каро-Канн"),
    ("e2e4 d7d5", "Скандинавская защита"),
    ("e2e4 d7d6", "Защита Пирца-Уфимцева"),
    ("e2e4 g8f6", "Защита Алехина"),
    ("e2e4 g7g6", "Современная защита"),
    ("d2d4", "Ферзевая пешка"),
    ("d2d4 d7d5", "Закрытый дебют"),
    ("d2d4 d7d5 c2c4", "Ферзевый гамбит"),
    ("d2d4 g8f6", "Индийская защита"),
    ("d2d4 g8f6 c2c4", "Индийская защита"),
    ("c2c4", "Английское начало"),
    ("g1f3", "Дебют Рети"),
    ("b2b3", "Дебют Ларсена"),
    ("f2f4", "Дебют Бёрда"),
]

_DEEP_OPENINGS = [
    # Открытые дебюты
    ("e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 c2c3 g8f6 d2d3 d7d6 e1g1", "Итальянская партия"),
    ("e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 d2d3 g8f6 b1c3", "Итальянская партия"),
    ("e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 d2d3 f8c5 e1g1", "Защита двух коней"),
    ("e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 f3g5 d7d5 e4d5", "Защита двух коней"),
    ("e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 f1a4 g8f6 e1g1 f8e7", "Испанская партия"),
    ("e2e4 e7e5 g1f3 b8c6 f1b5 g8f6 e1g1 f6e4", "Испанская (Берлин)"),
    ("e2e4 e7e5 g1f3 b8c6 d2d4 e5d4 f3d4 g8f6", "Шотландская партия"),
    ("e2e4 e7e5 g1f3 b8c6 d2d4 e5d4 f3d4 f8c5", "Шотландская партия"),
    ("e2e4 e7e5 g1f3 b8c6 b1c3 g8f6 f1b5 f8b4", "Дебют четырёх коней"),
    ("e2e4 e7e5 g1f3 b8c6 b1c3 g8f6 f1c4 f8c5", "Дебют четырёх коней"),
    ("e2e4 e7e5 g1f3 g8f6 f3e5 d7d6 e5f3 f6e4", "Русская партия"),
    ("e2e4 e7e5 g1f3 d7d6 d2d4 g8f6 b1c3", "Защита Филидора"),
    ("e2e4 e7e5 b1c3 g8f6 f1c4 f6e4", "Венская партия"),
    ("e2e4 e7e5 b1c3 b8c6 f1c4 g8f6", "Венская партия"),
    ("e2e4 e7e5 f2f4 e5f4 g1f3 g7g5", "Королевский гамбит"),
    ("e2e4 e7e5 f1c4 g8f6 d2d3 b8c6", "Дебют слона"),

    # Полуоткрытые дебюты
    ("e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6", "Сицилианская (Найдорф)"),
    ("e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 g7g6", "Сицилианская (Дракон)"),
    ("e2e4 c7c5 g1f3 b8c6 d2d4 c5d4 f3d4 g8f6 b1c3", "Сицилианская защита"),
    ("e2e4 c7c5 g1f3 e7e6 d2d4 c5d4 f3d4 b8c6", "Сицилианская защита"),
    ("e2e4 c7c5 b1c3 b8c6 g2g3 g7g6 f1g2", "Закрытая Сицилианская"),
    ("e2e4 c7c5 c2c3 d7d5 e4d5 d8d5 d2d4", "Сицилианская (Алапин)"),
    ("e2e4 e7e6 d2d4 d7d5 b1c3 g8f6 c1g5 f8e7", "Французская защита"),
    ("e2e4 e7e6 d2d4 d7d5 e4e5 c7c5 c2c3 b8c6", "Французская (Закрытая)"),
    ("e2e4 e7e6 d2d4 d7d5 e4d5 e6d5 g1f3 g8f6", "Французская (Разменная)"),
    ("e2e4 e7e6 d2d4 d7d5 b1d2 g8f6 e4e5", "Французская (Тарраш)"),
    ("e2e4 c7c6 d2d4 d7d5 b1c3 d5e4 c3e4 c8f5", "Защита Каро-Канн"),
    ("e2e4 c7c6 d2d4 d7d5 e4e5 c8f5 g1f3 e7e6", "Каро-Канн (Закрытый)"),
    ("e2e4 c7c6 d2d4 d7d5 e4d5 c6d5 f1d3 b8c6", "Каро-Канн (Разменный)"),
    ("e2e4 d7d5 e4d5 d8d5 b1c3 d5a5 d2d4", "Скандинавская защита"),
    ("e2e4 d7d5 e4d5 g8f6 d2d4 f6d5", "Скандинавская защита"),
    ("e2e4 d7d6 d2d4 g8f6 b1c3 g7g6 g1f3 f8g7", "Защита Пирца-Уфимцева"),
    ("e2e4 g8f6 e4e5 f6d5 d2d4 d7d6", "Защита Алехина"),
    ("e2e4 g7g6 d2d4 f8g7 b1c3 d7d6", "Современная защита"),

    # Закрытые и фланговые дебюты
    ("d2d4 d7d5 c2c4 e7e6 b1c3 g8f6 c1g5 f8e7 e2e3", "Ферзевый гамбит"),
    ("d2d4 d7d5 c2c4 c7c6 g1f3 g8f6 b1c3 d5c4", "Славянская защита"),
    ("d2d4 d7d5 c2c4 d5c4 g1f3 g8f6 e2e3", "Принятый ферзевый гамбит"),
    ("d2d4 d7d5 c1f4 g8f6 e2e3 c7c5 c2c3 b8c6", "Лондонская система"),
    ("d2d4 d7d5 g1f3 g8f6 c1f4 e7e6 e2e3 c7c5", "Лондонская система"),
    ("d2d4 g8f6 c1f4 d7d5 e2e3 c7c5 c2c3", "Лондонская система"),
    ("d2d4 g8f6 c2c4 g7g6 b1c3 f8g7 e2e4 d7d6 g1f3 e8g8", "Староиндийская защита"),
    ("d2d4 g8f6 c2c4 e7e6 b1c3 f8b4 e2e3 e8g8", "Защита Нимцовича"),
    ("d2d4 g8f6 c2c4 e7e6 g1f3 b7b6 g2g3 c8b7", "Новоиндийская защита"),
    ("d2d4 g8f6 c2c4 g7g6 b1c3 d7d5 c4d5 f6d5", "Защита Грюнфельда"),
    ("c2c4 e7e5 b1c3 g8f6 g1f3 b8c6", "Английское начало"),
    ("c2c4 c7c5 b1c3 b8c6 g2g3 g7g6", "Английское начало"),
    ("c2c4 g8f6 b1c3 e7e6 g1f3 d7d5", "Английское начало"),
    ("g1f3 d7d5 g2g3 g8f6 f1g2 c7c6 e1g1", "Дебют Рети"),
    ("g1f3 g8f6 c2c4 e7e6 g2g3 d7d5", "Дебют Рети"),
    ("b2b3 e7e5 c1b2 b8c6 e2e3 g8f6", "Дебют Ларсена"),
    ("f2f4 d7d5 g1f3 g8f6 e2e3 g7g6", "Дебют Бёрда"),
]


def _pos_key(board: chess.Board) -> str:
    return f"{board.board_fen()} {'w' if board.turn == chess.WHITE else 'b'}"


def _build_opening_book() -> dict:
    book = {}
    for line, name in _BASE_OPENINGS + _DEEP_OPENINGS:
        b = chess.Board()
        for uci in line.split():
            mv = chess.Move.from_uci(uci)
            if mv not in b.legal_moves:
                break
            b.push(mv)
            k = _pos_key(b)
            if k not in book:
                book[k] = name
    return book


OPENING_BOOK = _build_opening_book()


def lookup_opening(board: chess.Board) -> str:
    """Возвращает название дебюта на русском, если позиция есть в книге."""
    return OPENING_BOOK.get(_pos_key(board), "")


# =============================================================================
# БЫСТРЫЙ ТАКТИЧЕСКИЙ ПРОСЧЁТ ВЗЯТИЙ И МАТОВ (QUIESCENCE SEARCH, ~1-3 МС)
# =============================================================================
def _material_cp(board: chess.Board) -> int:
    score = 0
    for piece in board.piece_map().values():
        v = CP_VALUES[piece.piece_type]
        score += v if piece.color == board.turn else -v
    return score


def _capture_priority(board: chess.Board, move: chess.Move) -> int:
    score = 0
    if move.promotion:
        score += CP_VALUES.get(move.promotion, 900)
    if board.is_capture(move):
        if board.is_en_passant(move):
            vic = 100
        else:
            cp = board.piece_at(move.to_square)
            vic = CP_VALUES[cp.piece_type] if cp else 100
        atk = board.piece_at(move.from_square)
        atk_v = CP_VALUES[atk.piece_type] if atk else 100
        score += vic * 10 - atk_v
    return score


def _qsearch(board: chess.Board, alpha: int, beta: int, depth: int) -> int:
    if board.is_checkmate():
        return -9900 - depth * 10
    if board.is_stalemate() or board.is_insufficient_material():
        return 0

    in_check = board.is_check()
    if not in_check:
        stand_pat = _material_cp(board)
        if depth <= 0:
            return stand_pat
        if stand_pat >= beta:
            return beta
        if stand_pat > alpha:
            alpha = stand_pat

        moves = [m for m in board.legal_moves if board.is_capture(m) or m.promotion]
        moves.sort(key=lambda m: _capture_priority(board, m), reverse=True)
        moves = moves[:8]
    else:
        if depth <= 0:
            return _material_cp(board)
        moves = list(board.legal_moves)
        moves.sort(key=lambda m: _capture_priority(board, m), reverse=True)
        moves = moves[:10]

    for mv in moves:
        board.push(mv)
        sc = -_qsearch(board, -beta, -alpha, depth - 1)
        board.pop()
        if sc >= beta:
            return beta
        if sc > alpha:
            alpha = sc
    return alpha


def tactical_eval_cp(board: chess.Board, depth: int = 4) -> int:
    """Точная тактическая оценка материала в сантипешках (с учётом цепочек взятий) для стороны на ходу."""
    b = board.copy(stack=False)
    return _qsearch(b, -10000, 10000, depth)


def find_mate_in_1(board: chess.Board):
    """Проверяет, есть ли у стороны на ходу немедленный мат в 1 ход."""
    b = board.copy(stack=False)
    for mv in b.legal_moves:
        if b.gives_check(mv):
            b.push(mv)
            is_mate = b.is_checkmate()
            b.pop()
            if is_mate:
                return mv
    return None


def find_best_tactical_reply(board: chess.Board):
    """Находит конкретное взятие/шах, которое выигрывает материал у соперника."""
    b = board.copy(stack=False)
    m1 = find_mate_in_1(b)
    if m1 is not None:
        return m1, 9900

    cands = [m for m in b.legal_moves if b.is_capture(m) or m.promotion]
    if not cands:
        return None, _material_cp(b)

    cands.sort(key=lambda m: _capture_priority(b, m), reverse=True)
    best_mv = None
    best_sc = -10000
    for mv in cands[:10]:
        b.push(mv)
        sc = -_qsearch(b, -10000, 10000, 3)
        b.pop()
        if sc > best_sc:
            best_sc = sc
            best_mv = mv
    return best_mv, best_sc


def _is_tactical_sacrifice(board_before: chess.Board, board_after: chess.Board, move: chess.Move) -> bool:
    """Проверяет, оставляет ли ход фигуру (не пешку) под выгодным для соперника взятием."""
    piece = board_before.piece_at(move.from_square)
    if not piece or piece.piece_type in (chess.PAWN, chess.KING):
        return False
    mover = board_before.turn
    opp = not mover
    attackers = board_after.attackers(opp, move.to_square)
    if not attackers:
        return False

    my_val = PIECE_VALUES[piece.piece_type]
    cap_val = 0
    if board_before.is_capture(move):
        cp = board_before.piece_at(move.to_square)
        cap_val = PIECE_VALUES[cp.piece_type] if cp else 1
    if cap_val >= my_val:
        return False

    defenders = board_after.attackers(mover, move.to_square)
    min_atk = min(PIECE_VALUES[board_after.piece_at(a).piece_type] for a in attackers)
    return (len(defenders) == 0) or (min_atk < my_val)


# =============================================================================
# ЧЕСТНЫЙ КЛАССИФИКАТОР ХОДОВ (КНИГА / !! / ! / ★ / ✓ / ?! / ? / ??)
# =============================================================================
def analyze_move(
    engine,
    board_before: chess.Board,
    move: chess.Move,
    loops: int = 3,
    mcts_sims: int = 20,
    precomputed_before: dict = None,
) -> dict:
    """
    Объективный анализ хода (гибрид Книги дебютов + Quiescence-тактики + короткого MCTS).
    Возвращает словарь с badge, eval_white, drop, best_before, punish и opening_name.
    """
    board_after = board_before.copy(stack=False)
    board_after.push(move)
    mover_white = (board_before.turn == chess.WHITE)

    # 1. Тактический материал ДО и ПОСЛЕ (видит все зевки фигур за 2 мс)
    q_before = tactical_eval_cp(board_before, depth=4)
    q_after = -tactical_eval_cp(board_after, depth=4)
    mat_loss_cp = max(0, q_before - q_after)

    # 2. Проверка дебютной книги (первые 14 полуходов, если ход сам не является грубым зевком)
    opening_name = ""
    if board_before.ply() < 14 and mat_loss_cp < 140:
        opening_name = lookup_opening(board_after)

    if opening_name:
        nn_after = 0.0
        if engine and engine.is_loaded():
            _, _, opp_v = engine.evaluate_board(board_after, loops=loops)
            nn_after = -opp_v
        q_norm_a = math.tanh(q_after / 420.0)
        comb_a = 0.6 * nn_after + 0.4 * q_norm_a
        eval_white = comb_a if mover_white else -comb_a
        return {
            "badge": {"code": "BOOK", "label": f"Книжный · {opening_name}", "color": "#a88865"},
            "eval_white": eval_white,
            "drop": 0.0,
            "mat_loss_cp": 0,
            "best_before": move,
            "punish": None,
            "opening": opening_name,
        }

    # 3. Немедленный мат на доске
    if board_after.is_checkmate():
        if _is_tactical_sacrifice(board_before, board_after, move):
            badge = {"code": "!!", "label": "Бриллиантовый мат", "color": "#1baca6"}
        else:
            badge = {"code": "★", "label": "Лучший (Мат)", "color": "#81b64c"}
        return {
            "badge": badge,
            "eval_white": 1.0 if mover_white else -1.0,
            "drop": 0.0,
            "mat_loss_cp": 0,
            "best_before": move,
            "punish": None,
            "opening": "",
        }

    # 4. Проверка на прямой зевок мата в 1 ход
    mate_reply = find_mate_in_1(board_after)
    if mate_reply is not None:
        best_b = precomputed_before["move"] if precomputed_before else None
        if best_b is None and engine and engine.is_loaded():
            r_b = engine.choose_move(board_before, mcts_sims=mcts_sims, temperature=0.0, loops=loops, batch_size=8, max_time=1.0)
            best_b = r_b["move"] if r_b else None
        return {
            "badge": {"code": "??", "label": "Зевок мата!", "color": "#ca3431"},
            "eval_white": -1.0 if mover_white else 1.0,
            "drop": 1.0,
            "mat_loss_cp": 9900,
            "best_before": best_b,
            "punish": mate_reply,
            "opening": "",
        }

    # 5. Нейросеть + короткий MCTS ДО и ПОСЛЕ хода
    best_before = None
    top_prob = 0.0
    sec_prob = 0.0
    nn_before = 0.0
    nn_after = 0.0
    punish = None

    if engine and engine.is_loaded():
        if precomputed_before is not None:
            res_b = precomputed_before
        else:
            res_b = engine.choose_move(
                board_before, mcts_sims=mcts_sims, temperature=0.0, loops=loops, batch_size=8, max_time=1.0
            )
        if res_b:
            cands_b = res_b.get("candidates", [])
            best_before = cands_b[0][0] if cands_b else res_b["move"]
            nn_before = cands_b[0][2] if cands_b else res_b["value"]
            top_prob = cands_b[0][1] if len(cands_b) >= 1 else 0.0
            sec_prob = cands_b[1][1] if len(cands_b) >= 2 else 0.0

        if board_after.is_game_over(claim_draw=True):
            nn_after = 0.0
        else:
            res_a = engine.choose_move(
                board_after, mcts_sims=mcts_sims, temperature=0.0, loops=loops, batch_size=8, max_time=1.0
            )
            if res_a:
                nn_after = -res_a["value"]
                punish = res_a["move"]

    # Если игрок зевнул фигуру, красная стрелка тренера должна точно показать взятие этой фигуры
    if mat_loss_cp >= 150:
        tac_mv, tac_sc = find_best_tactical_reply(board_after)
        if tac_mv is not None and (-tac_sc) <= q_after + 60:
            punish = tac_mv

    # Если игрок сам упустил очевидный бесплатный удар / мат в 1 — подскажем его зелёной стрелкой
    missed_mate = find_mate_in_1(board_before)
    if missed_mate is not None and missed_mate != move:
        best_before = missed_mate
    elif mat_loss_cp >= 180:
        # Проверяем, не было ли выгодного взятия, которое пропустили
        tac_b_mv, tac_b_sc = find_best_tactical_reply(board_before)
        if tac_b_mv is not None and tac_b_sc >= q_before - 40 and tac_b_sc - _material_cp(board_before) >= 150:
            best_before = tac_b_mv

    # 6. Комбинированный скор (Expected Points: 50% MCTS + 50% точная тактика)
    q_norm_b = math.tanh(q_before / 420.0)
    q_norm_a = math.tanh(q_after / 420.0)
    comb_b = 0.50 * nn_before + 0.50 * q_norm_b
    comb_a = 0.50 * nn_after + 0.50 * q_norm_a
    eval_white = comb_a if mover_white else -comb_a

    ep_loss = max(0.0, (comb_b - comb_a) * 0.5)  # [0..1]
    is_best = (best_before is not None and move == best_before)

    # 7. Финальный вердикт (жёсткая защита от ложных !! и скрытых зевков)
    if missed_mate is not None and move != missed_mate:
        badge = {"code": "??", "label": "Упущенный мат", "color": "#ca3431"}
    elif mat_loss_cp >= 260 and nn_after < 0.45:
        badge = {"code": "??", "label": "Зевок фигуры", "color": "#ca3431"}
    elif mat_loss_cp >= 160 and nn_after < 0.35:
        badge = {"code": "?" if ep_loss < 0.22 else "??", "label": "Ошибка" if ep_loss < 0.22 else "Зевок", "color": "#e58f2a" if ep_loss < 0.22 else "#ca3431"}
    elif (
        is_best
        and _is_tactical_sacrifice(board_before, board_after, move)
        and nn_after >= 0.20
        and nn_before < 0.72
        and (mat_loss_cp < 220 or nn_after >= 0.55)
    ):
        badge = {"code": "!!", "label": "Бриллиантовый", "color": "#1baca6"}
    elif is_best and top_prob >= 0.55 and (top_prob - sec_prob) >= 0.32 and ep_loss <= 0.025 and mat_loss_cp < 100:
        badge = {"code": "!", "label": "Отличный", "color": "#5c8bb0"}
    elif (is_best or ep_loss <= 0.025) and mat_loss_cp < 90:
        badge = {"code": "★", "label": "Лучший", "color": "#81b64c"}
    elif ep_loss <= 0.065 and mat_loss_cp < 130:
        badge = {"code": "✓", "label": "Хороший", "color": "#96bc4b"}
    elif ep_loss <= 0.125 and mat_loss_cp < 190:
        badge = {"code": "?!", "label": "Неточность", "color": "#f0c15c"}
    elif ep_loss <= 0.21:
        badge = {"code": "?", "label": "Ошибка", "color": "#e58f2a"}
    else:
        badge = {"code": "??", "label": "Зевок", "color": "#ca3431"}

    return {
        "badge": badge,
        "eval_white": eval_white,
        "drop": max(0.0, comb_b - comb_a),
        "mat_loss_cp": mat_loss_cp,
        "best_before": best_before,
        "punish": punish,
        "opening": "",
    }