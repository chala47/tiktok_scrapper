# 🎵 TikTok Scraper

TikTok Scraper is a **free and open-source** scraper that gets you **unlimited** detailed TikTok data for free.

## ✨ What Can I Get?

- 🎬 **Full details on any video** — play / like / comment / share counts, every MP4 quality, sound, hashtags & captions
- 👤 **Profiles, videos & followers of 1B+ users** — bio, follower counts, latest / popular videos, playlists
- 🔍 **Search videos, users, hashtags, sounds & live streams** — plus trending and Explore feeds for any country
- 📢 **Ads intelligence** — TikTok's EU/UK ad library with targeting & reach, and Creative Center's top ads

## 🎥 Example: A Full TikTok Video

```json
{
  "id": "7692114317151423775",
  "link": "https://www.tiktok.com/@tiktok/video/7692114317151423775",
  "type": "video",
  "description": "ATEEZ on the FYF. BTS on tour. dance challenges on repeat. @rachelszero and friends reminisce on K-Pop Summer on TikTok",
  "language": "en",
  "created_at": "2026-10-02T16:52:37Z",
  "is_ad": false,
  "stats": { "play_count": 279100, "like_count": 4696, "comment_count": 2041, "share_count": 457, "save_count": 438, "repost_count": 0 },
  "author": { "id": "107955", "username": "tiktok", "nickname": "TikTok", "link": "https://www.tiktok.com/@tiktok", "is_verified": true },
  "author_stats": { "follower_count": 96100000, "like_count": 465100000, "video_count": 1510 },
  "music": { "id": "7692114426937346847", "title": "original sound", "author_name": "TikTok", "duration_seconds": 65, "play_link": "https://v16m.tiktokcdn-us.com/..." },
  "video": {
    "duration_seconds": 65,
    "width": 720,
    "height": 1280,
    "cover": "https://p19-common-sign.tiktokcdn-us.com/...",
    "play_link": "https://www.tiktok.com/aweme/v1/play/?...",
    "qualities": [
      { "quality": "1080p", "codec": "h265_hvc1", "width": 1080, "height": 1920, "play_link": "https://www.tiktok.com/aweme/v1/play/?..." },
      { "quality": "720p", "codec": "h264", "width": 720, "height": 1280, "play_link": "https://www.tiktok.com/aweme/v1/play/?..." }
    ],
    "subtitles": [ { "language": "eng-US", "is_auto_generated": true, "format": "webvtt", "link": "https://v16m-webapp.tiktokcdn-us.com/..." } ]
  },
  "mentions": [ { "id": "6805952240777085958", "username": "rachelszero", "link": "https://www.tiktok.com/@rachelszero" } ],
  "suggested_searches": ["dance", "dance tiktoks", "kpop dance"]
}
```

*Trimmed for readability.*

## 🚀 Unlimited Free TikTok Data — Get It in 60 Seconds

1️⃣ Clone and install:
```bash
git clone https://github.com/omkarcloud/tiktok-scraper
cd tiktok-scraper
python -m pip install -r requirements.txt
```

2️⃣ Start the API:
```bash
python run.py
```

3️⃣ Get your first data:
```bash
curl "http://localhost:8000/videos/details?video=7692114317151423775"
```

```json
{
  "id": "7692114317151423775",
  "link": "https://www.tiktok.com/@tiktok/video/7692114317151423775",
  "type": "video",
  "description": "ATEEZ on the FYF. BTS on tour. dance challenges on repeat. @rachelszero and friends reminisce on K-Pop Summer on TikTok",
  "created_at": "2026-10-02T16:52:37Z",
  "stats": { "play_count": 279100, "like_count": 4696, "comment_count": 2041, "share_count": 457, "save_count": 438, "repost_count": 0 },
  "author": { "id": "107955", "username": "tiktok", "nickname": "TikTok", "link": "https://www.tiktok.com/@tiktok", "is_verified": true },
  "author_stats": { "follower_count": 96100000, "like_count": 465100000, "video_count": 1510 },
  "music": { "id": "7692114426937346847", "title": "original sound", "author_name": "TikTok", "duration_seconds": 65 },
  "video": {
    "duration_seconds": 65,
    "width": 720,
    "height": 1280,
    "play_link": "https://www.tiktok.com/aweme/v1/play/?...",
    "qualities": [ { "quality": "1080p", "codec": "h265_hvc1", "play_link": "https://www.tiktok.com/aweme/v1/play/?..." } ]
  }
}
```

All 42 endpoints are now live at `http://localhost:8000`.

TikTok answers plain requests from an ordinary residential IP in a country where TikTok is available, so no proxy is needed. If TikTok is blocked where you run (India, for example), set `TIKTOK_PROXY=http://user:pass@host:port` — put `{country}` in the URL where your provider takes a country code and the scraper asks each request from the country it needs (TikTok answers user search only from Europe and video search only from the US).

