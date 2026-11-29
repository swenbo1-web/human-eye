"""Reproduce missing GUI dependency and prove isolated stock RNA transport bootstrap."""
from importlib.util import find_spec
from pathlib import Path
import json
import sys
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as src
import owned_blender_peer as new


def main():
    tag, manifest, output=sys.argv[1:]
    out=Path(output).resolve()
    out.mkdir(parents=True,exist_ok=False)
    pin=src.pin(manifest)
    custody=src.read(manifest)
    root=Path(custody['installation']['path']).resolve(strict=True)
    assert find_spec('PIL') is None
    layer=SimpleNamespace()
    sys.modules['bpy']=SimpleNamespace(context=SimpleNamespace(scene=SimpleNamespace(view_layers=[layer]),view_layer=layer))
    if tag=='original':
        # Exact sequence used by the original, failed owned peer.
        src.pinned_stock_host({'baseline_custody':pin})
        sys.path.insert(0,str(root))
        try:
            from human_eye_plugin.blender_mcp_host import BlenderMCPHost
        except ModuleNotFoundError as exc:
            assert exc.name=='PIL'
            src.save(out/'RESULT.json',{'passed':True,'intent':'reproduce_original_missing_dependency','missing_module':exc.name,
                    'blender_background_started':0,'python':src.pin(sys.executable),'source':pin})
            return
        raise ValueError('original_missing_pillow_not_reproduced')
    assert tag=='recovery'
    host,template,prefix=new.checked_native_interfaces(pin)
    t=template(root,port=1)
    sample=t._observation_code('capture',{},'a'*32)
    req=new.exact_stock_request(sample,t)
    wrong=sample+'\nprint(1)'
    try:
        new.exact_stock_request(wrong,t)
    except ValueError as exc:
        assert str(exc)=='altered_stock_read_template'
    else:
        raise ValueError('corrupted_stock_read_template_was_accepted')
    modules={key:src.pin(module.__file__) for key,module in tuple(sys.modules.items())
             if key.startswith('human_eye_plugin.') and getattr(module,'__file__',None)}
    assert all(Path(m['path']).is_relative_to(root) for m in modules.values())
    wanted={entry['path']:entry['sha256'] for entry in custody['source_manifest']}
    assert all(wanted[Path(m['path']).relative_to(root).as_posix()]==m['sha256'] for m in modules.values())
    src.save(out/'RESULT.json',{'passed':True,'usable_without_PIL':find_spec('PIL') is None,
        'python':src.pin(sys.executable),'source':pin,'loaded_validated_modules':modules,
        'stock_rna_module':type(host).__module__,'prefix':prefix,'template_test':req,'modified_template_rejected':True,
        'blender_background_started':0,'mocked_RNA':'import_only'})
if __name__=='__main__':
    main()

