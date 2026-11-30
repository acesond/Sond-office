#!/usr/bin/env python3
"""#85 잠긴 동안 외부 요청 0건 · 잠금/해제가 사용자 데이터를 지우지 않는지.

  python3 scripts/test-lock-quiet.py [base_url]   (65초 대기 · playwright 필요)
"""
import json, sys
from playwright.sync_api import sync_playwright
BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8811").rstrip("/")
fails = []
def check(n, ok, d=""):
    print(("PASS " if ok else "FAIL ") + n + ("  " + str(d) if d else ""))
    if not ok: fails.append(n)

with sync_playwright() as p:
    b = p.chromium.launch()
    # 1) 잠긴 채 65초 — api.github.com 요청 0
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page()
    reqs, errs = [], []
    pg.on("request", lambda r: reqs.append(r.url) if "api.github.com" in r.url else None)
    pg.on("pageerror", lambda e: errs.append(str(e)[:160]))
    pg.goto(BASE + "/team.html", wait_until="load")
    pg.evaluate("localStorage.setItem('pickle_team_gh_token','fake-token-for-quiet-test')")
    pg.reload(wait_until="load")
    pg.wait_for_timeout(66000)
    pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    pg.evaluate("window.dispatchEvent(new Event('focus'))")
    pg.wait_for_timeout(1500)
    check("잠긴 65초 + 탭 복귀 — GitHub 요청 0건", len(reqs) == 0, reqs[:3])
    check("잠긴 동안 콘솔 오류 0", not errs, errs[:2])
    # 2) 해제 뒤에는 재조회한다 (같은 조건에서 대조)
    pg.evaluate("localStorage.setItem('sond_office_auth_v1', window.__sondAuth.hash)")
    reqs.clear(); pg.reload(wait_until="load"); pg.wait_for_timeout(3000)
    check("해제 뒤에는 GitHub 재조회(대조)", len(reqs) > 0, len(reqs))
    # 3) 잠금이 사용자 데이터를 지우지 않는다
    pg.evaluate("""localStorage.setItem('sond-office-v1', JSON.stringify({memo:'보존 확인'}));
                   localStorage.setItem('pickle_team_prefs', JSON.stringify({x:1}));""")
    pg.click("#sondLockBtn"); pg.wait_for_timeout(300)
    kept = pg.evaluate("""()=>({memo: localStorage.getItem('sond-office-v1'),
                                 prefs: localStorage.getItem('pickle_team_prefs'),
                                 auth: localStorage.getItem('sond_office_auth_v1')})""")
    check("잠금이 다른 저장 데이터는 건드리지 않음",
          kept["memo"] and kept["prefs"] and kept["auth"] is None, kept)
    ctx.close(); b.close()
print("\n== %d FAIL" % len(fails))
sys.exit(1 if fails else 0)
