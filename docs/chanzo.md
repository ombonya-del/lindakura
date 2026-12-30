# Chanzo? ("Source?"): the weekly fact-check show

Chanzo? is a weekly show built from three formats that share one pipeline:

1. **Citizens send claims** from KuraMaisha's Chanzo? tab, as a voice note (up to one minute) or in writing.
2. **The weekly roundup:** an AI-voiced host and fact-checker test the strongest claims, plus clips from public
   debate (for example YouTube discussions), against evidence from the Electoral Watch desk and archive.
3. **Short clips:** each verdict is cut into a 60–90 second clip for WhatsApp, TikTok and Reels, and becomes a card in
   KuraMaisha's "Is this true?" and Alerts.

The cast are named, fictional AI characters. People decide every verdict; the AI only reads approved scripts.

## How a claim moves (built)

| Step | Where | What happens |
| --- | --- | --- |
| Send | KuraMaisha → Chanzo? | Signed-in person records or types a claim, ticks consent. Audio goes to the private `chanzo` bucket; a row goes to `chanzo_submissions`. At most 10 a day per person. |
| Transcribe | Edge Function `chanzo-transcribe`, called the moment the claim is sent | OpenAI transcribes the voice note (gpt-4o-transcribe, falling back to whisper-1) and writes one neutral English sentence summarising the claim. Status becomes *Ready to read* within seconds. |
| Backup | `chanzo.yml` (every 20 min when a claim is still new after 10 minutes, and each morning) | Picks up anything the function missed. Editors can also select **Transcribe again**. |
| Read | admin.theluthi.org → Chanzo | Editors read the summary and transcript, can listen, then **Shortlist** or **Reject**. Every change is in the activity log. |
| Check | Verification desk | For shortlisted claims, the desk finds the evidence and, where it exists, the archived receipt. |
| Tidy | `chanzo.yml` | Audio older than 30 days is deleted; the transcript stays. |

The person who sent a claim sees its status in the app: Received, With the editors, Shortlisted for the show, On the
show, or Not taken up.

## One-time setup

1. **Supabase → SQL Editor:** run `supabase/migrations/20261221120000_chanzo.sql` (or `supabase db push`). It adds the
   table, the private bucket, the 20-minute clock and a line on the Health screen.
   Then run `supabase/migrations/20261221170000_chanzo_instant.sql`, which makes the clock a backup only.
2. **The OpenAI key, in two places.** Use a new key made for this project, with a monthly spending limit, and paste it
   straight in, never into chat or the repo:
   - Supabase → Edge Functions → Secrets → add `OPENAI_API_KEY` (for instant transcription);
   - GitHub → Settings → Secrets and variables → Actions → New repository secret `OPENAI_API_KEY` (for the backup).
3. **Deploy the function** from the repo folder: `supabase functions deploy chanzo-transcribe --project-ref ctwekfmjkxatixpfbour`.
   Or in Supabase → Edge Functions → Deploy a new function → name `chanzo-transcribe`, paste
   `supabase/functions/chanzo-transcribe/index.ts`, and leave "Verify JWT" on.
4. Send a test voice note from KuraMaisha → Chanzo?. It should show *Ready to read* in the admin app within seconds.

Cost: Whisper is charged per minute of audio, so 1,000 one-minute notes cost a few US dollars. The summaries cost
less. Check current prices on OpenAI's site before setting the limit.

## Rules the show keeps

- **Say the voices are AI, every time.** Episode opening line, description and every clip: *"Chanzo? uses AI voices.
  Every verdict is checked and approved by our editors."* Mark the video as altered or synthetic where YouTube, TikTok
  or Meta ask.
- **No real person's voice.** Use designed or stock ElevenLabs voices. A cloned voice only with that person's written
  agreement for this use.
- **Citizens are never heard on air.** The cast reads their question. No names, phone numbers or addresses.
- **Rate the claim, not the person.** Offer a right of reply when a named public figure's claim is rated false.
- **Balance.** Choose claims and clips across parties and regions; keep a log of who and what was covered.
- **Clips from others:** link or embed, show a short excerpt with the channel credited, spend most of the time on
  analysis. Never re-upload a whole video.
