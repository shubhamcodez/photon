import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../AuthContext";
import { randomHeroUrl } from "../lib/heroPhotos";

export default function LandingPage() {
  const [heroUrl] = useState(() => randomHeroUrl());
  const { user } = useAuth();

  useEffect(() => {
    document.body.classList.add("is-landing");
    return () => document.body.classList.remove("is-landing");
  }, []);

  return (
    <div className="landing">
      <header className="landing-nav">
        <Link className="brand" to="/">
          Photon
        </Link>
        <nav>
          <Link to="/search">Find photos</Link>
          {user ? (
            <Link to="/album">Album</Link>
          ) : (
            <>
              <Link to="/login">Sign in</Link>
              <Link to="/signup">Create account</Link>
            </>
          )}
        </nav>
      </header>

      <section className="landing-hero" aria-label="Photo gallery hero">
        <img
          className="landing-hero-media"
          src={heroUrl}
          alt="People sharing photographs"
          fetchPriority="high"
        />
        <div className="landing-hero-veil" aria-hidden="true" />
        <div className="landing-hero-copy">
          <p className="landing-brand">Photon</p>
          <h1>Share photos. Find yourself in them.</h1>
          <p className="landing-lede">
            A private gallery where anyone can rediscover every frame they’re in.
          </p>
          <div className="landing-cta">
            <Link className="btn btn-primary" to="/search">
              Find your photos
            </Link>
            <Link className="btn btn-ghost-light" to={user ? "/album" : "/signup"}>
              {user ? "Open album tools" : "Share an album"}
            </Link>
          </div>
        </div>
      </section>

      <section className="landing-section">
        <div className="landing-section-inner">
          <h2>Made for the people in the pictures</h2>
          <p>
            Choose your name or upload a selfie — Photon matches faces across the album and
            returns every photo with you in it.
          </p>
          <Link className="btn btn-primary" to="/search">
            Open the gallery
          </Link>
        </div>
      </section>
    </div>
  );
}
