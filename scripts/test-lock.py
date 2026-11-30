#!/usr/bin/env python3
"""#85 비밀번호 잠금 화면 검증 — 잠금/거부/보기 토글/기억/재잠금/레이아웃.

  python3 scripts/test-lock.py [base_url]

  · 실제 페이지: 잠금 표시·자료 렌더링 차단·잘못된 비밀번호 거부·보기 토글·Enter 제출·가로 넘침·터치 44px
  · 기억된 기기(localStorage 에 해시) : 대표실·피클팀방 모두 열림, 🔒 버튼으로 재잠금
  · 시험용 사본(라우트로 HASH 만 시험 비밀번호 해시로 바꾼 것) : 정답 입력 → 열림 경로
  필요: playwright(chromium), 로컬 서버(예: python3 -m http.server 8811)
"""
import hashlib
import pathlib
import sys

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8811").rstrip("/")
HERE = pathlib.Path(__file__).resolve().parent.parent
REAL_HASH = "2793555c73023ed59676061b54054f385fe8a89ee98e4a724a2f84cb91b89782"
TEST_PW = "test-pass-1234"
TEST_HASH = hashlib.sha256(("sond-auth-v1:" + TEST_PW).encode()).hexdigest()

fails, passes = [], 0


def check(name, ok, detail=""):
    global passes
    if ok:
        passes += 1
        print("PASS " + name + (("  " + str(detail)) if detail else ""))
    else:
        fails.append(name)
        print("FAIL " + name + "  " + str(detail))


def probe(pg, sel):
    return pg.evaluate(
        """(sel)=>{var e=document.querySelector(sel); if(!e) return null;
             var cs=getComputedStyle(e), r=e.getBoundingClientRect();
             return {display:cs.display, w:Math.round(r.width), h:Math.round(r.height),
                     visible:!!(r.width&&r.height)&&cs.display!=='none'};}""", sel)


