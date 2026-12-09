"""메뉴 검사: 정적(깨진 내부 링크·옛 gnav·게임 전환 위치) + Playwright 클릭(상단 메뉴 5개 × 대표 쪽).
사용: python3 scripts/check_nav.py [--shots]   (사이트 URL은 로컬 파일로 라우팅, 외부는 차단)"""
import re, sys, pathlib, html
from urllib.parse import urlsplit, unquote
ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "https://dugout26.github.io/prosetup"
TABS = [("선수", "/"), ("장비", "/gear/"), ("가이드", "/guides/"), ("통계", "/stats.html"), ("도구", "/tools/")]
# (유형, 경로, 기대 섹션)
PAGES = [("첫 화면", "/", "선수"), ("선수", "/players/aiming.html", "선수"), ("팀", "/teams/t1.html", "선수"),
         ("발로란트 선수", "/valorant/players/aaaay.html", "선수"), ("장비 목록", "/gear/", "장비"),
         ("장비 상세", None, "장비"), ("가이드 목록", "/guides/", "가이드"),
         ("가이드 글", "/guides/dpi-edpi-explained.html", "가이드"), ("옛 가이드", "/guides/mouse.html", "가이드"),
         ("발로란트 가이드", "/valorant/guides/mouse.html", "가이드"),
         ("통계", "/stats.html", "통계"), ("도구 목록", "/tools/", "도구"), ("감도 변환기", "/tools/sens.html", "도구"),
         ("이적시장", "/stove-2027.html", "선수"), ("랭킹", "/rankings.html", "선수")]

def local(url_path):
    p = unquote(urlsplit(url_path).path)
    f = ROOT / p.lstrip("/")
    if p.endswith("/") or f.is_dir():
        f = f / "index.html"
    return f

def static_check():
    errs, n = [], 0
    files = [f for f in ROOT.rglob("*.html") if not any(x in f.parts for x in ("node_modules", ".git", "archive"))]
    for f in files:
        t = f.read_text(encoding="utf-8")
        rel = "/" + f.relative_to(ROOT).as_posix()
        if 'class="gnav' in t: errs.append(f"{rel}: 옛 gnav 남음")
        m = re.search(r'<nav class="mainnav".*?</nav>', t, re.S)
        in_players = bool(m and re.search(r'aria-current="page">선수<', m.group(0)))
        if 'class="seg"' in t and not in_players: errs.append(f"{rel}: 선수 영역 밖에 게임 전환")
        if t.count('class="mainnav"') != 1 and rel != "/404.html": errs.append(f"{rel}: 상단 메뉴 {t.count('class=' + chr(34) + 'mainnav')}개")
        for h in re.findall(r'<a [^>]*href="([^"]+)"', t):
            h = html.unescape(h)
            if h.startswith(("mailto:", "tel:", "javascript:", "#")) or "${" in h: continue
            if h.startswith("//") or (h.startswith("http") and not h.startswith(BASE)): continue
            u = h[len(BASE):] if h.startswith(BASE) else h
            if not u.startswith("/"): u = "/" + (f.parent.relative_to(ROOT).as_posix() + "/" + u).lstrip("./")
            n += 1
            if not local(u).exists(): errs.append(f"{rel}: 깨진 링크 {h}")
    return errs, n, len(files)

def click_check(shots=False):
    from playwright.sync_api import sync_playwright
    rows, bad = [], 0
    gear_detail = next((("/gear/" + f.name) for f in sorted((ROOT / "gear").glob("*.html")) if f.name != "index.html"), None)
    with sync_playwright() as p:
        b = p.chromium.launch(); ctx = b.new_context(viewport={"width": 390, "height": 844} if shots else {"width": 1100, "height": 800})
        def route(r):
            u = r.request.url
            if u.startswith(BASE):
                f = local(u[len(BASE):])
                if f.exists():
                    ct = {"css": "text/css", "svg": "image/svg+xml", "png": "image/png"}.get(f.suffix[1:], "text/html; charset=utf-8")
                    return r.fulfill(status=200, body=f.read_bytes(), content_type=ct)
                return r.fulfill(status=404, body="nf")
            return r.abort()
        ctx.route("**/*", route)
        pg = ctx.new_page()
        cur = lambda: pg.eval_on_selector_all("nav.mainnav a[aria-current]", "e=>e.map(x=>x.textContent)")
        for kind, path, sec in PAGES:
            path = path or gear_detail
            res = []
            for tab, dest in TABS:
                pg.goto(BASE + path)
                before = cur()
                pg.click(f'nav.mainnav a:text-is("{tab}")'); pg.wait_for_load_state()
                url = pg.url[len(BASE):]; after = cur()
                ok = url == dest and after == [tab] and before == [sec]
                bad += not ok
                res.append(("O" if ok else "X") + f" {url}" + ("" if ok else f" cur={after} 원래={before}"))
            rows.append((kind, path, sec, res))
        if shots:
            for name, path in (("tools", "/tools/"), ("guide", "/guides/dpi-edpi-explained.html")):
                pg.goto(BASE + path); pg.screenshot(path=str(ROOT / "docs" / f"nav-{name}-mobile.png"), full_page=False)
        b.close()
    return rows, bad

if __name__ == "__main__":
    errs, n, nf = static_check()
    print(f"정적: 파일 {nf}개, 내부 링크 {n}개, 오류 {len(errs)}")
    for e in errs[:40]: print("  ", e)
    rows, bad = click_check("--shots" in sys.argv)
    tot = len(rows) * len(TABS)
    print(f"클릭: 통과 {tot - bad}/{tot}")
    print("| 유형 | 쪽 | 기대 | " + " | ".join(t for t, _ in TABS) + " |\n|---|---|---|" + "---|" * len(TABS))
    for k, pth, sec, res in rows: print(f"| {k} | {pth} | {sec} | " + " | ".join(res) + " |")
    sys.exit(1 if errs or bad else 0)
