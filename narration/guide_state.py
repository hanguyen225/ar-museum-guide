"""WP3: guide state machine (designed in Week 1, PLAN step 4).

    IDLE --marker seen--> TRACKING --seen for dwell_s--> PLAYING --narration ends--> DONE
                                                          |   ^
                                        marker not seen   |   | seen again (audio never stopped)
                                                          v   |
                                                          LOST --grace_s without it--> PAUSED
                                                                                     (seen again -> resume)
    Any state: another exhibit seen for dwell_s (and the current one not in view) -> switch to it.
    Buttons: toggle pause (HELD: stays paused even with the marker in view), replay.

Pure logic: no audio, no camera. `update()` takes what the tracker sees and returns the
commands for the narration player, so it can be tested without hardware (tests/test_wp3.py).
Commands: ("play", marker_id, from_s) · ("pause",) · ("resume",) · ("stop",)
"""
IDLE, TRACKING, PLAYING, LOST, PAUSED, HELD, DONE = "IDLE", "TRACKING", "PLAYING", "LOST", "PAUSED", "HELD", "DONE"


class GuideState:
    def __init__(self, dwell_s=0.3, grace_s=1.0):
        self.dwell_s, self.grace_s = dwell_s, grace_s
        self.state = IDLE
        self.current = None          # marker id of the exhibit whose narration is loaded
        self.last_seen = 0.0         # when `current` was last in view
        self.cand, self.cand_since = None, 0.0   # exhibit we may switch/start to

    def _candidate(self, target, now):
        """True once `target` has been the nearest visible exhibit for dwell_s."""
        if target != self.cand:
            self.cand, self.cand_since = target, now
        return target is not None and now - self.cand_since >= self.dwell_s

    def _start(self, mid, now):
        cmds = [("stop",)] if self.current is not None and self.current != mid else []
        self.current, self.last_seen, self.state = mid, now, PLAYING
        self.cand = None
        return cmds + [("play", mid, 0.0)]

    def update(self, visible, now, finished=False):
        """visible: marker ids with content in view, nearest first. finished: narration reached its end."""
        visible = list(visible)
        here = self.current is not None and self.current in visible
        if here:
            self.last_seen = now
        other = next((m for m in visible if m != self.current), None)
        s = self.state

        if s == IDLE:
            if visible:
                self.state = TRACKING
                self._candidate(visible[0], now)
            return []
        if s == TRACKING:
            if not visible:
                self.state, self.cand = IDLE, None
                return []
            return self._start(visible[0], now) if self._candidate(visible[0], now) else []
        if s == HELD:
            return []
        if s in (PLAYING, LOST) and finished:
            self.state = DONE
            return []

        # switching: only when the current exhibit is out of view, so two markers in one
        # picture do not make the narration jump back and forth
        if not here and other is not None and self._candidate(other, now):
            return self._start(other, now)
        if here or other is None:
            self.cand = None

        if s == PLAYING and not here:
            self.state = LOST
        elif s == LOST:
            if here:
                self.state = PLAYING
            elif now - self.last_seen >= self.grace_s:
                self.state = PAUSED
                return [("pause",)]
        elif s == PAUSED and here:
            self.state = PLAYING
            return [("resume",)]
        elif s == DONE and not here and now - self.last_seen >= self.grace_s:
            # walked away after the end: the same exhibit plays again next time it is seen
            self.state, self.current = IDLE, None
        return []

    # ---- buttons ----
    def toggle_pause(self, now):
        if self.state in (PLAYING, LOST):
            self.state = HELD
            return [("pause",)]
        if self.state in (HELD, PAUSED):
            self.state, self.last_seen = PLAYING, now
            return [("resume",)]
        return []

    def replay(self, now):
        if self.current is None:
            return []
        self.state, self.last_seen = PLAYING, now
        return [("play", self.current, 0.0)]
