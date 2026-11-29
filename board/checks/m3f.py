"""Minimal 3MF reader: world-space triangle meshes per build item (stdlib only)."""
import zipfile, xml.etree.ElementTree as ET
NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02",
      "p": "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"}
P = "{%s}path" % NS["p"]

def mat(s):
    if not s: return [1,0,0, 0,1,0, 0,0,1, 0,0,0]
    return [float(v) for v in s.split()]

def mul(a, b):  # 3MF 4x3 row-vector matrices (v' = v*M): the result applies a, then b
    r = [0.0]*12
    for i in range(3):
        for j in range(3):
            r[i*3+j] = sum(a[i*3+k]*b[k*3+j] for k in range(3))
    for j in range(3):
        r[9+j] = sum(a[9+k]*b[k*3+j] for k in range(3)) + b[9+j]
    return r

def apply(m, v):
    x, y, z = v
    return (x*m[0]+y*m[3]+z*m[6]+m[9], x*m[1]+y*m[4]+z*m[7]+m[10], x*m[2]+y*m[5]+z*m[8]+m[11])

def load(path):
    z = zipfile.ZipFile(path)
    docs = {}
    def doc(name):
        name = name.lstrip("/")
        if name not in docs:
            docs[name] = ET.fromstring(z.read(name))
        return docs[name]
    root_name = next(n for n in z.namelist() if n.endswith("3dmodel.model") and n.count("/") == 1)
    def objects(name):
        return {o.get("id"): o for o in doc(name).iter("{%s}object" % NS["m"])}
    out = []
    def walk(name, oid, m, label):
        o = objects(name)[oid]
        mesh = o.find("m:mesh", NS)
        if mesh is not None:
            vs = [(float(v.get("x")), float(v.get("y")), float(v.get("z"))) for v in mesh.find("m:vertices", NS)]
            ws = [apply(m, v) for v in vs]
            tris = [(int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))) for t in mesh.find("m:triangles", NS)]
            out.append((label or o.get("name") or oid, ws, tris))
        comps = o.find("m:components", NS)
        if comps is not None:
            for c in comps:
                walk(c.get(P) or name, c.get("objectid"), mul(mat(c.get("transform")), m), label or o.get("name"))
    for it in doc(root_name).find("m:build", NS):
        walk(it.get(P) or root_name, it.get("objectid"), mat(it.get("transform")), None)
    return out


def section(meshes, axis, level):
    """Segments where the plane axis=level cuts the meshes, in the other two axes."""
    h = "xyz".index(axis)
    u, w = [i for i in range(3) if i != h]
    segs = []
    for _, ws, tris in meshes:
        for t in tris:
            p = [ws[i] for i in t]
            cut = []
            for a, b in ((0, 1), (1, 2), (2, 0)):
                if (p[a][h] - level) * (p[b][h] - level) < 0:
                    s = (level - p[a][h]) / (p[b][h] - p[a][h])
                    cut.append((p[a][u] + s * (p[b][u] - p[a][u]), p[a][w] + s * (p[b][w] - p[a][w])))
            if len(cut) == 2:
                segs.append(tuple(cut))
    return segs
