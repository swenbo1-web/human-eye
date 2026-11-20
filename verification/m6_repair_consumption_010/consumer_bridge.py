"""Neutral, matched model-facing tools for actual isolated Blender sessions."""

import argparse
import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
from background import run_job
from png_neutral import neutral_png
from python_executor import execute, legacy
from session_api import load_state, save_readback, submit_edit, validate_payload

import numpy as np

ROOT = HERE / "private"
ROLES = ("reference_view1", "reference_view2", "current_view1", "current_view2")
CAMERA_KEYS = ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3",
               "world_to_image_offset", "pixel_convention")
ID = re.compile(r"p[0-9a-f]{32}")
OP = re.compile(r"[A-Za-z0-9_-]{1,64}")


class PublicError(ValueError):
    """A stable and intentionally public tool usage diagnostic."""


def tool(name, description, properties=None, required=()):
    return dict(name=name, description=description, inputSchema=dict(type="object",
        properties=properties or {}, required=list(required), additionalProperties=False))


def schemas(route):
    ref = dict(type="string", pattern=r"^p[0-9a-f]{32}$")
    flag = dict(type="boolean")
    tools = [
        tool("images", "View the two reference and two current fit-view images with matching camera projection. After submission, the current images come from the saved model."),
        tool("execute_python", "Run bounded numerical Python with NumPy/SciPy. V and V0 are current and initial world coordinates, faces are triangles, F_ids and I_ids are the observation and editable source IDs. read_image_pixels(role) returns uint8 RGB. image_cameras gives the projection. save_edit(ids, values, mode='displacements_world' or 'positions_world') returns a payload ID and version. Only submit_edit changes the saved model.",
             dict(code=dict(type="string")), ("code",)),
        tool("render_candidate", "Use Blender to render the two matched fit views from a temporary copy of the current mesh. Supply a current-version payload ID to render a proposed edit without submitting it. Without a payload ID, render the saved current model.",
             dict(payload_id=ref)),
        tool("submit_edit", "Apply an editable sparse payload and save an independent version with actual disk readback. To save an exact zero edit, provide zero=true instead of a payload ID. Use the observed version and a unique operation_id. Query state if the save receipt is uncertain.",
             dict(payload_id=ref, zero=flag, expected_version=dict(type="integer"), operation_id=dict(type="string")),
             ("operation_id", "expected_version")),
        tool("state", "Read the current version, recorded operations, and saved technical status."),
        tool("save_readback", "Independently reopen the current saved Blender model and return actual technical feedback. Use submit_edit to create a new saved version."),
    ]
    if route == "P":
        tools += [tool("suggestion", "Calculate an optional sparse proposal from the two fit views on the current version. This does not edit the saved model. Supply include_rows=true to inspect the source IDs and world displacement values. A proposal ID can be previewed or submitted using the common tools.",
            dict(include_rows=flag))]
    return tools


def file(path):
    path = Path(path).resolve()
    return dict(identity(path), path=str(path))


def bound(row):
    path = (HERE / row["path"]).resolve()
    observed = file(path)
    if any(observed[key] != row[key] for key in ("bytes","sha256")):
        raise ValueError("bound_artifact_changed")
    return path


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",",":")).encode()).hexdigest()


def require_args(arguments, allowed, required=()):
    if not isinstance(arguments, dict) or not set(required) <= set(arguments) <= set(allowed):
        raise PublicError("invalid_arguments")


def compact_state(result):
    output = {key: result[key] for key in ("version","status","operation_id","independently_reopened",
              "idempotent_receipt","native_vertex_assignments","zero_rows_skipped") if key in result}
    if "quality" in result:
        q = result["quality"]
        output["technical"] = dict(status=q["status"], failed_checks=[name for name,ok in q.get("checks",{}).items() if ok is False],
            actual_changed_vertices=q.get("displacement",{}).get("changed_vertices"))
    return output


def png_row(path, role, camera):
    raw = Path(path).read_bytes()
    if raw != neutral_png(raw):
        raise ValueError("image_metadata_not_neutral")
    width,height = struct.unpack(">II",raw[16:24])
    if list((width,height))!=camera["specification"]["resolution"]:
        raise ValueError("matched_image_resolution_mismatch")
    return dict(file(path),role=role,camera=camera,width=width,height=height,mimeType="image/png")


