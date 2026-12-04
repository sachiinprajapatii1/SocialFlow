# SocialFlow (Rs.0) - YouTube Shorts + Instagram Reels auto-poster

GitHub Actions har 10 min worker chalata hai -> IST slot check -> R2 se agli video ->
YouTube/Instagram par post -> Supabase mein record (duplicate protection + retry).
Telegram par alert (optional). Sab kuch **env/Variables** se control hota hai.

## Env se kya badlein (GitHub > Settings > Secrets and variables > Actions > Variables)
Naya variable add karne par workflow edit nahi karna padta (sab auto-load hote hain).

| Kya | Variable |
|---|---|
| Time (dono) / alag | `POST_TIMES=09:00,19:00` / `YT_POST_TIMES`, `IG_POST_TIMES` |
| Kitni video har time | `VIDEOS_PER_SLOT` / `YT_VIDEOS_PER_SLOT`, `IG_VIDEOS_PER_SLOT` |
| YouTube text | `YT_TITLE`, `YT_DESCRIPTION`, `YT_KEYWORDS`, `YT_HASHTAGS`, `YT_PRIVACY` |
| Instagram text | `IG_CAPTION`, `IG_HASHTAGS` |
| Hashtag limit / rotate | `YT_HASHTAGS_MAX`, `IG_HASHTAGS_MAX`, `*_HASHTAGS_SHUFFLE=true` |
| Platform band | `YT_ENABLED=false`, `IG_ENABLED=false` |
| Retry / limits | `MAX_RETRIES`, `YT_MAX_SECONDS`, `IG_MAX_SECONDS`, `VALIDATE` |
| Test | `DRY_RUN=true` ya Run workflow mein **dry_run / force** tick |

Placeholders: `{name}` `{hashtags}` `{keywords}` `{date}`. Nayi line: `\n`.
Video naam `001_morning_tips.mp4` -> name "morning tips". Order = naam ka order.

### Kisi ek video ka alag text (optional)
R2 mein video ke saath same naam ka `.json` rakho: `videos/001_morning_tips.json`
```json
{"name":"Morning Tips","youtube":{"title":"5 Tips #Shorts","hashtags":["tips","morning"]},
 "instagram":{"caption":"Try this!\n\n#tips"}}
```

## Safety features
- Duplicate rok: (platform, video) unique + file-hash check.
- Failed video max 3 baar retry; YouTube quota error par attempt wapas milta hai.
- Invalid video (landscape / bahut lambi / chhoti) automatically skip + alert.
- Secrets logs/Telegram mein mask hote hain; Instagram token header mein jata hai.
- Config galat ho to run saaf error ke saath fail hota hai; kuch fail ho to workflow red (GitHub email).
- Video khatam hone par ya `LOW_STOCK` par Telegram alert.

## Setup (ek baar)
1. **GitHub**: **public** repo banao, code push karo (`git init`, `git add .`, `git commit`, `git push`).
2. **Supabase**: project -> SQL Editor mein `sql/schema.sql` run -> URL + service_role key.
3. **Cloudflare R2**: bucket -> r2.dev public ON -> API token (Object Read & Write) -> `videos/` mein videos (9:16 MP4).
4. **Secrets**: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`.
   **Variables**: `R2_BUCKET`, `R2_PREFIX=videos/`, `R2_PUBLIC_URL`, `POST_TIMES`, text wale variables.
5. **Test**: Actions > socialflow-worker > Run workflow > `dry_run` tick.
6. **YouTube**: Google Cloud > YouTube Data API v3 > OAuth consent **In production** > Desktop client >
   `python tools/get_youtube_token.py client_secret.json` > Secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.
   Pehle `YT_PRIVACY=private` se test.
7. **Instagram**: Professional account + linked Facebook Page + Meta app (`instagram_content_publish`).
   Graph API Explorer se short token lo, phir
   `python tools/get_instagram_token.py APP_ID APP_SECRET SHORT_TOKEN` -> Secrets: `IG_USER_ID`, `IG_ACCESS_TOKEN`.
8. **Telegram (optional)**: @BotFather se bot -> `TELEGRAM_BOT_TOKEN`; bot ko message bhejo, chat id
   `https://api.telegram.org/bot<TOKEN>/getUpdates` se lo -> `TELEGRAM_CHAT_ID` (Secrets).
9. Live: `DRY_RUN=false`. Ek platform test: `IG_ENABLED=false` / `YT_ENABLED=false`. "force" tick = slot ignore.

## Local
```
pip install -r requirements.txt
cp .env.example .env        # bharo
python -m worker.main       # chalao
python -m worker.report     # status
python -m unittest discover -s tests -t .
```

## Limits (sach)
- GitHub cron 5-30 min late ho sakta hai; `SLOT_WINDOW_MIN=29` se slot nahi chhootta.
- YouTube ~6 uploads/day (quota); unaudited project ki videos private lock ho sakti hain (Google audit form).
- Public repo mein 60 din inactivity se schedule band hota hai; workflow ka keep-alive step best-effort hai, check karte rehna.
- Instagram Graph API version `IG_API_VERSION` (default v23.0): purane version Meta hata deta hai, changelog dekho.
- Worker crash ke beech Instagram publish ho jaye to rare duplicate possible hai.
- Free tiers badalte rehte hain; apne account par limits verify karo.
