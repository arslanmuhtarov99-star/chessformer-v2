import argparse
import io
import json
import time
from pathlib import Path

import chess
import chess.pgn
import numpy as np

from chess_utils import encode_board, encode_move


def open_pgn_stream(path: Path):
    if path.suffix.lower() == ".zst":
        import zstandard
        fh = open(path, "rb")
        dctx = zstandard.ZstdDecompressor()
        reader = dctx.stream_reader(fh)
        text = io.TextIOWrapper(reader, encoding="utf-8", errors="ignore")
        return text, (text, reader, fh)
    fh = open(path, "r", encoding="utf-8", errors="ignore")
    return fh, (fh,)


def parse_elo(val: str) -> int:
    try:
        return int(val)
    except Exception:
        return 0


def build_dataset_from_pgn(
    input_path: str,
    out_dir_path: str = "dataset",
    min_elo: int = 2200,
    max_elo: int = 4000,
    max_positions: int = 2_000_000,
    skip_plies: int = 2,
    min_plies: int = 16,
    val_frac: float = 0.05,
    progress_cb=None,
    stop_check=None,
):
    in_path = Path(input_path)
    files = sorted(
        list(in_path.glob("*.pgn")) + list(in_path.glob("*.pgn.zst"))
    ) if in_path.is_dir() else [in_path]

    if not files:
        raise FileNotFoundError(f"Файлы .pgn / .pgn.zst не найдены по пути: {in_path}")

    out_dir = Path(out_dir_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    f_boards = open(out_dir / "boards.bin", "wb")
    f_moves = open(out_dir / "moves.bin", "wb")
    f_vals = open(out_dir / "values.bin", "wb")

    CHUNK = 50_000
    buf_b = np.empty((CHUNK, 65), dtype=np.uint8)
    buf_m = np.empty(CHUNK, dtype=np.uint16)
    buf_v = np.empty(CHUNK, dtype=np.int8)
    buf_n = 0

    total_pos = 0
    total_games = 0
    scanned_games = 0
    game_ends = []
    t0 = time.time()

    def flush():
        nonlocal buf_n
        if buf_n > 0:
            f_boards.write(buf_b[:buf_n].tobytes())
            f_moves.write(buf_m[:buf_n].tobytes())
            f_vals.write(buf_v[:buf_n].tobytes())
            buf_n = 0

    try:
        for fp in files:
            if progress_cb:
                progress_cb(scanned_games, total_games, total_pos, max_positions, f"Чтение {fp.name} (Эло {min_elo}..{max_elo})")
            stream, handles = open_pgn_stream(fp)
            try:
                while total_pos < max_positions:
                    if stop_check and stop_check():
                        break
                    game = chess.pgn.read_game(stream)
                    if game is None:
                        break
                    scanned_games += 1
                    h = game.headers

                    variant = h.get("Variant", "Standard")
                    if variant not in ("Standard", ""):
                        continue

                    res = h.get("Result", "*")
                    if res == "1-0":
                        outcome_white = 1
                    elif res == "0-1":
                        outcome_white = -1
                    elif res == "1/2-1/2":
                        outcome_white = 0
                    else:
                        continue

                    w_elo = parse_elo(h.get("WhiteElo", "0"))
                    b_elo = parse_elo(h.get("BlackElo", "0"))
                    if min_elo > 0:
                        if not (min_elo <= w_elo <= max_elo and min_elo <= b_elo <= max_elo):
                            continue

                    moves = list(game.mainline_moves())
                    if len(moves) < min_plies:
                        continue

                    board = game.board()
                    pos_before = total_pos

                    for ply, mv in enumerate(moves):
                        if ply >= skip_plies:
                            m_idx = encode_move(board, mv)
                            if m_idx is not None:
                                buf_b[buf_n] = encode_board(board)
                                buf_m[buf_n] = m_idx
                                buf_v[buf_n] = outcome_white if board.turn == chess.WHITE else -outcome_white
                                buf_n += 1
                                total_pos += 1
                                if buf_n == CHUNK:
                                    flush()
                                if total_pos >= max_positions:
                                    break
                        board.push(mv)

                    if total_pos > pos_before:
                        total_games += 1
                        game_ends.append(total_pos)

                    if scanned_games % 1000 == 0 and progress_cb:
                        dt = max(0.1, time.time() - t0)
                        progress_cb(
                            scanned_games, total_games, total_pos, max_positions,
                            f"Партий: {scanned_games:,} | отобрано: {total_games:,} | позиций: {total_pos:,} ({total_pos / dt:,.0f}/с)"
                        )
            finally:
                for hdl in handles:
                    try:
                        hdl.close()
                    except Exception:
                        pass
            if total_pos >= max_positions or (stop_check and stop_check()):
                break
    finally:
        flush()
        f_boards.close()
        f_moves.close()
        f_vals.close()

    train_count = total_pos
    if len(game_ends) >= 2 and 0.0 < val_frac < 1.0:
        target_train = int(total_pos * (1.0 - val_frac))
        best_idx = min(range(len(game_ends) - 1), key=lambda i: abs(game_ends[i] - target_train))
        train_count = game_ends[best_idx]

    meta = {
        "count": total_pos,
        "games": total_games,
        "min_elo": min_elo,
        "max_elo": max_elo,
        "train_count": train_count,
        "val_count": total_pos - train_count,
        "game_ends": game_ends,
    }
    with open(out_dir / "meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    return meta


def main():
    ap = argparse.ArgumentParser(description="Парсер PGN / PGN.ZST в быстрый датасет для ChessFormer")
    ap.add_argument("--input", required=True, help="Путь к файлу .pgn / .pgn.zst или папке с ними")
    ap.add_argument("--out", default="dataset", help="Папка вывода (по умолчанию dataset)")
    ap.add_argument("--min-elo", type=int, default=2000, help="Минимальный Эло обоих игроков")
    ap.add_argument("--max-elo", type=int, default=4000, help="Максимальный Эло (для ботов низкого рейтинга)")
    ap.add_argument("--max-positions", type=int, default=2_000_000, help="Сколько позиций собрать")
    ap.add_argument("--skip-plies", type=int, default=2, help="Сколько первых полуходов пропустить (0 = учить дебют с 1-го хода)")
    ap.add_argument("--min-plies", type=int, default=16, help="Игнорировать слишком короткие партии")
    args = ap.parse_args()

    def _cli_cb(scanned, games, pos, max_p, msg):
        print(f"  {msg}")

    meta = build_dataset_from_pgn(
        input_path=args.input,
        out_dir_path=args.out,
        min_elo=args.min_elo,
        max_elo=args.max_elo,
        max_positions=args.max_positions,
        skip_plies=args.skip_plies,
        min_plies=args.min_plies,
        progress_cb=_cli_cb,
    )
    mb = (meta["count"] * 68) / (1024 * 1024)
    print(f"\nГотово! Сохранено {meta['count']:,} позиций из {meta['games']:,} партий ({mb:.1f} МБ) -> {args.out}")


if __name__ == "__main__":
    main()