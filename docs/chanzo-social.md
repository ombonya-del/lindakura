# Chanzo? on social media

Chanzo? posts on four accounts. They all use the sign-in chanzo.ke.254@gmail.com:

| Platform | Account |
|---|---|
| YouTube | https://www.youtube.com/@ChanzoKE |
| Instagram | https://www.instagram.com/chanzoke/ |
| TikTok | https://www.tiktok.com/@chanzoke |
| X | https://x.com/Chanzo_KE |

X and Instagram are posted through their APIs from Supabase, so they never wait for a computer (see **X and Instagram through their APIs** below). YouTube and TikTok are still posted through their normal websites by a scheduled Claude run in the Chanzo? Chrome profile, until their API audits are approved.

## How a clip gets from the script to social media

1. **Voicing** (`chanzo-episode.yml`, action voice). For every claim clip (English, Kiswahili, Sheng), `scripts/chanzo_video.py` makes:
   - a 9:16 video with three cards: the claim, the verdict with the evidence, and an end card;
   - a moving sound wave on the video;
   - the post texts for YouTube Shorts, TikTok, Instagram Reels and X.

   The video is saved as `chanzo-episodes/<episode>/video-<n>-<lang>.mp4`. The texts go in the clip's `post` field. If a video fails, the voicing still finishes.
2. **Publishing in KuraMaisha.** The trigger `chanzo_social_release` starts `chanzo-social.yml`. That workflow makes a public GitHub release, `chanzo-episode-<number>`, containing the videos, `social.json` and `posts.md`. Nothing goes out before the episode is published.
3. **Posting.** `chanzo-post.yml` posts each clip to X and Instagram at 08:47 and 17:47 Nairobi time. A scheduled Claude run each morning (09:20) uses the Chanzo? Chrome profile for YouTube and TikTok; it reads the newest release, skips anything already on an account, uploads with the AI label switched on, and records the links.
4. **Admin → Chanzo → Episodes → Social media videos.** Here you can:
   - download a video;
   - copy any platform's text;
   - paste a posted link back by hand.

   The links are saved in `chanzo_social_posts`.

## Rules

- Every post says the voices are AI and carries the platform's AI label:
  - YouTube: "Altered or synthetic content: Yes";
  - TikTok: "AI-generated content";
  - Instagram: "AI label".
- Use our own summaries and link the sources. Never re-upload anyone else's video or audio.
- Rate claims, not people. Never name private accounts.
- Each video stays under 3.8 MB, so the browser can upload it.
- The full episode stays on KuraMaisha. A long YouTube version is posted by hand if we want one.

## Whole episodes on YouTube (long form)
This is the same method UkweliSRHR used: a text block per video (title, description, settings), uploaded through YouTube Studio's normal website, into a playlist per language.
- **Where the texts come from.** `chanzo_video.episode_youtube()` writes them. The release's `social.json` lists each episode video (`episode_videos`) and `posts.md` shows the texts.
- **How the file gets in.** The videos are 15 to 30 MB, too big for the browser upload tool. So inside YouTube Studio the posting run fetches the file from Supabase storage, using a signed link and the public anon key, and hands it to Studio's own file input. Only published episodes can be signed.
- **Settings.** Every video goes in "Chanzo? · English" or "Chanzo? · Kiswahili", marked "Yes, AI was used" (the AI voices) and "No, it's not made for kids", under News & Politics, in its language, as Public.
- **The log.** The run records each link in admin (`chanzo_social_posts`, item `episode-en` / `episode-sw`, platform `youtube`).
- **First upload:** Episode 1 in English, https://youtu.be/kRUrSXfJyas (22 Dec 2026).

## X and Instagram through their APIs
`scripts/chanzo_post.py` (workflow `chanzo-post.yml`, Supabase job `theluthi-chanzo-post`) finds clips of episodes
published in the last 14 days, skips anything already recorded in `chanzo_social_posts`, and posts the rest: English
first, then Kiswahili, then Sheng, at most 6 per platform per run. Each link is recorded, so the admin app shows it and
nothing is posted twice. A failed post shows on the Health screen ("Chanzo? on X and Instagram") and emails the
editors. **Run now** there, or Actions → Chanzo post → Run workflow (tick **dry run** to see what it would post).

- **Start:** only episodes published from 30 December 2026 (15:00 Nairobi) on. Earlier ones were posted by the Chrome run.
- **Captions** are the clip's own `post.x.text` and `post.instagram.caption`, which always carry the AI-voices line.
  Instagram's "AI info" switch is not available through the API, so API posts rely on that line.
- **Cost:** X charges per post; a post with a link is $0.20, so an episode's nine clips cost about $1.80. Instagram is free.

### One-time setup
1. `supabase db push` (adds the clock and the Health line).
2. **X:** in the X developer console, set the app's permissions to **Read and write** (posting needs it). Then GitHub →
   Actions → **X sign-in**: step `start`, account `chanzo`; open the link while signed in to X as **@Chanzo_KE**
   (sign out of @vombonya first), approve, copy the code; run again with step `finish`, account `chanzo`, and paste it.
3. **Instagram:**
   - In the Instagram app, signed in as @chanzoke: Settings → Account type and tools → switch to a professional
     account (Creator or Business). No Facebook Page is needed.
   - developers.facebook.com → My apps → Create app → use case "Manage messaging & content on Instagram" →
     **API setup with Instagram business login** → **Add account** and sign in as @chanzoke → **Generate token**
     (permissions `instagram_business_basic` and `instagram_business_content_publish`). The app can stay in
     development mode, because @chanzoke has a role on it.
   - GitHub → Settings → Secrets and variables → Actions: add `IG_ACCESS_TOKEN` with that token. It lasts 60 days;
     the job renews it every 20 days and keeps the new one in Supabase, so the secret is only the starting value.
4. Actions → **Chanzo post** → Run workflow with **dry run**, then without.

If a platform has no sign-in yet, the job leaves it to the Chrome run and says "not connected yet". To reconnect X,
run step 2 again; for Instagram, generate a new token and replace the secret, then delete the `chanzo_instagram` row
in `x_api_tokens` (SQL editor) so the new one is used.
