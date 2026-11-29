"""Upstream's lid with a relief cut into one screw boss (SPEC.md O10).

    kicad-python notch_lid.py [OUT.3mf]   # default: 3D models/Case/Top_relief.3mf

Upstream's lid boss at lid (33, 34), which is the board hole at (155, 100),
reaches D9's pad-2 corner within the bottom 0.3 mm, where solder stands (its
tip is chamfered; enclosure.py measures the boss's own sections). D9 can't move: that would put pad 1
into CAMERA_N. This cuts a flat on that boss's D9 side, at the tip only:
- the face is 2.9 mm from the boss axis (radius 3.5 elsewhere), along lid +x,
  which is board -x, toward D9;
- the cut is 0.7 mm tall, from the tip up.

That leaves 0.5 mm between the boss and D9's pad. The wall left beside the
Ø3.4 bore is 1.2 mm thick, and the boss still clamps the board round about
3/4 of its ring.

board/checks/enclosure.py then checks the relieved lid with no exception for
D9. Every other mesh in the file is written unchanged.
Upstream's Top.3mf (an Orca project, with its print settings) is kept beside
the new file. Top_relief.3mf holds the geometry only: slice it with the same
settings as Top.3mf.
"""

import os
import sys
import zipfile

import numpy as np
from manifold3d import Manifold, Mesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "checks"))
import m3f  # noqa: E402

CASE = os.path.join(HERE, "..", "..", "3D models", "Case")
BOSS = (33.0, 34.0)       # lid frame, mm (measured by enclosure.py)
FACE = 2.9                # mm from the boss axis, toward lid +x
HEIGHT = 0.7              # mm up from the boss tip
TIP = -16.3               # the boss tip, lid z (measured by enclosure.py)


def manifold(ws, tris):
    return Manifold(Mesh(vert_properties=np.array(ws, dtype=np.float32), tri_verts=np.array(tris, dtype=np.uint32)))


def write_3mf(path, meshes):
    """Minimal 3MF (core spec): one object per mesh, all at identity."""
    objs, items = [], []
    for i, (name, ws, tris) in enumerate(meshes, start=1):
        v = "".join(f'<vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>' for x, y, z in ws)
        t = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in tris)
        objs.append(f'<object id="{i}" name="{name}" type="model"><mesh><vertices>{v}</vertices><triangles>{t}</triangles></mesh></object>')
        items.append(f'<item objectid="{i}"/>')
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<resources>{"".join(objs)}</resources><build>{"".join(items)}</build></model>')
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                               '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
        "3D/3dmodel.model": model,
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            zi = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, text)


def main(path=os.path.join(CASE, "Top_relief.3mf")):
    meshes = m3f.load(os.path.join(CASE, "Top.3mf"))
    body = max(range(len(meshes)), key=lambda i: len(meshes[i][2]))  # the lid itself; the rest is embossed text
    name, ws, tris = meshes[body]
    lid = manifold(ws, tris)
    assert lid.status().name == "NoError", lid.status()
    cut = Manifold.cube([3.0, 9.0, HEIGHT + 0.5]).translate([BOSS[0] + FACE, BOSS[1] - 4.5, TIP - 0.5])
    out = lid - cut
    m = out.to_mesh()
    removed = lid.volume() - out.volume()
    assert 0.5 < removed < 5.0, f"relief removed {removed:.2f} mm3: not the sliver intended"
    meshes[body] = (name, [tuple(map(float, v[:3])) for v in m.vert_properties], [tuple(map(int, t)) for t in m.tri_verts])
    write_3mf(path, meshes)
    print(f"{path}: {removed:.2f} mm3 removed from the boss at {BOSS}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
