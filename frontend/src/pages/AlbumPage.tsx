import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  fetchPhotos,
  fetchStatus,
  indexPeople,
  scanEvent,
  startIndexing,
  uploadFiles,
  type AlbumPhoto,
  type IndexStatus,
} from "../api";
import AppShell from "../components/AppShell";
import PhotoLightbox, { type LightboxPhoto } from "../components/PhotoLightbox";

const PAGE_SIZE = 60;

export default function AlbumPage() {
  const [status, setStatus] = useState<IndexStatus | null>(null);
  const [photos, setPhotos] = useState<AlbumPhoto[]>([]);
  const [photoTotal, setPhotoTotal] = useState(0);
  const [msg, setMsg] = useState("");
  const [msgKind, setMsgKind] = useState<"ok" | "error" | "">("");
  const [selected, setSelected] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [lightbox, setLightbox] = useState<LightboxPhoto | null>(null);

  const refreshStatus = useCallback(async () => {
    const s = await fetchStatus();
    setStatus(s);
    return s;
  }, []);

  const loadPhotos = useCallback(async (offset = 0, append = false) => {
    const data = await fetchPhotos(PAGE_SIZE, offset);
    setPhotoTotal(data.total);
    setPhotos((prev) => (append ? [...prev, ...data.photos] : data.photos));
    return data;
  }, []);

  useEffect(() => {
    refreshStatus().catch(() => undefined);
    loadPhotos(0, false).catch(() => undefined);
    const id = window.setInterval(() => {
      refreshStatus().catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(id);
  }, [refreshStatus, loadPhotos]);

  async function onScanEvent() {
    setBusy(true);
    setMsg("Scanning album folder…");
    setMsgKind("");
    try {
      const data = await scanEvent();
      setStatus(data.status);
      await loadPhotos(0, false);
      setMsg(
        `Registered ${data.added} photo(s). Indexing ${data.indexing_started ? "started" : "idle"}.`,
      );
      setMsgKind("ok");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
      setMsgKind("error");
    } finally {
      setBusy(false);
    }
  }

  async function onIndexPeople() {
    setBusy(true);
    setMsg("Indexing people reference faces…");
    setMsgKind("");
    try {
      const data = await indexPeople();
      setMsg(
        `People ready: ${data.people_indexed}/${data.people_total}` +
          (data.people_errors ? ` (${data.people_errors} with issues)` : ""),
      );
      setMsgKind("ok");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
      setMsgKind("error");
    } finally {
      setBusy(false);
    }
  }

  async function onResume() {
    const data = await startIndexing();
    setStatus(data.status);
  }

  async function onUpload(e: FormEvent) {
    e.preventDefault();
    if (!selected.length) return;
    setBusy(true);
    setMsg("Uploading…");
    setMsgKind("");
    try {
      const data = await uploadFiles(selected);
      setStatus(data.status);
      await loadPhotos(0, false);
      setMsg(
        `Added ${data.added} file(s)${data.skipped ? `, skipped ${data.skipped}` : ""}. Indexing ${data.indexing_started ? "started" : "queued/idle"}.`,
      );
      setMsgKind("ok");
      setSelected([]);
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
      setMsgKind("error");
    } finally {
      setBusy(false);
    }
  }

  async function onLoadMore() {
    setLoadingMore(true);
    try {
      await loadPhotos(photos.length, true);
    } finally {
      setLoadingMore(false);
    }
  }

  const s = status;
  const statusLine = !s
    ? "Loading…"
    : s.running
      ? `Indexing ${s.current_file || "…"} (${s.percent}%)`
      : s.message;
  const hasMore = photos.length < photoTotal;

  return (
    <AppShell>
      <section className="hero-block">
        <h1>Album</h1>
        <p className="lede">Index your album, then send people to Find photos.</p>
      </section>

      <section className="results">
        <div className="results-head">
          <h2>Photos</h2>
          <span>
            {photos.length}
            {photoTotal ? ` of ${photoTotal}` : ""} photo(s)
          </span>
        </div>
        {photos.length === 0 ? (
          <p className="drop-sub" style={{ marginTop: 0 }}>
            No photos yet — scan the album folder below.
          </p>
        ) : (
          <>
            <div className="grid">
              {photos.map((p, i) => (
                <button
                  key={p.photo_id}
                  type="button"
                  className="card"
                  style={{ animationDelay: `${Math.min(i % PAGE_SIZE, 12) * 0.03}s` }}
                  onClick={() =>
                    setLightbox({
                      url: p.url,
                      thumb_url: p.thumb_url,
                      original_name: p.original_name,
                    })
                  }
                >
                  <img
                    src={p.thumb_url || p.url}
                    alt={p.original_name}
                    loading="lazy"
                    decoding="async"
                  />
                  <div className="meta">
                    <span title={p.original_name}>
                      {p.original_name.length > 18
                        ? `${p.original_name.slice(0, 17)}…`
                        : p.original_name}
                    </span>
                    <span className="score">{p.face_count} face{p.face_count === 1 ? "" : "s"}</span>
                  </div>
                </button>
              ))}
            </div>
            {hasMore ? (
              <div className="actions" style={{ marginTop: "1rem" }}>
                <button
                  type="button"
                  className="btn"
                  onClick={onLoadMore}
                  disabled={loadingMore}
                >
                  {loadingMore ? "Loading…" : `Load more (${photoTotal - photos.length} left)`}
                </button>
              </div>
            ) : null}
          </>
        )}
      </section>

      <section className="panel">
        <div className="status-head">
          <h2>Your album</h2>
        </div>
        <p className="drop-sub" style={{ marginTop: 0 }}>
          Photos are read in place from <code>{s?.event_dir || "event/"}</code> (AppleDouble{" "}
          <code>._*</code> files are skipped).
        </p>
        <div className="actions" style={{ justifyContent: "flex-start", gap: "0.6rem", flexWrap: "wrap" }}>
          <button type="button" className="btn btn-primary" onClick={onScanEvent} disabled={busy}>
            Scan &amp; index album
          </button>
          <button type="button" className="btn" onClick={onIndexPeople} disabled={busy}>
            Index people names
          </button>
          <button type="button" className="btn btn-ghost" onClick={onResume} disabled={busy}>
            Resume indexing
          </button>
        </div>
        <p className={`form-msg ${msgKind}`} aria-live="polite">
          {msg}
        </p>
      </section>

      <section className="panel">
        <form className="dropzone" onSubmit={onUpload}>
          <div
            className="dropzone-inner"
            onDragOver={(e) => {
              e.preventDefault();
              e.currentTarget.classList.add("dragover");
            }}
            onDragLeave={(e) => e.currentTarget.classList.remove("dragover")}
            onDrop={(e) => {
              e.preventDefault();
              e.currentTarget.classList.remove("dragover");
              setSelected(Array.from(e.dataTransfer.files || []));
            }}
          >
            <p className="drop-title">Or drop extra photos / a ZIP here</p>
            <p className="drop-sub">
              Optional — the main album lives in <code>event/</code>
            </p>
            <label className="btn">
              Choose files
              <input
                type="file"
                multiple
                accept="image/*,.zip"
                hidden
                onChange={(e) => setSelected(Array.from(e.target.files || []))}
              />
            </label>
          </div>
          {selected.length > 0 ? (
            <div className="file-list">
              {selected.length} file(s): {selected.slice(0, 8).map((f) => f.name).join(", ")}
              {selected.length > 8 ? ` +${selected.length - 8} more` : ""}
            </div>
          ) : null}
          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={busy || !selected.length}>
              Upload &amp; index
            </button>
          </div>
        </form>
      </section>

      <PhotoLightbox photo={lightbox} onClose={() => setLightbox(null)} />

      <section className="panel status-panel">
        <div className="status-head">
          <h2>Index status</h2>
        </div>
        <div className="meters">
          <div className="meter">
            <span className="label">Photos</span>
            <strong>{s?.total_photos ?? 0}</strong>
          </div>
          <div className="meter">
            <span className="label">Indexed</span>
            <strong>{s?.indexed_photos ?? 0}</strong>
          </div>
          <div className="meter">
            <span className="label">Faces</span>
            <strong>{s?.total_faces ?? 0}</strong>
          </div>
          <div className="meter">
            <span className="label">Pending</span>
            <strong>{s?.pending_photos ?? 0}</strong>
          </div>
        </div>
        <div className="progress-wrap">
          <div className="progress-bar" style={{ width: `${s?.percent ?? 0}%` }} />
        </div>
        <p className="status-line">{statusLine}</p>
      </section>
    </AppShell>
  );
}
