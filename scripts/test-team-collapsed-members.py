#!/usr/bin/env python3
"""#94 피클팀 오피스 접힘 — 팀원 5명 표시 검증.

  python3 scripts/test-team-collapsed-members.py [team.html] [--shots DIR]

성훈님 2026-12-01 #94 “피클팀 오피스 접기 누르면 팀원들은 나타나게 해줘”

검증 항목
 1. 접힌 오피스(#office.closed)에 팀원 5명 칩이 그대로 보인다
    — 순서(대장·1·2·3·4호기), 아바타, 이름(잘리지 않음), 방 아이콘(👑/💻/☕/🛏️), 상태 점
 2. 칩의 방 아이콘·상태 점이 실제 배정 방과 같다(펼친 로비 행과 대조)
 3. 칩을 누르면 로비 행과 같은 갈 곳 선택 팝오버(자동 + 4방 + 상세)가 그 칩 옆에 열린다
    — 방을 고르면 그 방으로 고정되고 칩 아이콘이 바로 바뀐다(칩은 접힘을 풀지 않는다)
 4. ‘상세 · 일감 · 한도’ → 피클 상세 시트 + 피클 앱 바로가기(#68·#81 경로)
 5. 펴기 — 칩 줄은 숨고(중복 없음) 기존 아이소메트릭 무대·로비 5행이 그대로 보인다
    다시 접으면 칩 줄이 돌아온다. 칩이 아닌 바를 눌러도 펴진다.
 6. 키보드 — 칩에 포커스하고 Enter 로 팝오버가 열린다
 7. #89 회귀 — 기본(접힘) 화면의 #timeline 이 390×844 563px↑ · 1280×900 600px↑ · 360×740 493px↑
 8. #85 잠금 — 잠긴 동안 레이아웃 키 읽기/쓰기 0회, 잠금 화면이 그대로
 9. 가로 넘침 0 · 콘솔 오류 0

사용법: python3 scripts/test-team-collapsed-members.py [team.html] [--shots DIR]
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
ROOMS_KEY = 'pickle_team_rooms'

WHO = ['sonseonghun1', 'belbes8', 'eomma70', 'sond3', 'bestny']
NAME_OF = {'sonseonghun1': '대장', 'belbes8': '1호기', 'eomma70': '2호기', 'sond3': '3호기', 'bestny': '4호기'}
ROOM_ICON = {'ceo': '👑', 'work': '💻', 'lounge': '☕', 'dorm': '🛏️'}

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
    return {h:Math.round(r.height*10)/10, w:Math.round(r.width*10)/10,
            visible: !!(r.width && r.height && getComputedStyle(e).display!=='none')}; }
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
  var office = document.getElementById('office');
  var chips = [...document.querySelectorAll('.chip-m')].map(function(c){
    var r = c.getBoundingClientRect();
    var nm = c.querySelector('.cm-nm');
    var av = c.querySelector('.cm-av svg');
    var rm = c.querySelector('.cm-rm');
    var d  = c.querySelector('.cm-d');
    var cs = getComputedStyle(c);
    return {
      who: c.getAttribute('data-who'),
      w: Math.round(r.width*10)/10, h: Math.round(r.height*10)/10,
      top: Math.round(r.top), left: Math.round(r.left),
      name: nm ? nm.textContent : '',
      nameClip: nm ? (nm.scrollWidth > nm.clientWidth + 0.5) : null,
      hasAvatar: !!av,
      avatarShown: av ? (av.getBoundingClientRect().width > 0) : false,
      icon: rm ? rm.textContent.replace(/\\s+/g,'') : '',
      dot: d ? (d.className.replace('cm-d','').trim()) : '',
      dotColor: d ? getComputedStyle(d).backgroundColor : '',
      disp: cs.display,
      aria: c.getAttribute('aria-expanded'),
      ariaLabel: c.getAttribute('aria-label') || '',
      hitH: Math.round(r.height + (parseFloat(getComputedStyle(c,'::after').top)||0) * -2)
    };
  });
  return {
    vh: window.innerHeight, vw: window.innerWidth,
    tlH: Math.round(th*10)/10,
    tlPct: Math.round(th / window.innerHeight * 1000)/10,
    officeClosed: !!(office && office.classList.contains('closed')),
    officeH: office ? Math.round(office.getBoundingClientRect().height*10)/10 : null,
    chipsBox: box('#officeChips'),
    chips: chips,
    lobRows: document.querySelectorAll('.lb-row').length,
    labRooms: [...document.querySelectorAll('.lb-row .lb-rm')].map(function(e){ return e.textContent.replace(/\\s+/g,''); }),
    labWho: [...document.querySelectorAll('.lb-row')].map(function(e){ return e.getAttribute('data-who'); }),
    stage: box('#officeStage'),
    togTxt: (document.getElementById('officeToggle')||{}).textContent.trim(),
    roomPop: !!document.querySelector('#roomPop') && !document.querySelector('#roomPop').hidden,
    roomChoices: [...document.querySelectorAll('#roomPop .rop')].map(function(b){ return b.textContent.replace(/\\s+/g,''); }),
    over: over, docW: document.documentElement.scrollWidth
  };
}"""


