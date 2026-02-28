# WatchDog — Design Document

## Overview
A lightweight macOS tool that automatically pauses Netflix when you look away and resumes it when you look back. Built for multi-monitor setups. The user explicitly arms/disarms tracking via the Chrome extension — no magic assumptions about which monitor is which.

---

## Tech Stack
- **Python** — head tracking script
- **MediaPipe** — Face Mesh for head pose estimation
- **websockets** (Python library) — bidirectional WS server bridging tracker and browser
- **Chrome Extension** (Manifest V3) — UI for arm/disarm, controls Netflix video element
- **No Electron, no menu bar icon** — runs as a background Python process + Chrome extension only

---

## Arm/Disarm Model

Tracking is **off by default**. The user arms it from the Netflix tab when they're ready to watch.

1. User opens Netflix and starts playing
2. User clicks "Arm" in the extension (button on page or extension popup)
3. Extension sends `"arm"` over WebSocket to Python
4. Python records the current head pose as the **watching baseline**
5. Any significant deviation from baseline → pause; return to baseline → play
6. Extension shows a visual indicator (e.g. small dot) while armed
7. User clicks "Disarm" → extension sends `"disarm"` → Python stops tracking

This sidesteps the calibration problem: the user is naturally facing the Netflix screen at arm-time, so that pose becomes the implicit ground truth.

---

## WebSocket Protocol

**Python → Extension:**
| Message | Meaning |
|---------|---------|
| `"pause"` | Look-away debounce triggered, pause video |
| `"play"` | Look-back debounce triggered, resume video |

**Extension → Python:**
| Message | Meaning |
|---------|---------|
| `"arm"` | Start tracking, record current pose as baseline |
| `"disarm"` | Stop tracking, do not send pause/play |

---

## Head Pose Logic

- Use MediaPipe Face Mesh with `refine_landmarks=True`
- Derive **yaw** (horizontal) and **pitch** (vertical) angles from nose tip, chin, and eye corners
- Deviation from baseline yaw > `YAW_THRESHOLD` (default `25.0°`) = looking away
- `YAW_THRESHOLD` defined as a constant at top of `gaze.py` for easy tuning
- **1.5s debounce** before emitting pause (must look away continuously)
- **1.5s debounce** before emitting play (must look back continuously)
- **No face detected** for > 3s grace period = treat as looking away
- Tracking only runs when armed; no-op otherwise

---

## Project Structure
```
watchdog/
├── tracker/
│   ├── main.py          # entry point, starts WS server + tracking loop
│   ├── gaze.py          # MediaPipe head pose logic + arm/disarm state
│   └── server.py        # bidirectional WebSocket server + broadcast
├── extension/
│   ├── manifest.json    # Chrome MV3 manifest
│   └── content.js       # arm/disarm UI, WS client, controls video element
├── design.md
├── requirements.txt
└── .gitignore
```

---

## File Responsibilities

### `gaze.py`
- Constants: `YAW_THRESHOLD`, debounce durations, no-face grace period
- `calibrate(landmarks)` — records baseline pose from current frame
- `process_frame(frame) -> Optional[str]` — returns `"pause"`, `"play"`, or `None`
- Internally tracks armed state, baseline, debounce timers

### `server.py`
- Async WS server on `localhost:8765`
- Maintains set of connected clients
- `broadcast(message)` — sends to all clients
- Parses incoming messages (`"arm"`, `"disarm"`) and delegates to `gaze.py`
- Handles disconnects gracefully

### `main.py`
- Starts WS server as background asyncio task
- Opens webcam via `cv2.VideoCapture(0)`
- Runs MediaPipe tracking loop
- Calls `process_frame()` per frame, calls `broadcast()` only on state transitions

### `content.js`
- Connects to `ws://localhost:8765` on page load
- Reconnect loop with exponential backoff
- Renders Arm/Disarm button on Netflix page + armed state indicator
- Sends `"arm"` / `"disarm"` to Python on button click
- On `"pause"`: `video.pause()`, on `"play"`: `video.play()`
- Only acts if video element exists

### `manifest.json`
- Manifest V3
- Content script matches `https://www.netflix.com/*`

---

## Build Phases

| Phase | What |
|-------|------|
| 1 | Project scaffold — structure, requirements.txt, .gitignore ✅ |
| 2 | `gaze.py` — MediaPipe, angle calc, debounce, arm/disarm, baseline |
| 3 | `server.py` — async WS server, bidirectional message handling |
| 4 | `main.py` — webcam loop, ties gaze + server together |
| 5 | Chrome extension — arm/disarm UI, WS client, video control |
| 6 | Integration testing |
| 7 | README |

---

## Setup
1. `python3 -m venv .venv && source .venv/bin/activate`
2. `pip install -r requirements.txt`
3. Load `extension/` as unpacked extension in Chrome (Developer Mode at `chrome://extensions`)
4. Run `python3 tracker/main.py`
5. Open Netflix, play something, click **Arm** in the extension

> **macOS note:** Python will prompt for camera permissions on first run.

---

## TODOs (nice-to-haves, not implemented)
- Debug mode showing webcam feed with angles and baseline overlaid
- Config file or CLI args for sensitivity / thresholds
- Pitch support for vertically stacked monitor setups
- Support YouTube/Hulu via expanded `matches` in manifest
- MIT License
