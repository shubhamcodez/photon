import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type WheelEvent } from "react";

export type LightboxPhoto = {
  url: string;
  thumb_url?: string;
  original_name: string;
};

type Props = {
  photo: LightboxPhoto | null;
  onClose: () => void;
};

const MIN_ZOOM = 1;
const MAX_ZOOM = 5;

export default function PhotoLightbox({ photo, onClose }: Props) {
  const [fullReady, setFullReady] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const dragRef = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);

  useEffect(() => {
    setFullReady(false);
    setZoom(1);
    setOffset({ x: 0, y: 0 });
  }, [photo?.url]);

  useEffect(() => {
    if (!photo) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "+" || e.key === "=") setZoom((z) => Math.min(MAX_ZOOM, z + 0.25));
      if (e.key === "-") setZoom((z) => Math.max(MIN_ZOOM, z - 0.25));
      if (e.key === "0") {
        setZoom(1);
        setOffset({ x: 0, y: 0 });
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [photo, onClose]);

  if (!photo) return null;

  const thumb = photo.thumb_url || photo.url;

  function clampZoom(next: number) {
    return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, next));
  }

  function onWheel(e: WheelEvent) {
    e.preventDefault();
    const delta = e.deltaY > 0 ? -0.15 : 0.15;
    setZoom((z) => {
      const next = clampZoom(z + delta);
      if (next <= 1) setOffset({ x: 0, y: 0 });
      return next;
    });
  }

  function onPointerDown(e: ReactPointerEvent) {
    if (zoom <= 1) return;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    dragRef.current = { x: e.clientX, y: e.clientY, ox: offset.x, oy: offset.y };
  }

  function onPointerMove(e: ReactPointerEvent) {
    const d = dragRef.current;
    if (!d) return;
    setOffset({
      x: d.ox + (e.clientX - d.x),
      y: d.oy + (e.clientY - d.y),
    });
  }

  function onPointerUp() {
    dragRef.current = null;
  }

  function onDoubleClick() {
    if (zoom > 1) {
      setZoom(1);
      setOffset({ x: 0, y: 0 });
    } else {
      setZoom(2.5);
    }
  }

  return (
    <div
      className="lightbox"
      role="dialog"
      aria-modal="true"
      aria-label={photo.original_name}
      onClick={onClose}
    >
      <div className="lightbox-toolbar" onClick={(e) => e.stopPropagation()}>
        <span className="lightbox-title" title={photo.original_name}>
          {photo.original_name}
        </span>
        <div className="lightbox-actions">
          <button
            type="button"
            className="btn btn-ghost-light"
            onClick={() =>
              setZoom((z) => {
                const next = clampZoom(z - 0.25);
                if (next <= 1) setOffset({ x: 0, y: 0 });
                return next;
              })
            }
          >
            −
          </button>
          <button
            type="button"
            className="btn btn-ghost-light"
            onClick={() => {
              setZoom(1);
              setOffset({ x: 0, y: 0 });
            }}
          >
            {Math.round(zoom * 100)}%
          </button>
          <button
            type="button"
            className="btn btn-ghost-light"
            onClick={() => setZoom((z) => clampZoom(z + 0.25))}
          >
            +
          </button>
          <a className="btn btn-ghost-light" href={photo.url} target="_blank" rel="noopener noreferrer">
            Open original
          </a>
          <button type="button" className="btn btn-ghost-light" onClick={onClose}>
            Close
          </button>
        </div>
      </div>

      <div
        className={`lightbox-stage${zoom > 1 ? " is-zoomed" : ""}`}
        onClick={(e) => e.stopPropagation()}
        onWheel={onWheel}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onDoubleClick={onDoubleClick}
      >
        {!fullReady ? (
          <img className="lightbox-img lightbox-img-thumb" src={thumb} alt="" aria-hidden="true" />
        ) : null}
        <img
          className="lightbox-img lightbox-img-full"
          src={photo.url}
          alt={photo.original_name}
          style={{
            opacity: fullReady ? 1 : 0,
            transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom})`,
          }}
          onLoad={() => setFullReady(true)}
          draggable={false}
        />
        {!fullReady ? <p className="lightbox-loading">Loading full resolution…</p> : null}
      </div>
    </div>
  );
}
