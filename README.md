# 🐋 OrcaWatch

**A web UI for detecting killer whale calls in NOAA passive acoustic recordings using orcAI.**

Browse the [NOAA passive bioacoustic GCS bucket](https://console.cloud.google.com/storage/browser/noaa-passive-bioacoustic), select audio files, run [orcAI](https://github.com/ethz-tb/orcAI) detections on demand, review results, and map hydrophone deployments — all from a browser.

> **Citation**: Bonhoeffer et al. 2025. "orcAI: A Machine Learning Tool to Detect and Classify Acoustic Signals of Killer Whales in Audio Recordings." *Marine Mammal Science* 42(1):e70083. https://doi.org/10.1111/mms.70083

---

## Features

- **GCS file browser** — navigate the NOAA passive bioacoustic bucket by station, date, and file
- **Detection pipeline** — FLAC→WAV conversion (48 kHz, per paper §2.2.1) → `orcai predict --channel 1` → duration filtering → structured results
- **Live log streaming** — watch orcAI run in real time via WebSocket
- **Detection timeline** — visual overview of all detections with call-type color coding
- **Expert review tab** — play each audio snippet (detection ± 2s context), confirm/reject/mark unsure
- **Confirmed export** — download Audacity-compatible `.txt` with only expert-confirmed detections
- **Deployment map** — Leaflet map showing hydrophone locations for all completed jobs
- **Persistent job storage** — SQLite database survives server restarts

---

## Methodological notes

This tool implements the orcAI prediction pipeline as described in Bonhoeffer et al. 2025:

| Paper specification | Our implementation |
|---|---|
| Resample to 48 kHz (§2.2.1) | `ffmpeg -ar 48000` before orcAI |
| Channel 1 selection (§2.1.2) | `orcai predict --channel 1` |
| Default threshold 0.5 (§2.3.3) | orcAI default (unchanged) |
| Audacity `.txt` output (§2.3.3) | Parsed and displayed; downloadable |
| Expert review workflow (§3.3) | Review tab with confirm/reject/unsure |

**Known limitation**: The bundled `orcai-isl-v1` model was trained exclusively on Icelandic herring-feeding killer whales. Accuracy on other populations is unknown. Expert review of all detections is strongly recommended, especially for recordings from outside the North Atlantic.

---

## Architecture

```
NOAA GCS Bucket (noaa-passive-bioacoustic, public)
        │  anonymous access
        ▼
┌─────────────────────────────────────────────────────┐
│  FastAPI Backend  (Python 3.11)                     │
│  ├── GCS Browser      list / browse / download      │
│  ├── orcAI Runner     ffmpeg → predict → filter     │
│  ├── Job Manager      SQLite persistence            │
│  ├── Snippet server   ffmpeg clip → audio stream    │
│  └── Static files     serves frontend/              │
└─────────────────────────────────────────────────────┘
        │  REST + WebSocket
        ▼
┌─────────────────────────────────────────────────────┐
│  HTML Frontend  (single-page, no framework)         │
│  ├── File Browser     GCS navigation                │
│  ├── Detections tab   timeline + annotation table   │
│  ├── Live Logs tab    WebSocket log stream          │
│  ├── Review tab       snippet playback + verdicts   │
│  ├── Map tab          Leaflet deployment map        │
│  └── All Jobs tab     history + status              │
└─────────────────────────────────────────────────────┘
```

---

## Quick start — local (Windows)

### Prerequisites

- Python 3.11 — check **Add to PATH** during install
- uv: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- ffmpeg: download essentials build, extract, add `\bin` to PATH
- orcAI: `uv tool install git+https://github.com/ethz-tb/orcAI.git --python 3.11`

### Run

```powershell
cd orca-detector
pip install -r backend\requirements.txt
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8080 --reload
```

Open **http://localhost:8080**

---

## Deploy to GCP VM (recommended for team use)

```bash
chmod +x scripts/deploy-gcp.sh
./scripts/deploy-gcp.sh --project YOUR_GCP_PROJECT --zone us-central1-a
```

Colleagues access the tool at `http://VM_IP:8080` — no local installation needed.
Use `us-central1` to co-locate with the NOAA bucket (free egress, fast downloads).

For access control, add [GCP Identity-Aware Proxy](https://cloud.google.com/iap/docs/enabling-compute-howto).

---

## Sharing via GitHub

```bash
# First time
git init && git add . && git commit -m "Initial commit"
gh repo create orcawatch --public --source=. --remote=origin --push

# Updates
git add . && git commit -m "describe changes" && git push

# Colleagues
git clone https://github.com/YOUR_USERNAME/orcawatch
```

---

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `GCS_BUCKET` | `noaa-passive-bioacoustic` | GCS bucket name |
| `TEMP_DIR` | System temp / `orca-detector` | Working directory for jobs |
| `ORCAI_BIN` | `C:\Users\jones\.local\bin\orcai.exe` | Path to orcai executable |
| `PORT` | `8080` | Server port |

---

## References

- [orcAI GitHub](https://github.com/ethz-tb/orcAI) · [Paper](https://doi.org/10.1111/mms.70083) · [Manuscript code](https://github.com/ethz-tb/orcai-ms-code)
- [NOAA Passive Acoustic Data](https://www.ncei.noaa.gov/products/passive-acoustic-data)
