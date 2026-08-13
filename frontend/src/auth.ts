export type AuthUser = {
  id: string;
  firstName: string;
  lastName: string;
  email: string;
  phone: string | null;
  role: string;
  emailVerified: boolean;
  createdAt: string | null;
};

const DEVICE_KEY = "photon_device_id";
const SESSION_HINT_KEY = "photon_session";
const USER_CACHE_KEY = "photon_user";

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
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(detailError(data));
  return data as T;
}

export function getDeviceId(): string {
  let id = localStorage.getItem(DEVICE_KEY);
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem(DEVICE_KEY, id);
  }
  return id;
}

export function setSessionHint(user: AuthUser) {
  localStorage.setItem(SESSION_HINT_KEY, "1");
  localStorage.setItem(USER_CACHE_KEY, JSON.stringify(user));
}

export function clearSessionHint() {
  localStorage.removeItem(SESSION_HINT_KEY);
  localStorage.removeItem(USER_CACHE_KEY);
}

export function cachedUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_CACHE_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

type AuthResponse = {
  success: boolean;
  message: string;
  data: AuthUser;
};

export async function signupUser(input: {
  firstName: string;
  lastName: string;
  email: string;
  password: string;
  phone?: string;
}): Promise<AuthUser> {
  const res = await fetch("/api/auth/signup", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...input, device_id: getDeviceId() }),
  });
  const data = await parseJson<AuthResponse>(res);
  setSessionHint(data.data);
  return data.data;
}

export async function loginUser(email: string, password: string): Promise<AuthUser> {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, device_id: getDeviceId() }),
  });
  const data = await parseJson<AuthResponse>(res);
  setSessionHint(data.data);
  return data.data;
}

export async function logoutUser(): Promise<void> {
  await fetch("/api/auth/logout", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ device_id: getDeviceId() }),
  });
  clearSessionHint();
}

export async function fetchCurrentUser(): Promise<AuthUser | null> {
  const res = await fetch("/api/auth/me", { credentials: "include" });
  if (res.status === 401) {
    clearSessionHint();
    return null;
  }
  const data = await parseJson<{ success: boolean; data: AuthUser }>(res);
  setSessionHint(data.data);
  return data.data;
}
