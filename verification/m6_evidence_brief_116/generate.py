"""New 116 controls. Reuse the existing background factory and capture process."""
from pathlib import Path
import math
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_surface_numbers_115"))
import generate as factory115

# Same analytic carrier in every copy. Separate patches stress displacement
# at the primary versus a neighbour entirely outside its incident triangles.
SHAPES = {
    "current": (-1.17, 1.8, 8.6, 0.),
    "target": (0., 1.8, 8.6, 0.),
    "deeper": (-2.34, 1.8, 8.6, 0.),
    "edge": (-.85, 7.35, 4.4, 0.),
    "mild": (-.16, 1.8, 8.6, 0.),
    "blocked": (-1.17, 1.8, 8.6, 7.),
    "back": (0., 1.8, 8.6, -7.),
    "clear": (-1.17, 1.8, 8.6, -7.),
    "old_blocked": (0., 1.8, 8.6, 7.),
}

_mesh = factory115.graph


def graph(shape):
    height, centre, width, blocker = shape
    vertices, faces = _mesh((0., blocker))
    for i, (x, y, _) in enumerate(vertices[:63 * 57]):
        a, b = 1000 * x, 1000 * y
        carrier = .038*a - .052*b + .0014*a*b - .00072*b*b + .07*math.sin(a/6.4 + b/11)
        r2 = ((a-centre)/width)**2 + ((b-.66)/7.6)**2
        vertices[i] = (x, y, .001 * (carrier + height*max(0., 1.-r2)**3))
    return vertices, faces


if __name__ == "__main__":
    directory, key = sys.argv[sys.argv.index("--")+1:]
    factory115.graph = graph
    factory115.FIXTURES = SHAPES
    factory115.main(Path(directory), key)
