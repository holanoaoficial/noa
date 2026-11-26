#!/usr/bin/env python3
"""Genera la web "Link in Bio" de Noa Rivas: data/links-bio.json -> docs/index.html.

Uso:  python scripts/build_biolink.py
Solo libreria estandar. La salida es determinista: si los datos no cambian, el HTML tampoco.
"""
import json
import sys
from datetime import date, datetime
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "links-bio.json"
DOCS = ROOT / "docs"

BRAND_ORDER = ["Zara", "Mango", "H&M", "Stradivarius", "Bershka",
               "Paris/64", "Polín et Moi", "The-Are"]
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun",
          "jul", "ago", "sep", "oct", "nov", "dic"]
LONG_MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
               "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def die(message):
    sys.exit(f"ERROR en {DATA.name}: {message}")


def load():
    try:
        data = json.loads(DATA.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        die("no existe el archivo")
    except json.JSONDecodeError as exc:
        die(f"JSON no válido (línea {exc.lineno}, columna {exc.colno}): {exc.msg}")

    for key in ("ultimos_looks", "armario"):
        if not isinstance(data.get(key), list):
            die(f"falta la lista '{key}'")

    def check_item(item, where):
        for field in ("nombre", "marca"):
            if not item.get(field):
                die(f"{where}: falta '{field}'")
        url = item.get("url")
        if url:
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                die(f"{where}: URL no válida: {url}")

    for i, item in enumerate(data["armario"]):
        check_item(item, f"armario[{i}] {item.get('codigo', '')}")
    for look in data["ultimos_looks"]:
        name = look.get("id") or look.get("titulo") or "look sin nombre"
        if not look.get("titulo") or not look.get("prendas"):
            die(f"{name}: necesita 'titulo' y al menos una prenda")
        try:
            datetime.strptime(f"{look['fecha']} {look.get('hora', '14:00')}", "%Y-%m-%d %H:%M")
        except (KeyError, ValueError):
            die(f"{name}: 'fecha' debe ser AAAA-MM-DD y 'hora' HH:MM")
        for item in look["prendas"]:
            check_item(item, f"{name} {item.get('codigo', '')}")
    return data


def warn_mismatches(data):
    """Avisa si un look no coincide con el catálogo (precio, enlace o prenda retirada)."""
    catalog = {i["codigo"]: i for i in data["armario"] if i.get("codigo")}
    for look in data["ultimos_looks"]:
        for item in look["prendas"]:
            code = item.get("codigo")
            if not code or item.get("agotada"):
                continue
            if code not in catalog:
                print(f"AVISO {look.get('id')}: {code} no está en 'armario' "
                      "(si se agotó, añade \"agotada\": true)")
                continue
            for field in ("precio", "referencia", "url"):
                if item.get(field) != catalog[code].get(field):
                    print(f"AVISO {look.get('id')}: {code} tiene '{field}' distinto al del armario")


def brand_rank(brand):
    return (BRAND_ORDER.index(brand) if brand in BRAND_ORDER else len(BRAND_ORDER), brand.lower())


def short_date(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]}"


def spain_offset(iso):
    """Desfase horario de la España peninsular (cambio: último domingo de marzo y octubre)."""
    d = date.fromisoformat(iso)

    def last_sunday(month):
        last = date(d.year, month, 31)
        return date(d.year, month, 31 - (last.weekday() + 1) % 7)

    return "+02:00" if last_sunday(3) <= d < last_sunday(10) else "+01:00"


