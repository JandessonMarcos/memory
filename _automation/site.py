#!/usr/bin/env python3
"""
Site chrome + home builder (portal layout, added 2026-10-19).

Run after publishing, before the gates:
  python3 _automation/site.py

What it does, every run, deterministically:
  1. Reads every <slug>/index.html that carries an Article (datePublished) and
     builds the post list: title, description, date, category, hero image.
  2. Rewrites the shared header/nav on EVERY page (one source of truth: HEADER
     below), with the FTC disclosure inside it.
  3. Regenerates the home (index.html) and one hub page per section under
     /topics/<slug>/, and adds the hub URLs to sitemap.xml.

The home is no longer edited by hand: newest post = lead story, sections fill
themselves by category. To add a section, add it to CATS and map the queue's
`cat` value in CAT_MAP.
"""
import collections, glob, html, json, math, os, re

try:
    from PIL import Image
except Exception:
    Image = None

SITE = "https://www.memorylabdaily.com"

# (slug, label, one-line description). Order = nav order = home section order.
CATS = [
    ("memory-brain", "Memory & Brain", "Memory, focus, brain fog and how the brain ages."),
    ("sleep", "Sleep", "Sleep quality, insomnia, naps and what rest does for the body and mind."),
    ("heart", "Heart Health", "Blood pressure, cholesterol, circulation and everyday heart habits."),
    ("gut", "Gut Health", "Digestion, the microbiome, bloating and the gut-brain connection."),
    ("energy", "Energy & Metabolism", "Fatigue, blood sugar, weight and metabolic health."),
    ("joints", "Joints & Mobility", "Joint pain, flexibility, bone health and staying mobile."),
    ("men", "Men's Health", "Testosterone, prostate, fitness and health after 40 for men."),
    ("women", "Women's Health", "Hormones, menopause, bone health and wellbeing for women."),
    ("nutrition", "Nutrition", "Foods, diets and eating patterns, explained without the hype."),
    ("healthy-aging", "Healthy Aging", "Habits that keep body and mind working well with age."),
    ("supplements", "Supplements", "Ingredients and supplements: what the evidence supports."),
    ("reviews", "Reviews", "Independent product reviews and comparisons."),
    ("news", "News", "New research, explained in plain English."),
]
CAT_LABEL = {s: l for s, l, _ in CATS}

# queue / search-index `cat` value -> section slug
CAT_MAP = {
    "memory": "memory-brain", "brain health": "memory-brain", "brain health · updated": "memory-brain",
    "memory & brain": "memory-brain", "brain": "memory-brain", "focus": "memory-brain",
    "sleep": "sleep",
    "heart health": "heart", "heart": "heart",
    "gut health": "gut", "gut": "gut", "digestion": "gut",
    "energy & metabolism": "energy", "energy": "energy", "metabolism": "energy",
    "joints & mobility": "joints", "joints": "joints", "mobility": "joints",
    "men's health": "men", "mens health": "men",
    "women's health": "women", "womens health": "women",
    "nutrition": "nutrition",
    "aging well": "healthy-aging", "healthy aging": "healthy-aging",
    "ingredients": "supplements", "supplements": "supplements",
    "reviews": "reviews", "independent review": "reviews",
    "news": "news",
}


# money pages pinned high on the home: the old home linked all of them and they
# carried the product clicks; dropping them in the 19/10 redesign stopped those clicks
TOP_REVIEWS = ["best-memory-supplements-2026", "memopezil-review", "memohoney-review",
               "prevagen-alternatives", "best-brain-supplements-for-adults"]

# money pages keep the reader on the offer: no "Latest" sidebar
NO_ASIDE = {"best-memory-supplements-2026"}

SKIP_DIRS = {"assets", "_automation", "src", "functions", "go", "topics", "node_modules"}


def esc(s):
    return html.escape(s or "", quote=True)


def cat_slug(name):
    return CAT_MAP.get((name or "").strip().lower())


