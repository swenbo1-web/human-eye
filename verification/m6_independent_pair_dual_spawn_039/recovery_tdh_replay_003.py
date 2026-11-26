"""Read Windows TDH metadata for fixed events in the captured ETL."""
from __future__ import annotations

import argparse
import ctypes as C
from ctypes import wintypes as W
from hashlib import file_digest
import importlib.util
import json
from pathlib import Path
import struct


class PropertyRequest(C.Structure):
    _fields_ = [("name", C.c_ulonglong), ("index", W.ULONG), ("reserved", W.ULONG)]


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def inspect_schema(tdh, event, raw_header, body):
    size = W.ULONG()
    first = tdh.TdhGetEventInformation(event, 0, None, None, C.byref(size))
    proof = {"result_size_query": first, "metadata_bytes": size.value}
    if first != 122 or size.value < 112:
        return proof
    storage = C.create_string_buffer(size.value)
    status = tdh.TdhGetEventInformation(event, 0, None, storage, C.byref(size))
    proof["result_metadata"] = status
    if status:
        return proof
    data = storage.raw[:size.value]

    def string_at(offset):
        if not offset:
            return None
        assert 0 < offset < len(data) and offset % 2 == 0
        end = offset
        while end + 2 <= len(data) and data[end:end + 2] != b"\0\0":
            end += 2
        assert end + 2 <= len(data)
        return data[offset:end].decode("utf-16-le")

    fields = struct.unpack_from("<16I", data, 48)
    assert 112 + fields[13] * 24 <= len(data)
    proof.update(decoding_source=fields[0], provider_name=string_at(fields[1]),
                 task_name=string_at(fields[5]), opcode_name=string_at(fields[6]),
                 event_name=string_at(fields[11]), metadata_hex=data.hex())
    properties = []
    for index in range(fields[14]):
        flags, offset, in_type, out_type, _, n, length, _ = struct.unpack_from(
            "<IIHHIHHI", data, 112 + index * 24)
        properties.append({"name": string_at(offset), "flags": flags, "in_type": in_type,
                           "out_type": out_type, "count": n, "length": length})
    proof["properties"] = properties
    property_sizes = {}
    for name in ("NewThreadId", "OldThreadId"):
        if not any(prop["name"] == name for prop in properties):
            continue
        text = C.create_unicode_buffer(name)
        desc = PropertyRequest(C.addressof(text), 0xFFFFFFFF, 0)
        length = W.ULONG()
        code = tdh.TdhGetPropertySize(event, 0, None, 1, C.byref(desc), C.byref(length))
        row = {"size_result": code, "bytes": length.value}
        if code == 0 and length.value == 4:
            value = W.ULONG()
            code = tdh.TdhGetProperty(event, 0, None, 1, C.byref(desc), 4, C.byref(value))
            row.update(value_result=code, value=value.value if code == 0 else None)
        property_sizes[name] = row
    proof["native_thread_id_properties"] = property_sizes
    if all(property_sizes.get(name, {}).get("value_result") == 0 for name in ("NewThreadId", "OldThreadId")):
        proof["first_eight_bytes_agree"] = list(struct.unpack_from("<2I", body)) == [
            property_sizes[name]["value"] for name in ("NewThreadId", "OldThreadId")]
    return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen-source", required=True, type=Path)
    parser.add_argument("--etl", required=True, type=Path)
    parser.add_argument("--raw-records", required=True, type=Path)
    parser.add_argument("--profile", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("_039_frozen_windows_reader", args.frozen_source)
    r = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(r)
    tdh = C.WinDLL("tdh", use_last_error=True)
    event_pointer = C.POINTER(r.EVENT_RECORD)
    tdh.TdhGetEventInformation.argtypes = [event_pointer, W.ULONG, C.c_void_p, C.c_void_p, C.POINTER(W.ULONG)]
    tdh.TdhGetEventInformation.restype = W.ULONG
    prefix = [event_pointer, W.ULONG, C.c_void_p, W.ULONG, C.POINTER(PropertyRequest)]
    tdh.TdhGetPropertySize.argtypes = prefix + [C.POINTER(W.ULONG)]
    tdh.TdhGetPropertySize.restype = W.ULONG
    tdh.TdhGetProperty.argtypes = prefix + [W.ULONG, C.c_void_p]
    tdh.TdhGetProperty.restype = W.ULONG
    profile = json.loads(args.profile.read_bytes())
    indices = {row["record_index"] for row in profile["parser_flagged_records"]}
    first = profile["thread_guid_opcode36_headers"][0]["first_raw_index"]
    indices.add(first)
    expected = {}
    switches_sampled = 0
    with args.raw_records.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["provider"] == r.THREAD_GUID and row["opcode"] == 36:
                switches_sampled += 1
                if switches_sampled in (1000, 40000, 79000):
                    indices.add(row["record_index"])
            if row["record_index"] in indices:
                expected[row["record_index"]] = row
    seen = []
    callback_errors = []
    count = 0

    def on_event(pointer):
        nonlocal count
        index = count
        count += 1
        if index not in expected:
            return
        try:
            event = pointer.contents
            header = bytes(event.EventHeader)
            payload = C.string_at(event.UserData, event.UserDataLength)
            row = expected[index]
            assert header.hex() == row["raw_event_header_hex"] and payload.hex() == row["raw_user_data_hex"]
            seen.append({"record_index": index, "provider": row["provider"], "opcode": row["opcode"],
                         "version": row["version"], "qpc": row["qpc"], "payload_bytes": len(payload),
                         "raw_header_equal": True, "raw_payload_equal": True,
                         **inspect_schema(tdh, pointer, header, payload)})
        except Exception as exc:
            callback_errors.append({"record_index": index, "error": repr(exc)})

    callback = r.CALLBACK(on_event)
    log = r.EVENT_TRACE_LOGFILEW()
    log.LogFileName = str(args.etl)
    log.ProcessTraceMode = 0x10001000
    log.EventRecordCallback = C.cast(callback, C.c_void_p)
    handle = r.E.OpenTraceW(C.byref(log))
    assert handle != (1 << 64) - 1
    try:
        native_handle = C.c_ulonglong(handle)
        read_status = r.E.ProcessTrace(C.byref(native_handle), 1, None, None)
    finally:
        close_status = r.E.CloseTrace(handle)
    proof = {"scope": "read only; no Windows ETW session started", "etl": str(args.etl),
             "etl_sha256": digest(args.etl), "original_raw_records_sha256": digest(args.raw_records),
             "record_count": count, "ProcessTrace_returncode": read_status, "CloseTrace_returncode": close_status,
             "callbacks": seen, "callback_errors": callback_errors}
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(proof, stream, indent=2)
        stream.write("\n")
    assert read_status == close_status == 0 and not callback_errors and len(seen) == len(expected)
    for entry in seen:
        print(json.dumps({k: v for k, v in entry.items() if k != "metadata_hex"}))


if __name__ == "__main__":
    main()
