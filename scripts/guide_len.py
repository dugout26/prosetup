#!/usr/bin/env python3
"""guides_src/*.md 원고의 치환 후 글자 수(공백 제외)와 미정의 {{키}}를 검사한다.
사용: python3 scripts/guide_len.py [slug ...]"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import sitestats
S, T = sitestats.get()
files = [ROOT / "guides_src" / f"{a}.md" for a in sys.argv[1:]] or sorted((ROOT / "guides_src").glob("*.md"))
for f in files:
    t = f.read_text(encoding="utf-8")
    body = t.split("---", 2)[-1]
    bad = []
    def sub(m):
        k = m.group(1)
        if k.startswith("table:"):
            key = k[6:].split("|")[0]
            if key not in T: bad.append(k)
            return "".join("".join(r) for r in T.get(key, []))
        if k.startswith(("gear:", "buy:")):
            return k.split(":", 1)[1]
        if k not in S: bad.append(k)
        return S.get(k, "")
    out = re.sub(r"\{\{([^}]+)\}\}", sub, body)
    n = len(re.sub(r"\s+", "", re.sub(r"[#>*`|-]", "", out)))
    print(f"{f.stem}: {n}자{' ⚠ 부족' if n < 2300 else ''}{' ⚠ 미정의 ' + str(bad) if bad else ''}")