# ---------------------------------------------------------------- posts
def load_posts():
    idx = {}
    try:
        for it in json.load(open("assets/search-index.json")):
            idx[it.get("u", "").strip("/")] = it.get("c", "")
    except Exception:
        pass
    posts = []
    for p in glob.glob("*/index.html"):
        slug = p.split("/")[0]
        if slug in SKIP_DIRS:
            continue
        s = open(p, encoding="utf-8").read()
        m = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})', s)
        if not m or '<article class="article">' not in s:
            continue
        date = m.group(1)
        t = re.search(r'<meta property="og:title" content="([^"]*)"', s) or re.search(r"<title>(.*?)</title>", s, re.S)
        title = html.unescape(t.group(1)).strip() if t else slug
        title = re.sub(r"\s*[|—-]\s*Memory Lab\s*$", "", title)
        d = re.search(r'<meta name="description" content="([^"]*)"', s)
        desc = html.unescape(d.group(1)) if d else ""
        cat = cat_slug(idx.get(slug, ""))
        if not cat:
            b = re.search(r'<div class="breadcrumb">.*?</a>.*?<a[^>]*>(.*?)</a>', s, re.S)
            cat = cat_slug(html.unescape(b.group(1))) if b else None
        cat = cat or "memory-brain"
        img = f"assets/img/{slug}.jpg"
        w, h = 900, 600
        if not os.path.exists(img):
            img = None
        elif Image:
            try:
                w, h = Image.open(img).size
            except Exception:
                pass
        alt = ""
        a = re.search(r'class="article-hero"[^>]*alt="([^"]*)"', s) or re.search(r'<img[^>]*class="article-hero"[^>]*>', s)
        if a and a.groups():
            alt = html.unescape(a.group(1))
        posts.append(dict(slug=slug, title=title, desc=desc, date=date, cat=cat, img=img, w=w, h=h, alt=alt or title))
    posts.sort(key=lambda x: (x["date"], x["slug"]), reverse=True)
    return posts


# ---------------------------------------------------------------- chrome
PILLS = ["sleep", "heart", "gut", "energy", "joints", "men", "women", "nutrition", "news"]


def header_html(active_cats):
    """Classic Memory Lab look (restored 2026-12-24): blue bar, centered serif
    logo, one-line menu and the topic pills. The FTC block goes between the bar
    and the logo (apply_chrome fills FTC_SLOT per page)."""
    nav = [("/", "Home"), ("/best-memory-supplements-2026/", "Reviews"), ("/topics/memory-brain/", "Memory"),
           ("/topics/healthy-aging/", "Aging Well"), ("/topics/supplements/", "Ingredients"), ("/about/", "About")]
    pills = [("/brain-fog/", "Brain Fog")] + [(f"/topics/{c}/", CAT_LABEL[c]) for c in PILLS]
    link = lambda x: f'<a href="{x[0]}">{esc(x[1])}</a>'
    return (
        '<div class="topbar"><div class="topbar-in"><span class="tb-dot"></span> <strong>Up to 40% of dementia risk comes from factors you can control.</strong> '
        '<a href="/how-to-improve-memory/">See the habits that protect your memory &rarr;</a></div></div>\n'
        + FTC_SLOT +
        '<header class="header">\n  <div class="header-inner">\n    <span></span>\n'
        '    <a class="logo" href="/">Memory <span>Lab</span></a>\n'
        '    <button class="ico-search" aria-label="Search"><svg viewBox="0 0 24 24" fill="none" stroke="#222" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><line x1="16.5" y1="16.5" x2="21" y2="21"></line></svg></button>\n'
        '  </div>\n</header>\n'
        f'<nav class="topnav" aria-label="Main"><div class="topnav-inner">{"".join(map(link, nav))}</div></nav>\n'
        f'<nav class="pills" aria-label="Browse by topic"><span>Browse by topic:</span>{"".join(map(link, pills))}</nav>'
    )


FTC_SLOT = "@@ftc@@"
RE_TOPBAR = re.compile(r'<!-- TOP ANNOUNCEMENT BAR -->\s*|<div class="topbar">.*?</div></div>\s*', re.S)
RE_FTC = re.compile(r'<div class="ftc">.*?</div></div>\s*', re.S)
RE_OLDHEAD = re.compile(r'<header class="header">.*?</nav>\s*(?:<nav id="topic-hubs".*?</nav>\s*)?', re.S)
RE_NEWHEAD = re.compile(r'<header class="mlh">.*?</header>\s*', re.S)
RE_CLASSIC = re.compile(r'<header class="header">.*?</nav>\s*<nav class="pills".*?</nav>\s*', re.S)
SCRIPT = '<script src="/assets/chrome.js" defer></script>'  # portal layout, removed


