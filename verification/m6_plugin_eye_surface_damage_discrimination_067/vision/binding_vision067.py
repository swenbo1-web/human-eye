"""Attach admitted evidence reads to the actual second turn directly on the App reader."""

from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_surface_reconstruction_066" / "vision"))
from relay_vision066 import controller, TOOL

counter = controller.counter


class SecondTurnBinding:
    def __init__(self, ledger, thread):
        self.ledger = ledger
        self.thread = thread
        self.request = None
        self.turn = None
        self.pending = []
        self.events = []

    def arm(self, request):
        counter.require(type(request) is int and self.request is None and self.turn is None, "unsealed second request")
        counter.bind_thread(self.ledger, self.thread)
        self.request = request

    def observe(self, stamp, frame):
        if self.request is None:
            return
        if frame.get("id") == self.request and frame.get("method") is None:
            counter.require(self.turn is None, "duplicate second turn acknowledgement")
            result = frame.get("result") or {}
            turn = (result.get("turn") or {}).get("id")
            counter.require(type(turn) is str and bool(turn), "second turn missing actual App acknowledgement")
            with counter.connect(self.ledger) as db, counter._transaction(db):
                changed = db.execute(
                    "UPDATE r1_thread SET turn_id=? WHERE thread_id=? AND turn_id IS NULL",
                    (turn, self.thread)).rowcount
                counter.require(changed == 1, "second turn admission table inconsistent")
            self.turn = turn
            self.events.append({"event": "acknowledged_exact_second_turn", "at_ns": stamp, "request": self.request,
                                "thread": self.thread, "turn": turn})
            for queued_stamp, queued in self.pending:
                self.observe(queued_stamp, queued)
            self.pending.clear()
            return
        match = counter.app_execution(frame)
        if match is None:
            return
        execution, thread, turn, tool, kind, status = match
        counter.require(thread == self.thread, "business frame from a different App thread")
        # Session metadata can only be classified by the existing turn controller.
        # Meter actual product tools, never promote a host listing to a product call.
        if tool == "list_mcp_resources" or tool == "list_mcp_resource_templates":
            return
        if self.turn is None:
            counter.require(len(self.pending) < counter.CAP * 2, "too many business events before formal acknowledgement")
            self.pending.append((stamp, frame))
            return
        counter.require(turn == self.turn, "business frame is not from the acknowledged second turn")
        counter.observe(self.ledger, stamp, frame)
        self.events.append({"event": kind, "at_ns": stamp, "execution": execution, "tool": tool,
                            "thread": thread, "turn": turn, "status": status})
