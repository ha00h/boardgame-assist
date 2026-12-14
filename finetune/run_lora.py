#!/opt/homebrew/anaconda3/bin/python
"""Anaconda MPICH 충돌을 피해 MLX single-node(ring)로 mlx_lm.lora를 실행하는 래퍼.

사용:
    /opt/homebrew/anaconda3/bin/python finetune/run_lora.py --config finetune/configs/qwen35_4b_lora.yaml
"""
import sys
import mlx.core as mx
import mlx.nn.utils as nn_utils

# Anaconda에 설치된 MPICH와 MLX(Open MPI 요구) 충돌 방지: 단일 노드 ring 백엔드 고정
_orig_init = mx.distributed.init
_world = _orig_init(strict=False, backend="ring")


def _ring_init(strict: bool = False, backend: str = "ring"):
    return _world


def _single_all_sum(x, *, group=None, stream=None):
    return x


def _single_average_gradients(gradients, group=None, all_reduce_size=32 * 1024**2, communication_type=None):
    return gradients


mx.distributed.init = _ring_init
mx.distributed.all_sum = _single_all_sum
nn_utils.average_gradients = _single_average_gradients
# 16GB 통합 메모리에서 Metal 캐시 과점유로 인한 OOM 방지
mx.set_cache_limit(128 * 1024 * 1024)

from mlx_lm.lora import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
