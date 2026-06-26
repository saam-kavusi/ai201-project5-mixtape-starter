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

## Issue #5: The last song in a playlist never shows up

### How I reproduced it

I reproduced this bug by running the playlist test file with `pytest tests/test_playlists.py`. Before making any code changes, two tests failed: `test_playlist_returns_all_songs` and `test_playlist_returns_songs_in_order`.

The test created a playlist with five songs: Track 1 through Track 5. The expected result was that `get_playlist_songs()` would return all five songs in order. Instead, the function returned only four songs, and the ordered title list stopped at Track 4. This confirmed the reported behavior that the last song in a playlist was missing.

### How I found the root cause

I traced the route from `GET /playlists/<playlist_id>/songs` in `routes/playlists.py` to `playlist_service.get_playlist_songs()` in `services/playlist_service.py`. The query inside `get_playlist_songs()` already joined through `playlist_entries`, filtered by playlist ID, and ordered songs by `playlist_entries.c.position`, so the database query itself was returning the songs in the correct order.

The suspicious line was the return statement: `return [song.to_dict() for song in songs[:-1]]`. Seeing the slice `songs[:-1]` made me confident this was the specific cause because Python list slicing with `[:-1]` returns every element except the final one.

### The root cause

The function queried the ordered playlist songs correctly, but then sliced off the last song before returning the result. In Python, `songs[:-1]` means “all songs except the last item.” Because of that, every playlist response silently dropped the final song, even though the query had retrieved it.

### Your fix and side-effect check

I changed the return statement from iterating over `songs[:-1]` to iterating over the full `songs` list. This keeps the existing query, ordering, filtering, and error handling intact while returning every song that was retrieved.

After the change, I ran `pytest tests/test_playlists.py`. All three playlist tests passed, including the tests that check all songs are returned, songs remain in position order, and empty playlists still return an empty list.


## Issue #1: My listening streak keeps resetting

### How I reproduced it

I reproduced this bug by running `pytest tests/test_streaks.py` before changing any code. The failing test was `test_streak_increments_on_sunday`.

The test simulated a user listening on Saturday and then listening again on Sunday. The expected behavior was that the streak would increment from 1 to 2 because Sunday is the next consecutive calendar day. Instead, the streak stayed at 1, which confirmed the reported issue that the streak was resetting when it should have continued.

### How I found the root cause

I traced the listening flow from `POST /songs/<song_id>/listen` in `routes/songs.py` to `streak_service.record_listening_event()`, which creates a `ListeningEvent` and then calls `update_listening_streak(user, now)`.

Inside `update_listening_streak`, I checked the logic that compares the current date to `user.last_listened_at`. The same-day case returned early correctly, and the skipped-day case reset the streak correctly. The suspicious line was the consecutive-day condition: `elif days_since_last == 1 and today.weekday() != 6:`. Since Python's `weekday()` returns `6` for Sunday, this condition intentionally excluded Sundays from the normal consecutive-day increment path.

### The root cause

The streak logic had an unnecessary Sunday exception. When the user listened on Saturday and then Sunday, `days_since_last == 1` was true, but `today.weekday() != 6` was false because Sunday is `6`. That caused the code to skip the increment branch and fall into the reset branch instead. As a result, a valid consecutive-day listen on Sunday reset the streak to 1.

### Your fix and side-effect check

I removed the extra `today.weekday() != 6` condition so any one-day gap increments the streak, regardless of which day of the week it is. This preserves the intended rule: consecutive calendar days increment the streak.

After the change, I ran `pytest tests/test_streaks.py`. All five streak tests passed. This confirmed that Sunday now increments correctly, same-day listening still does not double count, skipped days still reset the streak, and new users still start at a streak of 1.

## Issue #4: I got notified when a friend added my song to a playlist but not when they rated it

### How I reproduced it

I reproduced this bug with a small script against the seeded database. I used nova as the rater and had nova rate `Crown Heights Anthem`, which was originally shared by simone.

Before rating the song, simone had 0 `song_rated` notifications. The call to `rate_song()` successfully saved the rating with a score of 5, but after the rating was saved, simone still had 0 `song_rated` notifications. This confirmed the reported behavior: ratings were being stored, but the original song sharer was not being notified.

### How I found the root cause

I traced the rating route from `POST /songs/<song_id>/rate` in `routes/songs.py` to `notification_service.rate_song()` in `services/notification_service.py`. I compared that function to the working notification path in `notification_service.add_to_playlist()`.

The `add_to_playlist()` function checks whether the user adding the song is different from the original sharer, then calls `create_notification()` with a notification type and message. In contrast, `rate_song()` validated the score, looked up the song and rater, created or updated the `Rating`, committed the database session, and returned the rating without creating any notification.

