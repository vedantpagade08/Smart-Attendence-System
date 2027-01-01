# 🎓 FaceAttend – Smart Face Recognition Attendance System

<p align="center">
  <strong>Automated, Offline-First Face Recognition Attendance for Educational Institutions</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-blue?logo=python" />
  <img src="https://img.shields.io/badge/OpenCV-Face%20Recognition-green?logo=opencv" />
  <img src="https://img.shields.io/badge/Database-Microsoft%20SQL%20Server-red" />
  <img src="https://img.shields.io/badge/Platform-Windows-blue?logo=windows" />
  <img src="https://img.shields.io/badge/License-MIT-brightgreen" />
</p>

---

## 📌 Project Overview

**FaceAttend** is an automated classroom attendance management system that uses computer vision and face recognition to identify students and record their lecture attendance.

The system aims to reduce manual attendance work, improve record management and provide an efficient way to monitor student attendance.

Designed with an offline-first approach, FaceAttend uses local processing and a database to manage attendance information.

## 🎯 Problem Statement

Traditional classroom attendance systems often depend on manual roll calls or time-consuming attendance procedures.

These methods can result in:
- Wasted classroom teaching time.
- Manual recording errors.
- Proxy attendance.
- Difficulty maintaining attendance records.
- Time-consuming attendance report preparation.

## 💡 Proposed Solution

FaceAttend introduces an automated attendance solution using camera-based face detection and recognition.

The system identifies registered students, records attendance events and provides administrators and teachers with attendance reports through a desktop application.

## ✨ Key Features

### 👤 Face Recognition
- Camera-based face detection.
- Face recognition using OpenCV models.
- Guided multi-pose student enrolment.
- Duplicate-face checking.

### 📷 Camera Management
- Camera-based student identification.
- Entry, exit and re-entry event tracking.
- Camera configuration options.

### 📊 Attendance Management
- Automatic attendance event recording.
- Lecture-wise attendance tracking.
- Subject-wise attendance summaries.
- Attendance percentage calculation.
- Low-attendance student identification.

### 👨‍💼 Administration
- Admin and teacher accounts.
- Student management.
- User authentication.
- Attendance review functionality.
- Audit logging.

### 📁 Reports and Backup
- CSV attendance export.
- Attendance reports.
- Database backup functionality.
- Low-attendance email notifications.

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| OpenCV | Face detection and recognition |
| YuNet | Face detection |
| SFace | Face recognition |
| Microsoft SQL Server | Database management |
| PyODBC | Database connectivity |
| Tkinter | Desktop graphical interface |
| NumPy | Numerical processing |
| Pillow | Image processing |

## ⚙️ System Requirements

- Windows operating system.
- Python 3.10 or later.
- Microsoft SQL Server Express.
- Microsoft ODBC Driver 18 for SQL Server.
- Compatible webcam.
- Internet connection for initial dependency and face-model downloads.

## 🚀 Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/vedantpagade08/Smart-Attendence-System.git
```

### 2. Open the project directory

```bash
cd Smart-Attendence-System
```

### 3. Create a virtual environment

```bash
python -m venv venv
```

### 4. Activate the environment

```bash
venv\Scripts\activate
```

### 5. Install dependencies

```bash
pip install -r requirements.txt
```

### 6. Download face recognition models

```bash
python -m scripts.download_models
```

### 7. Configure SQL Server

Create the database:

```sql
CREATE DATABASE FaceCollectionTestDB;
```

Configure the database connection using the application's configuration settings.

### 8. Run FaceAttend

```bash
python main.py
```

## 🏗️ Project Architecture

```text
FaceAttend/
│
├── assets/
│   └── faceattend.ico
│
├── faceattend/
│   ├── core/
│   │   ├── accounts.py
│   │   ├── attendance_engine.py
│   │   ├── camera_manager.py
│   │   ├── database.py
│   │   ├── face_processor.py
│   │   ├── reports.py
│   │   ├── security.py
│   │   └── backup.py
│   │
│   └── ui/
│       ├── admin_app.py
│       ├── login_window.py
│       ├── lecture_page.py
│       ├── users_page.py
│       ├── reports_page.py
│       └── wall_monitor.py
│
├── installer/
├── scripts/
├── tests/
├── main.py
├── run.pyw
├── requirements.txt
├── README.md
└── LICENSE
```

## 🔄 Working Process

1. Administrator creates an account.
2. Student information is registered.
3. Student face enrolment is completed.
4. Camera captures faces during lecture attendance.
5. Face recognition identifies registered students.
6. Attendance events are processed and stored.
7. Teachers and administrators access attendance reports.

## 🔐 Security and Privacy

- Student enrolment includes a consent process.
- Passwords are hashed.
- Face embeddings are stored in the database.
- Database access should be restricted.
- Biometric information must be handled responsibly.
- A manual attendance alternative should be available.

**Current limitation:** The application does not yet implement liveness detection, so it should not be treated as a fully spoof-proof attendance system.

## 🧪 Running Tests

Run the existing unit tests using:

```bash
python -m unittest discover -s tests -t . -v
```

## 🚧 Future Improvements

- Face anti-spoofing and liveness detection.
- Improved multi-camera support.
- Advanced attendance analytics.
- More flexible database configuration.
- Enhanced attendance dashboard.
- Additional reporting functionality.

## 👨‍💻 Developer

**Developed by:** Vedant Pagade

**Project:** FaceAttend – Smart Face Recognition Attendance System

**GitHub:** [@vedantpagade08](https://github.com/vedantpagade08)

**Repository:** [Smart-Attendence-System](https://github.com/vedantpagade08/Smart-Attendence-System)

## 📄 License

This project is licensed under the MIT License. See the `LICENSE` file for details.

---

<p align="center">
  <strong>FaceAttend – Making Classroom Attendance Smarter with Computer Vision.</strong>
</p>
