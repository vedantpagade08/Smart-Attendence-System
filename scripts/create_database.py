"""Creates the FaceAttend database if it does not exist yet."""
import pyodbc

from faceattend.core import config

name = config.SQL_DATABASE
connection = config.get_connection_string().replace(f"DATABASE={name};", "DATABASE=master;")
conn = pyodbc.connect(connection, autocommit=True, timeout=10)
quoted = "[" + name.replace("]", "]]") + "]"
if conn.execute("SELECT DB_ID(?)", name).fetchone()[0] is None:
    conn.execute(f"CREATE DATABASE {quoted}")
conn.close()
print("Database ready.")