- **Election period:** follow the Media Council of Kenya's election coverage guidelines once campaigning formally starts.

## Episodes (built)

| Step | Where | What happens |
| --- | --- | --- |
| Verdict | admin app → Chanzo → Shortlisted | For each shortlisted claim, an editor writes the claim as it will be read, chooses a verdict (False, Misleading, True, Unverified), and gives the evidence and a link to it. |
| Draft | Episodes → **Draft an episode** | `chanzo-episode.yml` asks OpenAI (gpt-4o) for an 8-minute script in English and a separate one in natural Kiswahili, using only those verdicts and evidence, plus the week's debate point. About a minute. |
| Check | Episodes → Scripts | Editors read and edit both scripts, then **Approve**. Editing an approved script sends it back for approval. |
| Voice | **Voice it** | ElevenLabs voices every line: Chanzo (host, voice `v9jveNHRvJGBWJrgURbD`) and Miss FactCheka (fact-checker, voice `KK5Gx9EDWa7fLFEQYUn3`). The workflow adds the buzzer, short pauses and even loudness, and cuts each claim into a clip that ends with the AI-voices tag. A few minutes. |
| Publish | **Publish in KuraMaisha** | The episode, its claim cards, the clips and a "Share this verdict" image appear in KuraMaisha's Chanzo? tab. The claims are marked "On the show". |

The AI-voices line ("Chanzo? uses AI voices. Every verdict is checked and approved by our editors") is added to the
start of every episode automatically, and every clip ends with a short tag saying the same.

Script format (what editors edit):

```
TITLE: Is the register rigged?
## INTRO
CHANZO: ...
## CLAIM 1
CHANZO: They say ... Chanzo?
[BUZZER]
FACTCHEKA: False. ...
## DEBATE
## OUTRO
```

Settings that can be changed in the workflow's environment: `CHANZO_SCRIPT_MODEL`, `ELEVENLABS_MODEL_EN`
(default eleven_multilingual_v2), `ELEVENLABS_MODEL_SW` (default eleven_v3, which handles Kiswahili; it falls back to
eleven_multilingual_v2), `CHANZO_VOICE_HOST`, `CHANZO_VOICE_FACTCHECKER`.

Setup: run `supabase/migrations/20261221190000_chanzo_episodes.sql`, and add `ELEVENLABS_API_KEY` to GitHub
secrets (Actions). The key is not needed in Supabase.

The cast voices are cloned from two staff members, with their written agreement to their use for election
content as AI-generated speech.

## Next to build

1. **Captioned video clips** for TikTok and Reels, from the audio clips and the share card.
2. **Radio:** a 5-minute cut for community radio partners.

`data/chanzo/episodes.json` holds published episodes and the "On the desk this week" items. A desk item is a debate
point, not a verdict.

## AI drafts in the admin app

Works like UkweliSRHR's Uliza desk. On any note that is ready to read:

- Correct the transcript if needed (the AI reads your corrected version; the original is kept).
- **✨ AI draft** fills the fact-check box (Edge Function `chanzo-draft`, OpenAI `gpt-4o`). It covers every part of
  the note, each in its own paragraph, and marks anything to confirm as `[CHECK: …]`. It never gives a verdict.
- Edit the text until you are satisfied. **⚠ Not complete?** lists the parts of the note: tick what the draft missed,
  add a note, and **Redraft** rewrites it to cover everything. **↩ Restore my own draft** brings back your own words.
- Work in progress stays on your device until you save. Choose the verdict, add the evidence link, and
  **Save and shortlist**. A verdict can't be saved while a `[CHECK: …]` is left in the text.

Deploy: `supabase functions deploy chanzo-draft --project-ref ctwekfmjkxatixpfbour` (uses the existing `OPENAI_API_KEY`).

## Weekly schedule (automatic)

