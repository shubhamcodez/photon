import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  fetchPeople,
  fetchStatus,
  indexPeople,
  searchPerson,
  searchSelfie,
  type Match,
  type Person,
} from "../api";
import { useAuth } from "../AuthContext";
import AppShell from "../components/AppShell";
import PhotoLightbox, { type LightboxPhoto } from "../components/PhotoLightbox";

export default function SearchPage() {
  const { user } = useAuth();
  const [people, setPeople] = useState<Person[]>([]);
  const [threshold, setThreshold] = useState(0.5);
  const [statusFaces, setStatusFaces] = useState(0);
  const [statusIndexed, setStatusIndexed] = useState(0);
  const [msg, setMsg] = useState("Loading…");
  const [msgKind, setMsgKind] = useState<"ok" | "error" | "">("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [matches, setMatches] = useState<Match[]>([]);
  const [resultsTitle, setResultsTitle] = useState("Matches");
  const [busy, setBusy] = useState(false);
  const [lightbox, setLightbox] = useState<LightboxPhoto | null>(null);

  useEffect(() => {
    Promise.all([fetchPeople(), fetchStatus()])
      .then(([p, s]) => {
        setPeople(p);
        setStatusFaces(s.total_faces);
        setStatusIndexed(s.indexed_photos);
        setMsg(
          s.total_faces === 0
            ? "No faces indexed yet — scan the album folder on the Album page first."
            : `${s.total_faces} faces across ${s.indexed_photos} photos ready to search.`,
        );
        setMsgKind("");
      })
      .catch((err: Error) => {
        setMsg(err.message);
        setMsgKind("error");
      });
  }, []);

  const fileLabel = useMemo(() => file?.name || "Or choose a selfie", [file]);

  async function onPersonClick(person: Person) {
    setBusy(true);
    setMsg(`Searching for ${person.name}…`);
    setMsgKind("");
    try {
      const data = await searchPerson(person.slug, threshold);
      setMsg(data.message);
      setMsgKind("ok");
      setMatches(data.matches);
      setResultsTitle(`Matches · ${person.name}`);
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
      setMsgKind("error");
    } finally {
      setBusy(false);
    }
  }

  async function onRefreshPeople() {
    setMsg("Indexing people…");
    setMsgKind("");
    try {
      const data = await indexPeople();
      setPeople(data.people);
      setMsg(
        `People ready: ${data.people_indexed}/${data.people_total}. Click a person to search.`,
      );
      setMsgKind("ok");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
      setMsgKind("error");
    }
  }

  async function onSelfieSearch(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setMsg("Searching…");
    setMsgKind("");
    try {
      const data = await searchSelfie(file, threshold);
      setMsg(data.message);
      setMsgKind("ok");
      setMatches(data.matches);
      setResultsTitle("Matches · selfie");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
      setMsgKind("error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell>
      <section className="hero-block">
        <h1>Find photos</h1>
        <p className="lede">Pick your name, or upload a selfie to collect every frame you’re in.</p>
      </section>

      <section className="panel">
        <div className="status-head">
          <h2>People</h2>
          {user ? (
            <button type="button" className="btn btn-ghost" onClick={onRefreshPeople}>
              Re-index people
            </button>
          ) : null}
        </div>
        <div className="people-grid">
          {people.length === 0 ? (
            <p className="drop-sub">
              No people photos found in <code>people/</code>.
            </p>
          ) : (
            people.map((person) => (
              <button
                key={person.slug}
                type="button"
                className={`person-card${person.ready ? "" : " is-pending"}`}
                onClick={() => onPersonClick(person)}
                disabled={busy}
              >
                <img src={person.thumb_url} alt={person.name} loading="lazy" />
                <span>{person.name}</span>
              </button>
            ))
          )}
        </div>
      </section>

      <section className="panel">
        <form className="search-form" onSubmit={onSelfieSearch}>
          <div className="search-row">
            <label className="selfie-pick">
              <input
                type="file"
                accept="image/*"
                required
                onChange={(e) => {
                  const next = e.target.files?.[0] || null;
                  setFile(next);
                  setPreview(next ? URL.createObjectURL(next) : null);
                }}
              />
              <span>{fileLabel}</span>
            </label>
            <label className="threshold">
              Threshold
              <input
                type="number"
                min={0.2}
                max={0.8}
                step={0.01}
                value={threshold}
                onChange={(e) => setThreshold(Number(e.target.value))}
              />
            </label>
            <button type="submit" className="btn btn-primary" disabled={busy || !file}>
              Search selfie
            </button>
          </div>
          {preview ? (
            <div className="preview-wrap">
              <img src={preview} alt="Query preview" />
            </div>
          ) : null}
        </form>
        <p className={`form-msg ${msgKind}`} aria-live="polite">
          {msg ||
            (statusFaces
              ? `${statusFaces} faces across ${statusIndexed} photos ready to search.`
              : "")}
        </p>
      </section>

      {matches.length > 0 ? (
        <section className="results">
          <div className="results-head">
            <h2>{resultsTitle}</h2>
            <span>{matches.length} photo(s)</span>
          </div>
          <div className="grid">
            {matches.map((m, i) => (
              <button
                key={m.photo_id}
                type="button"
                className="card"
                style={{ animationDelay: `${Math.min(i, 12) * 0.03}s` }}
                onClick={() =>
                  setLightbox({
                    url: m.url,
                    thumb_url: m.thumb_url,
                    original_name: m.original_name,
                  })
                }
              >
                <img
                  src={m.thumb_url || m.url}
                  alt={m.original_name}
                  loading="lazy"
                  decoding="async"
                />
                <div className="meta">
                  <span title={m.original_name}>
                    {m.original_name.length > 18
                      ? `${m.original_name.slice(0, 17)}…`
                      : m.original_name}
                  </span>
                  <span className="score">{(m.score * 100).toFixed(1)}%</span>
                </div>
              </button>
            ))}
          </div>
        </section>
      ) : null}

      <PhotoLightbox photo={lightbox} onClose={() => setLightbox(null)} />
    </AppShell>
  );
}
