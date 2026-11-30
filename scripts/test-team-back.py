#!/usr/bin/env python3
"""#70 뒤로가기 → 대표실(메인화면) 검증 — team.html 의 뒤로가기 블록을 quickjs 로 그대로 실행한다.

검증 항목
 1. 대표실(index.html)에서 들어온 경우 → 히스토리를 건드리지 않고 뒤로가기도 가로채지 않는다
    (브라우저 기본 뒤로가기가 이미 메인으로 간다 — 중복 리다이렉트·bfcache 손실 방지)
 2. 바로가기·즐겨찾기·새 탭(리퍼러 없음/외부) → 히스토리 항목 1개를 심고, 뒤로가기에서 index.html 로 replace
 3. 새로고침(state 가 남아 있음) → 항목을 다시 심지 않되, 뒤로가기 처리는 그대로 동작
 4. 앞으로가기로 이 화면에 돌아온 경우(popstate state 에 마커) → 이동하지 않는다
 5. pushState 가 막힌 환경 → 예외 없이 기본 동작 유지(리스너 미등록)
 6. 이동은 location.replace (히스토리에 뒤로가기 기록을 남기지 않음)

사용법: python3 scripts/test-team-back.py [team.html]
"""
import sys

import quickjs

SRC = open(sys.argv[1] if len(sys.argv) > 1 else 'team.html', encoding='utf-8').read()

MARK = '<!-- ── 🔙 뒤로가기 → 대표실(메인화면) (#70)'
start = SRC.index(MARK)
s = SRC.index('<script>', start) + len('<script>')
e = SRC.index('</script>', s)
BLOCK = SRC[s:e]

STUB = r'''
var __log = { pushes: [], replaces: [], hrefs: [], listeners: [] };
var __cfg = { referrer: '', state: null, pushThrows: false, url: 'https://acesond.github.io/Sond-office/team.html' };
var history = {
  get state(){ return __cfg.state; },
  pushState: function(st, title, url){
    if (__cfg.pushThrows) throw new Error('blocked');
    __log.pushes.push({ state: st, title: title, url: url });
    __cfg.state = st;
  }
};
var location = {
  get href(){ return __cfg.url; },
  set href(v){ __log.hrefs.push(v); },
  replace: function(v){ __log.replaces.push(v); }
};
var document = { get referrer(){ return __cfg.referrer; } };
var window = { addEventListener: function(name, fn){ if (name === 'popstate') __log.listeners.push(fn); } };
'''

fails = []
total = [0]


def check(name, got, want):
    total[0] += 1
    ok = got == want
    print(('PASS ' if ok else 'FAIL ') + name + ' -> ' + repr(got) +
          ('' if ok else '   (기대: ' + repr(want) + ')'))
    if not ok:
        fails.append(name)


def run(referrer='', state=None, pushThrows=False):
    ctx = quickjs.Context()
    ctx.eval(STUB)
    ctx.eval('__cfg.referrer = %r;' % referrer)
    ctx.eval('__cfg.pushThrows = %s;' % ('true' if pushThrows else 'false'))
    if state is not None:
        ctx.eval('__cfg.state = %s;' % state)
    err = None
    try:
        ctx.eval(BLOCK)
    except Exception as ex:          # noqa: BLE001
        err = ex
    return ctx, err


def log(ctx, expr):
    return ctx.eval('JSON.stringify(%s)' % expr)


# 1) 대표실에서 들어온 경우 — 아무것도 하지 않는다
for ref in ('https://acesond.github.io/Sond-office/',
            'https://acesond.github.io/Sond-office/index.html',
            'https://acesond.github.io/Sond-office/index.html?tab=ideas#x'):
    ctx, err = run(referrer=ref)
    check('1 리퍼러 대표실 pushState 0건 [' + ref + ']', log(ctx, '__log.pushes.length'), '0')
    check('1 리퍼러 대표실 popstate 리스너 0건 [' + ref + ']', log(ctx, '__log.listeners.length'), '0')
    check('1 리퍼러 대표실 예외 없음 [' + ref + ']', err, None)

# 2) 바로가기·새 탭(리퍼러 없음) — 항목 1개 심고, 뒤로가기에서 index.html replace
ctx, err = run(referrer='')
check('2 리퍼러 없음 예외 없음', err, None)
check('2 리퍼러 없음 pushState 1건', log(ctx, '__log.pushes.length'), '1')
check('2 pushState 마커', log(ctx, '__log.pushes[0].state.sondTeamBackToMain'), '1')
check('2 pushState 같은 URL', log(ctx, '__log.pushes[0].url'), '"https://acesond.github.io/Sond-office/team.html"')
check('2 popstate 리스너 1건', log(ctx, '__log.listeners.length'), '1')
ctx.eval('__log.listeners[0]({ state: null });')
check('2 뒤로가기 → replace index.html', log(ctx, '__log.replaces'), '["index.html"]')
check('2 location.href 대입 없음(replace 사용)', log(ctx, '__log.hrefs.length'), '0')

# 2b) 외부 사이트·다른 탭에서 들어온 경우도 같다
for ref in ('https://acesond.github.io/Sond-office/team.html',          # 새로고침
            'https://acesond.github.io/Sond-coin-app/',
            'https://accounts.google.com/'):
    ctx, err = run(referrer=ref)
    check('2b 리퍼러 ' + ref + ' → catch 설치', log(ctx, '__log.listeners.length'), '1')
    ctx.eval('__log.listeners[0]({ state: null });')
    check('2b 리퍼러 ' + ref + ' → replace index.html', log(ctx, '__log.replaces'), '["index.html"]')

# 3) 새로고침으로 state 가 남아 있는 경우 — 다시 심지 않되 처리한다
ctx, err = run(referrer='https://acesond.github.io/Sond-office/team.html',
               state='{"sondTeamBackToMain":1}')
check('3 새로고침 pushState 0건', log(ctx, '__log.pushes.length'), '0')
check('3 새로고침 popstate 리스너 1건', log(ctx, '__log.listeners.length'), '1')
ctx.eval('__log.listeners[0]({ state: null });')
check('3 새로고침 뒤로가기 → replace', log(ctx, '__log.replaces'), '["index.html"]')

# 4) 앞으로가기로 돌아온 경우 — 이동하지 않는다
ctx, _ = run(referrer='')
ctx.eval('__log.listeners[0]({ state: { sondTeamBackToMain: 1 } });')
check('4 앞으로가기 → 이동 0건', log(ctx, '__log.replaces.length'), '0')
check('4 앞으로가기 → href 대입 0건', log(ctx, '__log.hrefs.length'), '0')

# 5) pushState 가 막힌 환경 — 예외 없이 기본 동작 유지
ctx, err = run(referrer='', pushThrows=True)
check('5 pushState 차단 예외 없음', err, None)
check('5 pushState 차단 popstate 리스너 0건', log(ctx, '__log.listeners.length'), '0')

# 6) 메인화면 경로는 상대 경로 index.html (하위 경로 배포에서도 같은 폴더의 메인)
check('6 이동 경로는 index.html', 'MAIN' in BLOCK and "'index.html'" in BLOCK, True)

print()
if fails:
    print('FAIL %d건: %s' % (len(fails), ', '.join(fails)))
    raise SystemExit(1)
print('전부 통과 (%d개 항목)' % total[0])
