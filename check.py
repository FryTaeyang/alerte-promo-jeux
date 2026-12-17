"""Alerte Discord quand un jeu du Google Sheet atteint son prix cible ou son plus bas historique (API gg.deals)."""
import csv, json, os, sys, time, urllib.error, urllib.parse, urllib.request

API = "https://api.gg.deals/v1/prices/by-slug/"
STATE = "state.json"
SHEET = "https://docs.google.com/spreadsheets/d/{}/gviz/tq?tqx=out:csv&headers=1&sheet={}"
AVATAR = "https://raw.githubusercontent.com/FryTaeyang/alerte-promo-jeux/main/avatar.png"


def sheet(tab):
    url = SHEET.format(os.environ["GSHEET_ID"], urllib.parse.quote(tab))
    return list(csv.reader(urllib.request.urlopen(url, timeout=30).read().decode().splitlines()))[1:]  # [1:] = sans l'en-tête


def read_wishlist(souhaits, potes):
    ids = {r[0].strip(): r[1].strip() for r in potes if len(r) > 1}
    rows = []
    for r in souhaits:
        jeu, cible, qui = (c.strip() for c in (r + ["", "", ""])[:3])
        if not jeu:
            continue
        slug = jeu.rstrip("/").split("/")[-1].split("?")[0]  # accepte un lien gg.deals ou juste le slug
        rows.append({"slug": slug, "target": float(cible.replace(",", ".").replace("€", "")) if cible else None, "user": ids.get(qui, "")})
    return rows


def lowest(*prices):
    vals = [float(p) for p in prices if p]
    return min(vals) if vals else None


def check(row, game):
    """Renvoie (prix actuel, plus bas historique) si l'alerte doit sonner, sinon None."""
    p = game["prices"]
    now = lowest(p["currentRetail"], p["currentKeyshops"])
    low = lowest(p["historicalRetail"], p["historicalKeyshops"])
    if now is None:
        return None
    limit = row["target"] if row["target"] is not None else low
    return (now, low) if limit is not None and now <= limit else None


def eur(x):
    return f"{x:.2f} €".replace(".", ",")


def fetch(slugs, key):
    q = urllib.parse.urlencode({"slugs": ",".join(slugs), "key": key, "region": "fr"})
    req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "AlertePromoJeux/1.0"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))["data"]
    except urllib.error.HTTPError as e:
        sys.exit(f"API gg.deals : {e.code} {e.read().decode()[:300]}")  # ex. email du compte non confirmé


def post(webhook, content):
    body = json.dumps({"username": "Mikail le chouppeur", "avatar_url": AVATAR, "content": content, "allowed_mentions": {"parse": ["users"]}})
    req = urllib.request.Request(webhook, body.encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "AlertePromoJeux/1.0"})
    urllib.request.urlopen(req, timeout=30)


def main():
    rows = read_wishlist(sheet("Souhaits"), sheet("Potes"))
    slugs = sorted({r["slug"] for r in rows})[:250]  # shortcut: API limitée à 1000 jeux/heure = 250 par passage toutes les 15 min
    games = {}
    for i in range(0, len(slugs), 100):  # API : 100 jeux par minute
        if i:
            time.sleep(61)
        games.update(fetch(slugs[i:i + 100], os.environ["GGDEALS_KEY"]))
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    for r in rows:
        game, k = games.get(r["slug"]), f"{r['slug']}|{r['user']}"
        if not game:
            print("introuvable sur gg.deals :", r["slug"])
            continue
        hit = check(r, game)
        print(r["slug"], game["prices"], "-> alerte" if hit else "-> rien")
        if not hit:
            state.pop(k, None)  # repassé au-dessus : on pourra re-alerter à la prochaine baisse
        elif k not in state or hit[0] < state[k]:  # pas de doublon tant que le prix ne baisse pas encore
            now, low = hit
            why = f"prix cible {eur(r['target'])}" if r["target"] is not None else "plus bas historique"
            mention = f"<@{r['user']}> " if r["user"] else ""
            post(os.environ["DISCORD_WEBHOOK"],
                 f"{mention}🔥 **{game['title']}** est à **{eur(now)}** ({why} atteint, record : {eur(low) if low else '?'})\n{game['url']}")
            state[k] = now
    json.dump(state, open(STATE, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        g = lambda cr, ck, hr, hk: {"prices": {"currentRetail": cr, "currentKeyshops": ck, "historicalRetail": hr, "historicalKeyshops": hk}}
        assert check({"target": None}, g("10.00", "4.50", "9.00", "4.50")) == (4.5, 4.5)  # au plus bas
        assert check({"target": None}, g("10.00", "5.00", "9.00", "4.50")) is None
        assert check({"target": 6.0}, g("10.00", "5.99", "2.00", "1.00")) == (5.99, 1.0)  # cible atteinte
        assert check({"target": 5.0}, g(None, None, "2.00", None)) is None  # plus en vente
        assert eur(4.5) == "4,50 €"
        w = read_wishlist([["https://gg.deals/game/stardew-valley/", "5,5", "Max"], ["hades", "", ""], ["", "", ""]], [["Max", "123"]])
        assert w == [{"slug": "stardew-valley", "target": 5.5, "user": "123"}, {"slug": "hades", "target": None, "user": ""}], w
        print("ok")
    else:
        main()
