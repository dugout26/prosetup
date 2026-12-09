"""사이트 데이터 통계 — 가이드·통계 페이지가 같은 숫자를 쓰도록 한 곳에서 계산한다.

build.py의 로더(load_players·collect_gear)를 그대로 쓰고, 값은 전부 data/raw/*의 선수 데이터에서만 나온다.
스칼라는 {{key}} 로, 표는 {{table:key}} 로 가이드 원고(guides_src/*.md)에서 꺼낸다.
"""
import statistics as st
from collections import Counter

import build as B


def _pct(n, d):
    return f"{round(100 * n / d)}%" if d else "-"


def _fmt(v):
    return f"{v:,.0f}" if abs(v - round(v)) < 0.05 else f"{v:,.1f}"


def _players(g, core_only=True):
    teams, meta = B.load_players(g)
    core = set(g.get("team_order") or teams) if core_only else set(teams)
    return [p for c, ps in teams.items() if c in core for p in ps]


def _models(players, cat):
    c = Counter()
    for p in players:
        e = (p.get("gear") or {}).get(cat)
        if e and e.get("value"):
            c[B.model_base(B.prod_name(e["value"]))] += 1
    return c


def _merge_ci(c):
    """대소문자만 다른 표기를 합친다(표시는 가장 많이 쓰인 표기)."""
    best, tot = {}, Counter()
    for k, v in c.items():
        tot[k.casefold()] += v
        if k.casefold() not in best or v > c[best[k.casefold()]]:
            best[k.casefold()] = k
    return Counter({best[k]: v for k, v in tot.items()})


