# Telegram Deal Intake Bot

A private bot that watches messages sent to your Telegram bot (**@DealIntakeBot**)
from a small allowlist of approved users, and automatically emails the content
(text, forwarded messages, PDFs, documents, photos, and captions) to:

**Matvey.rolett@signatureventures.com**

It runs entirely on your own computer using Telegram long polling - there is
no public server, no open ports, and no third-party automation service
involved. See **"How it works" and "Security architecture"** below for the
full picture.

---

## 0. Before you start - what you'll need

- A computer with Python 3.10+ installed, that you can leave running while
  you want the bot active (see "Keeping it running" below).
- Your Telegram bot token from @BotFather (you already created @DealIntakeBot).
- A Google account you're happy to send these emails "from" (Gmail API OAuth -
  we never see or store your password).
- About 15 minutes.

Nothing here requires you to write code.

---

## 1. Install dependencies

Open a terminal in this project folder (`telegram-deal-bot/`) and run:

```bash
python3 -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

This creates an isolated Python environment (`.venv`) and installs only the
packages this bot needs: the Telegram bot library, the Gmail API client, and
a helper for reading `.env` files.

---

## 2. Create your `.env` file

Copy the example file:

```bash
cp .env.example .env
```

`.env` is where all secrets and settings live. It is already listed in
`.gitignore`, so it will never accidentally get committed to Git.

**Do not paste your bot token into any file other than `.env`, and never
paste it into this chat or into any source code file.**

---

## 3. Enter your Telegram bot token

Open `.env` in a plain text editor (Notepad, TextEdit, VS Code, nano, etc.)
and fill in the line:

```
TELEGRAM_BOT_TOKEN=paste-your-real-token-here
```

You got this token from @BotFather when you created @DealIntakeBot. If you
don't have it anymore, message @BotFather, send `/mytoken` (or `/token`),
select @DealIntakeBot, and it will show you the token again.

Save the file. That's the only place this token should ever live.

---

## 4. Find your Telegram user ID with `/myid`

The bot needs to know *which* Telegram accounts are allowed to trigger
emails. To find your own numeric ID safely:

1. Temporarily set a placeholder allowlist so the bot can start. In `.env`,
   set:
   ```
   AUTHORIZED_TELEGRAM_USER_IDS=0
   ```
   (This is a value nobody has, so no real user is authorized yet - but it
   lets the bot start up so you can use `/myid`.)

2. Set up Gmail OAuth first (step 6 below) if you haven't yet - the bot
   needs it to start. If you'd rather not do that yet, you can temporarily
   comment out the Gmail wiring; but it's usually faster to just do step 6
   first, then come back here.

3. Start the bot (step 7 below):
   ```bash
   python main.py
   ```

4. In Telegram, open a chat with **@DealIntakeBot** and send:
   ```
   /myid
   ```
   The bot will reply with your numeric Telegram user ID, e.g. `123456789`.
   This ID is not stored or sent anywhere else.

5. Stop the bot with `Ctrl+C`.

---

## 5. Add your ID to the allowlist

Edit `.env` again and replace the placeholder with your real ID:

```
AUTHORIZED_TELEGRAM_USER_IDS=123456789
```

To authorize more than one person, separate IDs with commas:

```
AUTHORIZED_TELEGRAM_USER_IDS=123456789,987654321
```

Only people whose IDs are listed here can use the bot. Everyone else gets a
generic "You are not authorized to use this bot." reply, and nothing they
send is processed, emailed, or stored.

---

## 6. Set up Gmail OAuth (one-time)

We use Google's official OAuth 2.0 flow so this bot can send email *as your
Google account* without ever seeing your password.

**A. Create an OAuth client in Google Cloud Console:**

1. Go to https://console.cloud.google.com/ and create a new project (or pick
   an existing one you're happy to use for this).
2. Go to **APIs & Services -> Library**, search for **Gmail API**, and click
   **Enable**.
3. Go to **APIs & Services -> OAuth consent screen**. Choose **External**
   (unless you have a Google Workspace org, then **Internal** is fine), fill
   in the minimal required fields (app name, your email), and save. You can
   leave it in "Testing" mode - you don't need to publish it, since only you
   will use it.
4. Under **Audience** (or "Test users" in older UI), add your own Google
   account as a test user.
5. Go to **APIs & Services -> Credentials -> Create Credentials -> OAuth
   client ID**. Choose **Desktop app** as the application type. Give it any
   name.
6. Click **Download JSON**. This is your `client_secret.json`.

**B. Put the file where the bot expects it:**

Move the downloaded file into this project's `credentials/` folder and name
it exactly:

```
credentials/client_secret.json
```

This folder is already covered by `.gitignore`, so it will never be
committed to Git.

**C. Authorize your account:**

The first time the bot runs and needs to send an email, it will
automatically open a browser window asking you to log in with the Google
account you want to send *from*, and approve a permission called **"Send
email on your behalf"** (this is the narrowest Gmail permission that exists -
the bot cannot read your inbox, contacts, or anything else).

After you approve it once, a file `credentials/gmail_token.json` is created
automatically to remember that approval. You won't need to repeat this step
unless you revoke access or delete that file.

---

## 7. Start the bot

```bash
python main.py
```

You should see log output like:

```
2026-08-11 12:00:00 | INFO | __main__ | Starting Telegram Deal Intake Bot (long polling)
```

The very first time this reaches the email-sending step, a browser window
will open for the Gmail authorization described above.

**The bot only works while this command is running.** If you close the
terminal or turn off your computer, the bot stops receiving messages until
you run `python main.py` again. It does not run in the "cloud" unless you
choose to deploy it somewhere yourself later.

To stop it safely at any time, press **Ctrl+C** in the terminal.

---

## 8. Send a test message

In Telegram, open your chat with **@DealIntakeBot** (as an authorized user)
and send:

```
New company, looks interesting. Raising €3m.
```

## 9. Send a test PDF

Attach any PDF file to a message to the bot (with or without a caption) and
send it.

## 10. Confirm the email arrives

Check the inbox at **Matvey.rolett@signatureventures.com**. You should see:

- One email with subject `[Telegram Deal Intake] New Message` containing
  your text.
- One email with subject `[Telegram Deal Intake] Document Received` with
  the PDF attached.

If something doesn't arrive, check the terminal output for an `ERROR` log
line - it will describe what went wrong without exposing any secrets.

---

## How it works

```
Telegram user (you)
      |
      v
