import math
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.checkpoint import checkpoint

from chess_utils import MOVE_FROM, MOVE_TO, MOVE_PROMO


PRESETS = {
    # Быстрый тест (~7M, 6 слоёв x 2 круга = 12 эффективных)
    "small":     {"d_model": 256, "n_layers": 6, "n_heads": 8, "dropout": 0.08, "n_loops": 2, "use_checkpoint": False},
    # Оптимальный старт (~15M, 6 слоёв x 3 круга = 18 эффективных + Smolgen)
    "loop_base": {"d_model": 384, "n_layers": 6, "n_heads": 8, "dropout": 0.08, "n_loops": 3, "use_checkpoint": False},
    # Мощный (~26M, 6 слоёв x 3 круга = 18 эффективных, шире + checkpointing)
    "loop_pro":  {"d_model": 512, "n_layers": 6, "n_heads": 8, "dropout": 0.10, "n_loops": 3, "use_checkpoint": True},
    # Глубокий (~34M, 8 слоёв x 3 круга = 24 эффективных)
    "loop_deep": {"d_model": 512, "n_layers": 8, "n_heads": 8, "dropout": 0.10, "n_loops": 3, "use_checkpoint": True},
}


class RMSNorm(nn.Module):
    def __init__(self, dim: int, eps: float = 1e-6):
        super().__init__()
        self.eps = eps
        self.weight = nn.Parameter(torch.ones(dim))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        norm = x.float().pow(2).mean(-1, keepdim=True).add(self.eps).rsqrt()
        return (x.float() * norm).type_as(x) * self.weight


class SwiGLU(nn.Module):
    def __init__(self, dim: int, hidden_dim: int, dropout: float = 0.0):
        super().__init__()
        self.w12 = nn.Linear(dim, hidden_dim * 2, bias=False)
        self.w3 = nn.Linear(hidden_dim, dim, bias=False)
        self.drop = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        gate, up = self.w12(x).chunk(2, dim=-1)
        return self.drop(self.w3(F.silu(gate) * up))


