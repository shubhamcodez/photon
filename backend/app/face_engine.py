"""PyTorch face detection + embedding (facenet-pytorch on CUDA)."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image

from app.config import DEVICE, MATCH_THRESHOLD, SEARCH_LIMIT

logger = logging.getLogger(__name__)


@dataclass
class DetectedFace:
    embedding: np.ndarray  # L2-normalized 512-d
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2
    det_score: float


class FaceEngine:
    """Thread-safe MTCNN detector + InceptionResnetV1 embeddings."""

    def __init__(self) -> None:
        self._mtcnn = None
        self._resnet = None
        self._device: torch.device | None = None
        self._lock = threading.Lock()
        self._providers: list[str] = []

    @property
    def ready(self) -> bool:
        return self._resnet is not None and self._mtcnn is not None

    @property
    def providers(self) -> list[str]:
        return list(self._providers)

    def _resolve_device(self) -> torch.device:
        want = DEVICE
        if want == "cpu":
            return torch.device("cpu")
        if want == "cuda":
            if not torch.cuda.is_available():
                raise RuntimeError(
                    "DEVICE=cuda but torch.cuda.is_available() is False. "
                    "Install a CUDA build of PyTorch (Python 3.12 recommended)."
                )
            return torch.device("cuda")
        # auto
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")

    def initialize(self) -> None:
        with self._lock:
            if self.ready:
                return
            from facenet_pytorch import InceptionResnetV1, MTCNN

            device = self._resolve_device()
            logger.info("Initializing FaceNet on device=%s", device)
            # keep_all=True returns every face; postprocess=False keeps tensors on device
            mtcnn = MTCNN(
                image_size=160,
                margin=14,
                keep_all=True,
                post_process=True,
                device=device,
            )
            resnet = InceptionResnetV1(pretrained="vggface2").eval().to(device)
            self._mtcnn = mtcnn
            self._resnet = resnet
            self._device = device
            self._providers = [str(device)]
            if device.type == "cuda":
                self._providers.append(torch.cuda.get_device_name(0))
            logger.info("FaceNet ready providers=%s", self._providers)

    def ensure_ready(self) -> None:
        if not self.ready:
            self.initialize()

    def read_image(self, path: str | Path) -> np.ndarray:
        data = np.fromfile(str(path), dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Could not decode image: {path}")
        return img

    def read_image_bytes(self, data: bytes) -> np.ndarray:
        arr = np.frombuffer(data, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Could not decode image bytes")
        return img

    def _bgr_to_pil(self, image_bgr: np.ndarray) -> Image.Image:
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    @torch.inference_mode()
    def detect(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        self.ensure_ready()
        assert self._mtcnn is not None and self._resnet is not None

        pil = self._bgr_to_pil(image_bgr)
        with self._lock:
            boxes, probs = self._mtcnn.detect(pil)
            faces = self._mtcnn(pil)

        if boxes is None or faces is None:
            return []

        if faces.ndim == 3:
            faces = faces.unsqueeze(0)

        with self._lock:
            faces = faces.to(self._device)
            embeddings = self._resnet(faces).detach().cpu().numpy().astype(np.float32)

        results: list[DetectedFace] = []
        for i, emb in enumerate(embeddings):
            norm = float(np.linalg.norm(emb))
            if norm > 0:
                emb = emb / norm
            box = boxes[i]
            score = float(probs[i]) if probs is not None else 0.0
            results.append(
                DetectedFace(
                    embedding=emb.astype(np.float32),
                    bbox=(float(box[0]), float(box[1]), float(box[2]), float(box[3])),
                    det_score=score,
                )
            )

        results.sort(
            key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]),
            reverse=True,
        )
        return results

    def detect_path(self, path: str | Path) -> list[DetectedFace]:
        return self.detect(self.read_image(path))


def l2_normalize(vectors: np.ndarray, axis: int = 1, eps: float = 1e-12) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=axis, keepdims=True)
    return vectors / np.maximum(norms, eps)


def cosine_match(
    query: np.ndarray,
    gallery: np.ndarray,
    photo_ids: np.ndarray,
    threshold: float = MATCH_THRESHOLD,
    limit: int = SEARCH_LIMIT,
) -> list[tuple[int, float]]:
    """
    Match a query embedding against gallery faces.
    Returns unique photo_ids with best score, sorted descending, filtered by threshold.
    """
    if gallery.size == 0:
        return []
    q = np.asarray(query, dtype=np.float32).reshape(1, -1)
    q = l2_normalize(q)
    g = l2_normalize(np.asarray(gallery, dtype=np.float32))
    scores = (g @ q.T).reshape(-1)

    best: dict[int, float] = {}
    for pid, score in zip(photo_ids.tolist(), scores.tolist(), strict=False):
        pid_i = int(pid)
        score_f = float(score)
        if score_f < threshold:
            continue
        prev = best.get(pid_i)
        if prev is None or score_f > prev:
            best[pid_i] = score_f

    ranked = sorted(best.items(), key=lambda x: x[1], reverse=True)
    return ranked[:limit]


# Process-wide singleton
engine = FaceEngine()
