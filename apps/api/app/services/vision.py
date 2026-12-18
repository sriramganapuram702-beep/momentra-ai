"""Computer Vision face detection, landmark alignment, and deep neural face embedding engine.

Uses OpenCV Zoo YuNet CNN (5-point facial landmarks + multi-scale/tiled crowd detection for
wedding/marriage group photos) paired with OpenCV SFace deep neural face recognition.
Falls back to InsightFace (if installed) or Cascade/Gradient only if ONNX weights are missing.
"""

import io
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.core.config import get_settings
from app.core.logging import logger

AI_MODELS_DIR = Path(__file__).resolve().parents[1] / "ai_models"
YUNET_MODEL_PATH = AI_MODELS_DIR / "yunet_2023mar.onnx"
SFACE_MODEL_PATH = AI_MODELS_DIR / "sface_2021dec.onnx"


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


def _nms_yunet_rows(rows: List[np.ndarray], iou_thresh: float = 0.35) -> List[np.ndarray]:
    """Deduplicate multi-scale/tiled 15-float YuNet detections keeping highest confidence."""
    if not rows:
        return []
    arr = np.vstack(rows).astype(np.float32)
    x1 = arr[:, 0]
    y1 = arr[:, 1]
    x2 = arr[:, 0] + arr[:, 2]
    y2 = arr[:, 1] + arr[:, 3]
    areas = np.maximum(1.0, arr[:, 2]) * np.maximum(1.0, arr[:, 3])
    scores = arr[:, 14]
    order = scores.argsort()[::-1]

    keep: List[np.ndarray] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(arr[i])
        if order.size == 1:
            break
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1)
        h = np.maximum(0.0, yy2 - yy1)
        inter = w * h
        # Use min-area overlap as well as IoU so nested tile-edge crops merge cleanly
        iou = inter / np.maximum(1e-6, areas[i] + areas[order[1:]] - inter)
        overlap_min = inter / np.maximum(1e-6, np.minimum(areas[i], areas[order[1:]]))
        inds = np.where((iou <= iou_thresh) & (overlap_min <= 0.65))[0]
        order = order[inds + 1]
    return keep


def _assess_face_quality(face_bgr: np.ndarray) -> float:
    gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    sharp_score = min(1.0, sharpness / 200.0)

    mean_lum = float(np.mean(gray))
    std_lum = float(np.std(gray))
    exposure_score = max(0.0, 1.0 - abs(mean_lum - 128.0) / 128.0)
    contrast_score = min(1.0, std_lum / 48.0)
    res_score = min(1.0, min(face_bgr.shape[0], face_bgr.shape[1]) / 64.0)

    quality = (
        0.35 * sharp_score + 0.25 * exposure_score + 0.20 * contrast_score + 0.20 * res_score
    )
    return round(float(max(0.08, min(0.99, quality))), 4)


def _extract_opencv_512_embedding(face_bgr: np.ndarray) -> List[float]:
    """Legacy fallback L2-normalized 512-D gradient descriptor if ONNX weights are unavailable."""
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


def _pad_l2_128_to_512(vec128: np.ndarray) -> List[float]:
    """L2-normalize a 128-D SFace embedding and place into a 512-D pgvector-compatible array."""
    v = np.asarray(vec128, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(v))
    if norm > 1e-8:
        v = v / norm
    out = np.zeros(512, dtype=np.float32)
    n = min(512, v.size)
    out[:n] = v[:n]
    return out.tolist()


