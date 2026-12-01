#!/usr/bin/env python3
"""#88 피클팀 메시지 영역 — 날짜 줄·분류 줄 접기/펴기 검증.

  python3 scripts/test-team-collapse.py [team.html] [--shots DIR]

검증 항목 (성훈님 2026-12-01 #88 “피클팀 메세지보는 부분이 너무 작아
          날짜별 승인, 루틴 열 접었다 폈다 하게해”)
 1. 두 개의 독립 토글 — #dayBar 와 #clsBar 를 따로 접고 편다(하나 접어도 다른 쪽 상태 유지)
 2. 접으면 그 줄이 display:none 이 되어 #timeline 높이가 그만큼 실제로 커진다
    390×844 · 1280×900 에서 ① 둘 다 펼침 ② 날짜만 접음 ③ 분류만 접음 ④ 둘 다 접음 실측
 3. 접힌 줄의 요약 칩(📅 오늘 ▾ · 🗂 승인 ▾)이 살아 있는 줄에 남아 지금 상태를 보여 준다
 4. 접힘 상태는 localStorage(pickle_team_filter_collapse_v1)에 저장되고 새로고침해도 유지된다
 5. #85 잠금이 풀리기 전에는 그 키를 읽지도 쓰지도 않는다
 6. 접근성 — aria-expanded 갱신, 누를 수 있는 영역 44×44 이상, Enter/Space 동작
 7. 회귀 금지 — 4종 분류 탭(#64)·날짜 탭(#49)·검색·4호기(@bestny, #81) 그대로,
    접고 펴도 읽던 스크롤 자리를 잃지 않는다(#62·#67), 가로 넘침 0, 콘솔 오류 0

사용법: python3 scripts/test-team-collapse.py [team.html]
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
MC_KEY = 'pickle_team_filter_collapse_v1'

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
    return {h:Math.round(r.height*10)/10, w:Math.round(r.width), visible: !!(r.width && r.height)}; }
  function hit(sel){
    var e = document.querySelector(sel); if(!e) return null;
    var r = e.getBoundingClientRect(); var cs = getComputedStyle(e, '::after');
    var l=parseFloat(cs.left)||0, rt=parseFloat(cs.right)||0, t=parseFloat(cs.top)||0, b=parseFloat(cs.bottom)||0;
    return {w:Math.round(r.width), h:Math.round(r.height),
            hitW:Math.round(r.width - l - rt), hitH:Math.round(r.height - t - b)};
  }
  var tl = document.getElementById('timeline');
  var tr = tl.getBoundingClientRect();
  var fully = 0, part = 0;
  tl.querySelectorAll('.msg').forEach(function(m){
    var r = m.getBoundingClientRect();
    if (r.height <= 0) return;
    if (r.top >= tr.top - 0.5 && r.bottom <= tr.bottom + 0.5) fully++;
    else if (r.bottom > tr.top && r.top < tr.bottom) part++;
  });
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
  return {
    tlH: Math.round(tr.height), tlTop: Math.round(tr.top), scrollTop: Math.round(tl.scrollTop),
    fully: fully, part: part,
    day: box('#dayBar'), cls: box('#clsBar'), chips: box('#mChips'),
    dayAria: document.getElementById('mtogDay').getAttribute('aria-expanded'),
    clsAria: document.getElementById('mtogCls').getAttribute('aria-expanded'),
    togDayHit: hit('#mtogDay'), togClsHit: hit('#mtogCls'),
    chipDay: hit('#cSlotCls .mchip'), chipCls: hit('#cSlotDay .mchip'), chipBoth: hit('#mChips .mchip'),
    chipTxt: Array.from(document.querySelectorAll('.mchip b')).map(function(b){ return b.textContent; }),
    clsTabs: document.querySelectorAll('#clsTabs .ctab').length,
    dayTabs: document.querySelectorAll('#dayTabs .dtab').length,
    over: over, docW: document.documentElement.scrollWidth, vw: window.innerWidth
  };
}"""


def state(pg):
    return pg.evaluate(MEASURE)


def open_bar(pg, which):
    """그 줄을 펼쳐 둔다 — 이미 펼쳐져 있으면 아무것도 하지 않는다."""
    if not state(pg)[which]['visible']:
        pg.evaluate("""(w)=>{ var b=document.querySelector('#cSlotDay [data-mtog="'+w+'"],'
            +' #cSlotCls [data-mtog="'+w+'"], #mChips [data-mtog="'+w+'"]'); if (b) b.click(); }""", which)
        pg.wait_for_timeout(300)


