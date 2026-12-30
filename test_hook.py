"""Run with: python3 -m unittest"""
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

import me

me.ME.update(name="Sam", city="Rabat")

import hook


class Events(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 0

    def send(self, name, **fields):
        self.now += 1
        hook.handle({"session_id": "s", "cwd": "/x/app", "hook_event_name": name, **fields},
                    self.tmp.name, 1, self.now)
        path = os.path.join(self.tmp.name, "s.json")
        return json.load(open(path)) if os.path.exists(path) else None

    def bash(self, name, command, **fields):
        return self.send(name, tool_name="Bash", tool_input={"command": command}, **fields)

    def test_turn(self):
        self.assertEqual(self.send("SessionStart", source="startup")["status"], "idle")
        self.assertEqual(self.send("UserPromptSubmit")["status"], "working")
        self.assertEqual(self.send("SessionStart", source="compact")["status"], "working")
        s = self.send("Stop")
        self.assertEqual((s["status"], s["ended"], s["error"]), ("idle", 4, False))
        self.assertEqual(s["started"], 1)  # the chat time survives turns and compacting
        self.assertTrue(self.send("StopFailure")["error"])
        self.assertIsNone(self.send("SessionEnd"))

    def test_permission_waits_for_its_own_tool(self):
        self.send("UserPromptSubmit")
        self.assertEqual(self.bash("PermissionRequest", "npm\n install")["asks"][0]["text"], "npm\n install")
        self.assertTrue(self.bash("PostToolUse", "ls")["asks"])
        self.assertFalse(self.bash("PostToolUse", "npm\n install")["asks"])

    def test_denied_permission_and_interrupt(self):
        self.send("UserPromptSubmit")
        self.bash("PermissionRequest", "npm install")
        s = self.send("Interrupt")
        self.assertEqual((s["status"], s["asks"], s["ended"]), ("idle", [], 0))

    def test_background_agent_does_not_restart_work(self):
        self.send("Stop")
        self.assertEqual(self.bash("PostToolUse", "ls", agent_id="a")["status"], "idle")
        self.assertEqual(self.bash("PostToolUse", "ls")["status"], "working")

    def test_question_is_asked_once(self):
        question = {"tool_name": "AskUserQuestion", "tool_input": {"questions": []}}
        self.send("PreToolUse", **question)
        self.assertEqual(len(self.send("PermissionRequest", **question)["asks"]), 1)
        self.assertFalse(self.send("PostToolUse", **question)["asks"])


    def test_request_is_described_in_full(self):
        self.assertEqual(hook.describe("Bash", {"command": "ls\u202e\x1b", "description": "safe!", "timeout": 5,
                                                "dangerouslyDisableSandbox": True}),
                         "ls\\u202e\\x1b\ndangerouslyDisableSandbox: True")
        self.assertEqual(hook.describe("Write", {"file_path": "/a/b", "content": "hi"}),
                         "Write\nfile_path: /a/b\ncontent: hi")


class Answers(unittest.TestCase):
    """The hook waiting for Allow or Deny, with a stand-in for Joe."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = os.path.join(self.tmp.name, "joemascot")
        os.mkdir(self.folder)

    def request(self, tool="Bash", command="sleep 7.25"):
        event = {"session_id": "s", "cwd": "/x", "hook_event_name": "PermissionRequest",
                 "tool_name": tool, "tool_input": {"command": command}}
        process = subprocess.Popen(["sh", "-c", hook.command()], text=True, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, env={**os.environ, "XDG_RUNTIME_DIR": self.tmp.name})
        process.stdin.write(json.dumps(event))
        process.stdin.close()
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        return process

    def joe(self):
        lock = open(os.path.join(self.folder, "joe.lock"), "w")
        self.addCleanup(lock.close)
        fcntl.flock(lock, fcntl.LOCK_EX)
        return lock

    def asks(self):
        return hook.read(os.path.join(self.folder, "s.json")).get("asks", [])

    def shown(self):
        for _ in range(100):
            if self.asks():
                return self.asks()[0]
            time.sleep(0.02)
        self.fail("the request never showed up")

    def click(self, decision):
        with open(os.path.join(self.folder, self.shown()["id"] + ".answer"), "w") as f:
            f.write(decision)

    def test_allow_and_deny(self):
        self.joe()
        for decision in ("allow", "deny"):
            process = self.request()
            self.click(decision)
            process.wait(3)
            answer = json.loads(process.stdout.read())["hookSpecificOutput"]
            self.assertEqual((answer["hookEventName"], answer["decision"]["behavior"]),
                             ("PermissionRequest", decision))
            self.assertEqual(self.asks(), [])

    def test_nonsense_is_not_an_answer(self):
        self.joe()
        process = self.request()
        self.click("allow please")
        process.wait(3)
        self.assertEqual(process.stdout.read(), "")

    def test_without_joe_the_terminal_decides(self):
        process = self.request()
        self.assertEqual(process.wait(2), 0)
        self.assertEqual((process.stdout.read(), self.shown()["id"]), ("", ""))

    def test_questions_stay_in_the_terminal(self):
        self.joe()
        self.assertEqual(self.request("AskUserQuestion").wait(2), 0)
        self.assertEqual(self.shown()["id"], "")

    def test_joe_quitting_leaves_it_to_the_terminal(self):
        lock = self.joe()
        process = self.request()
        self.assertTrue(self.shown()["id"])
        lock.close()
        process.wait(3)
        self.assertEqual((process.stdout.read(), self.shown()["id"]), ("", ""))

    def test_approved_in_the_terminal(self):
        self.joe()
        process = self.request(command="sleep 7")
        self.shown()

        def run(line):
            running = subprocess.Popen(["sh", "-c", line])
            self.addCleanup(running.wait)
            self.addCleanup(running.kill)

        run("true; sleep 7; true")  # something else that only contains the same words
        time.sleep(0.5)
        self.assertIsNone(process.poll())
        run("true && eval 'sleep 7' < /dev/null && pwd -P")
        process.wait(3)
        self.assertEqual((process.stdout.read(), self.asks()), ("", []))


class Command(unittest.TestCase):
    """The hook as Claude Code runs it."""

    def run_hook(self, command, text, folder):
        return subprocess.run(["sh", "-c", command], input=text, text=True, capture_output=True,
                              env={**os.environ, "XDG_RUNTIME_DIR": folder})

    def test_silent_and_never_blocks(self):
        with tempfile.TemporaryDirectory() as folder:
            event = json.dumps({"session_id": "../s", "hook_event_name": "UserPromptSubmit", "cwd": "/x/app"})
            gone = hook.command().replace("hook.py", "gone.py")
            for command, text in ((hook.command(), event), (hook.command(), "not json"), (gone, event)):
                done = self.run_hook(command, text, folder)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
            saved = json.load(open(os.path.join(folder, "joemascot", "___s.json")))
            self.assertEqual(saved["pid"], os.getpid())  # the program that ran the hook


class Terminal(unittest.TestCase):
    def test_visible_only_in_claudes_tab(self):
        from joe import Places

        class Focus:
            now = {1: "", 2: ""}
            def front(self, pid): return self.now[pid]
        focus = Focus()
        places, a, b = Places(focus), {"file": "a", "pid": 1, "typed": 100}, {"file": "b", "pid": 2, "typed": 100}

        def seen(where, now, sessions=(a,)):
            focus.now = {1: where, 2: where}
            return places.visible(sessions, now)
        self.assertTrue(seen("tab1", 101))    # you pressed Enter here
        self.assertFalse(seen("tab2", 102))   # another tab
        self.assertFalse(seen("", 103))       # another window
        self.assertTrue(seen("tab1", 104))
        self.assertTrue(seen(None, 105))      # a terminal that can't tell
        self.assertFalse(seen("tab1", 106, ()))
        a["typed"] = 200
        self.assertTrue(seen("tab3", 201))    # the chat moved
        self.assertFalse(seen("tab1", 202))
        b["typed"] = 210
        self.assertTrue(seen("tab2", 211, (a, b)))  # a second chat
        self.assertTrue(seen("tab3", 212, (a, b)))

    def test_only_real_prompts_say_where_you_are(self):
        with tempfile.TemporaryDirectory() as folder:
            for prompt, typed in (("hi", 5), ("<task-notification>done", 5)):
                hook.handle({"session_id": "s", "hook_event_name": "UserPromptSubmit", "prompt": prompt}, folder, 1,
                            5 if prompt == "hi" else 9)
                self.assertEqual(hook.read(os.path.join(folder, "s.json"))["typed"], typed)

    def test_closed_terminal(self):
        import pty
        from focus import in_terminal
        pid, master = pty.fork()
        if not pid:
            os.execvp("sh", ["sh", "-c", "trap '' HUP; echo ready; sleep 20; sleep 20"])
        os.read(master, 100)
        self.assertTrue(in_terminal(pid))
        os.close(master)
        time.sleep(0.2)
        still_there = os.path.exists(f"/proc/{pid}")
        closed = not in_terminal(pid)
        os.killpg(pid, 9)
        os.waitpid(pid, 0)
        self.assertTrue(still_there and closed)
        self.assertFalse(in_terminal(pid))


class Shape(unittest.TestCase):
    def test_only_his_head_can_be_clicked(self):
        from cat import FLOOR, HEIGHT, JOE_WIDTH, STATES, head_region
        for state in STATES.values():
            region = head_region(8, state["stretch"])
            middle = 8 + JOE_WIDTH // 2
            self.assertTrue(region.contains_point(middle, FLOOR - 25))
            for x, y in ((middle, 20), (8, FLOOR - 2), (middle, HEIGHT - 2), (8 + JOE_WIDTH + 2, FLOOR - 25), (5, FLOOR - 25)):
                self.assertFalse(region.contains_point(x, y), (x, y))


class Settings(unittest.TestCase):
    def run_script(self, action, folder):
        return subprocess.run([sys.executable, hook.__file__, action], capture_output=True, text=True,
                              env={**os.environ, "CLAUDE_CONFIG_DIR": folder})

    def test_round_trip_keeps_everything_else(self):
        mine = {"theme": "dark", "nombre": "é", "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "my-own"}]}], "Setup": []}}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            json.dump(mine, open(path, "w"))
            os.chmod(path, 0o600)
            for _ in range(2):  # installing twice must not add twice
                self.assertEqual(self.run_script("install", folder).returncode, 0)
            now = json.load(open(path))
            self.assertEqual(set(hook.EVENTS) | {"Setup"}, set(now["hooks"]))
            self.assertEqual(len(now["hooks"]["Stop"]), 2)
            self.run_script("uninstall", folder)
            self.assertEqual(json.load(open(path)), mine)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertTrue([f for f in os.listdir(folder) if ".joemascot-2" in f])

    def test_status_line_is_shared_and_restored(self):
        own = "input=$(cat); printf '%s' \"$input\" | tr a-z A-Z # mine"
        data = json.dumps({"x": "it's \\n 100%", "rate_limits": {
            "five_hour": {"used_percentage": 42.4, "resets_at": 9000}}})
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            with open(path, "w") as f:
                json.dump({"statusLine": {"type": "command", "command": own}}, f)
            for _ in range(2):
                self.run_script("install", folder)
            wrapped = hook.read(path)["statusLine"]["command"]
            env = {**os.environ, "XDG_RUNTIME_DIR": folder}
            outputs = [subprocess.run(["sh", "-c", c], input=data, text=True, capture_output=True, env=env).stdout
                       for c in (own, wrapped, wrapped.replace("hook.py", "gone.py"))]
            self.assertEqual(outputs, [data.upper()] * 3)
            self.assertEqual(hook.read(os.path.join(folder, "joemascot", "usage"))["five_hour"]["used_percentage"], 42.4)
            self.run_script("uninstall", folder)
            self.assertEqual(hook.read(path)["statusLine"]["command"], own)

    def test_usage_keeps_the_newest_numbers(self):
        with tempfile.TemporaryDirectory() as folder:
            for used, resets in ((40, 9000), (30, 9001), (55, 9000), (3, 27000), (90, 9000)):
                hook.save_usage({"five_hour": {"used_percentage": used, "resets_at": resets}}, folder)
                last = hook.read(os.path.join(folder, "usage"))["five_hour"]["used_percentage"]
                self.assertEqual(last, {40: 40, 30: 40, 55: 55, 3: 3, 90: 3}[used])
            hook.save_usage(None, folder)

    def test_broken_settings_are_left_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            open(path, "w").write("{oops")
            self.assertNotEqual(self.run_script("install", folder).returncode, 0)
            self.assertEqual(open(path).read(), "{oops")


if __name__ == "__main__":
    unittest.main()
