# discord-football-goals

Discord webhook bot that watches r/soccer for Premier League goal clips and posts them into a channel with the scoring team's colour and badge. It also polls ESPN for match-day schedules, kick-offs, full-time scores, and fallback goal alerts when Reddit is slow.

## How it works

Every 10 seconds the bot checks the newest posts on r/soccer (read-only via `asyncpraw`). If a post is recent, mentions a tracked Premier League club, looks like a goal post, and points to a known clip host, it posts a Discord embed styled with the scoring team's colour and crest.

It then tries to pull out a direct MP4 link so Discord plays the clip inline instead of making everyone click through ad-heavy mirror pages. It handles direct `.mp4` links, Reddit-hosted videos, `streamff`, `streamin`, `dubz`, and `streamable`, retrying for a few minutes if the host is still processing the upload. URLs that redirect to Cloudflare abuse placeholders get binned.

To stop the channel getting flooded by mirror reposts, posted clips are deduplicated by URL and by a canonical `(match, score, minute)` key stored in pickle files under `data/`.

Alongside Reddit, the bot polls ESPN's Premier League feed (`eng.1`) for:

- daily fixture list at 08:00 UK time
- kick-off alerts, batched when multiple matches start together
- full-time score posts
- goal alerts as a fallback if ESPN spots a goal and nothing turns up on r/soccer within 30 seconds (if a Reddit clip lands later, it skips the repeat embed and just drops the MP4)

If your server watches matches on a slightly delayed stream, set `POST_DELAY_SECONDS` so the bot holds back goal alerts instead of spoiling them.

## Setup

Create a `.env` file in the repo root:

```env
CLIENT_ID=your_reddit_client_id
CLIENT_SECRET=your_reddit_client_secret
USER_AGENT=discord-football-goals/1.0 by your_username
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
```

Optional settings:

- `DISCORD_USERNAME` - webhook display name (default `Ally`)
- `DISCORD_AVATAR_URL` - webhook avatar image URL
- `POST_AGE_MINUTES` - ignore Reddit posts older than this many minutes (default `5`)
- `POST_DELAY_SECONDS` - delay goal posts by N seconds so stream viewers don't get spoiled (default `0`)

## Running it

Needs Python 3.11+ and `uv`:

```bash
uv sync --frozen
uv run python -m src.main
```

That starts the FastAPI app on `http://127.0.0.1:8000` with the polling loop running in the background. There's a `/health` endpoint and a `/check` endpoint if you want to trigger a Reddit poll manually.

For quick manual checks against live Reddit posts without waiting for a match:

```bash
uv run python -m src.main --test-hours 2
uv run python -m src.main --test-threads <thread_id>
```

Or run it in Docker (listens on port 8080):

```bash
docker build -t discord-football-goals .
docker run --env-file .env -p 8080:8080 discord-football-goals
```

Mount `/app/data` if you want deduplication state to survive container restarts.

## Notes

Tracked Premier League clubs live in [`src/config/teams.py`](src/config/teams.py) and need updating each summer when teams go up and down.

- [`AGENTS.md`](AGENTS.md) - repo layout, gotchas, and dev commands for coding agents working in here
