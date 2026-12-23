"""Offline unit tests for video extraction, Reddit MP4 parsing, and Discord guards."""

from types import SimpleNamespace

import pytest

from src.services import discord_service
from src.services.reddit_service import extract_mp4_link
from src.services.video_service import VideoExtractor


@pytest.mark.parametrize(
    "url,marker,expected",
    [
        ("https://streamff.com/v/abc123", "/v/", "abc123"),
        ("https://streamff.com/v/abc123/", "/v/", "abc123"),
        ("https://streamff.com/v/abc123?utm_source=reddit#t=5", "/v/", "abc123"),
        ("https://streamff.com/", "/v/", ""),
        ("https://streamin.me/v/xyz789?ref=1", None, "xyz789"),
        ("https://dubz.co/c/def456/", None, "def456"),
    ],
)
def test_extract_video_id_strips_query_fragment_and_trailing_slash(
    url: str, marker: str | None, expected: str
):
    extractor = VideoExtractor()
    assert extractor._extract_video_id(url, marker=marker) == expected


@pytest.mark.asyncio
async def test_extract_mp4_url_dispatches_http_scheme(monkeypatch):
    extractor = VideoExtractor()
    called_with = []

    class DummySession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    async def fake_get_session():
        return DummySession()

    async def fake_streamff(session, url):
        called_with.append(url)
        return "https://cdn.streamff.one/abc.mp4"

    monkeypatch.setattr(extractor, "_get_session", fake_get_session)
    monkeypatch.setattr(extractor, "extract_from_streamff", fake_streamff)

    result = await extractor.extract_mp4_url("http://streamff.com/v/abc")
    assert result == "https://cdn.streamff.one/abc.mp4"
    assert called_with == ["http://streamff.com/v/abc"]


@pytest.mark.asyncio
async def test_extract_mp4_url_rejects_spoofed_domain(monkeypatch):
    extractor = VideoExtractor()

    class DummySession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    async def fake_get_session():
        return DummySession()

    monkeypatch.setattr(extractor, "_get_session", fake_get_session)

    result = await extractor.extract_mp4_url("https://notstreamff.com/v/abc")
    assert result is None


@pytest.mark.asyncio
async def test_extract_mp4_link_handles_mp4_with_query_params():
    submission = SimpleNamespace(
        url="https://cdn.example.com/goal.MP4?token=abc123",
        media=None,
    )
    assert await extract_mp4_link(submission) == submission.url


@pytest.mark.asyncio
async def test_extract_mp4_link_handles_reddit_video_missing_fallback():
    submission = SimpleNamespace(
        url="https://v.redd.it/abc123",
        media={"reddit_video": {}},
    )
    assert await extract_mp4_link(submission) is None


@pytest.mark.asyncio
async def test_post_to_discord_rejects_empty_content(monkeypatch):
    monkeypatch.setattr(
        discord_service, "DISCORD_WEBHOOK_URL", "https://discord.example/webhook"
    )
    assert await discord_service.post_to_discord("   \n  ") is False
