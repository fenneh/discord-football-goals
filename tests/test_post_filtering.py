"""Tests for post title filtering and ESPN coverage dedup logic."""

import pytest

from src.main import check_espn_covered_goal, contains_excluded_term, contains_goal_keyword


@pytest.mark.parametrize(
    "title",
    [
        "Salah [1] - 0 Arsenal",
        "Arsenal 0 - [1] Salah",
        "Arsenal [1-0] Liverpool",
        "Mexico 1-0 South Africa - Quinones 9'",
        "What a strike from Rashford!",
        "Header goal by Haaland",
        "Red card for the defender",
        "Second yellow card shown",
        "GOOOAL ⚽",
    ],
)
def test_contains_goal_keyword_matches_goal_titles(title):
    assert contains_goal_keyword(title) is True


@pytest.mark.parametrize(
    "title",
    [
        "Arsenal vs Liverpool - Match Thread",
        "Pre-season friendly announced",
        "Transfer news roundup",
    ],
)
def test_contains_goal_keyword_rejects_non_goal_titles(title):
    assert contains_goal_keyword(title) is False


@pytest.mark.parametrize(
    "title",
    [
        "Arsenal vs Liverpool: Pre Match Thread",
        "Arsenal vs Liverpool: Pre-Match Thread",
        "Match Thread: Arsenal vs Liverpool",
        "Post Match Thread: Arsenal 2-1 Liverpool",
        "Post-Match Thread: Arsenal 2-1 Liverpool",
        "Half Time: Arsenal 1-0 Liverpool",
        "Full Time: Arsenal 2-1 Liverpool",
        "This is a test",
    ],
)
def test_contains_excluded_term_matches_excluded_titles(title):
    assert contains_excluded_term(title) is True


@pytest.mark.parametrize(
    "title",
    [
        "Arsenal [1] - 0 Liverpool",
        "Contest winner announced",
        "Testosterone joke thread",
    ],
)
def test_contains_excluded_term_does_not_match_word_fragments(title):
    assert contains_excluded_term(title) is False


def test_check_espn_covered_goal_returns_false_when_no_data(monkeypatch):
    import src.main as main

    monkeypatch.setattr(main, "load_data", lambda *args, **kwargs: {})
    goal_info = {"team1": "Arsenal", "team2": "Liverpool", "minute": "10"}
    assert check_espn_covered_goal(goal_info) is False


def test_check_espn_covered_goal_returns_false_for_empty_goal_info():
    assert check_espn_covered_goal({}) is False
    assert check_espn_covered_goal(None) is False


def test_check_espn_covered_goal_matches_within_two_minutes(monkeypatch):
    import src.main as main

    covered = {"EPL:Arsenal_vs_Liverpool_11": {"score": ""}}
    monkeypatch.setattr(main, "load_data", lambda *args, **kwargs: covered)
    goal_info = {"team1": "Arsenal", "team2": "Liverpool", "minute": "10"}
    assert check_espn_covered_goal(goal_info, competition_id="EPL") is True


def test_check_espn_covered_goal_ignores_goals_outside_tolerance(monkeypatch):
    import src.main as main

    covered = {"EPL:Arsenal_vs_Liverpool_20": {"score": ""}}
    monkeypatch.setattr(main, "load_data", lambda *args, **kwargs: covered)
    goal_info = {"team1": "Arsenal", "team2": "Liverpool", "minute": "10"}
    assert check_espn_covered_goal(goal_info, competition_id="EPL") is False


def test_check_espn_covered_goal_handles_stoppage_time_minute(monkeypatch):
    import src.main as main

    covered = {"EPL:Arsenal_vs_Liverpool_45": {"score": ""}}
    monkeypatch.setattr(main, "load_data", lambda *args, **kwargs: covered)
    goal_info = {"team1": "Arsenal", "team2": "Liverpool", "minute": "45+2"}
    assert check_espn_covered_goal(goal_info, competition_id="EPL") is True


def test_check_espn_covered_goal_returns_false_for_different_teams(monkeypatch):
    import src.main as main

    covered = {"EPL:Arsenal_vs_Liverpool_10": {"score": ""}}
    monkeypatch.setattr(main, "load_data", lambda *args, **kwargs: covered)
    goal_info = {"team1": "Chelsea", "team2": "Liverpool", "minute": "10"}
    assert check_espn_covered_goal(goal_info, competition_id="EPL") is False


def test_check_espn_covered_goal_matches_on_goal_count_despite_minute_drift(monkeypatch):
    import src.main as main

    covered = {"EPL:chelsea_vs_manchester city_78": {"score": "2-3"}}
    monkeypatch.setattr(main, "load_data", lambda *args, **kwargs: covered)
    goal_info = {
        "team1": "manchester city",
        "team2": "chelsea",
        "minute": "82",
        "score": "2-[3]",
    }
    assert check_espn_covered_goal(goal_info, competition_id="EPL") is True


def test_check_espn_covered_goal_ignores_stale_previous_fixture_entries(monkeypatch):
    from datetime import datetime, timedelta, timezone
    import src.main as main

    old_ts = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    covered = {
        "epl:arsenal_vs_chelsea_23": {
            "timestamp": old_ts,
            "scorer": "Saka",
            "score": "1-0",
        }
    }
    monkeypatch.setattr(main, "load_data", lambda *args, **kwargs: covered)
    goal_info = {
        "team1": "chelsea",
        "team2": "arsenal",
        "minute": "23",
        "score": "0-[1]",
    }
    assert check_espn_covered_goal(goal_info, competition_id="epl") is False


def test_check_espn_covered_goal_matches_recent_timestamped_entry(monkeypatch):
    from datetime import datetime, timedelta, timezone
    import src.main as main

    recent_ts = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    covered = {
        "epl:arsenal_vs_chelsea_23": {
            "timestamp": recent_ts,
            "scorer": "Saka",
            "score": "1-0",
        }
    }
    monkeypatch.setattr(main, "load_data", lambda *args, **kwargs: covered)
    goal_info = {
        "team1": "chelsea",
        "team2": "arsenal",
        "minute": "24",
        "score": "0-[1]",
    }
    assert check_espn_covered_goal(goal_info, competition_id="epl") is True
