import pytest

from app.auth.pg import _sqlalchemy_url, ensure_database_exists


def test_sqlalchemy_url_rewrites_postgres_scheme():
    assert _sqlalchemy_url("postgres://u:p@localhost/photon") == (
        "postgresql+psycopg://u:p@localhost/photon"
    )


def test_sqlalchemy_url_adds_psycopg_driver():
    assert _sqlalchemy_url("postgresql://u:p@localhost/photon") == (
        "postgresql+psycopg://u:p@localhost/photon"
    )


def test_sqlalchemy_url_keeps_existing_driver():
    url = "postgresql+psycopg://u:p@localhost/photon"
    assert _sqlalchemy_url(url) == url
    assert _sqlalchemy_url("postgresql+psycopg2://u:p@localhost/photon") == (
        "postgresql+psycopg2://u:p@localhost/photon"
    )


def test_ensure_database_exists_rejects_unsafe_name():
    with pytest.raises(RuntimeError, match="simple database name"):
        ensure_database_exists("postgresql+psycopg://u:p@localhost/bad-name")
    with pytest.raises(RuntimeError, match="simple database name"):
        ensure_database_exists("postgresql+psycopg://u:p@localhost/")
