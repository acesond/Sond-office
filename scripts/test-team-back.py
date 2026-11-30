#!/usr/bin/env python3
"""#70 뒤로가기 검증 — team.html 의 뒤로가기 블록을 quickjs 로 그대로 실행한다.

#70 후속(성훈님 "이전화면 가기로 해줘") 반영 후 기대 동작
 1. 열려 있는 창(라이트박스·상세 시트·방 팝오버)이 있으면 뒤로가기는 그 창만 닫고 team.html 에 머문다
 2. 창을 닫은 뒤에도 가드를 다시 세워, 다음 뒤로가기도 창 닫기로 쓸 수 있다
 3. 열린 창이 하나도 없을 때만 대표실(index.html)로 나간다
 4. 대표실(index.html)에서 들어온 경우 → 기본 뒤로가기는 손대지 않되(가드 없음),
    창을 띄운 동안만 가드를 세워 첫 뒤로가기가 창을 닫게 한다. 창이 없으면 replace 하지 않고
    원래 항목(대표실)로 한 칸 더 간다(history.back) — 중복 리다이렉트·bfcache 손실 방지
 5. 바로가기·즐겨찾기·새 탭(리퍼러 없음/외부) → 가드 1개를 심고, 뒤로가기에서 index.html 로 replace
 6. 새로고침(state 가 남아 있음) → 가드를 다시 심지 않되, 뒤로가기 처리는 그대로 동작
 7. 앞으로가기로 가드 항목에 돌아온 경우 → 이동하지 않는다
 8. pushState 가 막힌 환경 → 예외 없이 기본 동작 유지(리스너 미등록)

사용법: python3 scripts/test-team-back.py [team.html]
"""
import sys

import quickjs

SRC = open(sys.argv[1] if len(sys.argv) > 1 else 'team.html', encoding='utf-8').read()

MARK = '<!-- ── 🔙 뒤로가기 — 열린 창부터 닫기 (#70 후속)'
start = SRC.index(MARK)
s = SRC.index('<script>', start) + len('<script>')
e = SRC.index('</script>', s)
BLOCK = SRC[s:e]

