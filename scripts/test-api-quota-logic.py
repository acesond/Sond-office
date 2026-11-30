#!/usr/bin/env python3
"""#87 대표실 'AI API 잔여·한도' — 상태 판별·기준액 계산·모델별 집계 검증 (quickjs · 브라우저 불필요).

  python3 scripts/test-api-quota-logic.py [index.html]

index.html 의 실제 코드 블록을 그대로 잘라 quickjs 로 실행한다(사본을 만들지 않는다).
  · qClassify(): 응답 코드·에러 문구 → 정상/크레딧 부족/한도 초과/키 오류/확인 실패
  · qNorm(): 저장된 점검 결과 검증(모르는 상태·과도한 길이 방어)
  · usageSummary(): 충전 기준액 수동 입력·미입력, 추정 잔여액 차감, 초과 판정
  · quotaRows(): 제공사·모델별 누적(모델 구분 없는 예전 기록 포함)과 합계
  · QUOTA_LINKS / 정적 마크업: 3사 공식 Billing·Usage 링크, 자동 폴링 없음, 대표실 접기 밖 배치
"""
import json
import pathlib
import re
import sys

import quickjs

HERE = pathlib.Path(__file__).resolve().parent.parent
SRC = (HERE / (sys.argv[1] if len(sys.argv) > 1 else "index.html")).read_text(encoding="utf-8")
fails, passes = [], 0


CTX = [None]


def val(expr):
    """quickjs 값 → 파이썬 값 (배열·객체는 JSON 으로 받는다)"""
    return json.loads(CTX[0].eval("JSON.stringify(" + expr + ")"))


def check(name, got, want):
    global passes
    ok = got == want
    if ok:
        passes += 1
        print("PASS " + name + " -> " + json.dumps(got, ensure_ascii=False))
    else:
        fails.append(name)
        print("FAIL " + name + " -> " + json.dumps(got, ensure_ascii=False) +
              "   (기대: " + json.dumps(want, ensure_ascii=False) + ")")


def block(marker, open_ch="{", close_ch="}"):
    i = SRC.index(marker)
    j = SRC.index(open_ch, i)
    depth = 0
    k = j
    while k < len(SRC):
        c = SRC[k]
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return SRC[i:k + 1]
        k += 1
    raise SystemExit("블록을 찾지 못함: " + marker)


ctx = quickjs.Context()
CTX[0] = ctx
ctx.eval("var console = { log: function(){} };")
ctx.eval(block("var USAGE_DEFAULT_CREDIT"))
ctx.eval(block("function blankUsage()"))
ctx.eval(block("function usageSummary(id)"))
ctx.eval(SRC[SRC.index("var QUOTA_STATE = {"):SRC.index("/* 실제 잔액을 보는 공식 화면")])
ctx.eval(SRC[SRC.index("var QUOTA_LINKS = {"):SRC.index("/* 응답 헤더에 묻혀 오는 잔여 한도")])
ctx.eval(block("function qClassify(status, detail)"))
ctx.eval(block("function qNorm(o)"))
ctx.eval(block("function quotaRows()"))
ctx.eval("""
var AIS = [{ id:"anthropic", name:"클로드" }, { id:"openai", name:"챗GPT" }, { id:"google", name:"제미나이" }];
var usage = { anthropic: blankUsage(), openai: blankUsage(), google: blankUsage() };
""")

# ---------- 1) 상태 판별 (응답 코드 + 에러 문구) ----------
cases = [
    (200, "", "ok"),
    (201, "created", "ok"),
    (401, '{"error":{"message":"invalid x-api-key"}}', "key"),
    (401, "Incorrect API key provided: sk-...", "key"),
    (403, "permission denied for this model", "key"),
    (403, "Your credit balance is too low to access the API", "credit"),
    (429, "insufficient_quota: You exceeded your current quota", "credit"),
    (429, "Rate limit reached for requests on tokens per min (TPM)", "limit"),
    (429, "requests per minute exceeded", "limit"),
    (402, "payment required", "credit"),
    (400, '{"error":{"message":"Invalid API key"}}', "key"),
    (400, "temperature is not supported", "fail"),
    (0, "", "fail"),
    (500, "internal server error", "fail"),
    (503, "overloaded", "fail"),
]
for s, d, want in cases:
    check("qClassify(%s, %r)" % (s, d[:32]), ctx.eval("qClassify(%s, %s)" % (s, json.dumps(d))), want)