def public_row(row):
    return {key: row[key] for key in ("role","camera","width","height","mimeType","bytes","sha256")}


def image_blocks(rows, delivery, version):
    safe = [public_row(row) for row in rows]
    result = dict(images=safe, delivery_kind=delivery, version=version, transport="native_MCP_ImageContent")
    blocks = []
    for row in rows:
        data = bound(row).read_bytes()
        if neutral_png(data) != data:
            raise ValueError("non_neutral_png")
        blocks.append(dict(type="image",data=base64.b64encode(data).decode("ascii"),mimeType="image/png"))
    return result, blocks


def verify_image_response(directory):
    result = read(Path(directory) / "COMPLETE_RESULT.json")
    private = read(Path(directory) / "PRIVATE_RESULT.json")
    response = read(Path(directory) / "RESPONSE.json")["content"]
    if not result.get("images"):
        return None
    if len(response) != len(result["images"])+1 or json.loads(response[0]["text"])!=result:
        raise ValueError("image_block_manifest_mismatch")
    for block, wanted, actual in zip(response[1:], result["images"], private["images"]):
        data = base64.b64decode(block["data"],validate=True)
        if block["mimeType"]!="image/png" or public_row(actual)!=wanted or data!=bound(actual).read_bytes() or neutral_png(data)!=data:
            raise ValueError("delivered_image_identity_mismatch")
    return dict(count=len(result["images"]),version=result["version"],delivery_kind=result["delivery_kind"])


