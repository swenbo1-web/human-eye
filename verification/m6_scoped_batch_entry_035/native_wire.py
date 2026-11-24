"""Record the original connector's direct TCP bytes, without an intervening proxy."""
from __future__ import annotations

from pathlib import Path
import json
import time


_EVIDENCE_LIMIT = 8 * 1024 * 1024


class Tape:
    def __init__(self, host, port, folder):
        self.host, self.port, self.folder = host, port, folder
        self.records = []

    def connect(self, original, connector, deadline):
        begun = time.perf_counter_ns()
        sock = original(connector, deadline)
        if (connector.host, connector.port) != (self.host, self.port):
            return sock
        row = {"connect_started_ns": begun, "connected_ns": time.perf_counter_ns(),
               "peer": list(sock.getpeername()), "tx": bytearray(), "rx": bytearray(),
               "tx_bytes": 0, "rx_bytes": 0}
        self.records.append(row)
        return Capture(sock, row)

    def close(self):
        directory = Path(self.folder) / "NATIVE_WIRE"
        directory.mkdir()
        index = []
        for seq, raw in enumerate(self.records, 1):
            record = dict(raw)
            record["sequence"] = seq
            for key in ("tx", "rx"):
                data = record.pop(key)
                name = f"{seq:03d}.{key.upper()}.bin"
                (directory / name).write_bytes(data)
                record[key+"_file"] = name
                record[key+"_complete"] = len(data) == record[key+"_bytes"]
            index.append(record)
        with (directory/"INDEX.json").open("x", encoding="utf8", newline="\n") as stream:
            json.dump(index, stream, indent=2, allow_nan=False)
            stream.write("\n")


class Capture:
    def __init__(self, sock, row):
        self.sock, self.row = sock, row

    def __getattr__(self, name):
        return getattr(self.sock, name)

    def __enter__(self):
        self.sock.__enter__()
        return self

    def __exit__(self, *error):
        self.row["socket_end_ns"] = time.perf_counter_ns()
        if error[0]:
            self.row["exception"] = error[0].__name__
        return self.sock.__exit__(*error)

    def sendall(self, data):
        self.row["first_send_ns"] = time.perf_counter_ns()
        result = self.sock.sendall(data)
        self.row["last_send_ns"] = time.perf_counter_ns()
        self.note("tx", data)
        return result

    def recv(self, amount):
        part = self.sock.recv(amount)
        if part:
            received = time.perf_counter_ns()
            self.row.setdefault("first_receive_ns", received)
            self.row["last_receive_ns"] = received
            self.note("rx", part)
        return part

    def note(self, key, part):
        self.row[key+"_bytes"] += len(part)
        buffer = self.row[key]
        if len(buffer) < _EVIDENCE_LIMIT:
            buffer.extend(part[:_EVIDENCE_LIMIT-len(buffer)])


def install(host, port, folder):
    from human_eye_plugin.blender_mcp_host import BlenderMCPHost

    tape = Tape(host, port, folder)
    original = BlenderMCPHost._connect

    def metered(connector, deadline):
        return tape.connect(original, connector, deadline)

    BlenderMCPHost._connect = metered
    return tape