def apply_chrome(path, head):
    s = open(path, encoding="utf-8").read()
    o = s
    ftc = RE_FTC.search(s)
    ftc_html = ftc.group(0).strip() if ftc else ""
    s = RE_TOPBAR.sub("", s)
    s = RE_FTC.sub("", s)
    block = head.replace(FTC_SLOT, ftc_html + "\n" if ftc_html else "") + "\n\n"
    for rx in (RE_NEWHEAD, RE_CLASSIC, RE_OLDHEAD):
        if rx.search(s):
            s = rx.sub(lambda m: block, s, count=1)
            break
    else:
        return False
    # portal leftovers: contents rail, "Latest" rail and their script
    s = re.sub(r'\n?[ \t]*<nav class="ml-toc"[^>]*></nav>', "", s)
    s = re.sub(r'\n?[ \t]*<aside class="ml-aside"[^>]*></aside>', "", s)
    s = s.replace('<main class="ml-main">', "<main>", 1)
    s = s.replace(SCRIPT + "\n", "").replace(SCRIPT, "")
    # Photo credit: never under the hero. CC0/public domain need none, so it goes;
    # CC BY / BY-SA require attribution, so it moves to the end of the article.
    m = re.search(r'\s*<p class="img-credit">.*?</p>', s, re.S)
    if m and "</article>" in s:
        credit = m.group(0).strip()
        s = s[:m.start()] + s[m.end():]
        if not re.search(r"/ (CC0|Public domain)</p>$", credit, re.I):
            credit = credit.replace('<p class="img-credit">Photo:', '<p class="img-credit end">Image:', 1)
            s = s.replace("</article>", "  " + credit + "\n  </article>", 1)
    # /index.html answers with a redirect: link the home by its real address
    s = re.sub(r'href="(?:\.\./|/)?index\.html"', 'href="/"', s)
    if s != o:
        open(path, "w", encoding="utf-8").write(s)
        return True
    return False


# ---------------------------------------------------------------- related links
# Every editorial article ends with links to its closest siblings, balanced so
# each one also RECEIVES at least REL_MIN_IN links from inside other articles.
# Before 2026-12-24 half of the articles were linked only from a hub.
# Product pages are left out on both sides: they keep the reader on the offer.
REL_OUT, REL_MIN_IN, REL_MAX = 4, 4, 8
RE_REL = re.compile(r'\n?[ \t]*<section class="rel-more">.*?</section>', re.S)
STOP = set("the and for with that this your you are from have has can not but what how why does its into when who will more than may most about which their they them been also some one two there these those only just very much many such other over after before being because while where any all per day days your each our out use used using people help helps study studies research evidence memory lab doctor health".split())


def article_links(slug, s):
    m = re.search(r"<article\b.*?</article>", s, re.S)
    out = set()
    for h in re.findall(r'<a\b[^>]*?href="([^"]+)"', m.group(0) if m else ""):
        h = h.replace(SITE, "")
        h = re.sub(r"^\.\./", "/", h).split("#")[0].split("?")[0]
        if h.startswith("/"):
            out.add(h.strip("/"))
    out.discard(slug)
    return out