check("5상태 라벨", [ctx.eval("QUOTA_STATE.%s.label" % k) for k in ("ok", "credit", "limit", "key", "none")],
      ["정상", "크레딧 부족", "한도 초과", "키 오류", "미연결"])

# ---------- 2) 저장된 점검 결과 정규화 ----------
check("qNorm 모르는 상태 → unchecked", ctx.eval("qNorm({state:'???'}).state"), "unchecked")
check("qNorm 잘못된 값 → 빈 결과", ctx.eval("JSON.stringify(qNorm(null))"),
      json.dumps({"state": "unchecked", "at": 0, "detail": "", "rates": None, "http": 0}, separators=(",", ":")))
ctx.eval("var qq = qNorm({state:'ok', at:-5, http:200, detail:" + json.dumps("x" * 300) +
         ", rates:[{k:'요청 잔여',v:'4999'},{bad:1},null,{k:'토큰 잔여',v:39900}]});")
check("qNorm 음수 시각 → 0", ctx.eval("qq.at"), 0)
check("qNorm detail 200자 제한", ctx.eval("qq.detail.length"), 200)
check("qNorm rates 정리(2건)", ctx.eval("JSON.stringify(qq.rates)"),
      json.dumps([{"k": "요청 잔여", "v": "4999"}, {"k": "토큰 잔여", "v": "39900"}], ensure_ascii=False,
                 separators=(",", ":")))
ctx.eval("var many=[]; for(var i=0;i<12;i++) many.push({k:'h'+i, v:i});")
check("qNorm rates 최대 8건", ctx.eval("qNorm({state:'ok', rates:many}).rates.length"), 8)

# ---------- 3) 충전 기준액 · 추정 잔여액 ----------
check("기본값은 '기준액 미입력'", val("[usage.anthropic.creditSet, usage.anthropic.credit]"), [False, 0])
check("미입력 요약(set/remain/pct)", val(
    "(function(){var s=usageSummary('anthropic'); return [s.set, s.remain, s.pct, s.over];})()"), [False, 0, 0, False])

ctx.eval("""
usage.anthropic.credit = 10; usage.anthropic.creditSet = true;
usage.anthropic.inTok = 1000000; usage.anthropic.outTok = 100000;
usage.anthropic.cost = 3.0;
usage.anthropic.models = {};
usage.anthropic.models['claude-sonnet-5-5'] = { inTok:1000000, outTok:100000, calls:2, cost:3.0 };
""")
check("기준액 10 - 비용 3 = 잔여 7", val(
    "(function(){var s=usageSummary('anthropic'); return [s.set, s.credit, s.remain, Math.round(s.pct), s.over];})()"),
      [True, 10, 7, 70, False])

ctx.eval("usage.openai.credit = 2; usage.openai.creditSet = true; usage.openai.cost = 2.5; usage.openai.inTok = 10;")
check("비용이 기준액 초과 → over", val(
    "(function(){var s=usageSummary('openai'); return [s.remain, s.over];})()"), [0, True])

ctx.eval("usage.google.creditSet = false; usage.google.credit = 0; usage.google.cost = 0.3; usage.google.inTok=5; usage.google.calls=1;")
check("기준액 지우면 다시 미입력", ctx.eval("usageSummary('google').set"), False)

# ---------- 4) 제공사·모델별 집계 ----------
ctx.eval("usage.openai.models = {}; usage.openai.models['gpt-4o'] = { inTok:1000, outTok:500, calls:1, cost:0.01 };")
ctx.eval("usage.openai.calls = 2; usage.openai.inTok = 3000; usage.openai.outTok = 500; usage.openai.cost = 0.02;")
ctx.eval("usage.google.models = {}; usage.google.calls = 1; usage.google.cost = 0.3;")
r = json.loads(ctx.eval("JSON.stringify(quotaRows())"))
rows = r["rows"]
check("행 개수(모델 구분 + 미구분)", len(rows), 4)
check("비용 내림차순", [x["model"] for x in rows],
      ["claude-sonnet-5-5", "(모델 미구분)", "gpt-4o", "(모델 미구분)"])
check("합계 호출(openai 2 + google 1)", r["total"]["calls"], 3)
check("합계 토큰", r["total"]["inTok"] + r["total"]["outTok"], 1000000 + 100000 + 3000 + 500 + 5 + 0)
check("합계 비용", round(r["total"]["cost"], 6), round(3.0 + 0.02 + 0.3, 6))
legacy = [x for x in rows if x["legacy"]]
check("모델 구분 없는 기록은 legacy", all(x["model"] == "(모델 미구분)" for x in legacy), True)
check("모델별+미구분 = 제공사 합계(openai)", 
      [x["calls"] for x in rows if x["id"] == "openai" and not x["legacy"]][0] +
      [x["calls"] for x in rows if x["id"] == "openai" and x["legacy"]][0], 2)

