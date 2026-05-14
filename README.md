# FIM Monitor — Django File Integrity Monitoring System

Real-time file integrity monitoring for **Windows** using Random Forest classification, automated triage, and multi-channel alerting.

---

## Architecture

```
Windows OS
  └─ watchdog (ReadDirectoryChangesW)   ← native Win32 API, zero polling
       └─ Django Signal
            └─ Celery Task (async)
                 ├─ Feature Extractor   (metadata + entropy + heuristics)
                 ├─ Random Forest       (scikit-learn, retrained on labelled data)
                 ├─ FileEvent (DB)
                 ├─ Alert (DB)          ← only for malicious / high-severity
                 ├─ Email notification  (SMTP, HTML + plaintext)
                 ├─ JSON log            (JSONL append, one record per event)
                 └─ WebSocket push      (Django Channels → live dashboard)

Periodic Tasks (Celery Beat)
  ├─ Full integrity scan (every 5 min by default)
  └─ RF model retrain   (on-demand or scheduled)
```

---

## Quick Start (Windows)

### 1. Prerequisites

- Python 3.11+ (from python.org, add to PATH)
- Redis for Windows — use [Memurai](https://www.memurai.com/) or WSL2 Redis
- Run all commands **as Administrator** for access to System32 etc.

### 2. One-time setup

```bat
setup_windows.bat
```

This creates the venv, installs all packages, runs migrations, and creates an admin user.

### 3. Configure

Edit `.env`:

```env
EMAIL_HOST_USER=your@gmail.com
EMAIL_HOST_PASSWORD=your_app_password
ALERT_RECIPIENTS=security@yourdomain.com
FIM_WATCHED_PATHS=C:\Users,C:\Windows\System32,C:\Program Files
```

### 4. Build baseline

```bat
venv\Scripts\python manage.py build_baseline
```

### 5. Start

```bat
start_windows.bat
```

Opens: http://localhost:8000

---

## How each objective is met

| Requirement | Implementation |
|---|---|
| Random Forest + file scan events | `monitor/ml/classifier.py` — 200-tree RF on 23 features extracted per event |
| Real-time file integrity tracking | `watchdog` with Win32 `ReadDirectoryChangesW` — sub-second latency |
| Heuristic + metadata analysis | `monitor/ml/feature_extractor.py` — entropy, extension, path heuristics, hash/size diff vs baseline |
| Email notifications | `monitor/notifications/email_notifier.py` — HTML + plaintext, sent per Alert |
| JSON logs | `monitor/notifications/json_logger.py` — append-only JSONL at `logs/fim_events.jsonl` |
| Reduce MTTD | Benign events auto-triaged immediately by Celery; only actionable alerts reach analysts |
| Live dashboard | Django Channels WebSocket pushes each event in real time |
| REST API | DRF ViewSets at `/api/` — events, alerts, baselines, scan reports, classifier control |

---

## REST API endpoints

| Method | URL | Description |
|---|---|---|
| GET | `/api/events/` | List all file events (filterable) |
| GET | `/api/events/stats/` | Summary counts by severity |
| POST | `/api/events/{id}/label/` | Submit ground-truth label for retraining |
| GET | `/api/alerts/` | Open alerts |
| POST | `/api/alerts/{id}/acknowledge/` | Acknowledge alert |
| POST | `/api/alerts/{id}/resolve/` | Resolve alert |
| POST | `/api/alerts/{id}/false_positive/` | Mark false positive + retrain signal |
| POST | `/api/scan-reports/trigger/` | Trigger immediate full scan |
| POST | `/api/classifier/retrain/` | Retrain RF on all labelled events |
| GET | `/api/classifier/feature_importances/` | RF feature importance scores |
| CRUD | `/api/watched-paths/` | Manage watched directories |
| CRUD | `/api/baselines/` | View / manage file baselines |

---

## Training the classifier

The system ships with a heuristic fallback that scores events before any labelled data exists. To train the Random Forest:

1. Let the system run and collect events.
2. Use `/api/events/{id}/label/` or the Django admin to mark events as malicious/benign.
3. Once ≥ 20 labelled events exist, POST to `/api/classifier/retrain/` — Celery retrains in the background.

Feature importances are visible at `/api/classifier/feature_importances/`.

---

## Project structure

```
fim_monitor/
├── fim_monitor/         Django project config + Celery app + ASGI
├── monitor/
│   ├── models.py        WatchedPath, FileBaseline, FileEvent, Alert, ScanReport
│   ├── ml/
│   │   ├── classifier.py        RandomForestClassifier wrapper
│   │   └── feature_extractor.py 23 numeric features per file event
│   ├── watchers/
│   │   └── file_watcher.py      watchdog Observer + Django signals
│   ├── notifications/
│   │   ├── email_notifier.py    SMTP alert emails
│   │   └── json_logger.py       JSONL append log
│   ├── tasks.py         Celery: process_file_event, scheduled_integrity_scan, retrain_classifier
│   ├── signals.py       Connects watchdog signals → Celery tasks
│   ├── websocket.py     Channels consumer + broadcast helper
│   ├── views.py         DRF ViewSets
│   ├── admin.py         Django admin with bulk triage actions
│   └── templates/       Dashboard, alerts, events, email HTML
├── setup_windows.bat    One-time Windows setup
├── start_windows.bat    Start all services
├── requirements.txt
└── .env.example
```
