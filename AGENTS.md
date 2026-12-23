# AGENTS.md

Guide for coding agents working in `discord-football-goals`.

## Dev commands

```bash
uv sync --frozen
uv run pytest
uv run ruff check .
uv run ty check src/
```

`pytest.ini` sets `testpaths = tests` and `addopts = -v --tb=short`. `tests/conftest.py` has an autouse fixture (`isolate_runtime_state`) that resets `posted_urls` and `posted_scores` and stubs out Discord webhooks, MP4 extraction, and `save_data`, so tests run offline without touching disk or hitting external APIs.

CI runs `uv run ruff check .` (`.github/workflows/lint.yml`) and `uv run ty check src/` (`.github/workflows/typecheck.yml`) on Python 3.11. Note that pytest is not currently wired into CI, so always run `uv run pytest` locally before pushing.

Run the app locally:

```bash
uv run python -m src.main
# or as in Docker:
uv run uvicorn src.main:app --host 0.0.0.0 --port 8080
```

## Repository layout

```text
src/
  main.py                              # FastAPI app, lifespan 10s poll loop, /health, /check, CLI test flags
  config/
    __init__.py                        # .env loading, env vars, DATA_DIR/LOG_DIR paths
    competitions.py                    # Competition dataclass & registry (currently EPL / eng.1 only)
    teams.py                           # Tracked club names, aliases, colours, badge URLs
    filters.py                         # Allowed video host base_domains set
  services/
    reddit_service.py                  # asyncpraw client, find_team_in_title(), extract_mp4_link()
    video_service.py                   # VideoExtractor for streamff/streamin/dubz/streamable + HEAD validation
    discord_service.py                 # post_to_discord() embed sender & post_mp4_link() raw URL sender
    espn_service.py                    # espn-sports-api wrapper (fetch_matches_for_date, goal/event parsing)
    match_notification_service.py      # Daily 08:00 UK schedule, batched kick-offs, full-time, ESPN goal fallback
  utils/
    score_utils.py                     # normalize_team_name(), extract_goal_info(), canonical keys, dedup
    match_utils.py                     # ESPN->config team mapping, Europe/London time formatting
    url_utils.py                       # get_domain_info() and get_base_domain() against filters.base_domains
    persistence.py                     # Pickle save_data()/load_data() with datetime->ISO conversion
    logger.py                          # Rotating file + stdout loggers under logs/
tests/                                 # Pytest + pytest-asyncio unit test suite (offline)
Dockerfile                             # Python 3.11-slim + uv, runs uvicorn on port 8080
```

## Key invariants and gotchas

1. **Pre-marking before `POST_DELAY_SECONDS`**:
   - Both `process_submission()` (`src/main.py`) and `_post_goal_fallback()` (`src/services/match_notification_service.py`) write their dedup keys (`posted_scores` / `espn_covered_goals`) *before* sleeping for `POST_DELAY_SECONDS`. Do not move the write after the sleep, or the Reddit and ESPN pipelines will race and double-post the same goal.
2. **Cross-source goal dedup (`src/main.py`, `match_notification_service.py`, `score_utils.py`)**:
   - Canonical keys are prefixed with `{competition_id}:` (e.g. `epl:{team_a}_vs_{team_b}_{score}_{minute}`). `migrate_legacy_scores()` runs at import time in `src/main.py` to prefix unprefixed keys with `epl:`.
   - Matching between ESPN and Reddit checks same competition + sorted team pair, and considers it a match if either total goals (`total_goals()`) match or the minute is within +/- 2 minutes (ESPN and Reddit clocks often drift).
   - When ESPN has already announced a goal, the Reddit path still extracts and posts the MP4 link, skipping only the duplicate embed.
3. **ESPN error propagation (`espn_service.py`, `match_notification_service.py`)**:
   - `fetch_matches_for_date()` must re-raise on API/network failure rather than returning `[]`. An empty list tells `_post_daily_schedule()` that there are no matches today and marks the day as posted; raising prevents a transient outage at 08:00 UK from suppressing the schedule all day.
4. **Two places define Premier League teams**:
   - Club matching, colours, and badges live in `src/config/teams.py` (`premier_league_teams`), while canonical name/alias normalization for dedup and ESPN mapping lives in `normalize_team_name()` in `src/utils/score_utils.py`. Seasonal promotion/relegation updates must touch both (and `tests/test_competitions.py`).
   - Keep the `"newcastle jets"` guard in `reddit_service.py` so A-League posts do not match Newcastle United.
5. **MP4 validation and compression (`video_service.py`, `pyproject.toml`)**:
   - `validate_mp4_url()` checks `RESTRICTED_CONTENT_HOSTS` (e.g. `cloudflare-terms-of-service-abuse.com`) because DMCA/abuse redirects still return HTTP 200 with `video/mp4`.
   - Keep `Brotli` in `pyproject.toml` dependencies; `aiohttp` needs it to decode Brotli responses from `streamff.com`.
   - `src/config/filters.py` lists all allowed `base_domains` for accepting a Reddit post, while `VideoExtractor.extract_mp4_url()` has dedicated extractors for `streamff`, `streamin`, `dubz`, and `streamable` (direct `.mp4` and Reddit videos are handled in `reddit_service.py`).
6. **Own goals in ESPN parser (`espn_service.py`)**:
   - `_parse_goal_events()` intentionally skips `"own goal"` events.
7. **State persistence**:
   - Runtime state lives in `data/*.pkl` (`posted_urls.pkl`, `posted_scores.pkl`, `match_states.pkl`, `daily_schedule_posted.pkl`, `notified_events.pkl`, `known_goals.pkl`, `pending_goals.pkl`, `espn_covered_goals.pkl`). All `*.pkl` and `*.log` files are gitignored.
   - `match_notification_service.py` also reads optional stream-link config via `STREAMS_URL` and `STREAMS_PASSWORD_FILE` in `src/config/__init__.py`.

## Style and conventions

- Python 3.11+, dependencies managed via `uv` (`pyproject.toml` + `uv.lock`).
- Lint with `uv run ruff check .` and type-check with `uv run ty check src/`.
- Keep `tests/` completely offline; do not make live Reddit, ESPN, or Discord requests in unit tests.
- Follow conventional commits (`feat:`, `fix:`, `test:`, `chore:`, `docs:`).