def state(pg):
    return pg.evaluate(MEASURE)


def fresh(pg):
    """잠금만 풀고 새 기기 상태(localStorage 비어 있음)로 다시 연다."""
    pg.evaluate("(h)=>{ localStorage.clear(); localStorage.setItem('sond_office_auth_v1', h); }", HASH)
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1200)


with sync_playwright() as p:
    br = p.chromium.launch()

    # ── 1) 기본(접힘) — 390×844 · 1280×900 · 360×740 ──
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

        check('[%s] #timeline %spx = %s%% (필요 %spx)' % (label.upper(), s['tlH'], s['tlPct'], need),
              s['tlH'] >= need and s['tlPct'] >= 66.7, '실측 %spx' % s['tlH'])
        check('[%s] 접힘 상태 · 칩 줄 보임' % label,
              s['officeClosed'] and s['chipsBox']['visible'] and s['togTxt'] == '펴기',
              'office %spx · 칩줄 %s' % (s['officeH'], s['chipsBox']['visible']))
        check('[%s] 팀원 5명 칩 — 대장·1·2·3·4호기 순서' % label,
              [c['who'] for c in s['chips']] == WHO,
              [c['who'] for c in s['chips']])
        check('[%s] 칩마다 이름·방 아이콘·상태 점' % label,
              all(c['name'] == NAME_OF[c['who']] and c['icon'] in ROOM_ICON.values() and c['dot'] for c in s['chips']),
              [(c['name'], c['icon'], c['dot']) for c in s['chips']])
        check('[%s] 이름이 잘리지 않는다' % label,
              all(c['nameClip'] is False for c in s['chips']),
              [(c['name'], c['w']) for c in s['chips'] if c['nameClip']])
        check('[%s] 칩 안에 아바타(피클 캐릭터)가 있다' % label,
              all(c['hasAvatar'] for c in s['chips']),
              [c['avatarShown'] for c in s['chips']])
        check('[%s] 칩 높이 24px 이상 · 누를 수 있는 영역 40px 이상' % label,
              all(c['h'] >= 24 and c['hitH'] >= 40 for c in s['chips']),
              [(c['h'], c['hitH']) for c in s['chips']])
        check('[%s] 칩에 설명(aria-label)이 있다' % label,
              all(NAME_OF[c['who']] in c['ariaLabel'] for c in s['chips']),
              s['chips'][0]['ariaLabel'][:60])
        check('[%s] 가로 넘침 0' % label, s['over'] == 0 and s['docW'] == s['vw'],
              'over %d · docW %d / vw %d' % (s['over'], s['docW'], s['vw']))
        check('[%s] 콘솔 오류 0' % label, len(errs) == 0, errs[:3])
        if SHOTS:
            pg.screenshot(path=str(SHOTS / ('94-%s-collapsed.png' % label)))
            pg.screenshot(path=str(SHOTS / ('94-%s-collapsed-top.png' % label)),
                          clip={'x': 0, 'y': 0, 'width': w, 'height': min(h, 260)})

        # 칩의 방 아이콘이 실제 로비 행과 같은지 (펼쳤다가 다시 접는다)
        chipIcons = {c['who']: c['icon'] for c in s['chips']}
        pg.click('#officeToggle')
        pg.wait_for_timeout(500)
        o = state(pg)
        labIcons = {}
        for who, txt in zip(o['labWho'], o['labRooms']):
            for ic in ROOM_ICON.values():
                if ic in txt:
                    labIcons[who] = ic
        check('[%s] 칩의 방 아이콘 = 로비 행의 방 아이콘' % label,
              labIcons == chipIcons and len(labIcons) == 5,
              '칩 %s / 로비 %s' % (chipIcons, labIcons))
        pg.click('#officeToggle')
        pg.wait_for_timeout(400)
        ctx.close()

    # ── 2) 칩 → 갈 곳 선택 팝오버 · 방 고정 · 상세(#68·#81) ──
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE, wait_until='load')
    fresh(pg)

    pg.click('.chip-m[data-who="eomma70"]')
    pg.wait_for_timeout(450)
    s = state(pg)
    chip = [c for c in s['chips'] if c['who'] == 'eomma70'][0]
    pop = pg.evaluate("""()=>{ const p=document.getElementById('roomPop'); const r=p.getBoundingClientRect();
        return {hidden:p.hidden, left:Math.round(r.left), top:Math.round(r.top),
                w:Math.round(r.width), h:Math.round(r.height)} }""")
    check('칩을 누르면 갈 곳 선택 팝오버가 열린다 (자동+4방+상세)',
          s['roomPop'] and len(s['roomChoices']) == 6 and any('상세' in c for c in s['roomChoices']),
          s['roomChoices'])
    check('팝오버는 누른 그 칩 바로 밑(또는 위)에 붙는다 (칩을 가리지 않는다)',
          pop['top'] >= chip['top'] + chip['h'] - 2 and pop['top'] <= chip['top'] + chip['h'] + 12 and
          pop['left'] >= 6 and pop['left'] + pop['w'] <= 384 and abs(pop['left'] - chip['left']) <= 12,
          '칩 y=%s h=%s x=%s / 팝오버 y=%s x=%s w=%s' % (chip['top'], chip['h'], chip['left'], pop['top'], pop['left'], pop['w']))
    check('팝오버가 열리면 그 칩 aria-expanded=true',
          [c['aria'] for c in s['chips'] if c['who'] == 'eomma70'] == ['true'])
    check('칩을 눌러도 오피스는 접힌 채로 있다(칩이 사라지지 않음)', s['officeClosed'] and s['chipsBox']['visible'])
    if SHOTS:
        pg.screenshot(path=str(SHOTS / ('94-390x844-chip-popover.png')))

    pg.click('#roomPop [data-room="work"]')
    pg.wait_for_timeout(500)
    s = state(pg)
    pin = pg.evaluate("()=>localStorage.getItem('pickle_team_rooms')")
    chip2 = [c for c in s['chips'] if c['who'] == 'eomma70'][0]
    check('칩에서 고른 방이 그 피클에게 고정된다(pickle_team_rooms)',
          (ROOMS_KEY and '"work"' in (pin or '')) and '"eomma70"' in (pin or ''), pin)
    check('방을 고르면 칩의 방 아이콘이 바로 바뀐다', chip2['icon'] == '💻' and chip2['dot'] == 'd-work',
          (chip2['icon'], chip2['dot']))
    check('방을 고른 뒤에도 오피스는 접힌 채', s['officeClosed'] and s['chipsBox']['visible'])

    pg.click('#roomPop [data-room="auto"]') if pg.evaluate("()=>!document.getElementById('roomPop').hidden") else None
    if pg.evaluate("()=>document.getElementById('roomPop').hidden"):
        pg.click('.chip-m[data-who="eomma70"]')
        pg.wait_for_timeout(350)
        pg.click('#roomPop [data-room="auto"]')
    pg.wait_for_timeout(450)
    pin2 = pg.evaluate("()=>localStorage.getItem('pickle_team_rooms')")
    check('‘자동’을 고르면 고정이 풀린다', 'eomma70' not in (pin2 or '') or (pin2 or '{}') == '{}', pin2)

    pg.click('.chip-m[data-who="eomma70"]')
    pg.wait_for_timeout(350)
    pg.click('#roomPop [data-act="detail"]')
    pg.wait_for_timeout(600)
    det = pg.evaluate("""()=>({sheet: !document.getElementById('sheet').hidden,
        title: document.getElementById('sheetTitle').textContent,
        appLink: (document.querySelector('#sheetBody a[href^="pickle://"]')||{}).getAttribute
                  ? document.querySelector('#sheetBody a[href^="pickle://"]').getAttribute('href') : null,
        quota: document.getElementById('sheetBody').textContent.indexOf('한도') >= 0})""")
    check('칩 → ‘상세 · 일감 · 한도’ → 피클 상세 시트가 열린다',
          det['sheet'] and '2호기' in det['title'], det['title'])
    check('상세 시트에 피클 앱 바로가기(#68) · 한도(#81 경로)가 그대로 있다',
          bool(det['appLink']) and det['appLink'].startswith('pickle://') and det['quota'], det['appLink'])
    pg.keyboard.press('Escape')
    pg.wait_for_timeout(300)

    # ── 3) 펴기/접기 — 칩 줄 숨김·복귀, 바 클릭, 키보드 ──
    pg.click('#officeToggle')
    pg.wait_for_timeout(600)
    o = state(pg)
    check('펴기 — 칩 줄이 숨는다(중복 없음)', (not o['officeClosed']) and (not o['chipsBox']['visible']),
          o['chipsBox'])
    check('펴기 — 아이소메트릭 무대·로비 5행 그대로', o['stage']['visible'] and o['stage']['h'] >= 120 and o['lobRows'] == 5,
          '무대 %s · 로비 %d' % (o['stage']['h'], o['lobRows']))
    if SHOTS:
        pg.screenshot(path=str(SHOTS / ('94-390x844-office-open.png')))
    pg.click('#officeToggle')
    pg.wait_for_timeout(500)
    c = state(pg)
    check('다시 접기 — 칩 줄이 돌아온다', c['officeClosed'] and c['chipsBox']['visible'] and len(c['chips']) == 5)

    # 칩이 아닌 바(제목)를 눌러도 펴진다
    pg.click('#office .off-t')
    pg.wait_for_timeout(500)
    b = state(pg)
    check('칩이 아닌 바를 눌러도 펴진다(칩은 각자 팝오버)', (not b['officeClosed']) and (not b['chipsBox']['visible']))
    pg.click('#officeToggle')
    pg.wait_for_timeout(450)

    # 키보드 — 칩에 포커스하고 Enter
    pg.focus('.chip-m[data-who="sond3"]')
    pg.keyboard.press('Enter')
    pg.wait_for_timeout(450)
    kb = state(pg)
    check('키보드 — 칩에 포커스하고 Enter 로 팝오버가 열린다',
          kb['roomPop'] and [x['aria'] for x in kb['chips'] if x['who'] == 'sond3'] == ['true'], kb['roomChoices'])
    pg.keyboard.press('Escape')
    pg.wait_for_timeout(300)
    check('칩 화면 콘솔 오류 0', len(errs) == 0, errs[:3])
    ctx.close()

    # ── 4) #85 잠금 — 잠긴 동안 레이아웃 키 읽기/쓰기 0 · 칩 미노출 ──
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.add_init_script("""
      window.__off = { reads: 0, writes: 0 };
      const KEYS = ['%s','%s','%s','%s','%s','%s'];
      const g = Storage.prototype.getItem, s = Storage.prototype.setItem, r = Storage.prototype.removeItem;
      Storage.prototype.getItem = function(k){ if (KEYS.indexOf(k) >= 0) window.__off.reads++; return g.call(this, k); };
      Storage.prototype.setItem = function(k, v){ if (KEYS.indexOf(k) >= 0) window.__off.writes++; return s.call(this, k, v); };
      Storage.prototype.removeItem = function(k){ if (KEYS.indexOf(k) >= 0) window.__off.writes++; return r.call(this, k); };
    """ % (OFF_KEY, MC_KEY, MIG_KEY, RATIO_KEY, PREF_KEY, ROOMS_KEY))
    pg.goto(BASE, wait_until='load')
    pg.wait_for_timeout(900)
    locked = pg.evaluate("""()=>({ off: window.__off,
        gate: !!document.querySelector('#sondGate') && getComputedStyle(document.getElementById('sondGate')).display !== 'none',
        appHidden: document.documentElement.className.indexOf('sond-locked') >= 0,
        chipsShown: (function(){ var c=document.getElementById('officeChips');
            if (!c) return false; var r=c.getBoundingClientRect(); return !!(r.width && r.height); })() })""")
    check('#85 잠긴 동안 레이아웃 키 읽기 0회', locked['off']['reads'] == 0, locked['off'])
    check('#85 잠긴 동안 레이아웃 키 쓰기 0회', locked['off']['writes'] == 0, locked['off'])
    check('#85 잠금 화면이 그대로 · 본문(칩 포함) 미노출', locked['gate'] and locked['appHidden'] and not locked['chipsShown'], locked)

    pg.evaluate("(h)=>localStorage.setItem('sond_office_auth_v1', h)", HASH)
    pg.reload(wait_until='load')
    pg.wait_for_timeout(1200)
    un = state(pg)
    check('#85 잠금을 풀면 칩 줄이 그때 그려진다', (not locked['chipsShown']) and un['chipsBox']['visible'] and len(un['chips']) == 5,
          '%d개' % len(un['chips']))
    ctx.close()

    br.close()

httpd.shutdown()
print('\n' + ('ALL PASS (%d)' % passes if not fails else 'FAIL %d · PASS %d' % (len(fails), passes)))
sys.exit(1 if fails else 0)