def pick_related(posts, pages):
    eds = sorted((p for p in posts if not is_product_page(p) and p["slug"] not in NO_ASIDE), key=lambda p: (p["date"], p["slug"]))
    vec, df = {}, collections.Counter()
    for p in eds:
        body = re.search(r"<article\b.*?</article>", pages[p["slug"]], re.S).group(0)
        body = re.sub(r"<(script|style)\b.*?</\1>|<[^>]+>", " ", body, flags=re.S)
        words = lambda t: [w for w in re.findall(r"[a-z][a-z0-9-]{2,}", html.unescape(t).lower()) if w not in STOP]
        c = collections.Counter(words(body))
        for w in words(p["title"] + " " + p["slug"].replace("-", " ")):
            c[w] += 12
        vec[p["slug"]] = c
        df.update(c.keys())
    n = len(eds)
    inv = collections.defaultdict(list)
    for sl, c in vec.items():
        v = {w: (1 + math.log(k)) * math.log(n / df[w]) for w, k in c.items() if 1 < df[w] < n * 0.4}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        vec[sl] = {w: x / norm for w, x in v.items()}
        for w, x in vec[sl].items():
            inv[w].append((sl, x))
    cat = {p["slug"]: p["cat"] for p in eds}
    near = {}
    for sl, v in vec.items():
        sc = collections.Counter()
        for w, x in v.items():
            for o, y in inv[w]:
                sc[o] += x * y
        sc.pop(sl, None)
        near[sl] = [o for o, _ in sorted(((o, x * (1.25 if cat[o] == cat[sl] else 1)) for o, x in sc.items()), key=lambda t: (-t[1], t[0]))]
    linked = {sl: article_links(sl, pages[sl]) for sl in vec}
    rel = {sl: [o for o in near[sl] if o not in linked[sl]][:REL_OUT] for sl in vec}
    got = collections.Counter(o for sl in vec for o in linked[sl] | set(rel[sl]))
    for sl in sorted(vec, key=lambda x: (got[x], x)):
        for src in near[sl]:
            if got[sl] >= REL_MIN_IN:
                break
            if len(rel[src]) < REL_MAX and sl not in rel[src] and sl not in linked[src]:
                rel[src].append(sl)
                got[sl] += 1
    return rel


def apply_related(posts):
    pages = {p["slug"]: RE_REL.sub("", open(f'{p["slug"]}/index.html', encoding="utf-8").read()) for p in posts}
    rel, by = pick_related(posts, pages), {p["slug"]: p for p in posts}
    changed = 0
    for sl, s in pages.items():
        if rel.get(sl):
            block = ('\n  <section class="rel-more"><h2>Keep reading</h2><ul>'
                     + "".join(f'<li><a href="/{o}/">{esc(by[o]["title"])}</a></li>' for o in rel[sl]) + "</ul></section>")
            i = s.rindex("</article>")
            s = s[:i].rstrip() + block + "\n  " + s[i:]
        path = f"{sl}/index.html"
        if s != open(path, encoding="utf-8").read():
            open(path, "w", encoding="utf-8").write(s)
            changed += 1
    return changed


# ---------------------------------------------------------------- brand pages
# Branded pages stay out of "Keep reading" (they keep the reader on the offer),
# so each one links to every other page about the SAME brand, and cites the
# PubMed studies in brand-studies.json. Idempotent: rebuilt on every run.
RE_BRAND = re.compile(r'\n?[ \t]*<section class="(?:brand-more|studies)">.*?</section>', re.S)
RE_SRC = re.compile(r'(<div class="sources".*?<ul[^>]*>)(.*?)(\s*</ul>)', re.S)


def brand_li(pmid, name):
    return f'<li class="st"><a href="https://pubmed.ncbi.nlm.nih.gov/{pmid}/" rel="noopener" target="_blank">{esc(name)}</a></li>'


