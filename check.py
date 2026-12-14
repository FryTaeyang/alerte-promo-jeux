"""Poste sur Discord les nouveaux jeux au plus bas historique de gg.deals."""
import html, json, os, re, sys, urllib.request

URL = "https://gg.deals/fr/deals/historical-lows/?sort=date"
SEEN = "seen.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def parse(page):
    deals = []
    for chunk in page.split("data-container-game-id=")[1:]:
        f = lambda rx: (m := re.search(rx, chunk)) and html.unescape(m.group(1)).strip()
        if not f(r'data-deal-id="(\d+)"'):
            continue
        deals.append({
            "id": f(r'data-deal-id="(\d+)"'),
            "title": f(r'data-game-title="([^"]*)"'),
            "shop": f(r'data-shop-name="([^"]*)"'),
            "url": "https://gg.deals" + (f(r'href="(/game/[^"]+)"') or "/"),
            "price": f(r"Current price: </span>([^<]+)<"),
            "regular": f(r"Regular price: </span>([^<]+)<"),
            "discount": f(r"Discount: </span>([^<]+)<"),
        })
    return deals


def embed(d):
    extra = f" ({d['discount']}, au lieu de {d['regular']})" if d["discount"] else ""
    return {"title": f"{d['title']} : {d['price']}", "url": d["url"], "color": 0x2ECC71,
            "description": f"Plus bas historique chez **{d['shop']}**{extra}"}


def post(webhook, payload):
    req = urllib.request.Request(webhook, json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "AlertePromoJeux (github actions, 1.0)"})
    urllib.request.urlopen(req, timeout=30)


def main():
    req = urllib.request.Request(URL, headers={"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9"})
    page = urllib.request.urlopen(req, timeout=30).read().decode()
    deals = parse(page)
    if not deals:
        sys.exit("Aucun deal trouvé : page bloquée (Cloudflare) ou format changé.")

    first_run = not os.path.exists(SEEN)
    seen = [] if first_run else json.load(open(SEEN))
    # Une même offre qui baisse encore repasse : la clé inclut le prix.
    new = [d for d in deals if f"{d['id']}:{d['price']}" not in seen]
    if first_run:
        new = new[:5]  # premier lancement : juste un aperçu, pas 50 messages

    webhook = os.environ["DISCORD_WEBHOOK"]
    for i in range(0, len(new), 10):  # Discord : 10 embeds max par message
        post(webhook, {"username": "Alerte Promo Jeux", "embeds": [embed(d) for d in new[i:i + 10]]})

    seen = [f"{d['id']}:{d['price']}" for d in deals] + seen
    json.dump(list(dict.fromkeys(seen))[:1000], open(SEEN, "w"), indent=0)
    print(f"{len(deals)} deals lus, {len(new)} postés")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sample = ('<div data-container-game-id="1" data-game-title="Stardew &amp; Co" data-shop-name="K4G.com" '
                  'data-deal-id="42"><a href="/game/stardew/">x</a><span class="sr-only">Regular price: </span>13,99€<'
                  '<span class="sr-only">Discount: </span>-65%<<span class="sr-only">Current price: </span>~4,82€</span></div>')
        d = parse(sample)[0]
        assert d == {"id": "42", "title": "Stardew & Co", "shop": "K4G.com", "url": "https://gg.deals/game/stardew/",
                     "price": "~4,82€", "regular": "13,99€", "discount": "-65%"}, d
        print("ok")
    else:
        main()
