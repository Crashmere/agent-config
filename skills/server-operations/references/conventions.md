<a id="共享部署约定"></a>

# Shared Deployment Conventions

These are the shared contracts for the NAS application host and ALI/VPS gateways. [Current-state](current-state.md) records the actual cutover phase; [NAS migration](nas-migration.md) owns cross-host traffic and recovery. Do not add frameworks, containers, database services, or orchestration platforms merely for uniformity or turn project-specific behavior into a mandatory requirement for all projects.

<a id="职责划分"></a>

## Responsibilities

| Layer | Maintained in | Responsibility |
| --- | --- | --- |
| General agent behavior | agent-config/AGENTS.md | Safety boundaries and skill routing; no application details |
| Shared server | This skill's references and assets | Host state, application inventory, shared entry points, rebuilding, and cross-project rules |
| Individual project | Project AGENTS.md, docs, and deploy | Business conventions, runtime configuration, data, tests, deployment, and recovery |
| Live environment | Configuration/state under /etc and /opt | Actual operation; changes must be written back to the owning source and documentation |

Solutions to common issues also have a single source: document issues that may affect multiple applications in [common-issues](common-issues.md), listing parameters by application; project documentation links there instead of copying procedures. Keep issues that affect only one application in that project.

Each configuration has only one maintained source. Server copies and necessary distribution materials are not additional sources. This skill owns the global Nginx server template; each application owns its locations. Do not place shared configuration in a business application project.

<a id="网络入口"></a>

## Network Entry Points

- NAS LAN access uses local-CA HTTPS 443. ALI public HTTPS 443 and VPS public HTTPS 8443 use their respective trusted IP certificates and forward to the same NAS instances. VPS TCP 443 remains the existing personal proxy. Applications keep `/<app>/`; gateway HTTP 80 serves ACME and fixed HTTPS redirects, including VPS `:8443`. For signing, renewal, and local inspection, see [Shared HTTPS](https.md).
- Each application listens only on its own `127.0.0.1:<port>` and registers the port in the application inventory. Check `ss -ltnp` before adding one; do not assume the inventory is complete. Do not open a separate public port for each application.
- Host-role server sources are `assets/nginx-nas.conf` and `assets/nginx-gateway.conf`, installed in the target distribution's enabled Nginx configuration. They also declare shared `keepalive` upstream blocks (`portal_auth_upstream` for `127.0.0.1:18085` with `keepalive_timeout 45s`, and `folio_upstream` for `127.0.0.1:18090` with `keepalive_timeout 60s`) so reverse-SSH tunnels avoid opening a new channel per auth subrequest or EPUB asset request. Authenticated HTTPS and loopback-only HTTP inspection include `/etc/nginx/app-locations/*.conf`, distributed from each application's route source. HTTPS root/unassigned paths redirect to `/portal/`; unassigned loopback inspection paths return 404.
- When changing the shared server, check every location's matching, rewriting, Host, forwarded headers, static assets, and deep links. Whether the trailing slash in `proxy_pass` strips the prefix is part of each application's interface contract; do not copy it mechanically.
- Preserve full request Host/port with `$http_host` and overwrite `X-Forwarded-Proto`; VPS `:8443` must survive the upstream hop. Exact allowed Origins contain NAS, ALI, and VPS with its port. Home traffic uses relative application/media URLs and never redirects through a public gateway.
- Different paths on the same IP still share a browser origin and do not provide security isolation. Business access is protected centrally by ServerPortal device authentication; authorized devices share business data, and applications do not distinguish account roles. Portal's exact public device-setup routes distribute only the public NAS CA and instructions; see [Portal maintenance](portal.md#public-nas-device-setup). New applications must inherit shared authentication and the renewal response headers for valid device cookies. Check inheritance when changing an application's add_header directives; see portal maintenance for the procedure.
- When changing domains, TLS, shared authentication, or reverse proxies, check every application's build prefix, absolute URLs, Origin/Cookie handling, health checks, deployment, and documentation. Obtain confirmation first if the access method changes.

## Service Navigation

For all personal hosted services, including the current services on `nas` reached through `nas`, `ali`, or `vps`, do not add navigation back to ServerPortal anywhere unless the user explicitly requests it. This default applies to maintenance of existing services and creation of new services, including sidebar/footer buttons, links, menus, clickable branding, shortcuts, and programmatic return actions. Portal registration and shared device authentication remain required; login redirects are authentication behavior, not a service-navigation entry point.

## Upload Throughput and Request Limits

