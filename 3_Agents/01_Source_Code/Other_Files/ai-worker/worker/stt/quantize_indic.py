"""Make the int8 copy of the IndicConformer encoder once (fp32 2.4 GB -> int8 ~0.6 GB, 2-3x faster on CPU).

    python -m worker.stt.quantize_indic        (from the ai-worker folder; needs the `onnx` package)
Writes <hf-cache>/models--ai4bharat--indic-conformer-600m-multilingual/indic_encoder_int8.onnx
"""
from __future__ import annotations

import time

from onnxruntime.quantization import QuantType, quantize_dynamic

from worker.stt.indic_conformer import int8_encoder_path, snapshot_dir


def main() -> None:
    src = snapshot_dir() / "assets" / "encoder.onnx"
    dst = int8_encoder_path(snapshot_dir())
    t = time.perf_counter()
    quantize_dynamic(str(src), str(dst), weight_type=QuantType.QInt8)
    print(f"int8 encoder written: {dst} ({dst.stat().st_size / 1e6:.0f} MB, {time.perf_counter() - t:.0f} s)")


if __name__ == "__main__":
    main()