STUB = r'''
var __log = { pushes: [], replaces: [], hrefs: [], listeners: [], backs: 0 };
var __cfg = { referrer: '', state: null, pushThrows: false, url: 'https://acesond.github.io/Sond-office/team.html' };
var history = {
  get state(){ return __cfg.state; },
  pushState: function(st, title, url){
    if (__cfg.pushThrows) throw new Error('blocked');
    __log.pushes.push({ state: st, title: title, url: url });
    __cfg.state = st;
  },
  back: function(){ __log.backs += 1; }
};
var location = {
  get href(){ return __cfg.url; },
  set href(v){ __log.hrefs.push(v); },
  replace: function(v){ __log.replaces.push(v); }
};
var __ov = { open: false, closes: 0, kinds: [] };
var document = { get referrer(){ return __cfg.referrer; } };
var window = {
  addEventListener: function(name, fn){ if (name === 'popstate') __log.listeners.push(fn); },
  sondTeamOverlay: {
    anyOpen: function(){ return __ov.open; },
    closeTop: function(){ __ov.closes += 1; __ov.kinds.push('top'); __ov.open = false; return 'lightbox'; }
  }
};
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


def back(ctx, state='null'):
    """뒤로가기 1회: 브라우저처럼 history.state 가 그 항목의 state 로 바뀐 뒤 popstate"""
    ctx.eval('__cfg.state = %s;' % state)
    ctx.eval('__log.listeners[0]({ state: %s });' % state)


def open_window(ctx):
    ctx.eval('window.sondOverlayOpened();')


def set_window(ctx, open_):
    ctx.eval('__ov.open = %s;' % ('true' if open_ else 'false'))


# ── 1) 대표실에서 들어온 경우: 가드를 심지 않고, 창이 없으면 기본 뒤로가기를 건드리지 않는다
for ref in ('https://acesond.github.io/Sond-office/',
            'https://acesond.github.io/Sond-office/index.html',
            'https://acesond.github.io/Sond-office/index.html?tab=ideas#x'):
    ctx, err = run(referrer=ref)
    check('1 대표실 진입 pushState 0건 [' + ref + ']', log(ctx, '__log.pushes.length'), '0')
    check('1 대표실 진입 예외 없음 [' + ref + ']', err, None)
    check('1 대표실 진입 popstate 리스너 1건 [' + ref + ']', log(ctx, '__log.listeners.length'), '1')
    # 창 없는 상태의 popstate(앞으로가기 복귀 등)는 아무것도 하지 않는다
    back(ctx)
    check('1 대표실 진입 창 없음 → 이동 0건 [' + ref + ']', log(ctx, '__log.replaces.length'), '0')
    check('1 대표실 진입 창 없음 → history.back 0건 [' + ref + ']', log(ctx, '__log.backs'), '0')

# ── 2) 바로가기·즐겨찾기·새 탭(리퍼러 없음): 가드 1개
ctx, err = run(referrer='')
check('2 리퍼러 없음 예외 없음', err, None)
check('2 리퍼러 없음 pushState 1건', log(ctx, '__log.pushes.length'), '1')
check('2 pushState 마커', log(ctx, '__log.pushes[0].state.sondTeamBackToMain'), '1')
check('2 pushState 같은 URL', log(ctx, '__log.pushes[0].url'), '"https://acesond.github.io/Sond-office/team.html"')
check('2 popstate 리스너 1건', log(ctx, '__log.listeners.length'), '1')

# 2a) 창이 없을 때 뒤로가기 → index.html replace
back(ctx)
check('2a 창 없음 뒤로가기 → replace index.html', log(ctx, '__log.replaces'), '["index.html"]')
check('2a location.href 대입 없음(replace 사용)', log(ctx, '__log.hrefs.length'), '0')

# 2b) 창이 열려 있을 때 뒤로가기 → 그 창만 닫고 머문다(+가드 재장전)
ctx, err = run(referrer='')
open_window(ctx)
check('2b 창 열림 가드 유지(pushState 1건)', log(ctx, '__log.pushes.length'), '1')
set_window(ctx, True)
back(ctx)
check('2b 창 있음 뒤로가기 → 창 1개 닫힘', log(ctx, '__ov.closes'), '1')
check('2b 창 있음 뒤로가기 → replace 0건', log(ctx, '__log.replaces.length'), '0')
check('2b 창 있음 뒤로가기 → 가드 재장전(pushState 2건)', log(ctx, '__log.pushes.length'), '2')
check('2b 재장전 후 state 마커', log(ctx, '__log.pushes[1].state.sondTeamBackToMain'), '1')
# 창이 모두 닫힌 뒤 한 번 더 뒤로가기 → index.html
back(ctx)
check('2b 창 닫힌 뒤 뒤로가기 → replace index.html', log(ctx, '__log.replaces'), '["index.html"]')

# 2c) 창을 UI로 닫아도(가드 남음) 다음 뒤로가기는 메인으로
ctx, _ = run(referrer='')
open_window(ctx)
set_window(ctx, True)
ctx.eval('window.sondTeamOverlay.closeTop();')   # ✕ / Esc 로 닫음
back(ctx)
check('2c UI로 닫은 뒤 뒤로가기 → 창 안 닫힘', log(ctx, '__ov.closes'), '1')
check('2c UI로 닫은 뒤 뒤로가기 → replace index.html', log(ctx, '__log.replaces'), '["index.html"]')

# 2d) 외부 사이트·다른 탭에서 들어온 경우도 같다
for ref in ('https://acesond.github.io/Sond-office/team.html',          # 새로고침
            'https://acesond.github.io/Sond-coin-app/',
            'https://accounts.google.com/'):
    ctx, err = run(referrer=ref)
    check('2d 리퍼러 ' + ref + ' → 가드 설치', log(ctx, '__log.listeners.length'), '1')
    back(ctx)
    check('2d 리퍼러 ' + ref + ' → replace index.html', log(ctx, '__log.replaces'), '["index.html"]')

# ── 3) 대표실에서 들어와 창을 띄운 경우: 그때만 가드를 세우고, 창을 닫으면 원래 항목(대표실)로
ctx, err = run(referrer='https://acesond.github.io/Sond-office/index.html')
check('3 대표실 진입 + 창 열기 전 pushState 0건', log(ctx, '__log.pushes.length'), '0')
open_window(ctx)
check('3 창 열림 → 가드 1건', log(ctx, '__log.pushes.length'), '1')
set_window(ctx, True)
back(ctx)
check('3 창 있음 뒤로가기 → 창 1개 닫힘', log(ctx, '__ov.closes'), '1')
check('3 창 있음 뒤로가기 → replace 0건', log(ctx, '__log.replaces.length'), '0')
check('3 창 있음 뒤로가기 → history.back 0건(다음 뒤로가기는 자연 이탈)', log(ctx, '__log.backs'), '0')
check('3 창 있음 뒤로가기 → 가드 재장전 없음', log(ctx, '__log.pushes.length'), '1')

# 3b) 대표실 진입 + 창을 ✕로 닫은 뒤 뒤로가기 → replace 가 아니라 history.back(원래 대표실 항목)
ctx, _ = run(referrer='https://acesond.github.io/Sond-office/index.html')
open_window(ctx)
set_window(ctx, True)
ctx.eval('window.sondTeamOverlay.closeTop();')
back(ctx)
check('3b 대표실 진입 UI 닫기 후 뒤로가기 → replace 0건', log(ctx, '__log.replaces.length'), '0')
check('3b 대표실 진입 UI 닫기 후 뒤로가기 → history.back 1건', log(ctx, '__log.backs'), '1')

# 3c) 대표실 진입 + 창을 다시 열면 가드를 다시 세운다
ctx, _ = run(referrer='https://acesond.github.io/Sond-office/index.html')
open_window(ctx)
set_window(ctx, True)
back(ctx)                     # 창 닫힘, 가드 소비
open_window(ctx)              # 창 다시 열기
check('3c 창 다시 열기 → 가드 재장전(pushState 2건)', log(ctx, '__log.pushes.length'), '2')
set_window(ctx, True)
back(ctx)
check('3c 다시 연 창도 뒤로가기로 닫힘', log(ctx, '__ov.closes'), '2')
check('3c 다시 연 창 닫기 → replace 0건', log(ctx, '__log.replaces.length'), '0')

# ── 4) 새로고침으로 state 가 남아 있는 경우 — 다시 심지 않되 처리한다
ctx, err = run(referrer='https://acesond.github.io/Sond-office/team.html',
               state='{"sondTeamBackToMain":1}')
check('4 새로고침 pushState 0건', log(ctx, '__log.pushes.length'), '0')
check('4 새로고침 popstate 리스너 1건', log(ctx, '__log.listeners.length'), '1')
back(ctx)
check('4 새로고침 뒤로가기 → replace', log(ctx, '__log.replaces'), '["index.html"]')

# ── 5) 앞으로가기로 가드 항목에 돌아온 경우 — 이동하지 않는다
ctx, _ = run(referrer='')
back(ctx, state='{ "sondTeamBackToMain": 1 }')
check('5 앞으로가기 → replace 0건', log(ctx, '__log.replaces.length'), '0')
check('5 앞으로가기 → href 대입 0건', log(ctx, '__log.hrefs.length'), '0')
# 앞으로가기 뒤 다시 뒤로가기 → 창 없으면 메인
back(ctx)
check('5 앞으로가기 뒤 뒤로가기 → replace index.html', log(ctx, '__log.replaces'), '["index.html"]')

# ── 6) pushState 가 막힌 환경 — 예외 없이 기본 동작 유지
ctx, err = run(referrer='', pushThrows=True)
check('6 pushState 차단 예외 없음', err, None)
check('6 pushState 차단 popstate 리스너 0건', log(ctx, '__log.listeners.length'), '0')
check('6 pushState 차단 창 열기 예외 없음', ctx.eval('(function(){try{if(window.sondOverlayOpened)window.sondOverlayOpened();return "ok"}catch(e){return e.message}})()'), 'ok')

# ── 7) 이동 경로·구현 확인
check('7 이동 경로는 index.html', 'MAIN' in BLOCK and "'index.html'" in BLOCK, True)
check('7 첫 뒤로가기는 창 닫기(closeTopWindow)', 'closeTopWindow()' in BLOCK, True)

# ── 8) team.html 쪽 통로(창 상태·닫기 순서)가 본문에 연결돼 있는지
for needle in ("window.sondTeamOverlay", 'anyOpen', 'closeLightbox(); return',
               'closeSheet(); return', 'closeRoomPop(); return', 'window.sondOverlayOpened'):
    total[0] += 1
    ok = needle in SRC
    print(('PASS ' if ok else 'FAIL ') + '8 team.html 연결: ' + needle)
    if not ok:
        fails.append('8 ' + needle)
# 열리는 세 곳에서 가드에 알린다 (openSheet·openLightbox·openRoomPop)
check('8 notifyOverlayOpened 호출 3곳', SRC.count('notifyOverlayOpened();'), 3)   # openSheet·openLightbox·openRoomPop

print()
if fails:
    print('FAIL %d건: %s' % (len(fails), ', '.join(fails)))
    raise SystemExit(1)
print('전부 통과 (%d개 항목)' % total[0])
