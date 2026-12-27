import argparse
from pathlib import Path

import torch

from model import ChessFormer


def export_model(ckpt_path: str, out_path: str, opset: int = 17):
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    raw_cfg = ckpt.get("config", {})
    cfg = {k: v for k, v in raw_cfg.items() if k not in ("arch_version", "use_checkpoint")}
    model = ChessFormer(**cfg)
    model.load_state_dict(ckpt["model"])
    model.eval()

    dummy_boards = torch.zeros((1, 65), dtype=torch.long)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    torch.onnx.export(
        model,
        (dummy_boards,),
        str(out),
        input_names=["boards"],
        output_names=["policy_logits", "wdl_logits"],
        # Batch dimension must stay dynamic: the Android engine runs batched MCTS.
        # Exporting with a fixed batch of 1 makes the exported Reshape constants reject batches > 1.
        dynamic_axes={
            "boards": {0: "batch"},
            "policy_logits": {0: "batch"},
            "wdl_logits": {0: "batch"},
        },
        opset_version=opset,
        dynamo=False,
    )
    print(f"Exported {ckpt_path} -> {out} ({out.stat().st_size / (1024 * 1024):.1f} MB)")


def main():
    ap = argparse.ArgumentParser(description="Export ChessFormer checkpoint to ONNX for Android")
    ap.add_argument("--ckpt", default="checkpoints/best.pt", help="Path to .pt checkpoint")
    ap.add_argument("--out", default="android/app/src/main/assets/chessformer.onnx", help="Output .onnx path")
    ap.add_argument("--opset", type=int, default=17)
    args = ap.parse_args()
    export_model(args.ckpt, args.out, args.opset)


if __name__ == "__main__":
    main()
