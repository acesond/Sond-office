#!/usr/bin/env python3
"""#89 피클팀 메시지함 — 기본 화면에서 전체 높이의 3분의 2 이상 검증.

  python3 scripts/test-team-twothirds.py [team.html] [--shots DIR]

성훈님 2026-12-01 #89 “메세지함이 전체화면에 3분의2이상 나오게 해줘”

검증 항목
 1. 새 기기 기본값(localStorage 비어 있음)에서 #timeline 실제 높이가
    390×844 → 563px 이상(66.7%), 1280×900 → 600px 이상(66.7%)
    (짧은 화면 360×740 에서도 2/3 이상)
 2. 기본값 = 오피스 접힘 · 날짜/분류 줄 접힘 · 방 인원 요약 한 줄(👑💻☕🛏️)
 3. 오피스 미니 토글 — '펴기/접기'와 바(요약 줄) 누르기로 오피스가 열리고,
    아이소메트릭 오피스·로비·방 이동이 그대로 동작하며, 선택은 이 기기에 남는다.
 4. 기존 기기 마이그레이션 — 옛 저장값(prefs.officeClosed·office_ratio·filter_collapse)이
    남아 있어도 버전 키(pickle_team_layout_v2)로 한 번만 정리해 새 기본값(2/3)을 적용하고,
    그 뒤 사용자가 고른 선택은 다시 지우지 않는다.
 5. #85 잠금이 풀리기 전에는 레이아웃 키를 읽지도 쓰지도 않는다(마이그레이션도 미실행).
 6. 회귀 — 날짜/분류 줄 한 번에 펴기(요약 칩)·방 인원 요약·방 선택 팝오버·
    가로 넘침 0·콘솔 오류 0

사용법: python3 scripts/test-team-twothirds.py [team.html] [--shots DIR]
"""
import functools
import http.server
import pathlib
import socketserver
import sys
import threading
import time

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent.parent
FILE = HERE / (sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else 'team.html')
SHOTS = pathlib.Path(sys.argv[sys.argv.index('--shots') + 1]) if '--shots' in sys.argv else None
if SHOTS:
    SHOTS.mkdir(parents=True, exist_ok=True)

HASH = '2793555c73023ed59676061b54054f385fe8a89ee98e4a724a2f84cb91b89782'
OFF_KEY = 'pickle_team_office_v1'
MC_KEY = 'pickle_team_filter_collapse_v1'
MIG_KEY = 'pickle_team_layout_v2'
PREF_KEY = 'pickle_team_prefs'
RATIO_KEY = 'pickle_team_office_ratio'

fails, passes = [], 0


def check(name, ok, detail=''):
    global passes
    if ok:
        passes += 1
        print('PASS ' + name + (('  ' + str(detail)) if detail else ''))
    else:
        fails.append(name)
        print('FAIL ' + name + '  ' + str(detail))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


httpd = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(HERE)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:%d/%s?v=%d' % (httpd.server_address[1], FILE.name, int(time.time()))

MEASURE = """() => {
  function box(sel){ var e=document.querySelector(sel); if(!e) return null;
    var r=e.getBoundingClientRect();
    return {h:Math.round(r.height*10)/10, w:Math.round(r.width), visible: !!(r.width && r.height && getComputedStyle(e).display!=='none')}; }
  function clippedBy(e){
    for (var p = e.parentElement; p && p !== document.body; p = p.parentElement){
      var cs = getComputedStyle(p);
      if (cs.overflowX === 'hidden' || cs.overflowX === 'auto' || cs.overflowX === 'scroll') return true;
    }
    return false;
  }
  var over = 0;
  document.querySelectorAll('body *').forEach(function(e){
    var r = e.getBoundingClientRect();
    if (r.width && r.right > window.innerWidth + 0.5 && !clippedBy(e)) over++;
  });
  var tl = document.getElementById('timeline');
  var th = tl ? tl.getBoundingClientRect().height : 0;
  var app = document.getElementById('app');
  var tg = document.getElementById('officeToggle');
  var sum = document.getElementById('officeSummary');
  return {
    vh: window.innerHeight, vw: window.innerWidth,
    appH: app ? Math.round(app.getBoundingClientRect().height*10)/10 : 0,
    tlH: Math.round(th*10)/10,
    tlPct: Math.round(th / window.innerHeight * 1000)/10,
    appPct: app ? Math.round(th / app.getBoundingClientRect().height * 1000)/10 : 0,
    need: Math.round(window.innerHeight*2/3*10)/10,
    officeClosed: document.getElementById('office').classList.contains('closed'),
    offBody: box('.off-body'), offStage: box('#officeStage'),
    offLobby: box('#officeLobby'), offCap: box('#officeCap'),
    togTxt: tg ? tg.textContent.trim() : '', togAria: tg ? tg.getAttribute('aria-expanded') : '',
    sumTxt: sum ? sum.textContent.replace(/\\s+/g,' ').trim() : '',
    sumH: sum ? Math.round(sum.getBoundingClientRect().height) : 0,
    day: box('#dayBar'), cls: box('#clsBar'), chips: box('#mChips'),
    lbRows: document.querySelectorAll('.lb-row').length,
    pins: document.querySelectorAll('#officePins [data-room]').length,
    avs: document.querySelectorAll('#officeAvs .off-av').length,
    roomPop: !!document.querySelector('#roomPop') && !document.querySelector('#roomPop').hidden,
    roomChoices: document.querySelectorAll('#roomPop .rop').length,
    over: over, docW: document.documentElement.scrollWidth
  };
}"""


