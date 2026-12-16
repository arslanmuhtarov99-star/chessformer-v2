import chess
import numpy as np


PROMO_TO_IDX = {
    None: 0,
    chess.QUEEN: 1,
    chess.ROOK: 2,
    chess.BISHOP: 3,
    chess.KNIGHT: 4,
}


def build_move_vocab():
    idx_to_uci = []
    move_from = []
    move_to = []
    move_promo = []

    for f in range(64):
        fr, ff = divmod(f, 8)
        for t in range(64):
            if f == t:
                continue
            tr, tf = divmod(t, 8)
            dr, df = abs(tr - fr), abs(tf - ff)

            is_queen = (dr == 0) or (df == 0) or (dr == df)
            is_knight = (dr == 1 and df == 2) or (dr == 2 and df == 1)
            if not (is_queen or is_knight):
                continue

            m = chess.Move(f, t)
            idx_to_uci.append(m.uci())
            move_from.append(f)
            move_to.append(t)
            move_promo.append(0)

            # Превращения пешки в канонической позиции всегда с 7-й на 8-ю горизонталь (6 -> 7)
            if fr == 6 and tr == 7 and df <= 1:
                for p in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
                    mp = chess.Move(f, t, promotion=p)
                    idx_to_uci.append(mp.uci())
                    move_from.append(f)
                    move_to.append(t)
                    move_promo.append(PROMO_TO_IDX[p])

    uci_to_idx = {u: i for i, u in enumerate(idx_to_uci)}
    return (
        idx_to_uci,
        uci_to_idx,
        np.array(move_from, dtype=np.int64),
        np.array(move_to, dtype=np.int64),
        np.array(move_promo, dtype=np.int64),
    )


IDX_TO_UCI, UCI_TO_IDX, MOVE_FROM, MOVE_TO, MOVE_PROMO = build_move_vocab()
NUM_MOVES = len(IDX_TO_UCI)


def mirror_move(move: chess.Move) -> chess.Move:
    return chess.Move(
        chess.square_mirror(move.from_square),
        chess.square_mirror(move.to_square),
        move.promotion,
    )


def canonicalize(board: chess.Board):
    """Возвращает доску всегда от лица ходящей стороны (WHITE) и флаг, было ли зеркалирование."""
    if board.turn == chess.WHITE:
        return board, False
    return board.mirror(), True


def encode_board(board: chess.Board) -> np.ndarray:
    """
    Кодирует доску в 65 байт (uint8):
    - [0..63]: 0=пусто, 1..6=свои P,N,B,R,Q,K, 7..12=чужие P,N,B,R,Q,K
    - [64]: битовая маска рокировок (биты 0..3) + файл взятия на проходе 0..8 (биты 4..7)
    """
    c_board, _ = canonicalize(board)
    arr = np.zeros(65, dtype=np.uint8)

    for sq, piece in c_board.piece_map().items():
        arr[sq] = piece.piece_type + (0 if piece.color == chess.WHITE else 6)

    meta = 0
    if c_board.has_kingside_castling_rights(chess.WHITE):
        meta |= 1
    if c_board.has_queenside_castling_rights(chess.WHITE):
        meta |= 2
    if c_board.has_kingside_castling_rights(chess.BLACK):
        meta |= 4
    if c_board.has_queenside_castling_rights(chess.BLACK):
        meta |= 8
    if c_board.ep_square is not None:
        meta |= (chess.square_file(c_board.ep_square) + 1) << 4
    arr[64] = meta
    return arr


def encode_move(board: chess.Board, move: chess.Move):
    c_move = move if board.turn == chess.WHITE else mirror_move(move)
    return UCI_TO_IDX.get(c_move.uci(), None)


def decode_move(board: chess.Board, move_idx: int) -> chess.Move:
    c_move = chess.Move.from_uci(IDX_TO_UCI[move_idx])
    return c_move if board.turn == chess.WHITE else mirror_move(c_move)


def legal_move_mask(board: chess.Board) -> np.ndarray:
    mask = np.zeros(NUM_MOVES, dtype=np.bool_)
    flipped = board.turn == chess.BLACK
    for m in board.legal_moves:
        cm = mirror_move(m) if flipped else m
        idx = UCI_TO_IDX.get(cm.uci())
        if idx is not None:
            mask[idx] = True
    return mask