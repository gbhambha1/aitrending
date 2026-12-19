# aitrending

Automated YouTube → AI-trends watcher for **technical** channels. Runs entirely on GitHub's
servers — nothing of yours needs to be powered on.

Deliberately **separate from [`ytstock`](https://github.com/gbhambha1/ytstock)**: different
channels, different pipeline, different output document, no shared code or history. `ytstock`
tracks financial channels and produces trading commentary; this repo tracks technical channels and
produces [`AI-TRENDS.md`](AI-TRENDS.md). Changing one never affects the other.

## What runs, and when

`.github/workflows/ai-trends-pipeline.yml` runs **daily at 13:00 UTC** and can be run on demand
from the Actions tab (**Run workflow**).

Each run:

1. `fetch_videos.py` — resolves channel IDs, then for each tracked channel takes the **5 most-viewed
   videos published in the last 30 days** and pulls any transcripts it doesn't already have.
2. **Claude** — summarizes anything `ledger.py pending` reports into `AI-TRENDS.md`, rewrites the
   **Latest themes** section, and marks each item analyzed so it is never summarized twice.
3. Commits and pushes `AI-TRENDS.md`, `state.json`, `channels.json` and new transcripts.
4. **Emails you the digest** — but only when something new actually landed.

If any step fails, you get a **failure alert email** instead, with a link to the run log.

There is no DST gate and no fixed local time to hit — unlike the financial pipeline, nothing here
keys off a market close, so the exact minute doesn't matter and the schedule never needs a seasonal
edit.

## 📌 Summarizing a specific link, on demand

Besides the scheduled sweep, you can hand it a single thing to summarize. **Actions →
ai-trends-pipeline → Run workflow**, and paste into the **link** box (space-separated for several):

| Link | Behaviour |
|---|---|
| `youtube.com/watch?v=ID`, `youtu.be/ID`, `/shorts/ID`, `/live/ID` | Fetches that video's transcript |
| `youtube.com/@handle`, `/channel/UC...` | Resolves the channel and takes its top recent videos — a one-off sweep without adding it to `channels.json` |
| `x.com/user/status/ID` | Fetches the post text |
| `x.com/user` | Lists that profile's recent posts — **needs an `X_BEARER_TOKEN` secret** |

Filling in the link **skips** the channel sweep for that run, so the thing you asked about isn't
buried. The source lands in `transcripts/_ondemand/` and enters the same ledger, so the normal
Claude step writes the synopsis under an **On-demand** heading in `AI-TRENDS.md` and emails it —
there is no second summarizing path to keep in sync.

Locally: `python analyze_link.py <url> [<url> ...]`.

> ⚠️ **X has no transcripts.** For an X post you get the post **text** only, via the public oEmbed
> endpoint (no auth needed). If the post is a video, its spoken content is *not* included — that
> would require downloading media and running speech-to-text, which this pipeline deliberately does
> not do. Synopses of X items say so rather than implying the video was watched.

## 🗂️ The analyzed ledger — nothing is summarized twice

`state.json` carries two separate lists:

| Ledger | Meaning | Prevents |
|---|---|---|
| `processed` | every video the fetcher has seen | re-downloading |
| `analyzed` | every video written into `AI-TRENDS.md` | re-summarizing |

They're deliberately distinct: a rate-limited or time-capped run can fetch a transcript and leave it
to be summarized on a later run. `ledger.py` is the only interface:

```bash
python ledger.py status            # counts
python ledger.py pending           # transcripts awaiting analysis
python ledger.py pending --json    # same, with titles and metadata
python ledger.py mark <video_id>   # record as analyzed
```

The summarizer is instructed to take its worklist from `ledger.py pending` and to mark each item it
writes — *not* to infer what's new by reading the document. Parsing prose was the fragile part: a
reworded heading would silently produce a duplicate entry.

## 🌐 The IP problem — why this repo uses a proxy

YouTube aggressively blocks **datacenter IP ranges**, which includes every GitHub Actions runner.
Two requests happen per video and only one is at risk:

| Request | Endpoint | At risk? |
|---|---|---|
| Discovery — what's new on a channel | `youtube.com/feeds/videos.xml` | Generally no — static XML, no bot detection |
| Transcript — the actual text | `youtube.com/watch` + timedtext | **Yes.** This is where the blocking happens |

The evidence that this bites is the sibling repo: `ytstock`'s fetch step reports 0 new transcripts
on cloud runners, and its transcripts all arrived via manual commits instead. But the blocking is a
heuristic, not a published rule, and it varies by IP range.

Given that evidence, this repo is set up to use a residential proxy — see below.

If you ever want to check whether it's still needed, running with no proxy secrets set costs
nothing: `fetch_videos.py` falls back to a direct connection, prints
`DIRECT connection (no proxy configured)` at startup, and the run emits a loud warning if every
request failed.

### Setting up the proxy

You need a **residential IP**. `youtube-transcript-api` has built-in support for Webshare
(~$1–3/month), which is why it's the documented path.

> ⚠️ **Buy the right plan.** Webshare sells several proxy types and only one works here:
>
> | Plan | Works? |
> |---|---|
> | **Residential** (rotating) | ✅ **Buy this one** |
> | "Proxy Server" (datacenter) | ❌ Datacenter IPs — blocked exactly like the GitHub runner |
> | "Static Residential" | ❌ Fixed IP, gets flagged quickly under repeated use |
>
> The datacenter plan is the cheapest and most prominent on their site, so it is easy to buy by
> mistake and then wonder why nothing changed.

1. Sign up at [webshare.io](https://www.webshare.io/) and buy a **Residential** plan.
2. Get credentials — **either** works:
   - **Proxy credentials (direct):** Webshare dashboard → **Proxy → Settings** → copy the generated
     **proxy username and password**, and store them as `WEBSHARE_PROXY_USERNAME` /
     `WEBSHARE_PROXY_PASSWORD`.
   - **API key (simpler):** store your Webshare API key as `WEBSHARE_API_KEY` and the script
     exchanges it for the real proxy credentials at startup. If both are set, the explicit pair wins.

> ⚠️ **An API key is not a proxy password.** They are two different credentials: the API key talks to
> Webshare's REST API, while the proxy authenticates with a short generated username/password pair.
> Putting an API key in `WEBSHARE_PROXY_USERNAME` is rejected with `407` every time — set it as
> `WEBSHARE_API_KEY` instead. The preflight warns if the username looks like a token (over 20
> characters).

**If the run fails with `407 Proxy Authentication Required`,** the proxy was reached and rejected
your credentials. The preflight tries both username forms automatically, so read its output first:

- **Only `-rotate` was rejected** → you're on a non-rotating plan; it will have continued with the
  bare username and you need do nothing.
- **Both forms were rejected** → the username suffix is not the problem. Work through this list:

1. **Authentication method.** On Webshare's Proxy → Settings there is an *Authentication method*
   toggle. If it is set to **IP Authorization** rather than **Username/Password**, every
   username/password request returns 407 no matter what you send. This is the most common cause of a
   both-forms-rejected 407 on an otherwise correct Residential plan.
2. **Wrong credentials.** The secrets must hold the generated proxy username/password from that same
   Proxy → Settings page, not your Webshare account login. The preflight prints the credential
   *shape* (lengths, and a warning if the username contains `@`) so you can check this without
   exposing the secret.
3. **Swapped secrets.** If the two values were pasted into each other's box, the preflight detects it
   and says so explicitly.
4. **Plan not activated, or bandwidth exhausted.**
5. **Wrong endpoint for the plan.** `p.webshare.io:80` serves the rotating residential product only.
   A datacenter "Proxy Server" plan uses individual `IP:port` endpoints from Proxy → Proxy List — set
   `WEBSHARE_PROXY_HOST` to one. Note this only fixes the 407; a datacenter IP is then blocked by
   YouTube anyway.

The fetch step prints `Webshare proxy — user='...' host=...` at startup so you can see exactly which
username form was sent. Override the endpoint with `WEBSHARE_PROXY_HOST` if your plan uses a
different one.

`fetch_videos.py` picks the secrets up automatically and routes both the feed and the transcript
requests through the proxy.

**Bandwidth:** residential plans bill per GB. This pipeline is light — 7 channels × 5 videos checked
per day, with everything already in `state.json` skipped, so only genuinely new videos transfer.
Expect well under 1 GB/month, i.e. the smallest plan.

Any other provider (Bright Data, IPRoyal, Oxylabs, Smartproxy) works too — set `YT_PROXY_URL` to its
proxy URL instead. `fetch_videos.py` routes everything through whichever is configured.

**What won't work:** the official YouTube Data API v3 is unblocked but only downloads captions for
videos *you own*, so it can't help here; a cheap VPS is another datacenter IP; free proxy lists are
unreliable. The only genuinely free option is running the fetch from a residential connection —
i.e. your own machine.

## Repository secrets

Settings → Secrets and variables → Actions → **New repository secret**

| Secret | Required | What it is |
|---|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | Yes | Claude subscription token (`sk-ant-oat...`) printed by `claude setup-token` |
| `GMAIL_APP_PASSWORD` | Yes | Gmail **app password** — 16 characters, *not* your normal password |
| `WEBSHARE_PROXY_USERNAME` | Either this pair… | Webshare **Residential** proxy username (Proxy → Settings) |
| `WEBSHARE_PROXY_PASSWORD` | …or the key below | Webshare Residential proxy password |
| `WEBSHARE_API_KEY` | …or this alone | Webshare API key — exchanged for the proxy credentials at startup |
| `X_BEARER_TOKEN` | Optional | Only to list a whole X **profile**; single X posts need no token |

Secrets do **not** carry over from other repositories — even if the values are identical to
`ytstock`'s, they must be added here separately.

Claude runs on a Claude subscription through **`CLAUDE_CODE_OAUTH_TOKEN`**, so there is no Anthropic API key
and no separate API bill. Generate the token by running `claude setup-token` in a terminal with
Claude Code installed. It lasts one year, and the same token can be saved in more than one repo.

### The Gmail app password

Mail is sent **from and to `gbhambha@intelliai.net`** — that address is the default for both in
`send_email.py`, and SMTP logs in as it.

> ⚠️ **Generate the app password while signed in as `gbhambha@intelliai.net`.** The SMTP login
> address and the app password must belong to the *same* Google account. An app password created
> under a different account fails with `535 BadCredentials` even though it is perfectly valid —
> and being signed into several Google accounts at once is the usual way this goes wrong. Check the
> account switcher before generating.

1. Sign in as `gbhambha@intelliai.net`.
2. Google Account → Security → **2-Step Verification** (must already be on).
3. **App passwords** → generate one for "Mail".
4. Paste it into the `GMAIL_APP_PASSWORD` secret **with the spaces removed** — it should be 16
   lowercase letters, no digits.

`intelliai.net` is a **Google Workspace** account, so app passwords additionally require that the
Workspace admin has not disabled them.

To send somewhere else, set the `EMAIL_TO` / `EMAIL_FROM` environment variables — but note that
changing `EMAIL_FROM` means the app password must belong to *that* account instead.
`send_email.py` prints `SMTP login as: <address>` before connecting and warns if it is sending as
anything other than `gbhambha@intelliai.net`, so a mismatch shows up in the run log rather than as
an opaque 535.

## Adding and removing channels

Edit [`channels.json`](channels.json). **You only need the `@handle`** — leave `channel_id` empty and
`fetch_videos.py` resolves it from the channel page on the next run and caches it back into the file:

```json
{
  "name": "Some Channel",
  "handle": "SomeChannel",
  "channel_id": "",
  "url": "https://www.youtube.com/@SomeChannel"
}
```

**How videos are selected.** Each run reads the channel's RSS feed, drops anything published more
than `max_age_days` ago (default **30**), ranks what remains by view count, and takes the top
`videos_per_channel` (default **5**). Videos already in `state.json` are skipped, so only genuinely
new ones are downloaded.

View counts come from the feed itself (`media:statistics`), so no API key is needed. The feed only
lists a channel's recent uploads, which means this is "most popular among recent uploads" rather
than an all-time ranking — exactly what you want for a trends digest.

Both knobs live in `channels.json`:

```json
"videos_per_channel": 5,
"max_age_days": 30
```

Raising either lengthens the run. Three repo **variables** bound it: `FETCH_DELAY_SECONDS`
(default 4), `RATE_LIMIT_GIVE_UP` (default 4 rate-limit hits before stopping), and
`MAX_RUNTIME_SECONDS` (default 900). The fetch stops cleanly at any of those limits with progress
saved, and the next run resumes — it never gets killed mid-write by the job timeout.

Entries marked `"unverified": true` were **starter suggestions**, added without network access to
confirm the handle resolves — `@stanfordonline` and `@nvidia` are your own picks and carry no such
marker. Run the workflow once (or `python fetch_videos.py` locally) and check the resolution output
before trusting any of them: a bad handle prints `FAILED` next to its name rather than failing
silently. Delete the ones you don't want.

## Running locally

```bash
pip install -r requirements.txt

python fetch_videos.py                      # resolves IDs, fetches transcripts
python build_digest.py                      # writes digest.txt + digest.html

export GMAIL_APP_PASSWORD="your16charapppassword"
python send_email.py "Test" digest.txt --html digest.html
```

From a home connection you do **not** need the proxy — the block only affects datacenter IPs.

## Files

| File | Purpose |
|---|---|
| `AI-TRENDS.md` | The living document — themes, per-video summaries, coverage log |
| `fetch_videos.py` | Resolves channel IDs and pulls new videos/transcripts |
| `analyze_link.py` | On-demand: fetches a YouTube or X link you supply |
| `ledger.py` | Tracks which videos have been analyzed, so none is summarized twice |
| `build_digest.py` | Builds the email body from `AI-TRENDS.md` + git history; exits 2 when nothing is new |
| `send_email.py` | Sends it via Gmail SMTP |
| `channels.json` | Tracked channels (handles; IDs auto-resolved) |
| `state.json` | Seen-video state |
| `archive/` | One-off digests the pipeline does not maintain |

These are summaries of public YouTube content — claims belong to the speakers, not to this repo.
