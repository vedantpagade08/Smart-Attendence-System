"""Starts FaceAttend without a console window and shows any startup error."""
import os
import runpy
import sys
import traceback
from pathlib import Path

# pythonw has no console, so give print() somewhere to go
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

try:
    runpy.run_path(str(Path(__file__).with_name("main.py")), run_name="__main__")
except Exception:
    from tkinter import messagebox
    messagebox.showerror("FaceAttend could not start", traceback.format_exc()[-1500:])