with sync_playwright() as p:
    br = p.chromium.launch()

    # ---------- 0) 해시·다이제스트 ----------
    ctx = br.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    pg.goto(BASE + "/index.html", wait_until="load")
    d = pg.evaluate("""async()=>{
        var a=await window.__sondAuth.digest('sond-auth-v1:abc');
        var b=window.__sondAuth.digestFallback('sond-auth-v1:abc');
        var c=await window.__sondAuth.digest('sond-auth-v1:');
        var e=window.__sondAuth.digestFallback('한글 비밀번호 1234!@#');
        var f=window.__sondAuth.digestFallback('');
        var g=window.__sondAuth.digestFallback('x'.repeat(200));
        return {a:a,b:b,c:c,e:e,f:f,g:g,hash:window.__sondAuth.hash,key:window.__sondAuth.KEY};}""")
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()
    check("HASH 상수 = 이슈 값", d["hash"] == REAL_HASH, d["hash"])
    check("localStorage 키 이름", d["key"] == "sond_office_auth_v1", d["key"])
    check("crypto.subtle 경로 일치", d["a"] == h("sond-auth-v1:abc"))
    check("SHA-256 직접계산 경로 일치", d["b"] == h("sond-auth-v1:abc"))
    check("빈 입력값 해시 일치", d["c"] == h("sond-auth-v1:"))
    check("한글·기호 해시 일치", d["e"] == h("한글 비밀번호 1234!@#"))
    check("빈 문자열 해시 일치", d["f"] == h(""))
    check("200자 해시 일치", d["g"] == h("x" * 200))
    ctx.close()

    # ---------- 1) 실제 페이지 : 처음 방문은 잠김 ----------
    for page, body_sel in (("index.html", "header.top"), ("team.html", "#app")):
        for vp, lbl in (({"width": 390, "height": 844}, "390"), ({"width": 1280, "height": 900}, "1280")):
            ctx = br.new_context(viewport=vp, is_mobile=(lbl == "390"), has_touch=(lbl == "390"))
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
            pg.goto(BASE + "/" + page, wait_until="load")
            pg.wait_for_timeout(700)
            body = probe(pg, body_sel)
            check("%s %s — 잠금 상태(본문 가림)" % (page, lbl),
                  pg.evaluate("document.documentElement.classList.contains('sond-locked')")
                  and probe(pg, "#sondGate")["visible"] and body["display"] == "none")
            if page == "index.html":
                n = pg.evaluate("document.querySelector('#execGrid') ? document.querySelector('#execGrid').children.length : -1")
            else:
                n = pg.evaluate("document.querySelectorAll('.lb-row').length")
            check("%s %s — 잠긴 동안 자료 렌더링 차단" % (page, lbl), n <= 0, n)

            sw = pg.evaluate("window.innerWidth")
            check("%s %s — 가로 넘침 없음" % (page, lbl), pg.evaluate("document.documentElement.scrollWidth") <= sw)
            sizes = pg.evaluate("""()=>{var r=s=>{var e=document.querySelector(s);if(!e)return null;var b=e.getBoundingClientRect();return [Math.round(b.width),Math.round(b.height)];};
                return {pw:r('#sondPw'), eye:r('#sondEye'), go:r('#sondGo')};}""")
            check("%s %s — 터치 영역 44px 이상" % (page, lbl),
                  min(sizes["pw"][1], sizes["eye"][0], sizes["eye"][1], sizes["go"][1]) >= 44, sizes)

            pg.fill("#sondPw", "wrong-pass")
            pg.click("#sondGo")
            pg.wait_for_timeout(500)
            check("%s %s — 잘못된 비밀번호 거부·잠금 유지" % (page, lbl),
                  "맞지 않습니다" in pg.inner_text("#sondMsg")
                  and pg.evaluate("document.documentElement.classList.contains('sond-locked')")
                  and pg.evaluate("localStorage.getItem('sond_office_auth_v1')") is None)

            t = (pg.get_attribute("#sondPw", "type"),)
            pg.click("#sondEye"); t += (pg.get_attribute("#sondPw", "type"),)
            pg.click("#sondEye"); t += (pg.get_attribute("#sondPw", "type"),)
            check("%s %s — 보기 토글 👁️" % (page, lbl), t == ("password", "text", "password"), t)

            pg.evaluate("document.querySelector('#sondMsg').textContent=''")
            pg.press("#sondPw", "Enter")
            pg.wait_for_timeout(450)
            check("%s %s — Enter 제출" % (page, lbl), "맞지 않습니다" in pg.inner_text("#sondMsg"))
            check("%s %s — 콘솔 오류 없음" % (page, lbl), not errs, errs)
            ctx.close()

    # ---------- 2) 기억된 기기 : 한 번 열면 두 화면 모두 · 🔒 재잠금 ----------
    ctx = br.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    pg.goto(BASE + "/index.html", wait_until="load")
    pg.evaluate("localStorage.setItem('sond_office_auth_v1', window.__sondAuth.hash)")
    pg.reload(wait_until="load")
    pg.wait_for_timeout(900)
    check("기억된 기기 — 대표실 열림",
          not pg.evaluate("document.documentElement.classList.contains('sond-locked')")
          and probe(pg, "#sondGate")["display"] == "none")
    check("기억된 기기 — 대표실 자료 렌더링",
          pg.evaluate("document.querySelector('#execGrid') ? document.querySelector('#execGrid').children.length : -1") > 0)
    pg.goto(BASE + "/team.html", wait_until="load")
    pg.wait_for_timeout(1200)
    check("기억된 기기 — 피클팀방도 바로 열림",
          not pg.evaluate("document.documentElement.classList.contains('sond-locked')"))
    check("기억된 기기 — 피클팀방 자료 렌더링", pg.evaluate("document.querySelectorAll('.lb-row').length") > 0)
    pg.click("#sondLockBtn")
    pg.wait_for_timeout(400)
    check("🔒 버튼 — 즉시 잠금",
          pg.evaluate("document.documentElement.classList.contains('sond-locked')")
          and probe(pg, "#app")["display"] == "none")
    check("🔒 버튼 — 저장된 인증 삭제", pg.evaluate("localStorage.getItem('sond_office_auth_v1')") is None)
    pg.reload(wait_until="load")
    pg.wait_for_timeout(500)
    check("🔒 뒤 새로고침해도 잠김", pg.evaluate("document.documentElement.classList.contains('sond-locked')"))
    ctx.close()

    ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.goto(BASE + "/index.html", wait_until="load")
    pg.evaluate("localStorage.setItem('sond_office_auth_v1', window.__sondAuth.hash)")
    pg.reload(wait_until="load")
    pg.wait_for_timeout(900)
    check("대표실 390(열림) — 가로 넘침 없음", pg.evaluate("document.documentElement.scrollWidth") <= 390)
    check("대표실 390 — 🔒 버튼 있다", probe(pg, "#sondLockBtn")["visible"])
    ctx.close()

    # ---------- 3) 시험용 사본 : 정답 입력 → 열림 경로 ----------
    for page in ("index.html", "team.html"):
        src = (HERE / page).read_text(encoding="utf-8")
        assert REAL_HASH in src, page + " : HASH 상수가 없다"
        body = src.replace(REAL_HASH, TEST_HASH)
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        def _serve(route):   # 시험용 사본을 그대로 돌려준다(서버에 파일을 두지 않는다)
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)
        ctx.route("**/__lock_harness__/*.html", _serve)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(BASE + "/__lock_harness__/" + page, wait_until="domcontentloaded")
        pg.wait_for_timeout(500)
        pg.fill("#sondPw", TEST_PW)
        pg.press("#sondPw", "Enter")
        pg.wait_for_timeout(800)
        check("시험 사본 %s — 정답 입력 → 잠금 해제" % page,
              not pg.evaluate("document.documentElement.classList.contains('sond-locked')")
              and pg.evaluate("localStorage.getItem('sond_office_auth_v1')") == TEST_HASH)
        check("시험 사본 %s — 열린 뒤 자료 렌더링" % page,
              pg.evaluate("document.querySelectorAll('.lb-row, #execGrid > *').length") > 0)
        check("시험 사본 %s — 오류 없음" % page, not errs, errs)
        ctx.close()

    br.close()

print("\n== 결과 : %d PASS / %d FAIL" % (passes, len(fails)))
if fails:
    print("실패: " + ", ".join(fails))
    sys.exit(1)
