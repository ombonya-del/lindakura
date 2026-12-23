# Chanzo? app: chanzo.theluthi.org

Chanzo? has its own public app, at chanzo.theluthi.org. It is open to everyone, with no sign-in. KuraMaisha's Chanzo tab links to it.

It is served from the same Vercel project as theluthi.org, in the same way as admin.theluthi.org. `middleware.js` sends the `chanzo.theluthi.org` host to the files in `chanzo/`. On that host nothing else from the·lu·thi is reachable.

| Address | Shows |
|---|---|
| `/` | This week: the latest episode, the claims on air, the desk |
| `/1`, `/2` … | That episode, open in the Episodes list. Every share uses these links. |
| `/privacy` | The privacy notice (Community Media Trust is the data controller) |

## Files
- `chanzo/index.html`, `chanzo/app.css` and `chanzo/app.js`: the app. It has a strict content security policy, so nothing inline.
- `chanzo/app.webmanifest`: the app's name, icon and start address.
- `chanzo-sw.js`: the offline shell. Pages come from the network first, and episodes and media are never cached.
- `supabase/migrations/20261222200000_chanzo_public.sql`: sets up what the app reads.
  - The views `chanzo_public_episodes` and `chanzo_public_desk` carry public columns only: no scripts, no editor names, no errors.
  - Anyone can play the audio and video of published episodes. Nothing else in the bucket is public.

## Setting up the domain (once)
1. In Vercel, open the theluthi project, go to Settings → Domains, and add `chanzo.theluthi.org`.
2. Add the DNS record Vercel shows (a CNAME to `cname.vercel-dns.com`) wherever theluthi.org's DNS is managed.
3. Change the website link on YouTube, TikTok, Instagram and X to `https://chanzo.theluthi.org`.

## Not in this version
Ask Chanzo? (sending a voice note) still happens in KuraMaisha. A public version needs:
- anonymous sign-in in Supabase;
- a CAPTCHA (Cloudflare Turnstile), to keep the inbox free of spam.

## Listen or watch
Voicing also makes the whole episode as a 16:9 video, in English and Kiswahili (`<episode>/episode-<lang>.mp4`, columns `video_en` and `video_sw`). The cards follow the script:
- the title;
- each claim as it is discussed;
- the verdict from the buzzer;
- the end card;
- a moving sound wave throughout.

The top of every episode, in the Chanzo? app and in KuraMaisha's Chanzo? tab, offers **Listen** or **Watch**. The video streams from a signed link that lasts two hours, and nothing plays until it is tapped. Full episodes are about 15 MB, too big for the browser posting run, so admin offers a download for posting them to YouTube by hand.

### What the episode video shows
`scripts/chanzo_scenes.py` makes one card per spoken line, timed from the voiced audio. Each card has:
- the speaker (CHANZO in red, FACTCHEKA in green), the words being said, and the segment's name;
- the Paper style (chosen 23 Dec 2026): white backgrounds, with the colour in the figures, icons, map and labels, a different accent for each segment;
- one visual, picked from the line itself:
  - a big number, for a figure such as "55%" or "1 in 5" (figures written out in words, "fifty-five in every hundred", count too);
  - a map of Kenya with the named counties or regions lit up (Mt Kenya, Western, Nyanza, Ukambani, Rift Valley, the north, the Coast);
  - an icon: ID card, ballot box, chart, phone, protest, calendar or question.

Between segments, the music carries the next segment's name. The verdict card comes at the buzzer, and the end card over the closing music. County shapes come from geoBoundaries (CC BY 4.0), in `assets/maps/kenya_counties.json`, and are listed in Credits.
