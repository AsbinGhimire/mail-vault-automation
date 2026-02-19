# 📬 Gmail Archiver

A Python script that automatically downloads and organises **all** emails and attachments from a Gmail account into a structured local archive — sorted by sender and file type.

---

## ✨ Features

- ✅ Fetches **all emails** (no limit) using Gmail API pagination
- 📎 Downloads **every attachment type** — PDFs, images, spreadsheets, ZIPs, and more
- 📝 Saves **email body** as `.txt` or `.html` per sender
- 🔄 **Auto-refreshes** expired OAuth tokens
- 🗂️ Organises files into **categorised subfolders** per sender
- 🛡️ Handles duplicate filenames safely (no overwrites)

---

## 📁 Archive Structure

```
Archive/
└── SenderName_email@example.com/
    ├── CV/              ← .pdf, .doc, .docx
    ├── Images/          ← .jpg, .png, .gif, .heic, .webp …
    ├── Spreadsheets/    ← .xls, .xlsx, .csv, .ods
    ├── Presentations/   ← .ppt, .pptx, .odp
    ├── Archives/        ← .zip, .rar, .7z, .tar, .gz
    ├── TextFiles/       ← .txt, .rtf, .odt
    ├── Others/          ← any other file type
    └── Emails/          ← email body as .txt or .html
```

---

## 🛠️ Setup

### 1. Prerequisites

- Python 3.8+
- A Google Cloud project with the **Gmail API** enabled

### 2. Install dependencies

Instead of installing packages individually, you can use the `requirements.txt` file:

```bash
pip install -r requirements.txt
```

### 3. Configure credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Enable the **Gmail API**
3. Create **OAuth 2.0 credentials** (Desktop app)
4. Download the credentials file and save it as `credentials.json` in this folder
5. **Security Note:** Do not commit `credentials.json` to Git. It is already added to `.gitignore`.

### 4. Run the script

```bash
python script.py
```

On first run, a browser window will open for Google OAuth login. After authorising, a `token.pkl` file is saved locally to maintain your session.

---

## 📂 Project Files

| File | Description |
|---|---|
| `script.py` | Main archiver script |
| `credentials.json` | Google OAuth client credentials *(keep private)* |
| `token.pkl` | Saved auth token *(auto-generated on first run)* |
| `Archive/` | Output folder with all downloaded data |

---

## ⚠️ Important Notes

- **Never share** `credentials.json` or `token.pkl` — they grant access to your Gmail account.
- Add both to `.gitignore` if using version control.
- The script uses **read-only** Gmail access (`gmail.readonly` scope) — it cannot modify or delete any emails.
- Processing 1000+ emails may take several minutes depending on your internet speed.

---

## 📜 License

This project is licensed under the MIT License.
