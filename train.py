import argparse
import csv
import json
import math
import os
import time
from pathlib import Path

import chess
import numpy as np
import torch
import torch.nn.functional as F

from chess_utils import encode_board, decode_move, legal_move_mask
from model import ChessFormer, PRESETS

# Включает цвета в Windows CMD
os.system("")

CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
DIM = "\033[90m"
BOLD = "\033[1m"
RESET = "\033[0m"


# 20 контрольных позиций: маты, бесплатные фигуры, вилки, связки, превращение, дебют (за белых и чёрных)
TACTICS_SUITE = [
    ("Мат по 8-й (Б)",     "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1",                             {"d1d8"}),
    ("Мат по 1-й (Ч)",     "6k1/5ppp/8/8/8/3r4/5PPP/6K1 b - - 0 1",                             {"d3d1"}),
    ("Детский мат (Б)",    "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", {"h5f7"}),
    ("Мат ферзём (Б)",     "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1",                                    {"f7g7", "f7f8"}),
    ("Арабский мат (Б)",   "7k/5R2/5N2/8/8/8/8/6K1 w - - 0 1",                                  {"f7h7"}),
    ("Мат Ф+Л (Б)",        "7k/R7/8/8/8/8/1Q6/6K1 w - - 0 1",                                   {"b2g7"}),
    ("Мат Ф+Л (Ч)",        "3r2k1/5ppp/8/8/8/8/4qPPP/6K1 b - - 0 1",                            {"d8d1", "e2e1", "e2d1"}),
    ("Бесплатный Ф (Б)",   "rnb1kbnr/pppp1ppp/8/4q3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 1",    {"f3e5"}),
    ("Бесплатный Ф (Ч)",   "rnbqkb1r/pppp1ppp/5n2/8/4Q3/8/PPPP1PPP/RNB1KBNR b KQkq - 0 1",      {"f6e4"}),
    ("Бесплатная Л (Б)",   "4k3/8/8/6r1/8/4B3/8/4K3 w - - 0 1",                                 {"e3g5"}),
    ("Размен ферзя (Ч)",   "rnbqkbnr/ppp2ppp/8/3Q4/8/8/PPP1PPPP/RNB1KBNR b KQkq - 0 1",         {"d8d5"}),
    ("Взятие пешкой (Б)",  "rnbqkb1r/ppp2ppp/3p4/4p3/4P1n1/7P/PPPP1PP1/RNBQKBNR w KQkq - 0 4",  {"h3g4"}),
    ("Вилка конём (Б)",    "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1",                                  {"b5c7"}),
    ("Вилка конём (Ч)",    "4k3/8/8/8/1n6/8/8/Q3K3 b - - 0 1",                                  {"b4c2"}),
    ("Связка ферзя (Б)",   "4k3/8/8/4q3/8/8/R4K2/8 w - - 0 1",                                  {"a2e2"}),
    ("Сквозной удар (Б)",  "5B2/8/8/4k3/8/8/1r6/6K1 w - - 0 1",                                 {"f8g7"}),
    ("Превращение (Б)",    "8/4P3/8/8/8/8/7k/4K3 w - - 0 1",                                    {"e7e8q"}),
    ("Забрать шахующ. Ф",  "4k3/8/8/8/8/8/4q3/4RK2 w - - 0 1",                                  {"e1e2", "f1e2"}),
    ("Защита от мата (Ч)", "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3", {"g7g6", "d8e7", "d8f6", "g8h6"}),
    ("Дебют на e4 (Ч)",    "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",        {"e7e5", "c7c5", "e7e6", "c7c6", "d7d6", "g8f6", "d7d5", "g7g6"}),
]


def make_scaler(enabled: bool):
    try:
        return torch.amp.GradScaler("cuda", enabled=enabled)
    except TypeError:
        return torch.cuda.amp.GradScaler(enabled=enabled)


def get_step_weights(n_steps: int):
    raw = [0.35 ** (n_steps - 1 - i) for i in range(n_steps)]
    s = sum(raw)
    return [w / s for w in raw]


