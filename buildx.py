"""2026-12 개편 확장: 가이드 원고 렌더, 통계·정책 페이지, 선수·장비 보강 섹션, 얇은 페이지 정책.

build.py의 헬퍼(page·gurl·GEAR 등)를 그대로 쓰며, build()가 단계마다 호출한다.
본문 글자 수 1,000자 미만 페이지는 policy()가 noindex,follow로 바꾸고 사이트맵에서 뺀다.
"""
import html
import json
import re
import statistics as st
from datetime import date
from pathlib import Path

import build as B
import sitestats

ROOT = B.ROOT
BASE = B.BASE_URL
ISSUES = "https://github.com/dugout26/prosetup/issues/new"
MIN_INDEX = 1000   # main 본문 글자 수(공백 제외) 미만이면 noindex
ADSENSE_SCRIPT = '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-6728704748176389" crossorigin="anonymous"></script>\n'   # 색인 안 되는 얇은·안내 페이지에는 광고 스크립트를 넣지 않는다

_ICONS = {
    "user": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "mouse": '<rect x="5" y="2" width="14" height="20" rx="7"/><path d="M12 6v4"/>',
    "book": '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
    "ruler": '<path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.4 2.4 0 0 1 0-3.4l2.6-2.6a2.4 2.4 0 0 1 3.4 0z"/><path d="m14.5 12.5 2-2"/><path d="m11.5 9.5 2-2"/><path d="m8.5 6.5 2-2"/><path d="m17.5 15.5 2-2"/>',
    "chart": '<path d="M3 3v16a2 2 0 0 0 2 2h16"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
}


def icon(name):
    return (f'<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.5" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_ICONS[name]}</svg>')


def esc(s):
    return html.escape(str(s), quote=True)


def text_len(h):
    h = re.sub(r"(?is)<(script|style|svg)[^>]*>.*?</\1>", "", h)
    h = re.sub(r"(?s)<[^>]+>", "", h)
    return len(re.sub(r"\s+", "", html.unescape(h)))


# ───────────── 제원 ─────────────
_SPECS = (B.load_json("data/specs.json") or {}).get("products", {})
_SPEC_CI = {k.casefold(): (k, v) for k, v in _SPECS.items()}


def spec_for(value):
    """모델명(색상 괄호 무시) → (모델, {source, checked, fields}) 또는 None."""
    if not value:
        return None
    base = B.model_base(B.prod_name(value)).casefold()
    return _SPEC_CI.get(base)


def _n(v, unit="", fmt="{:,}"):
    return (fmt.format(v) + unit) if isinstance(v, (int, float)) else str(v)


_LAB = {
    "weight_g": ("무게", lambda v: _n(v, "g")), "sensor": ("센서", str), "max_dpi": ("최대 DPI", _n),
    "polling_hz": ("폴링레이트", lambda v: _n(v, "Hz")), "connection": ("연결", str), "buttons": ("버튼", lambda v: _n(v, "개")),
    "shape": ("모양", str), "layout": ("배열", str), "switch": ("스위치", str), "actuation": ("작동 거리", str),
    "size_inch": ("화면 크기", lambda v: _n(v, "인치", "{:g}")), "panel": ("패널", str), "refresh_hz": ("주사율", lambda v: _n(v, "Hz")),
    "resolution": ("해상도", str), "response_ms": ("응답속도", str), "type": ("방식", str),
    "driver_mm": ("드라이버", lambda v: _n(v, "mm")), "battery_h": ("배터리", lambda v: "최대 " + _n(v, "시간")),
    "thickness_mm": ("두께", lambda v: _n(v, "mm")), "surface": ("표면", str), "size_mm": ("크기(mm)", str),
}


def spec_pairs(fields):
    return [(_LAB[k][0], _LAB[k][1](v)) for k, v in fields.items() if k in _LAB and v not in (None, "")]


def spec_inline(fields, limit=4):
    return " · ".join(f"{a} {b}" for a, b in spec_pairs(fields)[:limit])


def src_host(u):
    return u.split("//")[-1].split("/")[0].removeprefix("www.")


# ───────────── 재료: 막대·눈금 ─────────────
def bars_html(rows):
    """rows: [(라벨html, 값문자열, 비율0~1)] — 1위만 포인트색."""
    if not rows:
        return ""
    li = "".join(f'<li><span class="bn">{lab}</span><span class="bv">{val}</span>'
                 f'<span class="bt"><i style="width:{max(2, round(100 * fr))}%"></i></span></li>' for lab, val, fr in rows)
    return f'<ul class="bars">{li}</ul>'


def scale_html(title, vals, mine, fmt, unit=""):
    """같은 기준 선수들의 분포 위에 이 선수 위치를 눈금으로. 분포 밖 극단값은 오른쪽 끝에 모은다."""
    vals = sorted(v for v in vals if v)
    if len(vals) < 5 or not mine:
        return ""
    hi = max(st.quantiles(vals, n=20)[-1] * 1.15, mine * 1.1)
    hi = float(f"{hi:.2g}") if hi < 1000 else round(hi, -2)
    pos = lambda v: min(100.0, 100.0 * v / hi)
    dots = "".join(f'<i style="left:{pos(v):.1f}%"></i>' for v in vals)
    mk = f'<em style="left:{pos(mine):.1f}%" data-l="{fmt(mine)}"></em>'
    below = sum(1 for v in vals if v < mine)
    ties = sum(1 for v in vals if v == mine)
    return (f'<div class="scale"><div class="scale-t">{title}</div>'
            f'<div class="scale-track" role="img" aria-label="{esc(re.sub("<[^>]+>", "", title))}">{dots}{mk}</div>'
            f'<div class="scale-ax"><span>0</span><span>{fmt(hi / 2)}</span><span>{fmt(hi)}{unit}</span></div>'
            f'<p class="scale-v">점 하나가 선수 한 명입니다. 표본 {len(vals)}명 중 이 선수보다 낮은 사람 {below}명, 같은 값 {ties - 1 if ties else 0}명.</p></div>')


# ───────────── 선수 페이지 보강 ─────────────
_PIDX = {}


def pidx():
    if not _PIDX:
        for g in B.all_games():
            teams, tmeta = B.load_players(g)
            for code, ps in teams.items():
                for p in ps:
                    _PIDX[(g["key"], B.player_slug(p))] = (p, code, tmeta.get(code, {}).get("kr", code))
    return _PIDX


