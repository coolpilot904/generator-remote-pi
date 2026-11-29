"""The start / stop rules (rules.step), with no radio."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rules as G


class Rig:
    def __init__(self):
        self.st, self.sent, self.said, self.now, self.v, self.radio_ok = None, [], [], 1_000_000, 0.0, True

    def send(self, which):
        self.sent.append(which)
        return self.radio_ok

    def tick(self, wish, want=None, link_up=True, v="same", vts="now", dt=60):
        self.now += dt
        if v != "same":
            self.v = v
        self.st = G.step(self.st, wish, want, self.v, self.now - 5 if vts == "now" else vts, self.now, link_up,
                         self.send, self.said.append)
        return self.st


ON, OFF, AUTO = {"mode": "on", "id": 1}, {"mode": "off", "id": 2}, {"mode": "auto", "id": 3}


def test_no_wish_does_nothing():
    r = Rig()
    assert r.tick(None)["phase"] == "idle" and r.tick(None, v=248)["by"] == "hand"
    assert r.sent == []


def test_on_starts_and_confirms_on_the_next_look():
    r = Rig()
    assert r.tick(ON)["phase"] == "starting" and r.sent == ["on"]
    st = r.tick(ON, v=248)
    assert st["phase"] == "running" and st["by"] == "radio" and r.sent == ["on"]
    r.tick(ON); r.tick(ON)
    assert r.sent == ["on"]


def test_start_is_sent_three_times_then_given_up():
    r = Rig()
    for _ in range(6):
        r.tick(ON)
    assert r.sent == ["on"] * 3 and "did not start" in r.st["lock"] and r.st["phase"] == "idle"
    r.tick({"mode": "on", "id": 9})                     # a new press tries again
    assert r.sent == ["on"] * 4 and r.st["lock"] is None


def test_no_reading_no_radio():
    r = Rig()
    r.tick(ON, v=None)
    r.tick(ON, v=0.0, vts=r.now - 5000)                 # an old reading is no reading
    assert r.sent == [] and r.st["wait"]


def test_a_run_that_stops_by_itself_is_not_restarted():
    r = Rig()
    r.tick(ON); r.tick(ON, v=248)
    st = r.tick(ON, v=0.0)
    assert "stopped by itself" in st["lock"]
    for _ in range(5):
        r.tick(ON)
    assert r.sent == ["on"]


def test_off_stops_once_and_leaves_a_later_hand_start_alone():
    r = Rig()
    r.tick(None, v=248)
    assert r.tick(OFF)["phase"] == "stopping" and r.sent == ["off"]
    assert r.tick(OFF, v=0.0)["phase"] == "idle"
    r.tick(OFF, v=248); r.tick(OFF)
    assert r.sent == ["off"] and r.st["by"] == "hand"


def test_off_that_does_not_take_is_sent_three_times():
    r = Rig()
    r.tick(None, v=248)
    for _ in range(6):
        r.tick(OFF)
    assert r.sent == ["off"] * 3 and "did not stop" in r.st["lock"]


def test_auto_follows_the_model_but_only_stops_its_own_run():
    r = Rig()
    want = lambda w: {"want": w, "ts": r.now}
    r.tick(AUTO, want("off"))
    assert r.sent == []
    r.tick(AUTO, want("on")); r.tick(AUTO, want("on"), v=248)
    assert r.sent == ["on"] and r.st["by"] == "radio"
    r.tick(AUTO, want("off")); r.tick(AUTO, want("off"), v=0.0)
    assert r.sent == ["on", "off"] and r.st["phase"] == "idle"
    r.tick(AUTO, want("off"), v=248)                    # started by hand: not the Pi's to stop
    r.tick(AUTO, want("off"))
    assert r.sent == ["on", "off"]


def test_auto_holds_with_the_decider_gone_or_an_old_answer():
    r = Rig()
    r.tick(AUTO, {"want": "on", "ts": r.now}, link_up=False)
    r.tick(AUTO, {"want": "on", "ts": r.now - 5000})
    assert r.sent == [] and r.st["wait"]


def test_no_start_right_after_a_stop_and_not_while_it_spins_down():
    r = Rig()
    r.tick(None, v=248); r.tick(OFF); r.tick(OFF, v=100.0)
    r.tick({"mode": "on", "id": 5})                     # still spinning down
    assert r.sent == ["off"]
    r.tick({"mode": "on", "id": 5}, v=0.0, dt=5)        # stopped a moment ago: rest first
    assert r.sent == ["off"] and "few seconds" in r.st["wait"]
    r.tick({"mode": "on", "id": 5})
    assert r.sent == ["off", "on"] and r.st["lock"] is None


def test_off_then_on_pressed_while_it_spins_down_is_not_a_run_that_quit():
    r = Rig()
    r.tick({"mode": "on", "id": 1}); r.tick({"mode": "on", "id": 1}, v=248)      # running, started by the Pi
    r.tick({"mode": "off", "id": 2}, dt=20)                                        # Off: the Pi holds OFF
    r.tick({"mode": "on", "id": 3}, dt=5)                                          # On again before it has stopped
    st = r.tick({"mode": "on", "id": 3}, v=0.0, dt=10)                             # now it is down: the Pi's own stop
    assert st["lock"] is None and not any("by itself" in m for m in r.said)
    r.tick({"mode": "on", "id": 3})
    assert r.sent == ["on", "off", "on"]


def test_day_cap_on_start_sends():
    r = Rig()
    for i in range(6):
        for _ in range(5):
            r.tick({"mode": "on", "id": 100 + i})
    assert r.sent.count("on") == G.DAY_SENDS_MAX and "Too many" in r.st["lock"]


def test_radio_fault_is_said_and_counts_as_a_try():
    r = Rig(); r.radio_ok = False
    r.tick(ON)
    assert r.st["tries"] == 1 and any("fault" in m for m in r.said)