@DealIntakeBot  (Telegram Bot API, long polling - no public server)
      |
      v
Is this Telegram user ID on the allowlist?  --- no --> generic refusal, nothing processed
      | yes
      v
Read message text / caption, download attachment to a temp folder if present
      |
      v
Build the email (subject + body per message type)
      |
      v
Send via Gmail API (OAuth) to Matvey.rolett@signatureventures.com
      |
      v
Delete the temporary attachment file (always, even on error)
```

## Security architecture (plain English)

- **No secrets in code.** The bot token and all settings come from your
  local `.env` file and the `credentials/` folder, both excluded from Git via
  `.gitignore`. Nothing secret is ever printed or logged.
- **Allowlist, not a password.** Only Telegram numeric user IDs you explicitly
  list in `AUTHORIZED_TELEGRAM_USER_IDS` can trigger an email. Everyone else
  is refused before any processing happens.
- **OAuth instead of a Gmail password.** The bot never sees or stores your
  Google password. It uses Google's official OAuth flow with the narrowest
  possible permission (`gmail.send` - can send mail, cannot read your inbox).
- **No permanent storage.** Message text and captions are only held in memory
  long enough to build and send the email. Attachments are downloaded to a
  temporary folder, attached to the email, and deleted immediately afterward
  - including if something goes wrong (the cleanup happens in a `finally`
  block).
- **No logging of content.** Logs only ever say things like "message
  processed" or "email sent" - never the message text, captions, or file
  contents, and never secrets. A redaction filter is also in place as a
  safety net.
- **No third parties.** The only network calls this bot makes are to
  Telegram's official Bot API and Google's official Gmail API, both over
  HTTPS. No analytics, no AI APIs, no automation platforms (Zapier/Make),
  no external logging services.
- **File safety.** Filenames from Telegram are never trusted directly (this
  prevents path-traversal tricks); attachments are capped at a configurable
  maximum size (`MAX_ATTACHMENT_SIZE_MB` in `.env`, default 20 MB).
- **Duplicate protection.** A small local file remembers recently-processed
  Telegram update IDs (never message content) so a redelivered update from
  Telegram doesn't cause a duplicate email.
- **Long polling, not a webhook.** The bot reaches out to Telegram, not the
  other way around, so no ports need to be opened on your computer and no
  public server is required.

---

## Running tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

Tests use mocked Telegram and Gmail objects - no real credentials or network
calls are used. See `SECURITY_AUDIT.md` for what was checked before this
project was considered complete.

---

## Configuration reference (`.env`)

| Variable | Required | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | yes | Your bot's token from @BotFather. Never commit this. |
| `AUTHORIZED_TELEGRAM_USER_IDS` | yes | Comma-separated Telegram numeric user IDs allowed to use the bot. |
| `DESTINATION_EMAIL` | yes | Where deal intake emails are sent. Defaults to `Matvey.rolett@signatureventures.com`. |
| `GMAIL_CLIENT_SECRET_FILE` | no (default provided) | Path to the OAuth client secret JSON from Google Cloud Console. |
| `GMAIL_TOKEN_FILE` | no (default provided) | Path where the local OAuth token cache is stored after you authorize. |
| `MAX_ATTACHMENT_SIZE_MB` | no (default `20`) | Maximum attachment size accepted, in megabytes. |
| `TEMP_DIR` | no (default `tmp_attachments`) | Folder used briefly to hold a downloaded attachment before it's emailed and deleted. |
| `DEDUP_STATE_FILE` | no (default `state/processed_updates.json`) | Local file tracking recently-processed Telegram update IDs. |
| `LOG_LEVEL` | no (default `INFO`) | Logging verbosity: `DEBUG`, `INFO`, `WARNING`, or `ERROR`. |

---

## Troubleshooting

- **"Configuration error: Missing required environment variable..."** - open
  `.env` and make sure the named variable has a value.
- **Bot doesn't respond at all** - make sure `python main.py` is still
  running in a terminal window; check for `ERROR` lines in its output.
- **"You are not authorized to use this bot."** - your Telegram user ID isn't
  in `AUTHORIZED_TELEGRAM_USER_IDS` yet. Use `/myid` and add it.
- **Browser doesn't open for Gmail authorization** - make sure
  `credentials/client_secret.json` exists and is the Desktop-app OAuth client
  you downloaded from Google Cloud Console.
- **"That file is too large for this bot."** - raise `MAX_ATTACHMENT_SIZE_MB`
  in `.env` if you need to accept larger pitch decks.
