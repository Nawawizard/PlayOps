"""Request-scoped context used to stamp created_by/updated_by and audit logs.

The actor is always derived from the authenticated session on the server.
Clients cannot supply or override it.
"""

import uuid
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class RequestContext:
    user_id: uuid.UUID | None = None
    reason: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    request_id: str | None = None


_ctx: ContextVar[RequestContext | None] = ContextVar("playops_request_ctx", default=None)


def get_context() -> RequestContext:
    ctx = _ctx.get()
    if ctx is None:
        ctx = RequestContext()
        _ctx.set(ctx)
    return ctx


def set_context(ctx: RequestContext) -> None:
    _ctx.set(ctx)


def set_reason(reason: str | None) -> None:
    get_context().reason = reason
