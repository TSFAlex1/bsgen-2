import functools

import torch


@functools.lru_cache(None)
def cpu_bf16():
    """Half precision only pays off on CPUs that do it in hardware."""
    caps = torch.backends.cpu.get_cpu_capability() if hasattr(torch.backends, "cpu") else ""
    try:
        amx = torch.cpu._is_amx_tile_supported()
    except Exception:
        amx = False
    return bool(amx or "AMX" in caps)


def autocast(dev, on=True):
    kind = str(dev).split(":")[0]
    if kind == "cuda":
        return torch.autocast("cuda", torch.bfloat16, enabled=on)
    return torch.autocast("cpu", torch.bfloat16, enabled=on and cpu_bf16())
