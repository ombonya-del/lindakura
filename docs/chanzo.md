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

## Next to build

1. **Episode builder:** from shortlisted claims with an approved verdict, draft a script (cold open, three claims with
   the buzzer moment, one debate point, sign-off), an editor approves it, then ElevenLabs voices it in English and
   Kiswahili. Output: audio for radio and podcasts, plus captioned clips.
2. **Publishing:** approved episodes are added to `data/chanzo/episodes.json`, which KuraMaisha shows with each claim,
   its verdict and its receipt.
3. **Radio:** a 5-minute cut for community radio partners.

`data/chanzo/episodes.json` holds published episodes and the "On the desk this week" items. A desk item is a debate
point, not a verdict.