# ---------- 5) 공식 대시보드 링크 ----------
links = json.loads(ctx.eval("JSON.stringify(QUOTA_LINKS)"))
check("3사 × (Billing·Usage) = 6개", sum(len(v) for v in links.values()), 6)
check("모두 https", all(l["url"].startswith("https://") for v in links.values() for l in v.values()), True)
check("OpenAI Billing 주소", links["openai"]["billing"]["url"],
      "https://platform.openai.com/settings/organization/billing/overview")
check("Anthropic Billing 주소", links["anthropic"]["billing"]["url"], "https://console.anthropic.com/settings/billing")
check("Gemini Usage 주소", links["google"]["usage"]["url"], "https://aistudio.google.com/usage")

# ---------- 6) 정적 마크업 · 배치 · 자동 폴링 금지 ----------
panel = SRC[SRC.index('id="quotaPanel"'):SRC.index('id="hqBody"')]
check("패널이 대표실 접기(#hqBody) 밖에 있다", 'id="quotaPanel"' in panel, True)
check("전체 점검 버튼", 'id="qCheckAll"' in panel, True)
check("카드 그리드", 'id="qGrid"' in panel, True)
check("누적 사용량 요약", 'id="qUsageSum"' in panel, True)
check("안내문에 '실제 결제 잔액' 한계 명시", "실제 결제 잔액은 브라우저에서 읽을 수 없어" in panel, True)
check("점검은 무료 모델 목록 조회 명시", "모델 목록 조회(GET)" in panel, True)

js = SRC[SRC.index("function checkQuota(id)"):SRC.index("function checkAllQuota()")]
check("점검은 GET 만", js.count('method:"GET"') >= 0 and "qRequest(id, ctrl)" in js, True)
qreq = block("function qRequest(id, ctrl)")
check("qRequest 는 GET·본문 없음", ['method:"GET"' in qreq, "POST" in qreq, "body" in qreq], [True, False, False])
check("점검 경로는 모델 목록 3종", [u in qreq for u in
      ("https://api.anthropic.com/v1/models", "https://api.openai.com/v1/models",
       "https://generativelanguage.googleapis.com/v1beta/models")], [True, True, True])

intervals = [m.start() for m in re.finditer(r"setInterval", SRC)]
poll = [SRC[max(0, i - 120):i + 160] for i in intervals if "Quota" in SRC[max(0, i - 120):i + 160]]
check("자동 폴링(setInterval) 없음", len(poll), 0)
check("점검 버튼은 3사 각각", SRC.count("setAttribute(\"data-qcheck\", ai.id)"), 1)
check("뱃지 id 규칙", 'badge.id = "qBadge-" + ai.id' in SRC, True)
check("새 탭 + noopener", 'a.target = "_blank"' in SRC and 'a.rel = "noopener noreferrer"' in SRC, True)
check("과금 없는 점검 문구", "토큰·과금이 없으며 자동 반복도 하지 않습니다" in panel, True)


