"""Bearer authentication with a trusted-IP allowlist for the bridge."""

from __future__ import annotations

import secrets

from fastapi import Header, HTTPException, Request


def create_require_key(config, logger):
    """Build the FastAPI dependency that protects every endpoint."""

    def require_key(request: Request, authorization: str | None = Header(default=None)) -> None:
        client_host = request.client.host if request.client else None
        if config.is_trusted_ip(client_host):
            # Allowlisted tailnet peer: Bearer auth is skipped by design.
            logger.info(
                "auth bypassed for trusted ip client=%s path=%s", client_host, request.url.path
            )
            return

        has_header = authorization is not None
        token = ""
        if has_header and authorization.startswith("Bearer "):
            token = authorization[len("Bearer ") :].strip()
        match = bool(token) and secrets.compare_digest(token, config.api_key)
        if match:
            return

        # Temporary auth diagnostics for the Muse proxy-token issue.
        # Never log the token or the server key itself.
        logger.warning(
            "auth failed header=%s bearer_len=%d hsurr_prefix=%s expected_len=%d match=%s client=%s",
            "present" if has_header else "missing",
            len(token),
            token.startswith("hsurr:"),
            len(config.api_key),
            match,
            client_host or "?",
        )
        if not token:
            raise HTTPException(status_code=401, detail="Missing bearer token")
        raise HTTPException(status_code=401, detail="Invalid bearer token")

    return require_key