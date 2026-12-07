"""Precarga el plano (edificios con altura y bares/restaurantes) de varias ciudades españolas
para Terrazas al sol, a partir de los extractos regionales de OpenStreetMap de Geofabrik.

Para cada ciudad deja en datos/<id>/ un index.json y cuadrantes t_<i>_<j>.json, y en
datos/ciudades.json la lista de ciudades con su recuadro. Necesita osmium-tool y curl.
"""
import json, math, os, re, shutil, subprocess, time

# id, nombre, región de Geofabrik, recuadro S, W, N, E (casco urbano aprox.)
CIUDADES = [
    ("sevilla", "Sevilla", "andalucia", 37.330, -6.040, 37.445, -5.895),
    ("malaga", "Málaga", "andalucia", 36.680, -4.500, 36.750, -4.350),
    ("cadiz", "Cádiz", "andalucia", 36.480, -6.310, 36.545, -6.250),
    ("granada", "Granada", "andalucia", 37.140, -3.640, 37.210, -3.560),
    ("cordoba", "Córdoba", "andalucia", 37.850, -4.820, 37.915, -4.730),
    ("madrid", "Madrid", "madrid", 40.330, -3.800, 40.520, -3.580),
    ("aranjuez", "Aranjuez", "madrid", 40.010, -3.640, 40.055, -3.570),
    ("barcelona", "Barcelona", "cataluna", 41.320, 2.070, 41.470, 2.230),
    ("valencia", "Valencia", "valencia", 39.420, -0.420, 39.510, -0.310),
    ("alicante", "Alicante", "valencia", 38.320, -0.530, 38.380, -0.450),
    ("bilbao", "Bilbao", "pais-vasco", 43.230, -2.980, 43.285, -2.900),
    ("san-sebastian", "San Sebastián", "pais-vasco", 43.290, -2.020, 43.330, -1.950),
    ("zaragoza", "Zaragoza", "aragon", 41.610, -0.940, 41.690, -0.840),
    ("palma", "Palma", "islas-baleares", 39.540, 2.600, 39.600, 2.700),
]
TLAT, TLON = 0.005, 0.006                        # cuadrante ~550 x 500 m
AMEN = {"restaurant", "cafe", "bar", "pub", "fast_food", "ice_cream", "biergarten"}
SPECIAL = {"church", "cathedral", "garage", "garages", "shed", "kiosk", "carport", "hut", "roof"}
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "datos")
WORK = os.path.join(ROOT, "_work")


def sh(*cmd):
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def num(v):
    m = re.search(r"\d+(\.\d+)?", str(v or "").replace(",", "."))
    return float(m.group(0)) if m else 0.0


def outers(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [p[0] for p in geom["coordinates"]]
    return []


def build_city(cid, path, S, W, N, E):
    out = os.path.join(OUT, cid)
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    tiles, nb, nv = {}, 0, 0

    def tid(la, lo):
        return f"{math.floor((la - S) / TLAT)}_{math.floor((lo - W) / TLON)}"

    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            f = json.loads(line)
            t, g = f.get("properties") or {}, f.get("geometry")
            if not g:
                continue
            fid = str(f.get("id", ""))
            osm_id = {"n": "node/", "w": "way/", "r": "relation/", "a": "way/"}.get(fid[:1], "") + fid[1:]
            if t.get("building") and g["type"] in ("Polygon", "MultiPolygon"):
                h = num(t.get("height"))
                if h and re.search(r"ft|'", str(t.get("height"))):
                    h *= 0.3048
                rec = [round(h, 1), num(t.get("building:levels")), num(t.get("roof:levels")),
                       t["building"] if t["building"] in SPECIAL else ""]
                for ring in outers(g):
                    if len(ring) < 4:
                        continue
                    pts = [(round(la * 1e5), round(lo * 1e5)) for lo, la in ring[:-1]]
                    cla = sum(p[0] for p in pts) / len(pts) / 1e5
                    clo = sum(p[1] for p in pts) / len(pts) / 1e5
                    if not (S <= cla < N and W <= clo < E):
                        continue
                    flat, pa, po = [], 0, 0
                    for a, o in pts:
                        flat += [a - pa, o - po]
                        pa, po = a, o
                    tiles.setdefault(tid(cla, clo), {"b": [], "v": []})["b"].append(rec + [flat])
                    nb += 1
            if t.get("amenity") in AMEN and t.get("outdoor_seating") != "no":
                if g["type"] == "Point":
                    lo, la = g["coordinates"]
                else:
                    r = (outers(g) or [[]])[0]
                    if not r:
                        continue
                    lo = sum(p[0] for p in r) / len(r)
                    la = sum(p[1] for p in r) / len(r)
                if not (S <= la < N and W <= lo < E):
                    continue
                tiles.setdefault(tid(la, lo), {"b": [], "v": []})["v"].append(
                    [osm_id, t.get("name", ""), round(la, 6), round(lo, 6), t.get("amenity", ""),
                     t.get("cuisine", ""), t.get("outdoor_seating", ""), t.get("addr:street", "")])
                nv += 1
    for k, d in tiles.items():
        with open(os.path.join(out, f"t_{k}.json"), "w") as fh:
            json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
    idx = {"S": S, "W": W, "N": N, "E": E, "TLAT": TLAT, "TLON": TLON, "tiles": sorted(tiles),
           "date": time.strftime("%Y-%m-%d"), "buildings": nb, "venues": nv}
    with open(os.path.join(out, "index.json"), "w") as fh:
        json.dump(idx, fh, separators=(",", ":"))
    print(f"{cid}: {nb} edificios, {nv} locales, {len(tiles)} cuadrantes", flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    lista = []
    for region in dict.fromkeys(c[2] for c in CIUDADES):
        pbf = os.path.join(WORK, region + ".osm.pbf")
        sh("curl", "-sSfL", "--retry", "5", "-o", pbf,
           f"https://download.geofabrik.de/europe/spain/{region}-latest.osm.pbf")
        for cid, nombre, reg, S, W, N, E in CIUDADES:
            if reg != region:
                continue
            m = 0.02
            cut, filt, gj = (os.path.join(WORK, cid + x) for x in (".pbf", "-f.pbf", ".geojsonseq"))
            sh("osmium", "extract", "-b", f"{W - m},{S - m},{E + m},{N + m}", pbf, "-o", cut, "--overwrite")
            sh("osmium", "tags-filter", cut, "nwr/building",
               "nwr/amenity=restaurant,cafe,bar,pub,fast_food,ice_cream,biergarten", "-o", filt, "--overwrite")
            sh("osmium", "export", filt, "-f", "geojsonseq", "-u", "type_id", "-o", gj, "--overwrite")
            build_city(cid, gj, S, W, N, E)
            lista.append({"id": cid, "name": nombre, "S": S, "W": W, "N": N, "E": E})
        os.remove(pbf)
    with open(os.path.join(OUT, "ciudades.json"), "w") as fh:
        json.dump({"date": time.strftime("%Y-%m-%d"), "cities": lista}, fh, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
