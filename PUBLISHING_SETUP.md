# Publishing setup (YouTube, Instagram, TikTok)

Every key goes in `C:\Users\yamen\Jarvis\.env` (or the file named below). Never send keys to anyone, never put them in git.
Check each platform with `python publish_<platform>.py --check` after you are done.

## 1. YouTube Shorts
1. https://console.cloud.google.com/projectcreate -> create a project "Jarvis".
2. https://console.cloud.google.com/apis/library/youtube.googleapis.com -> **Enable**.
3. https://console.cloud.google.com/auth/branding (OAuth consent screen) -> External -> app name + your email -> **Audience: add yourself as Test user**.
4. Scope: `https://www.googleapis.com/auth/youtube.upload` (only this one).
5. https://console.cloud.google.com/apis/credentials -> Create credentials -> OAuth client ID -> **Desktop app** -> Download JSON.
6. Save it as `C:\Users\yamen\Jarvis\youtube_client_secret.json`.
7. `pip install google-api-python-client google-auth-oauthlib` then `python youtube_auth.py` (browser opens, allow) -> creates `youtube_token.json`.
- `.env`: `YT_PRIVACY=public` (or `unlisted` / `private`).
- Note: until Google audits the project, its uploads stay **private**. Audit form: https://support.google.com/youtube/contact/yt_api_form

## 2. Instagram Reels
Needs an Instagram **Professional** account (Business or Creator) linked to a **Facebook Page**.
1. https://developers.facebook.com/apps -> Create app -> type **Business**.
2. Add product **Instagram** (Instagram API with Facebook Login).
3. https://developers.facebook.com/tools/explorer/ -> pick your app -> Add permissions:
   `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management` -> Generate Access Token.
4. https://developers.facebook.com/tools/debug/accesstoken/ -> paste the token -> **Extend Access Token** (60 days) -> copy it.
5. `.env`: `IG_ACCESS_TOKEN=<that token>`
6. `python publish_instagram.py --whoami` -> copy the shown id into `.env`: `IG_USER_ID=<id>`
- Renew the token every 60 days (step 4 again).

## 3. TikTok
1. https://developers.tiktok.com/ -> log in -> **Manage apps** -> Connect an app.
2. Add products **Login Kit** and **Content Posting API** (turn on **Direct Post**).
3. Scopes: `user.info.basic`, `video.publish`, `video.upload`.
4. Login Kit -> Redirect URI: a page you control, e.g. `https://yamenabd54-droid.github.io/jarvis/` (must match exactly).
5. Copy **Client key** and **Client secret** into `.env`:
   `TIKTOK_CLIENT_KEY=...`  `TIKTOK_CLIENT_SECRET=...`  `TIKTOK_REDIRECT_URI=<same as step 4>`
6. `python publish_tiktok.py --auth` -> open the link, allow, paste the address you land on -> creates `tiktok_token.json`.
- Until TikTok audits the app, posts are **private only** (`TIKTOK_PRIVACY=SELF_ONLY`). Submit the app for review in the portal to post publicly.

## How it works
Rendered video -> Telegram with buttons **[🚀 YouTube] [📸 Instagram] [🎵 TikTok] [🌐 الكل] [❌ تجاهل]**.
Nothing is published until you tap. A platform that is not set up yet answers with what is missing.