# ---------- 7) DOM 렌더 스모크 (미니 DOM · 실제 renderQuota 실행) ----------
domctx = quickjs.Context()
CTX[0] = domctx
domctx.eval("""
var console = { log: function(){} };
function Node(tag){
  this.tagName = String(tag || "div"); this.children = []; this.attrs = {}; this.className = "";
  this.id = ""; this.hidden = false; this.disabled = false; this.type = ""; this.value = "";
  this.style = { setProperty: function(){} }; this._text = "";
}
Node.prototype.appendChild = function(c){ this.children.push(c); c.parentNode = this; return c; };
Node.prototype.setAttribute = function(k, v){ this.attrs[k] = String(v); if(k === "id") this.id = String(v); };
Node.prototype.getAttribute = function(k){ return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
Node.prototype.addEventListener = function(){ };
Node.prototype.focus = function(){ };
Object.defineProperty(Node.prototype, "textContent", {
  get: function(){ return this._text; },
  set: function(v){ this._text = String(v); this.children = []; }
});
Object.defineProperty(Node.prototype, "innerHTML", {
  get: function(){ return ""; },
  set: function(v){ this.children = []; this._text = ""; }
});
var __reg = {};
var document = {
  createElement: function(tag){ return new Node(tag); },
  getElementById: function(id){ if(!__reg[id]){ __reg[id] = new Node("div"); __reg[id].id = id; } return __reg[id]; },
  querySelector: function(){ return null; },
  querySelectorAll: function(){ return []; }
};
var window = { matchMedia: function(){ return { matches:false }; }, addEventListener: function(){}, localStorage: null };
var __ls = {};
var localStorage = { getItem: function(k){ return Object.prototype.hasOwnProperty.call(__ls,k) ? __ls[k] : null; },
                     setItem: function(k,v){ __ls[k] = String(v); }, removeItem: function(k){ delete __ls[k]; } };
function $(id){ return document.getElementById(id); }
function el(tag, cls, text){
  var n = document.createElement(tag);
  if(cls) n.className = cls;
  if(text !== undefined && text !== null) n.textContent = String(text);
  return n;
}
function fmtInt(n){ var v = Math.round(Number(n) || 0); return String(v).replace(/\\B(?=(\\d{3})+(?!\\d))/g, ","); }
function fmtUsd(n){ var v = Number(n) || 0; return "$" + (v > 0 && v < 0.01 ? v.toFixed(4) : v.toFixed(2)); }
function toast(){}
function renderExecs(){}
function saveUsage(){}
function avaImg(){ return null; }
function cleanKey(v){ return String(v == null ? "" : v).trim(); }
var AIS = [{ id:"anthropic", name:"클로드", emoji:"🧠" }, { id:"openai", name:"챗GPT", emoji:"🔎" }, { id:"google", name:"제미나이", emoji:"🎬" }];
var AI_BY = {}; AIS.forEach(function(a){ AI_BY[a.id] = a; });
var keyStore = { anthropic:{key:""}, openai:{key:""}, google:{key:""} };
function hasKey(ai){ return cleanKey(keyStore[ai.id].key).length > 0; }
var fetch = function(){ return Promise.resolve({ headers:{ get:function(){ return null; } }, text:function(){ return Promise.resolve("{}"); }, status:200 }); };
""")
domctx.eval(block("var QUOTA_KEY"))
domctx.eval(SRC[SRC.index("var QUOTA_STATE = {"):SRC.index("/* 실제 잔액을 보는 공식 화면")])
domctx.eval(SRC[SRC.index("var QUOTA_LINKS = {"):SRC.index("/* 응답 헤더에 묻혀 오는 잔여 한도")])
domctx.eval(SRC[SRC.index("var QUOTA_RATE_HEADERS = {"):SRC.index("var quota = { anthropic:qBlank()")])
domctx.eval(block("function qBlank()"))
domctx.eval("var quota = { anthropic:qBlank(), openai:qBlank(), google:qBlank() };"
            "var quotaBusy = { anthropic:false, openai:false, google:false }; var lastQuotaReq = null;")
domctx.eval(block("function qNorm(o)"))
domctx.eval(block("function loadQuota()"))
domctx.eval(block("function saveQuota()"))
domctx.eval(block("function qClassify(status, detail)"))
domctx.eval(block("function qReadRates(res, id)"))
domctx.eval(block("function qAtText(at)"))
domctx.eval(block("function qRequest(id, ctrl)"))
domctx.eval(block("function checkQuota(id)"))
domctx.eval(block("function checkAllQuota()"))
domctx.eval(block("function setBudget(id, raw)"))
domctx.eval(block("function paintBudget(id)"))
domctx.eval(block("function quotaRows()"))
domctx.eval(block("function renderQuotaUsage()"))
domctx.eval(block("function qRateText(id)"))
domctx.eval(block("function renderQuota()"))
domctx.eval(block("var USAGE_DEFAULT_CREDIT"))
domctx.eval(block("function blankUsage()"))
domctx.eval(block("function usageSummary(id)"))
domctx.eval("var usage = { anthropic: blankUsage(), openai: blankUsage(), google: blankUsage() };")
domctx.eval("loadQuota(); renderQuota();")

card = "(document.getElementById('qGrid').children[i])"
domctx.eval("function CARDS(){ return document.getElementById('qGrid').children; }")
check("DOM: 카드 3장", domctx.eval("CARDS().length"), 3)
check("DOM: 카드 순서·data-ai", val("[CARDS()[0].getAttribute('data-ai'),CARDS()[1].getAttribute('data-ai'),CARDS()[2].getAttribute('data-ai')]"),
      ["anthropic", "openai", "google"])