## 📚 Endpoints

42 endpoints cover everything you need.

| Endpoint | Path | Returns |
|---|---|---|
| Download Video | `/videos/download` | Downloads a video's MP4 file as an attachment |
| Merge User Videos | `POST /videos/merge-user` | Downloads a user's videos in a date range and renders one MP4 |
| Download Merged Video | `/videos/merged/{filename}` | Downloads the rendered MP4 from the same API host |
| Video Details | `/videos/details` | Everything about one video or photo post in a single call |
| Video Media | `/videos/media` | Every MP4 quality, photos, covers, subtitles & the sound |
| Video Comments / Replies | `/videos/comments`, `/videos/comment-replies` | Comments with likes, reply counts & authors, 50 per page |
| Video Transcript | `/videos/transcript` | Captions as timed segments plus the full text |
| Related Videos | `/videos/related` | What TikTok recommends next to a video |
| Resolve Video | `/videos/resolve` | Any link or share link → video ID, canonical link & author |
| User Profile | `/users/profile` | Bio, bio link, follower / like / video counts, verification, live status |
| User Videos / Reposts | `/users/videos`, `/users/reposts` | Latest, popular or oldest videos, 35 per page; user videos can be filtered by date |
| User Followers / Following | `/users/followers`, `/users/following` | 30 accounts per page, each with counters |
| User Playlists / Collections | `/users/playlists`, `/users/collections` | Playlists and public collections with covers & counts |
| Resolve User | `/users/resolve` | Username ↔ ID ↔ secUid with follower count |
| Search Videos | `/search/videos` | 20 per page; sort by relevance or likes, filter by published range or exact dates |
| Search Users / Top / Live | `/search/users`, `/search/top`, `/search/live` | Accounts, TikTok's Top tab, live streams with viewer counts |
| Search Suggestions | `/search/suggestions` | What the search box suggests while typing |
| Hashtag Details / Videos | `/hashtags/details`, `/hashtags/videos` | Video count, total views; ranked videos with optional date and minimum-like filters |
| Music Details / Videos | `/music/details`, `/music/videos` | Sound info with Apple Music / Spotify ids; videos using it |
| Playlist / Collection Videos | `/playlists/details`, `/playlists/videos`, `/collections/videos` | Playlists and collections, 30 videos per page |
| Place Details / Videos | `/places/details`, `/places/videos` | Address, category, photos; videos tagged there |
| Effect Details | `/effects/details` | Effect name, icon & creator |
| Trending / Explore Feeds | `/feed/trending`, `/feed/explore`, `/feed/explore/categories` | For You and Explore feeds for any country, 30 videos per call |
| Live Room | `/live/details` | Is the account live now: title, viewers, category, stream links |
| Ad Library | `/ads/search`, `/ads/details`, `/ads/advertisers`, `/ads/countries` | EU/UK ads with advertiser, targeting & reach by age and gender |
| Top Ads | `/ads/top`, `/ads/top/details`, `/ads/top/filters` | Creative Center's best-performing ads by country, period & metric |

`/hashtags/videos` accepts inclusive `start_date` and `end_date` values in `YYYY-MM-DD` format and a `min_likes` threshold. Filtering is applied to each fetched page, so a page can contain fewer than 30 videos while its `next_cursor` continues to the next upstream page:

```text
/hashtags/videos?hashtag=nasa&start_date=2026-01-01&end_date=2026-01-31&min_likes=1000
```

`/users/videos` and `/search/videos` also accept inclusive `start_date` and `end_date` filters in `YYYY-MM-DD` format. Dates are applied to each fetched page; pagination continues using the upstream cursor:

```text
/users/videos?user=tiktok&start_date=2026-01-01&end_date=2026-01-31
/search/videos?query=nasa&start_date=2026-01-01&end_date=2026-01-31
```

### Merge a user's videos

`POST /videos/merge-user` uses the scraper internally (no second API process is
needed), skips photo posts, places each video over the bundled
`merge-background.jpg`, and renders the result with FFmpeg. It returns JSON
containing a `download_url` on this same API host:

```powershell
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/videos/merge-user" `
  -ContentType "application/json" `
  -Body (@{
    user = "@creator"
    start_date = "2026-12-20"
    max_videos = 5
    crossfade_duration = 0.5
  } | ConvertTo-Json)
```

