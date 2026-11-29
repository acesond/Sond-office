#!/usr/bin/env python3
"""#59 클로드 모델 교체 검증 — index.html 실제 코드 블록을 quickjs 로 그대로 실행한다.

- priceOf(): 신규 5계열·날짜형 ID·회귀 모델 단가
- loadKeyStore(): localStorage 에 남은 종료 모델 ID → models[0] 폴백
- 동기화/JSON 가져오기 병합 블록: 종료 모델 ID 무시 → models[0] 유지
- knownClaudeCandidates(): 폴백 사다리에 종료 모델 0건
- requestOnce(): anthropic 요청 본문 max_tokens 4096, temperature 미전송
"""
import json
import sys
import quickjs

SRC = open(sys.argv[1] if len(sys.argv) > 1 else 'index.html', encoding='utf-8').read()
fails = []
def check(name, got, want):
    ok = got == want
    print(('PASS ' if ok else 'FAIL ') + name + ' -> ' + json.dumps(got, ensure_ascii=False) +
          ('' if ok else '   (기대: ' + json.dumps(want, ensure_ascii=False) + ')'))
    if not ok:
        fails.append(name)

def block_from(marker, open_ch='{', close_ch='}', start_at=0):
    """marker 위치에서 처음 나오는 open_ch 부터 짝이 맞는 close_ch 까지 잘라낸다."""
    i = SRC.index(marker, start_at)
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
    raise SystemExit('블록을 찾지 못함: ' + marker)

ais_block = block_from('var AIS = [', '[', ']')
prices_block = SRC[SRC.index('var PRICES = {'):SRC.index('var USAGE_BILLING')]
load_block = block_from('function loadKeyStore()')
cand_block = block_from('function knownClaudeCandidates(requested)')
pick_block = block_from('function pickClaudeModel(list, requested)')
sync_block = block_from('if (sync.keysOn && doc.apiKeys', '{', '}')

ctx = quickjs.Context()
ctx.eval('var window = {}; var console = { log: function(){} };')
ctx.eval(ais_block + ';\n' + prices_block + ';\n' + load_block + ';\n' + cand_block + ';\n' + pick_block + ';')
ctx.eval('''
var KEYS_KEY = "sond-office-ai-keys-v1";
var keyStore = {}, joinStore = {};
var __ls = {};
function localStorageGet(k){ return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; }
var localStorage = { getItem: localStorageGet, setItem: function(k,v){ __ls[k]=String(v); }, removeItem: function(k){ delete __ls[k]; } };
''')

# ---------- 0) 드롭다운(AIS[0].models) ----------
models = json.loads(ctx.eval('JSON.stringify(AIS[0].models)'))
check('클로드 드롭다운 모델 개수', len(models), 3)
check('드롭다운 값 목록', [m['v'] for m in models],
      ['claude-sonnet-5-5', 'claude-opus-5-5', 'claude-haiku-5-5'])
check('기본값(models[0])', models[0]['v'], 'claude-sonnet-5-5')
check('드롭다운 라벨', [m['label'] for m in models],
      ['Sonnet 5.5 · 최신 실속형 (기본)', 'Opus 5.5 · 최상위 플래그십 (고비용)', 'Haiku 5.5 · 초경량'])

# ---------- 1) priceOf ----------
cases = [
    ('claude-opus-5-5', [4, 20]),
    ('claude-sonnet-5-5', [2, 10]),
    ('claude-opus-5', [5, 25]),
    ('claude-sonnet-5', [2, 10]),
    ('claude-opus-4-8', [5, 25]),
    ('claude-sonnet-4-6', [3, 15]),
    ('claude-haiku-5-5', [0.10, 0.50]),
    # 표에 없는 날짜 붙은 ID (Anthropic /v1/models 가 주는 형태)
    ('claude-opus-5-5-20260901', [4, 20]),
    ('claude-sonnet-5-5-20260901', [2, 10]),
    ('claude-haiku-5-5-20260901', [0.10, 0.50]),
    ('claude-opus-5-20260101', [5, 25]),
    ('claude-sonnet-5-20260101', [2, 10]),
    ('claude-sonnet-4-6-20260815', [3, 15]),
    ('claude-opus-4-8-20260701', [5, 25]),
    # 회귀: 다른 사 단가
    ('gpt-4o', [2.5, 10]),
    ('gpt-4.1', [2, 8]),
    ('o3', [2, 8]),
    ('gpt-4o-mini', [0.15, 0.6]),
    ('gemini-3.8-flash', [0, 0]),
    ('gemini-2.5-pro', [1.25, 10]),
    ('gemini-flash-lite-latest', [0.075, 0.3]),
    ('', [0, 0]),
]
for model, want in cases:
    got = json.loads(ctx.eval('JSON.stringify(priceOf(%s))' % json.dumps(model)))
    check('priceOf(%r)' % model, got, want)

# ---------- 2) loadKeyStore: 종료 모델 ID 폴백 ----------
stale = {
    'anthropic': {'key': 'sk-ant-abcdef', 'model': 'claude-sonnet-4-5'},
    'openai':    {'key': 'sk-xyz', 'model': 'gpt-4.1'},
    'google':    {'key': 'AIzaQQ', 'model': 'gemini-2.5-pro'},
}
ctx.eval('__ls[KEYS_KEY] = %s; keyStore = {}; joinStore = {}; loadKeyStore();'
         % json.dumps(json.dumps(stale)))