### The root cause

The rating service had no notification logic. The app already had a pattern for notifying the original song sharer when someone else added their song to a playlist, but the equivalent notification step was missing from `rate_song()`. Because of that, rating data was saved successfully, but no `Notification` record was created for the song's original sharer.

### Your fix and side-effect check

I added a notification step after the rating is successfully committed. If the rater is not the original sharer, the service now creates a `song_rated` notification for `song.shared_by`. The notification body includes the rater username, song title, and score.

I also kept the existing create-or-update rating behavior unchanged and preserved the guard that prevents users from notifying themselves when interacting with their own shared songs. After the change, I ran `pytest tests/`, and all 13 existing tests passed. I also checked that the change was limited to `notification_service.py` and did not refactor unrelated code.

## Issue #2: Friends Listening Now shows people from yesterday

### How I reproduced it

I reproduced this bug with a controlled script against the seeded database. I created a listening event for aaliya, who is kenji's friend. The event was from yesterday but still within the last 24 hours. Then I called `get_friends_listening_now(kenji.id)`.

The result included aaliya in kenji's "Friends Listening Now" feed even though the event was from yesterday. That confirmed the reported behavior: the feed was showing yesterday's listening activity as if it were still current.

### How I found the root cause

I traced the endpoint from `GET /feed/<user_id>/listening-now` in `routes/feed.py` to `feed_service.get_friends_listening_now()` in `services/feed_service.py`.

Inside that service, I found that the cutoff was calculated with `datetime.now(timezone.utc) - RECENT_THRESHOLD`, where `RECENT_THRESHOLD` was `timedelta(hours=24)`. That made the feed use a rolling 24-hour window. This explained why a listening event from yesterday could still appear if it happened less than 24 hours ago.

### The root cause

The service treated "listening now" as "anything within the last 24 hours." That is too broad because a rolling 24-hour window can cross the calendar-day boundary. An event from yesterday evening or late yesterday night could still pass the `listened_at >= cutoff` filter and appear in the current listening-now feed.

### Your fix and side-effect check

I changed the cutoff to the start of the current UTC day instead of using a rolling 24-hour threshold. This means `get_friends_listening_now()` excludes yesterday's listening events while still including events from today.

I preserved the existing ordering by most recent first and the deduplication behavior that shows only the most recent song per friend. I did not change `get_activity_feed()` because its docstring says it intentionally returns the most recent events regardless of when they happened.

I also added regression tests in `tests/test_feed.py`. The tests check that a yesterday event within 24 hours is excluded, a today event is included, and the most recent event per friend is still selected. After the change, I ran `pytest tests/`, and all 16 tests passed.

## Issue #3: The same song keeps showing up twice in search

### How I reproduced it

I investigated this issue using the seeded data and the existing search tests. The seed file intentionally creates songs with multiple tags and comments that these multi-tag songs expose the duplicate search issue. I also ran `pytest tests/test_search.py` and manually searched for `Crown Heights`, a multi-tag song.

In my local environment, `search_songs("Crown Heights")` returned `Crown Heights Anthem` only once because SQLAlchemy's ORM identity handling collapsed the duplicate `Song` entity objects. However, the query still joins `Song` to the `song_tags` association table, which can produce multiple SQL rows for one song when that song has multiple tags. Because the issue is tied to that conditional multi-tag path, I treated the join as the reproduction path and fixed the query so uniqueness is guaranteed explicitly.

### How I found the root cause

I traced the search route from `GET /songs/search` in `routes/songs.py` to `search_service.search_songs()` in `services/search_service.py`.

Inside `search_songs()`, the query starts from `Song` and performs an outer join to the `song_tags` table. A song with multiple tags has multiple matching rows in `song_tags`, so the SQL join can return one row per tag for the same song. The function then converts the query results into dictionaries. The important clue was the combination of the seed data comments about multi-tag songs and the outer join in the search query.

### The root cause

The search query did not explicitly require unique songs after joining to the tag association table. Because multi-tag songs have multiple rows in `song_tags`, the join can produce duplicate SQL rows for the same song. Depending on ORM behavior, those duplicates may or may not appear in the final Python list, so the query was relying on incidental de-duplication instead of guaranteeing unique search results.

### Your fix and side-effect check

I added `.distinct()` to the search query so the database returns each matching song only once. This is a targeted query-level fix that preserves the existing title and artist matching behavior.

I did not add tag search or change the returned song format. The function still returns `song.to_dict()` for each matching song, including the song's tags. After the change, I ran `pytest tests/`, and all 16 tests passed. This confirmed that existing search behavior still works while duplicate song rows are explicitly prevented.
