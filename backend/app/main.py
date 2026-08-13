"""Photon FastAPI API — backend only (React lives in ../frontend)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app import db
from app.auth.deps import get_current_user_id
from app.auth.pg import init_auth_db
from app.auth.routes import router as auth_router
from app.config import (
    EVENT_DIR,
    IMAGE_EXTENSIONS,
    MATCH_THRESHOLD,
    PEOPLE_DIR,
    PHOTOS_DIR,
    SEARCH_LIMIT,
    ensure_dirs,
)
from app.face_engine import cosine_match, engine
from app.indexer import (
    get_status,
    ingest_zip,
    save_upload_file,
    scan_event_dir,
    scan_photos_dir,
    start_indexing,
)
from app.people import index_people, people_status
from app.thumbs import get_or_create_thumb

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("photon")


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_dirs()
    db.init_db()
    try:
        init_auth_db()
    except Exception:
        logger.exception("PostgreSQL auth database is not ready")
        raise
    logger.info(
        "Photon ready. event=%s people=%s photos=%s db=%s",
        EVENT_DIR,
        PEOPLE_DIR,
        PHOTOS_DIR,
        db.stats(),
    )
    yield


app = FastAPI(title="Photon", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
        "http://localhost:4173",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)


def _matches_from_ranked(ranked: list[tuple[int, float]]) -> list[dict]:
    matches = []
    for photo_id, score in ranked:
        photo = db.get_photo(photo_id)
        if photo is None:
            continue
        matches.append(
            {
                "photo_id": photo_id,
                "score": round(float(score), 4),
                "url": f"/photos/{photo_id}",
                "thumb_url": f"/photos/{photo_id}/thumb",
                "original_name": photo.original_name,
                "face_count": photo.face_count,
            }
        )
    return matches


def _search_embedding(
    embedding: np.ndarray,
    *,
    threshold: float,
    limit: int,
) -> list[dict]:
    gallery, photo_ids = db.load_all_embeddings()
    if gallery.shape[0] == 0:
        return []
    ranked = cosine_match(
        embedding,
        gallery,
        photo_ids,
        threshold=threshold,
        limit=limit,
    )
    return _matches_from_ranked(ranked)


@app.get("/api/featured")
async def api_featured():
    featured = db.get_featured_photo()
    if featured is None:
        return {"hero_url": None, "photo_id": None}
    return {"hero_url": f"/photos/{featured.id}", "photo_id": featured.id}


@app.get("/api/photos")
async def api_photos(
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user_id: str = Depends(get_current_user_id),
):
    photos, total = db.list_photos(limit=limit, offset=offset)
    return {
        "photos": [
            {
                "photo_id": p.id,
                "url": f"/photos/{p.id}",
                "thumb_url": f"/photos/{p.id}/thumb",
                "original_name": p.original_name,
                "face_count": p.face_count,
                "indexed": bool(p.indexed),
                "width": p.width,
                "height": p.height,
            }
            for p in photos
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/index/status")
async def index_status():
    status = get_status()
    status["people"] = people_status()
    status["event_dir"] = str(EVENT_DIR)
    status["people_dir"] = str(PEOPLE_DIR)
    return status


@app.post("/api/upload")
async def upload_photos(
    files: list[UploadFile] = File(...),
    _user_id: str = Depends(get_current_user_id),
):
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    added = 0
    skipped = 0
    zip_added = 0

    for upload in files:
        name = upload.filename or "upload.bin"
        lower = name.lower()
        if lower.endswith(".zip"):
            count = ingest_zip(upload.file, name)
            zip_added += count
            added += count
            continue
        ext = Path(name).suffix.lower()
        if ext not in IMAGE_EXTENSIONS:
            skipped += 1
            continue
        photo_id = save_upload_file(upload.file, name)
        if photo_id is None:
            skipped += 1
        else:
            added += 1

    started = False
    if added > 0:
        started = start_indexing()

    return {
        "added": added,
        "skipped": skipped,
        "from_zip": zip_added,
        "indexing_started": started,
        "status": get_status(),
    }


@app.post("/api/index/start")
async def index_start(_user_id: str = Depends(get_current_user_id)):
    started = start_indexing()
    return {"started": started, "status": get_status()}


@app.post("/api/scan")
async def scan_local(_user_id: str = Depends(get_current_user_id)):
    """Register images already present in data/photos, then start indexing."""
    added = scan_photos_dir()
    started = False
    if added > 0 or db.stats()["pending_photos"] > 0:
        started = start_indexing()
    return {"added": added, "indexing_started": started, "status": get_status()}


@app.post("/api/scan/event")
async def scan_event(_user_id: str = Depends(get_current_user_id)):
    """Register photos from EVENT_DIR in place, then start indexing."""
    added = scan_event_dir()
    started = False
    if added > 0 or db.stats()["pending_photos"] > 0:
        started = start_indexing()
    return {
        "added": added,
        "indexing_started": started,
        "event_dir": str(EVENT_DIR),
        "status": get_status(),
    }


@app.post("/api/index/reset")
async def reset_index(_user_id: str = Depends(get_current_user_id)):
    """Clear embeddings and re-queue all photos (needed after model change)."""
    result = db.reset_face_index()
    started = start_indexing()
    return {**result, "indexing_started": started, "status": get_status()}


@app.get("/api/people")
async def api_people():
    return {"people": people_status()}


@app.post("/api/people/index")
async def api_people_index(_user_id: str = Depends(get_current_user_id)):
    return index_people()


@app.get("/people/{slug}/photo")
async def serve_person_photo(slug: str):
    person = db.get_person_by_slug(slug)
    if person is None:
        raise HTTPException(status_code=404, detail="Person not found")
    path = Path(person.path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Person photo missing on disk")
    return FileResponse(path, filename=path.name)


@app.post("/api/search/person/{slug}")
async def search_person(
    slug: str,
    threshold: float | None = Query(default=None),
    limit: int | None = Query(default=None),
):
    person = db.get_person_by_slug(slug)
    if person is None:
        raise HTTPException(status_code=404, detail="Person not found")

    emb = person.embedding_array()
    if emb is None:
        index_people()
        person = db.get_person_by_slug(slug)
        emb = person.embedding_array() if person else None
    if emb is None:
        raise HTTPException(
            status_code=400,
            detail=(person.error if person else None)
            or "No face detected in this person's reference photo",
        )

    thr = MATCH_THRESHOLD if threshold is None else float(threshold)
    lim = SEARCH_LIMIT if limit is None else max(1, min(int(limit), 1000))
    matches = _search_embedding(emb, threshold=thr, limit=lim)
    return {
        "person": person.to_public() if person else {"slug": slug},
        "matches": matches,
        "threshold": thr,
        "message": f"Found {len(matches)} photo(s) of {person.name}.",
    }


@app.post("/api/search")
async def search(
    file: UploadFile = File(...),
    threshold: float | None = Form(default=None),
    limit: int | None = Form(default=None),
):
    name = file.filename or "query.jpg"
    ext = Path(name).suffix.lower()
    if ext and ext not in IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported image type: {ext}")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")

    try:
        image = engine.read_image_bytes(data)
        faces = engine.detect(image)
    except Exception as exc:
        logger.exception("Search detect failed")
        raise HTTPException(status_code=400, detail=f"Could not process image: {exc}") from exc

    if not faces:
        return JSONResponse(
            {
                "matches": [],
                "query_faces": 0,
                "message": "No face detected in query image. Try a clearer selfie.",
            }
        )

    thr = MATCH_THRESHOLD if threshold is None else float(threshold)
    lim = SEARCH_LIMIT if limit is None else max(1, min(int(limit), 1000))
    gallery, _photo_ids = db.load_all_embeddings()
    if gallery.shape[0] == 0:
        return JSONResponse(
            {
                "matches": [],
                "query_faces": len(faces),
                "message": "No indexed faces yet. Scan the event folder first.",
            }
        )

    matches = _search_embedding(faces[0].embedding, threshold=thr, limit=lim)
    return {
        "matches": matches,
        "query_faces": len(faces),
        "threshold": thr,
        "message": f"Found {len(matches)} matching photo(s).",
    }


@app.get("/photos/{photo_id}/thumb")
async def serve_thumb(photo_id: int):
    """Small JPEG for grids — avoids loading multi‑MB originals while scrolling."""
    photo = db.get_photo(photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    thumb = get_or_create_thumb(photo_id, photo.path)
    if thumb is None:
        path = Path(photo.path)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Photo file missing on disk")
        return FileResponse(path, filename=photo.original_name)
    return FileResponse(
        thumb,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=604800"},
    )


@app.get("/photos/{photo_id}")
async def serve_photo(photo_id: int):
    photo = db.get_photo(photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    path = Path(photo.path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Photo file missing on disk")
    return FileResponse(path, filename=photo.original_name)


@app.get("/api/health")
async def health():
    return {"ok": True, "service": "photon-api"}
