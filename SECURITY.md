# Security policy

## Scope and deployment assumptions

The ASCL AI Assistance Tool is designed for a **closed lab network**. The API binds to `0.0.0.0:8080`, `/v1/*` routes are unauthenticated, and CORS allows any origin so the kiosk can be opened from lab devices. Only `/admin/*` requires a token (`X-Admin-Token`).

Do not expose port 8080 to the internet or to untrusted networks. If wider access is ever needed, place the service behind a reverse proxy with TLS and authentication, restrict `allow_origins` in `src/ascl/api/server.py`, and bind to a specific interface with `ASCL_HOST`.

## Secrets

- The only runtime secret is `ASCL_ADMIN_TOKEN` in `.env`. `.env` and every `.env.*` file except `.env.example` are git-ignored; never commit them.
- Generate tokens with `python3 -c "import secrets; print(secrets.token_hex(32))"` and rotate if exposed.
- Never place GitHub personal access tokens on the Jetson or in scripts. If a token is exposed, revoke it immediately at <https://github.com/settings/tokens>.
- Use `ops/ascl_save_final.sh` for backups: it refuses to produce a shareable archive that contains the live token, a GitHub token, a private key or an `.env` file.

## Data protection

- All inference is local; no visitor audio or text leaves the device.
- Uploaded voice clips are processed in memory and not stored by the API.
- The privacy classifier refuses private-intent questions before retrieval, and passages tagged `private` are never returned.
- The knowledge base must contain only information approved for visitors.

## Known limitations

| Area | Current state | Recommended hardening |
|---|---|---|
| API authentication | None on `/v1/*` | Reverse proxy with auth if exposed beyond the lab |
| CORS | `*` | Restrict to the kiosk origin |
| Admin token check | Plain string comparison | `hmac.compare_digest` |
| Rate limiting | None | Proxy-level limits |
| systemd hardening | `NoNewPrivileges`, `ProtectSystem=full`, `ProtectHome=read-only` | Add `ReadWritePaths` for the project only |

## Reporting

This is a private repository. Report vulnerabilities directly to the repository owner (Automated Systems and Computing Lab, Prince Sultan University), not in a public channel. Include affected component, reproduction steps and impact. Expect acknowledgement within 7 days.
