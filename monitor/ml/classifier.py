import logging
import os
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger('monitor')

FEATURE_ORDER = [
    'event_created', 'event_modified', 'event_deleted', 'event_moved',
    'ext_suspicious', 'ext_document',
    'in_system32', 'in_temp', 'in_appdata', 'in_startup',
    'path_depth', 'filename_length', 'has_double_extension',
    'file_size_kb', 'entropy',
    'is_hidden', 'is_readonly', 'is_executable', 'modified_recently',
    'size_changed', 'hash_changed', 'owner_changed', 'permission_changed',
]


class FIMClassifier:
    """
    Wraps a scikit-learn RandomForestClassifier.
    Persists to disk so the model survives restarts.
    """

    def __init__(self, model_path: str):
        self.model_path = Path(model_path)
        self.scaler_path = self.model_path.with_suffix('.scaler.joblib')
        self.clf: RandomForestClassifier | None = None
        self.scaler: StandardScaler | None = None
        self._load_or_init()

    def _load_or_init(self):
        if self.model_path.exists() and self.scaler_path.exists():
            self.clf = joblib.load(self.model_path)
            self.scaler = joblib.load(self.scaler_path)
            logger.info('Loaded RF model from %s', self.model_path)
        else:
            self.clf = RandomForestClassifier(
                n_estimators=200,
                max_depth=12,
                min_samples_split=5,
                class_weight='balanced',   # handles imbalanced alert data
                random_state=42,
                n_jobs=-1,
            )
            self.scaler = StandardScaler()
            logger.info('Initialized new RF model (not yet trained)')

    def _to_vector(self, features: dict) -> np.ndarray:
        return np.array([features.get(f, 0.0) for f in FEATURE_ORDER], dtype=float)

    def train(self, feature_dicts: list[dict], labels: list[int]):
        """
        Train on a list of feature dicts with binary labels (1 = malicious).
        Persists the model afterwards.
        """
        X = np.array([self._to_vector(f) for f in feature_dicts])
        y = np.array(labels)
        X_scaled = self.scaler.fit_transform(X)
        self.clf.fit(X_scaled, y)
        self._save()
        logger.info('RF model trained on %d samples', len(y))

    def predict(self, features: dict) -> tuple[bool, float]:
        """
        Returns (is_malicious, confidence).
        Falls back to heuristic scoring when model is untrained.
        """
        if not self._is_trained():
            return self._heuristic_fallback(features)

        vec = self._to_vector(features).reshape(1, -1)
        vec_scaled = self.scaler.transform(vec)
        proba = self.clf.predict_proba(vec_scaled)[0]
        malicious_idx = list(self.clf.classes_).index(1) if 1 in self.clf.classes_ else 1
        confidence = float(proba[malicious_idx])
        return confidence >= 0.5, round(confidence, 4)

    def _is_trained(self) -> bool:
        return self.model_path.exists() and hasattr(self.clf, 'estimators_')

    def _heuristic_fallback(self, features: dict) -> tuple[bool, float]:
        """
        Rule-based scoring used before any labelled data is available.
        Returns a pseudo-confidence derived from weighted risk factors.
        """
        score = 0.0
        score += features.get('ext_suspicious', 0) * 0.30
        score += features.get('in_temp', 0) * 0.15
        score += features.get('in_startup', 0) * 0.20
        score += features.get('hash_changed', 0) * 0.15
        score += features.get('entropy', 0) / 8.0 * 0.10   # high entropy → packed/encrypted
        score += features.get('has_double_extension', 0) * 0.10
        score = min(score, 1.0)
        return score >= 0.5, round(score, 4)

    def feature_importances(self) -> dict:
        if not self._is_trained():
            return {}
        importances = self.clf.feature_importances_
        return dict(sorted(
            zip(FEATURE_ORDER, importances),
            key=lambda x: x[1], reverse=True,
        ))

    def _save(self):
        self.model_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.clf, self.model_path)
        joblib.dump(self.scaler, self.scaler_path)
        logger.info('RF model saved to %s', self.model_path)