def render_item(item):
    brand = escape(item["marca"])
    sold_out = bool(item.get("agotada"))
    price = item.get("precio") or "Precio por confirmar"
    price_class = "price" if item.get("precio") else "price price--pending"
    ref = item.get("referencia")
    search = " ".join(filter(None, [item["nombre"], item["marca"], ref, item.get("precio")]))
    if sold_out:
        action = '<span class="no-link">Agotada online</span>'
    elif item.get("url"):
        label = escape(f"Ver en tienda: {item['nombre']}, {item['marca']}")
        action = (f'<a class="shop" href="{escape(item["url"])}" target="_blank" rel="noopener" '
                  f'aria-label="{label}">Ver en tienda →</a>')
    else:
        action = '<span class="no-link">Sin enlace todavía</span>'
    ref_html = f'<p class="ref">Ref. {escape(ref)}</p>' if ref else ""
    return f"""<li class="item" data-brand="{brand}" data-search="{escape(search)}">
  <div class="item-top"><p class="brand">{brand}</p><p class="{price_class}">{escape(price)}</p></div>
  <h4>{escape(item["nombre"])}</h4>
  <div class="item-bottom">{ref_html}{action}</div>
</li>"""


def render_look(look, is_first):
    when = f"{look['fecha']}T{look.get('hora', '14:00')}:00{spain_offset(look['fecha'])}"
    count = len(look["prendas"])
    tag = f'<span class="tag">{escape(look["etiqueta"])}</span>' if look.get("etiqueta") else ""
    note = f'<p class="note">{escape(look["nota"])}</p>' if look.get("nota") else ""
    items = "\n".join(render_item(i) for i in look["prendas"])
    search = " ".join(filter(None, [look["titulo"], look.get("etiqueta")]))
    return f"""<details class="look" data-search="{escape(search)}" data-when="{when}"{" open" if is_first else ""}>
<summary>
  <span class="meta">{tag}<time datetime="{when}">{short_date(look["fecha"])}</time><span class="soon" hidden>Próximo estreno</span></span>
  <span class="look-title">{escape(look["titulo"])}</span>
  <span class="count">{count} {"prenda" if count == 1 else "prendas"}</span>
</summary>
{note}<ul class="items">
{items}
</ul>
</details>"""


def render(data):
    looks = sorted(data["ultimos_looks"],
                   key=lambda l: (l["fecha"], l.get("hora", "14:00")), reverse=True)
    wardrobe = data["armario"]
    brands = sorted({i["marca"] for i in wardrobe} |
                    {i["marca"] for l in looks for i in l["prendas"]}, key=brand_rank)

    chips = ['<button type="button" class="chip" data-brand="" aria-pressed="true">Todas</button>']
    chips += [f'<button type="button" class="chip" data-brand="{escape(b)}" aria-pressed="false">'
              f'{escape(b)}</button>' for b in brands]

    groups = []
    for brand in brands:
        own = [i for i in wardrobe if i["marca"] == brand]
        if own:
            groups.append(f'<section class="group">\n<h3>{escape(brand)}</h3>\n<ul class="items">\n'
                          + "\n".join(render_item(i) for i in own) + "\n</ul>\n</section>")

    updated = ""
    if data.get("actualizado"):
        d = date.fromisoformat(data["actualizado"])
        updated = f"Actualizado el {d.day} de {LONG_MONTHS[d.month - 1]} de {d.year}. "

    return PAGE.substitute(
        chips="\n".join(chips),
        looks="\n".join(render_look(l, n == 0) for n, l in enumerate(looks)),
        groups="\n".join(groups),
        updated=updated,
    )


