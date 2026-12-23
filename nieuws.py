"""Gemeentenieuws per gemeente, van de nieuwspagina van de gemeente zelf.

Haarlem heeft geen nieuws-API of gevulde RSS-feed. Daarom leest dit script de nieuwspagina,
haalt per bericht de tekst en de foto op en schrijft nieuws/<id>.json plus de foto's in nieuws/img/<id>/.
Zo hoeft de app niet zelf naar de website van de gemeente (dat blokkeert de browser) en
krijgt de gemeente maar een paar verzoeken per dag in plaats van één per inwoner.
Draait via GitHub Actions (.github/workflows/werk.yml).
"""
import datetime
import hashlib
import html
import json
import os
import re
import shutil
import urllib.parse
import urllib.request

MAX_ITEMS = 10
UA = {"User-Agent": "Mozilla/5.0 gemeente-app-data (Brightpark prototype)"}


def haal(url, binair=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    return data if binair else data.decode("utf-8", "replace")


def schoon(s):
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def lijst(url):
    pagina = haal(url)
    uit = []
    for blok in pagina.split("<article")[1:]:
        link = re.search(r'teaser__link"\s+href="([^"]+)"\s*>([^<]+)<', blok)
        if not link:
            continue
        datum = re.search(r'<time datetime="([^"]+)"', blok)
        img = re.search(r'(?:srcset|src)="(/sites/default/files/[^"\s]+)', blok)
        uit.append({
            "url": urllib.parse.urljoin(url, link.group(1)),
            "t": schoon(link.group(2)),
            "date": datum.group(1) if datum else None,
            "img": urllib.parse.urljoin(url, html.unescape(img.group(1))) if img else None,
        })
        if len(uit) >= MAX_ITEMS:
            break
    return uit


def artikel(url):
    pagina = haal(url)
    start = pagina.find("<main")
    main = pagina[start:] if start >= 0 else pagina
    alineas = []
    for m in re.finditer(r"<(p|h2|h3|li)[^>]*>(.*?)</\1>", main, re.S):
        tekst = schoon(m.group(2))
        if m.group(1) == "h2" and tekst.lower().startswith("algemene informatie"):
            break
        if len(tekst) < 3 or tekst.startswith("Wilt u iedere week"):
            continue
        alineas.append("• " + tekst if m.group(1) == "li" else tekst)
        if len(alineas) >= 12:
            break
    # liefst een verkleinde versie (styles/...); og:image is vaak het originele, grote bestand
    klein = re.search(r'(?:srcset|src)="(/sites/default/files/styles/[^"\s]+)', main)
    groot = re.search(r'<meta property="og:image" content="([^"]+)"', pagina)
    maak = lambda m: urllib.parse.urljoin(url, html.unescape(m.group(1))) if m else None
    return alineas, maak(klein), maak(groot)


def main():
    gemeenten = json.load(open("gemeenten.json", encoding="utf-8"))
    os.makedirs("nieuws", exist_ok=True)
    for g in gemeenten:
        bron = (g.get("nieuws") or {}).get("lijst")
        if not bron:
            continue
        try:
            items = lijst(bron)
        except Exception as e:  # website even niet bereikbaar: vorige versie laten staan
            print(f"{g['id']}: nieuwslijst niet bereikbaar ({e})")
            continue
        if not items:
            print(f"{g['id']}: geen berichten gevonden, vorige versie blijft staan")
            continue
        map_ = os.path.join("nieuws", "img", g["id"])
        shutil.rmtree(map_, ignore_errors=True)
        os.makedirs(map_)
        uit = []
        for it in items:
            try:
                tekst, klein, groot = artikel(it["url"])
            except Exception as e:
                print(f"  artikel overgeslagen: {it['url']} ({e})")
                tekst, klein, groot = [], None, None
            # volgorde: verkleinde foto uit het artikel, die uit de lijst, en pas dan het origineel
            foto = klein or it["img"] or groot
            lokaal = None
            if foto:
                try:
                    naam = hashlib.sha1(it["url"].encode()).hexdigest()[:12] + ".jpg"
                    with open(os.path.join(map_, naam), "wb") as f:
                        f.write(haal(foto, binair=True))
                    lokaal = f"img/{g['id']}/{naam}"
                except Exception as e:
                    print(f"  foto overgeslagen: {foto} ({e})")
            uit.append({
                "id": it["url"],
                "t": it["t"],
                "date": it["date"],
                "url": it["url"],
                "img": lokaal,
                "b": tekst,
            })
        bestand = {
            "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "bron": bron,
            "items": uit,
        }
        with open(os.path.join("nieuws", f"{g['id']}.json"), "w", encoding="utf-8") as f:
            json.dump(bestand, f, ensure_ascii=False, indent=1)
        print(f"{g['id']}: {len(uit)} berichten")


if __name__ == "__main__":
    main()
