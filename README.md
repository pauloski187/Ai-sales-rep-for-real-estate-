# Realty Flow AI Backend

FastAPI backend for AI real estate agent.

## Gmail Setup

This section explains how to enable the Gmail API, obtain OAuth credentials, and test Gmail functionality included in this repository. The instructions are beginner-friendly and walk through required environment variables and a simple test script `backend/test_gmail.py`.

Prerequisites:
- A Google account with access to Google Cloud Console.
- `python` 3.10+ and a virtual environment for installing packages.

1) Enable Gmail API in Google Cloud Console
   - Go to https://console.cloud.google.com/
   - Create a new project (or select an existing one).
   - In the left-hand menu, go to **APIs & Services > Library**.
   - Search for **Gmail API** and click **Enable**.

2) Create OAuth 2.0 Client Credentials and download `credentials.json`
   - In the Cloud Console, go to **APIs & Services > Credentials**.
   - Click **Create Credentials > OAuth client ID**.
   - If prompted, configure the OAuth consent screen (set an app name, support email, and add scopes if required).
   - Choose **Application type: Desktop app** (recommended for local testing) and create the client.
   - Download the JSON and save it as `backend/credentials.json` (or anywhere you prefer and set `GMAIL_CREDENTIALS_FILE` accordingly).

3) Required environment variables (add to `backend/.env` or your shell)
   - `GMAIL_ADDRESS` — your email address (example: `paulolusola0@gmail.com`)
   - `GMAIL_APP_PASSWORD` — optional app password if you plan to use SMTP sending (keep secret)
   - `GMAIL_SCOPES` — scopes required for the app. Defaults: ["https://www.googleapis.com/auth/gmail.readonly","https://www.googleapis.com/auth/gmail.send"]
   - `GMAIL_TOKEN_FILE` — where `token.json` will be stored after the OAuth flow (default `backend/token.json`)
   - `GMAIL_CREDENTIALS_FILE` — path to the downloaded OAuth client JSON (default `backend/credentials.json`)

   Example `.env` entries (do NOT commit real secrets):

   ```env
   GMAIL_ADDRESS=paulolusola0@gmail.com
   GMAIL_APP_PASSWORD=your_app_password_here
   GMAIL_TOKEN_FILE=./backend/token.json
   GMAIL_CREDENTIALS_FILE=./backend/credentials.json
   GMAIL_SCOPES=["https://www.googleapis.com/auth/gmail.readonly","https://www.googleapis.com/auth/gmail.send"]
   ```

4) Install dependencies
   From the project root, install the backend requirements (prefer a virtualenv):
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r backend/requirements.txt
   ```

5) Run the OAuth flow (first-time setup)
   - The repository includes `backend/services/gmail_service.py` which contains `authenticate_gmail()`.
   - Run the auth flow once to create `token.json`:
     ```bash
     python -c "from backend.services.gmail_service import authenticate_gmail; print(authenticate_gmail(client_secrets_file='backend/credentials.json', token_path='backend/token.json'))"
     ```
   - A browser window will open asking you to sign in and grant the requested Gmail scopes. After completion `backend/token.json` will be saved.

6) Test with `backend/test_gmail.py`
   - A small test script is included as `backend/test_gmail.py` which demonstrates:
     - Reading unread emails using the Gmail API
     - Sending an email via SMTP with an app password (optional)
   - Run the test script:
     ```bash
     python backend/test_gmail.py
     ```
   - The script prints results and returns concise dicts for success/failure. Check logs for detailed error information.

Security notes
- Never commit `backend/token.json`, `backend/credentials.json`, or any real app passwords to Git.
- Rotate app passwords if they are ever accidentally exposed.

If you'd like, I can also add CI-friendly mocks for the Gmail calls or create an integration test that runs only when credentials are present.

## Testing Follow-Up System
```bash
# Run interactive test suite
python backend/test_follow_up.py

# Start the scheduler
nohup python -m backend.run_follow_up_scheduler > follow_ups.log 2>&1 &

# Check scheduler logs
tail -f follow_ups.log

# Stop scheduler
kill $(cat follow_up_scheduler.pid)
```
