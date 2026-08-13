export type IndexStatus = {
  running: boolean;
  total: number;
  processed: number;
  faces_found: number;
  errors: number;
  current_file: string;
  message: string;
  percent: number;
  last_error: string;
  total_photos: number;
  indexed_photos: number;
  pending_photos: number;
  total_faces: number;
  error_photos: number;
  engine_ready: boolean;
  providers: string[];
  people?: Person[];
  event_dir?: string;
  people_dir?: string;
};

export type Person = {
  id: number;
  slug: string;
  name: string;
  face_count: number;
  ready: boolean;
  error?: string | null;
  thumb_url: string;
  search_url: string;
};

export type Match = {
  photo_id: number;
  score: number;
  url: string;
  thumb_url?: string;
  original_name: string;
  face_count: number;
};

export type AlbumPhoto = {
  photo_id: number;
  url: string;
  thumb_url: string;
  original_name: string;
  face_count: number;
  indexed: boolean;
  width: number | null;
  height: number | null;
};

export type Featured = {
  hero_url: string | null;
  photo_id: number | null;
};

function detailError(data: unknown): string {
  if (!data || typeof data !== "object") return "Request failed";
  const d = data as { detail?: unknown; message?: string };
  if (typeof d.detail === "string") return d.detail;
  if (Array.isArray(d.detail)) {
    return d.detail.map((x) => (x as { msg?: string }).msg || JSON.stringify(x)).join("; ");
  }
  return d.message || "Request failed";
}

async function parseJson<T>(res: Response): Promise<T> {
  const data = await res.json();
  if (!res.ok) throw new Error(detailError(data));
  return data as T;
}

function apiFetch(input: string, init: RequestInit = {}) {
  return fetch(input, { credentials: "include", ...init });
}

export async function fetchStatus(): Promise<IndexStatus> {
  const res = await apiFetch("/api/index/status");
  return parseJson(res);
}

export async function fetchFeatured(): Promise<Featured> {
  const res = await apiFetch("/api/featured");
  return parseJson(res);
}

export async function fetchPhotos(limit = 60, offset = 0) {
  const res = await apiFetch(`/api/photos?limit=${limit}&offset=${offset}`);
  return parseJson<{
    photos: AlbumPhoto[];
    total: number;
    limit: number;
    offset: number;
  }>(res);
}

export async function fetchPeople(): Promise<Person[]> {
  const res = await apiFetch("/api/people");
  const data = await parseJson<{ people: Person[] }>(res);
  return data.people;
}

export async function scanEvent() {
  const res = await apiFetch("/api/scan/event", { method: "POST" });
  return parseJson<{ added: number; indexing_started: boolean; status: IndexStatus }>(res);
}

export async function startIndexing() {
  const res = await apiFetch("/api/index/start", { method: "POST" });
  return parseJson<{ started: boolean; status: IndexStatus }>(res);
}

export async function indexPeople() {
  const res = await apiFetch("/api/people/index", { method: "POST" });
  return parseJson<{
    people_total: number;
    people_indexed: number;
    people_errors: number;
    people: Person[];
  }>(res);
}

export async function uploadFiles(files: File[]) {
  const body = new FormData();
  files.forEach((f) => body.append("files", f, f.name));
  const res = await apiFetch("/api/upload", { method: "POST", body });
  return parseJson<{
    added: number;
    skipped: number;
    indexing_started: boolean;
    status: IndexStatus;
  }>(res);
}

export async function searchSelfie(file: File, threshold: number) {
  const body = new FormData();
  body.append("file", file, file.name);
  body.append("threshold", String(threshold));
  const res = await apiFetch("/api/search", { method: "POST", body });
  return parseJson<{ matches: Match[]; message: string; query_faces: number }>(res);
}

export async function searchPerson(slug: string, threshold: number) {
  const res = await apiFetch(
    `/api/search/person/${encodeURIComponent(slug)}?threshold=${encodeURIComponent(String(threshold))}`,
    { method: "POST" },
  );
  return parseJson<{ matches: Match[]; message: string; person: Person }>(res);
}