def _chips(users, limit=14):
    s = "".join(f'<a class="pchip" href="{u["url"]}"><b>{esc(u["nick"])}</b><small>{esc(u["team"])}'
                f'{" · " + esc(u["role"]) if u["role"] else ""}</small></a>' for u in users[:limit])
    more = f'<p class="note">외 {len(users) - limit}명</p>' if len(users) > limit else ""
    return f'<div class="pchips">{s}</div>{more}'


def _core_players(g, teams):
    core = set(g.get("team_order") or teams)
    return [x for c, ps in teams.items() if c in core for x in ps]


def player_extra(g, p, code, teams, tmeta):
    """감도 눈금 · 같은 장비 선수 · 팀 동료 비교 · 제원 · 근거. 값은 전부 data/raw에서."""
    out = []
    who = p.get("name_kr") or p["nickname"]
    gear, sett = p.get("gear") or {}, p.get("settings") or {}
    me = (g["key"], B.player_slug(p))
    pool = _core_players(g, teams)
    dpi, sens = B.sval(p, "dpi"), B.sval(p, "in_game_sens")

    # 1) 감도 눈금
    if g["key"] == "valorant":
        ed = B.sval(p, "edpi") or (dpi * sens if dpi and sens else None)
        eds = [B.sval(x, "edpi") or ((B.sval(x, "dpi") or 0) * (B.sval(x, "in_game_sens") or 0)) for x in pool]
        if ed:
            cm = 2.54 * 360 / (ed * 0.07)
            sc = scale_html(f"<b>{esc(who)}</b>의 eDPI {ed:g}, 360° 회전에 마우스 {cm:.1f}cm", eds, ed, lambda v: f"{v:g}")
            out.append(f'<section><h2>감도는 다른 프로 사이 어디쯤인가</h2>{sc}'
                       f'<p class="note">eDPI는 DPI × 인게임 감도, 360° 회전 거리는 2.54 × 360 ÷ (eDPI × 0.07)로 계산했습니다. '
                       f'계산기는 <a href="{BASE}/tools/sens.html">감도 변환기</a>에서 직접 넣어 볼 수 있습니다.</p></section>')
    elif dpi:
        role = {"bot": "adc"}.get(p["role"], p["role"])
        same = [B.sval(x, "dpi") for x in pool if {"bot": "adc"}.get(x["role"], x["role"]) == role and B.sval(x, "dpi")]
        alld = [B.sval(x, "dpi") for x in pool if B.sval(x, "dpi")]
        sc = scale_html(f"<b>{esc(who)}</b>의 DPI {dpi:g} ({g['league']} {len(alld)}명 분포)", alld, dpi, lambda v: f"{v:,.0f}")
        extra = ""
        if len(same) >= 3:
            extra = (f" 같은 포지션({g['roles'].get(p['role'], p['role'])}) {len(same)}명의 평균은 {st.mean(same):,.0f}입니다.")
        ig = (sett.get("in_game_sens") or {}).get("value")
        igtxt = f" 인게임 값은 {esc(ig)}로 적혀 있습니다." if ig not in (None, "") else ""
        out.append(f'<section><h2>감도는 다른 프로 사이 어디쯤인가</h2>{sc}'
                   f'<p class="note">{extra}{igtxt} 롤은 발로란트처럼 DPI와 인게임 값을 곱해 비교하는 공통 기준이 없어, '
                   f'이 사이트는 DPI만 나란히 놓습니다. 인게임 값은 선수 설정 그대로 옮긴 것입니다.</p></section>')

    # 2) 같은 장비 선수
    rows = ""
    for cat, lab in B.GEAR_LABELS:
        e = gear.get(cat)
        if not (e and e.get("value")):
            continue
        d = B.GEAR.get(B.gear_key(cat, e["value"]))
        us = [u for u in (d or {}).get("users", []) if (u["game"], u["slug"]) != me]
        if not us:
            continue
        rows += (f'<h3 class="lg">{lab} · {B.gear_link(cat, e["value"], B.model_base(B.prod_name(e["value"])))} — '
                 f'같은 모델 {len(us)}명</h3>{_chips(us, 10)}')
    if rows:
        out.append(f'<section><h2>같은 장비를 쓰는 선수</h2>{rows}</section>')

    # 3) 팀 동료 비교
    mates = [x for x in teams.get(code, []) if B.player_slug(x) != me[1]]
    mates = [x for x in mates if any((x.get("gear") or {}).get(k) for k, _ in B.GEAR_LABELS)]
    if len(mates) >= 1:
        def cell(x, k):
            e = (x.get("gear") or {}).get(k)
            return esc(B.model_base(B.prod_name(e["value"]))) if e and e.get("value") else '<span class="na">확인 중</span>'
        rws = ""
        for x in [p] + mates[:7]:
            v = B.sval(x, "dpi")
            ed = B.sval(x, "edpi") or (v * B.sval(x, "in_game_sens") if v and B.sval(x, "in_game_sens") else None)
            col = (f"{ed:g}" if g["key"] == "valorant" and ed else (f"{v:g}" if v else "-"))
            nm = esc(x["nickname"]) if x is p else f'<a href="{B.gurl(g, "players", B.player_slug(x) + ".html")}">{esc(x["nickname"])}</a>'
            rws += f'<tr><td>{nm}</td><td>{cell(x, "mouse")}</td><td>{cell(x, "keyboard")}</td><td class="num">{col}</td></tr>'
        out.append(f'<section><h2>{esc(tmeta.get(code, {}).get("kr", code))} 선수와 비교</h2><div class="cmp"><table>'
                   f'<thead><tr><th>선수</th><th>마우스</th><th>키보드</th><th>{"eDPI" if g["key"] == "valorant" else "DPI"}</th></tr></thead>'
                   f'<tbody>{rws}</tbody></table></div></section>')

    # 4) 제원
    srows = ""
    for cat, lab in B.GEAR_LABELS:
        e = gear.get(cat)
        sp = spec_for(e.get("value")) if e else None
        if not sp:
            continue
        name, d = sp
        pairs = spec_pairs(d["fields"])
        if not pairs:
            continue
        srows += (f'<tr><td>{lab}</td><td><b>{esc(name)}</b><small>{esc(" · ".join(f"{a} {b}" for a, b in pairs))}</small></td>'
                  f'<td class="dt"><a class="src" href="{esc(d["source"])}" rel="nofollow noopener">{esc(src_host(d["source"]))}</a></td></tr>')
    if srows:
        out.append(f'<section><h2>쓰는 장비의 제원</h2><div class="cmp"><table><tbody>{srows}</tbody></table></div>'
                   f'<p class="note">제조사 공식 제품 페이지에서 2026-12-09에 확인한 값만 적었습니다. 색상·에디션에 따라 달라지는 값은 제조사 표기를 따릅니다.</p></section>')

    # 5) 근거
    conf, srcs = {"high": 0, "medium": 0, "low": 0}, set()
    for sec in (gear, sett):
        for e in sec.values():
            if isinstance(e, dict) and e.get("value") not in (None, ""):
                conf[e.get("confidence", "medium")] = conf.get(e.get("confidence", "medium"), 0) + 1
                if e.get("source"):
                    srcs.add(src_host(e["source"].split(",")[0].strip()))
    n = sum(conf.values())
    if n:
        asof = B.raw_meta(g)[0] or "-"
        out.append(f'<section><h2>이 페이지의 근거</h2><p>{esc(who)}의 장비·세팅 {n}개 항목을 {len(srcs)}곳 출처에서 가져왔습니다. '
                   f'신뢰도는 확실 {conf["high"]} · 보통 {conf["medium"]} · 낮음 {conf["low"]}이고, 데이터 기준 월은 {esc(asof)}입니다. '
                   f'선수는 장비를 자주 바꾸고 대회 지급 장비는 개인 선택이 아니므로, 구매 전에 출처 링크의 날짜를 확인하세요. '
                   f'잘못된 값은 <a href="{BASE}/contact.html">문의 페이지</a>로 알려 주세요.</p></section>')
    return "".join(out)


