#!/usr/bin/env python3
"""#77 다운로드 뒤 스크롤 위치 유지 — team.html 의 실제 소스 블록을 quickjs 로 그대로 실행한다.

검증 항목 (성훈님 2026-12-01 #77 “피클팀 파일다운로드 받으면 위로 올라가지말고 그자리에 머물러줘”)
 1. setScrollTop(): .tl 의 scroll-behavior:smooth 를 잠시 끄고 그 자리에 즉시 복원한다
    - 복원 중에는 scrollBehavior='auto' (부드럽게 흘러 올라가지 않는다)
    - 끝나면 원래 값(smooth)으로 되돌린다 / 음수·NaN 은 0 / 대상이 없으면 조용히 반환
 2. render() 분류 보기(다운로드 탭) 재렌더 — 맨 위(0)로 리셋하지 않고 읽던 자리 유지
    - 60초 자동 갱신·탭 복귀(focus/visibilitychange)가 부르는 render() 와 같은 경로
    - 탭을 새로 열 때는 setCls() 가 맨 위로 올린다(그 동작은 유지)
    - 날짜별 대화 보기의 keepTop 복원도 애니메이션 없이(setScrollTop) 되돌린다
 3. saveFile(): 저장 경로 3단 — ① 토큰 있으면 저장소 API(비공개 저장소 raw 404 회피)
    ② 없으면 raw 주소 fetch ③ 둘 다 막히면 GitHub 원문을 새 탭으로
    - 보이지 않는 임시 a (position:fixed · left:-9999px · top:0) → 포커스·스크롤을 건드리지 않는다
    - 저장 전후 timeline scrollTop 유지, 폴백에서도 제자리
 4. 클릭 위임: 다운로드 링크(a.dl-a[download])를 preventDefault 하고 data-path 와 함께 saveFile 로
 5. JS 가 꺼진 환경 대비 download 속성은 마크업에 그대로 남아 있다

사용법: python3 scripts/test-team-download-scroll.py [team.html]
"""
import json
import sys

import quickjs

SRC = open(sys.argv[1] if len(sys.argv) > 1 else 'team.html', encoding='utf-8').read()

fails = []


def check(name, got, want):
    ok = got == want
    print(('PASS ' if ok else 'FAIL ') + name + ' -> ' + repr(got) +
          ('' if ok else '   (기대: ' + repr(want) + ')'))
    if not ok:
        fails.append(name)


def fn_block(name, start_at=0):
    """`function name(...)` 부터 짝이 맞는 닫는 중괄호까지 잘라낸다."""
    head = 'function ' + name + '('
    i = SRC.index(head, start_at)
    j = SRC.index('{', i)
    depth = 0
    for k in range(j, len(SRC)):
        if SRC[k] == '{':
            depth += 1
        elif SRC[k] == '}':
            depth -= 1
            if depth == 0:
                return SRC[i:k + 1]
    raise ValueError(name)


def src_between(a, b):
    i = SRC.index(a)
    j = SRC.index(b, i)
    return SRC[i:j]


