# Security and student data

This page explains, in plain words, how the site protects your students and what you should
do on your side. The code is public on GitHub; that is fine, because **no password, key or
student data is ever stored in the code**. They live only in Streamlit's private "Secrets",
in your Google Sheet and in your Notion.

## What the site stores about students

| Data | Stored? | Where / how |
|---|---|---|
| Name, email, phone, address | **No, never asked** | No account, no Google login |
| Journal (buys, sells, notes, chart links) | Yes | Google Sheet, **encrypted** (unreadable without the encryption key) |
| Who owns which journal | Anonymous | Only a fingerprint of the student's backup code, never the code itself |
| Class code | No | The browser keeps a fingerprint of it, not the code itself |
| Backup code | In the student's browser only | Cookie limited to the site, sent over HTTPS only |

Students are told on the journal page never to write their name, address or bank/broker
account numbers in their notes.

## Protections built into the site

- **Encryption:** each journal is encrypted (AES, via the `cryptography` library) before it
  reaches Google. Even you only see scrambled text in the Sheet.
- **Code guessing is blocked:** after 8 wrong codes (class code or backup code), a visitor
  waits 15 minutes. If someone tries many codes from many places (200 wrong codes in
  10 minutes), the code boxes pause for everyone until the attack stops. Backup codes have
  850 billion possibilities, so guessing one is unrealistic.
- **No hidden links or formatting:** anything a visitor types is shown as plain text.
  Chart links must be full `https://` addresses.
- **Size limits:** 1,500 characters per note and 2,000 operations per journal, so nobody can
  flood your Sheet.
- **Excel export:** text that looks like a formula is neutralised, so an exported file
  cannot run anything when opened.
- **No technical error details** are shown to visitors.
- **Read-only access to Notion:** the site can read your analyses, never change them.
- **Library versions are bounded** (e.g. Streamlit 1.x only), so an incompatible major update
  cannot break or weaken the site by surprise.

## Your checklist (the most important part)

Most real attacks go through the **owner's accounts**, not the code. Please:

1. **Turn on two-step verification** (a code on your phone) on: Google (Gmail, Drive,
   Google Cloud), GitHub, Streamlit (it uses your Google or GitHub login), and Notion.
2. **Keep the Google Sheet private.** Share it only with the robot account
   (`ora-score-journal@…iam.gserviceaccount.com`). Never share it with students or by link.
3. **Keep `secrets-ora-score.toml` private** and back up the `encryption_key` in a password
   manager. Never post it in a chat, an email to students, or on GitHub.
4. **Change the class code** (Streamlit → Settings → Secrets → `class_code`) each new
   cohort, or if it leaks outside your group.
5. **Delete unused keys:** in Google Cloud → Google Auth Platform → Clients, delete
   "ORA SCORE site" (the Google login is no longer used).
6. **If a key ever leaks** (screenshot, wrong chat…):
   - Notion: Settings → Connections → your connection → "Refresh / regenerate secret",
     then update `[notion] token` in the Streamlit Secrets.
   - Robot account: Google Cloud → Service accounts → Keys → delete the old key, create a
     new JSON key, update `service_account_json` in the Secrets.
   - **Do not change `encryption_key`** (journals would become unreadable): ask for help.
7. **Deleting a student's data:** a student can ask, with their backup code. Their journal is
   one line in the `Journaux` tab; the line can be found from the code (ask Claude) and deleted.