# ───────────── 장비 페이지 보강 ─────────────
def gear_extra(d, by_cat, rank):
    cat, lab = d["cat"], B.cat_label(d["cat"])
    users = d["users"]
    P = pidx()
    out = []
    # 제원
    sp = spec_for(d["base"])
    if sp:
        name, s = sp
        rws = "".join(f"<tr><td>{esc(a)}</td><td>{esc(b)}</td></tr>" for a, b in spec_pairs(s["fields"]))
        out.append(f'<section><h2>제원</h2><div class="cmp"><table><tbody>{rws}</tbody></table></div>'
                   f'<p class="note">출처: <a href="{esc(s["source"])}" rel="nofollow noopener">{esc(src_host(s["source"]))}</a> · 확인 {esc(s["checked"])}. '
                   f'제조사 표기 그대로이며, 변형·색상에 따라 다를 수 있습니다.</p></section>')
    # 사용 선수 설정
    dp, ed, teams_c = [], [], {}
    for u in users:
        got = P.get((u["game"], u["slug"]))
        if not got:
            continue
        pl = got[0]
        teams_c[u["team"]] = teams_c.get(u["team"], 0) + 1
        v = B.sval(pl, "dpi")
        if u["game"] == "valorant":
            e = B.sval(pl, "edpi") or (v * B.sval(pl, "in_game_sens") if v and B.sval(pl, "in_game_sens") else None)
            if e:
                ed.append(e)
        elif v:
            dp.append(v)
    bits = []
    if dp:
        bits.append(f"LCK 사용자 중 DPI가 확인된 {len(dp)}명의 중앙값은 {st.median(dp):,.0f}(범위 {min(dp):,.0f}~{max(dp):,.0f})")
    if ed:
        bits.append(f"VCT 사용자 중 eDPI가 확인된 {len(ed)}명의 중앙값은 {st.median(ed):,.0f}(범위 {min(ed):,.0f}~{max(ed):,.0f})")
    top_t = sorted(teams_c.items(), key=lambda kv: -kv[1])[:3]
    if top_t and top_t[0][1] >= 2:
        bits.append("같은 팀에서 가장 많이 쓰는 곳은 " + ", ".join(f"{esc(t)} {c}명" for t, c in top_t if c >= 2))
    if bits:
        out.append(f'<section><h2>이 장비를 쓰는 선수들의 감도</h2><p>{"。 ".join(bits).replace("。", ".")}.</p>'
                   f'<p class="note">장비가 감도를 정하지는 않습니다. 같은 모델을 쓰는 선수들의 설정이 어떻게 퍼져 있는지 보여 주는 참고값입니다.</p></section>')
    # 함께 쓰는 장비
    co = ""
    for c2, l2 in B.GEAR_LABELS:
        if c2 == cat:
            continue
        cnt = {}
        for u in users:
            got = P.get((u["game"], u["slug"]))
            e = ((got[0].get("gear") or {}).get(c2)) if got else None
            if e and e.get("value"):
                k = B.model_base(B.prod_name(e["value"]))
                cnt[k] = cnt.get(k, 0) + 1
        tot = sum(cnt.values())
        if tot >= 3:
            nm, c = max(cnt.items(), key=lambda kv: kv[1])
            co += (f'<tr><td>{l2}</td><td>{B.gear_link(c2, nm)}</td><td class="num">{c}/{tot}명</td></tr>')
    if co:
        out.append(f'<section><h2>같이 쓰는 장비</h2><div class="cmp"><table><thead><tr><th>분류</th><th>가장 많이 짝지은 모델</th>'
                   f'<th>사용</th></tr></thead><tbody>{co}</tbody></table></div>'
                   f'<p class="note">이 {lab}를 쓰는 선수 가운데 다른 장비가 확인된 선수만 셌습니다.</p></section>')
    # 같은 분류 비교
    cmp_rows = ""
    for x in by_cat[cat][:6]:
        s2 = spec_for(x["base"])
        info = spec_inline(s2[1]["fields"], 3) if s2 else "-"
        cur = " style=\"font-weight:700\"" if x is d else ""
        cmp_rows += (f'<tr><td{cur}><a href="{B.GEAR_URL[(x["cat"], x["base"])]}">{esc(x["base"])}</a></td>'
                     f'<td class="num">{len(x["users"])}명</td><td>{esc(info)}</td></tr>')
    out.append(f'<section><h2>프로 사용 {lab} 상위 비교</h2><div class="cmp"><table><thead><tr><th>모델</th><th>사용</th><th>제원</th></tr></thead>'
               f'<tbody>{cmp_rows}</tbody></table></div>'
               f'<p class="more">고르는 기준은 <a href="{BASE}/guides/">가이드</a>, 전체 순위는 <a href="{BASE}/rankings.html">랭킹</a>, 집계 방법은 <a href="{BASE}/stats.html">통계</a>에 있습니다.</p></section>')
    return "".join(out)


