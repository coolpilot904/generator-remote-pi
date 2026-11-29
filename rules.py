"""rules - when a computer may hold the generator's remote button, and when it must not.

Nothing here touches the radio. ``step()`` is called on a timer (once a minute
is enough) with what is wanted and a reading that says whether the engine is
turning; ``send`` and ``say`` are handed in, so every rule can be tested with
no hardware (tests/test_rules.py).

The reading is the AC volts on whatever the generator feeds (an inverter's
generator input, a transfer switch, a plug-in meter). On the machine this was
written for the volts are there about eight seconds after a start, well before
the inverter takes any power, and gone about six seconds after a stop.

Three modes
-----------
off   Never start it. Stop a generator that is running, once. A generator
      somebody starts by hand afterwards is left alone.
on    Start it and leave it running until the mode changes.
auto  Something else decides (``want``: {"want": "on" | "off", "ts": when it
      was decided}). It is started when wanted on, and stopped when wanted
      off, but only a run this code started: a generator started by hand is
      left alone. With that decider out of reach (``link_up`` false), or its
      answer old, nothing is changed.

``wish`` is {"mode": ..., "id": n}. Give every new request (a button press) a
new id: that is what clears a lock and starts a clean count.

The rules that keep it safe
---------------------------
- No reading, no radio. Without a fresh volts reading there is no telling
  whether the engine is turning, so nothing is sent.
- A send is checked on the next look. No volts after a start: it is sent
  again, three sends at most. Then it gives up ("lock") and says so.
- A run that stops by itself (out of fuel, or somebody turned it off at the
  machine) is never started again on the same request: cranking a dry tank
  over and over is the one thing this must not do.
- No start within REST_S of the engine stopping, and at most DAY_SENDS_MAX
  start sends in any 24 hours.
"""

