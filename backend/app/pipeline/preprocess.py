"""Image clean-up with OpenCV before OCR.

Phone photos of registers are skewed, shot at an angle, unevenly lit and often sideways. Each step
below is conservative: if it cannot find what it is looking for, it leaves the image unchanged.
"""

import io
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageOps


@dataclass
class Processed:
    image: np.ndarray  # BGR
    meta: dict = field(default_factory=dict)

    def to_jpeg(self, quality: int = 92) -> bytes:
        ok, buf = cv2.imencode(".jpg", self.image, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if not ok:
            raise RuntimeError("JPEG encoding failed")
        return buf.tobytes()


def load_images(data: bytes, filename: str) -> list[np.ndarray]:
    """Decode an upload into BGR images. PDFs yield one image per page."""
    if filename.lower().endswith(".pdf") or data[:4] == b"%PDF":
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(data)
        images = []
        for i in range(len(pdf)):
            pil = pdf[i].render(scale=200 / 72).to_pil().convert("RGB")
            images.append(cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR))
        return images
    pil = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    return [cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)]


def _resize(img: np.ndarray, max_side: int) -> np.ndarray:
    h, w = img.shape[:2]
    scale = max_side / max(h, w)
    if scale < 1:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return img


def _order_quad(pts: np.ndarray) -> np.ndarray:
    pts = pts.reshape(4, 2).astype("float32")
    s, d = pts.sum(axis=1), np.diff(pts, axis=1).ravel()
    return np.array([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]], dtype="float32")


def find_paper(img: np.ndarray) -> np.ndarray | None:
    """Return the 4 corners of the sheet if a clear paper outline is visible."""
    small = _resize(img, 1000)
    ratio = img.shape[0] / small.shape[0]
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    edges = cv2.dilate(cv2.Canny(gray, 50, 150), np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area = small.shape[0] * small.shape[1]
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        share = cv2.contourArea(approx) / area
        if len(approx) == 4 and share > 0.3:
            quad = _order_quad(approx)
            if share < 0.6:
                # Probably the table's outer border, not the sheet edge: widen so the sheet header
                # (venue, date ...) and the outermost cells stay in frame.
                centre = quad.mean(axis=0)
                quad = centre + (quad - centre) * np.array([1.1, 1.6], dtype="float32")
                quad[:, 0] = quad[:, 0].clip(0, small.shape[1] - 1)
                quad[:, 1] = quad[:, 1].clip(0, small.shape[0] - 1)
            return quad * ratio
    return None


def warp(img: np.ndarray, quad: np.ndarray) -> np.ndarray:
    tl, tr, br, bl = quad
    w = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    h = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype="float32")
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(quad, dst), (w, h))


def skew_angle(img: np.ndarray) -> float:
    """Median angle of near-horizontal ruling lines (register tables are full of them)."""
    gray = cv2.cvtColor(_resize(img, 1500), cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 720, threshold=150, minLineLength=gray.shape[1] // 4, maxLineGap=10)
    if lines is None:
        return 0.0
    angles = []
    for x1, y1, x2, y2 in lines[:, 0]:
        a = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        if abs(a) < 15:
            angles.append(a)
    return float(np.median(angles)) if angles else 0.0


def rotate(img: np.ndarray, angle: float) -> np.ndarray:
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def rotate90(img: np.ndarray, quarter_turns_cw: int) -> np.ndarray:
    codes = {1: cv2.ROTATE_90_CLOCKWISE, 2: cv2.ROTATE_180, 3: cv2.ROTATE_90_COUNTERCLOCKWISE}
    q = quarter_turns_cw % 4
    return cv2.rotate(img, codes[q]) if q else img


def enhance(img: np.ndarray) -> np.ndarray:
    """Even out lighting and boost ink contrast. Stays grayscale (not binarised): OCR engines read
    faint handwriting better from grayscale than from a hard black/white threshold."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    background = cv2.medianBlur(cv2.dilate(gray, np.ones((7, 7), np.uint8)), 31)
    flat = cv2.divide(gray, background, scale=255)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(flat)
    return cv2.cvtColor(clahe, cv2.COLOR_GRAY2BGR)


def preprocess(
    img: np.ndarray,
    *,
    max_side: int = 3000,
    rotation: int | None = None,
    expect_landscape: bool = True,
    portrait_turns: int = 3,
) -> Processed:
    """rotation: quarter turns clockwise chosen by the user; None means auto.
    portrait_turns: how to turn a landscape form photographed in portrait. 3 (counter-clockwise) matches
    how most phones store such shots; the OCR orientation check in the runner corrects the rest."""
    meta: dict = {"original_size": [img.shape[1], img.shape[0]]}
    img = _resize(img, max_side)

    quad = find_paper(img)
    if quad is not None:
        img = warp(img, quad)
        meta["paper_detected"] = True

    if rotation is None:
        rotation = portrait_turns if expect_landscape and img.shape[0] > img.shape[1] * 1.15 else 0
        meta["rotation_auto"] = True
    img = rotate90(img, rotation)
    meta["rotation"] = rotation % 4

    angle = skew_angle(img)
    if 0.3 < abs(angle) < 15:
        img = rotate(img, angle)
    meta["deskew_degrees"] = round(angle, 2)

    img = enhance(img)
    meta["size"] = [img.shape[1], img.shape[0]]
    return Processed(img, meta)
