from django.conf import settings
from .classifier import FIMClassifier

_classifier: FIMClassifier | None = None


def get_classifier() -> FIMClassifier:
    global _classifier
    if _classifier is None:
        _classifier = FIMClassifier(str(settings.ML_MODEL_PATH))
    return _classifier