STUB = r'''
var LOG = [];
var TL = { scrollTop: 0, style:{ scrollBehavior:'smooth', removeProperty:function(){ delete this.scrollBehavior; } } };
var WIN = { scrollY: 0, scrollX: 0, opened: [], scrolled: [] };
function $(id){ return id === 'timeline' ? TL : null; }
function toast(msg){ LOG.push('toast:' + msg); }
function makeAnchor(){
  var a = {
    style:{ cssText:'' }, href:'', download:'', rel:'', parentNode:null, clicked:0,
    click:function(){ a.clicked++; LOG.push('anchor.click'); }
  };
  return a;
}
var ANCHORS = [];
var document = {
  createElement:function(tag){ var a = makeAnchor(); ANCHORS.push(a); return a; },
  body:{ appendChild:function(a){ a.parentNode = document.body; LOG.push('append'); },
         removeChild:function(a){ a.parentNode = null; LOG.push('remove'); } }
};
var URLS = { made:[], revoked:[] };
var URL = { createObjectURL:function(b){ var u = 'blob:test-' + (URLS.made.length + 1); URLS.made.push(u); return u; },
            revokeObjectURL:function(u){ URLS.revoked.push(u); } };
var window = {
  get scrollY(){ return WIN.scrollY; },
  get pageYOffset(){ return WIN.scrollY; },
  get scrollX(){ return WIN.scrollX; },
  get pageXOffset(){ return WIN.scrollX; },
  scrollTo:function(o){ WIN.scrolled.push(o); },
  open:function(u, t, f){ WIN.opened.push([u, t, f]); }
};
var location = { href: '' };
var REPO_URL = 'https://github.com/acesond/pickle-team-workspace';
var state = { token: '' };
var GH = { calls: [], mode: 'ok' };
function ghBlob(p){
  GH.calls.push(p);
  if (GH.mode === 'fail') return Promise.reject(new Error('HTTP 404'));
  return Promise.resolve({ size: 12, path: p });
}
var FETCHMODE = 'ok';
function fetch(url){
  LOG.push('fetch:' + url);
  if (FETCHMODE === 'fail') return Promise.reject(new Error('cors'));
  return Promise.resolve({ ok:true, status:200, blob:function(){ return { size: 12 }; } });
}
var setTimeout = function(f, ms){ LOG.push('timeout:' + ms); return 1; };
'''


def ctx_with(body):
    ctx = quickjs.Context()
    ctx.eval(STUB)
    ctx.eval(body)
    return ctx


def drain(ctx, times=16):
    for _ in range(times):
        try:
            if not ctx.execute_pending_job():
                break
        except Exception:
            break


def run_case(setup, call):
    ctx = ctx_with(SET_SCROLL + SAVE_FILE + setup + '\n' + call)
    drain(ctx)
    return json.loads(ctx.eval(r'''JSON.stringify({
      tl: TL.scrollTop, opened: WIN.opened, scrolled: WIN.scrolled, log: LOG,
      gh: GH.calls, anchors: ANCHORS.length,
      download: ANCHORS.length ? ANCHORS[0].download : '',
      href: ANCHORS.length ? ANCHORS[0].href : '',
      style: ANCHORS.length ? ANCHORS[0].style.cssText : '',
      clicked: ANCHORS.length ? ANCHORS[0].clicked : -1,
      ret: typeof __ret, toasts: LOG.filter(function(x){ return x.indexOf('toast:') === 0; })
    })'''))


SET_SCROLL = fn_block('setScrollTop')
SAVE_FILE = fn_block('saveFile')
RENDER = fn_block('render')
SETCLS = fn_block('setCls')

print('== 1. setScrollTop — 애니메이션 없이 그 자리로')
ctx = ctx_with(SET_SCROLL + r'''
var seq = [];
var el = { style:{ scrollBehavior:'smooth', removeProperty:function(k){ delete this.scrollBehavior; } } };
Object.defineProperty(el, 'scrollTop', {
  get:function(){ return this._t || 0; },
  set:function(v){ seq.push([v, this.style.scrollBehavior]); this._t = v; }
});
setScrollTop(el, 700);
var __r = { seq: seq, after: el.style.scrollBehavior, top: el.scrollTop };
var el2 = { style:{ removeProperty:function(k){ delete this.scrollBehavior; } }, scrollTop: 55 };
setScrollTop(el2, -9);
var __neg = el2.scrollTop;
var el3 = { style:{ removeProperty:function(){} }, scrollTop: 42 };
setScrollTop(el3, NaN);
var __nan = el3.scrollTop;
var __noel = setScrollTop(null, 10);
var __r2 = {};
Object.assign(__r2, __r, { neg: __neg, nan: __nan, noel: String(__noel) });
''')
r = json.loads(ctx.eval('JSON.stringify(__r2)'))
check('복원 중 scrollBehavior=auto (부드럽게 흘러가지 않음)', r['seq'][0], [700, 'auto'])
check('복원 뒤 원래 scrollBehavior 복구 (smooth)', r['after'], 'smooth')
check('복원된 스크롤 위치', r['top'], 700)
check('음수는 0으로', r['neg'], 0)
check('NaN 은 0으로', r['nan'], 0)
check('대상이 없으면 조용히 반환', r['noel'], 'undefined')

