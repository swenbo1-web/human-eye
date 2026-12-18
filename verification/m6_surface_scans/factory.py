"""Factory-generated research sources only, under an operator's dedicated output root."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import AMB, GEN, need, pin, read, save, verify, HERE
from shape import generator


if __name__ == "__main__":
    import bpy
    need(not bpy.data.filepath, "expected factory settings")
    source, key = sys.argv[sys.argv.index("--")+1:]
    folder = Path(source)
    plan = folder/"BUILD_PLAN.json"
    need(pin(plan)["sha256"] == key)
    data = read(plan)
    need(verify(data["factory"]) == Path(__file__).resolve() and verify(data["formula"]) == HERE/"shape.py")
    sys.path[:0] = [str(GEN), str(AMB)]
    import generate
    graph, metadata = generator(data)
    save(folder/"SCOPE.json", metadata)
    generate.graph = graph
    generate.FIXTURES = {v:v for v in data["shapes"]}
    generate.main(folder, key)