def state(pg):
    return pg.evaluate(MEASURE)


def store(pg):
    """이 기기에 저장된 레이아웃 키 — 화면 상태와 따로 읽는다."""
    return pg.evaluate("""()=>({
      off: localStorage.getItem('pickle_team_office_v1'),
      mig: localStorage.getItem('pickle_team_layout_v2'),
      mc: localStorage.getItem('pickle_team_filter_collapse_v1'),
      ratio: localStorage.getItem('pickle_team_office_ratio'),
      prefs: localStorage.getItem('pickle_team_prefs')})""")


def fresh(pg):
    """잠금만 풀고, 새 기기 상태(localStorage 비어 있음)로 다시 연다."""
    pg.evaluate("(h)=>{ localStorage.setItem('sond_office_auth_v1', h);"
                " localStorage.removeItem('%s'); localStorage.removeItem('%s');"
                " localStorage.removeItem('%s'); }" % (OFF_KEY, MC_KEY, MIG_KEY), HASH)
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1100)


with sync_playwright() as p:
    br = p.chromium.launch()

    # ── 1) 기본 진입 상태 — 390×844 · 1280×900 (+ 짧은 화면 360×740) ──
    for w, h in ((390, 844), (1280, 900), (360, 740)):
        label = '%dx%d' % (w, h)
        ctx = br.new_context(viewport={'width': w, 'height': h}, is_mobile=(w < 500), has_touch=(w < 500))
        pg = ctx.new_page()
        errs = []
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(BASE, wait_until='load')
        fresh(pg)
        s = state(pg)

        need = round(h * 2 / 3, 1)
        check('[%s] 기본값 — #timeline %spx = 화면 %s%% (필요 %spx · 66.7%%)' % (label.upper(), s['tlH'], s['tlPct'], need),
              s['tlH'] >= need and s['tlPct'] >= 66.7, '실측 %spx' % s['tlH'])
        check('[%s] 기본값 — 오피스 접힘 · 펴기 버튼' % label,
              s['officeClosed'] and s['togTxt'] == '펴기' and s['togAria'] == 'false' and not s['offBody']['visible'],
              'tog %s/%s' % (s['togTxt'], s['togAria']))
        check('[%s] 기본값 — 날짜·분류 줄 접힘 + 요약 칩 한 줄' % label,
              (not s['day']['visible']) and (not s['cls']['visible']) and s['chips']['visible'])
        check('[%s] 접힌 오피스 바에 방 인원 요약 한 줄 (👑 💻 ☕ 🛏️)' % label,
              all(ic in s['sumTxt'] for ic in ('👑', '💻', '☕', '🛏️')) and s['sumH'] <= 18,
              '%s · 높이 %spx' % (s['sumTxt'], s['sumH']))
        check('[%s] 가로 넘침 0' % label, s['over'] == 0 and s['docW'] == s['vw'],
              'over %d · docW %d / vw %d' % (s['over'], s['docW'], s['vw']))
        check('[%s] 콘솔 오류 0' % label, len(errs) == 0, errs[:3])
        if SHOTS:
            pg.screenshot(path=str(SHOTS / ('89-%s-default.png' % label)))
        ctx.close()

    # ── 2) 오피스 펴기 / 접기 · 저장 · 회귀 (390×844) ──
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE, wait_until='load')
    fresh(pg)
    d0 = state(pg)

    pg.click('#officeToggle')
    pg.wait_for_timeout(600)
    o1 = state(pg)
    k1 = store(pg)
    check('펴기 — 오피스 무대·로비가 열린다', o1['offBody']['visible'] and o1['offStage']['h'] >= 120,
          '무대 %s · 로비 %s' % (o1['offStage']['h'], o1['offLobby']['h']))
    check('펴기 — 버튼이 접기로 바뀌고 aria-expanded=true', o1['togTxt'] == '접기' and o1['togAria'] == 'true')
    check('펴기 — 로비 4명 · 방 핀 · 아바타 그대로 (#62·#81)', o1['lbRows'] >= 4 and o1['pins'] >= 4 and o1['avs'] >= 4,
          '로비 %d · 핀 %d · 아바타 %d' % (o1['lbRows'], o1['pins'], o1['avs']))
    check('펴기 — 메시지함이 줄어든다(접힘보다 작다)', o1['tlH'] < d0['tlH'], '%s → %s' % (d0['tlH'], o1['tlH']))
    check('펴기 — 선택이 이 기기에 저장(pickle_team_office_v1=open)', k1['off'] == 'open', k1['off'])
    if SHOTS:
        pg.screenshot(path=str(SHOTS / ('89-390x844-office-open.png')))
        pg.screenshot(path=str(SHOTS / ('89-390x844-office-canvas.png')), clip={'x': 0, 'y': 0, 'width': 390, 'height': 420})

    # 방 핀 클릭 → 방 강조 + 요약이 그 방으로 (방 이동 기능 유지)
    pg.click('#officePins [data-room="work"]')
    pg.wait_for_timeout(400)
    pin = pg.evaluate("""()=>({on: document.querySelectorAll('.off-room.on').length,
                               sum: (document.getElementById('officeSummary')||{}).textContent.replace(/\\s+/g,' ').trim()})""")
    check('펴기 — 방 핀을 누르면 그 방이 강조되고 요약이 바뀐다', pin['on'] >= 1 and '작업실' in pin['sum'], pin)
    pg.click('#officePins [data-room="work"]')
    pg.wait_for_timeout(300)

    # 로비 피클 → 갈 곳 선택 팝오버
    pg.click('.lb-row')
    pg.wait_for_timeout(400)
    pop = state(pg)
    check('펴기 — 로비 피클을 누르면 갈 곳 선택(자동+4방)이 열린다', pop['roomPop'] and pop['roomChoices'] >= 5, pop['roomChoices'])
    pg.keyboard.press('Escape')
    pg.wait_for_timeout(300)

    # 새로고침해도 펼친 선택 유지
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1100)
    r1 = state(pg)
    k2 = store(pg)
    check('새로고침 — 펼친 선택 유지', (not r1['officeClosed']) and r1['togTxt'] == '접기' and k2['off'] == 'open',
          '%s · %s' % (r1['officeClosed'], k2['off']))

    # 다시 접기 → 기본(2/3) 회복 + 저장
    pg.click('#officeToggle')
    pg.wait_for_timeout(600)
    c1 = state(pg)
    k3 = store(pg)
    check('접기 — 다시 접히고 저장(closed)', c1['officeClosed'] and k3['off'] == 'closed' and c1['togTxt'] == '펴기',
          k3['off'])
    check('접기 — #timeline 563px 이상 회복', c1['tlH'] >= 563 and c1['tlPct'] >= 66.7,
          '%spx (%s%%)' % (c1['tlH'], c1['tlPct']))
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1100)
    r2 = state(pg)
    check('새로고침 — 접힌 선택 유지', r2['officeClosed'] and store(pg)['off'] == 'closed')

    # 날짜·분류 줄 — 요약 칩 한 번으로 펴기 (필터 접근 한 번의 탭)
    pg.click('#mChips [data-mtog="day"]')
    pg.wait_for_timeout(350)
    b1 = state(pg)
    check('요약 칩 한 번 — 날짜 줄이 펴진다', b1['day']['visible'])
    pg.click('#cSlotDay [data-mtog="cls"]')
    pg.wait_for_timeout(350)
    b2 = state(pg)
    check('요약 칩 한 번 — 분류 줄도 펴진다', b2['cls']['visible'] and not b2['chips']['visible'])
    check('두 줄을 펴도 가로 넘침 0', b2['over'] == 0 and b2['docW'] == b2['vw'])
    if SHOTS:
        pg.screenshot(path=str(SHOTS / ('89-390x844-bars-open.png')))
    check('콘솔 오류 0', len(errs) == 0, errs[:3])
    ctx.close()

    # ── 3) 오피스 미니 토글 — 펴기/접기 두 번으로 제자리 · 저장값도 따라온다 ──
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.goto(BASE, wait_until='load')
    fresh(pg)
    t0 = state(pg)
    kt0 = store(pg)
    pg.click('#officeToggle'); pg.wait_for_timeout(500)
    t1 = state(pg)
    kt1 = store(pg)
    pg.click('#officeToggle'); pg.wait_for_timeout(500)
    t2 = state(pg)
    kt2 = store(pg)
    check('미니 토글 — 접힘→펼침→접힘 (문구·aria·저장값 순환)',
          t0['officeClosed'] and t0['togTxt'] == '펴기' and kt0['off'] is None and
          (not t1['officeClosed']) and t1['togTxt'] == '접기' and kt1['off'] == 'open' and
          t2['officeClosed'] and t2['togTxt'] == '펴기' and kt2['off'] == 'closed',
          '%s → %s → %s' % (kt0['off'], kt1['off'], kt2['off']))
    hit = pg.evaluate("""()=>{ var b=document.getElementById('officeToggle'), r=b.getBoundingClientRect(),
        cs=getComputedStyle(b,'::after');
        return {w:Math.round(r.width), h:Math.round(r.height),
                hitH:Math.round(r.height-(parseFloat(cs.top)||0)-(parseFloat(cs.bottom)||0))}; }""")
    check('미니 토글 — 펴기 버튼 터치 높이 34px 이상 (::after 포함)', hit['hitH'] >= 34, hit)
    # 접힌 바의 요약 줄을 눌러도 펴진다
    pg.click('#officeSummary')
    pg.wait_for_timeout(500)
    t3 = state(pg)
    kt3 = store(pg)
    check('미니 토글 — 접힌 바(요약 줄)를 눌러도 펴진다', (not t3['officeClosed']) and kt3['off'] == 'open', kt3['off'])
    ctx.close()

    # ── 4) 기존 기기 마이그레이션 — 옛 저장값이 있어도 새 기본값(2/3) 적용 ──
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE, wait_until='load')
    pg.evaluate("""(a)=>{ var h=a.h;
        localStorage.setItem('sond_office_auth_v1', h);
        localStorage.removeItem(a.mig); localStorage.removeItem(a.off);
        localStorage.setItem(a.mc, '{"day":false,"cls":false}');          /* 옛: 둘 다 펼침 */
        localStorage.setItem(a.ratio, '0.85');                             /* 옛: 무대 크게 */
        localStorage.setItem(a.pref, JSON.stringify({target:'eomma70', project:'general', officeClosed:false})); }""",
                {'h': HASH, 'mig': MIG_KEY, 'off': OFF_KEY, 'mc': MC_KEY, 'ratio': RATIO_KEY, 'pref': PREF_KEY})
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1200)
    m = state(pg)
    km = store(pg)
    check('마이그레이션 — 버전 키가 찍힌다', km['mig'] == '2', km['mig'])
    check('마이그레이션 — 기본값 적용(오피스 접힘 · 두 줄 접힘)',
          m['officeClosed'] and (not m['day']['visible']) and (not m['cls']['visible']) and m['chips']['visible'])
    check('마이그레이션 — 옛 키 정리(mc·ratio·off)', km['mc'] is None and km['ratio'] is None and km['off'] is None,
          'mc %s · ratio %s · off %s' % (km['mc'], km['ratio'], km['off']))
    check('마이그레이션 — 대상·프로젝트 선택은 남긴다', 'eomma70' in (km['prefs'] or '') and 'general' in (km['prefs'] or ''),
          km['prefs'])
    check('마이그레이션 — 기본 #timeline 563px 이상(66.7%)', m['tlH'] >= 563 and m['tlPct'] >= 66.7,
          '%spx (%s%%)' % (m['tlH'], m['tlPct']))
    if SHOTS:
        pg.screenshot(path=str(SHOTS / ('89-390x844-existing-device.png')))
    # 마이그레이션은 한 번만 — 그 뒤 사용자가 편 선택을 다시 지우지 않는다
    pg.click('#officeToggle')
    pg.wait_for_timeout(500)
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1100)
    m2 = state(pg)
    check('마이그레이션은 한 번만 — 그 뒤 펼친 선택이 유지된다',
          (not m2['officeClosed']) and store(pg)['off'] == 'open' and store(pg)['mig'] == '2', store(pg)['off'])
    check('마이그레이션 — 콘솔 오류 0', len(errs) == 0, errs[:3])
    ctx.close()

    # ── 5) 저장된 선택이 기본값보다 우선 (펼침으로 저장된 기기) ──
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.goto(BASE, wait_until='load')
    pg.evaluate("(h)=>{ localStorage.setItem('sond_office_auth_v1', h);"
                " localStorage.setItem('%s','2'); localStorage.setItem('%s','open'); }" % (MIG_KEY, OFF_KEY), HASH)
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1100)
    st = state(pg)
    check('저장된 펼침 — 기본값(접힘)보다 저장된 선택을 따른다',
          (not st['officeClosed']) and st['togTxt'] == '접기', store(pg)['off'])
    ctx.close()

    # ── 6) #85 잠금 경계 — 잠긴 동안 레이아웃 키를 읽지도 쓰지도 않는다 ──
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.add_init_script("""
      window.__off = { reads: 0, writes: 0, keys: {} };
      const KEYS = ['%s','%s','%s','%s','%s'];
      const g = Storage.prototype.getItem, s = Storage.prototype.setItem, r = Storage.prototype.removeItem;
      Storage.prototype.getItem = function(k){ if (KEYS.indexOf(k) >= 0){ window.__off.reads++; window.__off.keys[k]=(window.__off.keys[k]||0)+1; } return g.call(this, k); };
      Storage.prototype.setItem = function(k, v){ if (KEYS.indexOf(k) >= 0){ window.__off.writes++; window.__off.keys[k]=(window.__off.keys[k]||0)+1; } return s.call(this, k, v); };
      Storage.prototype.removeItem = function(k){ if (KEYS.indexOf(k) >= 0){ window.__off.writes++; window.__off.keys[k]=(window.__off.keys[k]||0)+1; } return r.call(this, k); };
    """ % (OFF_KEY, MC_KEY, MIG_KEY, RATIO_KEY, PREF_KEY))
    pg.goto(BASE, wait_until='load')
    pg.evaluate("""(a)=>{ var h=a.h;
        localStorage.removeItem('sond_office_auth_v1'); localStorage.removeItem(a.mig);
        localStorage.setItem(a.off,'open'); localStorage.setItem(a.mc,'{"day":true,"cls":true}');
        localStorage.setItem(a.ratio,'0.85');
        localStorage.setItem(a.pref, JSON.stringify({target:'eomma70', officeClosed:false})); }""",
                {'h': HASH, 'mig': MIG_KEY, 'off': OFF_KEY, 'mc': MC_KEY, 'ratio': RATIO_KEY, 'pref': PREF_KEY})
    pg.evaluate("()=>{ window.__off.reads=0; window.__off.writes=0; window.__off.keys={}; }")
    pg.reload(wait_until='load')
    pg.wait_for_timeout(900)
    locked = pg.evaluate("""()=>({ off: window.__off,
        gate: !!document.querySelector('#sondGate') && getComputedStyle(document.getElementById('sondGate')).display !== 'none',
        appHidden: getComputedStyle(document.getElementById('app')).display === 'none' ||
                   document.documentElement.className.indexOf('sond-locked') >= 0 }) """)
    check('#85 잠긴 동안 레이아웃 키를 읽지 않음', locked['off']['reads'] == 0, locked['off'])
    check('#85 잠긴 동안 레이아웃 키를 쓰지 않음(마이그레이션도 미실행)', locked['off']['writes'] == 0, locked['off'])
    check('#85 잠금 화면이 그대로 (본문 렌더링 차단)', locked['gate'] and locked['appHidden'], locked)

    pg.evaluate("(h)=>localStorage.setItem('sond_office_auth_v1', h)", HASH)
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1200)
    unlocked = pg.evaluate("""()=>({ off: window.__off,
        closed: document.getElementById('office').classList.contains('closed'),
        mig: localStorage.getItem('pickle_team_layout_v2'),
        tlH: Math.round(document.getElementById('timeline').getBoundingClientRect().height) }) """)
    check('#85 잠금을 풀면 그때 마이그레이션 + 저장값 적용(옛 펼침은 지워짐)',
          unlocked['closed'] is True and unlocked['mig'] == '2' and unlocked['off']['reads'] >= 1 and unlocked['off']['writes'] >= 1,
          unlocked)
    ctx.close()
    br.close()

httpd.shutdown()
print('\n' + ('ALL PASS (%d)' % passes if not fails else 'FAIL %d · PASS %d' % (len(fails), passes)))
sys.exit(1 if fails else 0)
