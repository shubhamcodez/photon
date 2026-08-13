"""In-memory SQLAlchemy stand-in for user auth tests."""

from __future__ import annotations

import uuid

from app.auth.models import RefreshToken, User, utc_now


class AuthStore:
    def __init__(self) -> None:
        self.users_by_id: dict[uuid.UUID, User] = {}
        self.users_by_email: dict[str, User] = {}
        self.tokens: dict[str, RefreshToken] = {}

    def reset(self) -> None:
        self.users_by_id.clear()
        self.users_by_email.clear()
        self.tokens.clear()


def _expr_key(element) -> str | None:
    return getattr(element, "key", None) or getattr(element, "name", None)


def _expr_value(element):
    if element is None:
        return None
    if hasattr(element, "value"):
        return element.value
    return element


def _ingest_expr(target: dict, expr) -> None:
    clauses = getattr(expr, "clauses", None)
    if clauses:
        for clause in clauses:
            _ingest_expr(target, clause)
        return
    left = getattr(expr, "left", None)
    right = getattr(expr, "right", None)
    key = _expr_key(left)
    if key is None:
        return
    target[key] = _expr_value(right)


class _MemoryQuery:
    def __init__(self, store: AuthStore, model: type) -> None:
        self._store = store
        self._model = model
        self._eq: dict = {}

    def filter_by(self, **kwargs):
        self._eq.update(kwargs)
        return self

    def filter(self, *exprs):
        for expr in exprs:
            _ingest_expr(self._eq, expr)
        return self

    def first(self):
        rows = self.all()
        return rows[0] if rows else None

    def all(self):
        if self._model is User:
            rows = list(self._store.users_by_id.values())
        elif self._model is RefreshToken:
            rows = list(self._store.tokens.values())
        else:
            return []
        return [row for row in rows if self._matches(row)]

    def _matches(self, obj) -> bool:
        for key, expected in self._eq.items():
            if getattr(obj, key, None) != expected:
                return False
        return True


class MemorySession:
    def __init__(self, store: AuthStore) -> None:
        self._store = store
        self._pending: list[object] = []

    def query(self, model):
        return _MemoryQuery(self._store, model)

    def add(self, obj) -> None:
        if isinstance(obj, User):
            if obj.id is None:
                obj.id = uuid.uuid4()
            if obj.created_at is None:
                obj.created_at = utc_now()
            if obj.updated_at is None:
                obj.updated_at = utc_now()
            if obj.email_verified is None:
                obj.email_verified = False
            if not obj.role:
                obj.role = "user"
        if isinstance(obj, RefreshToken) and obj.revoked is None:
            obj.revoked = False
        self._pending.append(obj)

    def flush(self) -> None:
        self._commit_pending()

    def commit(self) -> None:
        self._commit_pending()

    def rollback(self) -> None:
        self._pending.clear()

    def close(self) -> None:
        pass

    def expunge(self, _obj) -> None:
        pass

    def _commit_pending(self) -> None:
        for obj in self._pending:
            if isinstance(obj, User):
                self._store.users_by_id[obj.id] = obj
                self._store.users_by_email[obj.email] = obj
            elif isinstance(obj, RefreshToken):
                self._store.tokens[obj.token] = obj
        self._pending.clear()
