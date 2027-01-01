"""SQL Server backup. Seven files, one per weekday, so old ones are overwritten after a week."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pyodbc

from faceattend.core import config


def backup_path(folder, database, day):
    sep = "\\" if "\\" in folder else "/"
    return f"{folder.rstrip(sep)}{sep}{database}_{day.strftime('%a')}.bak"


def run_backup(force=False):
    """
    Back up once per day. Uses its own connection so it can run in a thread.
    Returns (path, "") on success, (None, "") if today's backup exists, or (None, error).
    """
    conn = None
    try:
        conn = pyodbc.connect(config.get_connection_string(), timeout=5, autocommit=True)
        cur = conn.cursor()
        today = datetime.now(ZoneInfo(config.TIMEZONE)).date()
        if not force:
            cur.execute("SELECT 1 FROM dbo.BackupLog WHERE BackupDate = ?", (today,))
            if cur.fetchone():
                return None, ""
        folder = config.BACKUP_DIR
        if not folder:
            cur.execute("SELECT CAST(SERVERPROPERTY('InstanceDefaultBackupPath') AS NVARCHAR(400))")
            folder = cur.fetchone()[0]
        if not folder:
            return None, "Set the BACKUP_DIR environment variable."
        path = backup_path(folder, config.SQL_DATABASE, today)
        database = config.SQL_DATABASE.replace("]", "]]")
        for sql in (f"BACKUP DATABASE [{database}] TO DISK = ? WITH INIT, CHECKSUM",
                    "RESTORE VERIFYONLY FROM DISK = ? WITH CHECKSUM"):
            cur.execute(sql, (path,))
            while cur.nextset():  # BACKUP is not finished until every message is read
                pass
        cur.execute("INSERT INTO dbo.BackupLog (BackupDate, FilePath) VALUES (?, ?)", (today, path))
        return path, ""
    except Exception as e:
        return None, str(e)[:300]
    finally:
        if conn:
            conn.close()
