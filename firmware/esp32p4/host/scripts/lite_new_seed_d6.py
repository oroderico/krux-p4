# Krux Lite: lite_new_seed with a D6
import os

with open(os.getenv("KRUX_SCRIPT").replace("_d6.py", ".py")) as f:
    exec(f.read())
PLAYED = (1,)