| When (Nairobi) | What happens | Who |
|---|---|---|
| Saturday–Tuesday | Claims come in from KuraMaisha | Public |
| Within the hour | Claude researches each claim in To read and proposes a sourced verdict (`theluthi-chanzo-research`) | Automatic |
| Any time | Read Claude's fact-check: **Approve and shortlist**, edit it, or **Ask Claude to dig further** | Editors |
| Wednesday 06:00 | The episode drafts itself from every shortlisted claim with a verdict (pg_cron `theluthi-chanzo-draft`) | Automatic |
| Wednesday–Thursday | Read the scripts and **Approve** (editing an approved script sends it back for approval) | Editor |
| Thursday 10:00 | Approved episodes are voiced (`theluthi-chanzo-voice`); an editor can also press **Voice it** earlier | Automatic |
| Friday 07:00 | Voiced, approved episodes go live in KuraMaisha with their clips (`theluthi-chanzo-publish`) | Automatic |

Nothing is voiced or published without an editor's approval.

**Campaign Tuesdays (29 May to 7 August 2027):** a second release every Tuesday on the same cycle, two days earlier:
Sunday 06:00 draft (claims shortlisted by Saturday), Monday 10:00 voice, Tuesday 07:00 publish
(`theluthi-chanzo-tue-*`, through `public.chanzo_campaign`, which does nothing outside those dates).
**Election week (Sunday 8 to Saturday 14 August 2027):** a short bulletin (about 3 minutes, no debate segment) every
day on a same-day cycle: 05:00 draft from claims shortlisted overnight, an editor approves, 08:00 voice, 09:00 publish
(`theluthi-chanzo-day-*`). The Friday episode pauses that week and resumes on Friday 20 August. One timetable,
`public.chanzo_scheduled(slot, step)`, decides which release is active on each day, so nothing doubles up.
Bulletins show as "Election-week bulletin" in KuraMaisha and the admin app.

Episode 0 (the introduction and timetable) is in `supabase/seed/chanzo_episode_0.sql`, with the scripts in
`data/chanzo/episode-0-en.txt` and `episode-0-sw.txt`.

## Claude's research (automatic)
Every claim that reaches **To read** (the public's and the claim finder's) is researched by Claude through the Anthropic
API with live web search (`scripts/chanzo_research.py`, workflow `chanzo-research.yml`, started hourly 07:15-22:15 by
`theluthi-chanzo-research` only when a claim is waiting). Claude reads IEBC notices, the Kenya Gazette, Kenya Law,
official data, court records, credible news and fact-checkers, and writes on the claim's card:

- a **proposed verdict** and a **confidence** (high, medium, low);
- the claim as it will be read on air, and the fact-check in plain words, naming who found what;
- **every source**, linked. A link Claude cites that its searches never returned is dropped; with no confirmed source
  the verdict becomes Unverified;
- what couldn't be confirmed, whether a named public figure should be offered a right of reply, and **warnings** (low
  confidence, sources disagree, violence or incitement, one source, old evidence) that call for a closer look.

The editor then selects **Approve and shortlist**, edits the fact-check in the form below it (the form is pre-filled),
or writes what to check and selects **Send back to Claude** under **Ask Claude to dig further**. Nothing reaches an
episode before an editor approves it. The episode draft takes the whole fact-check, including the sources and what
couldn't be confirmed, so the script names who found what and says plainly what is still open.

Setup: run `supabase/migrations/20261230150000_chanzo_research.sql`; add the GitHub secret `ANTHROPIC_API_KEY`. The model
is `claude-sonnet-5-6` (change it with the workflow variable `CHANZO_RESEARCH_MODEL`). A fact-check costs a few US cents
to a few tens of cents, depending on how much searching it needs.

## Where an episode's claims come from
Every shortlisted claim with a verdict goes into Wednesday's draft, whichever way it arrived:

