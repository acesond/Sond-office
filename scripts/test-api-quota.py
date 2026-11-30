#!/usr/bin/env python3
"""#87 대표실 'AI API 잔여·한도' 브라우저 검증 — 상태 배지·점검 버튼·기준액·링크·레이아웃.

  python3 scripts/test-api-quota.py [base_url]

  · 상태 점검은 무료 모델 목록 조회(GET)만 — 요청이 1건씩, 본문(POST) 없이 나가는지
  · 응답별 배지: 정상 / 크레딧 부족(429 insufficient_quota, 402) / 한도 초과(429) / 키 오류(401) / 확인 실패(연결 실패)
  · 응답 헤더가 읽히면 잔여 한도 표시, 안 읽히면 CORS 미노출 안내
  · 점검이 앱 사용량(토큰·비용)을 건드리지 않는지
  · 충전 기준액 입력 → 앱 내 추정 잔여액 자동 차감(localStorage), 비우면 '기준액 미입력'
  · 3사 공식 Billing·Usage 링크(target=_blank rel=noopener noreferrer)
  · 390×844 · 1280×900 가로 넘침 0 · 콘솔 오류 0 · 누적 사용량 표
필요: playwright(chromium), 로컬 서버(예: python3 -m http.server 8811)
"""
import json
import sys

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8811").rstrip("/")
fails, passes = [], 0


def check(name, ok, detail=""):
    global passes
    if ok:
        passes += 1
        print("PASS " + name + (("  " + str(detail)) if detail else ""))
    else:
        fails.append(name)
        print("FAIL " + name + "  " + str(detail))


STUB = """
window.__calls = [];
window.__mock = { anthropic:{status:200, body:'{"data":[]}', headers:{"anthropic-ratelimit-requests-limit":"5000","anthropic-ratelimit-requests-remaining":"4980"}},
                  openai:{status:200, body:'{"data":[]}', headers:{"x-ratelimit-limit-requests":"10000","x-ratelimit-remaining-requests":"9876"}},
                  google:{status:200, body:'{"models":[]}', headers:{}} };
window.fetch = function(url, opts){
  var u = String(url);
  var who = /api\\.anthropic\\.com/.test(u) ? "anthropic" : (/api\\.openai\\.com/.test(u) ? "openai" : "google");
  window.__calls.push({ provider: who, url: u, method: (opts && opts.method) || "GET",
                        body: (opts && opts.body) ? String(opts.body) : null });
  var m = window.__mock[who];
  var h = new Headers();
  Object.keys(m.headers || {}).forEach(function(k){ h.set(k, m.headers[k]); });
  return Promise.resolve(new Response(m.body, { status: m.status, headers: h }));
};
"""
AUTH = "localStorage.setItem('sond_office_auth_v1', window.__sondAuth.hash)"


def seed(pg, keys=True, usage=None):
    pg.goto(BASE + "/index.html", wait_until="load")
    pg.evaluate(AUTH)
    if keys:
        pg.evaluate("""()=>{
            localStorage.setItem('sond-office-ai-keys-v1', JSON.stringify({
              anthropic:{key:'sk-ant-test-0000000000', model:'claude-sonnet-5-5', join:true},
              openai:{key:'sk-test-0000000000', model:'gpt-4o', join:true},
              google:{key:'AIzaTest0000000000', model:'gemini-3.8-flash', join:true}
            }));
        }""")
    if usage:
        pg.evaluate("(u)=>localStorage.setItem('sond-office-usage-v1', JSON.stringify(u))", usage)
    pg.reload(wait_until="load")
    pg.wait_for_timeout(700)


