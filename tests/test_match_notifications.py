from datetime import datetime, timedelta, timezone

import pytest

from src.config.competitions import EPL
from src.services import match_notification_service as notifications


@pytest.mark.asyncio
async def test_failed_fixture_fetch_does_not_mark_schedule_posted(monkeypatch):
    service = notifications.MatchNotificationService.__new__(
        notifications.MatchNotificationService
    )
    service.daily_posted = {}
    service.password_reset_today = {}

    monkeypatch.setattr(
        notifications,
        "get_current_uk_time",
        lambda: datetime(2026, 9, 20, 8, tzinfo=timezone.utc),
    )
    monkeypatch.setattr(notifications, "get_today_uk_date_str", lambda: "2026-09-20")

    def fail_fetch(competition):
        raise OSError("feed unavailable")

    monkeypatch.setattr(notifications, "fetch_todays_matches", fail_fetch)

    await service.check_and_notify()
    assert service.daily_posted == {}


@pytest.mark.asyncio
async def test_kickoff_posts_once(monkeypatch):
    service = notifications.MatchNotificationService.__new__(
        notifications.MatchNotificationService
    )
    service.notified_events = set()
    service._get_streams_password = lambda: None
    posted = []

    async def post_embed(**kwargs):
        posted.append(kwargs)
        return True

    service._post_embed = post_embed
    monkeypatch.setattr(notifications, "save_data", lambda *args: None)
    match = {
        "id": "123",
        "date": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        "status": "STATUS_IN_PROGRESS",
        "home_team": {"name": "Coventry City"},
        "away_team": {"name": "Hull City"},
    }

    await service._check_kickoffs_by_time([match], EPL)
    await service._check_kickoffs_by_time([match], EPL)

    assert len(posted) == 1
    assert posted[0]["title"] == "KICK-OFF"
    assert "Coventry City vs Hull City" in posted[0]["description"]
    assert service.notified_events == {"123_kickoff"}


def _service():
    return notifications.MatchNotificationService.__new__(
        notifications.MatchNotificationService
    )


def test_reddit_posted_goal_matches_on_goal_count_despite_minute_drift():
    posted_scores = {"epl:chelsea_vs_manchester city_2-3_82": {}}
    goal_data = {"home_score": "2", "away_score": "3"}

    assert _service()._reddit_posted_goal(
        "epl:chelsea_vs_manchester city_palmer_78", goal_data, posted_scores
    )


def test_reddit_posted_goal_ignores_different_goal_count():
    posted_scores = {"epl:chelsea_vs_manchester city_2-2_75": {}}
    goal_data = {"home_score": "2", "away_score": "3"}

    assert not _service()._reddit_posted_goal(
        "epl:chelsea_vs_manchester city_palmer_82", goal_data, posted_scores
    )


@pytest.mark.parametrize(
    "status",
    [
        "STATUS_POSTPONED",
        "STATUS_CANCELED",
        "STATUS_ABANDONED",
        "STATUS_FINAL_AET",
        "STATUS_FINAL_PEN",
    ],
)
@pytest.mark.asyncio
async def test_kickoff_skipped_for_non_playing_statuses(monkeypatch, status):
    service = _service()
    service.notified_events = set()
    service._get_streams_password = lambda: None
    posted = []

    async def post_embed(**kwargs):
        posted.append(kwargs)
        return True

    service._post_embed = post_embed
    monkeypatch.setattr(notifications, "save_data", lambda *args: None)
    match = {
        "id": "456",
        "date": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "status": status,
        "home_team": {"name": "Arsenal"},
        "away_team": {"name": "Chelsea"},
    }

    await service._check_kickoffs_by_time([match], EPL)
    assert posted == []
    assert service.notified_events == set()


