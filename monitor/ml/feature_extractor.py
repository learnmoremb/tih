import hashlib
import math
import os
import stat
import time
from collections import Counter
from pathlib import Path

# Extensions strongly associated with execution / scripts
SUSPICIOUS_EXTENSIONS = {
    '.exe', '.dll', '.bat', '.cmd', '.ps1', '.vbs', '.js',
    '.scr', '.pif', '.com', '.msi', '.hta', '.wsf', '.lnk',
}

DOCUMENT_EXTENSIONS = {'.pdf', '.docx', '.xlsx', '.pptx', '.doc', '.xls'}


def compute_sha256(file_path: str) -> str:
    h = hashlib.sha256()
    try:
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(65536), b''):
                h.update(chunk)
    except (OSError, PermissionError):
        return ''
    return h.hexdigest()


def compute_entropy(file_path: str, sample_bytes: int = 65536) -> float:
    """Shannon entropy of the first sample_bytes of the file (0–8 scale)."""
    try:
        with open(file_path, 'rb') as f:
            data = f.read(sample_bytes)
    except (OSError, PermissionError):
        return 0.0
    if not data:
        return 0.0
    counts = Counter(data)
    total = len(data)
    entropy = -sum((c / total) * math.log2(c / total) for c in counts.values())
    return round(entropy, 4)


def extract_features(file_path: str, event_type: str = 'modified') -> dict:
    """
    Extract a flat feature dict for the Random Forest classifier.
    All features are numeric; categoricals are one-hot encoded inline.
    """
    path = Path(file_path)
    features = {
        # Event-level
        'event_created': int(event_type == 'created'),
        'event_modified': int(event_type == 'modified'),
        'event_deleted': int(event_type == 'deleted'),
        'event_moved': int(event_type == 'moved'),
        # Extension
        'ext_suspicious': int(path.suffix.lower() in SUSPICIOUS_EXTENSIONS),
        'ext_document': int(path.suffix.lower() in DOCUMENT_EXTENSIONS),
        # Path heuristics
        'in_system32': int('system32' in file_path.lower()),
        'in_temp': int(
            'temp' in file_path.lower() or 'tmp' in file_path.lower()
        ),
        'in_appdata': int('appdata' in file_path.lower()),
        'in_startup': int('startup' in file_path.lower()),
        'path_depth': len(path.parts),
        'filename_length': len(path.name),
        'has_double_extension': int(len(path.suffixes) > 1),
        # Defaults (overwritten below if file accessible)
        'file_size_kb': 0.0,
        'entropy': 0.0,
        'is_hidden': 0,
        'is_readonly': 0,
        'is_executable': 0,
        'modified_recently': 0,  # within last 60 s
        'size_changed': 0,       # set externally when comparing with baseline
        'hash_changed': 0,       # set externally
        'owner_changed': 0,      # set externally
        'permission_changed': 0, # set externally
    }

    try:
        st = os.stat(file_path)
        features['file_size_kb'] = round(st.st_size / 1024, 2)
        features['is_hidden'] = int(
            bool(st.st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)  # type: ignore[attr-defined]
            if hasattr(st, 'st_file_attributes') else path.name.startswith('.')
        )
        features['is_readonly'] = int(not os.access(file_path, os.W_OK))
        features['is_executable'] = int(os.access(file_path, os.X_OK))
        features['modified_recently'] = int(time.time() - st.st_mtime < 60)
        features['entropy'] = compute_entropy(file_path)
    except (OSError, PermissionError):
        pass

    return features


def diff_with_baseline(features: dict, baseline) -> dict:
    """Annotate comparison flags against a FileBaseline instance."""
    if baseline is None:
        return features
    features['size_changed'] = int(
        features['file_size_kb'] * 1024 != baseline.file_size
    )
    features['hash_changed'] = int(
        bool(features.get('sha256')) and features.get('sha256') != baseline.sha256_hash
    )
    features['entropy_delta'] = round(
        abs(features['entropy'] - baseline.entropy), 4
    )
    return features
