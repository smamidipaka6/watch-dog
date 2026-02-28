import time
from typing import Optional
import mediapipe as mp
import numpy as np

# --- Tunable constants ---
YAW_THRESHOLD = 25.0        # degrees off baseline before triggering pause
DEBOUNCE_AWAY = 1.5         # seconds of continuous looking-away before pause
DEBOUNCE_BACK = 1.5         # seconds of continuous looking-back before play
NO_FACE_GRACE = 3.0         # seconds of no face detected before treating as away

# MediaPipe landmark indices
NOSE_TIP = 1
CHIN = 152
LEFT_EYE_OUTER = 33
RIGHT_EYE_OUTER = 263

mp_face_mesh = mp.solutions.face_mesh
face_mesh = mp_face_mesh.FaceMesh(
    refine_landmarks=True,
    max_num_faces=1,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5,
)

# --- Internal state ---
_armed = False
_baseline_yaw: Optional[float] = None

# Debounce state
_currently_away = False          # last emitted state
_away_since: Optional[float] = None   # when continuous away started
_back_since: Optional[float] = None   # when continuous back started
_no_face_since: Optional[float] = None


def _compute_yaw(landmarks, img_w: int, img_h: int) -> float:
    """Estimate yaw angle in degrees from facial landmarks."""
    def pt(idx):
        lm = landmarks[idx]
        return np.array([lm.x * img_w, lm.y * img_h])

    nose = pt(NOSE_TIP)
    left_eye = pt(LEFT_EYE_OUTER)
    right_eye = pt(RIGHT_EYE_OUTER)

    eye_center = (left_eye + right_eye) / 2.0
    eye_span = np.linalg.norm(right_eye - left_eye)

    if eye_span < 1e-6:
        return 0.0

    # Horizontal offset of nose from eye midpoint, normalised by eye span
    offset = nose[0] - eye_center[0]
    # Map to degrees: at full eye-span offset ≈ ~45°
    yaw = np.degrees(np.arctan2(offset, eye_span * 0.8))
    return yaw


def arm(frame) -> None:
    """Arm tracking and record current head pose as baseline."""
    global _armed, _baseline_yaw, _currently_away
    global _away_since, _back_since, _no_face_since

    h, w = frame.shape[:2]
    rgb = frame[:, :, ::-1]
    result = face_mesh.process(rgb)

    if result.multi_face_landmarks:
        landmarks = result.multi_face_landmarks[0].landmark
        _baseline_yaw = _compute_yaw(landmarks, w, h)
    else:
        _baseline_yaw = 0.0  # fallback: treat straight-ahead as baseline

    _armed = True
    _currently_away = False
    _away_since = None
    _back_since = None
    _no_face_since = None


def disarm() -> None:
    """Disarm tracking."""
    global _armed, _baseline_yaw
    _armed = False
    _baseline_yaw = None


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
    rgb = frame[:, :, ::-1]
    result = face_mesh.process(rgb)

    now = time.monotonic()

    if not result.multi_face_landmarks:
        # No face detected — start or continue grace period
        if _no_face_since is None:
            _no_face_since = now
        _back_since = None

        if now - _no_face_since >= NO_FACE_GRACE and not _currently_away:
            _currently_away = True
            return "pause"
        return None

    # Face detected — reset no-face timer
    _no_face_since = None
    landmarks = result.multi_face_landmarks[0].landmark
    yaw = _compute_yaw(landmarks, w, h)
    deviation = abs(yaw - (_baseline_yaw or 0.0))
    looking_away = deviation > YAW_THRESHOLD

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