def apply_brands(posts):
    data = json.load(open("_automation/brand-studies.json", encoding="utf-8"))
    by = {p["slug"]: p for p in posts}
    fam = {k: sorted((s for s in by if any(m in s for m in b["match"])), key=lambda s: (s != b["review"], s)) for k, b in data["brands"].items()}
    changed = 0
    for sl in sorted(set(x for v in fam.values() for x in v)):
        path = f"{sl}/index.html"
        old = open(path, encoding="utf-8").read()
        s = re.sub(r'<li class="st">.*?</li>', "", RE_BRAND.sub("", old), flags=re.S)
        mine = [k for k in fam if sl in fam[k]]
        blocks = ""
        for k in mine:
            b = data["brands"][k]
            rest = [o for o in fam[k] if o != sl]
            blocks += (f'\n  <section class="brand-more"><h2>More on {esc(b["name"])}</h2><ul>'
                       + "".join(f'<li><a href="/{o}/">{esc(by[o]["title"])}</a></li>' for o in rest) + "</ul></section>")
        picks = []
        for k in mine:
            st = data["brands"][k]["studies"]
            if "side-effects" in sl:
                st = [x for x in st if len(x) > 4] + [x for x in st if len(x) <= 4]
            picks += [x[:2] for x in (st if len(mine) == 1 else st[:2])]
        for k, v in data["extra"].items():
            if "vs-" + k in sl:
                picks = picks[:3] + v
        if sl in [data["brands"][k]["review"] for k in mine]:
            b = data["brands"][mine[0]]
            sec = (f'<section class="studies"><h2 class="sec">Which studies did we check for {esc(b["name"])}?</h2><p>{esc(b["intro"])}</p><ul>'
                   + "".join(f'<li><a href="https://pubmed.ncbi.nlm.nih.gov/{x[0]}/" rel="noopener" target="_blank">{esc(x[1])}</a>. {esc(x[2])}'
                             + ("" if len(x) > 4 else f' <strong>On this label:</strong> {esc(x[3])}') + "</li>" for x in b["studies"]) + "</ul></section>")
            m = re.search(r'\n[ \t]*<h2[^>]*>\s*Frequently asked questions', s)
            if not m:
                raise SystemExit(f"no FAQ anchor in {path}")
            s = s[:m.start()].rstrip() + "\n    " + sec + "\n" + s[m.start():]
        else:
            seen = set()
            lis = ""
            for pm, name in picks:
                if pm not in s and pm not in seen:
                    seen.add(pm)
                    lis += brand_li(pm, name)
            if not RE_SRC.search(s):
                raise SystemExit(f"no sources list in {path}")
            s = RE_SRC.sub(lambda m: m.group(1) + m.group(2) + lis + m.group(3), s, count=1)
        i = s.rindex("</article>")
        s = s[:i].rstrip() + blocks + "\n  " + s[i:]
        s = brand_schema(s, [data["brands"][k] for k in mine])
        if s != old:
            open(path, "w", encoding="utf-8").write(s)
            changed += 1
    return changed


def brand_schema(s, brands):
    """Tell search engines which product the article is about. No rating here."""
    def fix(m):
        d = json.loads(m.group(2))
        for g in d.get("@graph", []):
            if g.get("@type") == "Article":
                about = [{"@type": "DietarySupplement", "name": b["name"], "activeIngredient": b["actives"]} for b in brands]
                g["about"] = about[0] if len(about) == 1 else about
                return m.group(1) + json.dumps(d, indent=2, ensure_ascii=False).replace("</", "<\\/") + m.group(3)
        return m.group(0)
    return re.sub(r'(<script type="application/ld\+json">)(.*?)(</script>)', fix, s, flags=re.S)


# ---------------------------------------------------------------- home pieces
def img_tag(p, lazy=True, cls=""):
    if not p["img"]:
        return '<div class="noimg"></div>'
    return (f'<img{(" class=" + chr(34) + cls + chr(34)) if cls else ""} src="/{p["img"]}" width="{p["w"]}" height="{p["h"]}" '
            f'alt="{esc(p["alt"])}"{" loading=" + chr(34) + "lazy" + chr(34) if lazy else ""}>')


def url(p):
    return f'/{p["slug"]}/'


def card(p):
    return (f'<a class="post-card" href="{url(p)}"><div class="post-thumb">{img_tag(p)}</div><div class="pc-body">'
            f'<span class="pc-cat">{esc(CAT_LABEL[p["cat"]])}</span><h3>{esc(p["title"])}</h3><p>{esc(p["desc"])}</p>'
            '<span class="pc-more">Read more &rarr;</span></div></a>')


def grid(items):
    return '<div class="card-grid">' + "\n".join(card(p) for p in items) + "</div>"


def label(text, href=None):
    more = f'<a class="all" href="{href}">See all &rarr;</a>' if href else ""
    return f'<div class="sl-row"><h2 class="section-label">{esc(text)}</h2>{more}</div>'


