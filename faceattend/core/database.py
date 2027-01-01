import struct
import pyodbc
import numpy as np
from typing import List, Optional
from datetime import datetime, date, timezone, timedelta
from faceattend.core import config


def _decode_datetimeoffset(raw):
    """pyodbc has no built-in support for SQL Server DATETIMEOFFSET (type -155)."""
    y, mo, d, h, mi, s, ns, tzh, tzm = struct.unpack("<6hI2h", raw)
    return datetime(y, mo, d, h, mi, s, ns // 1000, timezone(timedelta(hours=tzh, minutes=tzm)))


class DatabaseManager:
    def __init__(self):
        self.conn = None
        self.status = "DISCONNECTED"

    def connect(self) -> bool:
        try:
            self.conn = pyodbc.connect(config.get_connection_string(), timeout=5)
            self.conn.add_output_converter(-155, _decode_datetimeoffset)
            self.status = "CONNECTED"
            self._create_tables()
            return True
        except Exception as e:
            self.status = f"ERROR: {str(e)[:180]}"
            self.conn = None
            return False

    def disconnect(self):
        if self.conn:
            try:
                self.conn.close()
            except Exception:
                pass
            self.conn = None
        self.status = "DISCONNECTED"

    def _create_tables(self):
        if not self.conn:
            return
        cursor = self.conn.cursor()
        cursor.execute("""
            IF OBJECT_ID('dbo.Students', 'U') IS NULL
            CREATE TABLE dbo.Students (
                StudentID       NVARCHAR(50) PRIMARY KEY,
                FullName        NVARCHAR(150) NOT NULL,
                ClassName       NVARCHAR(50) NOT NULL,
                Gender          NVARCHAR(20) NOT NULL,
                Phone           NVARCHAR(30),
                Email           NVARCHAR(150),
                CreatedAt       DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
            )
        """)
        cursor.execute("""
            IF COL_LENGTH('dbo.Students', 'StreamName') IS NULL
                ALTER TABLE dbo.Students ADD StreamName NVARCHAR(50) NULL
        """)
        cursor.execute("""
            IF COL_LENGTH('dbo.Students', 'RollNumber') IS NULL
                ALTER TABLE dbo.Students ADD RollNumber NVARCHAR(50) NULL
        """)
        cursor.execute("""
            IF OBJECT_ID('dbo.StudentFaceEmbeddings', 'U') IS NULL
            CREATE TABLE dbo.StudentFaceEmbeddings (
                EmbeddingID         INT IDENTITY(1,1) PRIMARY KEY,
                StudentID           NVARCHAR(50) NOT NULL,
                SampleNumber        INT NOT NULL,
                FaceEmbedding       VARBINARY(MAX) NOT NULL,
                EmbeddingDimension  INT NOT NULL,
                ModelName           NVARCHAR(50) NOT NULL,
                CreatedAt           DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
                CONSTRAINT UQ_Student_Sample UNIQUE (StudentID, SampleNumber),
                CONSTRAINT FK_Student FOREIGN KEY (StudentID) REFERENCES dbo.Students(StudentID)
            )
        """)
        cursor.execute("""
            IF COL_LENGTH('dbo.StudentFaceEmbeddings', 'FaceAngle') IS NULL
                ALTER TABLE dbo.StudentFaceEmbeddings ADD FaceAngle NVARCHAR(30) NULL
        """)
        cursor.execute("""
            IF OBJECT_ID('dbo.AppUsers', 'U') IS NULL
            CREATE TABLE dbo.AppUsers (
                Email        NVARCHAR(150) PRIMARY KEY,
                PasswordHash NVARCHAR(200) NOT NULL,
                Role         NVARCHAR(20)  NOT NULL
            )
        """)
        self.conn.commit()
        self.create_attendance_tables()

    def create_attendance_tables(self):
        if not self.conn:
            return False
        cursor = self.conn.cursor()
        cursor.execute("""
            IF OBJECT_ID('dbo.AttendanceSessions', 'U') IS NULL
            CREATE TABLE dbo.AttendanceSessions (
                SessionID     INT IDENTITY(1,1) PRIMARY KEY,
                ClassName     NVARCHAR(50) NOT NULL,
                LectureTitle  NVARCHAR(150) NULL,
                SessionDate   DATE NOT NULL,
                StartTime     DATETIMEOFFSET NOT NULL,
                EndTime       DATETIMEOFFSET NULL
            )
        """)
        cursor.execute("""
            IF OBJECT_ID('dbo.AttendanceEvents', 'U') IS NULL
            CREATE TABLE dbo.AttendanceEvents (
                EventID                INT IDENTITY(1,1) PRIMARY KEY,
                StudentID              NVARCHAR(50) NOT NULL,
                EventType              NVARCHAR(20) NOT NULL,
                EventDateTime          DATETIMEOFFSET NOT NULL,
                CameraID               NVARCHAR(30) NOT NULL,
                RecognitionConfidence  FLOAT NOT NULL,
                VerificationStatus     NVARCHAR(20) NOT NULL,
                SessionID              INT NULL,
                CONSTRAINT FK_Event_Student FOREIGN KEY (StudentID) REFERENCES dbo.Students(StudentID)
            )
        """)
        cursor.execute("""
            IF OBJECT_ID('dbo.AuditLogs', 'U') IS NULL
            CREATE TABLE dbo.AuditLogs (
                LogID          INT IDENTITY(1,1) PRIMARY KEY,
                AdminID        NVARCHAR(150) NOT NULL,
                Action         NVARCHAR(50) NOT NULL,
                EventID        INT NULL,
                ActionDateTime DATETIMEOFFSET NOT NULL,
                Description    NVARCHAR(400) NULL
            )
        """)
        cursor.execute("""
            IF OBJECT_ID('dbo.FaceTestSamples', 'U') IS NULL
            CREATE TABLE dbo.FaceTestSamples (
                SampleID     INT IDENTITY(1,1) PRIMARY KEY,
                SubjectID    NVARCHAR(50) NOT NULL,
                SampleNumber INT NOT NULL,
                FaceEmbedding VARBINARY(MAX) NOT NULL
            )
        """)
        cursor.execute("""
            IF OBJECT_ID('dbo.Lectures', 'U') IS NULL
            CREATE TABLE dbo.Lectures (
                LectureID     INT IDENTITY(1,1) PRIMARY KEY,
                Title         NVARCHAR(150) NOT NULL,
                ClassName     NVARCHAR(50)  NOT NULL,
                Teacher       NVARCHAR(100) NULL,
                Room          NVARCHAR(50)  NULL,
                LectureDate   DATE          NOT NULL,
                StartTime     TIME(0)       NOT NULL,
                EndTime       TIME(0)       NOT NULL,
                Status        NVARCHAR(20)  NOT NULL DEFAULT 'SCHEDULED',
                Notes         NVARCHAR(400) NULL,
                CreatedBy     NVARCHAR(150) NULL,
                CreatedAt     DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
            )
        """)
        cursor.execute("""
            IF COL_LENGTH('dbo.AttendanceEvents', 'LectureID') IS NULL
                ALTER TABLE dbo.AttendanceEvents ADD LectureID INT NULL
        """)
        cursor.execute("""
            IF COL_LENGTH('dbo.Lectures', 'Subject') IS NULL
                ALTER TABLE dbo.Lectures ADD Subject NVARCHAR(100) NULL
        """)
        cursor.execute("""
            IF OBJECT_ID('dbo.Consents', 'U') IS NULL
            CREATE TABLE dbo.Consents (
                ConsentID    INT IDENTITY(1,1) PRIMARY KEY,
                StudentID    NVARCHAR(50)  NOT NULL,
                GivenBy      NVARCHAR(150) NOT NULL,
                Relationship NVARCHAR(20)  NOT NULL,
                ParentEmail  NVARCHAR(150) NULL,
                RecordedBy   NVARCHAR(150) NOT NULL,
                RecordedAt   DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
            )
        """)
        cursor.execute("""
            IF OBJECT_ID('dbo.AlertLog', 'U') IS NULL
            CREATE TABLE dbo.AlertLog (
                AlertID   INT IDENTITY(1,1) PRIMARY KEY,
                StudentID NVARCHAR(50) NOT NULL,
                SentAt    DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
            )
        """)
        cursor.execute("""
            IF OBJECT_ID('dbo.BackupLog', 'U') IS NULL
            CREATE TABLE dbo.BackupLog (
                BackupDate DATE NOT NULL,
                FilePath   NVARCHAR(500) NOT NULL
            )
        """)
        self.conn.commit()
        return True

    def student_exists(self, student_id: str) -> bool:
        if not self.conn:
            return False
        cursor = self.conn.cursor()
        cursor.execute("SELECT 1 FROM dbo.Students WHERE StudentID = ?", (student_id,))
        return cursor.fetchone() is not None

    def add_student(self, student_id: str, full_name: str, class_name: str,
                    gender: str, phone: str, email: str,
                    stream: str = "", roll_number: str = "", consent: Optional[dict] = None) -> bool:
        if not self.conn or not consent or not consent.get("given_by"):
            return False
        try:
            cursor = self.conn.cursor()
            cursor.execute("""
                INSERT INTO dbo.Students
                    (StudentID, FullName, ClassName, Gender, Phone, Email, StreamName, RollNumber)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (student_id, full_name, class_name, gender, phone or None, email or None,
                  stream or None, roll_number or None))
            cursor.execute("""
                INSERT INTO dbo.Consents (StudentID, GivenBy, Relationship, ParentEmail, RecordedBy)
                VALUES (?, ?, ?, ?, ?)
            """, (student_id, consent["given_by"], consent["relationship"],
                  consent.get("parent_email") or None, consent["recorded_by"]))
            self.conn.commit()
            return True
        except pyodbc.IntegrityError:
            self.conn.rollback()
            return False
        except Exception as e:
            self.conn.rollback()
            print(f"Add student error: {e}")
            return False

    def save_embeddings(self, student_id: str, vectors) -> int:
        if not self.conn:
            return 0
        success = 0
        cursor = self.conn.cursor()
        for i, item in enumerate(vectors, start=1):
            if isinstance(item, tuple):
                vec, angle = item
            else:
                vec, angle = item, "front"
            try:
                blob = np.asarray(vec, dtype=np.float32).tobytes()
                cursor.execute("""
                    INSERT INTO dbo.StudentFaceEmbeddings
                    (StudentID, SampleNumber, FaceEmbedding, EmbeddingDimension, ModelName, FaceAngle)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (student_id, i, pyodbc.Binary(blob), 128, "SFace", angle))
                success += 1
            except Exception as e:
                print(f"Embedding insert error: {e}")
        self.conn.commit()
        return success

    def get_all_students(self) -> List[tuple]:
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT StudentID, FullName, ClassName, Gender, Phone, Email, CreatedAt,
                   StreamName, RollNumber
            FROM dbo.Students
            ORDER BY CreatedAt DESC
        """)
        return cursor.fetchall()

    def get_next_student_id(self, class_name: str = "", stream: str = "") -> str:
        stream_codes = {
            "SCIENCE": "SCI",
            "COMMERCE": "COM",
            "ARTS": "ART",
            "COMPUTER SCIENCE": "CS",
            "COMPUTERSCIENCE": "CS",
            "OTHER": "OTH",
        }
        class_part = "".join(c for c in class_name.strip().upper() if c.isalnum())[:8] or "GEN"
        stream_key = " ".join(stream.strip().upper().split())
        stream_compact = "".join(c for c in stream_key if c.isalnum())
        stream_part = stream_codes.get(stream_key) or stream_codes.get(stream_compact) or (stream_compact[:3] or "GEN")
        prefix = f"{class_part}{stream_part}"
        if not self.conn:
            return f"{prefix}0001"
        cursor = self.conn.cursor()
        cursor.execute("SELECT StudentID FROM dbo.Students")
        max_num = 0
        for row in cursor.fetchall():
            sid = str(row[0]).strip().upper()
            if sid.startswith(prefix) and len(sid) > len(prefix) and sid[len(prefix):].isdigit():
                max_num = max(max_num, int(sid[len(prefix):]))
        return f"{prefix}{max_num + 1:04d}"

    def find_matching_student(self, vectors: List[np.ndarray], threshold: float = 0.60) -> Optional[str]:
        if not self.conn or not vectors:
            return None
        cursor = self.conn.cursor()
        cursor.execute("SELECT StudentID, FaceEmbedding FROM dbo.StudentFaceEmbeddings")
        rows = cursor.fetchall()
        best_student = None
        best_sim = -1.0
        for student_id, blob in rows:
            stored = np.frombuffer(blob, dtype=np.float32)
            if stored.shape[0] != 128:
                continue
            denom_s = np.linalg.norm(stored) + 1e-8
            for vec in vectors:
                sim = float(np.dot(vec, stored) / ((np.linalg.norm(vec) + 1e-8) * denom_s))
                if sim > best_sim:
                    best_sim = sim
                    best_student = student_id
        if best_sim >= threshold:
            return best_student
        return None

    def load_all_embeddings(self) -> dict:
        grouped = {}
        if not self.conn:
            return grouped
        cursor = self.conn.cursor()
        cursor.execute("SELECT StudentID, FaceEmbedding FROM dbo.StudentFaceEmbeddings")
        for student_id, blob in cursor.fetchall():
            vec = np.frombuffer(blob, dtype=np.float32)
            if vec.shape[0] == 128:
                grouped.setdefault(student_id, []).append(vec)
        return grouped

    def get_student_brief(self, student_id: str):
        if not self.conn:
            return None
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT StudentID, FullName, ClassName, RollNumber
            FROM dbo.Students WHERE StudentID = ?
        """, (student_id,))
        return cursor.fetchone()

    def save_attendance_event(self, student_id: str, event_type: str, when: datetime,
                              camera_id: str, confidence: float,
                              verification_status: str = "CONFIRMED",
                              session_id: Optional[int] = None,
                              lecture_id: Optional[int] = None) -> Optional[int]:
        if not self.conn:
            return None
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO dbo.AttendanceEvents
                (StudentID, EventType, EventDateTime, CameraID, RecognitionConfidence,
                 VerificationStatus, SessionID, LectureID)
            OUTPUT INSERTED.EventID
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (student_id, event_type, when, camera_id, float(confidence),
              verification_status, session_id, lecture_id))
        row = cursor.fetchone()
        self.conn.commit()
        return int(row[0]) if row else None

    def get_student_attendance_events(self, student_id: str, day: Optional[date] = None) -> List[tuple]:
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        if day is None:
            cursor.execute("""
                SELECT EventID, StudentID, EventType, EventDateTime, CameraID,
                       RecognitionConfidence, VerificationStatus
                FROM dbo.AttendanceEvents
                WHERE StudentID = ?
                ORDER BY EventDateTime
            """, (student_id,))
        else:
            cursor.execute("""
                SELECT EventID, StudentID, EventType, EventDateTime, CameraID,
                       RecognitionConfidence, VerificationStatus
                FROM dbo.AttendanceEvents
                WHERE StudentID = ? AND CAST(EventDateTime AS date) = ?
                ORDER BY EventDateTime
            """, (student_id, day))
        return cursor.fetchall()

    def get_attendance_by_date(self, day: date, class_name: str = "") -> List[tuple]:
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        if class_name:
            cursor.execute("""
                SELECT e.EventID, e.StudentID, s.FullName, s.ClassName, s.RollNumber,
                       e.EventType, e.EventDateTime, e.RecognitionConfidence, e.VerificationStatus
                FROM dbo.AttendanceEvents e
                JOIN dbo.Students s ON s.StudentID = e.StudentID
                WHERE CAST(e.EventDateTime AS date) = ? AND s.ClassName = ?
                ORDER BY e.EventDateTime
            """, (day, class_name))
        else:
            cursor.execute("""
                SELECT e.EventID, e.StudentID, s.FullName, s.ClassName, s.RollNumber,
                       e.EventType, e.EventDateTime, e.RecognitionConfidence, e.VerificationStatus
                FROM dbo.AttendanceEvents e
                JOIN dbo.Students s ON s.StudentID = e.StudentID
                WHERE CAST(e.EventDateTime AS date) = ?
                ORDER BY e.EventDateTime
            """, (day,))
        return cursor.fetchall()

    def get_daily_attendance(self, day: date, class_name: str = "") -> List[tuple]:
        return self.get_attendance_by_date(day, class_name)

    def get_pending_review_events(self) -> List[tuple]:
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT e.EventID, e.StudentID, s.FullName, e.EventType, e.EventDateTime,
                   e.RecognitionConfidence, e.VerificationStatus
            FROM dbo.AttendanceEvents e
            JOIN dbo.Students s ON s.StudentID = e.StudentID
            WHERE e.VerificationStatus = 'PENDING'
            ORDER BY e.EventDateTime DESC
        """)
        return cursor.fetchall()

    def update_event_verification(self, event_id: int, status: str, admin_id: str,
                                  note: str = "") -> bool:
        if not self.conn:
            return False
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo(config.TIMEZONE))
        cursor = self.conn.cursor()
        cursor.execute("""
            UPDATE dbo.AttendanceEvents SET VerificationStatus = ? WHERE EventID = ?
        """, (status, event_id))
        cursor.execute("""
            INSERT INTO dbo.AuditLogs (AdminID, Action, EventID, ActionDateTime, Description)
            VALUES (?, ?, ?, ?, ?)
        """, (admin_id, "VERIFY_EVENT", event_id, now, note or status))
        self.conn.commit()
        return True

    def get_confirmed_events(self) -> List[tuple]:
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        cursor.execute("""SELECT StudentID, EventType, EventDateTime FROM dbo.AttendanceEvents
                          WHERE VerificationStatus = 'CONFIRMED'""")
        return [tuple(r) for r in cursor.fetchall()]

    def delete_student(self, student_id: str, admin_id: str) -> bool:
        if not self.conn:
            return False
        try:
            cursor = self.conn.cursor()
            for table in ("StudentFaceEmbeddings", "AttendanceEvents", "Consents", "AlertLog", "Students"):
                cursor.execute(f"DELETE FROM dbo.{table} WHERE StudentID = ?", (student_id,))
            cursor.execute("""INSERT INTO dbo.AuditLogs (AdminID, Action, ActionDateTime, Description)
                              VALUES (?, 'DELETE_STUDENT', SYSDATETIMEOFFSET(), ?)""",
                           (admin_id, student_id))
            self.conn.commit()
            return True
        except Exception as e:
            self.conn.rollback()
            print(f"Delete student error: {e}")
            return False

    # ------------------------------------------------------------ subjects and alerts
    def get_subjects(self) -> List[str]:
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        cursor.execute("""SELECT DISTINCT Subject FROM dbo.Lectures
                          WHERE Subject IS NOT NULL AND Subject <> '' ORDER BY Subject""")
        return [str(r[0]) for r in cursor.fetchall()]

    def get_alert_contacts(self) -> dict:
        """{student_id: (student_email, parent_email)}"""
        if not self.conn:
            return {}
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT s.StudentID, s.Email,
                   (SELECT TOP 1 c.ParentEmail FROM dbo.Consents c
                    WHERE c.StudentID = s.StudentID ORDER BY c.ConsentID DESC)
            FROM dbo.Students s
        """)
        return {r[0]: (r[1], r[2]) for r in cursor.fetchall()}

    def get_recently_alerted(self, days: int) -> set:
        if not self.conn:
            return set()
        cursor = self.conn.cursor()
        cursor.execute("SELECT StudentID FROM dbo.AlertLog WHERE SentAt > DATEADD(day, ?, SYSUTCDATETIME())",
                       (-days,))
        return {r[0] for r in cursor.fetchall()}

    def log_alerts(self, student_ids, admin_id: str):
        if not self.conn or not student_ids:
            return
        cursor = self.conn.cursor()
        for sid in student_ids:
            cursor.execute("INSERT INTO dbo.AlertLog (StudentID) VALUES (?)", (sid,))
        cursor.execute("""INSERT INTO dbo.AuditLogs (AdminID, Action, ActionDateTime, Description)
                          VALUES (?, 'SEND_ALERTS', SYSDATETIMEOFFSET(), ?)""",
                       (admin_id, f"{len(student_ids)} student(s)"))
        self.conn.commit()

    # ------------------------------------------------------------ users
    def find_user(self, email: str):
        if not self.conn:
            return None
        cursor = self.conn.cursor()
        cursor.execute("SELECT PasswordHash, Role FROM dbo.AppUsers WHERE Email = ?", (email,))
        return cursor.fetchone()

    def list_users(self) -> List[tuple]:
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        cursor.execute("SELECT Email, Role FROM dbo.AppUsers ORDER BY Email")
        return [tuple(r) for r in cursor.fetchall()]

    def _change_user(self, admin_id: str, action: str, email: str, statements) -> bool:
        if not self.conn:
            return False
        try:
            cursor = self.conn.cursor()
            for sql, params in statements:
                cursor.execute(sql, params)
            cursor.execute("""INSERT INTO dbo.AuditLogs (AdminID, Action, ActionDateTime, Description)
                              VALUES (?, ?, SYSDATETIMEOFFSET(), ?)""", (admin_id, action, email))
            self.conn.commit()
            return True
        except Exception as e:
            self.conn.rollback()
            print(f"User change error: {e}")
            return False

    def save_user(self, email: str, password_hash: str, role: str, admin_id: str) -> bool:
        return self._change_user(admin_id, "SAVE_USER", email, [
            ("DELETE FROM dbo.AppUsers WHERE Email = ?", (email,)),
            ("INSERT INTO dbo.AppUsers (Email, PasswordHash, Role) VALUES (?, ?, ?)",
             (email, password_hash, role))])

    def rename_user(self, old_email: str, new_email: str, password_hash: str, role: str) -> bool:
        return self._change_user(old_email, "CHANGE_LOGIN", new_email, [
            ("DELETE FROM dbo.AppUsers WHERE Email = ?", (old_email,)),
            ("INSERT INTO dbo.AppUsers (Email, PasswordHash, Role) VALUES (?, ?, ?)",
             (new_email, password_hash, role))])

    def remove_user(self, email: str, admin_id: str) -> bool:
        return self._change_user(admin_id, "REMOVE_USER", email, [
            ("DELETE FROM dbo.AppUsers WHERE Email = ?", (email,))])

    # ------------------------------------------------------------ lectures
    def get_classes(self) -> List[str]:
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT ClassName FROM dbo.Students
            UNION
            SELECT ClassName FROM dbo.Lectures
            ORDER BY ClassName
        """)
        return [str(r[0]) for r in cursor.fetchall() if r[0]]

    def find_lecture_conflicts(self, class_name: str, room: str, day, start, end) -> List[tuple]:
        """Scheduled lectures that overlap [start, end) on `day` for the same class or room."""
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT LectureID, Title, ClassName, Room, StartTime, EndTime
            FROM dbo.Lectures
            WHERE LectureDate = ? AND Status = 'SCHEDULED'
              AND StartTime < ? AND EndTime > ?
              AND (ClassName = ? OR (? <> '' AND Room = ?))
        """, (day, end, start, class_name, room or "", room or ""))
        return cursor.fetchall()

    def add_lectures(self, rows: List[dict], created_by: str = "") -> int:
        """Insert several lectures atomically. Returns how many were saved (0 on failure)."""
        if not self.conn or not rows:
            return 0
        try:
            cursor = self.conn.cursor()
            for r in rows:
                cursor.execute("""
                    INSERT INTO dbo.Lectures
                        (Title, ClassName, Teacher, Room, LectureDate, StartTime, EndTime, Notes, CreatedBy, Subject)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (r["title"], r["class_name"], r.get("teacher") or None, r.get("room") or None,
                      r["day"], r["start"], r["end"], r.get("notes") or None, created_by or None,
                      r.get("subject") or None))
            self.conn.commit()
            return len(rows)
        except Exception as e:
            print(f"Add lectures error: {e}")
            try:
                self.conn.rollback()
            except Exception:
                pass
            return 0

    def get_lectures(self, start_day: Optional[date] = None, end_day: Optional[date] = None) -> List[tuple]:
        if not self.conn:
            return []
        where, params = [], []
        if start_day is not None:
            where.append("LectureDate >= ?")
            params.append(start_day)
        if end_day is not None:
            where.append("LectureDate <= ?")
            params.append(end_day)
        sql = """
            SELECT LectureID, Title, ClassName, Teacher, Room, LectureDate, StartTime, EndTime,
                   Status, Notes, COALESCE(NULLIF(Subject, ''), Title) AS Subject
            FROM dbo.Lectures
        """
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY LectureDate, StartTime"
        cursor = self.conn.cursor()
        cursor.execute(sql, params)
        return cursor.fetchall()

    def set_lecture_status(self, lecture_id: int, status: str) -> bool:
        if not self.conn:
            return False
        cursor = self.conn.cursor()
        cursor.execute("UPDATE dbo.Lectures SET Status = ? WHERE LectureID = ?", (status, lecture_id))
        self.conn.commit()
        return cursor.rowcount > 0

    def delete_lecture(self, lecture_id: int) -> bool:
        if not self.conn:
            return False
        cursor = self.conn.cursor()
        cursor.execute("UPDATE dbo.AttendanceEvents SET LectureID = NULL WHERE LectureID = ?", (lecture_id,))
        cursor.execute("DELETE FROM dbo.Lectures WHERE LectureID = ?", (lecture_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def get_lecture_at(self, class_name: str, when: datetime) -> Optional[tuple]:
        """The scheduled lecture for `class_name` running at local time `when`, if any."""
        if not self.conn:
            return None
        t = when.time().replace(microsecond=0)
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT TOP 1 LectureID, Title
            FROM dbo.Lectures
            WHERE ClassName = ? AND LectureDate = ? AND Status = 'SCHEDULED'
              AND StartTime <= ? AND EndTime >= ?
            ORDER BY StartTime
        """, (class_name, when.date(), t, t))
        return cursor.fetchone()

    def get_student_attendance_summary(self, student_id: str, day: date, now: Optional[datetime] = None) -> dict:
        events = self.get_student_attendance_events(student_id, day)
        return summarize_events(events, now)

    def create_table_if_needed(self):
        return self._create_tables()

    def insert_sample(self, subject_id: str, sample_number: int, vec: np.ndarray) -> bool:
        if not self.conn:
            return False
        try:
            blob = np.asarray(vec, dtype=np.float32).tobytes()
            cursor = self.conn.cursor()
            cursor.execute("""
                INSERT INTO dbo.FaceTestSamples (SubjectID, SampleNumber, FaceEmbedding)
                VALUES (?, ?, ?)
            """, (subject_id, sample_number, pyodbc.Binary(blob)))
            self.conn.commit()
            return True
        except Exception as e:
            print(f"Test insert error: {e}")
            return False

    def retrieve_samples(self, subject_id: str):
        if not self.conn:
            return []
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT SampleNumber, FaceEmbedding FROM dbo.FaceTestSamples
            WHERE SubjectID = ? ORDER BY SampleNumber
        """, (subject_id,))
        out = []
        for num, blob in cursor.fetchall():
            out.append((num, np.frombuffer(blob, dtype=np.float32)))
        return out

    def verify_vectors(self, originals, retrieved) -> bool:
        if len(originals) != len(retrieved):
            return False
        for a, b in zip(originals, retrieved):
            if np.asarray(a).shape != np.asarray(b).shape:
                return False
            if not np.allclose(a, b, rtol=1e-5, atol=1e-5):
                return False
        return True

    def delete_subject(self, subject_id: str) -> int:
        if not self.conn:
            return 0
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM dbo.FaceTestSamples WHERE SubjectID = ?", (subject_id,))
        n = cursor.rowcount
        self.conn.commit()
        return n


def summarize_events(events, now: Optional[datetime] = None) -> dict:
    seconds = 0.0
    open_at = None
    status = "OUTSIDE"
    inconsistent = False
    for row in events:
        etype = str(row[2]).upper()
        when = row[3]
        if getattr(when, "tzinfo", None) is None and now is not None and now.tzinfo is not None:
            when = when.replace(tzinfo=now.tzinfo)
        if etype in ("ENTRY", "RE-ENTRY"):
            if open_at is not None:
                inconsistent = True
            open_at = when
            status = "INSIDE"
        elif etype == "EXIT":
            if open_at is None:
                inconsistent = True
            else:
                seconds += max(0.0, (when - open_at).total_seconds())
                open_at = None
            status = "OUTSIDE"
    if open_at is not None and now is not None:
        seconds += max(0.0, (now - open_at).total_seconds())
        status = "INSIDE"
    return {
        "seconds_inside": int(seconds),
        "status": status,
        "inconsistent": inconsistent,
        "event_count": len(events),
    }