class SmolgenTransformerBlock(nn.Module):
    def __init__(self, d_model: int, n_heads: int, smol_gen_dim: int = 128, dropout: float = 0.08):
        super().__init__()
        self.n_heads = n_heads
        self.head_dim = d_model // n_heads
        self.dropout = dropout
        self.smol_gen_dim = smol_gen_dim

        # Attention + QK-Norm для стабильности в глубоких петлях
        self.norm1 = RMSNorm(d_model)
        self.qkv = nn.Linear(d_model, d_model * 3, bias=False)
        self.q_norm = RMSNorm(self.head_dim)
        self.k_norm = RMSNorm(self.head_dim)
        self.proj = nn.Linear(d_model, d_model, bias=False)
        self.attn_drop = nn.Dropout(dropout)

        # Smolgen (LC0 BT4): динамический 64x64 bias внимания на основе всей доски
        smol_c = 24
        smol_hidden = 192
        self.smol_compress = nn.Linear(d_model, smol_c, bias=False)
        self.smol_fc1 = nn.Linear(64 * smol_c, smol_hidden, bias=False)
        self.smol_ln1 = RMSNorm(smol_hidden)
        self.smol_fc2 = nn.Linear(smol_hidden, n_heads * smol_gen_dim, bias=False)
        self.smol_ln2 = RMSNorm(n_heads * smol_gen_dim)

        # SwiGLU FFN (округляем скрытый слой до кратного 64 для скорости GPU)
        ffn_hidden = int(d_model * 8 / 3)
        ffn_hidden = ((ffn_hidden + 63) // 64) * 64
        self.norm2 = RMSNorm(d_model)
        self.mlp = SwiGLU(d_model, ffn_hidden, dropout)

    def forward(self, x: torch.Tensor, smol_gen_weight: torch.Tensor) -> torch.Tensor:
        B, L, D = x.shape
        h = self.norm1(x)

        # 1. Вычисляем динамическую матрицу связей 64x64 между клетками (Smolgen)
        sq = h[:, 1:, :]  # (B, 64, D)
        s = self.smol_compress(sq).reshape(B, -1)
        s = self.smol_ln1(F.silu(self.smol_fc1(s)))
        s = self.smol_ln2(F.silu(self.smol_fc2(s))).view(B, self.n_heads, self.smol_gen_dim)
        bias_64 = F.linear(s, smol_gen_weight).view(B, self.n_heads, 64, 64)
        # Нулевые строка/столбец для токена [STATE] на индексе 0
        attn_bias = F.pad(bias_64, (1, 0, 1, 0))

        # 2. Multi-Head Attention с QK-Norm и Smolgen-смещением
        qkv = self.qkv(h).view(B, L, 3, self.n_heads, self.head_dim)
        q, k, v = qkv.unbind(dim=2)
        q = self.q_norm(q.transpose(1, 2))
        k = self.k_norm(k.transpose(1, 2))
        v = v.transpose(1, 2)

        dp = self.dropout if self.training else 0.0
        out = F.scaled_dot_product_attention(
            q, k, v,
            attn_mask=attn_bias.to(q.dtype),
            dropout_p=dp,
        )
        out = out.transpose(1, 2).contiguous().view(B, L, D)
        x = x + self.attn_drop(self.proj(out))
        x = x + self.mlp(self.norm2(x))
        return x


class ChessFormer(nn.Module):
    def __init__(
        self,
        d_model=384,
        n_layers=6,
        n_heads=8,
        dropout=0.08,
        n_loops=3,
        use_checkpoint=False,
    ):
        super().__init__()
        self.config = {
            "d_model": d_model,
            "n_layers": n_layers,
            "n_heads": n_heads,
            "dropout": dropout,
            "n_loops": n_loops,
            "use_checkpoint": use_checkpoint,
            "arch_version": 2,
        }
        self.d_model = d_model
        self.n_loops = n_loops
        self.use_checkpoint = use_checkpoint

        # Эмбеддинги фигур (0..12) + 2D-координаты (клетка + вертикаль + горизонталь)
        self.piece_emb = nn.Embedding(13, d_model)
        self.square_emb = nn.Parameter(torch.randn(1, 64, d_model) * 0.02)
        self.rank_emb = nn.Parameter(torch.randn(1, 8, 1, d_model) * 0.02)
        self.file_emb = nn.Parameter(torch.randn(1, 1, 8, d_model) * 0.02)

        # Токен состояния [STATE] (рокировки + взятие на проходе)
        self.state_token = nn.Parameter(torch.randn(1, 1, d_model) * 0.02)
        self.castle_proj = nn.Linear(4, d_model)
        self.ep_emb = nn.Embedding(9, d_model)
        self.in_drop = nn.Dropout(dropout)

        # Петли мышления (Looped Transformer): шаг итерации + подмешивание исходной доски
        self.step_emb = nn.Parameter(torch.randn(max(8, n_loops), 1, 1, d_model) * 0.02)
        self.input_gate = nn.Parameter(torch.full((1, 1, d_model), 0.25))
        self.loop_norm = RMSNorm(d_model)

        # Общий генератор 64x64 для Smolgen (экономит память и переиспользуется всеми слоями)
        smol_gen_dim = 128
        self.smol_gen_weight = nn.Parameter(torch.randn(4096, smol_gen_dim) * 0.02)

        self.blocks = nn.ModuleList([
            SmolgenTransformerBlock(d_model, n_heads, smol_gen_dim=smol_gen_dim, dropout=dropout)
            for _ in range(n_layers)
        ])
        self.norm_f = RMSNorm(d_model)

        # Policy Head: билинейное внимание Откуда -> Куда + тип превращения
        self.policy_dim = min(256, d_model)
        self.policy_from = nn.Linear(d_model, self.policy_dim, bias=False)
        self.policy_to = nn.Linear(d_model, self.policy_dim, bias=False)
        self.promo_head = nn.Linear(d_model, 5)

        # WDL Value Head: 3 класса [Поражение, Ничья, Победа] вместо шумного MSE
        self.value_head = nn.Sequential(
            nn.Linear(d_model, d_model // 2),
            nn.SiLU(),
            nn.Linear(d_model // 2, 3),
        )

        self.register_buffer("move_from", torch.from_numpy(MOVE_FROM), persistent=False)
        self.register_buffer("move_to", torch.from_numpy(MOVE_TO), persistent=False)
        self.register_buffer("move_promo", torch.from_numpy(MOVE_PROMO), persistent=False)

        self.apply(self._init_weights)

    def _init_weights(self, m):
        if isinstance(m, nn.Linear):
            nn.init.normal_(m.weight, std=0.02)
            if m.bias is not None:
                nn.init.zeros_(m.bias)
        elif isinstance(m, nn.Embedding):
            nn.init.normal_(m.weight, std=0.02)

    def _compute_heads(self, x: torch.Tensor):
        h = self.norm_f(x)
        st_out = h[:, 0, :]
        sq_out = h[:, 1:, :]

        qf = self.policy_from(sq_out)
        kt = self.policy_to(sq_out)
        pair_logits = torch.matmul(qf, kt.transpose(-2, -1)) / math.sqrt(self.policy_dim)
        promo_logits = self.promo_head(sq_out)

        policy_logits = (
            pair_logits[:, self.move_from, self.move_to]
            + promo_logits[:, self.move_from, self.move_promo]
        )
        wdl_logits = self.value_head(st_out)  # (B, 3): [Loss, Draw, Win]
        return policy_logits, wdl_logits

    @staticmethod
    def wdl_to_value(wdl_logits: torch.Tensor) -> torch.Tensor:
        """Переводит логиты [Loss, Draw, Win] в ожидаемый результат [-1, +1]."""
        probs = F.softmax(wdl_logits, dim=-1)
        return probs[..., 2] - probs[..., 0]

    def forward(self, encoded_boards: torch.Tensor, loops: int = None, return_all_steps: bool = False):
        B = encoded_boards.shape[0]
        squares = encoded_boards[:, :64].long()
        meta = encoded_boards[:, 64].long()

        # 2D-позиционный эмбеддинг доски 8x8
        pos_2d = (self.rank_emb + self.file_emb).reshape(1, 64, self.d_model)
        sq_x = self.piece_emb(squares) + self.square_emb + pos_2d

        castles = torch.stack([
            (meta % 2),
            (meta // 2) % 2,
            (meta // 4) % 2,
            (meta // 8) % 2,
        ], dim=-1).float()
        ep_idx = (meta // 16).clamp(0, 8)
        st_x = self.state_token.expand(B, -1, -1) + (
            self.castle_proj(castles) + self.ep_emb(ep_idx)
        ).unsqueeze(1)

        x0 = self.in_drop(torch.cat([st_x, sq_x], dim=1))  # (B, 65, D)
        x = x0

        active_loops = self.n_loops if loops is None else loops
        max_step_idx = self.step_emb.shape[0] - 1
        all_outputs = []

        for step in range(active_loops):
            if step > 0:
                x = self.loop_norm(x + self.input_gate * x0)
            x = x + self.step_emb[min(step, max_step_idx)]
            for blk in self.blocks:
                if self.training and self.use_checkpoint:
                    x = checkpoint(blk, x, self.smol_gen_weight, use_reentrant=False)
                else:
                    x = blk(x, self.smol_gen_weight)
            if return_all_steps:
                all_outputs.append(self._compute_heads(x))

        if return_all_steps:
            return all_outputs
        return self._compute_heads(x)

    def count_params(self) -> int:
        return sum(p.numel() for p in self.parameters())