Open the returned `download_url` (for example
`http://localhost:8000/videos/merged/creator_2026-12-20_ab12cd34.mp4`) to
download the MP4. Options include `end_date`, `width`, `height`, `fps`,
`crossfade_duration` (0–5 seconds), and `country`. Up to 10 videos are rendered
per request. FFmpeg progress is printed in the API server log. Set
`MERGED_VIDEOS_DIR` to change the export location or `MERGE_BACKGROUND_IMAGE`
to use a different background. Install FFmpeg and ffprobe on the host for
local runs; Docker installs FFmpeg automatically and stores merged files in
the existing `/app/data` volume. Only one render runs at a time; additional
merge requests receive HTTP 503 until it finishes.

### Deploy with cPanel Passenger (WSGI)

Set `passenger_wsgi.py` as the application startup file. It can expose the
scraper app using either of these forms:

```python
import wsgi

application = wsgi.app
```

or:

```python
from run import app as application
```

Install the packages from `requirements.txt` in the cPanel Python environment.
Passenger serves the Bottle app directly; do not call `run.main()` from the
WSGI startup file.

## 🖥️ Hashtag search frontend

The React + TypeScript frontend searches and filters hashtag videos, lets you choose user or Monitor videos to merge, and includes sidebar explorers for Search, User, and Video APIs.

For local video processing, set `VITE_API_BASE_URL` in `frontend/.env` to the deployed scraper URL. The UI uses that API to list posts. It sends selected IDs to the separate local Flask worker, which downloads each MP4 from the deployed scraper's `/videos/download` endpoint and runs FFmpeg on your PC.

Install FFmpeg/ffprobe on your PC. Start the dedicated local merge app from its `app` folder (set its scraper URL if it differs from the default):

```powershell
cd app
python -m pip install -r requirements.txt
$env:TIKTOK_SCRAPER_URL = "https://your-deployed-scraper-host"
python app.py
```

For Passenger/WSGI, set the application root to this `app` folder. In `passenger_wsgi.py`, use:

```python
import wsgi

application = wsgi.app
```

In another terminal, start the UI:

```powershell
cd tiktok-scraper\frontend
npm install
npm run dev
```

The Vite proxy forwards local merge and download requests to `http://127.0.0.1:5000`. Open the URL printed by Vite (usually `http://localhost:5173`). The merger lists posts by username/date or loads saved picks from the latest 500 Monitor runs; select up to 10 videos and choose render settings. Saved profile follow-ups are available in the username dropdown, and the final MP4 is downloaded from the local worker. The hashtag search and user API forms include dropdowns populated with saved hashtag and profile follow-ups from SQLite. Save videos from hashtag search or User API results to revisit them in Monitor.

The local app stores finished MP4s in `~/TikTokMergeExports` by default and uses `app/background.jpg` unless you upload a background for a merge. The background fills the selected output width and height; the source clip is scaled to fit those dimensions while preserving its aspect ratio. JPEG, PNG, and WebP uploads up to 20 MB are supported. Override the default paths with `TIKTOK_MERGE_EXPORTS_DIR` and `TIKTOK_MERGE_BACKGROUND_IMAGE`.

## 📌 Follow-up API

The backend includes a SQLite-backed API for manually tracking follow-ups for hashtags and profiles. Records are stored in `data/followups.sqlite3` by default; set `FOLLOW_UPS_DB_PATH` to use a different file.

- `GET /follow-ups` lists follow-ups; optional `entity_type=hashtag|profile` and `status=open|done` filters are supported.
- `POST /follow-ups` creates a record. JSON fields: required `entity_type` and `target`; optional `note`, `status` (defaults to `open`), `due_date` (`YYYY-MM-DD`), and `category` for profiles.
- `GET /follow-ups/{id}` retrieves one record.
- `PATCH /follow-ups/{id}` updates `target`, `note`, `status`, `due_date`, or a profile `category`. Send `null` or an empty string for `due_date` to clear it.
- `DELETE /follow-ups/{id}` deletes a record.

The same routes are also available under `/tiktok/follow-ups`.

Hashtag search also supports saved videos, stored in the same SQLite database:

- `GET /saved-videos` lists saved video details.
- `POST /saved-videos` saves or refreshes a video. JSON fields: required `video_id` and `hashtag`; optional `link`, `description`, `cover`, `creator`, and `posted_at`.
- `DELETE /saved-videos/{video_id}` removes a saved video.

The same routes are also available under `/tiktok/saved-videos`.

## Scheduled video monitor

The Monitor page can schedule hourly (every 1, 6, or 12 hours), daily, or weekly hashtag, profile, or saved profile-category scans, with an optional minimum-like threshold and configurable number of saved videos. Hourly schedules use the selected “At” time as their initial anchor and repeat at the selected interval. A profile-category schedule scans every profile currently saved under that category in Follow-ups and ranks their videos together. Each run pages through videos from the selected start date (then from the previous successful run), ranks eligible in-window videos by likes, and saves the configured number of picks with the run history. DNS failures are retried every 30 seconds for up to five minutes per page; other errors fail the run immediately. The scanner stops with a visible failed run if it reaches its 1,000-page safety limit.