def compute():
    B.collect_gear()
    games = {g["key"]: dict(B.GAMES_CFG["games"][g["key"]], key=g["key"]) for g in B.all_games()}
    lol, val = games["lol"], games["valorant"]
    lp, vp = _players(lol), _players(val, core_only=False)
    S, T = {}, {}   # 스칼라, 표(행 리스트)

    S["n_lck"] = str(len(lp))
    S["n_vct"] = str(len(vp))
    S["n_all"] = str(len(lp) + len(vp))
    S["n_lck_gear"] = str(sum(1 for p in lp if any((p.get("gear") or {}).get(k, None) for k, _ in B.GEAR_LABELS)))
    S["n_products"] = str(len(B.PRODUCTS))
    S["n_gear_pages"] = str(len(B.GEAR_URL))

    # ── LCK DPI·감도 ──
    dp = [B.sval(p, "dpi") for p in lp if B.sval(p, "dpi")]
    S["lck_dpi_n"] = str(len(dp))
    if dp:
        S["lck_dpi_median"] = _fmt(st.median(dp))
        S["lck_dpi_mean"] = _fmt(st.mean(dp))
        S["lck_dpi_min"] = _fmt(min(dp))
        S["lck_dpi_max"] = _fmt(max(dp))
        S["lck_dpi_le800"] = _pct(sum(1 for x in dp if x <= 800), len(dp))
        S["lck_dpi_800_1600"] = _pct(sum(1 for x in dp if 800 < x <= 1600), len(dp))
        S["lck_dpi_gt1600"] = _pct(sum(1 for x in dp if x > 1600), len(dp))
        S["lck_dpi_800"] = str(sum(1 for x in dp if x == 800))
        T["lck_dpi_hist"] = [[f"{a}~{b}", str(sum(1 for x in dp if a <= x < b)), _pct(sum(1 for x in dp if a <= x < b), len(dp))]
                              for a, b in ((0, 800), (800, 1200), (1200, 1600), (1600, 2000), (2000, 99999))]
        T["lck_dpi_hist"][0][0] = "800 미만"; T["lck_dpi_hist"][1][0] = "800~1,199"
        T["lck_dpi_hist"][2][0] = "1,200~1,599"; T["lck_dpi_hist"][3][0] = "1,600~1,999"; T["lck_dpi_hist"][4][0] = "2,000 이상"
    roles = [("top", "탑"), ("jungle", "정글"), ("mid", "미드"), ("adc", "원딜"), ("support", "서포터")]
    rows = []
    for r, lab in roles:
        xs = [B.sval(p, "dpi") for p in lp if {"bot": "adc"}.get(p["role"], p["role"]) == r and B.sval(p, "dpi")]
        if xs:
            rows.append([lab, str(len(xs)), _fmt(st.mean(xs)), _fmt(st.median(xs))])
            S[f"lck_dpi_{r}"] = _fmt(st.mean(xs))
            S[f"lck_dpi_{r}_n"] = str(len(xs))
    T["lck_dpi_role"] = rows
    res = Counter(((p.get("settings") or {}).get("resolution") or {}).get("value") for p in lp)
    res.pop(None, None)
    if res:
        top, n = res.most_common(1)[0]
        S["lck_res_top"] = top
        S["lck_res_top_share"] = _pct(n, sum(res.values()))
        S["lck_res_n"] = str(sum(res.values()))

    # ── VCT eDPI ──
    ed = []
    for p in vp:
        e = B.sval(p, "edpi") or ((B.sval(p, "dpi") or 0) * (B.sval(p, "in_game_sens") or 0)) or None
        if e:
            ed.append(e)
    S["vct_edpi_n"] = str(len(ed))
    if ed:
        ed.sort()
        q = st.quantiles(ed, n=4)
        S["vct_edpi_median"] = _fmt(st.median(ed))
        S["vct_edpi_mean"] = _fmt(st.mean(ed))
        S["vct_edpi_q1"], S["vct_edpi_q3"] = _fmt(q[0]), _fmt(q[2])
        S["vct_edpi_min"], S["vct_edpi_max"] = _fmt(ed[0]), _fmt(ed[-1])
        S["vct_edpi_cm360_median"] = f"{2.54 * 360 / (st.median(ed) * 0.07):.1f}"
        T["vct_edpi_hist"] = [[lab, str(sum(1 for x in ed if a <= x < b)), _pct(sum(1 for x in ed if a <= x < b), len(ed))]
                               for lab, a, b in (("200 미만", 0, 200), ("200~299", 200, 300), ("300~399", 300, 400),
                                                 ("400~499", 400, 500), ("500 이상", 500, 99999))]
        S["vct_edpi_200_400"] = _pct(sum(1 for x in ed if 200 <= x < 400), len(ed))
    vd = [B.sval(p, "dpi") for p in vp if B.sval(p, "dpi")]
    S["vct_dpi_n"] = str(len(vd))
    if vd:
        S["vct_dpi_800"] = _pct(sum(1 for x in vd if x == 800), len(vd))
        S["vct_dpi_400"] = _pct(sum(1 for x in vd if x == 400), len(vd))
        S["vct_dpi_1600"] = _pct(sum(1 for x in vd if x == 1600), len(vd))

    # ── 카테고리별 모델 순위(LCK·VCT) ──
    for key, pl in (("lck", lp), ("vct", vp)):
        for cat, lab in B.GEAR_LABELS:
            c = _merge_ci(_models(pl, cat))
            tot = sum(c.values())
            S[f"{key}_{cat}_n"] = str(tot)
            top = c.most_common(8)
            T[f"{key}_{cat}_top"] = [[m, f"{n}명", _pct(n, tot)] for m, n in top]
            if top:
                S[f"{key}_{cat}_top1"] = top[0][0]
                S[f"{key}_{cat}_top1_n"] = str(top[0][1])
                S[f"{key}_{cat}_top1_share"] = _pct(top[0][1], tot)
            if len(top) > 1:
                S[f"{key}_{cat}_top2"] = top[1][0]
                S[f"{key}_{cat}_top2_n"] = str(top[1][1])
            brands = Counter()
            for m, n in c.items():
                brands[m.split()[0]] += n
            bt = brands.most_common(6)
            T[f"{key}_{cat}_brand"] = [[b, f"{n}명", _pct(n, tot)] for b, n in bt]
            if bt:
                S[f"{key}_{cat}_brand1"] = bt[0][0]
                S[f"{key}_{cat}_brand1_share"] = _pct(bt[0][1], tot)
            if len(bt) > 1:
                S[f"{key}_{cat}_brand2"] = bt[1][0]
                S[f"{key}_{cat}_brand2_share"] = _pct(bt[1][1], tot)
            S[f"{key}_{cat}_models"] = str(len(c))

    # ── 키보드 계열(이름 기준) ──
    for key, pl in (("lck", lp), ("vct", vp)):
        kb = [(p.get("gear") or {}).get("keyboard") for p in pl]
        kb = [e["value"] for e in kb if e and e.get("value")]
        w = sum(1 for v in kb if "wooting" in v.lower())
        he = sum(1 for v in kb if "wooting" in v.lower() or " he" in v.lower() + " " or "huntsman v3" in v.lower() or "apex pro" in v.lower())
        S[f"{key}_kb_wooting"] = str(w)
        S[f"{key}_kb_wooting_share"] = _pct(w, len(kb))
        S[f"{key}_kb_analog"] = str(he)
        S[f"{key}_kb_analog_share"] = _pct(he, len(kb))
        sz = Counter()
        for v in kb:
            l = v.lower()
            sz["60%" if any(x in l for x in ("60he", "mini", "ev63", "k65", "alloy origins 60", "apex pro mini")) else
               "75%·80%" if any(x in l for x in ("80he", "falchion", "ev75", "made68", "mad 75")) else
               "TKL" if "tkl" in l else "기타·풀배열"] += 1
        T[f"{key}_kb_size"] = [[k, f"{n}명", _pct(n, len(kb))] for k, n in sz.most_common()]
    return S, T


_CACHE = None


def get():
    global _CACHE
    if _CACHE is None:
        _CACHE = compute()
    return _CACHE


if __name__ == "__main__":
    S, T = get()
    for k in sorted(S):
        print(f"{k} = {S[k]}")
    for k in sorted(T):
        print(k, T[k])
