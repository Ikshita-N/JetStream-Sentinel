"""Score calibration interface.

Raw SLM confidences are NOT probabilities. Until a calibrator has been fitted and
validated on representative labelled data, scores are labelled
"uncalibrated_model_score". A Platt-scaling calibrator is provided; it can be fitted by
scripts/evaluate.py --fit-calibration. Fitting on the synthetic dataset demonstrates the
mechanism only; it does not validate calibration for real communications.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class Calibrator:
    name = "identity"
    calibrated = False
    score_label = "uncalibrated_model_score"

    def calibrate(self, category: str, raw: float) -> float:
        return raw

    def describe(self) -> Dict[str, object]:
        return {"name": self.name, "calibrated": self.calibrated, "score_label": self.score_label}


class IdentityCalibrator(Calibrator):
    pass


class PlattCalibrator(Calibrator):
    name = "platt"
    calibrated = True

    def __init__(self, params: Dict[str, Tuple[float, float]], fitted_on: str = "unknown"):
        self.params = params
        self.fitted_on = fitted_on
        self.score_label = f"platt_scaled (fitted on {fitted_on}; not validated for production)"

    def calibrate(self, category: str, raw: float) -> float:
        if category not in self.params:
            return raw
        a, b = self.params[category]
        return 1.0 / (1.0 + math.exp(-(a * raw + b)))

    @staticmethod
    def fit_one(scores: List[float], labels: List[int], iters: int = 3000, lr: float = 0.5) -> Tuple[float, float]:
        a, b = 1.0, 0.0
        n = max(len(scores), 1)
        for _ in range(iters):
            ga = gb = 0.0
            for x, y in zip(scores, labels):
                p = 1.0 / (1.0 + math.exp(-(a * x + b)))
                ga += (p - y) * x
                gb += p - y
            a -= lr * ga / n
            b -= lr * gb / n
        return round(a, 5), round(b, 5)

    @classmethod
    def fit(cls, data: Dict[str, Tuple[List[float], List[int]]], fitted_on: str) -> "PlattCalibrator":
        params = {}
        for cat, (xs, ys) in data.items():
            if len(set(ys)) == 2 and len(xs) >= 8:
                params[cat] = cls.fit_one(xs, ys)
        return cls(params, fitted_on)

    def save(self, path: str) -> None:
        Path(path).write_text(json.dumps({"type": "platt", "fitted_on": self.fitted_on, "params": self.params}, indent=2))

    def describe(self) -> Dict[str, object]:
        d = super().describe()
        d.update({"fitted_on": self.fitted_on, "categories": sorted(self.params)})
        return d


def load_calibrator(path: Optional[str]) -> Calibrator:
    if path and Path(path).exists():
        try:
            data = json.loads(Path(path).read_text())
            if data.get("type") == "platt":
                return PlattCalibrator({k: tuple(v) for k, v in data["params"].items()}, data.get("fitted_on", "unknown"))
        except Exception:
            pass
    return IdentityCalibrator()