| Source | How it gets to the editors | Marked in admin |
|---|---|---|
| The public | KuraMaisha's Chanzo? tab, voice note or writing | Voice note / Written |
| The claim finder | `chanzo-claims.yml`, daily 06:55: reads the last 7 days of flagged X posts (labels that are claims), news radar headlines and the Desk's shows; writes each checkable claim neutrally and credited; merges repeats; scores 0-100; sends the **5 best a day** to **To read** | From the radar · score, with every place it was seen |
| Fact-checkers | Fact-checks → **Use in next episode** shortlists an Africa Check or PesaCheck fact-check with its verdict, our summary and the link (`chanzo_claim_from_fact_check`) | From a fact-checker |

**Claim score (0-100):** reach (X views up to 30, outlets up to 15) + spread across kinds of source (up to 20) +
heading (violence 20, results 18, registration/ID 16, stations/disinfo 14, IEBC 12, nominations/gender 10, other 6) +
checkability (up to 15) + freshness (up to 10). Only claims scoring 30 or more, with checkability 5 or more, are sent;
the rest wait in `chanzo_claim_pool` for 14 days and gain score if seen again. On Mondays, if more than 60% of the
week's claims concern one party or person, editors get an email to check the balance.

The episode also discusses up to two debate questions put on the Desk. If nothing has a verdict by Tuesday 18:00, the
editors get an email (`theluthi-chanzo-nothing-ready`), because Wednesday's draft needs at least one claim. An episode
of debate questions alone isn't possible yet: the clips and videos are built claim by claim.

**YouTube sources** are read through the YouTube Data API, because YouTube turns away its public feeds from GitHub's
servers. One-time setup: Google Cloud console → create a project → APIs & Services → enable **YouTube Data API v3** →
Credentials → **Create credentials → API key** → restrict it to the YouTube Data API v3. Then add it as the GitHub
secret `YOUTUBE_API_KEY`. A day's run uses about 20 of the 10,000 free daily quota units. Without the key, the watcher
falls back to the public feeds.

## Fact-check feed (automatic)

`fact-checks.yml` runs every 3 hours (pg_cron `theluthi-fact-checks`). It reads Africa Check's fact-check listing and
PesaCheck's feed; when a site turns away requests from GitHub's servers it falls back to PesaCheck's Medium feed and to
Bing and Google News search feeds limited to the fact-checker's site (the log's "Routes" line shows which worked). If an
article page can't be read, the summary is written from the fact-checker's headline only. It keeps Kenya election fact-checks, writes our own summary, alert and Kiswahili, and publishes them to
KuraMaisha's Alerts and "Is this true?", the hub's fact-check list and the bulletins. Editors can take any item down
under Chanzo → Fact-checks. The Health screen warns if it hasn't run for 12 hours.

## Sheng clips and sampling the voices

Full episodes are in English and Kiswahili. Each claim also gets a 60–90 second **Sheng clip** for WhatsApp and
TikTok: the Sheng clip script is drafted with the episode (one `## CLAIM` section per claim), appears as a third box
under Scripts, and must be read by a Sheng speaker before approval. Voicing makes the Sheng clips alongside the
others; KuraMaisha shows "Clip in Sheng" under each claim.

**Sample before voicing:** each episode has "🎧 Sample the voices before voicing", which plays the first line each
character speaks in each language. The **Voice lab** at the top of Episodes plays any line in any voice and language.
Both use the Edge Function `chanzo-voice-sample`, which needs `ELEVENLABS_API_KEY` in Edge Functions → Secrets
(the same key as in GitHub). Each sample uses a few ElevenLabs credits.

## The voices: two setups to compare

Chanzo and Miss FactCheka use the cloned voices of the Imaarisha podcast's Kevo and Charity. Two setups are in
`supabase/functions/_shared/chanzo_voice.json`, read by both the voicing job and the sampler:

| | **Imaarisha podcast** (default) | **InukaPamoja** |
|---|---|---|
| Method | Text to Dialogue: a section's lines voiced together, so the characters react to each other | Text to Speech: one line at a time |
| Model | eleven_v4 (eleven_v3 fallback) | eleven_v4 (eleven_v3 fallback) |
| Direction | A cue per character and language, from the podcast's final builds | "[Kenyan accent]" before each line |
| Voice settings | The voice's own | The voice's own; English similarity 0.95 |
| Pronunciations | Podcast's locked lists + InukaPamoja's additions, all languages | Same, but none in English (as InukaPamoja) |

