"""Are you looking at the terminal tab that Claude Code runs in?

Wayland doesn't tell programs which window is in front, but the accessibility service does: every GTK
terminal, like GNOME Terminal, reports its windows and tabs there. Only the terminal is asked, and only
which tab is in front. Its text is never read.
"""
import os
import time

try:
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi, GLib
except (ImportError, ValueError):
    Atspi = None

LOOK_AGAIN = 5  # seconds before searching once more for a terminal that wasn't found


def stat(pid):
    """(state, parent, controlling terminal) of a process, or None if it's gone."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        return fields[0], int(fields[1]), int(fields[4])
    except (OSError, ValueError, IndexError):
        return None


def in_terminal(pid):
    """Is it running, in a terminal that is still open?"""
    found = stat(pid)
    if not found or found[0] in "ZX" or not found[2]:
        return False
    try:
        tty = os.readlink(f"/proc/{pid}/fd/0")
    except OSError:
        return True
    return not tty.startswith("/dev/pts/") or os.path.exists(tty)


def parents(pid):
    found = []
    while pid > 1 and len(found) < 30:
        found.append(pid)
        pid = (stat(pid) or (0, 0))[1]
    return found


class Focus:
    def __init__(self):
        self.apps, self.searched, self.bars = {}, {}, {}
        self.works = Atspi is not None and Atspi.init() in (0, 1)
        if self.works:
            Atspi.set_timeout(400, 1000)  # a terminal that hangs must not take Joe with it

    def app(self, pid):
        """The terminal a process runs in, or None if it can't be known."""
        if pid in self.apps:
            return self.apps[pid]
        if not self.works or time.monotonic() - self.searched.get(pid, -99) < LOOK_AGAIN:
            return None
        self.searched[pid] = time.monotonic()
        above = parents(pid)
        try:
            desktop = Atspi.get_desktop(0)
            desktop.clear_cache()
            apps = [desktop.get_child_at_index(i) for i in range(desktop.get_child_count())]
            found = {app.get_process_id(): app for app in apps if app}
            for parent in above:  # the nearest one: a terminal may itself be started by another program
                if parent in found:
                    self.apps[pid] = found[parent]
                    return found[parent]
        except GLib.Error:
            pass
        return None

    def tabs(self, node, depth=6):
        """The tab bar of a window."""
        if node.get_role() == Atspi.Role.PAGE_TAB_LIST:
            return node
        for i in range(node.get_child_count() if depth else 0):
            child = node.get_child_at_index(i)
            found = child and child.get_role() != Atspi.Role.MENU_BAR and self.tabs(child, depth - 1)
            if found:
                return found
        return None

    def front(self, pid):
        """The tab in front if you are in this process's terminal, "" if you are somewhere else, None if unknown."""
        app = self.app(pid)
        if not app:
            return None
        try:
            app.clear_cache()
            for i in range(app.get_child_count()):
                window = app.get_child_at_index(i)
                if not window:
                    continue
                window.clear_cache()
                if not window.get_state_set().contains(Atspi.StateType.ACTIVE):
                    continue
                bar = self.bars.get(window.path) or self.tabs(window)
                self.bars[window.path] = bar  # searching for it is slow
                if bar:
                    bar.clear_cache()
                for k in range(bar.get_child_count() if bar else 0):
                    tab = bar.get_child_at_index(k)
                    if tab:
                        tab.clear_cache()
                        if tab.get_state_set().contains(Atspi.StateType.SELECTED):
                            return tab.path
                return window.path
            return ""
        except GLib.Error:
            self.apps.pop(pid, None)
            self.bars.clear()  # the terminal closed, or didn't answer
            return ""
