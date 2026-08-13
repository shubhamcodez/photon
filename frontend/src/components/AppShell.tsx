import { Link, NavLink, useNavigate } from "react-router-dom";
import type { ReactNode } from "react";
import { useAuth } from "../AuthContext";

type Props = {
  children: ReactNode;
};

export default function AppShell({ children }: Props) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function onLogout() {
    await logout();
    navigate("/");
  }

  return (
    <div className="page">
      <header className="top">
        <Link className="brand" to="/">
          Photon
        </Link>
        <nav>
          <NavLink to="/search" className={({ isActive }) => (isActive ? "active" : undefined)}>
            Find photos
          </NavLink>
          {user ? (
            <NavLink to="/album" className={({ isActive }) => (isActive ? "active" : undefined)}>
              Album
            </NavLink>
          ) : null}
          {user ? (
            <button type="button" className="nav-text-btn" onClick={onLogout}>
              Sign out
            </button>
          ) : (
            <>
              <NavLink to="/login" className={({ isActive }) => (isActive ? "active" : undefined)}>
                Sign in
              </NavLink>
              <NavLink to="/signup" className={({ isActive }) => (isActive ? "active" : undefined)}>
                Create account
              </NavLink>
            </>
          )}
        </nav>
      </header>
      <main>{children}</main>
      <footer className="foot">Photon · private photo sharing</footer>
    </div>
  );
}