PAGE = Template("""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Noa Rivas · Outfits con precio y enlace</title>
<meta name="description" content="Outfits reales con precio y enlace. Noa Rivas, valenciana en Madrid. Influencer creada con IA.">
<meta name="theme-color" content="#F7F2EA">
<meta property="og:title" content="Noa Rivas">
<meta property="og:description" content="Outfits reales con precio y enlace · Valenciana en Madrid">
<link rel="icon" type="image/jpeg" href="avatar.jpg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Inter:wght@400;500;600&display=swap">
<style>
:root{--cream:#F7F2EA;--ink:#1C1917;--accent:#B4532A;--card:#FCFAF6;--line:rgba(28,25,23,.13);--muted:#6B625A;
  --serif:"Instrument Serif",Georgia,serif;--sans:"Inter",system-ui,-apple-system,"Segoe UI",sans-serif;color-scheme:light}
*{box-sizing:border-box;margin:0;padding:0}
[hidden]{display:none!important}
body{background:var(--cream);color:var(--ink);font:400 15px/1.5 var(--sans);-webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%}
.wrap{max-width:640px;margin:0 auto;padding:0 16px}
header{text-align:center;padding:40px 0 26px}
.avatar{display:block;width:124px;height:124px;margin:0 auto 18px;border-radius:50%;object-fit:cover;border:1px solid var(--line);padding:5px;background:var(--card)}
h1{font:400 clamp(46px,14vw,64px)/1 var(--serif);letter-spacing:-.01em}
.subtitle{max-width:30ch;margin:12px auto 20px;color:var(--muted);font-size:14px}
.contact{display:inline-flex;align-items:center;min-height:42px;padding:0 24px;border:1px solid var(--ink);border-radius:999px;color:var(--ink);text-decoration:none;font-size:11px;font-weight:600;letter-spacing:.16em;text-transform:uppercase}
.contact:hover{background:var(--ink);color:var(--cream)}
.tools{position:sticky;top:0;z-index:5;background:var(--cream);padding:12px 16px 10px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.search{display:block;width:100%;min-height:46px;padding:0 18px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--ink);font:400 16px var(--sans);-webkit-appearance:none;appearance:none}
.search::placeholder{color:var(--muted)}
.chips{display:flex;gap:8px;overflow-x:auto;padding:10px 2px 2px;scrollbar-width:none}
.chips::-webkit-scrollbar{display:none}
.chip{flex:none;min-height:36px;padding:0 15px;border:1px solid var(--line);border-radius:999px;background:transparent;color:var(--ink);font:500 13px var(--sans);cursor:pointer}
.chip[aria-pressed="true"]{background:var(--ink);border-color:var(--ink);color:var(--cream)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
h2{display:flex;align-items:center;gap:14px;margin:34px 0 16px;font:italic 400 32px/1.1 var(--serif)}
h2::after{content:"";flex:1;height:1px;background:var(--line)}
.look{margin-bottom:12px;border:1px solid var(--line);border-radius:14px;background:var(--card);overflow:hidden}
summary{position:relative;display:block;padding:16px 52px 16px 16px;cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}
summary::after{content:"+";position:absolute;right:18px;top:50%;transform:translateY(-50%);color:var(--accent);font:400 32px/1 var(--serif)}
details[open]>summary::after{content:"–"}
.meta{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;font-size:11px;font-weight:500;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.tag{color:var(--accent);font-weight:600}
.soon{padding:1px 8px;border:1px solid var(--accent);border-radius:999px;color:var(--accent)}
.look-title{display:block;margin:6px 0 2px;font:400 27px/1.12 var(--serif)}
.count{font-size:12px;color:var(--muted)}
.note{margin:0 16px 4px;padding:12px 0 0;border-top:1px solid var(--line);font-size:13px;color:var(--muted)}
.items{list-style:none}
.item{padding:15px 16px 16px;border-top:1px solid var(--line)}
.item-top{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.brand{font-size:11px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.price{font-weight:600;font-size:15px;white-space:nowrap;font-variant-numeric:tabular-nums}
.price--pending{font-weight:400;font-size:12px;color:var(--muted)}
h4{margin:3px 0 10px;font:500 15px/1.4 var(--sans)}
.item-bottom{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px 12px}
.ref{font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums}
.shop{display:inline-flex;align-items:center;min-height:40px;margin-left:auto;padding:0 18px;border-radius:999px;background:var(--accent);color:#fff;font-size:13px;font-weight:600;text-decoration:none;white-space:nowrap}
.shop:hover{background:#98441F}
.no-link{margin-left:auto;font-size:12px;color:var(--muted)}
.group{margin-bottom:14px;border:1px solid var(--line);border-radius:14px;background:var(--card);overflow:hidden}
.group h3{padding:14px 16px 12px;font:400 25px/1.1 var(--serif)}
.empty{padding:36px 0 8px;text-align:center;color:var(--muted)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
footer{margin-top:40px;padding:26px 0 44px;border-top:1px solid var(--line);text-align:center;color:var(--muted);font-size:12px}
footer .legal{max-width:34ch;margin:0 auto 10px;color:var(--ink);font:italic 400 20px/1.35 var(--serif)}
</style>
</head>
<body>
<div class="wrap">
<header>
  <img class="avatar" src="avatar.jpg" width="124" height="124" alt="Retrato de Noa Rivas">
  <h1>Noa Rivas</h1>
  <p class="subtitle">Outfits reales con precio y enlace · Valenciana en Madrid</p>
  <a class="contact" href="mailto:holanoa.oficial@gmail.com">Contacto</a>
</header>
</div>
<div class="wrap tools" role="search">
  <label class="sr" for="q">Buscar prenda, marca o referencia</label>
  <input class="search" id="q" type="search" placeholder="Buscar prenda, marca o ref." autocomplete="off">
  <div class="chips" role="group" aria-label="Filtrar por marca">
$chips
  </div>
</div>
<main class="wrap">
<p class="sr" id="status" aria-live="polite"></p>
<p class="empty" id="empty" hidden>No hay prendas con esa búsqueda.</p>
<section id="looks">
<h2>Últimos looks</h2>
$looks
</section>
<section id="armario">
<h2>El armario</h2>
$groups
</section>
</main>
<div class="wrap">
<footer>
  <p class="legal">Nadie me paga por esto: la ropa es real y se puede comprar, yo soy IA.</p>
  <p>${updated}Precios y stock pueden cambiar en cada tienda.</p>
</footer>
</div>
<script>
(function () {
  var input = document.getElementById('q');
  var chips = [].slice.call(document.querySelectorAll('.chip'));
  var looks = [].slice.call(document.querySelectorAll('.look'));
  var groups = [].slice.call(document.querySelectorAll('.group'));
  var brand = '';
  var saved = null;

  function norm(text) {
    return text.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase();
  }
  function filterItems(box, words, context) {
    var visible = 0;
    box.querySelectorAll('.item').forEach(function (item) {
      var haystack = norm(item.dataset.search + ' ' + context);
      var ok = (!brand || item.dataset.brand === brand) &&
        words.every(function (w) { return haystack.indexOf(w) !== -1; });
      item.hidden = !ok;
      if (ok) visible++;
    });
    box.hidden = !visible;
    return visible;
  }
  function apply() {
    var words = norm(input.value).split(/\\s+/).filter(Boolean);
    var active = Boolean(brand || words.length);
    if (active && !saved) saved = looks.map(function (l) { return l.open; });
    var inLooks = 0, inWardrobe = 0;
    looks.forEach(function (look) {
      var n = filterItems(look, words, look.dataset.search);
      inLooks += n;
      if (active) look.open = n > 0;
    });
    groups.forEach(function (g) { inWardrobe += filterItems(g, words, ''); });
    if (!active && saved) {
      looks.forEach(function (l, i) { l.open = saved[i]; });
      saved = null;
    }
    document.getElementById('looks').hidden = !inLooks;
    document.getElementById('armario').hidden = !inWardrobe;
    document.getElementById('empty').hidden = Boolean(inLooks || inWardrobe);
    document.getElementById('status').textContent =
      active ? inWardrobe + ' prendas en el armario, ' + inLooks + ' en looks' : '';
  }
  input.addEventListener('input', apply);
  chips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      brand = chip.dataset.brand;
      chips.forEach(function (c) { c.setAttribute('aria-pressed', String(c === chip)); });
      apply();
    });
  });
  looks.forEach(function (look) {
    if (new Date(look.dataset.when) > new Date()) look.querySelector('.soon').hidden = false;
  });
  apply();
})();
</script>
</body>
</html>
""")


def main():
    data = load()
    warn_mismatches(data)
    html = render(data)
    DOCS.mkdir(exist_ok=True)
    (DOCS / "index.html").write_text(html, encoding="utf-8", newline="\n")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    if not (DOCS / "avatar.jpg").exists():
        print("AVISO: falta docs/avatar.jpg")
    print(f"OK: docs/index.html generado ({len(data['ultimos_looks'])} looks, "
          f"{len(data['armario'])} prendas)")


if __name__ == "__main__":
    main()
