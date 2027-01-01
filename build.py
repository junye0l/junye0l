"""프로필 README용 SVG 생성: AI 소식 띠 + 사용자 점. python build.py <techtab 저장소> <글꼴 폴더> <출력 폴더>"""
import base64, io, json, random, re, sys, urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
from fontTools import subset
from fontTools.ttLib import TTFont

REPO, FONTS, OUT = map(Path, sys.argv[1:4])
API = "https://techtab-worker.junyeolkim00.workers.dev/api/articles?region=all&v=2"
STORE = "https://chromewebstore.google.com/detail/kobpfgadkgconpdpdppekbioiebnoggc?hl=ko"
W, CARD_H, H, WHO = 840, 140, 212, 236
STEP, COUNT = 4.5, 5
TOTAL = STEP * COUNT
PITCH = 2
ACCENTS = ["#45bd55", "#efb52f", "#3b7bf6", "#e97d18", "#9b4df5"]
SKIN = {
    "light": dict(ink="#111111", mute="#666666", card="#ffffff", off="#ececec", line="#e3e3e3", deep=.30, soft=.15),
    "dark": dict(ink="#ffffff", mute="#a1a1a1", card="#0a0a0a", off="#1d1d1d", line="#2c2c2c", deep=.36, soft=.20),
}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
        return r.read().decode()

def parse_users(html):
    m = re.search(r">([\d,]+)\+?</span><span[^>]*>사용자<", html)
    return int(m[1].replace(",", "")) if m else None

def mix(a, b, k):
    f = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * k):02x}" for x, y in zip(f(a), f(b)))

def teams():
    src = (REPO / "extension/src/aiTeams.ts").read_text()
    out = {}
    for name, body in re.findall(r'^  "([^"]+)": \{(.*)\},$', src, re.M):
        color = re.search(r'color: "(#\w+)"', body)
        desc = re.search(r'desc: d\("([^"]+)"', body)
        out[name] = dict(icon=re.search(r'icon: "(\w+)"', body)[1], color=color[1] if color else "#808890",
                         mono="mono: true" in body, desc=desc[1] if desc else "코딩 에이전트")
    return out

def logo(team, theme):
    im = Image.open(REPO / f"extension/public/icons/ai/{team['icon']}.png").convert("RGBA")
    if team["mono"] and theme == "dark":
        r, g, b, a = im.split()
        im = Image.merge("RGBA", (*ImageOps.invert(Image.merge("RGB", (r, g, b))).split(), a))
    buf = io.BytesIO(); im.save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()

def font_css(weight, name, chars):
    f = TTFont(FONTS / f"{name}.otf", recalcTimestamp=False)  # 내용이 같으면 파일도 같게
    s = subset.Subsetter(); s.populate(text="".join(sorted(set(chars)))); s.subset(f)
    f.flavor = "woff2"; buf = io.BytesIO(); f.save(buf)
    return f"@font-face{{font-family:P;font-weight:{weight};src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()})}}"

def wrap(title, width):
    """두 줄에 들어가는 가장 큰 크기. 24px로도 안 되면 세 줄, 그래도 넘치면 단어 단위로 말줄임"""
    for size, most in ((30, 2), (27, 2), (24, 2), (24, 3)):
        font = ImageFont.truetype(str(FONTS / "SemiBold.otf"), size, layout_engine=ImageFont.Layout.BASIC)
        lines = [""]
        for word in title.split():
            trial = (lines[-1] + " " + word).strip()
            if font.getlength(trial) <= width or not lines[-1]: lines[-1] = trial
            else: lines.append(word)
        if len(lines) <= most and all(font.getlength(l) <= width for l in lines): return font, size, lines
    lines = lines[:most - 1] + [" ".join(lines[most - 1:])]
    for i, l in enumerate(lines):
        if font.getlength(l) > width:
            full = l
            while font.getlength(l + "…") > width: l = l[:-1]
            if full[len(l)] != " " and " " in l: l = l.rsplit(" ", 1)[0]
            lines[i] = l.rstrip(" ,:;-–—·") + "…"
    return font, size, lines