class Bridge:
    def __init__(self, options):
        self.options=options
        self.cell=options.cell.resolve()
        if self.cell.parent != ROOT / "consumer_cases" or not re.fullmatch(r"(?:c[0-9]{2}|x[0-9]{2})",self.cell.name):
            raise ValueError("invalid_neutral_cell_binding")
        self.session=ROOT/"sessions"/self.cell.name
        self.audit=options.audit.resolve()
        if not self.audit.is_relative_to(ROOT):
            raise ValueError("audit_outside_owned_batch")
        self.audit.mkdir(parents=True,exist_ok=False)
        self.started=time.perf_counter()
        self.calls=[]
        self.suggested=None
        self.suggestion_runs={}
        self.registry={}
        self.payloads=self.session/"payloads"
        self.payloads.mkdir(exist_ok=True)
        self.tools=schemas(options.route)
        self.task=read(self.cell/"task.json")
        self.views=self.task["views"]
        if [row["name"] for row in self.views] != ["view1","view2"]:
            raise ValueError("unexpected_fit_views")
        by_role={row["role"]:row for row in self.task["images"]}
        if len(self.task["images"])!=4 or set(by_role)!=set(ROLES):
            raise ValueError("four_bound_fit_images_required")
        self.initial=[]
        for role in ROLES:
            source=by_role[role]
            path=(self.cell/source["path"]).resolve()
            if not path.is_relative_to(self.cell):
                raise ValueError("input_outside_cell")
            row=png_row(path,role,source["camera"])
            index=int(role[-1])-1
            if source["camera"]["specification"]!=self.views[index] or any(source[key]!=row[key] for key in ("bytes","sha256")):
                raise ValueError("initial_image_binding_mismatch")
            self.initial.append(row)
        if any(self.initial[i]["camera"]!=self.initial[i+2]["camera"] for i in range(2)):
            raise ValueError("reference_and_current_cameras_differ")
        self.public_task=dict(ell=self.task["ell"], unit=self.task.get("unit","source_native"),
            views=self.views, images=[public_row(row) for row in self.initial])
        self.initial_hashes=[file(self.cell/name) for name in ("task.json","input.npz")]

    def state(self):
        state=load_state(self.session)
        for key in ("current_blend","current_npz","initial_npz","source_spec"):
            if not (HERE / state[key]).resolve().is_relative_to(self.session):
                raise ValueError("session_state_artifact_outside_cell")
        return state

    def register(self, ident, version, kind, expected=None):
        if not isinstance(ident,str) or not ID.fullmatch(ident):
            raise PublicError("unknown_payload")
        value=file(self.payloads/(ident+".npz"))
        if expected is not None and value["sha256"]!=expected["sha256"]:
            raise ValueError("registered_payload_bytes_changed")
        record=dict(payload_id=ident,observed_version=version,origin=kind,file=value)
        if ident in self.registry and self.registry[ident]!=record:
            raise ValueError("registered_payload_rebound")
        self.registry[ident]=record
        return record

    def lookup(self, ident, version=None):
        if not isinstance(ident,str) or ident not in self.registry:
            raise PublicError("unknown_payload")
        record=self.registry[ident]
        if version is not None and record["observed_version"]!=version:
            raise PublicError("stale_payload")
        return bound(record["file"])

    def snapshot(self, state, image_rows):
        version=state["version"]
        started,cpu=time.perf_counter(),time.process_time()
        folder=self.session/"snapshots"/("v"+str(version))
        descriptor_path=folder/"manifest.json"
        current=file(state["current_npz"])
        initial=file(state["initial_npz"])
        sources=[current,initial]
        if descriptor_path.exists():
            descriptor=read(descriptor_path)
            if descriptor["binding"]["sources"]!=sources:
                raise ValueError("snapshot_input_changed")
            bound(descriptor)
            hit=True
        else:
            with np.load(current["path"],allow_pickle=False) as now,np.load(initial["path"],allow_pickle=False) as first:
                data=dict(vertices=now["vertices_world"],initial_vertices=first["vertices_world"],faces=now["faces"],
                    source_ids=now["source_ids"],F_ids=first["F_source_ids"],I_ids=first["I_ids"],
                    protected_ids=first["protected_ids"],B0=first["B0_ids"],B1=first["B1_ids"],
                    matrix_world=now["matrix_world"],local_edges=first["local_edges"])
                for key in ("normals","n0"):
                    if key in now:
                        data[key]=now[key]
            if not np.array_equal(data["source_ids"],np.arange(len(data["vertices"]))):
                raise ValueError("source_order_changed")
            binding=dict(version=version,session_key=hashlib.sha256(str(self.session).casefold().encode()).hexdigest(),sources=sources,
                schema={key:dict(dtype=str(value.dtype),shape=list(value.shape)) for key,value in data.items()})
            folder.mkdir(parents=True,exist_ok=True)
            packet=folder/"geometry.npz"
            np.savez(packet,**data)
            descriptor=dict(file(packet),binding=binding,cache_key=digest(binding))
            write(descriptor_path,descriptor)
            hit=False
        return dict(version=version,array_packet=descriptor,image_inputs=image_rows,
            snapshot_cost=dict(cache_hit=hit,wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,
                packet_bytes=descriptor["bytes"]))

    def render(self, state, payload=None):
        began=time.perf_counter()
        saved=file(state["current_blend"])
        spec=read(state["source_spec"])
        version=state["version"]
        binding=dict(version=version,saved=saved,views=self.views,payload=file(payload) if payload else None)
        key=digest(binding)[:24]
        root=self.session/"preview"/key
        manifest=root/"manifest.json"
        if manifest.exists():
            prior=read(manifest)
            if prior["binding"]!=binding:
                raise ValueError("preview_binding_changed")
            for row in prior["images"]:
                bound(row)
            return prior["images"],dict(cache_hit=True,render_invoked=False,wall_s=time.perf_counter()-began,
                manifest=file(manifest))
        attempt=sum(p.is_dir() for p in root.glob("attempt*"))
        out=root/("attempt"+str(attempt).zfill(2))
        out.mkdir(parents=True,exist_ok=False)
        scope=dict(object_name=spec["object_name"], source_original=state["source_spec"],base_npz=state["initial_npz"])
        edit=None
        if payload:
            validate_payload(state,payload)
            model=out/"preview.blend"
            edit_label="pvw"+key+str(attempt)
            edit=run_job("blender_edit.py",dict(scope,current_blend=saved["path"],output_blend=str(model),
                edit_payload=str(payload),expected_input_sha256=saved["sha256"],allowed_ids_path=state["initial_npz"],
                operation_id="preview"),edit_label)
            render_saved=file(model)
        else:
            render_saved=saved
        render_label="pvr"+key+str(attempt)
        run=run_job("blender_render.py",dict(scope,current_blend=render_saved["path"],
            expected_input_sha256=render_saved["sha256"],output_dir=str(out/"raw"),views=self.views),render_label)
        receipt=run["receipt"]
        if receipt["status"]!="rendered_actual_saved_full_character" or receipt["current_blend"]["sha256"]!=render_saved["sha256"] or receipt["scene_changes_saved"]:
            raise ValueError("preview_actual_saved_binding_mismatch")
        rows=[]
        for view,initial in zip(receipt["views"],self.initial[2:]):
            camera={name:view[name] for name in CAMERA_KEYS}
            if camera!=initial["camera"]:
                raise ValueError("preview_camera_changed")
            destination=out/(view["specification"]["name"]+".png")
            destination.write_bytes(neutral_png(bound(view["image"]).read_bytes()))
            rows.append(png_row(destination,initial["role"],camera))
        if len(rows)!=2:
            raise ValueError("two_preview_views_required")
        prior=dict(binding=binding,images=rows,edit_run=edit,render_run=run,source_before_unchanged=file(saved["path"])==saved)
        if not prior["source_before_unchanged"]:
            raise ValueError("preview_modified_saved_state")
        write(manifest,prior)
        return rows,dict(cache_hit=False,render_invoked=True,wall_s=time.perf_counter()-began,manifest=file(manifest),
            render_receipt=file(run["receipt_path"]),owns_temporary_candidate=payload is not None)

    def fit_images(self,state):
        if state["version"]==0:
            return self.initial,dict(cache_hit=True,render_invoked=False)
        rows,cost=self.render(state)
        return self.initial[:2]+rows,cost

    def suggestion(self, state, rows):
        version=state["version"]
        if version not in self.suggestion_runs:
            from suggestion import propose
            computed=propose(self.session,state)
            source=(HERE/computed["payload_path"]).resolve()
            if not source.is_relative_to(ROOT):
                raise ValueError("suggestion_output_outside_batch")
            ident="p"+uuid.uuid4().hex
            (self.payloads/(ident+".npz")).write_bytes(source.read_bytes())
            record=self.register(ident,state["version"],"suggestion",file(source))
            validate_payload(state,bound(record["file"]))
            facts={key:value for key,value in computed.get("facts",{}).items()
                if type(value) in (int,float,bool) or value is None}
            facts["scope"]="Current fit views and current editable mesh only."
            self.suggestion_runs[version]=dict(payload=record,computed=computed,facts=facts)
            reused=False
        else:
            reused=True
        item=self.suggestion_runs[version]
        self.suggested=item
        public=dict(payload_id=item["payload"]["payload_id"],observed_version=state["version"],facts=item["facts"],reused=reused)
        if rows:
            with np.load(self.lookup(public["payload_id"],version),allow_pickle=False) as data:
                public.update(source_ids=data["source_ids"].tolist(),displacements_world=data["displacements_world"].tolist())
        return public,dict(payload=item["payload"],computed=item["computed"],reused=reused)

    def zero_payload(self, state, operation_id, expected_version):
        key=hashlib.sha256((str(expected_version)+":"+operation_id).encode()).hexdigest()[:32]
        ident="p"+key
        if ident not in self.registry:
            with np.load(state["initial_npz"],allow_pickle=False) as data:
                vertex=int(data["I_ids"].min())
            np.savez_compressed(self.payloads/(ident+".npz"),source_ids=np.array([vertex],dtype=np.int64),
                displacements_world=np.zeros((1,3),dtype=np.float64))
            self.register(ident,expected_version,"explicit_zero")
        return ident

    def dispatch(self,name,args,folder,record):
        if name not in {item["name"] for item in self.tools}:
            raise PublicError("tool_unavailable")
        state=self.state()
        version=state["version"]
        if name=="images":
            require_args(args,())
            rows,cost=self.fit_images(state)
            public,blocks=image_blocks(rows,"initial_fit_views" if version==0 else "saved_fit_views",version)
            record["preview"]=cost
            return public,dict(images=rows,cost=cost),blocks,False
        if name=="render_candidate":
            require_args(args,("payload_id",))
            payload=self.lookup(args["payload_id"],version) if "payload_id" in args else None
            rows,cost=self.render(state,payload)
            public,blocks=image_blocks(rows,"scratch_fit_views" if payload else "actual_saved_render",version)
            record["preview"]=cost
            return public,dict(images=rows,cost=cost,proposal=identity(payload) if payload else None),blocks,False
        if name=="execute_python":
            require_args(args,("code",),("code",))
            if not isinstance(args["code"],str) or len(args["code"])>40000:
                raise PublicError("code_string_required")
            rows,cost=self.fit_images(state)
            snapshot=self.snapshot(state,rows)
            record.update(preview=cost,snapshot=snapshot["snapshot_cost"])
            result,execution=execute(args["code"],snapshot,self.public_task,self.payloads,folder/"python",
                timeout_s=self.options.python_timeout_s,output_chars=self.options.python_output_chars)
            for created in result.get("created_payloads",[]):
                self.register(created["payload_id"],version,"model_calculation")
            record["execution_status"]=execution["status"]
            record["execution_wall_s"]=execution["wall_s"]
            public={key:result[key] for key in ("stdout","stderr","created_payloads","observed_version","truncated") if key in result}
            for key in ("stdout","stderr"):
                if key in public:
                    public[key]=re.sub(r"(?:[A-Za-z]:[/\\]|\\\\)\S+", "[isolated path]",public[key])
            error=result.get("error") is not None
            if error:
                public.update(error="numeric_execution_failed",error_kind=result["error"]["type"])
            return public,execution,[],error
        if name=="submit_edit":
            require_args(args,("payload_id","zero","expected_version","operation_id"),("expected_version","operation_id"))
            op,expected=args["operation_id"],args["expected_version"]
            if not isinstance(op,str) or not OP.fullmatch(op) or type(expected) is not int:
                raise PublicError("invalid_operation_or_version")
            if ("payload_id" in args)==(args.get("zero") is True) or "zero" in args and type(args["zero"]) is not bool:
                raise PublicError("provide_payload_or_exact_zero")
            ident=args.get("payload_id") or self.zero_payload(state,op,expected)
            payload=self.lookup(ident,expected)
            result=submit_edit(self.session,payload,expected,op)
            record.update(payload_id=ident,payload_origin=self.registry[ident]["origin"],operation_id=op)
            return compact_state(result),dict(operation=result,payload=self.registry[ident]),[],result["status"]!="saved_and_independently_read"
        if name=="state":
            require_args(args,())
            result=dict(version=version,pending=bool(state.get("pending")),operations=[compact_state(op) for op in state["operations"]])
            return result,state,[],False
        if name=="save_readback":
            require_args(args,())
            result=save_readback(self.session)
            return compact_state(result),result,[],False
        require_args(args,("include_rows",))
        if "include_rows" in args and type(args["include_rows"]) is not bool:
            raise PublicError("boolean_include_rows_expected")
        public,private=self.suggestion(state,args.get("include_rows",False))
        record["proposal"]=dict(reused=private["reused"],payload_id=public["payload_id"],origin="suggestion")
        return public,private,[],False

    def call(self,params):
        started,cpu=time.perf_counter(),time.process_time()
        index=len(self.calls)+1
        folder=self.audit/("tool_"+str(index).zfill(2))
        folder.mkdir(exist_ok=False)
        write(folder/"REQUEST.json",params)
        name,args=params.get("name"),params.get("arguments",{})
        record=dict(index=index,name=name,status="running")
        try:
            if index>self.options.max_tool_calls:
                raise PublicError("fixed_tool_call_budget_exhausted")
            with contextlib.redirect_stdout(sys.stderr):
                payload,private,blocks,error=self.dispatch(name,args,folder,record)
            write(folder/"PRIVATE_RESULT.json",private)
            record["status"]="tool_error" if error else "completed"
        except PublicError as exc:
            payload,blocks,error=dict(error=str(exc)),[],True
            record["status"]="rejected"
        except Exception as exc:
            write(folder/"PRIVATE_ERROR.json",dict(type=type(exc).__name__,message=str(exc)))
            payload,blocks,error=dict(error="tool_execution_failed",follow_up="Query state if a saved version is uncertain."),[],True
            record["status"]="failed"
        write(folder/"COMPLETE_RESULT.json",payload)
        complete=json.dumps(payload,ensure_ascii=True,allow_nan=False,separators=(",",":"))
        result=dict(content=[dict(type="text",text=complete),*blocks],isError=error)
        record.update(wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,
            public_text_UTF8_bytes=len(complete.encode()),public_image_count=len(blocks),
            public_image_bytes=sum(row["bytes"] for row in payload.get("images",[])),
            image_delivery_kind=payload.get("delivery_kind"),image_version=payload.get("version"),
            image_base64_bytes=sum(len(block["data"]) for block in blocks),truncated=payload.get("truncated",False))
        self.calls.append(record)
        write(folder/"RESPONSE.json",result)
        write(folder/"COST.json",record)
        self.save(False)
        return result

    def save(self,closed):
        state_path=self.session/"session.json"
        observed=read(state_path) if state_path.exists() else None
        after=[file(Path(row["path"])) for row in self.initial_hashes]
        write(self.audit/"BRIDGE_RESULT.json",dict(cell=self.cell.name,route=self.options.route,closed=closed,
            calls=self.calls,session=str(self.session),actual_state=observed,
            process_id=os.getpid(),process_metrics=legacy.lifetime_metrics(),
            image_inputs=self.initial,images_unchanged=all(file(Path(row["path"]))["sha256"]==row["sha256"] for row in self.initial),
            source_unchanged=self.initial_hashes==after,suggested=self.suggested,suggestion_runs=list(self.suggestion_runs.values()),payload_registry=list(self.registry.values()),
            initial_input_identities_before=self.initial_hashes,initial_input_identities_after=after,wall_s=time.perf_counter()-self.started,
            scope="Neutral per-cell JSON-RPC. Fresh numerical worker, inherited AST/import gates and CPython file access allowlist; no OS sandbox certification."))

    def serve(self):
        try:
            for raw in sys.stdin.buffer:
                request=json.loads(raw)
                ident, method=request.get("id"),request.get("method")
                if ident is None:
                    continue
                if method=="initialize":
                    result=dict(protocolVersion=request.get("params",{}).get("protocolVersion","2024-11-05"),
                        capabilities=dict(tools=dict(listChanged=False)),serverInfo=dict(name="task_geometry",version="1"))
                elif method=="tools/list":
                    result=dict(tools=self.tools)
                elif method=="tools/call":
                    result=self.call(request.get("params",{}))
                elif method=="ping":
                    result={}
                else:
                    sys.stdout.write(json.dumps(dict(jsonrpc="2.0",id=ident,error=dict(code=-32601,message="method_unavailable")))+"\n")
                    sys.stdout.flush()
                    continue
                line=json.dumps(dict(jsonrpc="2.0",id=ident,result=result),ensure_ascii=True,allow_nan=False)+"\n"
                if method=="tools/call":
                    self.calls[-1]["stdio_response_UTF8_bytes"]=len(line.encode())
                    write(self.audit/("tool_"+str(self.calls[-1]["index"]).zfill(2))/"COST.json",self.calls[-1])
                    self.save(False)
                sys.stdout.write(line)
                sys.stdout.flush()
        finally:
            self.save(True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cell",required=True,type=Path)
    parser.add_argument("--route",required=True,choices=("N","P"))
    parser.add_argument("--audit",required=True,type=Path)
    parser.add_argument("--max-tool-calls",default=12,type=int)
    parser.add_argument("--python-timeout-s",default=45,type=float)
    parser.add_argument("--python-output-chars",default=5000,type=int)
    Bridge(parser.parse_args()).serve()


if __name__=="__main__":
    main()