@pytest.mark.asyncio
async def test_kickoff_handles_naive_iso_timestamp(monkeypatch):
    service = _service()
    service.notified_events = set()
    service._get_streams_password = lambda: None
    posted = []

    async def post_embed(**kwargs):
        posted.append(kwargs)
        return True

    service._post_embed = post_embed
    monkeypatch.setattr(notifications, "save_data", lambda *args: None)
    naive_past = (
        datetime.now(timezone.utc) - timedelta(minutes=5)
    ).replace(tzinfo=None).isoformat()
    match = {
        "id": "789",
        "date": naive_past,
        "status": "STATUS_IN_PROGRESS",
        "home_team": {"name": "Arsenal"},
        "away_team": {"name": "Chelsea"},
    }

    await service._check_kickoffs_by_time([match], EPL)
    assert len(posted) == 1


@pytest.mark.asyncio
async def test_check_for_goals_handles_none_teams():
    service = _service()
    service.known_goals = {}
    service.pending_goals = {}
    match = {
        "id": "999",
        "status": "STATUS_FIRST_HALF",
        "home_team": None,
        "away_team": None,
        "goals": [{"minute": "10", "scorer": "Saka", "team": "Arsenal"}],
    }
    await service._check_for_goals(match, EPL)
    assert service.pending_goals == {}


@pytest.mark.asyncio
async def test_post_goal_fallback_prunes_stale_covered_goals(monkeypatch):
    service = _service()
    saved = {}

    stale_ts = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    existing = {
        "epl:arsenal_vs_chelsea_10": {
            "timestamp": stale_ts,
            "scorer": "Old",
            "score": "1-0",
        }
    }
    monkeypatch.setattr(notifications, "load_data", lambda *args, **kwargs: dict(existing))
    monkeypatch.setattr(notifications, "POST_DELAY_SECONDS", 0)

    def capture_save(data, path):
        saved[path] = dict(data)

    monkeypatch.setattr(notifications, "save_data", capture_save)

    async def post_embed(**kwargs):
        return True

    service._post_embed = post_embed

    await service._post_goal_fallback(
        {
            "home_team": "Arsenal",
            "away_team": "Liverpool",
            "home_score": "1",
            "away_score": "0",
            "scorer": "Saka",
            "minute": "25",
            "scoring_team": "Arsenal",
            "competition_id": "epl",
        }
    )

    covered = saved[notifications.ESPN_COVERED_GOALS_FILE]
    assert "epl:arsenal_vs_chelsea_10" not in covered
    assert "epl:arsenal_vs_liverpool_25" in covered


@pytest.mark.asyncio
async def test_pending_goals_still_processed_when_fetch_fails(monkeypatch):
    service = _service()
    service.daily_posted = {}
    service.password_reset_today = {}
    service.pending_goals = {
        "epl:arsenal_vs_chelsea_saka_10": {
            "detected_at": (
                datetime.now(timezone.utc) - timedelta(seconds=60)
            ).isoformat(),
            "home_team": "Arsenal",
            "away_team": "Chelsea",
            "home_score": "1",
            "away_score": "0",
            "scorer": "Saka",
            "minute": "10",
            "scoring_team": "Arsenal",
            "competition_id": "epl",
        }
    }
    posted = []

    async def fake_fallback(goal_data):
        posted.append(goal_data)

    service._post_goal_fallback = fake_fallback
    monkeypatch.setattr(
        notifications,
        "get_current_uk_time",
        lambda: datetime(2026, 9, 20, 15, tzinfo=timezone.utc),
    )
    monkeypatch.setattr(notifications, "get_today_uk_date_str", lambda: "2026-09-20")
    monkeypatch.setattr(notifications, "load_data", lambda *args, **kwargs: {})
    monkeypatch.setattr(notifications, "save_data", lambda *args, **kwargs: None)

    def fail_fetch(competition):
        raise OSError("feed unavailable")

    monkeypatch.setattr(notifications, "fetch_todays_matches", fail_fetch)

    await service.check_and_notify()
    assert len(posted) == 1
    assert service.pending_goals == {}
