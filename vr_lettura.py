"""Lettura delle pagine del VR Circuit (circuit.victoryroad.pro): classifica e abbinamenti di un torneo, e conversione nel formato
che il collettore dei regionali gia' conosce. Sono funzioni pure (niente rete), cosi' si possono provare con pagine salvate."""
import html as _html
import re
from html.parser import HTMLParser

VOID = {"img", "br", "input", "link", "meta", "hr", "source", "wbr", "col", "area", "base", "embed", "param", "track"}


class Nodo:
    __slots__ = ("tag", "attrs", "figli", "padre")

    def __init__(self, tag, attrs=None, padre=None):
        self.tag, self.attrs, self.figli, self.padre = tag, attrs or {}, [], padre

    def classi(self):
        return (self.attrs.get("class") or "").split()


class _Costruttore(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.radice = Nodo("#radice")
        self.cur = self.radice
        self.salta = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.salta += 1
            return
        n = Nodo(tag, {k: (v or "") for k, v in attrs}, self.cur)
        self.cur.figli.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        if tag in ("script", "style"):
            return
        self.cur.figli.append(Nodo(tag, {k: (v or "") for k, v in attrs}, self.cur))

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.salta = max(0, self.salta - 1)
            return
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.padre
        if n is not None and n.padre is not None:
            self.cur = n.padre

    def handle_data(self, data):
        if not self.salta and data:
            self.cur.figli.append(data)


def albero(testo):
    c = _Costruttore()
    c.feed(testo)
    c.close()
    return c.radice


def trova(nodo, tag=None, classe=None):
    out = []
    stack = [nodo]
    while stack:
        n = stack.pop()
        for f in reversed([x for x in n.figli if isinstance(x, Nodo)]):
            stack.append(f)
        if n is not nodo and (tag is None or n.tag == tag) and (classe is None or classe in n.classi()):
            out.append(n)
    return out


def _ordine(nodo):
    """Stessa lista di trova(), ma in ordine di comparsa nella pagina."""
    out = []

    def giu(n):
        for f in n.figli:
            if isinstance(f, Nodo):
                out.append(f)
                giu(f)
    giu(nodo)
    return out


def trova_ord(nodo, tag=None, classe=None):
    return [n for n in _ordine(nodo) if (tag is None or n.tag == tag) and (classe is None or classe in n.classi())]


def testo(nodo):
    parti = []

    def giu(n):
        for f in n.figli:
            if isinstance(f, str):
                parti.append(f)
            else:
                giu(f)
    giu(nodo)
    return " ".join(" ".join(parti).split())


def testo_diretto(nodo):
    return " ".join(" ".join(f for f in nodo.figli if isinstance(f, str)).split())


def primo(nodo, tag=None, classe=None):
    r = trova_ord(nodo, tag, classe)
    return r[0] if r else None


# ---------------------------------------------------------------- classifica

def _record(t):
    m = re.match(r"^\s*(\d+)\s*[\u2013\u2014-]\s*(\d+)(?:\s*[\u2013\u2014-]\s*(\d+))?\s*$", t or "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)) if m else (0, 0, 0)


def _slug_img(src):
    m = re.search(r"/pokemons/([^/?#]+?)\.(?:webp|png|jpg)", src or "")
    return m.group(1) if m else ""


def nome_dal_slug(slug):
    """'raichu-mega-x' -> 'Raichu-Mega-X' (il nome della specie nel file delle squadre)."""
    return "-".join(p.capitalize() if not p.isdigit() else p for p in slug.split("-"))


def leggi_classifica(pagina):
    """Ritorna (giocatori, meta). Ogni giocatore: id, pos, name, cc, country, w, l, t, cut, team=[{name, slug, item}], team_url."""
    radice = albero(pagina)
    giocatori = []
    for tr in trova_ord(radice, "tr"):
        if "data-id" not in tr.attrs:
            continue
        td_pos, td_rec = primo(tr, "td", "c-pos"), primo(tr, "td", "c-rec")
        jug = primo(tr, "span", "jug")
        if not (td_pos and jug):
            continue
        try:
            pos = int(testo(td_pos))
        except ValueError:
            pos = None   # «—»: nessun risultato ancora (0-0), in classifica non ha una posizione. NON si scarta: e' un giocatore del torneo
        pais = primo(tr, "span", "jug-pais")
        flag = primo(pais, "img") if pais else None
        w, l, t = _record(testo(td_rec) if td_rec else "")
        team = []
        for slot in trova_ord(tr, "span", "mon-slot"):
            tit = slot.attrs.get("title", "")
            nm, _, item = tit.partition(" @ ")
            im = primo(slot, "img", "mon")
            sl = _slug_img(im.attrs.get("src", "")) if im else ""
            team.append({"name": nm.strip(), "slug": sl, "item": item.strip()})
        a = primo(tr, "a", "team")
        giocatori.append({"id": tr.attrs.get("data-id", ""), "pos": pos, "name": testo_diretto(jug), "cc": (tr.attrs.get("data-c") or "").upper(),
                          "country": flag.attrs.get("title", "") if flag else "", "w": w, "l": l, "t": t,
                          "cut": tr.attrs.get("data-cut") == "1", "team": team, "team_url": a.attrs.get("href", "") if a else ""})
    # chi non ha ancora una posizione si mette dopo quelli classificati (nell'ordine della pagina): posizione provvisoria, si corregge da sola quando ha un risultato
    ultima = max([g["pos"] for g in giocatori if g["pos"] is not None] or [0])
    for g in giocatori:
        if g["pos"] is None:
            ultima += 1
            g["pos"], g["senza_pos"] = ultima, True
    plain = testo(radice)
    meta = {}
    t = primo(radice, "title")
    meta["titolo"] = testo(t) if t else ""
    for chiave, rx in (("giocatori", r"(\d[\d,.]*)\s+Players"), ("paesi", r"(\d+)\s+Countries"), ("swiss", r"(\d+)\s+Swiss rounds"), ("cut", r"(\d+)\s+Top cut")):
        m = re.search(rx, plain)
        meta[chiave] = int(re.sub(r"\D", "", m.group(1))) if m else None
    m = re.search(r"Updated[^|]{0,60}?\(\w+ time\)", plain)
    meta["aggiornato"] = m.group(0) if m else ""
    return giocatori, meta


# --------------------------------------------------------------- abbinamenti

def _esito(n):
    c = n.classi()
    return True if "gana" in c else False if "pierde" in c else None


def leggi_abbinamenti(pagina):
    """Ritorna (round, cut): round = {numero: [{tavolo, j:[{name, win}]}]}; cut = {colonna: [{bye, j:[{name, win}], riga}]}, piu' le etichette."""
    radice = albero(pagina)
    rounds, cut, etichette = {}, {}, {}
    for sec in trova_ord(radice, "section", "rd-sec"):
        dr = sec.attrs.get("data-ronda", "")
        if dr.isdigit():
            pares = []
            for par in trova_ord(sec, "div", "par"):
                n = primo(par, "span", "par-n")
                try:
                    tav = int(testo(n)) if n else None
                except ValueError:
                    tav = None
                js = []
                for pj in trova_ord(par, "div", "pj"):
                    nm = primo(pj, "span", "pj-nombre")
                    if nm and testo(nm):
                        js.append({"name": testo(nm), "win": _esito(pj)})
                if js:
                    pares.append({"tavolo": tav, "j": js})
            rounds[int(dr)] = pares
        elif dr == "top-cut":
            for cab in trova_ord(sec, "div", "cq-cab"):
                m = re.search(r"grid-column:\s*(\d+)", cab.attrs.get("style", ""))
                if m:
                    etichette[int(m.group(1))] = testo(cab)
            for slot in trova_ord(sec, "div", "cq-slot"):
                st = slot.attrs.get("style", "")
                mc, mr = re.search(r"grid-column:\s*(\d+)", st), re.search(r"grid-row:\s*(\d+)", st)
                if not mc:
                    continue
                for m in trova_ord(slot, "div", "cq-m"):
                    js = []
                    for j in trova_ord(m, "div", "cq-j"):
                        nm = primo(j, "span", "cq-nombre")
                        if nm and testo(nm):
                            js.append({"name": testo(nm), "win": _esito(j)})
                    cut.setdefault(int(mc.group(1)), []).append({"bye": "cq-bye" in m.classi(), "j": js, "riga": int(mr.group(1)) if mr else 0})
    for c in cut:
        cut[c].sort(key=lambda x: x["riga"])
    return rounds, cut, etichette


def finale_decisa(cut):
    """La finale e' l'ultima colonna del tabellone: decisa quando ha due giocatori e uno e' segnato vincitore."""
    if not cut:
        return False
    ultima = cut[max(cut)]
    return any(len(m["j"]) == 2 and any(x["win"] for x in m["j"]) for m in ultima)


# ------------------------------------------------------------------ home del circuito

def _numero(t):
    t = re.sub(r"[^\d.]", "", t or "")
    try:
        return int(float(t)) if t else None
    except ValueError:
        return None


def leggi_home(pagina):
    """Dalla home del VR Circuit: il PROSSIMO torneo (nome, orario esatto in UTC dal conto alla rovescia, indirizzo, link) e il montepremi.
    Ritorna un dict (le chiavi che non si trovano mancano)."""
    import calendar
    import time as _t
    radice = albero(pagina)
    out = {}
    sec = primo(radice, "section", "next")
    if sec is not None:
        h3 = primo(sec, "h3")
        if h3 is not None and testo(h3):
            out["nome"] = testo(h3)
        cd = primo(sec, "div", "countdown")
        iso = cd.attrs.get("data-countdown", "") if cd is not None else ""
        m = re.match(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})", iso)
        if m:
            out["inizio"] = m.group(1) + "Z"
            out["inizio_ts"] = calendar.timegm(_t.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S"))
        b = primo(sec, "span", "badge")
        if b is not None:
            out["regolamento"] = testo(b)
        for a in trova_ord(sec, "a"):
            t, href = testo(a).lower(), a.attrs.get("href", "")
            if t == "sign up" and "iscrizioni" not in out:
                out["iscrizioni"] = href
            elif t == "more info" and "info" not in out:
                out["info"] = href
                mm = re.search(r"victoryroad\.pro/([^/?#]+)/?", href)
                if mm:
                    out["slug"] = mm.group(1)
    cal = leggi_calendario(pagina)
    if cal:
        out["calendario"] = cal
    # primo giorno in cui Victory Road ha usato ogni regolamento: serve a far cambiare da solo il regolamento «attuale» (VR e Regionali)
    regs = {}
    for r in leggi_calendario(pagina, tutti=True):
        if r.get("regolamento") and (r["regolamento"] not in regs or r["inizio"][:10] < regs[r["regolamento"]]):
            regs[r["regolamento"]] = r["inizio"][:10]
    if regs:
        out["regolamenti"] = regs
    pot = primo(radice, "div", "jackpot-amount")
    if pot is not None and _numero(testo(pot)) is not None:
        out["pot"] = _numero(testo(pot))
    st = primo(radice, "div", "jackpot-stats")
    if st is not None:
        for blocco in [f for f in st.figli if isinstance(f, Nodo)]:
            n, l = primo(blocco, "div", "n"), primo(blocco, "div", "l")
            if n is None or l is None:
                continue
            chiave = {"played": "giocati", "in the circuit": "nel_circuito"}.get(testo(l).lower())
            if chiave and _numero(testo(n)) is not None:
                out[chiave] = _numero(testo(n))
    return out


MESI3 = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def leggi_calendario(pagina, adesso=None, tutti=False):
    """Righe del calendario della home («Calendar and champions») dei tornei NON ancora finiti (senza campione): in arrivo o in corso.
    Dal dicembre 2026 la home non ha piu' sempre il riquadro del prossimo torneo: senza questo il VR in corso non veniva seguito.
    Ogni voce: {slug, nome, inizio (ISO UTC), inizio_ts, regolamento (es. "M-D"), live}. Con tutti=True anche quelli finiti."""
    import calendar
    import time as _t
    adesso = adesso if adesso is not None else _t.time()
    ora = _t.gmtime(adesso)
    out = []
    for blocco in re.split(r'<div class="row">', pagina)[1:]:
        sl = re.search(r'href="/tournament/([a-z0-9-]+)"', blocco)
        nome = re.search(r'class="row-name">([^<]+)<', blocco)
        if not sl or not nome or ("Champion" in blocco and not tutti):
            continue
        dt = re.search(r'class="row-date">\s*(\d{1,2}) ([A-Za-z]{3})[a-z]*\s*<.*?class="row-time">\s*(\d{1,2}):(\d{2}) UTC', blocco, re.S)
        if not dt or dt.group(2).lower() not in MESI3:
            continue
        mese = MESI3.index(dt.group(2).lower()) + 1
        anno = ora.tm_year + (1 if mese < ora.tm_mon - 6 else 0) - (1 if mese > ora.tm_mon + 6 else 0)
        ts = calendar.timegm((anno, mese, int(dt.group(1)), int(dt.group(3)), int(dt.group(4)), 0))
        reg = re.search(r"Regulation Set (M-[A-Z])", blocco)
        out.append({"slug": sl.group(1), "nome": _html.unescape(nome.group(1)).strip(), "inizio": _t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime(ts)),
                    "inizio_ts": ts, "regolamento": reg.group(1) if reg else None, "live": "badge-live" in blocco})
    return out


# --------------------------------------------------------------- conversione

def leggi_metagame(pagina):
    """Pagina «metagame» del torneo (/tournament/<slug>/metagame): contiene un JSON (script id="metagame-json") con le squadre COMPLETE
    di ogni giocatore: abilita', natura, mosse. Ritorna {chiave: [mon, ...]} dove chiave e' l'id del paste (fine del link «team» della
    classifica) e anche "n:" + nome del giocatore; ogni mon = {species, item, ability, nature, moves}. {} se la pagina non ha il JSON."""
    import json as _json
    import html as _html
    m = re.search(r'<script[^>]*id="metagame-json"[^>]*>(.*?)</script>', pagina or "", re.S)
    if not m:
        return {}
    try:
        d = _json.loads(_html.unescape(m.group(1).strip()))
    except ValueError:
        return {}
    S = d.get("s") if isinstance(d.get("s"), list) else []
    sn = d.get("sn") if isinstance(d.get("sn"), dict) else {}

    def st(i):
        return S[i] if isinstance(i, int) and 0 <= i < len(S) and isinstance(S[i], str) else ""
    out, doppi = {}, set()
    for p in d.get("j") if isinstance(d.get("j"), list) else []:
        try:
            team, nome, paste = p[1], st(p[3]), p[6] if len(p) > 6 and isinstance(p[6], str) else ""
        except (IndexError, TypeError):
            continue
        mons = []
        for t in team if isinstance(team, list) else []:
            if not isinstance(t, list) or len(t) < 5:
                continue
            sp = t[0]
            mons.append({"species": st(sn.get(str(sp))) or st(sp), "item": st(t[1]), "ability": st(t[2]), "nature": st(t[3]),
                         "moves": [st(x) for x in (t[4] if isinstance(t[4], list) else []) if st(x)]})
        if not mons:
            continue
        if paste:
            out[paste.rstrip("/").rsplit("/", 1)[-1]] = mons   # «www.vrpastes.com/AbCd» -> «AbCd», come il link della classifica
        if nome:
            k = "n:" + _chiave(nome)
            if k in out:
                doppi.add(k)     # due giocatori con lo stesso nome: per nome non si puo' sapere chi e' chi
            out[k] = mons
    for k in doppi:
        out.pop(k, None)
    return out


def _specie(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def _stessa_specie(a, b):
    """Stesso Pokemon anche con forme diverse: «Charizard» = «Charizard-Mega-Y», «Floette-Eternal» = «Floette-Mega»; «Basculegion» e «Rillaboom» no."""
    base = lambda x: _specie(str(x or "").replace("_", "-").split("-")[0])
    sa, sb = _specie(a), _specie(b)
    return bool(sa and sb) and (sa == sb or sa.startswith(sb) or sb.startswith(sa) or base(a) == base(b))


def completa_squadre(giocatori, dettagli):
    """Aggiunge abilita', natura e mosse alle squadre lette dalla classifica (che hanno solo Pokemon e strumento).
    Abbinamento: giocatore per id del paste (o per nome, solo se il nome e' unico), Pokemon per specie E strumento. Ritorna quanti giocatori sono stati completati. Se qualcosa non torna, quel Pokemon resta com'era."""
    n = 0
    for g in giocatori:
        pid = (g.get("team_url") or "").rstrip("/").rsplit("/", 1)[-1]
        det = dettagli.get(pid) if pid else None
        if det is None:
            det = dettagli.get("n:" + _chiave(g.get("name", "")))
        if not det:
            continue
        usati, fatto = set(), False
        for i, t in enumerate(g.get("team") or []):
            scelta = None
            sp = t.get("slug") or t.get("name")
            if i < len(det) and i not in usati and det[i]["item"] == t.get("item") and _stessa_specie(det[i]["species"], sp):
                scelta = i
            else:
                for k, x in enumerate(det):   # stesso Pokemon E stesso strumento (prima bastava lo strumento: set di un altro Pokemon)
                    if k not in usati and x["item"] and x["item"] == t.get("item") and _stessa_specie(x["species"], sp):
                        scelta = k
                        break
            if scelta is None:
                continue
            usati.add(scelta)
            x = det[scelta]
            t["ability"], t["nature"], t["moves"] = x["ability"], x["nature"], list(x["moves"])
            fatto = True
        n += fatto
    return n


def _chiave(s):
    return " ".join(str(s).split()).lower()


def _res(w):
    return 3 if w is True else 0 if w is False else None


def converti(giocatori, rounds, cut, ev, finito=False):
    """Mette giocatori, round e tabellone nella forma del JSON dei regionali (cosi' process() fa il resto)."""
    idx, doppi = {}, set()
    for i, g in enumerate(giocatori):
        k = _chiave(g["name"])
        if k in idx:
            doppi.add(k)
        idx.setdefault(k, i)
    raw = []
    for g in giocatori:
        raw.append({"name": "%s [%s]" % (g["name"], g["cc"]) if g["cc"] else g["name"], "placing": g["pos"],
                    "pid": g.get("id") or "",   # codice del giocatore sul circuito: non cambia durante il torneo (vedi codici_fissi)
                    "record": {"wins": g["w"], "losses": g["l"], "ties": g["t"]}, "rounds": {},
                    "teamlist": [dict({"name": nome_dal_slug(t["slug"]) if t["slug"] else t["name"], "item": t["item"]},
                                      **({"ability": t.get("ability") or "", "stat alignment": t.get("nature") or "", "badges": t.get("moves") or []}
                                         if t.get("ability") or t.get("nature") or t.get("moves") else {})) for t in g["team"]]})

    def metti(round_n, tavolo, j):
        if len(j) == 1:
            i = idx.get(_chiave(j[0]["name"]))
            if i is not None:
                raw[i]["rounds"][str(round_n)] = {"name": "BYE", "result": 3, "table": None}
            return
        if len(j) != 2:
            return
        a, b = j
        for x, y in ((a, b), (b, a)):
            i = idx.get(_chiave(x["name"]))
            if i is not None and _chiave(x["name"]) not in doppi:
                raw[i]["rounds"][str(round_n)] = {"name": y["name"], "result": _res(x["win"]), "table": tavolo}

    n_swiss = max(rounds) if rounds else 0
    for n, pares in rounds.items():
        for par in pares:
            metti(n, par["tavolo"], par["j"])
    for k, col in enumerate(sorted(cut), start=1):
        for t, m in enumerate(cut[col], start=1):
            metti(n_swiss + k, t, m["j"])
    totale = n_swiss + len(cut)
    vincitore = next((p["name"] for p in raw if p["placing"] == 1), None) if finito else None
    return {"tournament": {"id": ev["id"], "name": ev["name"], "date": {"start": ev.get("start", ""), "end": ev.get("end", "")},
                           "tournamentStatus": "finished" if finito else "running", "roundNumbers": {"masters": totale},
                           "winners": {"masters": vincitore}},
            "tournament_data": [{"division": "masters", "data": raw}]}, sorted(doppi)
