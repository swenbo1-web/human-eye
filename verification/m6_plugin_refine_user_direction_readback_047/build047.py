"""Build the isolated readback source from the exact 045 ordinary entry."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047")
BASE = "cd05c01ebf05628861e4f1c78097bf121c51d232"


def git(*args, payload=None, env=None):
    return subprocess.check_output(["git", *args], input=payload, cwd=REPO, env=env)


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Fixed ordinary-source insertion changed: " + old)
    return text.replace(old, new)


def service(source):
    source = replace(source, '"require_regional_visual_review", "historical_transition", "local_profile"}):',
        '"require_regional_visual_review", "historical_transition", "local_profile", "direction_readback"}):')
    source = replace(source, '        self.service = service\n        self.session_id = settings["session_id"]',
        '        self.service = service\n'
        '        self.direction_readback = settings.get("direction_readback", False)\n'
        '        self.session_id = settings["session_id"]')
    source = replace(source, '        from .local_refine_measure import settings as measurement_settings',
        '''        if self.direction_readback:
            if self.direction_readback is not True or "trial_limits" not in settings or any(
                    key in settings for key in ("sparse_targets", "measurement", "review_file", "reopen",
                                                "regional_permission", "center_permission")):
                raise ValueError("local_refine_direction_demo_requires_private_fixed_read_only_scope")
            self.spec["direction_readback"] = True
        from .local_refine_measure import settings as measurement_settings''')
    source = replace(source, '        schema["properties"]["session_id"]["const"] = self.session_id\n',
        '''        schema["properties"]["session_id"]["const"] = self.session_id
        if self.direction_readback:
            schema["properties"]["op"]["enum"] = ["bind", "measure", "read_direction"]
            visible = {"op", "session_id", "region_ref", "evidence_ref", "layer", "goal",
                       "protect", "scope_ref", "preview_ref", "strength"}
            schema["properties"] = {key: val for key, val in schema["properties"].items() if key in visible}
            schema["properties"]["goal"] = {"const": "lift_dent"}
            tool["description"] = ("Read-only direction demonstration. Bind the registered skin, then use "
                                   "read_direction with its scope_ref. The Blender panel records the user's choice. "
                                   "An optional strength only checks the original available levels. Observe and measure "
                                   "remain available. No preview, revert or save can run in this scope.")
            return tool
''')
    source = replace(source, '    def guided_result(self, value, args):\n',
        '''    def guided_result(self, value, args):
        if self.direction_readback:
            if value.get("status") == "bound":
                return {**value, "next_actions": {"read_direction": self._action("read_direction",
                        scope_ref=value["scope_ref"])}, "read_only": True, "writes": 0}
            return value
''')
    source = replace(source, '    def _request(self, args, default_session):\n',
        '''    def _request(self, args, default_session):
        if self.direction_readback and type(args) is dict:
            op = args.get("op")
            if op not in ("bind", "measure", "read_direction"):
                raise ValueError("local_refine_direction_demo_read_only")
            if op == "bind" and args.get("goal") != "lift_dent":
                raise ValueError("local_refine_direction_demo_requires_registered_lift_region")
            if op == "read_direction":
                if (set(args) - {"op", "session_id", "scope_ref", "preview_ref", "strength"}
                        or args.get("session_id", default_session) != self.session_id
                        or any(type(value) is not str or not value or len(value) > 256 for value in args.values())
                        or "scope_ref" not in args):
                    raise ValueError("local_refine_invalid_direction_readback_request")
                return {**args, **self.spec}
''')
    return source


def native(source):
    return replace(source, '    """Handle a finite request from the fixed, armed normal BlenderMCP host."""\n',
        '''    """Handle a finite request from the fixed, armed normal BlenderMCP host."""
    if isinstance(spec, dict) and spec.get("direction_readback") is True:
        from .local_refine_user_direction import dispatch_readonly
        return dispatch_readonly(spec, host)
''')


def transport(source):
    return replace(source, "'local_refine_profile_context', 'local_refine_occlusion', 'local_refine_visible_trial', 'local_refine_native'):",
        "'local_refine_profile_context', 'local_refine_occlusion', 'local_refine_visible_trial',\n"
        "                     'local_refine_user_direction', 'local_refine_native'):")


def main():
    out = ROOT / "intake"
    out.mkdir(parents=True, exist_ok=True)
    receipt = out / "CANDIDATE_BUILD.json"
    if receipt.exists():
        raise FileExistsError(receipt)
    env = dict(os.environ, GIT_INDEX_FILE=str(out / "isolated_candidate.index"))
    git("read-tree", BASE, env=env)
    overrides = {}
    prefix = "human_eye_plugin/"
    for file, edit in (("local_refine.py", service), ("local_refine_native.py", native),
                       ("blender_mcp_host.py", transport)):
        path = prefix + file
        original = git("show", f"{BASE}:{path}")
        normalized = original.decode("utf-8").replace("\r\n", "\n")
        updated = edit(normalized)
        if b"\r\n" in original and original.count(b"\n") == original.count(b"\r\n"):
            updated = updated.replace("\n", "\r\n")
        overrides[path] = updated.encode("utf-8")
    overrides[prefix + "local_refine_user_direction.py"] = (HERE / "native_direction047.py").read_bytes()
    hashes = {}
    for path, code in overrides.items():
        compile(code, path, "exec")
        if path.endswith(("local_refine_native.py", "local_refine_user_direction.py")) and len(code) > 128 * 1024:
            raise ValueError("Existing resident source cap would reject the candidate")
        oid = git("hash-object", "-w", "--stdin", payload=code).decode().strip()
        git("update-index", "--add", "--cacheinfo", f"100644,{oid},{path}", env=env)
        hashes[path] = {"sha256": sha256(code).hexdigest(), "bytes": len(code)}
    tree = git("write-tree", env=env).decode().strip()
    commit = git("commit-tree", tree, "-p", BASE, payload=b"Isolate read-only native direction readback for 047\n").decode().strip()
    patch = git("diff", "--binary", BASE, commit, "--", "human_eye_plugin")
    (out / "CANDIDATE.patch").write_bytes(patch)
    with receipt.open("x", encoding="utf-8") as handle:
        json.dump({"base": BASE, "candidate": commit, "tree": tree, "files": hashes,
                   "patch_sha256": sha256(patch).hexdigest(), "branch_ref_updated": False}, handle, indent=2)
    print(commit)


if __name__ == "__main__":
    main()
