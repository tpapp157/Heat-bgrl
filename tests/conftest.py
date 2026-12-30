"""Shared test setup: the GPU is hidden and CPU threads are capped, because a
training run may be using both.

CUDA_VISIBLE_DEVICES must be "-1", not "": on Windows an empty value deletes the
variable. It is set before anything can import torch.
"""

import os

os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_var] = "4"


def pytest_configure(config):
    try:
        import torch
    except ImportError:
        return
    torch.set_num_threads(4)
    assert not torch.cuda.is_available(), "CPU guard failed: CUDA is visible"