with sync_playwright() as pw:
    br = pw.chromium.launch()

    # ---------- 1) 1280×900 : 배지·점검·헤더·사용량 표 ----------
    ctx = br.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_init_script(STUB)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.on("console", lambda m: errs.append("console:" + m.text[:160]) if m.type == "error" else None)
    seed(pg, keys=True, usage={
        "anthropic": {"inTok": 1000000, "outTok": 100000, "calls": 2, "cost": 3.0, "estCalls": 0,
                      "credit": 10, "creditSet": True, "day": "", "dayCalls": 0,
                      "models": {"claude-sonnet-5-5": {"inTok": 1000000, "outTok": 100000, "calls": 2, "cost": 3.0}}},
        "openai": {"inTok": 500, "outTok": 200, "calls": 1, "cost": 0.002, "estCalls": 0,
                   "credit": 0, "creditSet": False, "day": "", "dayCalls": 0,
                   "models": {"gpt-4o": {"inTok": 500, "outTok": 200, "calls": 1, "cost": 0.002}}},
        "google": {"inTok": 0, "outTok": 0, "calls": 0, "cost": 0, "estCalls": 0,
                   "credit": 0, "creditSet": False, "day": "", "dayCalls": 0, "models": {}}
    })

    check("대표실 접기(#hqBody)가 닫혀 있어도 잔여 패널이 보인다",
          pg.evaluate("!document.getElementById('hqBody') || document.getElementById('hqBody').hidden") and
          pg.evaluate("!!document.getElementById('quotaPanel').offsetParent"))
    check("카드 3장", pg.evaluate("document.querySelectorAll('#qGrid .qcard').length"), 3)
    check("점검 전 배지 = '확인 전'",
          pg.evaluate("[].map.call(document.querySelectorAll('#qGrid .qbadge'), e=>e.textContent)"),
          ["확인 전", "확인 전", "확인 전"])
    check("금액 표기(기준액 10 - 비용 3)", pg.inner_text("#qRemain-anthropic"), "앱 내 추정 잔여 $7.00 / $10.00")
    check("기준액 미입력 표시", pg.inner_text("#qRemain-openai"), "기준액 미입력")

    usage_before = pg.evaluate("JSON.stringify(window.__office.usage())")
    pg.click("#qGrid .qcard[data-ai='anthropic'] [data-qcheck]")
    pg.wait_for_timeout(500)
    check("점검 → 배지 '정상'", pg.inner_text("#qBadge-anthropic"), "정상")
    check("점검 → 잔여 한도 헤더 표시", pg.inner_text("#qGrid .qcard[data-ai='anthropic'] .qc-rate"),
          "잔여 한도: 요청 한도 5000 · 요청 잔여 4980")
    calls = pg.evaluate("window.__calls")
    check("점검 1회 = 요청 1건 · GET · 본문 없음",
          [(c["method"], c["body"], "v1/models" in c["url"]) for c in calls], [("GET", None, True)])
    check("점검은 앱 사용량을 건드리지 않는다", pg.evaluate("JSON.stringify(window.__office.usage())") == usage_before, True)

    # 상태별 판별
    cases = [
        ("openai", 401, '{"error":{"message":"Incorrect API key provided"}}', "키 오류"),
        ("openai", 429, '{"error":{"message":"You exceeded your current quota, please check your plan and billing details."}}', "크레딧 부족"),
        ("openai", 429, '{"error":{"message":"Rate limit reached for requests"}}', "한도 초과"),
        ("google", 402, '{"error":{"message":"payment required"}}', "크레딧 부족"),
    ]
    for pid, status, body, want in cases:
        pg.evaluate("([p,s,b])=>{ window.__mock[p] = {status:s, body:b, headers:{}}; }", [pid, status, body])
        pg.click("#qGrid .qcard[data-ai='%s'] [data-qcheck]" % pid)
        pg.wait_for_timeout(400)
        check("%s %d → '%s'" % (pid, status, want), pg.inner_text("#qBadge-" + pid), want)

    pg.evaluate("()=>{ window.__mock.google = {status:200, body:'{\"models\":[]}', headers:{}}; }")
    pg.click("#qGrid .qcard[data-ai='google'] [data-qcheck]")
    pg.wait_for_timeout(400)
    check("헤더가 없으면 CORS 미노출 안내(Gemini)",
          pg.inner_text("#qGrid .qcard[data-ai='google'] .qc-rate"),
          "잔여 한도 헤더 없음 — AI Studio 사용량에서 확인")

    # 연결 실패
    pg.evaluate("()=>{ window.fetch = function(){ return Promise.reject(new TypeError('Failed to fetch')); }; }")
    pg.click("#qGrid .qcard[data-ai='openai'] [data-qcheck]")
    pg.wait_for_timeout(400)
    check("연결 실패 → '확인 실패'", pg.inner_text("#qBadge-openai"), "확인 실패")

    # 기준액 입력 → 자동 차감
    pg.fill("#qBudget-openai", "5.5")
    pg.wait_for_timeout(250)
    check("기준액 입력 → 추정 잔여 계산", pg.inner_text("#qRemain-openai"), "앱 내 추정 잔여 $5.50 / $5.50")
    saved = json.loads(pg.evaluate("localStorage.getItem('sond-office-usage-v1')"))
    check("기준액 localStorage 저장", [saved["openai"]["credit"], saved["openai"]["creditSet"]], [5.5, True])
    pg.fill("#qBudget-openai", "")
    pg.wait_for_timeout(250)
    check("기준액 비우면 '미입력'", pg.inner_text("#qRemain-openai"), "기준액 미입력")
    saved = json.loads(pg.evaluate("localStorage.getItem('sond-office-usage-v1')"))
    check("기준액 지우기 저장", [saved["openai"]["credit"], saved["openai"]["creditSet"]], [0, False])

    # 공식 링크
    links = pg.evaluate("""[].map.call(document.querySelectorAll('#qGrid .qc-link'),
        e=>[e.closest('.qcard').getAttribute('data-ai'), e.textContent, e.href, e.target, e.rel])""")
    check("링크 6개 · 새 탭 · noopener", [len(links), sorted(set(l[3] for l in links)), sorted(set(l[4] for l in links))],
          [6, ["_blank"], ["noopener noreferrer"]])
    check("OpenAI Billing 주소", [l[2] for l in links if l[0] == "openai" and l[1].startswith("Billing")],
          ["https://platform.openai.com/settings/organization/billing/overview"])
    check("Gemini Usage 주소", [l[2] for l in links if l[0] == "google" and l[1].startswith("Usage")],
          ["https://aistudio.google.com/usage"])

    # 누적 사용량 표
    pg.click("#qUsage > summary")
    pg.wait_for_timeout(250)
    check("누적 요약", pg.inner_text("#qUsageSum"), "누적 3회 · 1,100,700 토큰 · 약 $3.00")
    rows = pg.evaluate("[].map.call(document.querySelectorAll('#qUsageTable tbody tr'), r=>r.innerText.replace(/\\s+/g,' ').trim())")
    check("모델별 행 + 합계", [len(rows), rows[-1].startswith("합계")], [3, True])
    check("모델 행에 모델 이름", any("claude-sonnet-5-5" in r for r in rows), True)

    check("1280 가로 넘침 없음", pg.evaluate("document.documentElement.scrollWidth") <= 1280,
          pg.evaluate("document.documentElement.scrollWidth"))
    check("콘솔·페이지 오류 없음", not errs, errs)
    ctx.close()

    # ---------- 2) 390×844 : 모바일 ----------
    ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    ctx.add_init_script(STUB)
    pg = ctx.new_page()
    errs2 = []
    pg.on("pageerror", lambda e: errs2.append(str(e)[:200]))
    pg.on("console", lambda m: errs2.append("console:" + m.text[:160]) if m.type == "error" else None)
    seed(pg, keys=False)
    check("390: 카드 3장(한 줄씩)", pg.evaluate("document.querySelectorAll('#qGrid .qcard').length"), 3)
    check("390: 키 없음 → 미연결", pg.inner_text("#qBadge-anthropic"), "미연결")
    check("390: 세로 배치(카드 폭 = 그리드 폭)",
          pg.evaluate("""()=>{var g=document.getElementById('qGrid').getBoundingClientRect();
                            var c=document.querySelector('#qGrid .qcard').getBoundingClientRect();
                            return Math.abs(g.width-c.width) < 2;}"""))
    check("390: 가로 넘침 없음", pg.evaluate("document.documentElement.scrollWidth") <= 390,
          pg.evaluate("document.documentElement.scrollWidth"))
    sizes = pg.evaluate("""()=>[].map.call(document.querySelectorAll('#qGrid .qcard'), c=>{
        var b=c.querySelector('[data-qcheck]').getBoundingClientRect();
        var i=c.querySelector('.qBudget').getBoundingClientRect();
        return [Math.round(b.height), Math.round(i.height)];})""")
    check("390: 점검 버튼 높이 28px 이상", min(s[0] for s in sizes) >= 28, sizes)
    check("390: 콘솔 오류 없음", not errs2, errs2)
    ctx.close()

    br.close()

print("\n== 결과 : %d PASS / %d FAIL" % (passes, len(fails)))
if fails:
    print("실패: " + ", ".join(fails))
    sys.exit(1)