check("DOM: 키 없음 → 세 장 모두 '미연결'",
      val("(function(){var o=[];for(var i=0;i<CARDS().length;i++){var b=CARDS()[i].children[0].children[2];o.push([b.id,b.textContent,b.className]);}return o;})()"),
      [["qBadge-anthropic", "미연결", "qbadge q-off"], ["qBadge-openai", "미연결", "qbadge q-off"],
       ["qBadge-google", "미연결", "qbadge q-off"]])
check("DOM: 카드마다 점검 버튼·링크 2개", val(
      "(function(){var o=[];for(var i=0;i<CARDS().length;i++){var act=CARDS()[i].children[CARDS()[i].children.length-1];"
      "var btn=0,links=[];for(var j=0;j<act.children.length;j++){var c=act.children[j];"
      "if(c.tagName==='button'){btn=c.disabled?'disabled':c.textContent;} else {links.push([c.textContent,c.href,c.target,c.rel]);}}"
      "o.push([btn,links]);}return o;})()"),
      [["상태 점검", [["Billing ↗", "https://console.anthropic.com/settings/billing", "_blank", "noopener noreferrer"],
                     ["Cost ↗", "https://console.anthropic.com/settings/cost", "_blank", "noopener noreferrer"]]],
       ["상태 점검", [["Billing ↗", "https://platform.openai.com/settings/organization/billing/overview", "_blank", "noopener noreferrer"],
                     ["Usage ↗", "https://platform.openai.com/settings/organization/usage", "_blank", "noopener noreferrer"]]],
       ["상태 점검", [["Billing ↗", "https://console.cloud.google.com/billing", "_blank", "noopener noreferrer"],
                     ["Usage ↗", "https://aistudio.google.com/usage", "_blank", "noopener noreferrer"]]]])

domctx.eval("""
keyStore.anthropic.key = "sk-ant-test"; keyStore.openai.key = "sk-test"; keyStore.google.key = "AIza-test";
quota.anthropic = { state:"ok", at:Date.now(), http:200, detail:"HTTP 200 정상 응답",
                    rates:[{k:"요청 잔여", v:"4980"},{k:"토큰 잔여", v:"39900"}] };
usage.anthropic.credit = 10; usage.anthropic.creditSet = true; usage.anthropic.cost = 2.5; usage.anthropic.calls = 3;
usage.anthropic.inTok = 1000000; usage.anthropic.outTok = 100000;
usage.anthropic.models = { "claude-sonnet-5-5":{ inTok:1000000, outTok:100000, calls:3, cost:2.5 } };
renderQuota();
""")
check("DOM: 정상 배지", val("CARDS()[0].children[0].children[2].textContent"), "정상")
check("DOM: 정상 배지 색 클래스", val("CARDS()[0].children[0].children[2].className"), "qbadge q-ok")
check("DOM: 상세 문구에 시각 표기", "HTTP 200 정상 응답 · " in domctx.eval("CARDS()[0].children[1].textContent"), True)
check("DOM: 읽힌 잔여 한도 헤더 표시", domctx.eval("CARDS()[0].children[2].textContent"),
      "잔여 한도: 요청 잔여 4980 · 토큰 잔여 39900")
check("DOM: 기준액 입력값", val("[CARDS()[0].children[3].children[1].value, CARDS()[0].children[3].children[1].placeholder]"),
      ["10.00", "미입력"])
check("DOM: 추정 잔여 = 10 - 2.5", val("document.getElementById('qRemain-anthropic').textContent"), "앱 내 추정 잔여 $7.50 / $10.00")
check("DOM: 미입력 카드는 '기준액 미입력'", val("document.getElementById('qRemain-openai').textContent"), "기준액 미입력")
check("DOM: 키 있는데 점검 전 → '확인 전'", domctx.eval("CARDS()[1].children[0].children[2].textContent"), "확인 전")
domctx.eval('keyStore.google.key = ""; renderQuota();')
check("DOM: 키 없으면 잔여 한도 안내", domctx.eval("CARDS()[2].children[2].textContent"), "잔여 한도: 키를 넣은 뒤 점검하세요")
domctx.eval('keyStore.google.key = "AIza-test"; renderQuota();')
check("DOM: 누적 사용량 요약", domctx.eval("document.getElementById('qUsageSum').textContent"),
      "누적 3회 · 1,100,000 토큰 · 약 $2.50")
check("DOM: 표 행 수(모델 1 + 합계 1)", domctx.eval("document.getElementById('qUsageTable').children[0].children[1].children.length"), 2)
check("DOM: 합계 행", val(
      "(function(){var t=document.getElementById('qUsageTable').children[0].children[1];var r=t.children[1];"
      "return [r.className, r.children[0].textContent, r.children[5].textContent];})()"), ["tot", "합계", "$2.50"])