def estimate_elo(val_top1: float, val_policy_loss: float, tactics_solved: int, tactics_total: int):
    """
    Ориентировочная оценка силы (не замена реальным матчам, а индикатор прогресса):
      - raw_elo: голая нейросеть за 1 прогон (интуиция без дерева перебора)
      - mcts_elo: ориентир с коротким поиском MCTS (200-400 узлов) в приложении
    """
    # Эмпирическая кривая для турнирных партий (Top-1 % -> Эло без поиска)
    xp = [0.0, 4.0, 10.0, 18.0, 26.0, 34.0, 41.0, 47.0, 54.0]
    fp = [200, 350, 550,  850,  1150, 1450, 1750, 1980, 2220]
    elo_by_top1 = float(np.interp(val_top1, xp, fp))

    # Поправка по policy_loss (чем ниже кросс-энтропия, тем меньше грубых зевков)
    lx = [1.2, 1.5, 1.8, 2.2, 2.8, 3.6, 5.0, 7.5]
    lf = [2150, 1900, 1650, 1380, 1050, 720, 420, 220]
    elo_by_loss = float(np.interp(val_policy_loss, lx, lf))

    raw_elo = 0.6 * elo_by_top1 + 0.4 * elo_by_loss

    # Если базовую тактику (маты и зевок ферзя) модель еще не видит — слегка приземляем оценку
    tac_ratio = tactics_solved / max(1, tactics_total)
    if tac_ratio < 0.5:
        raw_elo *= (0.72 + 0.56 * tac_ratio)

    raw_elo = int(round(max(200, raw_elo) / 10) * 10)
    # MCTS заметно усиливает модель, когда она уже понимает базовые ходы (>650 Эло)
    mcts_bonus = int(np.interp(raw_elo, [300, 700, 1200, 1700, 2000], [80, 220, 380, 420, 350]))
    mcts_elo = int(round((raw_elo + mcts_bonus) / 10) * 10)
    return raw_elo, mcts_elo


def fmt_time(sec: float) -> str:
    sec = max(0, int(sec))
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


@torch.no_grad()
def run_tactics_suite(model, device, use_amp):
    model.eval()
    boards = [chess.Board(fen) for _, fen, _ in TACTICS_SUITE]
    encoded = np.stack([encode_board(b) for b in boards], axis=0)
    xb = torch.from_numpy(encoded).to(device)

    with torch.amp.autocast(device_type=device.type, enabled=use_amp):
        logits, _ = model(xb)
    logits = logits.float().cpu().numpy()

    solved = 0
    raw_legal = 0
    for i, (_, _, accepted) in enumerate(TACTICS_SUITE):
        b = boards[i]
        mask = legal_move_mask(b)

        # Проверяем, легален ли самый уверенный ход модели БЕЗ маски правил
        raw_idx = int(np.argmax(logits[i]))
        if mask[raw_idx]:
            raw_legal += 1

        # Проверяем лучший ход С маской правил
        masked = np.where(mask, logits[i], -1e9)
        best_idx = int(np.argmax(masked))
        uci = decode_move(b, best_idx).uci()
        if uci in accepted:
            solved += 1

    return solved, len(TACTICS_SUITE), 100.0 * raw_legal / len(TACTICS_SUITE)


@torch.no_grad()
def evaluate(model, boards, moves, values, start_idx, end_idx, batch_size, device, use_amp):
    model.eval()
    total = end_idx - start_idx
    loss_p_sum = 0.0
    loss_v_sum = 0.0
    top1_first = 0
    top1_final = 0
    top3_final = 0
    wdl_correct = 0

    for i in range(start_idx, end_idx, batch_size):
        j = min(i + batch_size, end_idx)
        xb = torch.from_numpy(np.array(boards[i:j], copy=True)).to(device, non_blocking=True)
        ym = torch.from_numpy(np.array(moves[i:j], copy=True)).long().to(device, non_blocking=True)
        yv = (torch.from_numpy(np.array(values[i:j], copy=True)).long().to(device, non_blocking=True) + 1).clamp(0, 2)

        with torch.amp.autocast(device_type=device.type, enabled=use_amp):
            outputs = model(xb, return_all_steps=True)
            p_first, _ = outputs[0]
            p_final, w_final = outputs[-1]
            lp = F.cross_entropy(p_final, ym)
            lv = F.cross_entropy(w_final, yv)

        bs = j - i
        loss_p_sum += lp.item() * bs
        loss_v_sum += lv.item() * bs

        top1_first += (p_first.argmax(dim=-1) == ym).sum().item()
        top3_idx = p_final.topk(3, dim=-1).indices
        top1_final += (top3_idx[:, 0] == ym).sum().item()
        top3_final += (top3_idx == ym.unsqueeze(1)).any(dim=-1).sum().item()
        wdl_correct += (w_final.argmax(dim=-1) == yv).sum().item()

    solved, total_tac, raw_legal_pct = run_tactics_suite(model, device, use_amp)
    val_p = loss_p_sum / total
    val_t1 = 100.0 * top1_final / total
    raw_elo, mcts_elo = estimate_elo(val_t1, val_p, solved, total_tac)

    return {
        "policy_loss": val_p,
        "value_loss": loss_v_sum / total,
        "top1_first": 100.0 * top1_first / total,
        "top1": val_t1,
        "top3": 100.0 * top3_final / total,
        "wdl_acc": 100.0 * wdl_correct / total,
        "tactics": solved,
        "tactics_total": total_tac,
        "raw_legal": raw_legal_pct,
        "raw_elo": raw_elo,
        "mcts_elo": mcts_elo,
    }


