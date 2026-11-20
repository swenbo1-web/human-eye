"""Relocate same-cell read-only NPZ paths for the seven unstarted sessions."""

import shutil
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import identity,read,write
from probe_jobs import absolute_identity,require


def main():
    audit=HERE/"RECOVERY_INPUT_LAYOUT.json"
    if audit.exists():
        raise ValueError("input_layout_correction_already_recorded")
    archive=HERE/"private/release_revision"
    archive.mkdir(parents=True,exist_ok=True)
    original=archive/"EXECUTION_FREEZE_before_c02.json"
    freeze=read(original)
    if (HERE/"EXECUTION_FREEZE.json").read_bytes()!=original.read_bytes():
        raise ValueError("original_release_archive_must_match_current_release")
    for item in freeze["files"]:
        require(item)
    original_manifest=archive/"CONSUMER_INPUT_FREEZE_before_c02.json"
    if not original_manifest.exists():
        shutil.copyfile(HERE/"CONSUMER_INPUT_FREEZE.json",original_manifest)
    inputs=read(original_manifest)
    cell_one=HERE/"private/consumers/c01"
    first=read(cell_one/"FINAL_DECISION.json")
    if not first["launched"] or first["actual_saved"]:
        raise ValueError("preserve_actual_first_attempt_or_revise_logic")
    failures=list((cell_one/"bridge").glob("tool_*/PRIVATE_ERROR.json"))
    if not failures or not any(read(q)["message"]=="session_state_artifact_outside_cell"for q in failures):
        raise ValueError("first_failure_does_not_support_folder_only_recovery")
    affected=[]
    for item in inputs["cells"][1:]:
        name=item["cell_id"]
        if (HERE/"private/consumers"/name/"CLAIM.json").exists():
            raise ValueError("never_change_state_for_started_cell")
        statefile=require(item["initial_state"])
        state=read(statefile)
        original_npz=require(item["input"])
        if state["version"]!=0 or state["operations"] or state.get("pending") or state["initial_npz"]!=state["current_npz"] or Path(state["initial_npz"])!=original_npz:
            raise ValueError("expect_unique_original_untouched_state")
        archive_state=archive/(name+"_session_before_c02.json")
        shutil.copyfile(statefile,archive_state)
        owned_input=statefile.parent/"input.npz"
        if not owned_input.exists():
            shutil.copyfile(original_npz,owned_input)
        if owned_input.read_bytes()!=original_npz.read_bytes():
            raise ValueError("copy_must_be_byte_identical")
        state.update(initial_npz=str(owned_input),current_npz=str(owned_input))
        write(statefile,state)
        item["initial_state"]=absolute_identity(statefile)
        file=absolute_identity(owned_input)
        item["files"].append(file)
        inputs["files"].append(file)
        affected.append(dict(cell_id=name,old_session_state=identity(archive_state),new_session_state=item["initial_state"],
            source_packet=absolute_identity(original_npz),bound_session_copy=file,identical_bytes=True))
    write("CONSUMER_INPUT_FREEZE.json",inputs)
    manifest=identity(HERE/"CONSUMER_INPUT_FREEZE.json")
    files=[]
    for row in freeze["files"]:
        if Path(row["path"]).name=="CONSUMER_INPUT_FREEZE.json":
            files.append(manifest)
        else:
            files.append(row)
    files += [item["bound_session_copy"]for item in affected]
    freeze.update(files=files,revised_epoch=time.time(),original_release=identity(original),original_consumer_input_manifest=identity(original_manifest),
        revision="Only seven unstarted same-cell NPZ bindings. Preserve all common tool source and public model prompt/task/images. c01 is terminal and not replayed.")
    write("EXECUTION_FREEZE.json",freeze)
    write(audit,dict(cycle_id=freeze["cycle_id"],status="pass",affected=affected,c01=identity(cell_one/"FINAL_DECISION.json"),
        original_release=freeze["original_release"],revised_release=identity(HERE/"EXECUTION_FREEZE.json"),new_model_consumers=0,
        reason="A same-cell packet was outside the narrower session-owned folder expected by the frozen bridge. Byte-identical copy matches the validated synthetic layout."))
    print(dict(corrected_unstarted=len(affected),first_retained=True,source_bytes_preserved=True))


if __name__=="__main__":
    main()