def hero(posts):
    lead, side = posts[0], posts[1:7]
    items = "".join(
        f'<a class="ph-item" href="{url(p)}"><div class="ph-thumb">{img_tag(p)}</div><div><span class="ph-cat sm">{esc(CAT_LABEL[p["cat"]])}</span>'
        f'<h3>{esc(p["title"])}</h3></div></a>' for p in side)
    return (f'<section class="portal-hero"><a class="ph-lead" href="{url(lead)}"><div class="ph-img">{img_tag(lead, lazy=False)}</div>'
            f'<span class="ph-cat">Featured &middot; {esc(CAT_LABEL[lead["cat"]])}</span><h2>{esc(lead["title"])}</h2><p>{esc(lead["desc"])}</p></a>'
            f'<aside class="ph-side"><h2 class="ph-side-title">Top stories</h2>{items}</aside></section>'), {p["slug"] for p in posts[:7]}


def feature(posts):
    p = next((x for x in posts if x["slug"] == "best-memory-supplements-2026"), None)
    if not p:
        return ""
    return (f'<a class="home-feature" href="{url(p)}"><div class="hf-img">{img_tag(p)}</div><div class="hf-body"><span class="hf-badge">&#9733; Editors\u2019 Pick</span>'
            '<h2>6 Best Memory Supplements of 2026, Compared by Label and Dose</h2>'
            '<p>We put six labels next to the published studies: Memopezil, Neuriva, Alpha Brain, MemoHoney, VapoCept and Prevagen. See what each one gets right and wrong.</p>'
            '<span class="pc-more">See the full comparison &rarr;</span></div></a>')


TEST = ('<a class="test-banner" href="/memory-test/"><span class="tb-ico" aria-hidden="true">&#129504;</span><span class="tb-txt"><small>Free interactive tool</small>'
        '<b>How sharp is your memory? Take the free 3-minute test</b><span>Two quick tasks score your working memory and short-term recall. No sign-up.</span></span>'
        '<span class="tb-go">Start the test &rarr;</span></a>')


def reviews_row(posts):
    by = {p["slug"]: p for p in posts}
    ps = [by[s] for s in TOP_REVIEWS if s in by and s != "best-memory-supplements-2026"][:4]
    return label("Reviews & top picks", "/topics/reviews/") + grid(ps) if ps else ""


def sections(posts, used):
    out = []
    for slug, name, _ in CATS:
        items = [p for p in posts if p["cat"] == slug]
        if not items or slug == "reviews":
            continue
        fresh = [p for p in items if p["slug"] not in used] or items
        out.append(label(name, f"/topics/{slug}/") + grid(fresh[:4]))
    return "\n".join(out)


# ---------------------------------------------------------------- pages
def split_index():
    s = open("index.html", encoding="utf-8").read()
    head = s[: s.index("<body>") + len("<body>")]
    tail = s[s.index('<div class="disclaimer">'):]
    return head, tail