class VisionEngine:
    """Deep neural multi-scale YuNet + SFace engine optimized for group and solo event photos."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._yunet: Optional[Any] = None
        self._sface: Optional[Any] = None
        self._insightface_app: Optional[Any] = None
        self._cascade_default: Optional[Any] = None
        self._cascade_alt: Optional[Any] = None

        if (
            hasattr(cv2, "FaceDetectorYN")
            and hasattr(cv2, "FaceRecognizerSF")
            and YUNET_MODEL_PATH.exists()
            and SFACE_MODEL_PATH.exists()
        ):
            try:
                self._yunet = cv2.FaceDetectorYN.create(
                    str(YUNET_MODEL_PATH), "", (640, 640), 0.55, 0.30, 5000
                )
                self._sface = cv2.FaceRecognizerSF.create(str(SFACE_MODEL_PATH), "")
                logger.info("VisionEngine initialized with OpenCV YuNet + SFace deep neural models")
                return
            except Exception as exc:
                logger.warning("Failed loading YuNet/SFace ONNX models: %s", exc)
                self._yunet = None
                self._sface = None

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
        """Decode image honoring EXIF orientation so phone selfies and portrait photos stay upright."""
        try:
            with Image.open(io.BytesIO(raw_bytes)) as pil_img:
                exif = pil_img.getexif()
                orientation = exif.get(274, 1) if exif else 1
                if orientation != 1:
                    pil_img = ImageOps.exif_transpose(pil_img)
                    rgb = np.array(pil_img.convert("RGB"))
                    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        except Exception:
            pass

        arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)

    def _run_yunet_on_region(
        self,
        region_bgr: np.ndarray,
        offset_x: int,
        offset_y: int,
        max_side: int,
        score_thresh: float,
    ) -> List[np.ndarray]:
        """Run YuNet on an image or tile, returning 15-float rows mapped to full-image coordinates."""
        rh, rw = region_bgr.shape[:2]
        if rh < 20 or rw < 20:
            return []

        scale = min(1.0, float(max_side) / float(max(rh, rw)))
        if scale < 1.0:
            proc_w = max(32, int(round(rw * scale)))
            proc_h = max(32, int(round(rh * scale)))
            proc_img = cv2.resize(region_bgr, (proc_w, proc_h), interpolation=cv2.INTER_AREA)
        else:
            proc_w, proc_h = rw, rh
            proc_img = region_bgr

        with self._lock:
            self._yunet.setInputSize((proc_w, proc_h))
            self._yunet.setScoreThreshold(score_thresh)
            _, raw_faces = self._yunet.detect(proc_img)

        if raw_faces is None or len(raw_faces) == 0:
            return []

        inv_scale = 1.0 / scale
        mapped: List[np.ndarray] = []
        for row in raw_faces:
            r = row.astype(np.float32).copy()
            # Map bbox (0..3) and 5 landmarks (4..13) back to full-image pixels
            r[0] = r[0] * inv_scale + offset_x
            r[1] = r[1] * inv_scale + offset_y
            r[2] = r[2] * inv_scale
            r[3] = r[3] * inv_scale
            for lm_idx in range(4, 14, 2):
                r[lm_idx] = r[lm_idx] * inv_scale + offset_x
                r[lm_idx + 1] = r[lm_idx + 1] * inv_scale + offset_y
            mapped.append(r)
        return mapped

    def _detect_yunet_multiscale(
        self, img: np.ndarray, min_px: int, score_thresh: float = 0.55
    ) -> List[np.ndarray]:
        """Multi-scale + overlapping grid-tile detection to capture small faces in group photos."""
        h_img, w_img = img.shape[:2]
        candidates: List[np.ndarray] = []

        # Pass 1: Global full-frame pass (1280px max side catches medium/large faces anywhere)
        candidates.extend(
            self._run_yunet_on_region(img, 0, 0, max_side=1280, score_thresh=score_thresh)
        )

        # Pass 2: Overlapping grid tiles for high-resolution group/marriage photos
        if max(h_img, w_img) > 960:
            cols = 3 if w_img >= 2600 else 2
            rows = 3 if h_img >= 2600 else 2
            overlap = 0.25
            tile_w = w_img / (cols - (cols - 1) * overlap)
            tile_h = h_img / (rows - (rows - 1) * overlap)
            step_x = tile_w * (1.0 - overlap)
            step_y = tile_h * (1.0 - overlap)

            for r_idx in range(rows):
                for c_idx in range(cols):
                    x0 = int(round(c_idx * step_x))
                    y0 = int(round(r_idx * step_y))
                    x1 = w_img if c_idx == cols - 1 else min(w_img, int(round(x0 + tile_w)))
                    y1 = h_img if r_idx == rows - 1 else min(h_img, int(round(y0 + tile_h)))
                    tile = img[y0:y1, x0:x1]
                    candidates.extend(
                        self._run_yunet_on_region(
                            tile, x0, y0, max_side=960, score_thresh=max(0.56, score_thresh)
                        )
                    )

        # Pass 3: Upscale tiny low-res photos when no face was detected yet
        if not candidates and max(h_img, w_img) < 640:
            up = cv2.resize(img, (w_img * 2, h_img * 2), interpolation=cv2.INTER_CUBIC)
            up_rows = self._run_yunet_on_region(
                up, 0, 0, max_side=1280, score_thresh=max(0.48, score_thresh - 0.05)
            )
            for row in up_rows:
                row[:14] = row[:14] * 0.5
                candidates.append(row)

        filtered: List[np.ndarray] = []
        for r in candidates:
            bw, bh = float(r[2]), float(r[3])
            if min(bw, bh) < min_px:
                continue
            if r[0] + bw <= 0 or r[1] + bh <= 0 or r[0] >= w_img or r[1] >= h_img:
                continue
            filtered.append(r)

        return _nms_yunet_rows(filtered, iou_thresh=0.35)

    def _extract_sface_embedding(self, img: np.ndarray, face_row: np.ndarray) -> List[float]:
        """Align face via 5-point landmarks and extract flip-TTA deep SFace embedding."""
        with self._lock:
            aligned = self._sface.alignCrop(img, face_row)
            feat_orig = self._sface.feature(aligned).reshape(-1).astype(np.float32)
            aligned_flip = cv2.flip(aligned, 1)
            feat_flip = self._sface.feature(aligned_flip).reshape(-1).astype(np.float32)

        n1 = float(np.linalg.norm(feat_orig))
        n2 = float(np.linalg.norm(feat_flip))
        if n1 > 1e-8:
            feat_orig = feat_orig / n1
        if n2 > 1e-8:
            feat_flip = feat_flip / n2
        combined = feat_orig + feat_flip
        return _pad_l2_128_to_512(combined)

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

        if self._yunet is not None and self._sface is not None:
            rows = self._detect_yunet_multiscale(
                img, min_px=settings.ai_min_face_size_px, score_thresh=0.55
            )
            faces_out: List[DetectedFace] = []
            for row in rows:
                x = max(0, int(round(float(row[0]))))
                y = max(0, int(round(float(row[1]))))
                w_box = max(1, min(w_img - x, int(round(float(row[2])))))
                h_box = max(1, min(h_img - y, int(round(float(row[3])))))
                crop = img[y : y + h_box, x : x + w_box]
                if crop.size == 0:
                    continue
                qual = _assess_face_quality(crop)
                emb = self._extract_sface_embedding(img, row)
                faces_out.append(
                    DetectedFace(
                        bbox={"x": x, "y": y, "w": w_box, "h": h_box},
                        detection_confidence=round(float(row[14]), 4),
                        quality_score=qual,
                        embedding=emb,
                    )
                )

            if len(faces_out) >= 3:
                tags.append("group")
            elif len(faces_out) == 2:
                tags.append("couple")
            elif len(faces_out) == 1:
                tags.append("solo")
            return faces_out, img_quality, tags

        if self._insightface_app is not None:
            faces_out = []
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
        img = self.decode_image(raw_bytes)
        if img is None:
            return [], 0.0

        if self._yunet is not None and self._sface is not None:
            rows = self._detect_yunet_multiscale(img, min_px=24, score_thresh=0.50)
            if rows:
                best_row = max(rows, key=lambda r: float(r[2]) * float(r[3]))
                h_img, w_img = img.shape[:2]
                x = max(0, int(round(float(best_row[0]))))
                y = max(0, int(round(float(best_row[1]))))
                w_box = max(1, min(w_img - x, int(round(float(best_row[2])))))
                h_box = max(1, min(h_img - y, int(round(float(best_row[3])))))
                crop = img[y : y + h_box, x : x + w_box]
                qual = _assess_face_quality(crop) if crop.size > 0 else 0.5
                emb = self._extract_sface_embedding(img, best_row)
                return emb, qual
            return [], 0.0

        faces, _, _ = self.detect_and_embed(raw_bytes)
        if faces:
            best = max(faces, key=lambda f: f.bbox["w"] * f.bbox["h"])
            return best.embedding, best.quality_score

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
    if score >= max(0.50, threshold + 0.14):
        return "high"
    if score >= threshold:
        return "medium"
    return "review"
