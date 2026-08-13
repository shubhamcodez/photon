import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../AuthContext";
import AppShell from "../components/AppShell";

function safeRedirect(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) return "/album";
  return raw;
}

export default function SignupPage() {
  const { signup } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    if (password !== confirmPassword) {
      setError("Passwords do not match");
      return;
    }
    setBusy(true);
    try {
      await signup({
        firstName,
        lastName,
        email,
        password,
        phone: phone.trim() || undefined,
      });
      navigate(safeRedirect(params.get("redirect")), { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create account");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell>
      <section className="hero-block">
        <h1>Create an account</h1>
        <p className="lede">Anyone can share an album, then let people find themselves in the photos.</p>
      </section>
      <section className="panel auth-panel">
        <form className="auth-form" onSubmit={onSubmit}>
          <div className="auth-grid">
            <div>
              <label className="auth-label" htmlFor="signup-first">
                First name
              </label>
              <input
                id="signup-first"
                className="auth-input"
                autoComplete="given-name"
                required
                minLength={2}
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
              />
            </div>
            <div>
              <label className="auth-label" htmlFor="signup-last">
                Last name
              </label>
              <input
                id="signup-last"
                className="auth-input"
                autoComplete="family-name"
                required
                minLength={2}
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
              />
            </div>
          </div>
          <label className="auth-label" htmlFor="signup-email">
            Email
          </label>
          <input
            id="signup-email"
            className="auth-input"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <label className="auth-label" htmlFor="signup-phone">
            Phone <span className="auth-optional">(optional)</span>
          </label>
          <input
            id="signup-phone"
            className="auth-input"
            type="tel"
            autoComplete="tel"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
          />
          <label className="auth-label" htmlFor="signup-password">
            Password
          </label>
          <div className="auth-password-row">
            <input
              id="signup-password"
              className="auth-input"
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => setShowPassword((v) => !v)}
            >
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
          <p className="auth-hint">At least 8 characters, with upper, lower, and a number.</p>
          <label className="auth-label" htmlFor="signup-confirm">
            Confirm password
          </label>
          <input
            id="signup-confirm"
            className="auth-input"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            required
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
          />
          {error ? (
            <p className="form-msg error" role="alert">
              {error}
            </p>
          ) : null}
          <div className="actions" style={{ justifyContent: "flex-start" }}>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? "Creating account…" : "Create account"}
            </button>
          </div>
        </form>
        <p className="auth-switch">
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </section>
    </AppShell>
  );
}
