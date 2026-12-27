# Krux Lite: lite_new_words with 24 words
import os

with open(os.getenv("KRUX_SCRIPT").replace("_24.py", ".py")) as f:
    exec(f.read())
PLAYED = 24
