"""Convierte un extracto GeoJSONSeq de OpenStreetMap (edificios y bares/restaurantes de Sevilla,
generado con osmium a partir del archivo de Andalucía de Geofabrik) en cuadrantes JSON compactos
dentro de sevilla/ para la herramienta Terrazas al sol.

Uso: python3 tools/build_sevilla.py sevilla.geojsonseq
"""
import json, math, os, re, sys, time

S, W, N, E = 37.330, -6.040, 37.445, -5.895      # término municipal de Sevilla (aprox.)
TLAT, TLON = 0.005, 0.006                        # cuadrante ~550 x 530 m
AMEN = {"restaurant", "cafe", "bar", "pub", "fast_food", "ice_cream", "biergarten"}
SPECIAL = {"church", "cathedral", "garage", "garages", "shed", "kiosk", "carport", "hut", "roof"}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sevilla")


def num(v):
    m = re.search(r"\d+(\.\d+)?", str(v or "").replace(",", "."))
    return float(m.group(0)) if m else 0.0


def tid(la, lo):
    return f"{math.floor((la - S) / TLAT)}_{math.floor((lo - W) / TLON)}"


def outers(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [p[0] for p in geom["coordinates"]]
    return []


def main(path):
    os.makedirs(OUT, exist_ok=True)
    tiles, nb, nv = {}, 0, 0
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
    for fn in os.listdir(OUT):
        if fn.startswith("t_") or fn == "log.txt":
            os.remove(os.path.join(OUT, fn))
    for k, d in tiles.items():
        with open(os.path.join(OUT, f"t_{k}.json"), "w") as fh:
            json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
    idx = {"S": S, "W": W, "N": N, "E": E, "TLAT": TLAT, "TLON": TLON, "tiles": sorted(tiles),
           "date": time.strftime("%Y-%m-%d"), "buildings": nb, "venues": nv}
    with open(os.path.join(OUT, "index.json"), "w") as fh:
        json.dump(idx, fh, separators=(",", ":"))
    print("Listo:", nb, "edificios,", nv, "locales,", len(tiles), "cuadrantes")


if __name__ == "__main__":
    main(sys.argv[1])
