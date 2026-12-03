"""Four-corner UV common subdivision for privately scoring native saved endpoints."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import fsum, isclose

import numpy as np


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class NativeFace:
    polygon: int
    row: int
    loops: tuple[int, int, int]


class NativeSurface:
    """User data stays native. Both triangulations refer to original polygon loops."""

    def __init__(self, arrays):
        self.world = np.asarray(arrays["world"])
        self.triangles = np.asarray(arrays["triangles"])
        self.triangle_loops = np.asarray(arrays["triangle_loops"])
        self.polygons = np.asarray(arrays["polygons"])
        self.loop_vertices = np.asarray(arrays["loop_vertices"])
        self.loop_uvs = np.asarray(arrays["loop_uvs"])
        self.loop_start = np.asarray(arrays["polygon_loop_start"])
        self.loop_count = np.asarray(arrays["polygon_loop_count"])
        self.material = np.asarray(arrays["polygon_material"])
        self.matrix = np.asarray(arrays["matrix"])
        require(self.world.ndim == 2 and self.world.shape[1] == 3 and self.world.dtype.kind == "f"
                and np.isfinite(self.world).all() and len(self.world) > 0
                and self.triangles.shape == self.triangle_loops.shape == (len(self.polygons),3)
                and self.polygons.ndim == 1 and len(self.polygons) > 0
                and self.loop_uvs.shape == (len(self.loop_vertices),2)
                and self.loop_uvs.dtype.kind == "f"
                and self.loop_start.shape == self.loop_count.shape == self.material.shape
                and self.loop_count.ndim == 1 and self.loop_vertices.ndim == 1
                and self.matrix.shape == (4,4) and np.isfinite(self.matrix).all()
                and all(array.dtype.kind in "iu" for array in (self.triangles,self.triangle_loops,self.polygons,
                     self.loop_vertices,self.loop_start,self.loop_count,self.material)),
                "Native vertex, loop, polygon or transform arrays are invalid")
        require(self.loop_vertices.min() >= 0 and self.loop_vertices.max() < len(self.world)
                and self.triangle_loops.min() >= 0 and self.triangle_loops.max() < len(self.loop_vertices)
                and self.polygons.min() >= 0 and self.polygons.max() < len(self.loop_start)
                and np.all(self.loop_count >= 3) and self.loop_start[0] == 0
                and np.array_equal(self.loop_start[1:], self.loop_start[:-1]+self.loop_count[:-1])
                and int(self.loop_start[-1] + self.loop_count[-1]) == len(self.loop_vertices)
                and np.array_equal(self.triangles, self.loop_vertices[self.triangle_loops]),
                "Native triangle corners cannot be mapped back to original loops")
        p_start = self.loop_start[self.polygons, None]
        p_end = p_start + self.loop_count[self.polygons, None]
        require(np.all((self.triangle_loops >= p_start) & (self.triangle_loops < p_end))
                and np.all(np.diff(np.sort(self.triangle_loops,axis=1),axis=1) > 0),
                "A triangulated corner escaped its original polygon or repeats")
        self.by_polygon = defaultdict(list)
        self.by_triangle = {}
        for row, (poly, indices) in enumerate(zip(self.polygons, self.triangle_loops,strict=True)):
            corner = tuple(map(int,indices))
            face = NativeFace(int(poly), row, corner)
            key = face.polygon, frozenset(corner)
            require(key not in self.by_triangle, f"Repeated source face {row}")
            self.by_triangle[key] = face
            self.by_polygon[face.polygon].append(face)

    def polygon_loop_ids(self, face):
        require(0 <= face < len(self.loop_count), "Original polygon outside the source domain")
        lo = int(self.loop_start[face])
        return tuple(range(lo, lo + int(self.loop_count[face])))

    def loop_xyz(self, loops):
        return self.world[self.loop_vertices[list(loops)]].astype(np.float64, copy=False)

    def raw_face(self, row):
        require(0 <= row < len(self.polygons), "Scoring row outside actual native triangles")
        return NativeFace(int(self.polygons[row]), int(row), tuple(map(int,self.triangle_loops[row])))

    def matching_face(self, reference):
        joined = self.by_triangle.get((reference.polygon, frozenset(reference.loops)))
        if joined is None or not cyclic_equal(joined.loops, reference.loops):
            return None
        return joined


def cyclic_equal(a, b):
    return len(a) == len(b) and any(a == b[offset:] + b[:offset] for offset in range(len(b)))


def same_native_domain(a, b):
    arrays = ("loop_vertices", "loop_start", "loop_count", "material", "matrix")
    require(a.world.shape == b.world.shape and all(np.array_equal(getattr(a,key),getattr(b,key)) for key in arrays),
            "Original mesh corners, pose or layer membership changed")


def rational(values):
    return tuple(Fraction(float(value)) for value in values)


def sub(a, b):
    return tuple(x-y for x,y in zip(a,b,strict=True))


def cross(a, b):
    return a[0]*b[1] - a[1]*b[0]


def signed_triangle(a, b, c):
    return cross(sub(b,a), sub(c,a))


def area(nodes, scale=1.):
    a, b, c = np.asarray(nodes,dtype=np.float64)
    return float(np.linalg.norm(np.cross((b-a)*scale,(c-a)*scale))/2.)


def diagonal(surface, polygon, corners):
    uses = surface.by_polygon.get(polygon, [])
    expected = {frozenset((corners[i], corners[(i+1) % 4])) for i in range(4)}
    require(len(uses)==2 and {loop for face in uses for loop in face.loops} == set(corners),
            "The approved native quadrilateral was not twice triangulated on the four original loops")
    edge_overlap = tuple(sorted(set(uses[0].loops) & set(uses[1].loops)))
    require(edge_overlap in ((corners[0],corners[2]),(corners[1],corners[3])),
            "The two output triangles do not share an original opposing diagonal")
    actual_border = set()
    for face in uses:
        order = tuple(loop for loop in corners if loop in face.loops)
        require(cyclic_equal(face.loops, order), "Native triangle orientation disagrees with original loop walk")
        for left,right in zip(face.loops, face.loops[1:]+face.loops[:1],strict=True):
            edge=frozenset((left,right))
            if edge != frozenset(edge_overlap):
                actual_border.add(edge)
    require(actual_border == expected, "Native triangles do not cover the full original polygon boundary")
    return edge_overlap, uses


@dataclass(frozen=True)
class Tile:
    perimeter_loops: tuple[int,int]
    damaged_row: int


class FourCornerSplit:
    """Exact UV intersection, followed by piecewise native world interpolation."""

    def __init__(self, damaged, healthy, polygon, scale):
        same_native_domain(damaged, healthy)
        self.loop_ids = ids = damaged.polygon_loop_ids(polygon)
        require(len(ids) == 4, "Common subdivision requires exactly four original loop corners")
        self.polygon = polygon
        self.scale = scale
        self.uv_array = damaged.loop_uvs[list(ids)].copy()
        require(np.isfinite(self.uv_array).all()
                and np.array_equal(self.uv_array,healthy.loop_uvs[list(ids)]),
                "The four original loop UVs are unavailable or differ")
        self.uv = uv = tuple(map(rational,self.uv_array))
        turns = [signed_triangle(uv[i],uv[(i+1)%4],uv[(i+2)%4]) for i in range(4)]
        require(all(v > 0 for v in turns) or all(v < 0 for v in turns),
                "The original UV quad is self-crossing, concave or degenerate")
        self.orientation = 1 if turns[0] > 0 else -1
        x, y = sub(uv[2],uv[0]), sub(uv[3],uv[1])
        d = sub(uv[1],uv[0])
        determinant = cross(x,y)
        require(determinant != 0, "UV diagonals have no unique common intersection")
        t, s = cross(d,y)/determinant, cross(d,x)/determinant
        require(0<t<1 and 0<s<1,"Common split lies outside an actual diagonal")
        self.weights = {(ids[0],ids[2]):t, (ids[1],ids[3]):s}
        a = tuple(value+t*delta for value,delta in zip(uv[0],x,strict=True))
        b = tuple(value+s*delta for value,delta in zip(uv[1],y,strict=True))
        require(a==b,"Exact UV diagonal interpolation is inconsistent")
        self.intersection = a
        requested_diag, rows = diagonal(damaged,polygon,ids)
        true_diag, _ = diagonal(healthy,polygon,ids)
        require(requested_diag != true_diag,"A common split must be justified by actual different triangulations")
        self.tiles = []
        uv_twice_area = 0
        for i, left in enumerate(ids):
            j = (i+1)%4
            edge = left, ids[j]
            owner = [face for face in rows if set(edge) <= set(face.loops)]
            require(len(owner)==1,"Common tile has ambiguous original damaged triangle")
            uv_area = signed_triangle(uv[i],uv[j],self.intersection)
            require(self.orientation*uv_area > 0,"Reversed common tile winding in UV")
            uv_twice_area += uv_area
            self.tiles.append(Tile(edge, owner[0].row))
        require(uv_twice_area == sum(cross(uv[i],uv[(i+1)%4]) for i in range(4)),
                "Common split changed the original UV area")
        self.originals = {role:self.check_surface(surface) for role,surface in
                          (("damaged",damaged),("healthy",healthy))}

    def nodes(self, surface, tile):
        require(np.array_equal(self.uv_array,surface.loop_uvs[list(self.loop_ids)]),
                "Saved corner UV witness changed")
        diag, _ = diagonal(surface,self.polygon,self.loop_ids)
        a,b = surface.loop_xyz(diag)
        t = float(self.weights[diag])
        inner = (1.-t)*a+t*b
        # Preserve exact equal material coordinates, including a repeated
        # static seam across mathematically equal same-state paths.
        inner = np.where(a==b,a,inner)
        return np.vstack((surface.loop_xyz(tile.perimeter_loops),inner))

    def check_surface(self, surface):
        diag, faces = diagonal(surface,self.polygon,self.loop_ids)
        children = [area(self.nodes(surface,tile),self.scale) for tile in self.tiles]
        native = [area(surface.loop_xyz(face.loops),self.scale) for face in faces]
        require(all(v > 0 for v in (*children,*native)) and
                isclose(fsum(children),fsum(native),rel_tol=1e-8,abs_tol=1e-11),
                "Projected common split does not conserve this state's native 3D area")
        for face, parent_area in zip(faces,native,strict=True):
            contained = [child for child,tile in zip(children,self.tiles,strict=True)
                         if set(tile.perimeter_loops) <= set(face.loops)]
            require(len(contained)==2 and isclose(fsum(contained),parent_area,rel_tol=1e-8,abs_tol=1e-11),
                    "A common tile escaped its containing real native triangle")
        return {"diagonal_loop_ids":list(diag),"triangles":[face.row for face in faces],
                "native_area_mm2":fsum(native),"split_area_mm2":fsum(children),
                "tile_area_mm2":children}

    def receipt(self):
        return {"polygon":self.polygon,"native_loops":list(self.loop_ids),
                "uv_corners":[list(map(float,uv)) for uv in self.uv],
                "uv_intersection_exact":[str(value) for value in self.intersection],
                "uv_winding":self.orientation,"originals":self.originals,
                "common_perimeter_tiles":[{"edge_loops":list(cell.perimeter_loops),
                                          "from_damaged_triangle":cell.damaged_row} for cell in self.tiles]}
