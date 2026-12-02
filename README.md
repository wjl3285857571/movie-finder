<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.png" />
    <img src="docs/assets/logo.png" alt="movie-finder" width="560" />
  </picture>
</p>

<p align="center">
  <strong>Name the movie — your agent searches, verifies every link, ranks by quality, saves it, and matches the subtitles.</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/tests-29%20passed-brightgreen.svg" alt="Tests: 29 passed" />
  <img src="https://img.shields.io/badge/version-2.1.0-informational.svg" alt="Version: 2.1.0" />
</p>

<p align="center">
  <strong>English</strong> | <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.png" />
    <img src="docs/assets/banner.png" alt="movie-finder banner" width="100%" />
  </picture>
</p>

movie-finder is a movie/TV resource + subtitle workflow skill for AI agents. It chains the whole errand into one pipeline: **search for sources → verify every link → rank by quality → save to cloud drive → fetch subtitles → upload subtitles**. Drop it into your agent as a skill and it works out of the box — every mechanical step is sunk into a zero-dependency, pure-stdlib Python CLI (`scripts/mf.py`), so the agent never improvises code mid-task. Every link is verified before it is reported, and anything that can't be verified is reported as unknown — never guessed.

| You have | You say to your agent | You get |
|---|---|---|
| A **movie / series / anime** you want to watch (just the title) | "Find 《＊＊＊》 for me" | A candidate list with every link verified and ranked by quality, plus a clear recommendation; saved to your drive once you approve |
| A **cloud-drive share link** (not sure it's still alive) | "Check if this link is still alive" | An honest alive / dead / half-dead verdict — or "unknown" when the evidence isn't there; no guessing |
| A **saved video** whose subtitles are wrong or missing | "The subtitles are off, get me another version" | Subtitles re-matched to your exact release (bilingual > styled > official Simplified), encoding- and timing-checked, then uploaded |
| A **series you're following** | "Has 《＊＊＊》 been updated?" | Only the new episodes saved, with subtitles matched for them |

---

## Quick start

```bash
# Hermes Agent
git clone https://github.com/wjl3285857571/movie-finder.git \
  ~/.hermes/skills/media/movie-finder

# Other Agent Skills clients: clone the whole repo into your skills directory,
# keeping the directory name movie-finder
# (it must contain SKILL.md, scripts/ and references/ — do not copy SKILL.md alone)
git clone https://github.com/wjl3285857571/movie-finder.git \
  <your skills directory>/movie-finder
```

Then run the environment check once:

```bash
cd <movie-finder directory>
python3 scripts/mf.py doctor        # add --net to also probe core site reachability
```

Optional: install Quark's official skill to unlock auto-save and full two-layer verification (Hermes; one QR-code authorization the first time):

```bash
hermes skills install quarkclouddrive
```

It works without it too: the skill degrades to "verify + rank + hand you the links", and `mf.py verify --token-only` filters dead links with no login at all.

---

## Everyday use: just talk to your agent

Once installed as a skill, there are no commands to type in daily use. Just say it in plain words:

- "Find 《＊＊＊》 for me" → it searches, verifies every link, ranks by quality, reports a recommendation, and saves only after you confirm
- "These subtitles are badly translated" → it stays on the subtitle track — no re-downloading the video — and swaps in another version from the same site, compared by script
- "Has 《＊＊＊》 been updated?" → it saves only the new episodes and matches their subtitles

The command reference below is for standalone CLI use and for developers who want to call the tools directly.

---

## Design principles

- **Unknown means unknown**: link status is alive / dead / half-dead / unknown. Missing fields or a failed directory listing always report "unknown" — a verdict is never guessed.
- **Ranking comes with warnings**: streaming Dolby Vision tags can be fake. When a WEB release outranks a disc Remux on DV alone, the ranking output flags the DV-label trap so you can check the actual disc.
- **Unplayable is kept separate**: raw ISO / BDMV / non-Remux Blu-ray images can't be parsed by Quark, so they are sorted into "not directly playable" instead of polluting the recommendations. Anything with Remux in the name ranks normally.
- **Mechanical steps are scripted**: verification, ranking, and subtitle encoding/timing checks all live in `mf.py` — deterministic, token-cheap, and far less error-prone than agent-improvised code.

---

## What it can find, and what you get

**What it can find** — give it a title or a link:

- **Cloud-drive shares**: public share links on Quark Drive, Baidu Netdisk, 115, Xunlei, Aliyun Drive, UC, Guangya and more (resource sites + the PanSou Telegram-channel index)
- **Magnets / BT**: a BT fallback search that returns magnets directly; Quark Drive can resolve them offline
- **Subtitles**: Chinese/English bilingual, styled, and official Simplified subtitles, including Traditional-to-Simplified conversion

**What you get back**:

- A **verified candidate list**: every entry marked alive / dead / half-dead, dead links dropped instead of padded in
- A **quality ranking with a recommendation**: Dolby → resolution → tier → HDR → size, with DV-trap warnings
- **Saved files** (Quark): into the drive folder you configured; follow-ups save new episodes only
- **Matched subtitles**: normalized to UTF-8, timing spot-checked against your release, uploaded next to the video

---

## Supported cloud drives

**Search covers all of them; auto-save currently works out of the box for Quark only:**

| Drive | Find links | Auto-save | Notes |
|---|---|---|---|
| **Quark Drive** | ✅ | ✅ **Out of the box** (Hermes) | Via Quark's official `quarkclouddrive` skill: auto-save / follow updates / subtitle upload |
| Baidu / 115 / Xunlei / Aliyun / UC / Guangya | ✅ | ⚠️ Not yet | Links are found and reported; saving is manual (or bring your own tooling) |
| **Magnets / BT** | ✅ | ✅ Quark resolves offline | `mf.py bt` returns magnets directly |

---

## Compatibility

| Client | Support | Notes |
|---|---|---|
| **Hermes Agent** | ✅ Native, full | Search + subtitles, plus optional official `quarkclouddrive` for auto-save |
| **Claude Code / Cursor / etc.** | ⚠️ Bring your own tools | The client needs browser automation (e.g. Playwright MCP / Chrome DevTools MCP) and web search; without the Quark skill it degrades to "verify + rank + links" |
| **Plain terminal (no skill)** | ✅ `mf.py` standalone | `rank` / `doctor` / `subcheck` / `pansou` / `bt` / `verify --token-only` run with zero third-party dependencies |

---

## Personal configuration (update-safe)

This skill needs no API keys. Personal preferences live in exactly one place: copy the template to `references/personal.md` (already in `.gitignore`, so `git pull` updates never conflict):

```bash
cp references/personal.md.example references/personal.md
```

| Setting | Default | Notes |
|---|---|---|
| `preferred_netdisk` | `quark` | Target drive; can be `baidu` / `115` / `xunlei` / `aliyun` (non-Quark = links only) |
| `delivery_dir` | `影视/影视资源` | Drive folder to save into (must already exist) |
| `subtitle_dir` | `~/Downloads/` | Where subtitles land on your machine |
| `quality_priority` | Dolby first → resolution → Remux > BluRay > WEB-DL > WEBRip > HDTV | Ranking preference |

Optional environment variables: `MF_QUARK_CLI` (point at `quark-drive.cjs` when it's not in the default path), `MF_PANSOU_URL` (your own PanSou instance; defaults to the public one).

---

## Command reference (standalone CLI / developers)

| Command | What it does |
|---|---|
| `python3 scripts/mf.py doctor [--net] [--json]` | Environment check: local dependencies, env vars, core site reachability |
| `python3 scripts/mf.py verify <links...> [--token-only] [--json]` | Quark share verification: two layers in full mode (no-login token layer + Quark CLI copyright-cleanup check), reporting alive / dead / half-dead / unknown; `--token-only` runs just the first layer |
| `python3 scripts/mf.py rank [candidates.json] [--json]` | Rank candidates by quality (JSON from file or stdin): Dolby → resolution → tier → HDR → size, with DV-trap warnings |
| `python3 scripts/mf.py subcheck <subtitle files...> [--to-utf8 [dir]] [--json]` | Subtitle QC: encoding detection / UTF-8 conversion, fixed-timestamp sampling comparison, mainland vs. converted-Traditional wording detection |
| `python3 scripts/mf.py pansou <keyword> [--cloud quark] [--limit 15] [--json]` | PanSou search over Telegram-channel cloud-drive indexes |
| `python3 scripts/mf.py bt <keyword> [--limit 5] [--json]` | BT magnet fallback search, returning title / size / magnet |

Run the offline tests (29 cases, no network):

```bash
python3 scripts/test_mf.py
```

Real `rank` output looks like this (5 candidates in):

```text
#    RES    TIER     SIZE       TAGS         TITLE
1    2160p  WEB-DL   17.5 GB    DV/Atmos/HDR Dune.2021.2160p.WEB-DL.DDP5.1.Atmos.DV.HDR.HEVC
2    2160p  Remux    58.0 GB    HDR          Dune.2021.2160p.UHD.BluRay.REMUX.HEVC.DTS-HD.MA
3    1080p  WEBRip   3.2 GB     -            Dune.2021.1080p.WEBRip.x264
4    RES?   HDTV     1.4 GB     -            Dune.2021.HDTV.x264

Not directly playable (ISO / BDMV / raw Blu-ray images, Quark can't parse them):
  - Dune.2021.2160p.UHD.BluRay.BDMV

⚠ DV label trap: the #1 pick (WEB-DL) outranks the Remux on DV alone — check whether the actual disc has DV before trusting streaming DV tags over a disc Remux.
```

If you maintain a "public repo + local personal copy" pair, `scripts/sync.sh` syncs them (preview with `--dry-run`); regular users just `git pull`.

---

## Dependencies

| Dependency | Used for | Required |
|---|---|---|
| `python3` | Running `scripts/mf.py` and the tests | ✅ |
| `curl` | Fetching pages / downloading subtitles | ✅ (built into macOS / Linux) |
| `bsdtar` or `unrar` / `7z` | Extracting RAR / ZIP subtitle archives | ✅ (macOS ships `bsdtar`; on Linux install `libarchive-tools`) |
| `node` + `quarkclouddrive` | Quark layer-2 verification (copyright-cleanup check) and auto-save | Optional (without it, `verify` uses `--token-only` and saving is manual) |
| `Pillow` (`pip install pillow`) | Upscaling subtitle-site captcha images for the agent to read | Optional (without it, captchas are typed by hand) |
| `zhconv` (`pip install zhconv`) | Converting Traditional ASS subtitles to Simplified | Optional (only for Traditional ASS files) |
| Browser automation | Scraping SPA resource sites (showpaw / kkpans / zimuku) | Recommended (some SPA sites are unreachable without it) |

**Ownership**: the finding methodology, the subtitle workflow, and `scripts/mf.py` belong to this repo. `quarkclouddrive` is **Quark's official** third-party skill — not part of this repo; this skill only calls its CLI.

---

## Not yet supported & known limits

- **Auto-save to non-Quark drives** is not supported yet: links are still found and reported, but saving is manual.
- **Human-verification walls on some resource sites** (e.g. Cloudflare Turnstile) can't be automated past; those sites can only be opened manually as reference checks.
- **Sites that hide links behind registration / reply requirements** don't expose plaintext links to the agent.
- **Theatrical releases** (first 3–4 weeks in cinemas) usually have no HD sources on cloud drives; the skill says so honestly instead of passing off a cam copy.

If you'd like to help close any of these gaps, you're very welcome to join in — reach me through the email at the bottom, or open a PR directly.

---

## Disclaimer

This repo is a **search and save-assistance tool only — it hosts and stores nothing**: it searches publicly shared links and does not store or upload any copyrighted files. Users are responsible for confirming the legality and copyright status of anything they access, and for personal study and research use only.

## License

MIT, see [LICENSE](LICENSE). © 2026 LeoooWan

## Feedback & security reports

Suggestions, bug reports, and questions are welcome by email at **wjl3285857571@gmail.com**. Please report security issues by email as well, instead of opening a public issue. And if you'd like to help close the not-yet-supported gaps above (auto-save for other drives, and the like), you're very welcome to join in.
