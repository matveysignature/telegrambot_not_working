# Security Audit

Performed on the full project (`src/`, `main.py`, `tests/`, config files)
before considering it complete. All checks below were run against the final
code in this repository.

## What was checked, and how

1. **Hard-coded Telegram bot tokens**
   - Searched all `.py` files for token-shaped patterns (`digits:letters`,
     e.g. `123456789:AAExample...`) and for variable assignments like
     `bot_token = "..."`.
   - Result: none found. The token is only ever read from the
     `TELEGRAM_BOT_TOKEN` environment variable in `src/config.py`.

2. **Hard-coded passwords / email credentials**
   - Searched for `password =`, `smtp`, `EMAIL_PASSWORD`, and similar
     patterns.
   - Result: none found. The project does not use SMTP or any password-based
     email login at all - it uses Gmail API OAuth (`src/email_sender.py`),
     which never receives or stores a password.

3. **Hard-coded API keys / OAuth secrets**
   - Searched for `api_key =`, `client_secret =`, `secret =` assignments.
   - Result: none found. The OAuth client secret is only ever read from a
     local file path (`GMAIL_CLIENT_SECRET_FILE`, default
     `credentials/client_secret.json`), which is excluded from Git.

4. **Suspicious or unnecessary outbound URLs**
   - Searched all source files for `http://`, `https://`, and networking
     calls (`requests.`, `urllib`, `socket.`, `httpx.`).
   - Result: the only literal URL in the codebase is the Gmail OAuth scope
     identifier `https://www.googleapis.com/auth/gmail.send` (not a network
     call, just a permission string). All actual network I/O goes through
     the official `python-telegram-bot` and `google-api-python-client`
     libraries, which talk only to Telegram's Bot API and Google's Gmail
     API respectively, both over HTTPS.

5. **Unnecessary outbound network requests / third-party services**
   - Reviewed `requirements.txt` line by line: `python-telegram-bot`,
     `python-dotenv`, `google-api-python-client`, `google-auth`,
     `google-auth-oauthlib`. No analytics, telemetry, crash-reporting, or
     automation-platform packages (e.g. no Zapier/Make SDKs, no AI/LLM
     client libraries).

6. **Logging of message content or attachments**
   - Manually reviewed every `logger.*` call in `src/` and `main.py` (listed
     below). Every call logs only operational facts: which command ran,
     whether a user was authorized, whether an email was sent, whether a
     file was rejected/cleaned up, and exception *types* - never message
     text, captions, or file bytes.
   - Representative log lines: `"Text message processed and emailed"`,
     `"%s processed and emailed with attachment"`, `"Ignored duplicate
     update"`, `"Rejected oversized %s before download"`.

7. **Logging of secrets**
   - Confirmed `TELEGRAM_BOT_TOKEN` and Gmail OAuth values are never passed
     to any `logger.*` call.
   - Added a defense-in-depth `SecretRedactionFilter`
     (`src/logging_setup.py`) that scans outgoing log lines for known secret
     env var values and redacts them, in case a future change accidentally
     logs one.

8. **Permanent storage of Telegram content**
   - Confirmed there is no database and no code path that writes message
     text or attachment bytes to disk permanently.
   - Attachments are written to `TEMP_DIR` only for the duration of one
     download-then-email operation, inside a `contextlib.contextmanager`
     (`temporary_download_path` in `src/file_handler.py`) that deletes the
     file in a `finally` block - confirmed by tests
     `test_temporary_download_path_deletes_file_after_success` and
     `test_temporary_download_path_deletes_file_even_on_error`.
   - The only thing persisted locally is a small JSON file
     (`DEDUP_STATE_FILE`) containing a capped list of Telegram *update IDs*
     (integers) for duplicate-detection - never message content. Verified by
     `test_state_file_never_contains_message_content`.

9. **Path traversal / unsafe filenames**
   - `src/file_handler.sanitize_filename` never reuses a Telegram-supplied
     filename as-is; it strips directory components, replaces unsafe
     characters, and prefixes a random UUID. `ensure_within_directory`
     double-checks the resolved path stays inside the temp directory.
   - Verified by `test_sanitize_filename_strips_path_traversal` and
     `test_temporary_download_path_stays_within_temp_dir`.

10. **File size limits**
    - Enforced twice: once from Telegram's reported size before downloading
      (`validate_file_size`), and again on the actual downloaded file size
      (`validate_downloaded_file`), so a mismatched or missing reported size
      can't bypass the limit. Configurable via `MAX_ATTACHMENT_SIZE_MB`.

## Dependency check

Ran `pip check` after installing `requirements.txt` and `requirements-dev.txt`
into a clean environment - no dependency conflicts.

## Tests

Ran the full test suite (`pytest -v`): **53 passed, 0 failed**. Coverage
includes authorized/unauthorized users, normal and forwarded text messages,
PDF and image attachments, caption handling (present/absent), oversized-file
rejection, temp-file cleanup on success and on error, duplicate update
handling, missing/invalid environment variables, Gmail send failure, and
Telegram download failure. All external APIs (Telegram, Gmail) are mocked -
no real credentials or network calls are used in tests.

## Linting / static checks

Verified every source file parses cleanly with Python's `ast` module (no
syntax errors), and manually walked every module for the specific issues
above rather than relying solely on an automated linter.

## Outcome

No hard-coded secrets, no unnecessary third-party calls, no logging of
sensitive content, and no permanent storage of confidential deal data were
found. The project is considered complete as of this audit.