# ───────────── 팀 페이지 보강 ─────────────
def team_extra(g, code, teams, tmeta):
    roster = teams.get(code, [])
    if not roster:
        return ""
    name = tmeta.get(code, {}).get("kr", code)
    have = [x for x in roster if any((x.get("gear") or {}).get(k) for k, _ in B.GEAR_LABELS)]
    rows = ""
    for cat, lab in B.GEAR_LABELS:
        cnt = {}
        for x in roster:
            e = (x.get("gear") or {}).get(cat)
            if e and e.get("value"):
                k = B.model_base(B.prod_name(e["value"]))
                cnt[k] = cnt.get(k, 0) + 1
        tot = sum(cnt.values())
        if not tot:
            continue
        top = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))
        brands = {}
        for k, c in cnt.items():
            brands[k.split()[0]] = brands.get(k.split()[0], 0) + c
        bt = sorted(brands.items(), key=lambda kv: -kv[1])[0]
        rows += (f'<tr><td>{lab}</td><td>{B.gear_link(cat, top[0][0])}</td><td class="num">{top[0][1]}/{tot}명</td>'
                 f'<td>{esc(bt[0])} {bt[1]}명</td></tr>')
    dp = [(x["nickname"], B.sval(x, "dpi")) for x in roster if B.sval(x, "dpi")]
    dp_txt = ""
    if dp:
        vals = [v for _, v in dp]
        dp_txt = (f'<p>DPI가 확인된 {len(dp)}명은 ' + ", ".join(f"{esc(n)} {v:,.0f}" for n, v in dp) +
                  f'입니다. 가장 낮은 값은 {min(vals):,.0f}, 가장 높은 값은 {max(vals):,.0f}이고 평균은 {st.mean(vals):,.0f}입니다.</p>')
    if not rows and not dp_txt:
        return ""
    return (f'<section><h2>{esc(name)} 장비 요약</h2>'
            f'<p>현재 데이터에 올라 있는 {esc(name)} 선수 {len(roster)}명 중 장비가 한 가지 이상 확인된 선수는 {len(have)}명입니다. '
            f'아래는 그 선수들을 분류별로 셌습니다. 팀 스폰서 계약은 공개 자료로 확인되지 않아 적지 않았고, 같은 모델이 몰려 있어도 계약 때문인지 선수 선택인지는 알 수 없습니다.</p>'
            + (f'<div class="cmp"><table><thead><tr><th>분류</th><th>가장 많은 모델</th><th>사용</th><th>가장 많은 브랜드</th></tr></thead>'
               f'<tbody>{rows}</tbody></table></div>' if rows else "") + dp_txt +
            f'<p class="note">로스터는 시즌 중 바뀔 수 있습니다. 선수별 출처와 확인 시점은 각 선수 페이지에 있습니다.</p></section>')


# ───────────── 홈 막대 ─────────────
def home_bars(g, usage, known):
    secs = ""
    for cat, lab in (("mouse", "마우스"), ("keyboard", "키보드")):
        rows = usage.get(cat, [])[:5]
        if not rows or not known.get(cat):
            continue
        top = len(rows[0][1])
        items = []
        for prod, us in rows:
            u = B.GEAR_URL.get((cat, B.model_base(B.prod_name(prod["name"]))))
            nm = f'<a href="{u}">{esc(prod["name"])}</a>' if u else esc(prod["name"])
            items.append((nm, f"{len(us)}명 · {round(100 * len(us) / known[cat])}%", len(us) / top))
        secs += f'<div><h3 class="lg">{lab} · 확인된 {known[cat]}명 기준</h3>{bars_html(items)}</div>'
    return secs


# ───────────── 가이드 원고 렌더 ─────────────
def _inline(t, S):
    t = esc(t)

    def sub(m):
        k = m.group(1)
        if k.startswith("gear:"):
            nm = k[5:]
            for (c, base), u in B.GEAR_URL.items():
                if base.casefold() == nm.casefold():
                    return f'<a class="glink" href="{u}">{nm}</a>'
            return nm
        if k.startswith(("buy:", "table:")):
            return m.group(0)
        if k not in S:
            raise KeyError(f"가이드 미정의 키 {{{{{k}}}}}")
        return esc(S[k])
    t = re.sub(r"\{\{([^}]+)\}\}", sub, t)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)


def _buy_card(name, ctx, track):
    prod = B.BY_NAME.get(name)
    if not prod:
        for p in B.PRODUCTS:
            if name.casefold() in [a.casefold() for a in p["aliases"]]:
                prod = p
                break
    if not prod:
        raise KeyError(f"가이드 buy 제품 없음: {name}")
    th = f'<img class="thumb" src="{esc(prod["image"])}" alt="{esc(prod["name"])}" loading="lazy" width="64" height="64">' if prod.get("image") else ""
    n = B.note_for(prod)
    spec = f'<div class="specline">{esc(n["spec"])}</div>' if n and n.get("spec") else ""
    btn = B.buy_btn(prod, ctx, track, "쿠팡 최저가 확인", "buy")
    return f'<div class="item gcard">{th}<div class="imain"><span class="model">{esc(prod["name"])}</span></div>{spec}<div class="ctarow">{btn}</div></div>'


def load_guide_src():
    out = []
    for f in sorted((ROOT / "guides_src").glob("*.md")):
        t = f.read_text(encoding="utf-8")
        _, fm, body = t.split("---", 2)
        meta = dict(re.findall(r"^(\w+):\s*(.+)$", fm, re.M))
        out.append((f.stem, meta, body.strip()))
    return out


