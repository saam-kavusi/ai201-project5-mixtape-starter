# AI Usage

I used AI tools during codebase navigation and debugging as a pair-programming assistant. First, I used AI to help summarize the purpose of the main files and trace how routes connect to service-layer functions. I reviewed the actual code myself and verified the route-to-service call chains before writing this submission document.

I also used AI to help reason about suspicious service-layer logic after I had already located the relevant functions. For implementation, I used Claude to help write and revise code changes, while I used ChatGPT/Jarvis to plan the debugging workflow, verify the rubric requirements, and draft the root cause analysis documentation. I did not accept AI explanations blindly; I checked each explanation against the code, seed data, local app behavior, and tests before making commits.

# Codebase Map

## Main Files and Responsibilities

`app.py` defines the Flask application factory and initializes the SQLAlchemy database connection. It creates the app, configures the database, registers the route blueprints, and creates database tables inside the app context.

`models.py` defines the SQLAlchemy database models used by the app. The main models are `User`, `Song`, `ListeningEvent`, `Rating`, `Playlist`, `Tag`, and `Notification`. It also defines association tables for friendships, song tags, and playlist entries. The `playlist_entries` table is important because it stores playlist song order using a `position` column.

The `routes/` directory contains Flask route handlers. These files mostly parse request input, call service-layer functions, and format JSON responses. `routes/songs.py` handles song search, song detail, rating, and listening events. `routes/playlists.py` handles playlist creation, playlist details, playlist songs, and adding songs to playlists. `routes/users.py` handles user profile lookup, streak lookup, notifications, and marking notifications as read. `routes/feed.py` handles friends-listening-now and activity-feed endpoints.

The `services/` directory contains the business logic. `streak_service.py` records listening events and updates listening streaks. `feed_service.py` builds the friends listening now feed and general activity feed. `search_service.py` searches songs and retrieves song details. `notification_service.py` creates notifications and handles rating or playlist-related notification behavior. `playlist_service.py` creates playlists and retrieves playlist metadata and ordered songs.

`seed_data.py` populates the local SQLite database with test users, songs, playlists, tags, friendships, and listening data. The `tests/` directory contains existing pytest tests for streaks, search, and playlists.

## Route to Service Map

`GET /songs/search` is handled by `routes/songs.py` and calls `search_service.search_songs()`.

`GET /songs/<song_id>` is handled by `routes/songs.py` and calls `search_service.get_song()`.

`POST /songs/<song_id>/rate` is handled by `routes/songs.py` and calls `notification_service.rate_song()`.

`POST /songs/<song_id>/listen` is handled by `routes/songs.py` and calls `streak_service.record_listening_event()`.

`POST /playlists/` is handled by `routes/playlists.py` and calls `playlist_service.create_playlist()`.

`GET /playlists/<playlist_id>` is handled by `routes/playlists.py` and calls `playlist_service.get_playlist()`.

`GET /playlists/<playlist_id>/songs` is handled by `routes/playlists.py` and calls `playlist_service.get_playlist_songs()`.

`POST /playlists/<playlist_id>/songs` is handled by `routes/playlists.py` and calls `notification_service.add_to_playlist()`.

`GET /users/<user_id>` is handled by `routes/users.py` and performs a direct `User` lookup.

`GET /users/<user_id>/streak` is handled by `routes/users.py` and calls `streak_service.get_streak()`.

`GET /users/<user_id>/notifications` is handled by `routes/users.py` and calls `notification_service.get_notifications()`.

`POST /users/notifications/<notification_id>/read` is handled by `routes/users.py` and calls `notification_service.mark_as_read()`.

`GET /feed/<user_id>/listening-now` is handled by `routes/feed.py` and calls `feed_service.get_friends_listening_now()`.

`GET /feed/<user_id>/activity` is handled by `routes/feed.py` and calls `feed_service.get_activity_feed()`.

## Data Flow Example: User Listens to a Song

A user listening to a song starts at `POST /songs/<song_id>/listen` in `routes/songs.py`. The route reads `user_id` from the request body and calls `streak_service.record_listening_event(user_id, song_id)`.

Inside `record_listening_event`, the service looks up the user, creates a new `ListeningEvent`, and then calls `update_listening_streak(user, now)`. The streak update logic compares the current date to `user.last_listened_at` to decide whether to start a streak, leave it unchanged for another listen on the same day, increment it for consecutive-day listening, or reset it after a skipped day.

After the event and streak update are prepared, the service commits the database session and returns the created listening event. The route then serializes the event with `to_dict()` and returns it as JSON.

## Data Flow Example: User Rates a Song

A rating starts at `POST /songs/<song_id>/rate` in `routes/songs.py`. The route reads `user_id` and `score` from the request body and calls `notification_service.rate_song(user_id, song_id, score)`.

Inside `rate_song`, the service validates the score, looks up the song and rater, checks whether a rating by the same user for the same song already exists, and either updates the existing rating or creates a new `Rating`. The `Rating` model also has a unique constraint on `(user_id, song_id)`, so each user can only have one rating per song.

## Pattern I Noticed

The app is organized with a clear route-to-service pattern. Routes are thin and mostly handle HTTP input/output. The service layer contains the real business logic and is where the listed bugs are located. The models provide `to_dict()` helpers so service results can be returned as JSON through the routes.

# Bug Fixes / Root Cause Analysis

