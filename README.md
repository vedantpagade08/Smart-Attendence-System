<div align="center">

# 🎓 FaceAttend

**Offline face recognition attendance for schools and colleges.**
Walk through the door and you're marked. No roll call, no cloud.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-YuNet%20%2B%20SFace-5C3EE8?logo=opencv&logoColor=white)
![SQL Server](https://img.shields.io/badge/SQL%20Server-Express-CC2927)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6)
![License](https://img.shields.io/badge/License-MIT-green)

</div>

## ✨ Features

| For teachers and admins | Under the hood |
|---|---|
| 🚪 Entry, exit and re-entry from one door camera | On-device YuNet detection and SFace recognition |
| 📊 Attendance % with a below-75% defaulter list | Presence based on time actually spent in the lecture |
| 📁 CSV export that opens in Excel | Stores face embeddings, not photos |
| 🗓️ Lecture timetable with weekly repeats | Multi-pose guided enrolment and duplicate-face check |
| ✅ Review queue for uncertain events | Audit log for reviews and deletions |
| 🗑️ Delete a student and their data | Hashed admin password |
| 📚 Subject-wise attendance % | Consent recorded before enrolment |
| ✉️ Low-attendance emails | Daily database backup, 7 rolling copies |

## 👥 Accounts

| Role | Can do |
|---|---|
| Admin | Everything, including enrolment, door camera, deletion and the **Users** tab |
| Teacher | Lectures, today's attendance, summary and CSV export |

On first launch the app asks you to create the owner account. Add everyone else in the **Users** tab. Admins can change their own email and password there with **Change my login**; if the owner password is forgotten, delete `config_secrets.py` and open the app to create it again. Removed users cannot sign in again; an already open window stays signed in until closed. Roles are enforced by the app, so also restrict direct database access.

## 🧭 How it works

```mermaid
flowchart LR
    A[Camera] --> B[YuNet: find face] --> C[SFace: 128-D vector] --> D[Match]
    D --> E[Door-line crossing] --> F[(SQL Server)] --> G[Reports and CSV]
```

## 🖱️ Install on a school PC

Install Python 3.10+ (tick **Add python.exe to PATH**), SQL Server Express and ODBC Driver 18. Then double-click `installer/setup.bat` once. After that, open **FaceAttend** from the desktop icon.

## 🚀 Quick start (developers)

You need Windows, Python 3.10+, SQL Server Express, ODBC Driver 18 and a webcam.

1. Create an empty database in SQL Server: `CREATE DATABASE FaceCollectionTestDB;`
2. Run:

```bat
:: or use Code > Download ZIP on this page
git clone https://github.com/vedantpagade08/FaceAttend.git FaceAttend
cd FaceAttend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m scripts.download_models
python main.py
```

Tables are created automatically on first connection.

## ⚙️ Configuration

| Setting | Meaning |
|---|---|
| `REG_CAMERA_INDEX`, `ATT_CAMERA_INDEX` | Enrolment and door cameras (environment variables, default 0 and 1) |
| `SQL_SERVER`, `SQL_DATABASE` | Database location (environment variables) |
| `INSIDE_IS_RIGHT` | Flip the door direction (`faceattend/core/config.py`) |
| `MIN_PRESENCE_RATIO`, `REQUIRED_PERCENT` | Attendance rules (`faceattend/core/config.py`) |

## ✉️ Email alerts

Copy `email_secrets.example.py` to `email_secrets.py` and fill it in (Gmail needs an App Password). An admin then presses **Email low attendance** on the Summary tab. Sending needs internet. A student is emailed at most once every `ALERT_COOLDOWN_DAYS`.

## 💾 Backups

The app backs up the database once a day while it is open, keeping one file per weekday. By default it uses SQL Server's backup folder. Set `BACKUP_DIR` to another drive so a disk failure does not take the backups too; the SQL Server service account needs write access there. Backup files contain face data and are not encrypted. Copies made before a student was deleted still hold their data until overwritten.

## 🔐 Privacy and limitations

- Get consent before enrolment (the app asks for it). For minors, get it from a parent or guardian and follow your local data protection law.
- Face embeddings are sensitive biometric data and are **not encrypted by the app**. Restrict database access and use disk encryption.
- **No liveness detection yet:** a photo or video of a student may be accepted. Do not use it unsupervised or for high-stakes decisions.
- Accuracy depends on lighting and camera angle and has not been benchmarked. Offer a manual alternative.
- A lecture with no recognised student is treated as not held.

## 🗺️ Roadmap

- [ ] Anti-spoofing (liveness) check
- [ ] SQLite option for zero-setup installs
- [ ] One-click Windows installer
- [ ] Manual attendance correction
- [ ] Automatic scheduling of low-attendance alerts

## 📂 Project layout

| Folder | Contents |
|---|---|
| `faceattend/core` | Recognition, attendance, database, accounts, reports |
| `faceattend/ui` | Windows and pages |
| `scripts` | Model download and database creation |
| `installer` | Windows setup files |
| `tests` | Unit tests |

## 🧪 Tests

`python -m unittest discover -s tests -t . -v`

## 📄 License

MIT. The face models are downloaded from [OpenCV Zoo](https://github.com/opencv/opencv_zoo) under their own licenses.