def render_guides(S, T):
    """guides_src/*.md → guides/<slug>.html. 반환: (urls, [(slug,title,desc)])."""
    g = B.site_g("guides", "가이드 · 프로 데이터 기준 " + (B.raw_meta(B.all_games()[0])[0] or ""))
    srcs = load_guide_src()
    urls, metas = [], []
    for i, (slug, meta, body) in enumerate(srcs):
        parts, faq, toc, mode = [], [], [], None
        buys = 0
        lines = body.split("\n")
        i2, para, items, qa = 0, [], [], []
        items_kind = "ul"

        def flush():
            nonlocal para, items, items_kind
            if para:
                parts.append(f"<p>{_inline(' '.join(para), S)}</p>")
            if items:
                parts.append(f"<{items_kind}>" + "".join(f"<li>{_inline(x, S)}</li>" for x in items) + f"</{items_kind}>")
            para, items = [], []
        while i2 < len(lines):
            ln = lines[i2].rstrip()
            i2 += 1
            st_ = ln.strip()
            if not st_:
                flush()
                continue
            if st_.startswith("## "):
                flush()
                h = st_[3:].strip()
                mode = "faq" if "질문" in h else None
                if mode != "faq":
                    toc.append(h)
                    parts.append(f'<h2 id="s{len(toc)}">{_inline(h, S)}</h2>')
                else:
                    parts.append(f'<h2>{esc(h)}</h2>')
                continue
            if mode == "faq":
                if st_.startswith("Q:"):
                    qa.append([st_[2:].strip(), ""])
                elif st_.startswith("A:") and qa:
                    qa[-1][1] = st_[2:].strip()
                elif qa:
                    qa[-1][1] += " " + st_
                continue
            m = re.fullmatch(r"\{\{table:([^|}]+)\|?([^}]*)\}\}", st_)
            if m:
                flush()
                key, cols = m.group(1), [c.strip() for c in m.group(2).split(",") if c.strip()]
                th = "".join(f"<th>{esc(c)}</th>" for c in cols)
                tr = "".join("<tr>" + "".join(f'<td{" class=num" if j else ""}>{esc(c)}</td>' for j, c in enumerate(r)) + "</tr>" for r in T[key])
                parts.append(f'<div class="cmp cmp-plain"><table>{"<thead><tr>" + th + "</tr></thead>" if th else ""}<tbody>{tr}</tbody></table></div>')
                continue
            m = re.fullmatch(r"\{\{buy:(.+?)\}\}", st_)
            if m:
                flush()
                buys += 1
                parts.append(_buy_card(m.group(1).strip(), "guide_src", f"guide/{slug}/buy{buys}"))
                continue
            mo = re.match(r"\d+\.\s+(.*)", st_)
            if st_.startswith("- ") or mo:
                if para or (items and items_kind != ("ol" if mo else "ul")):
                    flush()
                items_kind = "ol" if mo else "ul"
                items.append(mo.group(1) if mo else st_[2:])
            else:
                if items:
                    flush()
                para.append(st_)
        flush()
        faq = [(re.sub(r"\s+", " ", q).strip(), re.sub(r"\s+", " ", _plain(a_, S)).strip()) for q, a_ in qa if q and a_]
        title, desc, label = meta["title"].strip(), meta["description"].strip(), meta.get("label", meta["title"]).strip()
        url = f"{BASE}/guides/{slug}.html"
        rel = [x for x in srcs if x[0] != slug]
        rel = (rel[i % len(rel):] + rel[:i % len(rel)])[:3]
        rel_html = "".join(f'<li><a href="{BASE}/guides/{r[0]}.html"><b>{esc(r[1]["title"])}</b><span>{esc(r[1]["description"])}</span></a></li>' for r in rel)
        toc_html = ("<nav class='toc' aria-label='목차'><b>이 글의 순서</b><ol>" +
                    "".join(f'<li><a href="#s{j + 1}">{_inline(t, S)}</a></li>' for j, t in enumerate(toc)) + "</ol></nav>")
        faq_html = "".join(f'<details class="faq"><summary>{esc(q)}</summary><p>{esc(a)}</p></details>' for q, a in faq)
        page_body = f"""<div class="crumb"><a href="{BASE}/">홈</a> › <a href="{BASE}/guides/">가이드</a> › {esc(label)}</div>
<h1>{esc(title)}</h1>
<p class="sub">{esc(desc)}</p>
{toc_html}
<div class="prose">{"".join(parts)}</div>
{('<section><h2>자주 묻는 질문</h2>' + faq_html + '</section>') if faq else ''}
<section><h2>같이 읽을 글</h2><ul class="guidelist">{rel_html}</ul>
<p class="more">근거 숫자는 <a href="{BASE}/stats.html">통계 페이지</a>에서 표로 볼 수 있고, 선수별 값은 <a href="{BASE}/">선수 목록</a>에서 찾을 수 있습니다.</p></section>"""
        art = {"@context": "https://schema.org", "@type": "Article", "headline": title, "description": desc,
               "author": {"@id": B.ORG_ID}, "publisher": {k: v for k, v in B.ORG_LD.items() if k != "@context"},
               "datePublished": "2026-12-09", "image": BASE + "/og.png", "mainEntityOfPage": url, "inLanguage": "ko"}
        ld = [art] + ([B.faq_ld(faq)] if faq else [])
        (ROOT / "guides" / f"{slug}.html").write_text(
            B.page(g, f"{title} | 프로셋업", desc, page_body, url, ld,
                   crumbs=[("홈", BASE + "/"), ("가이드", BASE + "/guides/"), (label, url)]), encoding="utf-8")
        urls.append(url)
        metas.append((slug, title, desc))
    return urls, metas


def _plain(a, S):
    return re.sub(r"<[^>]+>", "", _inline(a, S).replace("&amp;", "&"))


# ───────────── 가이드 목록 ─────────────
def guides_hub(src_metas):
    g = B.site_g("guides", "가이드 모음")
    gdir = ROOT / "guides"
    existing = []
    for f in sorted(gdir.glob("*.html")):
        if f.name == "index.html" or f.stem in {m[0] for m in src_metas}:
            continue
        t = f.read_text(encoding="utf-8")
        ti = re.search(r"<title>(.*?)</title>", t, re.S)
        ds = re.search(r'<meta name="description" content="([^"]*)"', t)
        existing.append((f.stem, html.unescape(ti.group(1)).replace(" | 프로셋업", "") if ti else f.stem, html.unescape(ds.group(1)) if ds else ""))
    groups = [
        ("감도와 마우스", ["dpi-edpi-explained", "lol-mouse-sensitivity", "valorant-sensitivity-guide", "mouse-weight-grip", "wireless-vs-wired-mouse",
                          "mouse-polling-rate", "mouse-acceleration", "adc-mouse", "mouse-brand-share"]),
        ("키보드·모니터·패드·헤드셋", ["hall-effect-keyboard-guide", "keyboard-size-60-75-tkl", "monitor-refresh-rate", "monitor-size-resolution",
                                  "lol-monitor", "mousepad-size-surface", "headset-wired-wireless"]),
        ("프로 사용률 순위", ["mouse", "keyboard", "monitor", "headset", "mousepad"]),
        ("고르는 법과 데이터 읽기", ["first-gaming-setup-checklist", "budget-pro-setup", "how-to-read-pro-gear-data", "valorant-gear-trends", "lck-vs-vct-gear-comparison"]),
    ]
    allm = {m[0]: m for m in src_metas + existing}
    used, secs = set(), ""
    for gname, slugs in groups:
        lis = ""
        for s in slugs:
            if s in allm:
                used.add(s)
                lis += f'<li><a href="{BASE}/guides/{s}.html"><b>{esc(allm[s][1])}</b><span>{esc(allm[s][2])}</span></a></li>'
        if lis:
            secs += f'<section><h2>{gname}</h2><ul class="guidelist">{lis}</ul></section>'
    rest = [m for k, m in allm.items() if k not in used]
    if rest:
        secs += '<section><h2>그 밖의 글</h2><ul class="guidelist">' + "".join(
            f'<li><a href="{BASE}/guides/{m[0]}.html"><b>{esc(m[1])}</b><span>{esc(m[2])}</span></a></li>' for m in rest) + "</ul></section>"
    n = len(allm)
    title = f"게이밍 장비 가이드 {n}편 — 프로 감도·마우스·키보드·모니터 고르는 법"
    desc = f"LCK·VCT 프로 선수 데이터를 근거로 DPI·감도, 마우스, 키보드, 모니터, 헤드셋 고르는 법을 정리한 가이드 {n}편 목록."
    body = f"""<div class="crumb"><a href="{BASE}/">홈</a> › 가이드</div>
<h1>{esc(title)}</h1>
<p class="sub">가이드마다 이 사이트가 모은 프로 선수 데이터에서 계산한 숫자를 근거로 씁니다. 프로가 쓴다는 사실은 참고일 뿐 정답이 아니므로,
각 글은 개념, 판단 기준, 데이터가 보여 주는 경향, 흔한 착오 순서로 구성했습니다. 숫자의 기준과 표본 수는 <a href="{BASE}/stats.html">통계 페이지</a>에 있습니다.</p>
{secs}"""
    u = BASE + "/guides/"
    (gdir / "index.html").write_text(B.page(g, title + " | 프로셋업", desc, body, u,
                                            {"@context": "https://schema.org", "@type": "CollectionPage", "name": title},
                                            crumbs=[("홈", BASE + "/"), ("가이드", u)]), encoding="utf-8")
    return [u], n