def dots_path(cells, x0=0):
    out, px, py = [], 0, 0
    for c, r in cells:  # 상대 좌표로 적어 파일을 줄임
        x, y = x0 + c * PITCH + 1, r * PITCH + 1
        out.append(f"m{x - px} {y - py}h0"); px, py = x, y
    return "".join(out)

def user_dots(n, x, cy, w, h):
    # ponytail: 점 간격이 6보다 좁아지면(약 650명) 겹침. 그때 점 하나 = 10명으로 바꾸기
    p = 16.0
    while p > 6 and int(w / p) * max(1, int(h / p)) < n: p -= .5
    cols = int(w / p); rows = -(-n // cols)
    used = min(n, cols)
    out = []
    for i in range(n):
        c, r = i % cols, i // cols
        cx, y = x + w - (used - c - .5) * p, cy + (r - (rows - 1) / 2) * p
        out.append(f'<circle class="u" cx="{cx:.1f}" cy="{y:.1f}" r="{p * .33:.1f}" fill="{ACCENTS[(c + 2 * r) % 5]}" '
                   f'style="animation-delay:{.4 + i * min(.09, 1.5 / n):.2f}s,{3 + c * p / 180:.2f}s"/>')
    return "".join(out), x + w - used * p  # 점들, 물결이 시작하는 왼쪽 끝

def build(items, users, theme):
    k, T = SKIN[theme], teams()
    rnd = random.Random(7)
    pct = lambda s: f"{s / TOTAL * 100:.3f}%"
    tx, tw = WHO + 36, W - WHO - 36 - 30
    who, names, text, dust, chars = [], [], [], [], ""
    for i, it in enumerate(items):
        team = T[it["source"]]; d = f"animation-delay:{i * STEP}s"; first = " f" if i == 0 else ""
        soft = mix(k["card"], team["color"], k["soft"]); deep = mix(k["card"], team["color"], k["deep"])
        # 회사 색이 오른쪽으로 갈수록 작은 점으로 부서짐
        edge = "".join(f'<path d="{"".join(f"M{WHO + c * 6 + 3} {r * 6 + 4}h0" for r in range(CARD_H // 6 + 1))}" stroke="{mix(soft, k["off"], c / 9)}" stroke-width="{7.6 - c * .58:.1f}"/>' for c in range(9))
        who.append(f'<g class="w{first}" style="{d}"><linearGradient id="g{i}"><stop stop-color="{deep}"/><stop offset="1" stop-color="{soft}"/></linearGradient>'
                   f'<rect width="{WHO + 1}" height="{CARD_H}" fill="url(#g{i})"/>{edge}</g>')
        names.append(f'<g class="t m{first}" style="{d}">'
                   f'<image x="24" y="{CARD_H / 2 - 24}" width="48" height="48" href="data:image/png;base64,{logo(team, theme)}"/>'
                   f'<text x="86" y="{CARD_H / 2 - 3}" class="n">{escape(it["source"])}</text><text x="86" y="{CARD_H / 2 + 22}" class="s">{escape(team["desc"])}</text></g>')
        font, size, lines = wrap(it["title"], tw)
        lead = size * 1.34; y0 = CARD_H / 2 - (len(lines) - 1) * lead / 2 + size * .36
        text.append(f'<mask id="k{i}" maskUnits="userSpaceOnUse" x="{WHO}" y="0" width="{W - WHO}" height="{CARD_H}"><rect class="r" x="{WHO}" width="{W - WHO + 220}" height="{CARD_H}" fill="url(#v)" style="{d}"/></mask>'
                    f'<g class="t{first}" mask="url(#k{i})" style="{d};font-size:{size}px">' + "".join(f'<text x="{tx}" y="{y0 + j * lead:.1f}">{escape(l)}</text>' for j, l in enumerate(lines)) + "</g>")
        cols, rows = (W - tx) // PITCH, CARD_H // PITCH
        im = Image.new("L", (cols * PITCH, CARD_H)); dr = ImageDraw.Draw(im)
        for j, l in enumerate(lines): dr.text((0, y0 + j * lead), l, font=font, fill=255, anchor="ls")
        px = im.resize((cols, rows), Image.BOX, box=(0, 0, cols * PITCH, rows * PITCH)).load()
        groups = {}
        for r in range(rows):
            for c in range(cols):
                if px[c, r] > 95: groups.setdefault((c * PITCH // 72, rnd.randrange(5)), []).append((c, r))
        for (band, a), cells in groups.items():
            dust.append(f'<path class="d" d="{dots_path(cells, tx)}" style="--c:{ACCENTS[a]};--x:{rnd.randint(-46, 46)}px;--y:{rnd.randint(-52, 52)}px;animation-delay:{i * STEP + band * .035:.3f}s"/>')
        chars += it["source"] + team["desc"] + it["title"] + "…"
    label = f"지금 {users:,}명이 쓰고 있어요"; chars += label + "Tech Tab"
    f22 = ImageFont.truetype(str(FONTS / "SemiBold.otf"), 22)
    lw = f22.getlength(label)
    css = font_css(600, "SemiBold", chars) + font_css(500, "Medium", chars) + f"""
text{{font-family:P,sans-serif;font-weight:600;fill:{k['ink']};letter-spacing:-.01em}}.t text{{letter-spacing:0;font-kerning:none}}.n{{font-size:22px}}.s{{font-size:16px;font-weight:500;fill:{k['mute']}}}
.d{{fill:none;stroke:var(--c);stroke-width:1.9;stroke-linecap:round}}.w path{{stroke-linecap:round}}
.w,.t,.d{{opacity:0}}.w,.t,.d,.r{{animation:{TOTAL}s linear infinite both}}
.r{{animation-name:r}}.w{{animation-name:w}}.t{{animation-name:t}}.m{{animation-name:m}}.d{{animation-name:d}}
@keyframes w{{0%{{opacity:0}}{pct(.35)},{pct(STEP + .35)}{{opacity:1}}{pct(STEP + .4)},to{{opacity:0}}}}
@keyframes t{{0%{{opacity:0}}{pct(.02)},{pct(STEP - .3)}{{opacity:1}}{pct(STEP)},to{{opacity:0}}}}
@keyframes r{{0%,{pct(.25)}{{transform:translateX(-{W - WHO + 220}px)}}{pct(1.15)},to{{transform:none}}}}
@keyframes m{{0%,{pct(.12)}{{opacity:0}}{pct(.35)},{pct(STEP - .1)}{{opacity:1}}{pct(STEP + .1)},to{{opacity:0}}}}
@keyframes d{{0%{{opacity:0;transform:translate(var(--x),var(--y));animation-timing-function:cubic-bezier(.2,.7,.2,1)}}{pct(.3)}{{opacity:.9}}{pct(.7)}{{opacity:.75;transform:none;stroke:var(--c)}}{pct(.95)},{pct(STEP - .35)}{{opacity:0;transform:none;stroke:{k['ink']}}}{pct(STEP - .15)}{{opacity:.7;transform:none;animation-timing-function:cubic-bezier(.4,0,.8,.6)}}{pct(STEP + .3)},to{{opacity:0;transform:translate(var(--x),var(--y))}}}}
.u{{transform-box:fill-box;transform-origin:center;animation:p .5s cubic-bezier(.2,1.5,.4,1) both,b 7s ease-in-out infinite}}
.q{{animation:q 7s linear infinite}}.e{{fill:none;stroke:var(--c);stroke-width:1.9;stroke-linecap:round;opacity:0;animation:e 7s ease-in-out infinite}}
@keyframes q{{0%,22%,to{{opacity:1}}3%,17%{{opacity:0}}}}
@keyframes e{{0%,22%,to{{opacity:0;transform:none}}3%{{opacity:.9;transform:none}}9%{{opacity:.9;transform:translate(var(--x),var(--y))}}16%{{opacity:.9;transform:none}}}}
@keyframes p{{from{{scale:0}}}}@keyframes b{{0%,10%,to{{translate:0 0}}5%{{translate:0 -5px}}}}
@media(prefers-reduced-motion:reduce){{.w,.t,.d,.u,.r,.q,.e{{animation:none}}.f{{opacity:1}}}}"""
    alt = f"Tech Tab, {label}. AI 팀 새 글: " + ", ".join(f"{i['source']} {i['title']}" for i in items)
    cy = CARD_H + 44
    dots, left = user_dots(users, 190, cy, W - 190 - lw - 20, 52)
    # 문구를 글자마다 따로 놓고, 점 물결이 같은 속도(180px/초)로 닿는 순간 점으로 흩어졌다 모이게
    wide = lambda t: f22.getlength(t) - .22 * len(t)  # 글자 간격 -.01em
    x0 = W - 4 - wide(label); when = lambda x: 3 + (x - left) / 180
    count = ""
    for i, ch in enumerate(label):
        x = x0 + wide(label[:i])
        if ch != " ": count += f'<text x="{x:.1f}" y="{cy + 8}" class="n q" style="animation-delay:{when(x + wide(ch) / 2):.2f}s">{ch}</text>'
    cols, rows = int(wide(label)) // PITCH + 2, 17
    im = Image.new("L", (cols * PITCH, rows * PITCH)); dr = ImageDraw.Draw(im)
    for i, ch in enumerate(label): dr.text((wide(label[:i]), 25), ch, font=f22, fill=255, anchor="ls")
    px = im.resize((cols, rows), Image.BOX).load(); groups = {}
    for r in range(rows):
        for c in range(cols):
            if px[c, r] > 95: groups.setdefault((c * PITCH // 14, rnd.randrange(5)), []).append((c, r))
    for (band, a), cells in groups.items():
        count += (f'<g transform="translate(0 {cy - 17})"><path class="e" d="{dots_path(cells, round(x0))}" style="--c:{ACCENTS[a]};--x:{rnd.randint(-16, 16)}px;--y:{rnd.randint(-15, 15)}px;'
                  f'animation-delay:{when(x0 + band * 14 + 7):.2f}s"/></g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(alt)}"><style>{css}</style>'
            f'<defs><linearGradient id="v"><stop offset=".74" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient><clipPath id="c"><rect x="1" y="1" width="{W - 2}" height="{CARD_H - 2}" rx="14"/></clipPath><pattern id="o" x="{WHO}" width="6" height="6" patternUnits="userSpaceOnUse"><circle cx="3" cy="4" r="1.1" fill="{k["off"]}"/></pattern></defs>'
            f'<g clip-path="url(#c)"><rect width="{W}" height="{CARD_H}" fill="{k["card"]}"/><rect x="{WHO}" width="{W - WHO}" height="{CARD_H}" fill="url(#o)"/>{"".join(who)}{"".join(names)}{"".join(dust)}{"".join(text)}</g>'
            f'<rect x="1" y="1" width="{W - 2}" height="{CARD_H - 2}" rx="14" fill="none" stroke="{k["line"]}" stroke-width="1.5"/>'
            f'<svg x="4" y="{cy - 17}" width="34" height="34" viewBox="0 0 128 128">{re.sub(r"</?svg[^>]*>", "", (REPO / "extension/design-src/icons/favicon-48.svg").read_text())}</svg>'
            f'<text x="50" y="{cy + 8}" class="n">Tech Tab</text>{dots}'
            f'{count}</svg>')

if __name__ == "__main__":
    assert parse_users('<span class="a">1,234</span><span class="b">사용자</span>') == 1234 and parse_users("x") is None
    state = OUT / "users.json"
    try: users = parse_users(get(STORE))
    except OSError: users = None
    users = users or json.loads(state.read_text())["users"]  # 못 읽으면 마지막 숫자 유지
    state.write_text(json.dumps({"users": users}))
    data = json.loads(get(API)); data = data if isinstance(data, list) else data["articles"]
    known, now = teams(), datetime.now(timezone.utc).isoformat()
    ai = sorted((x for x in data if x["region"] == "ai" and x["source"] in known and x["published_at"] <= now), key=lambda x: x["published_at"], reverse=True)[:COUNT]
    items = [dict(source=x["source"], title=x["title_ko"] or x["title"]) for x in ai]
    assert len(items) == COUNT
    for theme in SKIN:
        (OUT / f"strip-{theme}.svg").write_text(build(items, users, theme))
    print(users, items)