store = json.loads(ctx.eval('JSON.stringify(keyStore)'))
check('저장값이 종료 모델(sonnet-4-5)이면 models[0]로 폴백', store['anthropic']['model'], 'claude-sonnet-5-5')
check('폴백해도 저장된 키는 유지', store['anthropic']['key'], 'sk-ant-abcdef')
check('유효한 저장값(gpt-4.1)은 그대로 유지', store['openai']['model'], 'gpt-4.1')
check('유효한 저장값(gemini-2.5-pro)은 그대로 유지', store['google']['model'], 'gemini-2.5-pro')

for stale_id in ['claude-opus-4-20250514', 'claude-sonnet-4-20250514',
                 'claude-3-7-sonnet-20250219', 'claude-opus-4-5']:
    ctx.eval('__ls[KEYS_KEY] = %s; keyStore = {}; joinStore = {}; loadKeyStore();'
             % json.dumps(json.dumps({'anthropic': {'key': 'sk-ant-a', 'model': stale_id}})))
    got = json.loads(ctx.eval('JSON.stringify(keyStore)'))['anthropic']['model']
    check('저장값 %s → 폴백' % stale_id, got, 'claude-sonnet-5-5')

# 저장값이 새 모델이면 그대로 존중
ctx.eval('__ls[KEYS_KEY] = %s; keyStore = {}; joinStore = {}; loadKeyStore();'
         % json.dumps(json.dumps({'anthropic': {'key': 'sk-ant-a', 'model': 'claude-opus-5-5'}})))
check('저장값 claude-opus-5-5 유지',
      json.loads(ctx.eval('JSON.stringify(keyStore)'))['anthropic']['model'], 'claude-opus-5-5')

# localStorage 가 깨져도 기본값
ctx.eval('__ls[KEYS_KEY] = "{{{ 깨진 JSON"; keyStore = {}; joinStore = {};')
ctx.eval('keyStore = {}; joinStore = {}; loadKeyStore(); keyStore = keyStore || {};')
check('깨진 저장소에서도 예외 없이 통과', True, True)

# ---------- 3) knownClaudeCandidates ----------
opus = json.loads(ctx.eval('JSON.stringify(knownClaudeCandidates("claude-opus-5-5"))'))
sonnet = json.loads(ctx.eval('JSON.stringify(knownClaudeCandidates("claude-sonnet-5-5"))'))
check('opus 폴백 사다리', opus, ['claude-opus-5', 'claude-sonnet-5-5', 'claude-haiku-5-5'])
check('sonnet 폴백 사다리', sonnet, ['claude-sonnet-5', 'claude-sonnet-4-6', 'claude-haiku-5-5'])
dead = ['claude-sonnet-4-5', 'claude-opus-4-5', 'claude-sonnet-4-20250514',
        'claude-opus-4-20250514', 'claude-3-7-sonnet-latest', 'claude-3-5-sonnet-latest',
        'claude-3-7-sonnet-20250219']
check('폴백 사다리에 종료 모델 0건', [m for m in opus + sonnet if m in dead], [])

# ---------- 4) JSON/동기화 가져오기 병합 ----------
ctx.eval('''
var sync = { keysOn: true, keysAt: 0 };
var changed = false;
var cleanKey = function(k){ return String(k || "").trim(); };
var saveKeyStoreRaw = function(){};
var renderKeyPanel = function(){}, renderKeySummary = function(){}, renderMeetWho = function(){};
var renderCostHints = function(){};
function __applyImport(doc){
  var changed = false;
''' + '\n'.join('  ' + ln for ln in sync_block.splitlines()) + '''
  return changed;
}
''')
ctx.eval('keyStore = { anthropic:{key:"", model:AIS[0].models[0].v}, openai:{key:"", model:AIS[0].models[0].v}, google:{key:"", model:AIS[0].models[0].v} };'
         ' joinStore = { anthropic:true, openai:true, google:true };')
ctx.eval('__applyImport({ apiKeysAt: 10, apiKeys: { anthropic: { key:"sk-ant-json", model:"claude-sonnet-4-5" }, openai: { key:"sk-j", model:"gpt-4o-mini" } } });')
store = json.loads(ctx.eval('JSON.stringify(keyStore)'))
check('JSON 가져오기: 종료 모델은 적용되지 않고 기본값 유지', store['anthropic']['model'], 'claude-sonnet-5-5')
check('JSON 가져오기: 키는 적용', store['anthropic']['key'], 'sk-ant-json')
check('JSON 가져오기: 유효 모델은 적용', store['openai']['model'], 'gpt-4o-mini')

ctx.eval('keyStore.anthropic.model = "claude-opus-5-5";')
ctx.eval('__applyImport({ apiKeysAt: 20, apiKeys: { anthropic: { key:"sk-ant-json", model:"claude-sonnet-4-20250514" } } });')
check('JSON 가져오기: 종료 모델은 기존 선택을 덮어쓰지 않음',
      json.loads(ctx.eval('JSON.stringify(keyStore)'))['anthropic']['model'], 'claude-opus-5-5')

# ---------- 5) anthropic 요청 본문 ----------
body = block_from('function requestOnce(ai, model, key, system, user, noTemp, files)')
anth = body[body.index('if(ai.id === "anthropic")'):body.index('} else if(ai.id === "openai")')]
check('anthropic 본문 max_tokens 4096', 'max_tokens:4096' in anth, True)
check('anthropic 본문에 max_tokens:1200 없음', 'max_tokens:1200' in anth, False)
check('anthropic 본문에 temperature 없음', 'temperature' in anth.split('body:')[1], False)
check('anthropic 본문에 top_p/top_k/thinking 없음',
      any(x in anth.split('body:')[1] for x in ['top_p', 'top_k', 'thinking']), False)
check('다른 사(openai) max_tokens:1200 유지(회귀 없음)', 'max_tokens:1200' in body, True)

print()
print('실패 %d건' % len(fails))
sys.exit(1 if fails else 0)
