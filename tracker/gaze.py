import time
import urllib.request
from pathlib import Path
from typing import Optional
import mediapipe as mp
import numpy as np

# --- Tunable constants ---
YAW_THRESHOLD = 25.0        # degrees off baseline before triggering pause
PITCH_THRESHOLD = 20.0      # degrees off baseline before triggering pause
DEBOUNCE_AWAY = 0.75        # seconds of continuous looking-away before pause
DEBOUNCE_BACK = 0.75        # seconds of continuous looking-back before play
NO_FACE_GRACE = 3.0         # seconds of no face detected before treating as away

# MediaPipe landmark indices (same as legacy Face Mesh)
NOSE_TIP = 1
LEFT_EYE_OUTER = 33
RIGHT_EYE_OUTER = 263
FOREHEAD = 10

# Model file — downloaded automatically on first run
_MODEL_PATH = Path(__file__).parent / "face_landmarker.task"
_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_landmarker/face_landmarker/float16/1/face_landmarker.task"
)

def _ensure_model() -> str:
    if not _MODEL_PATH.exists():
        print(f"[WatchDog] Downloading face landmarker model to {_MODEL_PATH} ...")
        urllib.request.urlretrieve(_MODEL_URL, _MODEL_PATH)
        print("[WatchDog] Model downloaded.")
    return str(_MODEL_PATH)

# --- Initialize FaceLandmarker (VIDEO mode = synchronous per-frame) ---
BaseOptions = mp.tasks.BaseOptions
FaceLandmarker = mp.tasks.vision.FaceLandmarker
FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
VisionRunningMode = mp.tasks.vision.RunningMode

_options = FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=_ensure_model()),
    running_mode=VisionRunningMode.VIDEO,
    num_faces=1,
)
_landmarker = FaceLandmarker.create_from_options(_options)
_frame_timestamp_ms = 0

# --- Internal state ---
_armed = False
_baseline_yaw: Optional[float] = None
_baseline_pitch: Optional[float] = None

_currently_away = False
_away_since: Optional[float] = None
_back_since: Optional[float] = None
_no_face_since: Optional[float] = None


def _detect(frame):
    """Run face landmarker on a BGR frame. Returns landmark list or None."""
    global _frame_timestamp_ms
    rgb = frame[:, :, ::-1]
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    _frame_timestamp_ms += 33  # ~30 FPS; just needs to be monotonically increasing
    result = _landmarker.detect_for_video(mp_image, _frame_timestamp_ms)
    if result.face_landmarks:
        return result.face_landmarks[0]
    return None


def _compute_pose(landmarks, img_w: int, img_h: int) -> tuple[float, float]:
    """Estimate yaw and pitch angles in degrees from facial landmarks."""
    def pt(idx):
        lm = landmarks[idx]
        return np.array([lm.x * img_w, lm.y * img_h])

    nose = pt(NOSE_TIP)
    left_eye = pt(LEFT_EYE_OUTER)
    right_eye = pt(RIGHT_EYE_OUTER)
    forehead = pt(FOREHEAD)

    eye_center = (left_eye + right_eye) / 2.0
    eye_span = np.linalg.norm(right_eye - left_eye)

    if eye_span < 1e-6:
        return 0.0, 0.0

    # Yaw: horizontal nose offset relative to eye center
    offset_x = nose[0] - eye_center[0]
    yaw = np.degrees(np.arctan2(offset_x, eye_span * 0.8))

    # Pitch: vertical nose offset relative to forehead-eye midpoint
    face_height = np.linalg.norm(forehead - nose)
    if face_height < 1e-6:
        return yaw, 0.0
    offset_y = nose[1] - eye_center[1]
    # Normalize by face height so it's scale-independent
    pitch = np.degrees(np.arctan2(offset_y, face_height * 0.8))

    return yaw, pitch


def arm(frame) -> None:
    """Arm tracking and record current head pose as baseline."""
    global _armed, _baseline_yaw, _baseline_pitch, _currently_away
    global _away_since, _back_since, _no_face_since

    h, w = frame.shape[:2]
    landmarks = _detect(frame)

    if landmarks:
        _baseline_yaw, _baseline_pitch = _compute_pose(landmarks, w, h)
    else:
        _baseline_yaw = 0.0
        _baseline_pitch = 0.0

    _armed = True
    _currently_away = False
    _away_since = None
    _back_since = None
    _no_face_since = None


def disarm() -> None:
    """Disarm tracking."""
    global _armed, _baseline_yaw, _baseline_pitch
    _armed = False
    _baseline_yaw = None
    _baseline_pitch = None


def is_armed() -> bool:
    return _armed


def process_frame(frame) -> Optional[str]:
    """
    Process a webcam frame. Returns:
      "pause"  — user just looked away (debounce elapsed)
      "play"   — user just looked back (debounce elapsed)
      None     — no state change
    """
    global _currently_away, _away_since, _back_since, _no_face_since

    if not _armed:
        return None

    h, w = frame.shape[:2]
    landmarks = _detect(frame)
    now = time.monotonic()

    if landmarks is None:
        if _no_face_since is None:
            _no_face_since = now
        _back_since = None
        if now - _no_face_since >= NO_FACE_GRACE and not _currently_away:
            _currently_away = True
            return "pause"
        return None

    _no_face_since = None
    yaw, pitch = _compute_pose(landmarks, w, h)
    yaw_deviation = abs(yaw - (_baseline_yaw or 0.0))
    pitch_deviation = abs(pitch - (_baseline_pitch or 0.0))
    looking_away = yaw_deviation > YAW_THRESHOLD or pitch_deviation > PITCH_THRESHOLD

    if looking_away:
        _back_since = None
        if _away_since is None:
            _away_since = now
        if not _currently_away and (now - _away_since) >= DEBOUNCE_AWAY:
            _currently_away = True
            return "pause"
    else:
        _away_since = None
        if _back_since is None:
            _back_since = now
        if _currently_away and (now - _back_since) >= DEBOUNCE_BACK:
            _currently_away = False
            return "play"

    return None
