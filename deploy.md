# Render Deployment (Production) - IMAP Read + SMTP Send (No OAuth)

This guide deploys the backend to Render and enables production auto-reply to incoming Gmail using:
- IMAP for reading incoming emails
- Gmail API (OAuth) for sending replies (free, no domain required)

This mode DOES require OAuth files for sending:
- `credentials.json`
- `token.json`

## 1) Create The Render Web Service

In Render Dashboard:
1. Click `New +` -> `Web Service`
2. Select your GitHub repo and branch `main`
3. Set:
- Language: `Python 3`
- Region: your preferred region (Virginia is fine)

### Build Command

```bash
pip install -r requirements.txt
```

### Start Command (Runs API + Email Monitor)

Paste this EXACTLY (do not type `$`):

```bash
bash -lc 'ln -sfn . backend; python -u -m backend.services.lead_monitor & uvicorn backend.main:app --host 0.0.0.0 --port $PORT'
```

## 2) Environment Variables (Render -> Environment)

Set these (key + value):

Required:
- `ENVIRONMENT=production`
- `PYTHON_VERSION=3.12.9`
- `DATABASE_URL=...` (your Postgres URL)
- `GROQ_API_KEY=...` (if you use Groq features)
- `CAL_API_KEY=...` (if you use Cal.com features)
- `SUPABASE_URL=...` (if used)
- `SUPABASE_KEY=...` (if used)

Email monitor (IMAP read + Gmail API send):
- `GMAIL_READ_MODE=imap`
- `GMAIL_ADDRESS=your@gmail.com`
- `GMAIL_APP_PASSWORD=your_gmail_app_password`
- `GMAIL_DRY_RUN=false`
- `GMAIL_POLL_INTERVAL=60`
 - `EMAIL_SEND_PROVIDER=gmail_api`

Gmail API send (OAuth files):
- `GMAIL_CREDENTIALS_FILE=/etc/secrets/credentials.json`
- `GMAIL_TOKEN_FILE=/tmp/token.json` (recommended: writable for refresh)

Render start command should copy the token secret file to `/tmp/token.json` before starting the app (if you store it as a secret file).

Optional (can leave unset):
- `GMAIL_IMAP_HOST=imap.gmail.com`
- `GMAIL_IMAP_PORT=993`
- `GMAIL_SMTP_HOST=smtp.gmail.com`
- `GMAIL_SMTP_PORT=587`

Important:
- Delete any wrong env vars like `token.json=...` or `credentials.json=...` (invalid keys).
- Upload `credentials.json` and `token.json` as Render Secret Files (do not paste JSON into env vars).

## 3) Deploy

1. Click `Save Changes`
2. Trigger `Manual Deploy` (or wait for auto-deploy)

## 4) Verify It Works

### API health
Open:
- `https://<your-service>.onrender.com/health`

Expected:
```json
{"status":"healthy"}
```

### Email monitor
In Render -> Service -> Logs, confirm you see lines like:
- `Starting Gmail lead monitor; polling every 60 seconds`
- `No unseen IMAP messages found` (or it finds messages)

### End-to-end test
1. From another email account, send a NEW email to your Gmail:
   - Subject: `Need 2-bedroom apartment in Lekki`
   - Body: `Can I schedule a viewing tomorrow at 3pm?`
2. Wait up to 60 seconds
3. Confirm:
   - Sender receives an auto-reply
   - In your Gmail, the message becomes Seen and gets label `REALTY_PROCESSED` (if Gmail labels are supported)

## 5) If Render Settings Shows “Load failed”

If you cannot edit Start Command/Env because the Render page shows `Load failed`:
1. Do NOT fight the broken settings page.
2. Create a NEW Render Web Service from the same repo/branch.
3. Set Build/Start/Env during creation (those screens usually work).
4. Deploy, verify logs, then delete the old service later.
