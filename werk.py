"""Werk aan de weg per gemeente, uit de NDW-planningsfeed (open data van de wegbeheerders, via Melvin).

Downloadt het landelijke bestand van opendata.ndw.nu en schrijft per gemeente uit gemeenten.json
een klein bestand werk/<id>.json met de werkzaamheden en afsluitingen in de buurt.
Draait elk uur via GitHub Actions (.github/workflows/werk.yml).
"""
import datetime
import gzip
import json
import math
import os
import re
import urllib.request

FEED = "https://opendata.ndw.nu/planningsfeed_wegwerkzaamheden_en_evenementen.xml.gz"
DAGEN_VOORUIT = 90
MAX_ITEMS = 80


def lees_feed():
    lokaal = os.environ.get("NDW_FILE")  # om lokaal te testen met een gedownload bestand
    if lokaal:
        return gzip.open(lokaal).read().decode("utf-8", "replace")
    req = urllib.request.Request(FEED, headers={"User-Agent": "gemeente-app-data (GitHub Actions)"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return gzip.decompress(r.read()).decode("utf-8", "replace")


def tijd(v):
    return datetime.datetime.strptime(v[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)


def schoon(t):
    return re.sub(r"\s+", " ", re.sub("<[^>]+>", "", t)).strip()


def situaties(xml):
    """Zet elke situatie één keer om naar een dict met alle punten; daarna filteren we per gemeente."""
    out = []
    for x in xml.split("<sit:situation ")[1:]:
        punten = [(float(a), float(b)) for a, b in re.findall(
            r"<loc:latitude>([\d.]+)</loc:latitude><loc:longitude>([\d.]+)</loc:longitude>", x)]
        if not punten:
            continue
        starts = [tijd(v) for v in re.findall(r"<com:overallStartTime>([^<]+)<", x)]
        eindes = [tijd(v) for v in re.findall(r"<com:overallEndTime>([^<]+)<", x)]
        opm = re.findall(r'<sit:comment><com:values><com:value lang="nl">(.*?)</com:value>.*?'
                         r"<sit:commentType>(\w+)</sit:commentType>", x, re.S)
        oorzaak = re.search(r'<sit:causeDescription><com:values><com:value lang="nl">(.*?)</com:value>', x, re.S)
        bron = re.search(r'<com:sourceName><com:values><com:value lang="nl">(.*?)</com:value>', x)
        typen = set(re.findall(r'xsi:type="sit:(\w+)"', x))
        beheer = set(re.findall(r"<sit:roadOrCarriagewayOrLaneManagementType>(\w+)<", x))
        toelichting = next((c.strip() for c, t in opm if t == "warning"), None)
        out.append({
            "punten": punten,
            "id": re.search(r'id="([^"]+)"', x).group(1),
            "addr": next((schoon(c) for c, t in opm if t == "internalNote"), None),
            "desc": re.sub(r"[ \t]+", " ", toelichting).strip() if toelichting else None,
            "cause": schoon(oorzaak.group(1)) if oorzaak else None,
            "event": "PublicEvent" in typen,
            "closed": bool(beheer & {"roadClosed", "carriagewayClosures"}),
            "detour": "ReroutingManagement" in typen,
            "start": min(starts) if starts else None,
            "end": max(eindes) if eindes else None,
            "src": bron.group(1) if bron else None,
        })
    return out


def voor_gemeente(alle, g, nu):
    la0, lo0, straal = g["lat"], g["lon"], g.get("straal", 2000)
    horizon = nu + datetime.timedelta(days=DAGEN_VOORUIT)
    afstand = lambda a, b: math.hypot((a - la0) * 111320, (b - lo0) * 111320 * math.cos(math.radians(la0)))
    items = []
    for s in alle:
        a, b = min(s["punten"], key=lambda p: afstand(*p))
        d = afstand(a, b)
        if d > straal:
            continue
        if s["end"] and s["end"] < nu:
            continue
        if s["start"] and s["start"] > horizon:
            continue
        iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ") if t else None
        items.append({
            "id": s["id"], "addr": s["addr"], "desc": s["desc"], "cause": s["cause"],
            "event": s["event"], "closed": s["closed"], "detour": s["detour"],
            "start": iso(s["start"]), "end": iso(s["end"]),
            "la": round(a, 6), "lo": round(b, 6), "d": round(d), "src": s["src"],
        })
    items.sort(key=lambda i: i["d"])
    return items[:MAX_ITEMS]


def main():
    nu = datetime.datetime.now(datetime.timezone.utc)
    gemeenten = json.load(open("gemeenten.json", encoding="utf-8"))
    alle = situaties(lees_feed())
    os.makedirs("werk", exist_ok=True)
    for g in gemeenten:
        items = voor_gemeente(alle, g, nu)
        uit = {"at": nu.strftime("%Y-%m-%d %H:%M"), "bron": "NDW open data (Melvin)", "items": items}
        with open(f"werk/{g['id']}.json", "w", encoding="utf-8") as f:
            json.dump(uit, f, ensure_ascii=False, separators=(",", ":"))
        print(f"{g['naam']}: {len(items)} werkzaamheden")


if __name__ == "__main__":
    main()