def print_eval_box(title, train_m, test_m, n_loops, is_best):
    gap = test_m["policy_loss"] - train_m["policy_loss"]
    gap_tag = ""
    if gap > 0.25:
        gap_tag = f"  {RED}[ВНИМАНИЕ: разрыв +{gap:.2f}, начинается переобучение]{RESET}"
    elif gap < 0.08:
        gap_tag = f"  {GREEN}[обобщение отличное, разрыв {gap:+.2f}]{RESET}"

    best_tag = f"  {GREEN}{BOLD}★ НОВЫЙ РЕКОРД -> best.pt{RESET}" if is_best else ""

    print(f"\n{CYAN}{'=' * 74}")
    print(f"  {BOLD}{title}{RESET}{best_tag}")
    print(f"{CYAN}{'-' * 74}{RESET}")
    print(
        f"  {YELLOW}1. ОБУЧЕНИЕ (Train):{RESET} "
        f"policy={train_m['policy_loss']:.3f} | wdl={train_m['value_loss']:.3f} | "
        f"Top-1={train_m['top1']:.2f}%"
    )
    print(
        f"  {GREEN}2. ТЕСТ     (Valid):{RESET} "
        f"policy={test_m['policy_loss']:.3f} | wdl={test_m['value_loss']:.3f} ({test_m['wdl_acc']:.1f}%) | "
        f"Top-1={test_m['top1']:.2f}% | Top-3={test_m['top3']:.2f}%"
    )
    print(
        f"  {DIM}   Глубина петель  :{RESET} "
        f"Top-1 круг 1 -> {n_loops}: {test_m['top1_first']:.2f}% -> {BOLD}{test_m['top1']:.2f}%{RESET}"
        f"{gap_tag}"
    )
    print(
        f"  {CYAN}   Экзамен и Эло   :{RESET} "
        f"Тактика {BOLD}{test_m['tactics']}/{test_m['tactics_total']}{RESET} | "
        f"Правила без маски: {test_m['raw_legal']:.0f}% | "
        f"~Эло: {BOLD}{GREEN}{test_m['raw_elo']}{RESET} (с MCTS: ~{test_m['mcts_elo']})"
    )
    print(f"{CYAN}{'=' * 74}{RESET}\n")