print('== 2. 분류 보기(다운로드 탭) 재렌더 — 읽던 자리 유지')
cls_block = src_between("    if (state.cls){", "    // 📅 날짜별 보기")
check('분류 보기에서 맨 위(0)로 리셋하지 않는다', 'tl.scrollTop = 0' in cls_block, False)
check('분류 보기가 직전 위치(keepTopRaw)로 복원한다', 'setScrollTop(tl, keepTopRaw)' in cls_block, True)
check('keepTopRaw 를 render 시작에 잡아 둔다', 'var keepTopRaw = tl.scrollTop;' in RENDER, True)
check('날짜별 대화 keepTop 복원도 setScrollTop', RENDER.count('setScrollTop(tl, keepTop)'), 2)
check('setCls 는 탭을 새로 열 때 맨 위로', 'tl.scrollTop = 0' in SETCLS, True)

print('== 3. saveFile — 저장 3단과 스크롤 제자리')
# 3a. 토큰 없음 + raw 주소 → fetch 로 받아 blob 저장
r = run_case("TL.scrollTop = 700; WIN.scrollY = 240; state.token = '';",
             "var __ret = saveFile('https://raw.githubusercontent.com/acesond/pickle-team-workspace/main/outputs/general/%ED%95%9C%EA%B8%80-%EB%B3%B4%EA%B3%A0.md');")
check('3a 반환값 true', r['ret'], 'boolean')
check('3a raw fetch 사용', [x for x in r['log'] if x.startswith('fetch:')][:1],
      ['fetch:https://raw.githubusercontent.com/acesond/pickle-team-workspace/main/outputs/general/%ED%95%9C%EA%B8%80-%EB%B3%B4%EA%B3%A0.md'])
check('3a 저장소 API 는 부르지 않는다', r['gh'], [])
check('3a blob 저장 href', r['href'], 'blob:test-1')
check('3a 파일 이름은 URL 마지막 조각(한글 디코드)', r['download'], '한글-보고.md')
check('3a 임시 a 는 position:fixed', 'position:fixed' in r['style'], True)
check('3a 임시 a 는 화면 밖(left:-9999px; top:0)', 'left:-9999px;top:0' in r['style'], True)
check('3a 임시 a 는 투명·클릭 차단', 'opacity:0' in r['style'] and 'pointer-events:none' in r['style'], True)
check('3a 임시 a 로 저장 실행', r['clicked'], 1)
check('3a timeline scrollTop 유지', r['tl'], 700)
check('3a window 스크롤은 이미 제자리라 건드리지 않음', r['scrolled'], [])
check('3a 저장 안내 토스트', r['toasts'][:1], ['toast:📥 한글-보고.md 저장을 시작했습니다'])
check('3a 새 탭을 열지 않는다', r['opened'], [])
check('3a blob URL 정리 예약', 'timeout:8000' in r['log'], True)

# 3b. 토큰 있음 + 경로 → 저장소 API(비공개 저장소 raw 404 회피)
r = run_case("TL.scrollTop = 640; state.token = 'tok';",
             "var __ret = saveFile('https://raw.githubusercontent.com/acesond/pickle-team-workspace/main/outputs/general/a.md', 'outputs/general/2026-12-01-피클팀-다운로드-스크롤-유지.md');")
check('3b 저장소 API 로 받는다', r['gh'], ['outputs/general/2026-12-01-피클팀-다운로드-스크롤-유지.md'])
check('3b raw fetch 는 부르지 않는다', [x for x in r['log'] if x.startswith('fetch:')], [])
check('3b 파일 이름은 경로 마지막 조각', r['download'], '2026-12-01-피클팀-다운로드-스크롤-유지.md')
check('3b 저장 실행', r['clicked'], 1)
check('3b scrollTop 유지', r['tl'], 640)