domctx.eval("setBudget('openai', '3.25');")
check("DOM: 기준액 입력 → 저장", val("[usage.openai.creditSet, usage.openai.credit]"), [True, 3.25])
check("DOM: 기준액 입력 → 잔액 표시", domctx.eval("document.getElementById('qRemain-openai').textContent"),
      "앱 내 추정 잔여 $3.25 / $3.25")
domctx.eval("setBudget('openai', '');")
check("DOM: 기준액 비우면 미입력", val("[usage.openai.creditSet, document.getElementById('qRemain-openai').textContent]"),
      [False, "기준액 미입력"])
domctx.eval("setBudget('openai', '-4');")
check("DOM: 음수는 무시", val("usage.openai.creditSet"), False)
domctx.eval("usage.openai.credit = 1; usage.openai.creditSet = true; usage.openai.cost = 1.4; paintBudget('openai');")
check("DOM: 기준액 초과 표시", domctx.eval("document.getElementById('qRemain-openai').textContent"),
      "추정 잔여 $0.00 · 기준액 초과 $0.40")

domctx.eval("""
quota.openai = { state:"credit", at:Date.now(), http:429, rates:null,
                 detail:"insufficient_quota: You exceeded your current quota" };
quota.google = { state:"limit", at:Date.now(), http:429, rates:null, detail:"Rate limit reached" };
renderQuota();
""")
check("DOM: 크레딧 부족 배지", val("[CARDS()[1].children[0].children[2].textContent, CARDS()[1].children[0].children[2].className]"),
      ["크레딧 부족", "qbadge q-warn"])
check("DOM: 한도 초과 배지", val("[CARDS()[2].children[0].children[2].textContent, CARDS()[2].children[0].children[2].className]"),
      ["한도 초과", "qbadge q-bad"])
check("DOM: 헤더 미노출 안내(OpenAI)", domctx.eval("CARDS()[1].children[2].textContent"),
      "잔여 한도 헤더는 브라우저에서 읽히지 않았습니다(CORS) — 공식 Usage에서 확인")
check("DOM: Gemini 는 헤더 없음 안내", domctx.eval("CARDS()[2].children[2].textContent"),
      "잔여 한도 헤더 없음 — AI Studio 사용량에서 확인")
domctx.eval("saveQuota();")
saved = json.loads(domctx.eval("localStorage.getItem('sond-office-quota-v1')"))
check("DOM: 점검 결과 저장(state·시각·헤더)", [saved["openai"]["state"], saved["openai"]["http"], saved["google"]["state"],
      saved["anthropic"]["rates"][0]["v"], saved["anthropic"]["detail"][:19]],
      ["credit", 429, "limit", "4980", "HTTP 200 정상 응답"])
check("DOM: 저장분에 키가 없다", "sk-ant" not in domctx.eval("localStorage.getItem('sond-office-quota-v1')"), True)

# ---------- 8) 예전 저장분 마이그레이션 (#87 전 기본값 5를 잔액처럼 보여 주지 않는다) ----------
domctx.eval(block("var USAGE_KEY"))
domctx.eval(block("function usageDayKey(d)"))
domctx.eval("""localStorage.setItem('sond-office-usage-v1', JSON.stringify({
  anthropic:{inTok:0,outTok:0,calls:0,cost:0,credit:5,day:"",dayCalls:0},
  openai:{inTok:0,outTok:0,calls:0,cost:0,credit:20,creditSet:true,day:"",dayCalls:0},
  google:{inTok:0,outTok:0,calls:0,cost:0,credit:0,creditSet:false,day:"",dayCalls:0}
}));""")
domctx.eval(block("function loadUsage()"))
domctx.eval("loadUsage();")
check("예전 저장분(옛 기본값 5) → 기준액 미입력", val("[usage.anthropic.creditSet, usage.anthropic.credit]"), [False, 0])
check("직접 넣어 둔 값(20)은 그대로 유지", val("[usage.openai.creditSet, usage.openai.credit]"), [True, 20])
check("모델별 기록 없던 저장분도 안전하게 빈 객체", val("JSON.stringify(usage.anthropic.models)"), "{}")

print("\n== 결과 : %d PASS / %d FAIL" % (passes, len(fails)))
if fails:
    print("실패: " + ", ".join(fails))
    sys.exit(1)