The scheduler runs in the same process as `python run.py`; that process must remain running for scheduled fetches to execute. The schedule and results are stored in the `FOLLOW_UPS_DB_PATH` SQLite database.

- `GET /monitor/schedules` lists schedules.
- `POST /monitor/schedules` creates one with `entity_type` (`hashtag` or `profile`), `target`, `weekday` (0=Monday through 6=Sunday), `run_time` (`HH:MM`), `timezone` (IANA name), and `start_date` (`YYYY-MM-DD`). Optional `target_kind` is `single` (default) or `category`; category schedules require `entity_type: "profile"` and use `target` as the saved profile category name. Optional `frequency` is `daily`, `weekly` (default), or `hourly`; hourly schedules require `interval_hours` set to `1`, `6`, or `12`, anchored to `run_time`. `weekday` is used for weekly schedules. Optional `min_likes` is a non-negative integer (defaults to `0`) and filters which videos can be saved as picks. Optional `max_videos` sets the number of picks per run from 1 to 100 (defaults to `2`).
- `PATCH /monitor/schedules/{id}` pauses or resumes a schedule with `{"enabled": false}` or `{"enabled": true}`.
- `DELETE /monitor/schedules/{id}` removes a schedule and its run history.
- `GET /monitor/runs` returns recent run status and saved video picks; `limit` can be set from 1 to 500.
- `DELETE /monitor/runs/{run_id}/videos/{video_id}` deletes one pick from a run and updates its saved count.

The same routes are also available under `/tiktok/monitor`.

## 🔍 Exploring Parameters

The same API is published on RapidAPI, and its playground is the easiest place to try parameters and see raw responses. Once a request looks right, run it locally for **unlimited free** data.

1. [Subscribe to the free plan](https://rapidapi.com/OmkarCloud/api/best-tiktok-scraper-free-1000-calls/pricing) — 1,000 calls/month, no credit card.
2. [Try the endpoints in the playground](https://rapidapi.com/OmkarCloud/api/best-tiktok-scraper-free-1000-calls/playground) — every param is pre-filled, so you see real data in one click.
3. Copy the generated code and replace `https://best-tiktok-scraper-free-1000-calls.p.rapidapi.com` with `http://localhost:8000`. It will now run against your local API.

```python
import requests

# generated by the playground, host swapped for the local API
response = requests.get(
    "http://localhost:8000/videos/details",
    params={"video": "7692114317151423775"},
)
print(response.json())
```

## 💬 Have Questions? We Have Answers.

You're a developer — we know how hard completing a project can be. So we offer full support: just message us and we'll reply ✅ with a solution within 1 working day.

[![Message Us on WhatsApp about TikTok Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/whatsapp-us.png)](https://api.whatsapp.com/send?phone=918178804274&text=I%20need%20help%20using%20the%20TikTok%20Scraper%20API.)

[![Ask Us by Email about TikTok Scraper](https://raw.githubusercontent.com/omkarcloud/assets/master/images/ask-on-email.png)](mailto:happy.to.help@omkar.cloud?subject=Help%20with%20TikTok%20Scraper%20API&body=I%20need%20help%20using%20the%20TikTok%20Scraper%20API.)

## ⚡ Popular Scrapers by Omkar Cloud

- [**Google Maps Scraper (3,100+ GitHub Stars)**](https://github.com/omkarcloud/google-maps-scraper) — type "dentists in New York", get every business as a ready-to-call lead list: phones, emails, websites & reviews. Up to 100K free leads/month.
- [**IMDb Scraper**](https://github.com/omkarcloud/imdb-scraper) — movies, TV shows, ratings, cast & box office
- [**Threads Scraper**](https://github.com/omkarcloud/threads-scraper) — Threads posts, profiles, replies & search
- [**G2 Scraper**](https://www.omkar.cloud/tools/g2-scraper) — G2 product details, ratings & AI-found contacts
- [**Website Email Contact Scraper**](https://www.omkar.cloud/tools/website-email-contact-scraper) — emails, phones & socials from any website
- [**AliExpress Scraper**](https://www.omkar.cloud/tools/aliexpress-scraper-api) — live product details, SKU variants, stock & shipping

## ⭐ Love It? [Star It ⭐!](https://github.com/omkarcloud/tiktok-scraper)

Star the repo ⭐ and become my star hero!

It's just 1 click, but it means the world to me.

[![Star us on GitHub](https://raw.githubusercontent.com/omkarcloud/google-maps-scraper/master/screenshots/star-us.png)](https://github.com/omkarcloud/tiktok-scraper)