The shared HTTPS servers on `nas`, `vps` and `ali` use `http2_body_preread_size 4m`. This per-request receive buffer removes the observed 64 KiB HTTP/2 flow-control bottleneck for streaming uploads. It belongs to the host-role templates, `assets/nginx-nas.conf` and `assets/nginx-gateway.conf`, and is inherited by all applications. Application chunk sizes and request-body limits remain in their own repositories. Home-device bulk uploads use the NAS LAN entrance; public routes also include the home uplink and gateway transport.

| Application | Upload contract | Application Nginx request handling |
| --- | --- | --- |
| Ledger | JSON requests up to 2 MiB; no media uploader | 2 MiB body limit; default request buffering |
| FeeTable | JSON requests up to 64 KiB; no media uploader | 2 MiB body limit; default request buffering |
| Fabric | One image up to 25 MiB plus multipart overhead; processing completes before acknowledgment | 26 MiB body limit; default request buffering |
| RecipeBox | One image up to 25 MiB; processing completes before acknowledgment | 26 MiB body limit; default request buffering |
| Yuyan | Images up to 25 MiB; attachment files stream without an application-size ceiling | 26 MiB ordinary limit; only the exact attachment-upload route has no body limit and disables request buffering |
| ServerPortal | JSON controls up to 1 MiB; no photo or recovery-archive upload | 1 MiB body limit; default request buffering; response buffering disabled |
| AICalendar | Archive parts contain 384 KiB of raw gzip bytes encoded as base64 JSON | 1 MiB body limit, including the separate Bearer-authenticated ingest namespace; default request buffering |
| Aura | Original chunks up to 128 MiB, durable offset acknowledgment, complete-file SHA-256 at commit; 600-second body deadline and 660-second browser timeout | 129 MiB body limit; request buffering disabled; 660-second upstream idle timeouts |
| Curio | Original chunks up to 128 MiB, durable offset acknowledgment, complete-file SHA-256 at commit; 600-second body deadline and 660-second browser timeout | 129 MiB body limit; request buffering disabled; 660-second upstream idle timeouts |
| Lilt | Audio/MV chunks up to 32 MiB, durable offset acknowledgment, complete-file SHA-256 at commit; 600-second absolute body deadline; covers have no file-size/input-pixel ceiling and are automatically downsized to a maximum 1600-pixel side | Exact upload-session routes: 33 MiB limit; exact audio-cover routes: no request-size ceiling; both disable request buffering and retain 660-second body/upstream idle timeouts; audio/MV streams disable response buffering; ordinary routes retain 2 MiB |
| Folio | E-book chunks up to 32 MiB, durable offset acknowledgment, complete-file SHA-256 at commit; 600-second body deadline; custom covers normalized to JPEG up to 1600 px | Exact upload-session routes: 33 MiB limit, request buffering disabled, 660-second timeouts; exact cover routes: 20 MiB limit, request buffering disabled, 120-second timeouts; book file/download routes disable response buffering with 660-second timeouts; ordinary routes retain 2 MiB |

The table identifies each application's contract; its code, `deploy/nginx-location.conf` and project operations documentation are the maintenance sources for changes. Bounded JSON and photo requests can retain Nginx's default request buffering. Unlimited attachment streams and large resumable original transfers use their existing streaming paths. A receive-window change does not require enlarging other applications' file limits or removing authentication.

