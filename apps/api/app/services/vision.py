"""Computer Vision face detection, quality assessment, 512-D embedding extraction, and event-scoped vector matching."""

from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

import cv2
import numpy as np

from app.core.config import get_settings
from app.core.logging import logger


@dataclass
class DetectedFace:
    bbox: dict[str, int]  # {"x": int, "y": int, "w": int, "h": int}
    detection_confidence: float
    quality_score: float
    embedding: List[float]


def _nms_boxes(
    boxes: List[Tuple[int, int, int, int]], iou_thresh: float = 0.35
) -> List[Tuple[int, int, int, int]]:
    if not boxes:
        return []
    arr = np.array(boxes, dtype=np.float32)
    x1 = arr[:, 0]
    y1 = arr[:, 1]
    x2 = arr[:, 0] + arr[:, 2]
    y2 = arr[:, 1] + arr[:, 3]
    areas = arr[:, 2] * arr[:, 3]
    order = areas.argsort()[::-1]

    keep: List[Tuple[int, int, int, int]] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(tuple(int(v) for v in arr[i]))
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1)
        h = np.maximum(0.0, yy2 - yy1)
        inter = w * h
        iou = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
        inds = np.where(iou <= iou_thresh)[0]
        order = order[inds + 1]
    return keep


def _assess_face_quality(face_bgr: np.ndarray) -> float:
    gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    sharp_score = min(1.0, sharpness / 250.0)

    mean_lum = float(np.mean(gray))
    std_lum = float(np.std(gray))
    exposure_score = max(0.0, 1.0 - abs(mean_lum - 128.0) / 128.0)
    contrast_score = min(1.0, std_lum / 55.0)
    res_score = min(1.0, min(face_bgr.shape[0], face_bgr.shape[1]) / 120.0)

    quality = (
        0.4 * sharp_score + 0.25 * exposure_score + 0.2 * contrast_score + 0.15 * res_score
    )
    return round(float(max(0.05, min(0.99, quality))), 4)


