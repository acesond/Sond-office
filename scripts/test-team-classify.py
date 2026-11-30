#!/usr/bin/env python3
"""team.html 4종 분류(승인·루틴·검사·다운로드) 판정 검증 — 실제 소스 블록을 quickjs 로 그대로 실행한다.

검증 항목 (#64 피클팀 4종 분류 보기)
 1. isApproveText(): 승인받아야 할거
    - 첫 줄(말머리)의 '대표님 확인/결정', '승인 대기/요청', '판단 필요' → 승인
    - '[대표님 확인]' 대괄호 표기(앞 3줄) → 승인
    - 이미 끝난 '대표님 승인 완료'만 있는 보고 → 승인 아님
    - 본문에 우연히 '확인'이 나오는 루틴 보고 → 승인 아님
 2. isRoutineCls(): 루틴한거 — 루틴 이슈의 보고·완료 댓글, 주기가 분명한 보고
 3. isCheckItem(): 검사한거 — ✅ 완료 댓글 · 검수/완료 보고 · status:done·closed 이슈
    (대표님 답장 말풍선 key c… 는 제외)
 4. isDownloadItem()/pathsIn(): 다운로드할거 — outputs/… 경로, 파일 경로, 첨부
5. clsData(): 분류별 목록 구성과 캐시(itemsRev)

사용법: python3 scripts/test-team-classify.py [team.html]
"""
import json
import sys

import quickjs

SRC = open(sys.argv[1] if len(sys.argv) > 1 else 'team.html', encoding='utf-8').read()

start = SRC.index('  var REPO   = ')
end = SRC.index("  /* =========================================================\n     이벤트")
BLOCK = SRC[start:end]

STUB = r'''
var __ls = {};
var localStorage = { getItem: function(k){ return __ls[k] === undefined ? null : __ls[k]; },
  setItem: function(k,v){ __ls[k] = String(v); }, removeItem: function(k){ delete __ls[k]; } };
function fakeEl(){ return { addEventListener: function(){}, removeEventListener: function(){},
  classList: { add:function(){}, remove:function(){}, toggle:function(){}, contains:function(){ return false; } },
  style: {}, dataset: {}, hidden: false, textContent: '', innerHTML: '', value: '', checked: false,
  setAttribute: function(){}, getAttribute: function(){ return null; }, removeAttribute: function(){},
  querySelector: function(){ return null; }, querySelectorAll: function(){ return []; },
  appendChild: function(){}, removeChild: function(){}, focus: function(){}, blur: function(){}, click: function(){},
  scrollIntoView: function(){}, closest: function(){ return null; }, offsetWidth: 0, clientWidth: 0,
  getBoundingClientRect: function(){ return {left:0,top:0,width:0,height:0}; } }; }
var document = { getElementById: function(){ return fakeEl(); }, querySelector: function(){ return null; },
  querySelectorAll: function(){ return []; }, createElement: function(){ return fakeEl(); },
  addEventListener: function(){}, body: fakeEl() };
var window = { addEventListener: function(){}, matchMedia: function(){ return {matches:false}; } };
var navigator = { clipboard: null };
'''

ctx = quickjs.Context()
ctx.eval(STUB)
try:
    ctx.eval(BLOCK)
except Exception as e:          # noqa: BLE001
    print('EVAL ERROR:', e)
    raise SystemExit(1)

NOW = '2026-11-30T04:00:00Z'

ISSUES = [
    # 루틴 이슈 — 라벨 routine
    {'number': 31, 'title': '[1호기] 손디코인 6종목 체크 (매시간)', 'body': '매시간 자동 체크',
     'state': 'open', 'labels': [{'name': 'status:doing'}, {'name': 'routine'}, {'name': 'owner:belbes8'}],
     'created_at': '2026-11-29T00:00:00Z', 'updated_at': NOW},
    # 단발 지시 — 완료된 이슈
    {'number': 56, 'title': '[3호기] 가격축 드래그 줌 구현', 'body': '결과물: outputs/general/2026-11-30-코인웹앱-가격축-드래그-줌.md',
     'state': 'closed', 'labels': [{'name': 'status:done'}, {'name': 'owner:sond3'}],
     'created_at': '2026-11-30T00:00:00Z', 'updated_at': NOW, 'closed_at': NOW},
    # 승인 대기 — status:doing
    {'number': 62, 'title': '[2호기] 작업실 입실 규칙 수정', 'body': '규칙은 대표님 확인 대기입니다.',
     'state': 'open', 'labels': [{'name': 'status:doing'}, {'name': 'owner:eomma70'}],
     'created_at': '2026-11-30T01:00:00Z', 'updated_at': NOW},
]


