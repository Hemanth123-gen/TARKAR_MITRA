"""Prediction interface."""
from app.agents.prediction.delay_risk import Risk, estimate
from app.agents.prediction.recurrence import count_recent

__all__ = ["Risk", "count_recent", "estimate"]
