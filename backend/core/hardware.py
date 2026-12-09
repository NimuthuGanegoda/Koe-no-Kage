"""Hardware capability probing for Koe-no-Kage with zero hard ML dependencies."""

from __future__ import annotations

import logging
import platform
from pathlib import Path

try:
    import cpuinfo
except ImportError:
    cpuinfo = None

try:
    import torch
except ImportError:
    torch = None

try:
    from openvino.runtime import Core

    OPENVINO_AVAILABLE = True
except ImportError:
    Core = None
    OPENVINO_AVAILABLE = False

logger = logging.getLogger(__name__)


def _cpu_flags() -> list[str]:
    if cpuinfo is not None:
        try:
            info = cpuinfo.get_cpu_info()
            return [str(flag).lower() for flag in info.get("flags", [])]
        except Exception as exc:
            logger.debug("py-cpuinfo probe skipped: %s", exc)

    proc_cpuinfo = Path("/proc/cpuinfo")
    if proc_cpuinfo.exists():
        try:
            for line in proc_cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.lower().startswith("flags"):
                    _, _, raw_flags = line.partition(":")
                    return [flag.strip().lower() for flag in raw_flags.split() if flag.strip()]
        except OSError:
            pass
    return []


class HardwareDetector:
    def __init__(self) -> None:
        self.device_priority: list[str] = []
        self.modern_cpu = False
        self._detect_hardware()

    def _detect_hardware(self) -> None:
        # 1. Check CUDA / ROCm / Apple Silicon when PyTorch is available
        if torch is not None:
            if torch.cuda.is_available():
                if hasattr(torch.version, "hip") and torch.version.hip:
                    logger.info("ROCm (AMD GPU) detected.")
                    self.device_priority.append("rocm")
                else:
                    logger.info("CUDA (NVIDIA GPU) detected.")
                    self.device_priority.append("cuda")

            if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                logger.info("Apple Silicon (Metal Performance Shaders) detected.")
                self.device_priority.append("mps")

        # 2. Check OpenVINO (Intel NPU / GPU / CPU)
        if OPENVINO_AVAILABLE and Core is not None:
            try:
                core = Core()
                devices = core.available_devices
                logger.info("OpenVINO devices: %s", devices)
                if "NPU" in devices:
                    self.device_priority.append("openvino_npu")
                if "GPU" in devices:
                    self.device_priority.append("openvino_gpu")
                self.device_priority.append("openvino_cpu")
            except Exception as exc:
                logger.warning("Failed to initialize OpenVINO Core: %s", exc)

        # 3. CPU instruction set / architecture fallback
        flags = _cpu_flags()
        arch = platform.machine().lower()

        if "avx2" in flags or "arm64" in arch or "aarch64" in arch:
            logger.info("Modern CPU architecture detected (%s).", arch)
            self.modern_cpu = True
            self.device_priority.append("cpu_modern")
        else:
            logger.info("Using Lite Compatibility CPU profile (%s).", arch)
            self.modern_cpu = False
            self.device_priority.append("cpu_legacy")

    def get_best_backend(self) -> str:
        if "openvino_npu" in self.device_priority:
            return "openvino"
        if "cuda" in self.device_priority:
            return "cuda"
        if "rocm" in self.device_priority:
            return "rocm"
        if "mps" in self.device_priority:
            return "mps"
        if any(ov in self.device_priority for ov in ("openvino_gpu", "openvino_cpu")):
            return "openvino"
        if "cpu_legacy" in self.device_priority:
            return "cpu_legacy"
        return "cpu"

    def get_openvino_device(self) -> str:
        if "openvino_npu" in self.device_priority:
            return "NPU"
        if "openvino_gpu" in self.device_priority:
            return "GPU"
        return "CPU"

    def get_hardware_config(self) -> dict:
        return {
            "backend": self.get_best_backend(),
            "openvino_device": self.get_openvino_device(),
            "modern_cpu": self.modern_cpu,
            "priority_list": list(self.device_priority),
            "openvino_available": OPENVINO_AVAILABLE,
            "torch_available": torch is not None,
        }


if __name__ == "__main__":
    detector = HardwareDetector()
    print("Hardware Config:", detector.get_hardware_config())
