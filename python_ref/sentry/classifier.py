from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence


class Classifier(ABC):
    """Common interface for classifiers used by the Sentry pipeline."""

    @abstractmethod
    def score(self, feature_vector: Sequence[float]) -> float:
        """Return the model's raw score for an ordered feature vector."""

    @abstractmethod
    def predict(self, feature_vector: Sequence[float]) -> bool:
        """Return the model's boolean prediction for an ordered feature vector."""