def cm(i, body, at):
    return {'id': 'c%s%d' % (i, len(body)), 'body': body, 'created_at': at,
            'issue_url': 'https://api.github.com/repos/acesond/pickle-team-workspace/issues/%d' % i}


COMMENTS = [
    cm(31, '✋ [1호기] 2026-11-30 12:18 KST 손디코인 6종목 체크\n· BTC −0.23% · ETH −0.05%', '2026-11-30T03:18:00Z'),
    cm(31, '✋ [1호기] 2026-11-30 13:18 KST 손디코인 6종목 체크\n· BTC +0.12%', '2026-11-30T04:18:00Z'),
    cm(56, '✅ [3호기] 완료 — 가격축 드래그 줌\n결과물: outputs/general/2026-11-30-코인웹앱-가격축-드래그-줌.md', '2026-11-30T02:00:00Z'),
    cm(56, '[3호기] 착수합니다. 캔버스 축부터 손봅니다.', '2026-11-30T01:30:00Z'),
    cm(62, '[2호기] #62 수정·배포 완료 (규칙은 대표님 확인 대기)', '2026-11-30T03:00:00Z'),
    cm(62, '[2호기] 대표님 승인 완료 — 착수합니다.', '2026-11-30T02:30:00Z'),
    cm(62, '[2호기] 확인 부탁드립니다 — 어느 쪽 규칙으로 갈까요\n[대표님 확인]', '2026-11-30T02:40:00Z'),
    cm(31, '[1호기] 이번 주 점검 결과 이상 없습니다. 확인했습니다.', '2026-11-30T03:40:00Z'),
]

ctx.set('ISSUES', json.dumps(ISSUES))
ctx.set('COMMENTS', json.dumps(COMMENTS))

fails = []


def check(name, got, want):
    ok = got == want
    print(('PASS ' if ok else 'FAIL ') + name + ' -> ' + json.dumps(got, ensure_ascii=False) +
          ('' if ok else '   (기대: ' + json.dumps(want, ensure_ascii=False) + ')'))
    if not ok:
        fails.append(name)


# ── 단위 판정 ───────────────────────────────────────────────
check('승인 · 대표님 확인 부탁', ctx.eval("isApproveText('[2호기] 대표님 확인 부탁드립니다')"), True)
check('승인 · 승인 대기', ctx.eval("isApproveText('[2호기] 보고 완료 — 승인 대기 상태로 둡니다')"), True)
check('승인 · 판단 필요', ctx.eval("isApproveText('[대장] 두 안 중 판단 필요합니다')"), True)
check('승인 · 대괄호 표기', ctx.eval("isApproveText('[2호기] 결과 정리\\n[대표님 확인]\\n본문')"), True)
check('승인 아님 · 이미 승인 완료', ctx.eval("isApproveText('[2호기] 대표님 승인 완료 — 착수합니다')"), False)
check('승인 아님 · 본문의 확인 완료', ctx.eval("isApproveText('[1호기] 점검 결과\\n본문에서 확인했습니다')"), False)
check('승인 아님 · 루틴 보고', ctx.eval("isApproveText('[1호기] 손디코인 6종목 체크 — 특이사항 없음')"), False)

check('루틴 · 아침 브리핑', ctx.eval("isRoutineCls({text:'☀️ 2026-11-30 아침 브리핑 요약\\n· 날씨'}, null)"), True)
check('루틴 · 예약주문 알림', ctx.eval("isRoutineCls({text:'예약주문 관점 감시 알림\\n· BTC 롱'}, null)"), True)
check('루틴 · 주간보고', ctx.eval("isRoutineCls({text:'[2호기] 코인 주간보고 — 11/24~11/30'}, null)"), True)
check('루틴 아님 · 단발 지시 착수', ctx.eval("isRoutineCls({text:'#64 착수합니다 (4종 분류 분리 구현)'}, null)"), False)

