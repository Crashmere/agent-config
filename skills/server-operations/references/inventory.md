# Application Inventory and Shared Conventions

All 11 services run on `nas` as `root`, listen on loopback `127.0.0.1:<port>`, and are exposed under `/<app>/` via `nas` LAN HTTPS 443, `vps` HTTPS 8443 (primary public), and `ali` HTTPS 443 (compatibility public).

## Active applications on `nas`

| Service | Repo (`/root/src/<Name>`) | Prefix / Port | Runtime Root / Units | Dependencies & Upload Limits |
| --- | --- | --- | --- | --- |
| Ledger | `Crashmere/Ledger` | `/ledger/` · `18080` | `/opt/ledger` · `ledger.service` | SQLite; calls local Fabric (`18082`); 2 MiB JSON |
| FeeTable | `Crashmere/FeeTable` | `/feetable/` · `18081` | `/opt/feetable` · `feetable.service` | SQLite; 2 MiB JSON |
| Fabric | `Crashmere/Fabric` | `/fabric/` · `18082` | `/opt/fabric` · `fabric.service`, `fabric-cleanup.timer` | SQLite, `libvips`; `pre_start` runs `migrate`; 26 MiB photo upload |
| RecipeBox | `Crashmere/RecipeBox` | `/recipebox/` · `18083` | `/opt/recipebox` · `recipebox.service`, `recipebox-cleanup.timer` | SQLite, `libvips`; 26 MiB photo upload |
| Yuyan | `Crashmere/Yuyan` | `/yuyan/` · `18084` | `/opt/yuyan` · `yuyan.service` | SQLite; 26 MiB images, unlimited streaming attachments |
| ServerPortal | `Crashmere/ServerPortal` | `/portal/` · `18085` | `/opt/serverportal` · `serverportal.service` | Single `root` process (web + auth + in-process collector); 1 MiB JSON |
| AICalendar | `Crashmere/AICalendar` | `/aicalendar/` · `18086` | `/opt/aicalendar` · `aicalendar.service` | SQLite; independent Bearer `/ingest/v1/`; 1 MiB JSON |
| Aura | `Crashmere/Aura` | `/aura/` · `18087` | `/opt/aura` · `aura.service` | SQLite, `libvips`, `exiftool`, `ffmpeg`, RTX 3070 `/opt/aura/bin/image-gpu/bin/python`; 129 MiB chunks (no request buffering); Apple DMG/IPA built via GitHub Actions macOS workflow |
| Curio | `Crashmere/Curio` | `/curio/` · `18088` | `/opt/curio` · `curio.service` | SQLite, `libvips`, `exiftool`, `ffmpeg`, shares `/opt/aura/bin/image-gpu/bin/python`; 129 MiB chunks |
| Lilt | `Crashmere/Lilt` | `/lilt/` · `18089` | `/opt/lilt` · `lilt.service`, `lilt-lyrics.service` | SQLite, `libvips`, `ffmpeg` (CUDA/NVENC MV), offline SOFA/CUDA worker at `/opt/lilt/bin/lyrics-model`; 33 MiB chunks, unlimited covers |
| Folio | `Crashmere/Folio` | `/folio/` · `18090` | `/opt/folio` · `folio.service` | SQLite WAL + FTS5 trigram, `poppler-utils`/`poppler-data` (`pdftoppm`, `pdftotext`, `pdfinfo`); 33 MiB chunks, 20 MiB covers |

Use the English service names consistently across branding, titles, metadata, declarations, and docs. Keep Chinese UI labels and user content in Chinese.

## Directory layout and deployment (`scripts/deploy.sh`)

```text
/root/agent-config/    Shared global AGENTS.md and skills
/root/src/<App>/       Git source checkouts on nas
/opt/<app>/
  bin/<app>            Active static Go binary (with embedded web assets) and <app>.prev
  config/              systemd unit(s), env, nginx-location.conf, portal.json
  data/                SQLite database(s), originals, derived caches, uploads
  current-commit       Last deployed Git commit hash
```

