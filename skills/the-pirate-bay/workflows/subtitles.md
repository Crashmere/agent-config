# Workflow: Search and Select Subtitles (SubHD)

Use this workflow after choosing a movie or TV release to find matching subtitles on SubHD, select the best version for the release, and hand off the download link (or remux downloaded subtitles into MKV).

## 1. Domains

- Primary (Traditional Chinese UI): `https://subhdtw.com/`
- Simplified Chinese mirror: `https://subhd.me/`
- Fallback mirror (listed in site banner): `https://subhd.one/`

## 2. Search for Candidates

SubHD supports direct URL search (use `--http1.1` if `curl` hits transient TLS/schannel disconnects on Windows):

```bash
curl -sSL --http1.1 -m 15 "https://subhdtw.com/search/<QUERY>" \
  -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
```

Query tips:
- Search by original English title first (e.g., `Inception`, `Interstellar`), then Chinese title or release year if results are noisy or empty.
- For TV shows, include the season (e.g., `Breaking Bad S01`).
- Key elements in search result HTML:
  - `/d/<id>` — movie/show entry page (Douban ID)
  - `/a/<sid>` — individual subtitle detail page
  - Badges such as `官方字幕` (official subtitle)
  - Uploader / fansub group (`/u/<name>`)

To inspect all subtitles for a specific movie/show, open or fetch `https://subhdtw.com/d/<id>`.

## 3. Select the Best Subtitle Version

Match candidates against the chosen torrent release name before handing links to the user:

1. **Release & source match (highest priority)** — Match the source type first (`WEB-DL` / `WEBRip` vs `BluRay` / `REMUX` vs `HDTV`). A mismatch often causes constant offset or different cuts/frame rates.
2. **Release group & edition** — Prefer exact group matches (e.g., `YTS`, `RARBG`, `SPARKS`, `FGT`, `FLUX`) and edition tags (`Extended`, `Director's Cut`, `IMAX`, `Unrated`, `Theatrical`).
3. **Runtime / FPS** — Check whether the subtitle matches the video frame rate (e.g., `23.976` vs `25` fps) and runtime.
4. **Source quality & reputation** — Prefer:
   - `官方字幕` (official streaming/Blu-ray tracks) when available;
   - Reputable fansub groups (`字幕组`) with high download counts or clear revision notes;
   - Clean, reviewed uploads over machine-translated duplicates.
5. **Language & format** — Pick according to user preference (e.g., `简英双语` / `简体` / `繁体` / `英文`), and prefer text formats (`.ass` / `.srt`) over image formats (`.sup` / `idx+sub`) unless styled/Blu-ray bitmap subtitles are explicitly desired.

Present the top 1–3 candidates in a compact comparison table with:
- Detail page URL (`https://subhdtw.com/a/<sid>`)
- Release / source match note
- Language & format (if shown)
- Official badge / uploader / download count
- Why it is recommended (plus a backup option in case sync is off)

## 4. Human Verification Boundary (Download Step)

SubHD subtitle detail pages (`/a/<sid>`) require **human verification (CAPTCHA)** before previewing or downloading (`subtitle-prepare-download`, `data-verify-title="人機驗證"`).

- **Do NOT attempt to solve, bypass, automate, or work around the CAPTCHA.**
- Pause after presenting the ranked candidate `/a/<sid>` links and ask the user to open the chosen link in a browser, complete verification, and download the subtitle file/archive locally.

## 5. Optional: Remux Downloaded Subtitles into MKV

> **Kino handoff**: If the downloaded subtitle is intended for the personal Kino library (`kino-import`), **skip MKV remuxing** and upload the external `.ass` / `.srt` file directly via `kino-import` (`upload-subtitle` / `batch-subtitles`) so multi-GB media files are not rewritten unnecessarily.

Once the user places the subtitle file (`.srt` / `.ass` / `.sup`) locally, verify encoding (convert legacy GBK/Big5 text subtitles to UTF-8 if needed) and remux losslessly without re-encoding video or audio:

- Using `mkvmerge` (recommended for MKV):
  ```bash
  mkvmerge -o "output.mkv" "input.mkv" \
    --language 0:chi --track-name "0:简体中文" --default-track-flag 0:yes "subtitle.srt"
  ```
- Using `ffmpeg`:
  ```bash
  ffmpeg -i "input.mkv" -i "subtitle.srt" \
    -map 0 -map 1 -c copy \
    -metadata:s:s:0 language=chi -metadata:s:s:0 title="简体中文" \
    "output.mkv"
  ```

After remuxing, verify stream list, duration, subtitle track language/default flag, and spot-check sync at the start, middle, and end before deleting temporary files.