When investigating a slow upload, first measure the actual request and separate source export, local hashing, network transmission, durable acknowledgment, and server processing. Compare HTTP/1.1 with HTTP/2 using one synthetic payload and an isolated listener, then increase the window only until throughput approaches the same-path baseline. Measure without competing transfers, and report tunnel measurements separately from direct LAN acceptance. [HTTP/2 upload diagnosis](issues-network-proxy.md#http2-flow-control-slows-streaming-uploads) records the verified comparisons; 4 MiB removed the protocol bottleneck, and 8–16 MiB provided no sustained gain.

Check the complete request path: client chunk size and timeout, each gateway's body limit and buffering, upstream read/send timeouts, application body deadlines and durable commit. Absolute body deadlines and idle timeouts measure different phases and must be documented accordingly. An HTTP/2 window, upload concurrency guard, body-size limit or timeout is not a configured byte-per-second cap. After changes, compare every deployed application location with its repository source on NAS and both gateways, run `nginx -t`, and verify application health and unauthorized API rejection. Preserve active transfers during graceful reloads; new connections acquire the new window.

<a id="agent-查看线上真实页面"></a>

## Agents Viewing Live Pages

Business pages and APIs at user-facing entrances require a device cookie; Portal login, static assets, and the fixed public device-setup routes have their own explicit exceptions. The agent's browser and command line are not authorized, and the agent must not extract cookies from the user's browser. View live business pages through `scripts/view-tunnel.sh`, selecting the active gateway/host's loopback HTTP inspector; after migration the maintained default is VPS loopback port 80. The local endpoint is `http://127.0.0.1:18180/<app>/`, with the same paths/prefixes/deep links. Use `stop` to close the tunnel and `status` to inspect it.

- This relies on existing SSH trust and does not change public exposure or shared authentication. The local port listens only on 127.0.0.1.
- The portal at `/portal/` itself still requires login and is not accessed this way.
- These pages show real production data. Some applications' origin checks (verified for Ledger) allow write requests through the tunnel, so default to browsing, screenshots, and read-only requests. Obtain confirmation under the authorization table before writes such as saving, deleting, or importing; use a synthetic environment for functional write tests.

<a id="网站图标与手机桌面入口"></a>

## Website Icons and Home Screen Shortcuts

Confirmed by the user on 2026-09-28: automatically provide all of the following for every future website from its first delivery, as default work for a new project rather than leaving separate configuration to the user.

- Provide the site's own favicon and an opaque 180×180 PNG. Explicitly declare `rel="apple-touch-icon" sizes="180x180"` in the HTML head shared by all pages. Use the correct application prefix in paths and inspect the actual build output; do not rely on a fallback icon at the origin root. Keep the generation script and graphic sources in the project, and package the PNG with the build so the server needs no graphics build tools.
- When shared authentication is enabled, also configure anonymous GET/HEAD access to brand icons in the project's Nginx location. Enumerate only specific names; for builds with hashes, allow only strict patterns for the corresponding icon names. Keep authentication on other files, pages, APIs, and uploaded media; do not exempt the entire assets/static directory. The portal's own public login assets are handled by its Web layer.
- For applications that already use a manifest, the public manifest and every icon it references must also be independently accessible; check start_url/scope. There is no need to introduce a manifest or Service Worker solely for an iPhone icon. Do not put business data or secrets in a manifest.
- After deployment, run `scripts/check-site-icons.py --page-url <local-upstream-page> --public-url <HTTPS-app-page>`: it automatically parses icons and the manifest from real HTML and anonymously checks GET/HEAD, types, PNG dimensions, and manifest icons. It can run on the server over SSH without a login password. The script supports any new application without maintaining a central icon list. The page source must return HTML directly; for the portal, use the local `/portal/login` (which shares its head with logged-in pages), and do not treat a redirect response as a page.
- Changes to Nginx rules also require checking files and methods that should not be public in a synthetic environment (existing cases are in `scripts/test-public-icons.py`; extend the cases for new applications), followed by checks of production page redirects and unauthorized API responses. Icon checks are part of deployment acceptance, and failures must be fixed. Invoke the trusted shared scripts rather than copying their validation logic.
- Record actual resource paths, generation methods, and links to the shared rules in project AGENTS and operations documentation. Confirm the result of adding to the home screen separately on a real iPhone; do not represent desktop browser or HTTP checks as real-device tests. For troubleshooting, see [common-issues](issues-web-portal.md#missing-iphone-home-screen-icons-after-shared-authentication).

<a id="目录身份和进程"></a>

## Directories, Identities, and Processes

Source repositories and local directories use the application names `Ledger`, `FeeTable`, `Fabric`, `RecipeBox`, `Yuyan`, `ServerPortal`, `AICalendar`, `Aura`, `Curio`, `Lilt`, and `Folio`; server application directories, URL prefixes, runtime/deployment users, and systemd units use the corresponding lowercase names. Repository name capitalization does not change runtime paths.

Use these English service names consistently in application branding, browser titles, home-screen metadata, portal declarations, exports, documentation, and agent instructions. Do not introduce Chinese service names or append Chinese aliases to the brands. Chinese page labels, business fields, resource descriptions, and user content retain their own meaning and language.

```text
/opt/server-context/      Controlled copy of shared context; no credentials or runtime data
/opt/<app>/
  AGENTS.md              Project maintenance entry point
  bin/                   Programs and maintenance scripts
  config/                env, units, and application Nginx configuration
  data/                  Application data
  backups/               Legacy native-snapshot directory; not used by NAS releases or routine backups
  docs/                  Project documentation copies and source markers
  releases/              Versions and deployment results retained as needed
```

- Give each application a separate runtime user. Root manages programs, scripts, and configuration; the runtime user writes only to explicitly designated directories such as its own data and backups. Default data/backup permissions are 0700, with stricter permissions for sensitive configuration; do not treat 0644 as a general permission for secrets.
- Use systemd for persistent operation and startup at boot. Keep unit sources in the application's config directory and link them through `/etc/systemd/system/`. Logs go to the journal; locate request logs according to application/shared-entry-point responsibilities.
- Add restrictions such as `NoNewPrivileges`, `ProtectSystem`, and `ReadWritePaths` as needed, and verify that they do not prevent real operation. Do not copy an unsuitable sandbox.
- The current business applications and portal are Go programs built locally with embedded frontend assets. The server needs neither Docker, Go/Node build environments, nor a self-hosted runner; Fabric and RecipeBox additionally require the system package libvips. Aura and Curio use libvips, ExifTool, FFmpeg, and the root-owned, read-only pinned Python/NVIDIA image environment at `/opt/aura/bin/image-gpu/bin/python`, with independent workers and application-level concurrency limits. Preserve that shared runtime while either service selects it; reconstruct it from Aura's pinned installation sources rather than installing packages globally. Lilt reuses installed FFmpeg/ffprobe for single-threaded CPU AAC and CUDA/NVENC MV derivatives with CPU fallbacks; it does not select the NVIDIA image environment. Aura also bundles a locally built Swift PhotoKit companion; the Mac release build requires Apple Command Line Tools. Do not install Node on the server: build frontend assets locally and embed them in the program. Obtain user confirmation first for a new application that truly requires a Node runtime. New applications may choose technology according to their dependencies; when introducing shared runtimes/container platforms, record the impact on all applications and the maintenance cost.
- Do not remove host tools, cloud-provider agents, scheduled tasks, or user files outside the task. Identify the source of unknown units first.

<a id="数据备份与发布"></a>

## Data, Backups, and Deployment

- SQLite is an in-process library, not a global service. Each application uses separate files; applications must not share a ledger. Whether a new project uses SQLite depends on its requirements.
- Do not copy only the main file of an active WAL database. Use a complete consistent native snapshot or a verified cold copy after affected writes stop; old partial/table-selected snapshots are not full protection. Confirm the recovery point and preserve current state before actual restoration. Do not handle a startup failure by creating an empty database.
- NAS/VPS routine backups are manual full external recovery sets. Both hosts are staged and compressed into one package on NAS, then copied/read-back verified on the pinned external disk; only successful task staging is removed. No internal fallback, schedule or rotation exists. [Agent backup and recovery](backup-recovery.md) owns request defaults, progress and execution; [retention](retention.md) owns upgrade protection and temporary-state lifecycle.
- Temporary upgrade backups are conditional: capture only databases whose existing data can be deleted or overwritten by the change, and skip capture for other upgrades. Never temporarily back up non-database files. See [retention](retention.md#temporary-upgrade-backups) for database selection and capture.
- Native media hard-link snapshots are same-filesystem tools, not a USB copy strategy. Historical unit sandbox diagnosis remains in [common-issues](issues-release-backup-media.md#photo-hard-link-backups-fail-in-a-systemd-sandbox); NAS external full jobs cold-copy complete files without depending on cross-filesystem hard links.
- Every application declaration records complete data/resource coverage; project docs own its native restore/verification details. Shared docs record active hosts, external-volume readiness, and gateway recovery scope.
- Business applications use separate restricted deployment identities and dedicated local keys, not the administrator's private key or unrestricted sudo. ServerPortal continues to use administrator SSH because it manages a root collector; see [Local Deployment](release.md) for the exact boundaries. Keep SSH host identity verification on all connections.
- Normal deployments do not include production data. Design schema updates for compatibility/rollback, and do not describe program rollback as database rollback.
- On `nas`, all media processing should use the GPU wherever practical. Follow the [NAS media processing policy](nas-host.md#media-processing-policy) for supported stages, fidelity, fallback, runtime identity and shared GPU limits.
- Control build, backup, and deployment resource use on the shared machine. Build on the maintenance computer and deploy one application at a time; do not introduce unnecessary concurrency infrastructure for a single-user service.

<a id="文档卫生"></a>

## Documentation Hygiene

- Clearly distinguish "currently in use," "user confirmed," "not yet verified," and "needs improvement." Record verification dates and provide query methods for volatile values rather than accumulating process IDs, daily filenames, or transaction counts.
- Do not put combinations of server public addresses and unauthenticated paths, private keys/tokens, complete sensitive configurations, real accounts, or backups in public repositories. Use SSH aliases and secret names; required credentials are provided separately by the user or an existing secret-management system.
- Git backs up documentation and configuration templates, not data or secrets. Aura also publishes user-authorized Apple-client installation assets through GitHub Releases; its hosted client build has no production access. Rebuilding aims to reproduce the service setup; it does not promise to recover ledgers, SSH authorizations, or cloud security groups from nothing.

<a id="门户资源契约"></a>

## Portal Resource Contract

Each application owns deploy/portal.json, describing directory purposes, databases/media, ports/units, access paths, and APIs. When changing related resources, update the declaration, project docs, and shared inventory in the same commit. Local deployment uses a trusted shared validator to automatically preflight, publish the declaration, and check the portal receipt. The portal dynamically reads registry.d and does not maintain a central array of application paths. New services still need explicit resource purposes and backup contracts; ordinary additions or removals of data do not require declaration changes. See [Portal Maintenance](portal.md) for the procedure. Treat current-state as the authority on activation status; integration files in source do not mean production has already switched.

## Page Continuity

For all existing and future personal web services, including the current services on `nas` reached through `nas`, `ali` or `vps`, avoid operation-driven full-page reloads and refresh-like flashes. Apply this during new development and maintenance, including saves, deletion, import, filtering, pagination, dialog closure, retry, background polling, and internal navigation.

- Use the existing client router for internal navigation and update affected state or data in place. Ordinary forms must prevent native submission; homepage links and action buttons must not accidentally reload the document. Keep explicit cross-service/Origin navigation, authentication redirects, and user-requested reloads when their semantics require a new document.
- Retain the last valid content while refreshing an already loaded view. Do not replace it with a page-wide skeleton, clear lists before requesting replacements, or remount an editor, gallery, player or page shell because a loading flag changed. Preserve stable item identities, scroll position, drafts, text input, selection and expanded panels when the operation does not intentionally change them. Use skeletons for initial loading or a genuinely different data scope; do not present one scope's results as another's.
- Show progress near the affected control or region, without collapsing the layout. If replacement or navigation cannot be avoided, use a short fade, stable-size placeholder or existing transition to cover the visual discontinuity. Respect `prefers-reduced-motion`; animation must not delay requests, repeat on every poll, hide errors or claim completion before the server acknowledges it.
- While displaying previous results for pending filters or a changed scope, mark the region as updating and prevent actions on stale results. Cancel or ignore superseded responses so rapid operations leave the latest requested state visible. On refresh failure, retain usable content with an explicit error/retry state; never reload automatically after a write whose outcome is uncertain. Version-recovery reloads must preserve or successfully save pending edits/uploads first.
- Verify the affected operation with a delayed response, checking for document navigation, content disappearance/remount, scroll jumps and loss of local state. Check rapid requests or failed refreshes only when the changed path can encounter them. Use synthetic data for writes and retain the focused validation scope in [maintenance](maintenance.md); no full browser matrix or permanent test suite is implied.

<a id="网页键盘与焦点"></a>

## Web Keyboard and Focus

Confirmed by the user on 2026-09-30: for all existing and future web services, block Tab / Shift+Tab from moving focus between page controls by default, and remove outlines, shadows, borders, or color highlights when controls receive focus. Add exceptions only when the user explicitly requests a special behavior. The global entry point is maintained in agent-config/AGENTS.md; this section records how server projects implement it.

- Install a shared keyboard policy at application startup, covering the home page, forms, menus, dialogs, and lazy-loaded pages, so component libraries or focus-trapping logic do not take over ordinary Tab again. Do not implement it through blur, disabled controls, or hidden text carets.
- Preserve Ctrl/Command/Alt combinations, IME composition, and business selection states. Ledger's existing behavior is a user-approved exception: preserve Tab switching between the workbench's “明细” and “洞察” views, cycling among the three fields in single-entry input, and panel focus management. Preserve editing operations such as indentation and table-cell navigation in Yuyan's document body and code areas.
- Verify actual keystrokes and styles after focus; check mouse-click text input, existing shortcuts, dynamic dialogs, and desktop/narrow-screen scenarios. Do not treat this user choice as an accessibility defect and automatically restore Tab navigation or focus highlights.

<a id="个人项目验证标准"></a>

## Validation Standards for Personal Projects

Deploy after locally verifying the functionality changed in this task. Do not require a full historical regression suite or add or retain permanent tests by default. Temporary scripts may be deleted after use; retain necessary type checks in the build. Ordinary interaction failures can be fixed or the program rolled back; validate bulk rewrites/deletions, migrations, overwrite imports, and backup restoration on an isolated copy first. Keep deployment locks, conditional database protection, validation, health checks, and rollback on failure. For specific entry points and environments, see [Local Deployment](release.md).