Each project's `Makefile` invokes `bash ~/agent-config/skills/server-operations/scripts/deploy.sh`:
- `make deploy`: installs frontend deps when needed (`npm ci`), runs `deploy/release.json`'s build command, backs up `<bin>` to `<bin>.prev`, stops the service, runs optional `pre_start` (e.g. Fabric `migrate`), replaces the binary atomically, syncs systemd units and `deploy/portal.json`, starts the service, and verifies `http://127.0.0.1:<port>/healthz` (auto-reverts to `<bin>.prev` on failure).
- `make rollback`: restores `<bin>.prev`, restarts the service, and verifies `/healthz`.
- `make portal`: copies `deploy/portal.json` to `/opt/<app>/config/portal.json` and ensures `/opt/serverportal/registry.d/<app>.json` symlink (ServerPortal hot-reloads within 2 seconds).
- `make nginx`: installs `deploy/nginx-location.conf` into `/etc/nginx/app-locations/<app>.conf`, tests syntax, and reloads Nginx on `nas`. When routes change, copy the same file to `/etc/nginx/app-locations/` on `vps` and `ali` and reload Nginx there too.

Before a destructive SQLite schema migration or bulk rewrite, take a quick consistent backup first:
```sh
sqlite3 /opt/<app>/data/<db>.sqlite ".backup '/opt/<app>/data/<db>.sqlite.bak'"
```

## ServerPortal and shared authentication

- Single `root` process (`serverportal.service`) serving `/portal/`, shared device cookie authentication (`__Host-portal_device`, 400-day rolling renewal, permanent server grants), public `/portal/connect` NAS local-CA onboarding, and in-process 10-minute availability + storage/resource inspection.
- Config lives at `/opt/serverportal/config/portal.json` (private, never in Git). Allowed HTTPS Origins cover `nas` LAN HTTPS 443, `vps` HTTPS 8443, and `ali` HTTPS 443.
- Applications register dynamically via `/opt/serverportal/registry.d/<app>.json` symlinks pointing to `/opt/<app>/config/portal.json` (validated in-process by Go; no external Python validator).
- To inspect live business pages from a remote machine without logging into Portal, use `scripts/view-tunnel.sh` (tunnels gateway loopback HTTP 80 to `127.0.0.1:18180`). On `nas` directly, curl `http://127.0.0.1:<port>/...` or `http://127.0.0.1/<app>/`.

## Media & GPU policy on `nas`

Prefer the RTX 3070 Laptop GPU for supported image and video decoding, encoding, resizing, rotation, filtering, and preview generation on `nas`, keeping CPU fallbacks for unsupported formats/codecs and color-sensitive stages.
- `Aura` and `Curio` share `/opt/aura/bin/image-gpu/bin/python` (pinned CPython 3.14 + nvImageCodec/nvJPEG/CV-CUDA managed by `uv`).
- `Lilt` uses FFmpeg CUDA/NVENC for MV derivatives and its offline Python/SOFA CUDA environment at `/opt/lilt/bin/lyrics-model` for singing alignment.

## Web UI conventions (all hosted services)

- **Keyboard & focus**: block default `Tab` / `Shift+Tab` focus traversal and remove browser focus outlines/shadows/border highlights across pages, forms, menus, and dialogs. Keep text carets, selections, Ctrl/Cmd/Alt shortcuts, IME composition, and explicit user exceptions (Ledger workbench `Tab` switching and three-field cycle; Yuyan document/code indentation and table navigation).
- **Page continuity**: avoid operation-driven full-page reloads and refresh flashes. Update state in place, keep existing rendered content visible while refreshing, preserve scroll/drafts/selection, and cancel superseded async responses.
- **Service navigation**: do not add links or buttons back to ServerPortal unless the user explicitly asks.
- **Website icons & iPhone home screen**: include favicon and an opaque `180x180` PNG `apple-touch-icon` in HTML `<head>`, exempt exact icon/manifest paths from Nginx `auth_request`, and verify with `scripts/check-site-icons.py`.
- **Focused validation**: verify the affected behavior locally before deploying; avoid speculative regression suites or unnecessary test boilerplate.