def set_meta(head, title, desc, canon):
    head = re.sub(r"<title>.*?</title>", f"<title>{esc(title)}</title>", head, flags=re.S)
    head = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{esc(desc)}">', head)
    head = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{canon}">', head)
    head = re.sub(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{esc(title)}">', head)
    head = re.sub(r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{esc(desc)}">', head)
    head = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{canon}">', head)
    head = head.replace('href="assets/', 'href="/assets/')
    return head


HOME_TITLE = "Memory Lab — Independent Health, Memory & Wellness Guides"
HOME_DESC = "Independent, plain-English guides and reviews on memory, sleep, heart, gut and healthy aging."


def build_home(posts, head_html, tail):
    head, _ = split_index()
    head = set_meta(head, HOME_TITLE, HOME_DESC, SITE + "/")
    # the home's top block leads with editorial news; product reviews show up in
    # their own sections below (Men's Health, Energy, Heart, Reviews)
    editorial = [p for p in posts if not is_product_page(p)]
    order = editorial + [p for p in posts if is_product_page(p)]
    top, used = hero(order)
    latest = [p for p in order if p["slug"] not in used][:4]
    used |= {p["slug"] for p in latest} | set(TOP_REVIEWS)
    body = (f"\n{head_html}\n\n<div class=\"home-wrap\">\n<h1 class=\"sr-only\">Memory Lab: independent health, memory and wellness news, guides and reviews</h1>\n"
            f"{top}\n{feature(posts)}\n{TEST}\n{label('Latest')}{grid(latest)}\n{reviews_row(posts)}\n{sections(posts, used)}\n</div>\n\n")
    tail = tail.replace('src="assets/', 'src="/assets/')
    open("index.html", "w", encoding="utf-8").write(head + body + tail)


def is_product_page(p):
    """Branded review/comparison pages. They belong in their own section only,
    never as filler for an unrelated hub (a men's gummy under 'Sleep')."""
    sl = p["slug"]
    if p["cat"] == "reviews" or sl.endswith("-review"):
        return True
    try:
        brands = ["memopezil", "memohoney"] + [o["slug"] for o in json.load(open("_automation/offers.json"))["offers"]]
        brands += ["horse-boost"]
    except Exception:
        brands = ["memopezil", "memohoney"]
    return any(b in sl for b in brands)


def build_topics(posts, head_html, tail):
    head, _ = split_index()
    urls = []
    for slug, label, desc in CATS:
        items = [p for p in posts if p["cat"] == slug]
        canon = f"{SITE}/topics/{slug}/"
        h = set_meta(head, f"{label} — Memory Lab", desc, canon)
        if not items:
            # listed in the nav before its first article: noindex, show the latest posts
            h = h.replace('<meta name="robots" content="index, follow">', '<meta name="robots" content="noindex, follow">')
            body = (f"\n{head_html}\n\n<main class=\"home-wrap hub\">\n"
                    f'<div class="tp-head"><div class="crumb"><a href="/">Home</a> › {esc(label)}</div><h1>{esc(label)}</h1><p>{esc(desc)}</p></div>\n'
                    f'<p class="tp-soon">The first {esc(label)} articles are being published this week. Meanwhile, here is the latest from Memory Lab.</p>\n'
                    f'{grid([x for x in posts if not is_product_page(x)][:10])}\n</main>\n\n')
            os.makedirs(f"topics/{slug}", exist_ok=True)
            open(f"topics/{slug}/index.html", "w", encoding="utf-8").write(h + body + tail.replace('src="assets/', 'src="/assets/'))
            continue
        body = (f"\n{head_html}\n\n<main class=\"home-wrap hub\">\n"
                f'<div class="tp-head"><div class="crumb"><a href="/">Home</a> › {esc(label)}</div><h1>{esc(label)}</h1><p>{esc(desc)}</p></div>\n'
                f'{grid(items)}\n</main>\n\n')
        os.makedirs(f"topics/{slug}", exist_ok=True)
        open(f"topics/{slug}/index.html", "w", encoding="utf-8").write(h + body + tail.replace('src="assets/', 'src="/assets/'))
        urls.append(canon)
    return urls


def sitemap_add(urls):
    if not os.path.exists("sitemap.xml"):
        return
    s = open("sitemap.xml", encoding="utf-8").read()
    add = "".join(f"  <url>\n    <loc>{u}</loc>\n    <changefreq>daily</changefreq>\n    <priority>0.6</priority>\n  </url>\n"
                  for u in urls if f"<loc>{u}</loc>" not in s)
    if add:
        s = s.replace("</urlset>", add + "</urlset>")
        open("sitemap.xml", "w", encoding="utf-8").write(s)


def main():
    posts = load_posts()
    active = [s for s, _, _ in CATS if any(p["cat"] == s for p in posts)]
    head_html = header_html(active)
    _, tail = split_index()
    tail = tail.replace(SCRIPT + "\n", "")
    ftc = RE_FTC.search(open("index.html", encoding="utf-8").read())
    home_head = head_html.replace(FTC_SLOT, ftc.group(0).strip() + "\n" if ftc else "")
    build_home(posts, home_head, tail)
    topic_urls = build_topics(posts, home_head, tail)
    changed = 0
    for p in glob.glob("*/index.html"):
        if p.split("/")[0] in ("topics",):
            continue
        changed += apply_chrome(p, head_html)
    related = apply_related(posts)
    brands = apply_brands(posts)
    sitemap_add(topic_urls)
    print(f"OK site: {len(posts)} posts, sections={','.join(active)}, chrome updated on {changed} pages, {len(topic_urls)} topic hubs, related links updated on {related}, brand pages on {brands}")


if __name__ == "__main__":
    main()
