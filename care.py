"""Looking after Joe: fish for finished pomodoros, petting, sulking, and his weekly report about you."""
import datetime
import json
import os
import random

from cat import NAME

SULKS_AFTER = 3 * 24 * 3600  # seconds without you
MOST = 9  # he can't store more fish than this
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
KINDS = ("quit", "done", "fish", "pets", "asked")
FED = ("Acceptable.", "Finally, a salary.", "I've had better. Keep them coming.", "Mine. Don't look at me while I eat.",
       "You may stay.")
NO_FISH = "There is no fish. You get one for every pomodoro you finish."
SULKING = ("Oh. You're back. I hadn't noticed you were gone.", "Look who remembered he has a cat.",
           "Three days. I counted. Not that I care.")
FORGIVEN = ("Fine. You're forgiven. Don't make it a habit.", "I suppose I missed you. A little. Tell no one.")


def week_of(day):
    """The Monday of a day's week."""
    return day - datetime.timedelta(days=day.weekday())


class Care:
    def __init__(self, path):
        self.path = path
        self.fish, self.seen, self.days, self.reported, self.sulking = 1, 0.0, {}, "", False
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
            days = {str(day): {k: int(counts.get(k, 0)) for k in KINDS} for day, counts in old["days"].items()}
            self.fish, self.seen = max(0, min(MOST, int(old["fish"]))), float(old["seen"])
            self.reported, self.sulking, self.days = str(old["reported"]), bool(old["sulking"]), days
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            if os.path.exists(path):
                os.replace(path, path + ".broken")

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"fish": self.fish, "seen": self.seen, "reported": self.reported, "sulking": self.sulking,
                           "days": dict(sorted(self.days.items())[-60:])}, f, indent=1)
            os.replace(self.path + ".tmp", self.path)
        except OSError:
            pass  # a full disk is no reason to stop

    def count(self, kind, now):
        day = self.days.setdefault(str(datetime.date.fromtimestamp(now)), dict.fromkeys(KINDS, 0))
        day[kind] += 1
        self.save()

    def arrive(self, now):
        """When Joe starts, and each time you do something with him. What he says if you were away too long."""
        away = self.seen and now - self.seen > SULKS_AFTER
        self.seen = max(self.seen, now)
        if away and not self.sulking:
            self.sulking = True
            self.save()
            return random.choice(SULKING)
        return ""

    def lonely(self, now):
        """The same while Joe runs and nobody touches him."""
        return self.arrive(now) if now - self.seen > SULKS_AFTER else ""

    def forgive(self):
        was, self.sulking = self.sulking, False
        return random.choice(FORGIVEN) if was else ""

    def earn(self):
        self.fish = min(MOST, self.fish + 1)
        self.save()

    def feed(self, now):
        """(did he eat, what he says)"""
        if not self.fish:
            return False, NO_FISH
        self.fish -= 1
        self.count("fish", now)
        return True, self.forgive() or random.choice(FED)

    def pet(self, now):
        self.count("pets", now)
        said = self.forgive()
        self.save()
        return said

    # --- the weekly report ----------------------------------------------------
    def due(self, now):
        """The Monday of the week to report on, or None. A week ends on Sunday at 18:00."""
        today = datetime.datetime.fromtimestamp(now)
        monday = week_of(today.date())
        if today.weekday() != 6 or today.hour < 18:
            monday -= datetime.timedelta(days=7)
        if str(monday) <= self.reported or not any(str(monday) <= day < str(monday + datetime.timedelta(days=7)) for day in self.days):
            return None
        return monday

    def report(self, monday, rounds, kind=False):
        """rounds: {day: [pomodoros, minutes]}. kind: without the insults."""
        days = [str(monday + datetime.timedelta(days=i)) for i in range(7)]
        total = {k: sum(self.days.get(d, {}).get(k, 0) for d in days) for k in KINDS}
        done, minutes = (sum(rounds.get(d, [0, 0])[i] for d in days) for i in (0, 1))
        best = max(days, key=lambda d: rounds.get(d, [0, 0])[1])

        def many(n, one, more=None):
            return f"{n} {one if n == 1 else more or one + 's'}"
        lines = [f"Your week from {monday:%d/%m}, {NAME}",
                 f"- {many(done, 'pomodoro')}, {minutes // 60} h {minutes % 60:02} of focus" + (f", {total['quit']} abandoned" if total["quit"] else ""),
                 f"- {many(total['done'], 'thing')} crossed off your list",
                 f"- {many(total['asked'], 'question')} asked, {many(total['pets'], 'time')} petted, {many(total['fish'], 'fish', 'fish')} paid"]
        if done:
            lines.append(f"- Best day: {DAYS[datetime.date.fromisoformat(best).weekday()]}, {rounds[best][1]} minutes")
        if kind:
            lines.append("Well done. A new week, a new start." if done else "A quiet week. The next one is yours.")
        elif not done:
            lines.append("Not one pomodoro. I sleep 16 hours a day and I got more done.")
        elif total["quit"] >= done:
            lines.append("You quit as often as you finish. At least you're consistent.")
        elif minutes >= 600:
            lines.append("That's a lot of work. I'm almost impressed. Don't tell anyone.")
        else:
            lines.append("Not terrible. I've seen worse. Mostly from you.")
        return "\n".join(lines)
