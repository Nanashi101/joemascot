"""Who Joe lives with. It is read from ~/.config/joemascot/me.json, so that it isn't in the code:

  {"name": "Sam", "city": "Rabat", "latitude": 34.02, "longitude": -6.84, "country": "MA"}

python3 welcome.py writes it for you.
"""
import json
import os

FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "joemascot", "me.json")
ME = {"name": "friend", "city": "Rabat", "latitude": 34.02, "longitude": -6.84, "country": ""}
try:
    with open(FILE, encoding="utf-8") as f:
        ME.update({key: type(ME[key])(value) for key, value in json.load(f).items() if key in ME})
except (OSError, ValueError, TypeError, AttributeError):
    pass  # not written yet, or a typing mistake: Joe still works
