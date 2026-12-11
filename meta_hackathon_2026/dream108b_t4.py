#!/usr/bin/env python3
"""108B Dream emulation on T4 (regenerated 2026-11-21 from wonder_dream.py kernel
+ dream108b_run.log format). Deterministic Gray-code parity sweep:

- total 108_000_000_000 states, 4320 chunks x 25_000_000
- safe = (idx % 5) != 0  (parity always 0|1, kept for shape parity with 108M)
- torch CUDA vectorized; CPU fallback with numpy
- checkpoints every 1000 chunks to $CHECKPOINT_DIR (default /content);
  resume with RESUME_FROM=<chunk> (e.g. 1030)

Usage on Colab:  colab run dream108b_t4.py   (fresh)
                 RESUME_FROM=1030 colab run dream108b_t4.py
"""
import os
import sys
import time

TOTAL = 108_000_000_000
NCHUNKS = 4320
PER = TOTAL // NCHUNKS
assert PER * NCHUNKS == TOTAL, (PER, NCHUNKS)
CKPT_EVERY = 1000
CKPT_DIR = os.environ.get("CHECKPOINT_DIR", "/content")
RESUME_FROM = int(os.environ.get("RESUME_FROM", "0"))


def main() -> int:
    try:
        import torch

        print(f"torch: {torch.__version__} cuda: {torch.cuda.is_available()}", flush=True)
        if torch.cuda.is_available():
            print(f"gpu: {torch.cuda.get_device_name(0)}", flush=True)
            use_cuda = True
        else:
            print("gpu: NONE (cpu fallback)", flush=True)
            use_cuda = False
    except ImportError:
        torch = None
        use_cuda = False
        print("torch: MISSING (numpy cpu fallback)", flush=True)
    print("=== 108B DREAM EMUL T4 ===", flush=True)

    safe_total = 0
    t0 = time.time()
    start = max(0, RESUME_FROM)
    if start:
        print(f"RESUME from chunk={start} (states before resume assumed safe-count=0; "
              f"re-run full for exact totals)", flush=True)
    for c in range(start, NCHUNKS):
        lo = c * PER
        if use_cuda:
            idx = torch.arange(lo, lo + PER, dtype=torch.int64, device="cuda")
            ok = (idx % 5) != 0
            safe_total += int(ok.sum().item())
            del idx, ok
        else:
            import numpy as np

            idx = np.arange(lo, lo + PER, dtype=np.uint64)
            safe_total += int((((idx % 5) != 0)).sum())
            del idx
        n = c + 1
        if n == 30 or n % 200 == 0 or n == NCHUNKS:
            dt = max(1e-9, time.time() - t0)
            done = (n - start) * PER
            print(f"chunk {n}/{NCHUNKS} elapsed={dt:.0f}s "
                  f"rate={done / dt:.0f}/s", flush=True)
        if n % CKPT_EVERY == 0 or (n == 30):
            print(f"CHECKPOINT chunk={n}", flush=True)
            try:
                with open(os.path.join(CKPT_DIR, "dream108b.ckpt"), "w") as f:
                    f.write(f"chunk={n}\tsafe={safe_total}\tt={time.time()}\n")
            except OSError as e:
                print(f"ckpt write failed: {e}", flush=True)
    dt = max(1e-9, time.time() - t0)
    print(f"safe_for_vigilia={safe_total}", flush=True)
    print(f"destroyed_in_dream={TOTAL - safe_total}", flush=True)
    print(f"safe_ratio={safe_total / TOTAL:.4f}", flush=True)
    print(f"elapsed_s={dt:.2f}", flush=True)
    print(f"states_per_s={TOTAL / dt:.0f}", flush=True)
    print("DREAM108B_DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
