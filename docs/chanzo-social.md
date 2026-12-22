# Chanzo? on social media

Chanzo? posts on four accounts. They all use the sign-in chanzo.ke.254@gmail.com:

| Platform | Account |
|---|---|
| YouTube | https://www.youtube.com/@ChanzoKE |
| Instagram | https://www.instagram.com/chanzoke/ |
| TikTok | https://www.tiktok.com/@chanzoke |
| X | https://x.com/Chanzo_KE |

We post through each platform's normal website, the same way as UkweliSRHR. There are no developer apps and no API keys.

## How a clip gets from the script to social media

1. **Voicing** (`chanzo-episode.yml`, action voice). For every claim clip (English, Kiswahili, Sheng), `scripts/chanzo_video.py` makes:
   - a 9:16 video with three cards: the claim, the verdict with the evidence, and an end card;
   - a moving sound wave on the video;
   - the post texts for YouTube Shorts, TikTok, Instagram Reels and X.

   The video is saved as `chanzo-episodes/<episode>/video-<n>-<lang>.mp4`. The texts go in the clip's `post` field. If a video fails, the voicing still finishes.
2. **Publishing in KuraMaisha.** The trigger `chanzo_social_release` starts `chanzo-social.yml`. That workflow makes a public GitHub release, `chanzo-episode-<number>`, containing the videos, `social.json` and `posts.md`. Nothing goes out before the episode is published.
3. **Posting.** A scheduled Claude run each morning uses the Chanzo? Chrome profile. It reads the newest release, uploads each video to the four accounts with the AI label switched on, and records the links.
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
