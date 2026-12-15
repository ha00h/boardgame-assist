"""성향 프리셋별 가상 사용자 시뮬레이션 비교."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from user_simulation import main  # noqa: E402

PRESETS = ["balanced", "runner", "aggressor", "tactician", "chaotic"]
SEEDS = [20261215, 42, 7]

if __name__ == "__main__":
    results = []
    for preset in PRESETS:
        for seed in SEEDS:
            r = main(personality=preset, seed=seed)
            results.append({
                "personality": preset,
                "seed": seed,
                "winner": r["winner"],
                "final_round": r["final_round"],
                "tokens": r["rounds"][-1]["tokens"] if r["rounds"] else 0,
            })
            print(results[-1], flush=True)
    print(json.dumps(results, ensure_ascii=False))
