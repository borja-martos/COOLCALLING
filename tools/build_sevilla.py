"""Descarga de OpenStreetMap los edificios (con altura) y los bares/restaurantes de Sevilla
y los guarda en cuadrantes JSON compactos dentro de sevilla/ para la herramienta Terrazas al sol."""
import json, math, os, re, time, urllib.parse, urllib.request

S, W, N, E = 37.330, -6.040, 37.445, -5.895      # término municipal de Sevilla (aprox.)
TLAT, TLON = 0.005, 0.006                        # cuadrante ~550 x 530 m
CH = 2                                           # cuadrantes por lado en cada consulta
EPS = ["https://overpass-api.de/api/interpreter",
       "https://overpass.kumi.systems/api/interpreter",
       "https://overpass.private.coffee/api/interpreter"]
SPECIAL = {"church", "cathedral", "garage", "garages", "shed", "kiosk", "carport", "hut", "roof"}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sevilla")


LOG = []


def log(*a):
    line = " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.append(line)


def overpass(query):
    for attempt in range(6):
        url = EPS[attempt % len(EPS)]
        try:
            data = urllib.parse.urlencode({"data": query}).encode()
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "terrazas-al-sol (ketch.es)"})
            with urllib.request.urlopen(req, timeout=240) as r:
                j = json.load(r)
            rem = j.get("remark", "")
            if "runtime error" in rem or "timed out" in rem:
                raise RuntimeError(rem)
            return j
        except Exception as e:  # noqa: BLE001
            body = ""
            if hasattr(e, "read"):
                try:
                    body = e.read()[:200].decode("utf-8", "replace").replace("\n", " ")
                except Exception:  # noqa: BLE001
                    pass
            log("  reintento", attempt + 1, url, repr(e), body)
            time.sleep(20 * (attempt + 1))
    return None


def num(v):
    m = re.search(r"\d+(\.\d+)?", str(v or "").replace(",", "."))
    return float(m.group(0)) if m else 0.0


def main():
    os.makedirs(OUT, exist_ok=True)
    tiles = {}
    seen_b, seen_v = set(), set()
    done = []
    ni, nj = math.ceil((N - S) / TLAT), math.ceil((E - W) / TLON)
    chunks = [(ci, cj) for ci in range(0, ni, CH) for cj in range(0, nj, CH)]
    for n, (ci, cj) in enumerate(chunks, 1):
        s, w = S + ci * TLAT, W + cj * TLON
        bb = f"{s:.5f},{w:.5f},{s + CH * TLAT:.5f},{w + CH * TLON:.5f}"
        log(f"[{n}/{len(chunks)}] {bb}")
        q = (f'[out:json][timeout:200];(way["building"]({bb});relation["building"]["type"="multipolygon"]({bb}););out geom;'
             f'nwr["amenity"~"^(restaurant|cafe|bar|pub|fast_food|ice_cream|biergarten)$"]({bb});out center tags;')
        res = overpass(q)
        if res is None:
            log("  FALLO cuadrante", ci, cj)
            continue
        done.append(f"{ci // CH}_{cj // CH}")
        for el in res["elements"]:
            t = el.get("tags", {})
            key = el["type"] + str(el["id"])
            if t.get("building") and ("geometry" in el or "members" in el):
                if key in seen_b:
                    continue
                seen_b.add(key)
                rings = [el["geometry"]] if "geometry" in el else [m["geometry"] for m in el["members"] if m.get("role") == "outer" and m.get("geometry")]
                h = num(t.get("height"))
                if h and re.search(r"ft|'", str(t.get("height"))):
                    h *= 0.3048
                rec = [round(h, 1), num(t.get("building:levels")), num(t.get("roof:levels")), t["building"] if t["building"] in SPECIAL else ""]
                for r in rings:
                    if len(r) < 4:
                        continue
                    pts = [(round(g["lat"] * 1e5), round(g["lon"] * 1e5)) for g in r[:-1]]
                    la = sum(p[0] for p in pts) / len(pts) / 1e5
                    lo = sum(p[1] for p in pts) / len(pts) / 1e5
                    flat, pa, po = [], 0, 0
                    for a, o in pts:
                        flat += [a - pa, o - po]
                        pa, po = a, o
                    tid = f"{math.floor((la - S) / TLAT)}_{math.floor((lo - W) / TLON)}"
                    tiles.setdefault(tid, {"b": [], "v": []})["b"].append(rec + [flat])
            elif t.get("amenity") and ("lat" in el or "center" in el):
                if key in seen_v or t.get("outdoor_seating") == "no":
                    continue
                seen_v.add(key)
                la = el.get("lat", el.get("center", {}).get("lat"))
                lo = el.get("lon", el.get("center", {}).get("lon"))
                tid = f"{math.floor((la - S) / TLAT)}_{math.floor((lo - W) / TLON)}"
                tiles.setdefault(tid, {"b": [], "v": []})["v"].append(
                    [f"{el['type']}/{el['id']}", t.get("name", ""), round(la, 6), round(lo, 6),
                     t.get("amenity", ""), t.get("cuisine", ""), t.get("outdoor_seating", ""), t.get("addr:street", "")])
        time.sleep(5)
    for f in os.listdir(OUT):
        if f.startswith("t_"):
            os.remove(os.path.join(OUT, f))
    for tid, d in tiles.items():
        with open(os.path.join(OUT, f"t_{tid}.json"), "w") as fh:
            json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
    idx = {"S": S, "W": W, "N": N, "E": E, "TLAT": TLAT, "TLON": TLON, "tiles": sorted(tiles),
           "date": time.strftime("%Y-%m-%d"), "CH": CH, "done": done, "buildings": len(seen_b), "venues": len(seen_v)}
    with open(os.path.join(OUT, "index.json"), "w") as fh:
        json.dump(idx, fh, separators=(",", ":"))
    log("Listo:", len(seen_b), "edificios,", len(seen_v), "locales,", len(tiles), "cuadrantes,", len(done), "de", len(chunks), "bloques")
    with open(os.path.join(OUT, "log.txt"), "w") as fh:
        fh.write("\n".join(LOG))


if __name__ == "__main__":
    main()
