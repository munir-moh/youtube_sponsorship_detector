# SponsorScope

A local Flask dashboard for finding promotional evidence in YouTube video descriptions. Paste a video URL, inspect the evidence, and browse or export saved analyses. Track channels by polling their uploads or by configuring YouTube push notifications.

## Setup

Use Python 3.11 or newer. From PowerShell in the project directory, create and install into a virtual environment.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If Python 3.11 is unavailable, substitute an installed Python 3.11+ interpreter. This project was also tested with the local Python 3.15.2 environment.

Copy `.env.example` to `.env` if you do not already have one. Keep your existing credentials if you have a configured file. Enable the YouTube Data API v3 in your Google Cloud project and set `YOUTUBE_API_KEY` to a key with access to that API. Restrict the key appropriately in Google Cloud. Public video and channel lookups use the key on the server.

```dotenv
YOUTUBE_API_KEY=your_key
AI_ENABLED=false
```

Start the server and open [http://127.0.0.1:5000](http://127.0.0.1:5000).

```powershell
.\.venv\Scripts\python.exe app.py
```

The database is created on first use under `instance/sponsorship.sqlite3`. Set `DATABASE_PATH` to use another location. The file contains video descriptions and results, so handle backups accordingly. The app binds to the loopback address and has no user authentication. Add authentication, TLS, access controls, and a production WSGI server before exposing it to other users.

## Analyze a video

Enter a watch URL, short link, Shorts or live URL, embed URL, or an 11-character video ID. **Analyze** retrieves the public metadata and description, identifies evidence, and saves the result. The result shows the matching text, signal type, and any extracted code. Expand the description to inspect its context.

Repeated requests reuse the latest saved analysis. **Reanalyze** fetches fresh metadata and creates another history entry. History supports search, status filtering, and CSV or JSON export.

The rule-based detector looks for English sponsorship disclosures, affiliate language, discount codes, and selected referral parameters. Optional AI analysis can identify additional candidates. Exact evidence is checked against the description. Signal levels are heuristic and cannot establish whether a brand paid the creator. The app does not inspect audio, frames, or transcripts.

### Optional AI analysis

Set `AI_ENABLED=true`, `OPENAI_API_KEY`, and `OPENAI_MODEL` in `.env`, then restart the server. Select **Include AI analysis** when analyzing a video. The chosen model must support Chat Completions JSON mode. Descriptions are sent to OpenAI and API charges may apply. Channel monitoring uses AI when it is enabled. If the AI request fails, the saved result includes a warning and retains rule-based findings. Use **Reanalyze** to retry.

The original CrewAI configuration has been replaced by the structured detector and optional direct OpenAI integration. No AI key is required for rule-based analysis.

## Track channels

Add a channel by ID, @handle, or channel URL in **Channels**. The latest 50 uploads become the baseline and are not analyzed automatically. **Check now** checks for new uploads and saves analyses. Polling considers the latest 50 uploads, so check frequently enough to avoid missing uploads. Polling does not revisit descriptions of existing videos.

For continuous polling, keep a second terminal running from the same directory.

```powershell
.\.venv\Scripts\python.exe -m flask --app app monitor
# One check and exit
.\.venv\Scripts\python.exe -m flask --app app monitor --once
# Check every 10 minutes
.\.venv\Scripts\python.exe -m flask --app app monitor --interval 600
```

The default interval is 300 seconds. The server and monitor must use the same database path. YouTube API quota applies to lookups and polling.

### Optional push notifications

YouTube supports [push notifications](https://developers.google.com/youtube/data/guides/push_notifications) through its hub. Configure a publicly reachable HTTPS origin that forwards to the app, a random URL-safe token of at least 16 characters, and a separate strong WebSub secret.

```dotenv
WEBHOOK_BASE_URL=https://your-public-host.example
WEBHOOK_TOKEN=replace_with_a_long_random_url_safe_token
WEBSUB_SECRET=replace_with_a_separate_random_secret
```

Restart the app, add a tracked channel, and use **Subscribe**. The hub verifies the callback and sends signed Atom notifications. The handler checks the signature and refreshes changed video metadata for tracked channels. Use **Unsubscribe** before removing a subscribed channel. Subscription delivery depends on the hub and network configuration. Renew subscriptions as required by the hub. The polling monitor can run alongside push delivery.

The callback token appears in the URL. Avoid logging full callback URLs and protect the endpoint and secrets. The development server is intended for local use. Configure a secure production server and reverse proxy for public callbacks.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/analyze` | JSON with `url`, optional `force` and `use_ai` booleans |
| GET | `/api/videos/<id>` | Retrieve video metadata |
| GET | `/api/analyses` | Up to 100 records, optional `q`, `offset`, and `status` (`detected` or `none`) |
| GET | `/api/analyses/<id>` | Retrieve a saved analysis |
| GET | `/api/brands` | List detected brands and analysis counts |
| GET | `/api/export?format=csv` | Export matching records, or use `format=json` |
| GET, POST | `/api/channels` | List or add a channel with JSON `{"channel":"@handle"}` |
| DELETE | `/api/channels/<id>` | Remove a tracked channel |
| POST | `/api/channels/check` | Check all tracked channels |
| POST | `/api/channels/<id>/check` | Check one channel |
| POST | `/api/channels/<id>/subscription` | Submit a WebSub request with `mode` set to `subscribe` or `unsubscribe` |
| GET, POST | `/webhooks/youtube/<token>` | WebSub verification and signed notifications |

The old metadata route `/youtube-pubications?publication_ids=VIDEO_ID` remains available, along with the corrected `/youtube-publications` spelling. The original unsecured `/channels` callback has been replaced by the signed webhook.

## Tests

Run the offline test suite with mocked YouTube and AI responses.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Live YouTube, OpenAI, and public WebSub delivery require your own credentials and network access and are not exercised by the offline tests.