check('검사 · ✅ 완료 댓글', ctx.eval("isCheckItem({kind:'msg', text:'완료 — 배포했습니다', mark:{k:'done'}}, null)"), True)
check('검사 · 검수 통과', ctx.eval("isCheckItem({kind:'msg', text:'검수 통과 — 마감합니다'}, null)"), True)
check('검사 · 닫힌 이슈 말풍선', ctx.eval(
    "isCheckItem({kind:'me', key:'i56', text:'가격축 드래그 줌'}, "
    "{number:56,state:'closed',labels:[{name:'status:done'}]})"), True)
check('검사 아님 · 대표님 답장 말풍선', ctx.eval(
    "isCheckItem({kind:'me', key:'cabc', text:'승인'}, "
    "{number:56,state:'closed',labels:[{name:'status:done'}]})"), False)

check('다운로드 · outputs 경로', ctx.eval("isDownloadItem({text:'결과물: outputs/general/x.md'})"), True)
check('다운로드 · 파일 경로', ctx.eval("isDownloadItem({text:'캡처는 attachments/2026-11-30/56-01.png 에 있습니다'})"), True)
check('다운로드 · 첨부 있음', ctx.eval("isDownloadItem({text:'보고', atts:[{kind:'img',name:'a.png',url:'u'}]})"), True)
check('다운로드 아님 · 일반 보고', ctx.eval("isDownloadItem({text:'특이사항 없습니다'})"), False)

check('경로 추출 · URL 은 걷어냄', json.loads(ctx.eval(
    "JSON.stringify(pathsIn('참고 https://github.com/acesond/x/blob/main/outputs/general/a.md 및 `outputs/general/b.pdf`'))")),
    ['outputs/general/a.md', 'outputs/general/b.pdf'])

# ── 실제 목록 구성 ──────────────────────────────────────────
out = ctx.eval(r'''
(function(){
  var IS = JSON.parse(ISSUES), CM = JSON.parse(COMMENTS);
  state.token = 'x';
  state.clearedAt = 0;
  state.live = { issues: IS, comments: CM,
    files: [{path:'outputs/general/2026-11-30-코인웹앱-가격축-드래그-줌.md'}],
    at: '2026-11-30T04:00:00Z' };
  buildItems();
  var d = clsData();
  var first = state.itemsRev;
  var d2 = clsData();
  return JSON.stringify({
    items: state.items.length,
    approve: d.approve.map(function(it){ return String(it.text).slice(0, 22); }),
    routineList: d.routine.map(function(it){ return String(it.text).slice(0, 22); }),
    checkList: d.check.map(function(it){ return String(it.text).slice(0, 22); }),
    routine: d.routine.length,
    disq: d.routine.some(function(it){ return /착수합니다/.test(String(it.text)); }),
    check: d.check.length,
    files: d.files.map(function(f){ return f.path + '|' + (f.inRepo ? 'repo' : '-'); }),
    cached: (state.itemsRev === first) && (d === d2)
  });
})()
''')
r = json.loads(out)
print('# 승인:', json.dumps(r['approve'], ensure_ascii=False))
print('# 루틴:', json.dumps(r['routineList'], ensure_ascii=False))
print('# 검사:', json.dumps(r['checkList'], ensure_ascii=False))
check('목록 · 승인 3건(완료 보고·확인 부탁·승인 대기 이슈)', len(r['approve']), 3)
check('목록 · 루틴 4건(체크 2건·점검 보고·루틴 이슈)', r['routine'], 4)
check('목록 · 루틴에 단발 착수 댓글 없음', r['disq'], False)
check('목록 · 검사 2건(✅ 완료 댓글·status:done 이슈)', r['check'], 2)
check('목록 · 다운로드 1건(저장소에 있음)', r['files'], ['outputs/general/2026-11-30-코인웹앱-가격축-드래그-줌.md|repo'])
check('목록 · 재계산 없이 캐시', r['cached'], True)

print('\n' + ('ALL PASS' if not fails else ('FAILED: ' + ', '.join(fails))))
sys.exit(1 if fails else 0)