# ───────────── 통계 ─────────────
def stats_page(S, T):
    g = B.site_g("stats", "집계 기준 " + (B.raw_meta(B.all_games()[0])[0] or ""))
    def tbl(key, cols):
        rows = T.get(key) or []
        if not rows:
            return ""
        th = "".join(f"<th>{c}</th>" for c in cols)
        tr = "".join("<tr>" + "".join(f'<td{" class=num" if j else ""}>{esc(c)}</td>' for j, c in enumerate(r)) + "</tr>" for r in rows)
        return f'<div class="cmp cmp-plain"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'
    cat_secs = ""
    for key, lab in (("lck", "LCK"), ("vct", "VCT")):
        for cat, cl in B.GEAR_LABELS[:3]:
            rows = T.get(f"{key}_{cat}_top") or []
            if not rows:
                continue
            tot = int(S[f"{key}_{cat}_n"])
            items = [(esc(r[0]), f"{r[1]} · {r[2]}", int(r[1][:-1]) / int(rows[0][1][:-1])) for r in rows[:6]]
            cat_secs += f'<div><h3 class="lg">{lab} {cl} · 확인 {tot}명</h3>{bars_html(items)}</div>'
    body = f"""<div class="crumb"><a href="{BASE}/">홈</a> › 통계</div>
<h1>프로 선수 장비·감도 통계 — LCK {S['n_lck']}명, VCT {S['n_vct']}명 집계</h1>
<p class="sub">프로셋업이 모은 공개 자료를 합산한 숫자입니다. 값이 확인된 선수만 세기 때문에 항목마다 표본 수가 다르고,
표본이 적은 항목은 중앙값보다 분포의 모양을 보는 편이 안전합니다. 가이드의 근거 숫자도 모두 이 표에서 나옵니다.</p>
<section><h2>롤 LCK DPI 분포</h2>
<p>DPI가 확인된 LCK 선수 {S['lck_dpi_n']}명의 중앙값은 {S['lck_dpi_median']}, 평균은 {S['lck_dpi_mean']}이고 가장 낮은 값은 {S['lck_dpi_min']}, 가장 높은 값은 {S['lck_dpi_max']}입니다.
800 이하가 {S['lck_dpi_le800']}, 801~1,600이 {S['lck_dpi_800_1600']}, 1,600 초과가 {S['lck_dpi_gt1600']}입니다.</p>
{tbl('lck_dpi_hist', ['DPI 구간', '인원', '비율'])}
<h3>포지션별</h3>
{tbl('lck_dpi_role', ['포지션', '인원', '평균 DPI', '중앙값'])}
<p class="note">포지션별 인원이 3~6명이라 평균이 한두 명에 크게 움직입니다. 해상도는 확인된 {S.get('lck_res_n', '0')}명 중 {S.get('lck_res_top_share', '-')}가 {S.get('lck_res_top', '-')}입니다.</p></section>
<section><h2>발로란트 VCT eDPI 분포</h2>
<p>eDPI가 계산되는 VCT 선수 {S['vct_edpi_n']}명의 중앙값은 {S['vct_edpi_median']}, 하위 25%선은 {S['vct_edpi_q1']}, 상위 25%선은 {S['vct_edpi_q3']}입니다.
중앙값 기준 360° 회전에 필요한 마우스 이동은 약 {S['vct_edpi_cm360_median']}cm입니다. DPI는 800이 {S['vct_dpi_800']}, 1,600이 {S['vct_dpi_1600']}, 400이 {S['vct_dpi_400']}입니다.</p>
{tbl('vct_edpi_hist', ['eDPI 구간', '인원', '비율'])}</section>
<section><h2>가장 많이 쓰는 장비</h2>
<p>같은 모델의 색상·에디션은 합산했습니다. 막대는 1위를 기준으로 한 상대 길이입니다.</p>{cat_secs}
<p class="more">제품별 사용 선수는 <a href="{BASE}/gear/">장비 목록</a>, 전체 순위와 구매 링크는 <a href="{BASE}/rankings.html">랭킹</a>에 있습니다.</p></section>
<section><h2>브랜드 점유</h2>
<p>마우스는 LCK에서 {S['lck_mouse_brand1']} {S['lck_mouse_brand1_share']}, VCT에서 {S['vct_mouse_brand1']} {S['vct_mouse_brand1_share']}와 {S['vct_mouse_brand2']} {S['vct_mouse_brand2_share']}가 나뉩니다.
키보드는 VCT에서 {S['vct_keyboard_brand1']}가 {S['vct_keyboard_brand1_share']}를 차지하고, LCK는 {S['lck_keyboard_brand1']}가 {S['lck_keyboard_brand1_share']}입니다.
모니터는 VCT에서 {S['vct_monitor_brand1']}가 {S['vct_monitor_brand1_share']}입니다.</p>
{tbl('vct_keyboard_brand', ['VCT 키보드 브랜드', '인원', '비율'])}
{tbl('lck_mouse_brand', ['LCK 마우스 브랜드', '인원', '비율'])}</section>
<section><h2>집계 기준</h2><div class="tipbox"><ul>
<li>대상: LCK 10개 팀 선수와 VCT 프랜차이즈 팀 선수. 해외 LoL 선수는 LCK 통계에서 뺍니다.</li>
<li>한 선수가 한 항목에 한 모델을 쓴다고 보고, 값이 있는 선수만 분모에 넣습니다.</li>
<li>대회 지급 모니터·헤드셋은 개인 장비로 보지 않아 제외합니다.</li>
<li>출처와 신뢰도는 선수 페이지에 있고, 수집 방법은 <a href="{BASE}/about.html">소개</a>와 <a href="{BASE}/data.html">데이터셋</a> 페이지에 있습니다.</li></ul></div></section>"""
    u = BASE + "/stats.html"
    title = f"프로 선수 장비·감도 통계 — LCK {S['n_lck']}명·VCT {S['n_vct']}명 DPI·eDPI 분포"
    desc = f"LCK DPI 중앙값 {S['lck_dpi_median']}, VCT eDPI 중앙값 {S['vct_edpi_median']}. 프로가 많이 쓰는 마우스·키보드·모니터 점유율과 브랜드 비율을 표로 정리했습니다."
    (ROOT / "stats.html").write_text(B.page(g, title + " | 프로셋업", desc, body, u,
                                            {"@context": "https://schema.org", "@type": "WebPage", "name": title},
                                            crumbs=[("홈", BASE + "/"), ("통계", u)]), encoding="utf-8")
    return [u]