Lines under 4 words get no cue or direction (it can be read aloud). In the admin app, open an episode's
"🎧 Sample the voices before voicing", switch between the two setups, compare, then press
**Use … for this episode**. The Voice lab has the same choice. To change a cue or a pronunciation, edit the shared file,
redeploy `chanzo-voice-sample`, and test in the Voice lab. Never mention microphones or studios in a cue: it adds an echo.

## Sound kit: signature tune, bumpers, verdict sounds

Chanzo? has its own sound identity, made the way the Imaarisha podcast's was: the tune with **ElevenLabs Music**, the
stings with **ElevenLabs Sound Effects** (prompts in `data/chanzo/sound_kit.json`; instrumental only).

| Sound | Where it plays |
|---|---|
| Signature tune (opening) | Start of every episode. Bumpers (3.5 s cut from it, no extra credits) go between sections, open each clip, and open and close the election-week bulletins |
| Signature tune (closing) | End of every episode |
| Claim reveal | Before each claim |
| Verdict: False / Misleading / True / Not yet verified | Where the script says [BUZZER], matching that claim's verdict |

In the admin app: Chanzo → Episodes → 🎵 **Sound kit**. **Make takes** (two per sound, uses credits; music needs a paid
ElevenLabs plan), listen, **Use this take**. Every episode and clip voiced after that uses the chosen takes; until a
sound is chosen, episodes are voiced without it (and with the plain buzzer). To change the style, edit the prompts in
`sound_kit.json` and make new takes.

## Voice again (re-mix) and Re-record voices

Every recorded line is kept in the private `chanzo-episodes` bucket under `_lines/`, named by exactly what was sent
to ElevenLabs (voice, text, cue, model, setup). So on a voiced episode:

- **Voice again (re-mix)** rebuilds the episode and clips with the current sound kit and reuses every line that
  hasn't changed: no voice credits for those, and the same delivery. Edited lines are recorded fresh.
- **Re-record voices** records every line again (same credits as the first voicing), for a fresh delivery.

The weekly schedule's Thursday voicing reuses lines too. The log shows "N recorded, M reused".

## The desk: content watcher (automatic) and debate points

Every morning at 06:41 `chanzo-desk.yml` reads the sources in `data/chanzo/desk_sources.json` (YouTube channels found
from a video or @handle, podcasts found through Apple Podcasts, or plain feeds), keeps items from the last 45 days, and
asks the AI, from titles and the publishers' own descriptions only, to score each 0–10 for the show, flag one-sided
content, and write a neutral debate question and a line on why it matters in English and Kiswahili. Items scoring 6+
appear in the admin app under **Chanzo → Desk**. Editors edit the question, then **Put on the desk**. The next episode's
debate segment takes the first item on the desk (fairly, no verdict); KuraMaisha shows what's on the desk; publishing the
episode moves the item off the desk. Links only: nothing is downloaded or re-uploaded. Health warns if the watcher hasn't
run for 30 hours. To follow another show, add it to `desk_sources.json` (aim for a balance of outlets and viewpoints).

## Specials and release dates

An episode can carry `publish_not_before` (a date). The scheduled publish run skips it until that day, so a special
can be approved and voiced early, checked in the admin app, and still go out on its day. The admin card shows
"Goes out <date>, 07:00". Pressing "Publish in KuraMaisha" by hand ignores the date.

Episode 1 is a special, "Why are young people not registering?" (supabase/seed/chanzo_episode_1.sql; scripts in
data/chanzo/episode-1-*.txt): one question followed through the ID gate data, two claims (MISLEADING, UNVERIFIED), a
fair debate section and a practical "what you can do" before ward registration opens on 11 January 2027. It is set to
go out on Friday 8 January 2027.
