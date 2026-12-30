#!/usr/bin/env python3
"""The questions Joe asks the first time: your name, your city, and how rude he may be.

  python3 welcome.py                                       ask me
  python3 welcome.py --name Sam --city Rabat --manners polite
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

GIVEN = sys.argv[1:]  # GTK, which comes with the next lines, takes --name for itself

import me  # noqa: E402
import personality  # noqa: E402


def find(city):
    """Where a city is, from Open-Meteo, who also give the weather. None if they don't know it."""
    url = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode({"name": city, "count": 1})
    with urllib.request.urlopen(url, timeout=15) as reply:
        found = json.load(reply).get("results")
    return found and {"city": found[0]["name"], "latitude": found[0]["latitude"], "longitude": found[0]["longitude"],
                      "country": found[0].get("country_code", "")}


def ask(question, normal):
    try:
        return input(f"{question} [{normal}] ").strip() or normal
    except EOFError:
        return normal


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--name"), options.add_argument("--city"), options.add_argument("--manners", choices=("rude", "polite"))
    given = options.parse_args(GIVEN)
    about = dict(me.ME)
    about["name"] = (given.name or ask("What should Joe call you?", about["name"]))[:40]
    while True:
        city = given.city or ask("Which city do you live in? It's for the weather.", about["city"])
        try:
            place = find(city)
        except (OSError, ValueError):
            print("I can't look that up without internet, so the weather stays set to", about["city"])
            break
        if place:
            about.update(place)
            print(f"Found {place['city']}, {place['country']}.")
            break
        print("I don't know that city. Try the nearest big one.")
        if given.city:
            break
    manners = given.manners or ask("Joe is sarcastic, swears and insults you, like a bad friend. Type rude or polite.", "polite")
    personality.switch(manners.lower().startswith("r"))
    os.makedirs(os.path.dirname(me.FILE), exist_ok=True)
    with open(me.FILE, "w", encoding="utf-8") as f:
        json.dump(about, f, ensure_ascii=False, indent=1)
    print(f"Nice to meet you, {about['name']}. You can change this later: python3 welcome.py")


if __name__ == "__main__":
    main()