def _extract_opencv_512_embedding(face_bgr: np.ndarray) -> List[float]:
    """Compute an L2-normalized 512-D spatial gradient & luminance descriptor."""
    resized = cv2.resize(face_bgr, (128, 128), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    norm_gray = clahe.apply(gray).astype(np.float32) / 255.0

    gx = cv2.Sobel(norm_gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(norm_gray, cv2.CV_32F, 0, 1, ksize=3)
    mag, ang = cv2.cartToPolar(gx, gy, angleInDegrees=True)

    features: List[float] = []
    cell_h, cell_w = 16, 16
    bins = 8
    for r in range(8):
        for c in range(8):
            cmag = mag[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w]
            cang = ang[r * cell_h : (r + 1) * cell_h, c * cell_w : (c + 1) * cell_w]
            hist, _ = np.histogram(cang, bins=bins, range=(0.0, 360.0), weights=cmag)
            features.extend(hist.tolist())

    vec = np.array(features, dtype=np.float32)
    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec = vec / norm
    else:
        vec = np.ones(512, dtype=np.float32) / np.sqrt(512.0)
    return vec.tolist()


def _detect_skin_contour_regions(img: np.ndarray, min_px: int) -> List[Tuple[int, int, int, int]]:
    """Fallback OpenCV 5.x YCrCb skin-region + structural contrast face candidate detector."""
    ycrcb = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb)
    mask = cv2.inRange(
        ycrcb, np.array([0, 133, 77], dtype=np.uint8), np.array([255, 173, 127], dtype=np.uint8)
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: List[Tuple[int, int, int, int]] = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        if w >= min_px and h >= min_px and 0.55 <= (w / max(1, h)) <= 1.6:
            boxes.append((int(x), int(y), int(w), int(h)))
    return _nms_boxes(boxes, iou_thresh=0.35)


class VisionEngine:
    """Wraps InsightFace (if installed), OpenCV CascadeClassifier (4.x), or YCrCb/Gradient pipeline (5.x)."""

    def __init__(self) -> None:
        self._insightface_app: Optional[Any] = None
        self._cascade_default: Optional[Any] = None
        self._cascade_alt: Optional[Any] = None

        try:
            import insightface  # type: ignore

            app = insightface.app.FaceAnalysis(
                name="buffalo_l", providers=["CPUExecutionProvider"]
            )
            app.prepare(ctx_id=-1, det_size=(640, 640))
            self._insightface_app = app
            logger.info("VisionEngine initialized with InsightFace buffalo_l")
            return
        except Exception:
            pass

        if hasattr(cv2, "CascadeClassifier") and hasattr(cv2, "data"):
            try:
                self._cascade_default = cv2.CascadeClassifier(
                    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
                )
                self._cascade_alt = cv2.CascadeClassifier(
                    cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml"
                )
                logger.info("VisionEngine initialized with OpenCV CascadeClassifier")
                return
            except Exception:
                self._cascade_default = None
                self._cascade_alt = None

        logger.info("VisionEngine initialized with OpenCV %s YCrCb/Gradient CV pipeline", cv2.__version__)

    def decode_image(self, raw_bytes: bytes) -> Optional[np.ndarray]:
        arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)

    def detect_and_embed(
        self, raw_bytes: bytes
    ) -> tuple[List[DetectedFace], float, List[str]]:
        settings = get_settings()
        img = self.decode_image(raw_bytes)
        if img is None:
            return [], 0.0, []

        gray_full = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        img_sharpness = float(cv2.Laplacian(gray_full, cv2.CV_64F).var())
        img_quality = round(min(0.99, max(0.1, img_sharpness / 300.0)), 3)
        h_img, w_img = img.shape[:2]
        tags: List[str] = ["portrait" if h_img > w_img else "landscape"]

        if self._insightface_app is not None:
            faces_out: List[DetectedFace] = []
            for f in self._insightface_app.get(img):
                x1, y1, x2, y2 = [int(v) for v in f.bbox]
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w_img, x2), min(h_img, y2)
                w_box, h_box = max(1, x2 - x1), max(1, y2 - y1)
                if min(w_box, h_box) < settings.ai_min_face_size_px:
                    continue
                crop = img[y1:y2, x1:x2]
                qual = _assess_face_quality(crop)
                emb = np.array(f.normed_embedding, dtype=np.float32)
                faces_out.append(
                    DetectedFace(
                        bbox={"x": x1, "y": y1, "w": w_box, "h": h_box},
                        detection_confidence=round(float(getattr(f, "det_score", 0.9)), 4),
                        quality_score=qual,
                        embedding=emb.tolist(),
                    )
                )
            if len(faces_out) >= 3:
                tags.append("group")
            elif len(faces_out) == 1:
                tags.append("solo")
            return faces_out, img_quality, tags

        min_px = settings.ai_min_face_size_px
        raw_boxes: List[Tuple[int, int, int, int]] = []
        if self._cascade_default is not None:
            eq_gray = cv2.equalizeHist(gray_full)
            for cascade in (self._cascade_default, self._cascade_alt):
                if cascade is None or cascade.empty():
                    continue
                detected = cascade.detectMultiScale(
                    eq_gray, scaleFactor=1.1, minNeighbors=5, minSize=(min_px, min_px)
                )
                for (x, y, w, h) in detected:
                    raw_boxes.append((int(x), int(y), int(w), int(h)))
            boxes = _nms_boxes(raw_boxes, iou_thresh=0.35)
        else:
            boxes = _detect_skin_contour_regions(img, min_px=min_px)

        results: List[DetectedFace] = []
        for (x, y, w, h) in boxes:
            crop = img[max(0, y) : min(h_img, y + h), max(0, x) : min(w_img, x + w)]
            if crop.size == 0:
                continue
            qual = _assess_face_quality(crop)
            emb = _extract_opencv_512_embedding(crop)
            results.append(
                DetectedFace(
                    bbox={"x": x, "y": y, "w": w, "h": h},
                    detection_confidence=0.88,
                    quality_score=qual,
                    embedding=emb,
                )
            )

        if len(results) >= 3:
            tags.append("group")
        elif len(results) == 1:
            tags.append("solo")
        return results, img_quality, tags

    def extract_selfie_embedding(self, raw_bytes: bytes) -> Tuple[List[float], float]:
        faces, _, _ = self.detect_and_embed(raw_bytes)
        if faces:
            best = max(faces, key=lambda f: f.bbox["w"] * f.bbox["h"])
            return best.embedding, best.quality_score

        img = self.decode_image(raw_bytes)
        if img is None:
            return [], 0.0
        qual = _assess_face_quality(img)
        emb = _extract_opencv_512_embedding(img)
        return emb, round(qual * 0.7, 4)


vision_engine = VisionEngine()


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    a = np.array(vec_a, dtype=np.float32)
    b = np.array(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom < 1e-8:
        return 0.0
    return float(np.dot(a, b) / denom)


def classify_confidence(score: float, threshold: float) -> str:
    if score >= max(0.68, threshold + 0.2):
        return "high"
    if score >= threshold:
        return "medium"
    return "review"