# 3c. 경로는 있지만 토큰이 없으면 raw 주소로 시도
r = run_case("TL.scrollTop = 300; state.token = '';",
             "var __ret = saveFile('https://raw.githubusercontent.com/a/b/main/c.md', 'outputs/general/c.md');")
check('3c 토큰 없으면 raw fetch', [x for x in r['log'] if x.startswith('fetch:')][:1], ['fetch:https://raw.githubusercontent.com/a/b/main/c.md'])
check('3c 저장소 API 는 부르지 않는다', r['gh'], [])

# 3d. 저장이 막히면 GitHub 원문(파일 페이지)을 새 탭으로 — 화면은 제자리
r = run_case("TL.scrollTop = 512; state.token = 'tok'; GH.mode = 'fail';",
             "var __ret = saveFile('https://raw.githubusercontent.com/a/b/main/x.md', 'outputs/general/한글 보고.md');")
check('3d 폴백: 파일 페이지를 새 탭으로',
      r['opened'], [['https://github.com/acesond/pickle-team-workspace/blob/main/outputs/general/%ED%95%9C%EA%B8%80%20%EB%B3%B4%EA%B3%A0.md', '_blank', 'noopener']])
check('3d 폴백에서도 scrollTop 유지', r['tl'], 512)
check('3d 폴백 안내 토스트', r['toasts'][:1], ['toast:새 탭에서 열었습니다 · 거기서 저장해 주세요'])
check('3d 폴백에서는 blob 저장을 하지 않는다', r['anchors'], 0)

# 3e. 경로 없는 첨부(토큰 없음, raw 실패)도 제자리
r = run_case("TL.scrollTop = 411; state.token = ''; FETCHMODE = 'fail';",
             "var __ret = saveFile('https://raw.githubusercontent.com/a/b/main/attachments/x.png');")
check('3e 첨부 폴백: 원래 raw 주소를 새 탭으로', r['opened'],
      [['https://raw.githubusercontent.com/a/b/main/attachments/x.png', '_blank', 'noopener']])
check('3e 폴백에서도 scrollTop 유지', r['tl'], 411)

# 3f. 주소도 경로도 없으면 아무 것도 하지 않는다
r = run_case("TL.scrollTop = 100;", "var __ret = saveFile('', '');")
check('3f 빈 요청은 false', r['ret'], 'boolean')
check('3f 아무 요청도 보내지 않는다', [x for x in r['log'] if x.startswith('fetch:') or x.startswith('toast:')], [])
check('3f 스크롤 그대로', r['tl'], 100)

print('== 4. 클릭 위임 — 다운로드 링크를 가로채 saveFile 로')
handler = src_between("$('timeline').addEventListener('click'", "// 🗂 분류 목록")
check("a.dl-a[download] 를 찾는다", "closest('a.dl-a[download]')" in handler, True)
check('기본 이동을 막는다(preventDefault)', "e.preventDefault();\n      e.stopPropagation();\n      saveFile(" in handler, True)
check('파일 경로(data-path)도 함께 넘긴다', "saveFile(dl.getAttribute('href'), dl.getAttribute('data-path') || '')" in handler, True)
dl_row = fn_block('dlRowHTML')
check('원본 저장 링크에 data-path 를 붙인다', (chr(39) + ' data-path="' + chr(39) + ' + esc(f.path) + ' + chr(39) + '"' + chr(39)) in dl_row, True)

print('== 5. 마크업 — JS 꺼짐 대비 download 속성 유지')
check('원본 저장 링크는 download 속성을 유지', 'rel="noopener" download' in SRC, True)
check('열기 링크(새 탭)는 저장 대상이 아니다', '>열기 ↗</a>' in SRC, True)

print()
if fails:
    print('실패 %d건: %s' % (len(fails), ', '.join(fails)))
    sys.exit(1)
print('전부 통과')
