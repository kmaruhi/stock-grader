# Setting up the student area ("Mon journal" and "Analyses")

This guide is for the site owner. Students get in with **one class code**, and open their own
journal with a **personal code** that the site gives them. There is no Google login.
Until the setup is done, both tabs simply say the student area is being set up.

Everything is free. Never put any of these keys in the GitHub repository: it is public.

---

## 1. A Google Cloud project and its "robot" account (done once)

The robot lets the site read and write one Google Sheet.

1. <https://console.cloud.google.com/projectcreate>: create a project named `ORA SCORE`
   (ignore any "free trial" offer: no card is needed).
2. Enable the **Google Sheets API**:
   <https://console.cloud.google.com/apis/library/sheets.googleapis.com> → **Enable**.
3. <https://console.cloud.google.com/iam-admin/serviceaccounts/create>: create a service account
   named `ora-score-journal` (skip the optional steps). Copy its email address.
4. Open it → **Keys** → **Add key** → **Create new key** → **JSON**. A `.json` file downloads:
   it's a password, keep it private.

## 2. The Google Sheet (done once)

1. <https://sheets.new>: name it `ORA SCORE – journaux`. Leave it empty.
2. **Share** it with the robot's email as **Editor** (untick "Notify people").
3. Copy the Sheet's ID from the address bar (between `/d/` and `/edit`).

The site creates the tabs it needs by itself:
- **`Acces`**: cell **A2** holds the **class code**. The site writes a random one
  (e.g. `CLASSE-7K3P-Q9XD`) the first time a student opens the area. You can replace it with
  any code you like (e.g. `LVLUP2026`); the change is taken into account within a minute.
- **`Journaux`**: one line of encrypted text per student journal. Don't edit it by hand.

## 3. The Streamlit Secrets

In <https://share.streamlit.io> → **⋮** next to the app → **Settings** → **Secrets**, paste:

```toml
[journal]
sheet_id = "the Sheet ID"
encryption_key = "the long random key from the file Claude prepared"
service_account_json = '''
the whole content of the robot's .json file
'''
class_code = "your class code"   # optional, e.g. "012345"
```

If `class_code` is set here, it is the class code (the `Acces` tab of the Sheet is then ignored).
Keep the quotes, so a code starting with 0 keeps its 0. To change the code later, edit this
line and Save. Never write the real code in this repository: it is public.

⚠️ **Keep a copy of `encryption_key` somewhere safe.** If it is lost or changed, every journal
becomes unreadable. Never change it once students have journals.

## 4. Giving access to your students

1. Open the site → **Mon journal** (or **Analyses**). The site creates the `Acces` tab.
2. Read the class code in your Sheet (tab `Acces`, cell A2) and post it in your Telegram group.
3. Each student enters the class code, then on first use clicks **"Je n'ai pas encore de code"**:
   the site shows them a **personal code** (e.g. `ORA-7K3P-Q9XD`) that opens *their* journal.
   They must note it: without it, their journal cannot be found again.

To lock out former students, change the class code in cell A2 and share the new one.
Their journals stay intact; their personal codes still work once they have the new class code.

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