RUN_V = 180.0            # AC2 volts at or over this: the engine is turning (it settles at about 248)
OFF_V = 30.0             # at or under this: stopped. Between the two it is spinning up or down: wait
FRESH_S = 150            # a volts reading older than this is not a reading
TRIES = 3                # sends of one start, or of one stop
REST_S = 20              # from the engine reading stopped to the next start (it spins down in about six seconds)
OUR_STOP_S = 300         # a stop this soon after this code held OFF is our stop, not the engine quitting
DAY_SENDS_MAX = 9        # start sends in any 24 hours (three full starts' worth)
WANT_FRESH_S = 1200      # the decider's answer older than this decides nothing
MODES = ("auto", "on", "off")


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def step(st, wish, want, volts, volts_ts, now, link_up, send, say):
    """One look. ``st`` is what the last call returned (or None),
    ``wish`` the request {"mode", "id"}, ``want`` the decider's {"want",
    "ts"}, ``send("on" | "off")`` holds the remote's button and returns True
    when the radio sent it, ``say(text)`` takes a line for your log.
    Returns the new state, which is also a report you can show."""
    st = dict(st) if isinstance(st, dict) else {}
    now = int(now)
    wish = wish if isinstance(wish, dict) else {}
    mode = wish.get("mode") if wish.get("mode") in MODES else None
    v, vts = _num(volts), _num(volts_ts)
    known = v is not None and vts is not None and abs(now - vts) <= FRESH_S
    running = (v >= RUN_V) if known else None
    stopped = (v <= OFF_V) if known else None
    phase = st.get("phase") if st.get("phase") in ("idle", "starting", "running", "stopping") else "idle"
    sends = [t for t in (st.get("sends") or []) if _num(t) is not None and now - t < 86400]

    if wish.get("id") != st.get("wish_id"):              # a new press: clean slate
        st.update(wish_id=wish.get("id"), lock=None, tries=0, done=False)
        if phase == "stopping":
            st["stopped_at"] = now                       # it may still be spinning down
            st["stop_sent"] = st.get("sent")             # and when it stops, that was our doing
        if phase in ("starting", "stopping"):
            phase = "idle"                               # what the engine is doing is read fresh below
    st.update(mode=mode, v=(round(v, 1) if known else None), running=running, ts=now, sends=sends)
    if not known:
        st["phase"] = phase
        st["wait"] = "No reading of the generator's volts, so nothing is sent."
        return st
    st["wait"] = None

    # ── what happened since the last look ──
    if phase == "starting":
        if running:
            phase = "running"
            st.update(by="radio", since=now)
            say("Generator is running, started by radio (send %d of %d)." % (st.get("tries") or 1, TRIES))
        elif (st.get("tries") or 0) >= TRIES:
            phase = "idle"
            st["lock"] = "It did not start after %d tries. Check the generator, then ask again." % TRIES
            say("Generator did not start after %d tries. It has stopped trying." % TRIES)
    elif phase == "stopping":
        if stopped:
            phase = "idle"
            st.update(by=None, since=None, stopped_at=now)
            say("Generator stopped by radio.")
        elif running and (st.get("tries") or 0) >= TRIES:
            phase = "running"
            st["lock"] = "It did not stop after %d tries. Turn it off at the generator." % TRIES
            say("Generator did not stop after %d tries. It has stopped trying." % TRIES)
    elif phase == "running":
        if not running:
            phase = "idle"
            st["stopped_at"] = now
            ours = now - (_num(st.get("stop_sent")) or 0) < OUR_STOP_S
            if (st.get("by") == "radio" or mode == "on") and not ours:
                st["lock"] = ("It stopped by itself: out of fuel, or turned off at the generator. "
                              "It will not be started again until it is asked for again.")
                say("Generator stopped by itself (out of fuel, or turned off at the machine). It will not be restarted.")
            st.update(by=None, since=None)
    elif running:                                        # idle, and now it is turning: somebody started it
        phase = "running"
        st.update(by="hand", since=now)

    # ── what is wanted now ──
    target = None
    if st.get("lock"):
        pass
    elif mode == "on":
        target = "on"
    elif mode == "off":
        if stopped:
            st["done"] = True                            # it is off: from here a hand start is left alone
        elif not st.get("done"):
            target = "off"
    elif mode == "auto":
        w = want if isinstance(want, dict) else {}
        fresh = link_up and _num(w.get("ts")) is not None and now - w["ts"] <= WANT_FRESH_S
        if not fresh:
            st["wait"] = "No fresh answer from the decider, so nothing is changed."
        elif w.get("want") == "on":
            target = "on"
        elif w.get("want") == "off" and st.get("by") == "radio":
            target = "off"

    # ── act ──
    def press(which):
        st["tries"] = (st.get("tries") or 0) + 1
        st["sent"] = now
        if which == "off":
            st["stop_sent"] = now
        ok = False
        try:
            ok = bool(send(which))
        except Exception as e:                           # the radio is one more thing that can fail
            say("Generator radio failed: %r" % (e,))
        say("Generator: %s sent (try %d of %d)%s." % ("START" if which == "on" else "STOP", st["tries"], TRIES,
                                                     "" if ok else ", but the radio reported a fault"))

    if target == "on" and not running:
        if phase == "starting":
            sends.append(now)
            press("on")
        elif not stopped:
            st["wait"] = "Waiting for the engine to come to a stop before a start."
        elif now - (_num(st.get("stopped_at")) or 0) < REST_S:
            st["wait"] = "Waiting a few seconds after the last stop before a start."
        elif len(sends) >= DAY_SENDS_MAX:
            st["lock"] = "Too many start tries in one day. Check the generator, then ask again."
            say("Generator: too many start tries in a day. It has stopped trying.")
        else:
            phase = "starting"
            st["tries"] = 0
            sends.append(now)
            press("on")
    elif target == "off" and not stopped:
        if phase == "stopping":
            if running:                                  # still at full volts: it did not take
                press("off")
        elif running:
            phase = "stopping"
            st["tries"] = 0
            press("off")
    st["phase"] = phase
    st["sends"] = sends
    return st