def close_bar(pg, which):
    """그 줄을 접어 둔다 — 이미 접혀 있으면 아무것도 하지 않는다."""
    if state(pg)[which]['visible']:
        pg.evaluate("(w)=>{ document.getElementById(w==='day'?'mtogDay':'mtogCls').click(); }", which)
        pg.wait_for_timeout(300)


def measured(pg):
    return pg.evaluate(MEASURE)


with sync_playwright() as p:
    br = p.chromium.launch()

    for w, h in ((390, 844), (1280, 900)):
        label = '%dx%d' % (w, h)
        ctx = br.new_context(viewport={'width': w, 'height': h}, is_mobile=(w < 500), has_touch=(w < 500))
        pg = ctx.new_page()
        errs = []
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(BASE, wait_until='load')
        pg.evaluate("""(h)=>{ localStorage.setItem('sond_office_auth_v1', h);
                            localStorage.removeItem('pickle_team_filter_collapse_v1'); }""", HASH)
        pg.reload(wait_until='load')
        pg.wait_for_timeout(1100)

        # ⓪ #89 — 저장값이 없는 새 기기의 기본은 ‘날짜·분류 둘 다 접힘’ + 요약 칩 한 줄
        s0 = state(pg)
        check('[%s] ⓪ 새 기기 기본값 — 두 줄이 접혀 있고 요약 줄이 보인다 (#89)' % label,
              (not s0['day']['visible']) and (not s0['cls']['visible']) and s0['chips']['visible'],
              '날짜 %s · 분류 %s · 요약 %s' % (s0['day']['visible'], s0['cls']['visible'], s0['chips']['visible']))
        open_bar(pg, 'day')
        open_bar(pg, 'cls')

        pg.click('#dayTabs [data-day="all"]')
        pg.wait_for_timeout(400)

        s1 = state(pg)
        check('[%s] ① 둘 다 펼침 — 두 줄이 보인다' % label,
              bool(s1['day']['visible'] and s1['cls']['visible'] and not s1['chips']['visible']))
        if SHOTS:
            pg.screenshot(path=str(SHOTS / ('88-%s-1-both-open.png' % label)))

        # ② 날짜 줄만 접기 (버튼 클릭)
        pg.click('#mtogDay')
        pg.wait_for_timeout(350)
        s2 = state(pg)
        if SHOTS:
            pg.screenshot(path=str(SHOTS / ('88-%s-2-day-closed.png' % label)))
        check('[%s] ② 날짜 줄만 접힘' % label,
              (not s2['day']['visible']) and s2['cls']['visible'] and s2['dayAria'] == 'false' and s2['clsAria'] == 'true')
        check('[%s] ② 대화창이 날짜 줄 높이만큼 커짐' % label,
              s2['tlH'] > s1['tlH'], '① %d → ② %d (+%d)' % (s1['tlH'], s2['tlH'], s2['tlH'] - s1['tlH']))
        check('[%s] ② 접힌 날짜 칩이 분류 줄에 남음' % label,
              bool(s2['chipDay'] and s2['chipDay']['w'] > 0), s2['chipTxt'][:1])

        # ③ 날짜 줄 펴고 분류 줄만 접기 (칩으로 펼치고, 분류 줄 버튼으로 접기)
        pg.click('#cSlotCls [data-mtog="day"]')
        pg.wait_for_timeout(300)
        pg.click('#mtogCls')
        pg.wait_for_timeout(350)
        s3 = state(pg)
        if SHOTS:
            pg.screenshot(path=str(SHOTS / ('88-%s-3-cls-closed.png' % label)))
        check('[%s] ③ 분류 줄만 접힘 (날짜 줄은 그대로 펼침)' % label,
              s3['day']['visible'] and (not s3['cls']['visible']) and s3['dayAria'] == 'true' and s3['clsAria'] == 'false')
        check('[%s] ③ 대화창이 분류 줄 높이만큼 커짐' % label,
              s3['tlH'] > s1['tlH'], '① %d → ③ %d (+%d)' % (s1['tlH'], s3['tlH'], s3['tlH'] - s1['tlH']))
        check('[%s] ③ 접힌 분류 칩이 날짜 줄에 남음' % label,
              bool(s3['chipCls'] and s3['chipCls']['w'] > 0), s3['chipTxt'][:1])

        # ④ 둘 다 접기
        pg.click('#mtogDay')
        pg.wait_for_timeout(400)
        s4 = state(pg)
        if SHOTS:
            pg.screenshot(path=str(SHOTS / ('88-%s-4-both-closed.png' % label)))
        check('[%s] ④ 둘 다 접힘 — 요약 줄 한 줄만' % label,
              (not s4['day']['visible']) and (not s4['cls']['visible']) and s4['chips']['visible'])
        check('[%s] ④ 대화창이 가장 넓다' % label,
              s4['tlH'] >= max(s2['tlH'], s3['tlH']),
              '① %d → ② %d · ③ %d · ④ %d' % (s1['tlH'], s2['tlH'], s3['tlH'], s4['tlH']))
        check('[%s] ④ 요약 줄에 날짜·분류 칩이 둘 다 있음' % label,
              len([t for t in s4['chipTxt'] if t]) >= 2, s4['chipTxt'])
        check('[%s] 카드 높이 44 — 접힌 칩 터치 영역' % label,
              bool(s4['chipBoth'] and s4['chipBoth']['hitH'] >= 44 and s4['chipBoth']['hitW'] >= 44),
              s4['chipBoth'])
        check('[%s] 펼친 상태 접기 버튼 터치 영역 44×44 이상' % label,
              bool(s1['togDayHit']) and s1['togDayHit']['hitW'] >= 44 and s1['togDayHit']['hitH'] >= 44 and
              bool(s1['togClsHit']) and s1['togClsHit']['hitW'] >= 44 and s1['togClsHit']['hitH'] >= 44,
              '날짜 %s · 분류 %s' % (s1['togDayHit'], s1['togClsHit']))
        check('[%s] 가로 넘침 0' % label, s4['over'] == 0 and s4['docW'] == s4['vw'],
              'over %d · docW %d / vw %d' % (s4['over'], s4['docW'], s4['vw']))

        # 5) 새로고침 기억
        pg.reload(wait_until='load')
        pg.wait_for_timeout(1000)
        s5 = state(pg)
        saved = pg.evaluate("()=>localStorage.getItem('%s')" % MC_KEY)
        check('[%s] 5) 새로고침해도 접힘 유지' % label,
              (not s5['day']['visible']) and (not s5['cls']['visible']) and saved == '{"day":true,"cls":true}',
              saved)

        # 6) 키보드 — Enter / Space 로 토글
        pg.click('#mChips [data-mtog="day"]')   # 날짜 줄만 펼치기
        pg.wait_for_timeout(300)
        pg.focus('#mtogDay')
        pg.keyboard.press('Enter')
        pg.wait_for_timeout(250)
        k1 = state(pg)
        pg.focus('#mChips [data-mtog="day"]') if not k1['day']['visible'] else pg.focus('#mtogDay')
        pg.keyboard.press('Space')
        pg.wait_for_timeout(250)
        k2 = state(pg)
        check('[%s] 6) Enter 로 접기 / Space 로 펼치기' % label,
              (k1['dayAria'] == 'false') and (k2['dayAria'] == 'true'),
              'Enter → %s · Space → %s' % (k1['dayAria'], k2['dayAria']))

        # 7) 회귀 — 4종 분류 탭·날짜 탭·4호기·스크롤 보존
        open_bar(pg, 'cls')
        cls_state = pg.evaluate("""()=>{ var b=document.querySelector('#clsTabs [data-cls="approve"]');
            if(!b) return null; b.click(); return 1; }""")
        pg.wait_for_timeout(400)
        cls_on = pg.evaluate("""()=>({on: (document.querySelector('#clsTabs .ctab.on')||{}).getAttribute &&
            document.querySelector('#clsTabs .ctab.on').getAttribute('data-cls'),
            tl: document.getElementById('timeline').innerHTML.length,
            chip: (document.querySelector('.mchip b')||{}).textContent})""")
        check('[%s] 7) 4종 분류 탭 동작(#64) + 접힌 분류 칩 글자 갱신' % label,
              cls_state == 1 and cls_on['on'] == 'approve' and cls_on['tl'] > 100,
              cls_on)
        close_bar(pg, 'cls')             # 분류 보기에서 분류 줄을 접어 칩 글자가 '승인'인지
        pg.wait_for_timeout(300)
        chip_cls = pg.evaluate("""()=>{var b=document.querySelector('#cSlotDay .mchip b, #mChips .mchip b'); return b && b.textContent;}""")
        check('[%s] 7) 접힌 칩이 지금 분류(승인)를 보여 줌' % label, chip_cls == '승인', chip_cls)
        open_bar(pg, 'cls')
        pg.click('#clsTabs [data-cls=""]')
        pg.wait_for_timeout(300)
        best = pg.evaluate("()=>document.querySelectorAll('[data-who=\"bestny\"], option[value=\"bestny\"]').length")
        check('[%s] 7) 4호기(@bestny) 그대로 (#81)' % label, best >= 1, best)

        # 스크롤 보존 — 긴 대화(전체 날짜)의 중간에서 접고 펴기
        open_bar(pg, 'day')
        pg.click('#dayTabs [data-day="all"]')
        pg.wait_for_timeout(500)
        # scroll-behavior:smooth 라서 그냥 대입하면 애니메이션이 걸린다 — 잠깐 auto 로 바꿔 즉시 옮긴다
        pg.evaluate("""()=>{ var t=document.getElementById('timeline');
            var b=t.style.scrollBehavior; t.style.scrollBehavior='auto'; t.scrollTop=2400;
            t.scrollTop=2400; t.style.scrollBehavior=b; }""")
        pg.wait_for_timeout(350)
        before = pg.evaluate("()=>Math.round(document.getElementById('timeline').scrollTop)")
        close_bar(pg, 'day')
        after = pg.evaluate("()=>Math.round(document.getElementById('timeline').scrollTop)")
        open_bar(pg, 'day')
        after2 = pg.evaluate("()=>Math.round(document.getElementById('timeline').scrollTop)")
        check('[%s] 7) 접고 펴도 읽던 스크롤 자리 유지(#62·#67)' % label,
              before > 2000 and after == before and after2 == before,
              'before %d → 접음 %d → 펾 %d' % (before, after, after2))

        check('[%s] 콘솔 오류 0' % label, len(errs) == 0, errs[:3])
        ctx.close()

    # ---- #85 잠금 경계: 잠금이 풀리기 전에는 MC_KEY 를 읽지도 쓰지도 않는다 ----
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.add_init_script("""
      window.__mc = { reads: 0, writes: 0 };
      const g = Storage.prototype.getItem, s = Storage.prototype.setItem;
      Storage.prototype.getItem = function(k){ if (k === 'pickle_team_filter_collapse_v1') window.__mc.reads++; return g.call(this, k); };
      Storage.prototype.setItem = function(k, v){ if (k === 'pickle_team_filter_collapse_v1') window.__mc.writes++; return s.call(this, k, v); };
    """)
    pg.goto(BASE, wait_until='load')
    pg.evaluate("""(h)=>{ localStorage.removeItem('sond_office_auth_v1');
                        localStorage.setItem('pickle_team_filter_collapse_v1', '{"day":true,"cls":true}'); }""", HASH)
    pg.reload(wait_until='load')
    pg.wait_for_timeout(900)
    locked = pg.evaluate("""()=>({ mc: window.__mc,
        gate: !!document.querySelector('#sondGate') && getComputedStyle(document.getElementById('sondGate')).display !== 'none',
        appHidden: getComputedStyle(document.getElementById('app')).display === 'none' ||
                   document.documentElement.className.indexOf('sond-locked') >= 0,
        dayVisible: !!document.querySelector('#dayBar').getBoundingClientRect().height })""")
    check('#85 잠긴 동안 접힘 상태를 읽지 않음', locked['mc']['reads'] == 0, locked['mc'])
    check('#85 잠긴 동안 접힘 상태를 쓰지 않음', locked['mc']['writes'] == 0, locked['mc'])
    check('#85 잠금 화면이 그대로 (본문 렌더링 차단)', locked['gate'] and locked['appHidden'], locked)

    # 잠금을 풀면 그때 읽어서 적용한다
    pg.evaluate("(h)=>localStorage.setItem('sond_office_auth_v1', h)", HASH)
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1000)
    unlocked = pg.evaluate("""()=>({ mc: window.__mc,
        day: !!document.querySelector('#dayBar').getBoundingClientRect().height,
        chips: !!document.querySelector('#mChips').getBoundingClientRect().height })""")
    check('#85 잠금을 풀면 저장된 접힘 상태를 적용', unlocked['day'] is False and unlocked['chips'] is True and unlocked['mc']['reads'] >= 1,
          unlocked)
    ctx.close()
    br.close()

httpd.shutdown()
print('\n' + ('ALL PASS (%d)' % passes if not fails else 'FAIL %d · PASS %d' % (len(fails), passes)))
sys.exit(1 if fails else 0)