# ───────────── 개인정보처리방침·문의 ─────────────
def policy_pages():
    g = B.site_g("privacy", "개인정보처리방침 · 문의")
    urls = []
    body = f"""<div class="crumb"><a href="{BASE}/">홈</a> › 개인정보처리방침</div>
<h1>개인정보처리방침</h1>
<p class="sub">프로셋업(이하 사이트)은 회원가입·로그인·댓글이 없는 정보 사이트입니다. 방문자에게 이름, 연락처, 계정 정보를 받지 않으며,
아래에 적은 광고·제휴·집계 도구를 통해서만 방문 정보가 처리됩니다. 이 방침은 루트 소개 페이지(dugout26.github.io)와 프로셋업(dugout26.github.io/prosetup/)에 함께 적용됩니다. 시행일 2027-01-01.</p>
<section><h2>사이트가 직접 수집하는 정보</h2>
<p>페이지를 열 때 경로, 유입 사이트의 호스트, 방문 횟수만 익명으로 집계합니다. 이 집계는 쿠키를 쓰지 않고 IP 주소와 기기 식별값을 저장하지 않습니다.
어느 글이 읽히는지 알아 내용을 고치는 데만 씁니다. 제보 양식(구글 폼)을 통해 보낸 내용은 구글 폼 서비스에 저장되며, 정정·반영 확인 외의 목적으로 쓰지 않습니다.</p></section>
<section><h2>구글 애드센스와 쿠키</h2>
<p>사이트는 Google AdSense로 광고를 게재합니다. Google을 포함한 제3자 광고 공급업체는 쿠키를 사용해 이 사이트나 다른 사이트에 대한 이전 방문 기록을 바탕으로 광고를 게재할 수 있습니다.
Google은 맞춤 광고에 DoubleClick 쿠키를 포함한 광고 쿠키를 사용합니다.
Google의 광고 쿠키 사용으로 Google과 파트너는 방문자의 인터넷 사용 기록에 따라 광고를 게재할 수 있습니다.
방문자는 <a href="https://adssettings.google.com" rel="noopener">Google 광고 설정</a>에서 맞춤 광고를 끄거나,
<a href="https://www.aboutads.info" rel="noopener">www.aboutads.info</a>에서 제3자 공급업체의 맞춤 광고용 쿠키 사용을 거부할 수 있습니다.
Google이 광고 쿠키를 쓰는 방식은 <a href="https://policies.google.com/technologies/ads" rel="noopener">Google 광고 정책</a>에 설명되어 있습니다.</p></section>
<section><h2>쿠팡 파트너스</h2>
<p>사이트의 구매 링크는 쿠팡 파트너스 활동의 일환이며, 링크를 통해 구매가 이루어지면 사이트가 일정액의 수수료를 받습니다. 구매자가 내는 가격은 달라지지 않습니다.
링크를 누르면 쿠팡이 구매 추적을 위해 쿠키를 설정할 수 있고, 이 쿠키는 쿠팡의 개인정보처리방침에 따라 처리됩니다. 링크가 있는지 여부는 순위·집계에 영향을 주지 않습니다.</p></section>
<section><h2>글꼴과 외부 서비스</h2>
<p>본문 글꼴(Pretendard)은 jsDelivr CDN에서 불러옵니다. 이때 방문자의 IP 주소가 CDN 사업자에게 전달될 수 있습니다. 사이트 소스와 이슈 관리는 GitHub에서 하며,
GitHub Pages가 사이트를 제공하므로 접속 기록이 GitHub의 정책에 따라 처리될 수 있습니다.</p></section>
<section><h2>서비스별로 어떤 정보가 어디서 처리되나</h2><div class="cmp"><table><thead><tr><th>서비스</th><th>목적</th><th>처리될 수 있는 정보</th></tr></thead><tbody>
<tr><td>방문 집계(blog.mound.run)</td><td>글별 조회 파악</td><td>경로, 유입 호스트, 횟수. 쿠키·IP 저장 없음</td></tr>
<tr><td>Google AdSense</td><td>광고 게재·측정</td><td>쿠키, 광고 식별자, 방문 기록. Google 정책 적용</td></tr>
<tr><td>쿠팡 파트너스</td><td>구매 추적·수수료 정산</td><td>링크 클릭 시 쿠팡이 설정하는 쿠키</td></tr>
<tr><td>jsDelivr CDN</td><td>글꼴 전달</td><td>요청 시 IP 주소</td></tr>
<tr><td>GitHub Pages·이슈</td><td>사이트 제공, 문의 접수</td><td>접속 기록, 이슈에 직접 적은 내용</td></tr></tbody></table></div></section>
<section><h2>보관과 이용자의 권리</h2>
<p>사이트가 직접 보관하는 개인정보는 없습니다. 문의 이슈에 적은 내용은 GitHub에 남으므로 개인정보는 적지 마세요. 이미 남긴 이슈를 지워 달라는 요청은 같은 이슈에 적으면 확인 후 닫거나 내용을 지웁니다.
광고·제휴 쿠키는 위에서 안내한 설정 페이지와 브라우저 설정으로 직접 관리할 수 있습니다.</p></section>
<section><h2>쿠키를 줄이고 싶다면</h2>
<p>브라우저 설정에서 쿠키를 차단하거나 삭제할 수 있습니다. 광고 쿠키를 막아도 사이트의 글과 표는 그대로 볼 수 있습니다.</p></section>
<section><h2>아동</h2><p>사이트는 만 14세 미만 아동을 대상으로 정보를 수집하지 않으며, 맞춤 광고 설정은 위의 Google 광고 설정에서 조정할 수 있습니다.</p></section>
<section><h2>문의와 변경</h2>
<p>처리방침에 대한 질문은 <a href="{BASE}/contact.html">문의 페이지</a>의 GitHub 이슈로 받습니다. 내용이 바뀌면 이 페이지의 시행일을 고쳐 알립니다.</p></section>"""
    u = BASE + "/privacy.html"
    (ROOT / "privacy.html").write_text(B.page(g, "개인정보처리방침 | 프로셋업", "프로셋업의 개인정보처리방침. 방문 집계, 구글 애드센스 쿠키, 쿠팡 파트너스 쿠키와 거부 방법을 안내합니다.",
                                              body, u, {"@context": "https://schema.org", "@type": "WebPage", "name": "개인정보처리방침"},
                                              crumbs=[("홈", BASE + "/"), ("개인정보처리방침", u)]), encoding="utf-8")
    urls.append(u)
    body = f"""<div class="crumb"><a href="{BASE}/">홈</a> › 문의</div>
<h1>문의·정정 요청</h1>
<p class="sub">틀린 장비 정보, 바뀐 로스터, 삭제를 원하는 내용, 사이트에 대한 질문은 GitHub 이슈로 받습니다.
개인 메일이나 전화는 받지 않습니다. 이슈는 누구나 볼 수 있으니 개인정보는 적지 마세요.</p>
<section><h2>어디로 보내나</h2><ul class="guidelist">
<li><a href="{ISSUES}?title=%5B%EC%A0%95%EC%A0%95%5D+%EC%84%A0%EC%88%98+%EC%9E%A5%EB%B9%84+%EC%A0%95%EB%B3%B4" rel="noopener"><b>장비·세팅 정정·추가 제보</b><span>선수 이름, 장비 항목, 근거 링크(날짜 확인 가능한 것)를 적어 주세요.</span></a></li>
<li><a href="{ISSUES}?title=%5B%EB%AC%B8%EC%9D%98%5D" rel="noopener"><b>사이트 문의·오류 신고</b><span>깨진 링크, 잘못 보이는 화면, 개인정보처리방침 관련 질문.</span></a></li>
<li><a href="{ISSUES}?title=%5B%EC%82%AD%EC%A0%9C%5D" rel="noopener"><b>삭제 요청</b><span>본인 또는 소속 관계자임을 밝히고 삭제할 페이지 주소를 적어 주세요.</span></a></li></ul></section>
<section><h2>제보가 반영되는 기준</h2><div class="tipbox"><ul>
<li>근거 링크를 직접 열어 확인되는 값만 반영합니다. 기억에 의존한 제보는 반영하지 못합니다.</li>
<li>선수·팀·제조사 공식 자료는 신뢰도 '확실', 정리 사이트 한 곳은 '보통', 날짜가 없거나 오래된 자료는 '낮음'으로 표시합니다.</li>
<li>기존 값과 충돌하면 더 최근 자료를 따르고, 갱신 날짜를 <a href="{BASE}/data.html">데이터셋 페이지</a>의 이력에 남깁니다.</li>
<li>답변 시한을 약속하지는 못하지만, 확인된 정정은 다음 갱신 때 반영합니다.</li></ul></div></section>
<section><h2>자주 묻는 질문</h2>
<details class="faq"><summary>선수 본인이나 팀 관계자인데 값을 바꾸고 싶습니다</summary><p>삭제·정정 이슈에 소속과 바꿀 페이지 주소를 적어 주세요. 공식 계정이나 팀 발표 링크가 있으면 신뢰도 '확실'로 반영합니다.</p></details>
<details class="faq"><summary>장비 가격이나 재고를 알려 줄 수 있나요</summary><p>가격과 재고는 쿠팡에서 실시간으로 달라져 사이트에 적지 않습니다. 구매 버튼을 누르면 쿠팡 상품 페이지에서 확인할 수 있습니다.</p></details>
<details class="faq"><summary>제휴·광고 제안도 받나요</summary><p>같은 문의 이슈에 남겨 주세요. 다만 집계와 순위는 프로 사용 데이터로만 정하므로 제안 때문에 바뀌지 않습니다.</p></details></section>
<section><h2>같이 보면 좋은 곳</h2><p>수집 방법과 운영 원칙은 <a href="{BASE}/about.html">사이트 소개</a>, 광고·쿠키 처리는 <a href="{BASE}/privacy.html">개인정보처리방침</a>,
사진·영상을 첨부하려면 <a href="{B.GFORM_URL}" rel="noopener">구글 폼</a>이 편합니다.</p></section>"""
    u = BASE + "/contact.html"
    (ROOT / "contact.html").write_text(B.page(g, "문의·정정 요청 | 프로셋업", "프로셋업에 정정, 삭제, 문의를 보내는 방법. GitHub 이슈로 받으며 개인 메일은 받지 않습니다.",
                                              body, u, {"@context": "https://schema.org", "@type": "ContactPage", "name": "문의"},
                                              crumbs=[("홈", BASE + "/"), ("문의", u)]), encoding="utf-8")
    urls.append(u)
    return urls


# ───────────── 얇은 페이지 정책 ─────────────
def policy(urls):
    """main 본문이 MIN_INDEX자 미만이면 noindex,follow. (색인 URL, noindex URL, 글자수 {url: n}) 반환."""
    keep, thin, lens = [], [], {}
    for u in urls:
        rel = u[len(BASE):].lstrip("/")
        f = ROOT / (rel + "index.html" if rel == "" or rel.endswith("/") else rel)
        if not f.exists():
            continue
        t = f.read_text(encoding="utf-8")
        m = re.search(r"<main>(.*?)</main>", t, re.S)
        n = text_len(m.group(1) if m else t)
        lens[u] = n
        if 'content="noindex' in t:
            thin.append(u)
        elif n < MIN_INDEX:
            f.write_text(t.replace('<meta name="robots" content="max-image-preview:large">',
                                   '<meta name="robots" content="noindex,follow">').replace(ADSENSE_SCRIPT, ''), encoding="utf-8")
            thin.append(u)
        else:
            keep.append(u)
    return keep, thin, lens
