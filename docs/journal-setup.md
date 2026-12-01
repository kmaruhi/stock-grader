# Setting up "Mon journal" (student area)

This guide is for the site owner. It takes about 30 minutes, once. Until it's done, the
"Mon journal" tab simply tells students the area is being set up. The rest of the site
works normally.

You will create three things in Google, then paste them into Streamlit's private
"Secrets" settings:

1. **A Google login** (so students sign in with their Google account)
2. **A "robot" account** (so the site can read and write one Google Sheet)
3. **The Google Sheet** that stores the journals (encrypted) and the list of allowed students

Everything is free. Never put any of these keys in the GitHub repository: it is public.

---

## Step 1: Create a Google Cloud project (2 min)

1. Go to <https://console.cloud.google.com> and sign in with **your** Google account.
2. At the top, click the project selector → **New project**.
3. Name it `ORA SCORE` and click **Create**. Make sure it is selected at the top.

## Step 2: Turn on the Google Sheets API (1 min)

1. Left menu → **APIs & Services** → **Library**.
2. Search **Google Sheets API** → open it → **Enable**.

## Step 3: Set up the Google login screen (5 min)

1. Left menu → **APIs & Services** → **OAuth consent screen** (it may be called
   **Google Auth Platform** → **Branding**).
2. Choose **External** for the audience.
3. App name: `ORA SCORE`. User support email: your email. Developer contact: your email.
4. Scopes: **don't add any**. The defaults (email, profile, openid) are enough.
5. Under **Audience**, click **Publish app** → status becomes **In production**.
   This matters: in "Testing" mode, Google allows only 100 users. With only the default
   scopes, publishing needs no review from Google.

## Step 4: Create the login keys (3 min)

1. Left menu → **APIs & Services** → **Credentials** → **Create credentials** →
   **OAuth client ID**.
2. Application type: **Web application**. Name: `ORA SCORE site`.
3. Under **Authorized redirect URIs**, add exactly:
   - `https://grading-actions.streamlit.app/oauth2callback`
4. Click **Create**. Google shows a **Client ID** and a **Client secret**. Keep this
   window open; you'll paste both in Step 8.

## Step 5: Create the robot account (5 min)

1. **Credentials** → **Create credentials** → **Service account**.
2. Name: `ora-score-journal` → **Create and continue** → skip the optional steps → **Done**.
3. Click the new service account → **Keys** tab → **Add key** → **Create new key** →
   **JSON** → **Create**. A `.json` file downloads. It's a password: keep it private.
4. Copy the service account's email (it looks like
   `ora-score-journal@ora-score-123456.iam.gserviceaccount.com`).

## Step 6: Create the Google Sheet (5 min)

1. Go to <https://sheets.google.com> → blank spreadsheet. Name it `ORA SCORE – journaux`.
2. Rename the first tab (bottom left) to exactly **`Eleves_autorises`**.
   - Cell **A1**: `email`
   - From **A2** down: one student email per line, e.g. `prenom.nom@gmail.com`.
   - To allow a whole school domain, write it with an @ first, e.g. `@monlycee.fr`.
3. Add a second tab named exactly **`Journaux`**. Leave it empty: the site fills it.
   Each student gets one line of unreadable (encrypted) text. Don't edit it by hand.
4. Click **Share** → paste the robot's email from Step 5 → role **Editor** → untick
   "Notify people" → **Share**.
5. Copy the Sheet's ID from its address bar: it's the long part between `/d/` and `/edit`.
   In `https://docs.google.com/spreadsheets/d/1AbC…xyz/edit`, the ID is `1AbC…xyz`.

## Step 7: Fill in the secrets file (5 min)

Open the file `secrets-ora-score.toml` that Claude sent you. It already contains two
random keys (`cookie_secret` and `encryption_key`). Replace the four placeholders:

| Placeholder | Where it comes from |
|---|---|
| `COLLER_ICI_LE_CLIENT_ID` | Step 4, Client ID |
| `COLLER_ICI_LE_CLIENT_SECRET` | Step 4, Client secret |
| `COLLER_ICI_L_ID_DE_LA_FEUILLE` | Step 6, Sheet ID |
| `COLLER_ICI_LE_CONTENU_DU_FICHIER_JSON` | Open the `.json` file from Step 5 in a text editor (Notepad / TextEdit), copy **everything**, and paste it between the triple quotes |

⚠️ **Save a copy of `encryption_key` somewhere safe** (e.g. a password manager). If it's
lost or changed, every journal becomes unreadable, including for the students.

## Step 8: Paste the secrets into Streamlit (2 min)

1. Go to <https://share.streamlit.io> → next to your app, **⋮** → **Settings** → **Secrets**.
2. Paste the **whole content** of the completed file → **Save**.
3. The app restarts by itself (about 1 minute).

## Step 9: Test (5 min)

1. Add **your own** email to the `Eleves_autorises` tab.
2. Open the site → **Mon journal** → **Se connecter avec Google**.
3. Add a test purchase. Check that a line of scrambled text appears in the `Journaux` tab.
4. Try with an email that is **not** on the list: you should see "Accès réservé aux élèves inscrits".
5. Delete your test line in the history if you like, then add your students' emails.

## Day to day

- **Add or remove a student:** edit the `Eleves_autorises` tab. It's taken into account
  within a minute, with no restart.
- **Privacy:** journals are encrypted, and the owner of each line is anonymised. You see
  only scrambled text in the Sheet. Technically, someone holding the `encryption_key` could
  decode them, so keep the key private.
- **Backup:** the Sheet is your backup. Students can also download their own journal as Excel.

---

# "Analyses" tab: connect your Notion database (5 min)

The "Analyses" tab shows your Notion database **Analyses** to logged-in students
(same student list as "Mon journal"). The website needs its own read-only key to Notion.

1. Go to <https://www.notion.so/profile/integrations> → **New integration**.
2. Name: `ORA SCORE site`. Workspace: the one containing "Les Analyses de Lani".
   Type: **Internal**. Click **Save**.
3. On the integration page, open **Capabilities** and keep only **Read content**
   (untick "Update content" and "Insert content"). Save.
4. Copy the **Internal Integration Secret** (it starts with `ntn_`). It's a password:
   don't send it in a chat.
5. Open your page **"Les Analyses de Lani - LVLUP INVEST"** in Notion → **⋯** (top right) →
   **Connections** → **Connect to** → choose **ORA SCORE site** → **Confirm**.
   This gives the site access to that page and its database only.
6. In Streamlit → **⋮** → **Settings** → **Secrets**, add at the end:

```toml
[notion]
token = "ntn_…your secret…"
database = "https://app.notion.com/p/cd3794526a324795b7f8936e4b520d6f"
```

7. **Save**. Within a minute, the "Analyses" tab shows your analyses. Changes you make in
   Notion appear on the site within 15 minutes.

What the site reads from each analysis: Ticker, Entreprise, Statut, Secteur, Horizon,
Note (A–F), Date de publication, Entrée min / max, TP1–TP3, Stop / Invalidation,
Graphique (TradingView links) and the text written **inside** the analysis page
(shown as "Le raisonnement de Lani").