def main():
    ap = argparse.ArgumentParser(description="Обучение ChessFormer v2 с периодическим тестом и оценкой Эло")
    ap.add_argument("--data", default="dataset_pro", help="Папка датасета после prepare_data.py")
    ap.add_argument("--out", default="checkpoints", help="Папка сохранения весов и логов")
    ap.add_argument("--preset", choices=list(PRESETS.keys()), default="loop_base")
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--batch-size", type=int, default=128)
    ap.add_argument("--grad-accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=6e-4)
    ap.add_argument("--eval-every", type=int, default=500, help="Каждые сколько шагов оптимизатора запускать тест")
    ap.add_argument("--eval-samples", type=int, default=4096, help="Размер выборки для быстрого промежуточного теста")
    ap.add_argument("--resume", default="", help="Путь к .pt чекпоинту для продолжения")
    ap.add_argument("--finetune", action="store_true", help="Дообучение: загрузить только веса из --resume, сбросить оптимизатор, шаг и LR")
    ap.add_argument("--no-amp", action="store_true", help="Отключить AMP (чистый FP32)")
    ap.add_argument("--grad-checkpoint", action="store_true", help="Включить gradient checkpointing по кругам")
    ap.add_argument("--max-steps", type=int, default=0, help="Остановиться после N шагов оптимизатора (0 = без ограничения)")
    ap.add_argument("--no-save", action="store_true", help="Не сохранять чекпоинты")
    args = ap.parse_args()

    data_dir = Path(args.data)
    with open(data_dir / "meta.json", "r", encoding="utf-8") as f:
        meta = json.load(f)
    N = meta["count"]
    if N < 1000:
        print(f"Слишком мало позиций в датасете ({N}).")
        return

    boards = np.memmap(data_dir / "boards.bin", dtype=np.uint8, mode="r", shape=(N, 65))
    moves = np.memmap(data_dir / "moves.bin", dtype=np.uint16, mode="r", shape=(N,))
    values = np.memmap(data_dir / "values.bin", dtype=np.int8, mode="r", shape=(N,))

    if "train_count" in meta and 0 < meta["train_count"] < N:
        train_n = int(meta["train_count"])
        val_size = N - train_n
    else:
        val_size = max(2048, min(40_000, int(N * 0.02)))
        train_n = N - val_size
    fast_val_end = min(N, train_n + min(val_size, args.eval_samples))

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_amp = (device.type == "cuda") and (not args.no_amp)

    start_epoch = 1
    best_val_loss = float("inf")
    preset_name = args.preset
    if args.resume:
        ckpt = torch.load(args.resume, map_location=device, weights_only=False)
        cfg = {k: v for k, v in ckpt["config"].items() if k != "arch_version"}
        if args.grad_checkpoint:
            cfg["use_checkpoint"] = True
        preset_name = ckpt.get("preset", args.preset)
        model = ChessFormer(**cfg).to(device)
        model.load_state_dict(ckpt["model"])
        if args.finetune:
            print(f"Finetune: загружены только веса из {args.resume} (пресет {preset_name}, старт с эпохи 1, lr={args.lr:.1e})")
        else:
            start_epoch = ckpt.get("epoch", 0) + 1
            best_val_loss = ckpt.get("val_policy_loss", float("inf"))
            print(f"Загружен чекпоинт {args.resume} (пресет {preset_name}, старт с эпохи {start_epoch}, прошлый best policy={best_val_loss:.3f})")
    else:
        cfg = dict(PRESETS[args.preset])
        if args.grad_checkpoint:
            cfg["use_checkpoint"] = True
        model = ChessFormer(**cfg).to(device)

    eff_layers = model.config["n_layers"] * model.config["n_loops"]
    step_weights = get_step_weights(model.n_loops)

    print(
        f"\n{BOLD}Устройство:{RESET} {device} ({'AMP FP16' if use_amp else 'FP32'}) | {BOLD}Пресет:{RESET} {preset_name} | "
        f"{BOLD}Параметры:{RESET} {model.count_params() / 1e6:.2f}M | "
        f"{BOLD}Слои:{RESET} {model.config['n_layers']}x{model.config['n_loops']}={eff_layers} (Smolgen + WDL)"
    )
    print(
        f"Позиций train: {train_n:,} | test: {val_size:,} (быстрый тест: {fast_val_end - train_n:,}) | "
        f"батч: {args.batch_size}x{args.grad_accum} | тест каждые {args.eval_every} шагов\n"
    )

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01, betas=(0.9, 0.95))
    scaler = make_scaler(use_amp)

    steps_per_epoch = math.ceil((train_n // args.batch_size) / args.grad_accum)
    total_steps = steps_per_epoch * args.epochs
    warmup_steps = max(50, int(total_steps * 0.05))
    global_step = 0

    def get_lr(step):
        if step < warmup_steps:
            return args.lr * (step + 1) / warmup_steps
        prog = (step - warmup_steps) / max(1, total_steps - warmup_steps)
        return args.lr * (0.08 + 0.92 * 0.5 * (1.0 + math.cos(math.pi * min(1.0, prog))))

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "metrics.csv"
    write_header = not csv_path.exists()
    csv_file = open(csv_path, "a", newline="", encoding="utf-8")
    csv_writer = csv.writer(csv_file)
    if write_header:
        csv_writer.writerow([
            "epoch", "step", "kind",
            "train_policy", "train_wdl", "train_top1",
            "test_policy", "test_wdl", "test_top1_loop1", "test_top1", "test_top3", "test_wdl_acc",
            "tactics", "raw_legal_pct", "est_elo_raw", "est_elo_mcts",
        ])

    def save_ckpt(path: Path, epoch_num: int, step_num: int, test_m: dict):
        if args.no_save:
            return
        torch.save({
            "epoch": epoch_num,
            "step": step_num,
            "preset": preset_name,
            "config": model.config,
            "model": model.state_dict(),
            "val_policy_loss": test_m["policy_loss"],
            "top1": test_m["top1"],
            "top3": test_m["top3"],
            "wdl_acc": test_m["wdl_acc"],
            "est_elo_raw": test_m["raw_elo"],
            "est_elo_mcts": test_m["mcts_elo"],
            "dataset_meta": meta,
        }, path)

    rng = np.random.default_rng(42)
    epoch = start_epoch

    try:
        for epoch in range(start_epoch, start_epoch + args.epochs):
            model.train()
            perm = rng.permutation(train_n)
            t_ep = time.time()

            # Накопители для окна обучения между тестами
            win_lp = 0.0
            win_lv = 0.0
            win_top1 = 0
            win_samples = 0

            # Накопители для коротких прогресс-строк
            log_lp = 0.0
            log_lv = 0.0
            log_top1 = 0
            log_samples = 0

            optimizer.zero_grad(set_to_none=True)
            num_batches = train_n // args.batch_size

            for b_idx in range(num_batches):
                idx = perm[b_idx * args.batch_size : (b_idx + 1) * args.batch_size]
                xb = torch.from_numpy(np.array(boards[idx], copy=True)).to(device, non_blocking=True)
                ym = torch.from_numpy(np.array(moves[idx], copy=True)).long().to(device, non_blocking=True)
                yv = (torch.from_numpy(np.array(values[idx], copy=True)).long().to(device, non_blocking=True) + 1).clamp(0, 2)

                with torch.amp.autocast(device_type=device.type, enabled=use_amp):
                    outputs = model(xb, return_all_steps=True)
                    total_loss = 0.0
                    for w_step, (p_logits, wdl_logits) in zip(step_weights, outputs):
                        lp_s = F.cross_entropy(p_logits, ym)
                        lv_s = F.cross_entropy(wdl_logits, yv)
                        total_loss = total_loss + w_step * (lp_s + 0.45 * lv_s)
                    loss = total_loss / args.grad_accum

                scaler.scale(loss).backward()

                # Метрики последнего круга на обучающем батче
                bs = ym.shape[0]
                t1_hits = (p_logits.detach().argmax(dim=-1) == ym).sum().item()
                lp_val = lp_s.item()
                lv_val = lv_s.item()

                win_lp += lp_val * bs
                win_lv += lv_val * bs
                win_top1 += t1_hits
                win_samples += bs

                log_lp += lp_val * bs
                log_lv += lv_val * bs
                log_top1 += t1_hits
                log_samples += bs

                stepped = False
                if (b_idx + 1) % args.grad_accum == 0 or (b_idx + 1) == num_batches:
                    lr = get_lr(global_step)
                    for pg in optimizer.param_groups:
                        pg["lr"] = lr
                    scaler.unscale_(optimizer)
                    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                    scaler.step(optimizer)
                    scaler.update()
                    optimizer.zero_grad(set_to_none=True)
                    global_step += 1
                    stepped = True
                    if args.max_steps > 0 and global_step >= args.max_steps:
                        dt_bench = time.time() - t_ep
                        peak_mb = torch.cuda.max_memory_allocated(device) / (1024 * 1024) if device.type == "cuda" else 0.0
                        print(f"\n[BENCH] {global_step} шагов за {dt_bench:.2f}s ({dt_bench / global_step * 1000:.1f} ms/шаг) | пик VRAM: {peak_mb:.1f} MB")
                        return

                # Короткая строка прогресса каждые 100 шагов оптимизатора
                if stepped and (global_step % 100 == 0):
                    dt = time.time() - t_ep
                    done_pos = (b_idx + 1) * args.batch_size
                    pos_s = done_pos / max(0.1, dt)
                    eta = (train_n - done_pos) / max(1.0, pos_s)
                    print(
                        f"{DIM}Эп.{epoch} шаг {global_step:5d} [{b_idx + 1}/{num_batches}]{RESET} | "
                        f"train policy={log_lp / log_samples:.3f} wdl={log_lv / log_samples:.3f} "
                        f"Top-1={100.0 * log_top1 / log_samples:5.2f}% | "
                        f"lr={get_lr(global_step):.1e} | {pos_s:,.0f} поз/с | ETA {fmt_time(eta)}"
                    )
                    log_lp = log_lv = 0.0
                    log_top1 = log_samples = 0

                # Промежуточный тест каждые --eval-every шагов
                if stepped and args.eval_every > 0 and (global_step % args.eval_every == 0) and (b_idx + 1) < num_batches:
                    train_m = {
                        "policy_loss": win_lp / max(1, win_samples),
                        "value_loss": win_lv / max(1, win_samples),
                        "top1": 100.0 * win_top1 / max(1, win_samples),
                    }
                    test_m = evaluate(model, boards, moves, values, train_n, fast_val_end, args.batch_size * 2, device, use_amp)
                    is_best = test_m["policy_loss"] < best_val_loss
                    if is_best:
                        best_val_loss = test_m["policy_loss"]
                        save_ckpt(out_dir / "best.pt", epoch, global_step, test_m)

                    print_eval_box(
                        f"ПРОМЕЖУТОЧНЫЙ ТЕСТ | Эпоха {epoch}, шаг {global_step}",
                        train_m, test_m, model.n_loops, is_best
                    )
                    csv_writer.writerow([
                        epoch, global_step, "mid",
                        f"{train_m['policy_loss']:.4f}", f"{train_m['value_loss']:.4f}", f"{train_m['top1']:.2f}",
                        f"{test_m['policy_loss']:.4f}", f"{test_m['value_loss']:.4f}",
                        f"{test_m['top1_first']:.2f}", f"{test_m['top1']:.2f}", f"{test_m['top3']:.2f}",
                        f"{test_m['wdl_acc']:.2f}", f"{test_m['tactics']}/{test_m['tactics_total']}",
                        f"{test_m['raw_legal']:.1f}", test_m["raw_elo"], test_m["mcts_elo"],
                    ])
                    csv_file.flush()

                    # Сбрасываем окно train и возвращаем модель в режим обучения
                    win_lp = win_lv = 0.0
                    win_top1 = win_samples = 0
                    model.train()

            # Полный тест в конце эпохи (на всех val_size позициях)
            train_m = {
                "policy_loss": win_lp / max(1, win_samples),
                "value_loss": win_lv / max(1, win_samples),
                "top1": 100.0 * win_top1 / max(1, win_samples),
            }
            test_m = evaluate(model, boards, moves, values, train_n, N, args.batch_size * 2, device, use_amp)
            is_best = test_m["policy_loss"] < best_val_loss
            if is_best:
                best_val_loss = test_m["policy_loss"]
                save_ckpt(out_dir / "best.pt", epoch, global_step, test_m)
            save_ckpt(out_dir / f"epoch_{epoch}.pt", epoch, global_step, test_m)

            print_eval_box(
                f"ИТОГ ЭПОХИ {epoch} (полный тест на {val_size:,} позициях)",
                train_m, test_m, model.n_loops, is_best
            )
            csv_writer.writerow([
                epoch, global_step, "epoch",
                f"{train_m['policy_loss']:.4f}", f"{train_m['value_loss']:.4f}", f"{train_m['top1']:.2f}",
                f"{test_m['policy_loss']:.4f}", f"{test_m['value_loss']:.4f}",
                f"{test_m['top1_first']:.2f}", f"{test_m['top1']:.2f}", f"{test_m['top3']:.2f}",
                f"{test_m['wdl_acc']:.2f}", f"{test_m['tactics']}/{test_m['tactics_total']}",
                f"{test_m['raw_legal']:.1f}", test_m["raw_elo"], test_m["mcts_elo"],
            ])
            csv_file.flush()

    except KeyboardInterrupt:
        print(f"\n{YELLOW}Обучение прервано вручную — сохраняю checkpoints/interrupted.pt...{RESET}")
        torch.save({
            "epoch": epoch,
            "step": global_step,
            "preset": args.preset,
            "config": model.config,
            "model": model.state_dict(),
            "dataset_meta": meta,
        }, out_dir / "interrupted.pt")
    finally:
        csv_file.close()


if __name__ == "__main__":
    main()