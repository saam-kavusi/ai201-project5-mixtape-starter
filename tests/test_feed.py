"""
tests/test_feed.py — Mixtape

Tests for the "Friends Listening Now" feed logic.
"""

import pytest
from datetime import datetime, time, timedelta, timezone
from app import create_app, db
from models import User, Song, ListeningEvent
from services.feed_service import get_friends_listening_now


@pytest.fixture
def app():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.app_context():
        db.create_all()
        yield app
        db.drop_all()


@pytest.fixture
def kenji_and_friend(app):
    """Create kenji, a friend (aaliya), and a song shared by aaliya."""
    with app.app_context():
        kenji = User(username="kenji", email="kenji@example.com")
        aaliya = User(username="aaliya", email="aaliya@example.com")
        db.session.add_all([kenji, aaliya])
        db.session.commit()

        kenji.friends.append(aaliya)
        db.session.commit()

        song = Song(title="Crown Heights Anthem", artist="Simone", shared_by=aaliya.id)
        db.session.add(song)
        db.session.commit()

        yield kenji.id, aaliya.id, song.id


def _today_start_utc():
    """Start of the current UTC calendar day (matches feed_service cutoff)."""
    return datetime.combine(datetime.now(timezone.utc).date(), time.min, tzinfo=timezone.utc)


def test_yesterdays_event_within_24h_is_excluded(app, kenji_and_friend):
    """
    A friend's event from yesterday should NOT appear, even if it is still
    within the last 24 hours (regression for the rolling-window bug).
    """
    kenji_id, aaliya_id, song_id = kenji_and_friend
    with app.app_context():
        # One minute before midnight today (UTC) = yesterday, but within 24h.
        yesterday_within_24h = _today_start_utc() - timedelta(minutes=1)
        db.session.add(
            ListeningEvent(user_id=aaliya_id, song_id=song_id, listened_at=yesterday_within_24h)
        )
        db.session.commit()

        feed = get_friends_listening_now(kenji_id)
        assert feed == []


def test_todays_event_is_included(app, kenji_and_friend):
    """A friend's event from earlier today should appear in the feed."""
    kenji_id, aaliya_id, song_id = kenji_and_friend
    with app.app_context():
        today_event = _today_start_utc() + timedelta(minutes=1)
        db.session.add(
            ListeningEvent(user_id=aaliya_id, song_id=song_id, listened_at=today_event)
        )
        db.session.commit()

        feed = get_friends_listening_now(kenji_id)
        assert len(feed) == 1
        assert feed[0]["friend"]["username"] == "aaliya"
        assert feed[0]["song"]["title"] == "Crown Heights Anthem"


def test_dedup_keeps_most_recent_song_per_friend(app, kenji_and_friend):
    """Only the most recent song per friend is shown, ordered most recent first."""
    kenji_id, aaliya_id, song_id = kenji_and_friend
    with app.app_context():
        other_song = Song(title="Later Track", artist="Aaliya", shared_by=aaliya_id)
        db.session.add(other_song)
        db.session.commit()

        earlier = _today_start_utc() + timedelta(hours=1)
        later = _today_start_utc() + timedelta(hours=2)
        db.session.add_all([
            ListeningEvent(user_id=aaliya_id, song_id=song_id, listened_at=earlier),
            ListeningEvent(user_id=aaliya_id, song_id=other_song.id, listened_at=later),
        ])
        db.session.commit()

        feed = get_friends_listening_now(kenji_id)
        assert len(feed) == 1  # deduplicated to one entry for aaliya
        assert feed[0]["song"]["title"] == "Later Track"  # most recent
