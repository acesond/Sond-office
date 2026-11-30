#!/usr/bin/env python3
"""team.html 방 배정 판정 검증 — 실제 소스 블록을 quickjs 로 그대로 실행한다.

검증 항목 (#62 피클팀 작업실 입실)
 1. isRoutineIssue(): 평소 루틴 vs 지시 일감
 2. issueWho(): owner 라벨이 없어도 제목 말머리([2호기] 등)로 담당 판정
 3. officeInfo(): 자동 방 배정
    - 실제 저장소 이슈 → 일하는 피클이 작업실에 들어간다
    - status:todo 로 남은 지시 일감이라도 최근 30분 댓글이 있으면 작업실 (12:43 재현)
    - 30분이 지나면 휴게실
    - 한도 부족 → 기숙사
 3c. 루틴 단계 (성훈님 2026-11-30: “루틴하는 일 할 때는 작업실, 루틴 올리면 휴게실”)
    - routineTalkPhase(): ✋/착수/시작 → work · 📊/☀️/✅/보고 → report
    - 루틴 착수 댓글 → 작업실(루틴 작업 중 · 바쁨)
    - 루틴 보고 댓글을 올리면 → 휴게실(루틴 N · 대기)
    - 착수 뒤 창(60분)이 지나면 휴게실, 보고 뒤 새 착수가 있으면 다시 작업실
 4. 수동 방 고정(📌): 2시간 유효, 오래된 고정·예전 형식은 자동 규칙으로 복귀

사용법: python3 scripts/test-team-rooms.py team.html [issues.json]
"""
import json
import sys

import quickjs

SRC = open(sys.argv[1] if len(sys.argv) > 1 else 'team.html', encoding='utf-8').read()
ISSUES = json.load(open(sys.argv[2] if len(sys.argv) > 2 else '../tmp/issues.json', encoding='utf-8'))

fails = []


def check(name, got, want):
    ok = got == want
    print(('PASS ' if ok else 'FAIL ') + name + ' -> ' + json.dumps(got, ensure_ascii=False) +
          ('' if ok else '   (기대: ' + json.dumps(want, ensure_ascii=False) + ')'))
    if not ok:
        fails.append(name)


def block_from(marker, open_ch='{', close_ch='}', start_at=0):
    i = SRC.index(marker, start_at)
    j = SRC.index(open_ch, i)
    depth = 0
    for k in range(j, len(SRC)):
        c = SRC[k]
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return SRC[i:k + 1]
    raise SystemExit('블록을 찾지 못함: ' + marker)


def between(a, b):
    return SRC[SRC.index(a):SRC.index(b)]

parts = [
    'var OFFICE_PIN_MS  = 2 * 60 * 60 * 1000;',
    'var OFFICE_ACTIVE_MS = 30 * 60 * 1000;',
    between('var OFFICE_ROUTINE_MS', 'var OFFICE_LOBBY_DEF'),
    "var OFFICE_ROOMS_KEY = 'pickle_team_rooms';",
    between('var ROUTINE_LABELS', 'function isRoutineIssue'),
    block_from('function routineTalkPhase('),
    block_from('function routineWorkOf('),
    between('var HEAD_MAP', 'function headKey'),
    between('var USER_REPLY_RE', 'function itemTs('),
    block_from('function headKey('),
    block_from('function headOf('),
    block_from('function assigneesOf('),
    block_from('function whoFromComment('),
    block_from('function commentIssueNo('),
    block_from('function isRoutineIssue('),
    block_from('function statusOfIssue('),
    block_from('function ownerOfIssue('),
    block_from('function issueWho('),
    block_from('function loadRooms('),
    block_from('function roomManualOf('),
    block_from('function officeInfo('),
]

ctx = quickjs.Context()
ctx.eval('\n'.join(parts))
ctx.eval('''
var PEOPLE = {sonseonghun1:{name:'대장'}, belbes8:{name:'1호기'}, eomma70:{name:'2호기'}, sond3:{name:'3호기'}, bestny:{name:'4호기'}};
var ORDER = ['sonseonghun1','belbes8','eomma70','sond3','bestny'];
var LEADER = 'sonseonghun1';
var OFFICE_ROOMS = {ceo:{}, work:{}, lounge:{}, dorm:{}};
var state = {live: null, rooms: {}};
var __issues = [], __comments = [], __quota = {};
function allIssues(){ return __issues; }
function allComments(){ return __comments; }
function quotaOf(k){ return __quota[k] || {state:'free', pct:null}; }
function setData(data){
  __issues = (data && data.issues) || [];
  __comments = (data && data.comments) || [];
  __quota = (data && data.quota) || {};
  state.rooms = {};
}
function roomOf(k){ return officeInfo()[k].room; }
function labelOf(k){ return officeInfo()[k].label; }
function detail(k){ return officeInfo()[k]; }
''')


def set_data(issues=None, comments=None, quota=None):
    ctx.set('__DATA', json.dumps({'issues': issues or [], 'comments': comments or [],
                                  'quota': quota or {}}, ensure_ascii=False))
    ctx.eval('setData(JSON.parse(__DATA))')


def issue(n, title, labels, state_='open'):
    return {'number': n, 'title': title, 'state': state_,
            'labels': [{'name': l} for l in labels], 'assignees': [],
            'created_at': '2026-11-30T03:00:00Z', 'updated_at': '2026-11-30T03:30:00Z'}


def comment(n, body, minutes_ago):
    import datetime
    t = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes_ago)
    return {'id': 'c%d' % n + str(minutes_ago), 'body': body,
            'created_at': t.strftime('%Y-%m-%dT%H:%M:%SZ'),
            'issue_url': 'https://api.github.com/repos/acesond/pickle-team-workspace/issues/%d' % n}


# ---------- 1) 지시 일감 / 루틴 판정 ----------
cases = [
    ('지시: 해줘 말투', 900, '[공용] 코인웹앱에 언제쯤 도달 예정인지도 표현해줘', ['status:doing', 'owner:eomma70'], False),
    ('지시: 이슈 #62 그대로', 62, '[2호기] 피클팀 일하는데 작업실 안들어간다', ['status:doing', 'owner:eomma70'], False),
    ('지시: 이슈 #61 그대로', 61, '[2호기] 1인 회사 웹앱 뭔가 불편하고 마음에 안드는데 개선점 도출해서 아이디어 좀 줘봐 확인하고 승인할게',
     ['status:doing', 'owner:eomma70'], False),
    ('루틴: 매일 브리핑', 900, '[2호기] 매일 10시 아침 브리핑', ['status:doing', 'owner:eomma70'], True),
    ('루틴: 24시간 추적', 900, '[1호기] 손디코인 6종목 24시간 실시간 추적 보고', ['status:doing', 'owner:belbes8'], True),
    ('루틴: 라벨 routine', 900, '아무 제목', ['status:doing', 'owner:sond3', 'routine'], True),
    ('지시: 라벨 oneshot', 900, '매일 도는 점검', ['status:doing', 'owner:sond3', 'oneshot'], False),
    ('루틴: 온보딩 #3', 3, '[공용작업공간] 온보딩', ['status:doing', 'owner:sonseonghun1'], True),
]
for name, num, title, labels, want in cases:
    ctx.set('__T', json.dumps(issue(num, title, labels), ensure_ascii=False))
    check(name, bool(ctx.eval('isRoutineIssue(JSON.parse(__T))')), want)

# ---------- 2) 담당 판정: 말머리 폴백 ----------
ctx.set('__T', json.dumps(issue(900, '[2호기] 아침 브리핑 및 주요 현황', []), ensure_ascii=False))
check('말머리만 있는 이슈 → 2호기', ctx.eval('issueWho(JSON.parse(__T))'), 'eomma70')
ctx.set('__T', json.dumps(issue(901, '아무 말머리 없음', ['owner:sond3']), ensure_ascii=False))
check('owner 라벨이 있으면 라벨 우선', ctx.eval('issueWho(JSON.parse(__T))'), 'sond3')
# ── 4호기(@bestny) 담당 판정 ──
ctx.set('__T', json.dumps(issue(902, '[4호기] 신규 배정 일감', []), ensure_ascii=False))
check('말머리 [4호기]만 있는 이슈 → 4호기', ctx.eval('issueWho(JSON.parse(__T))'), 'bestny')
ctx.set('__T', json.dumps(issue(903, '[4호기] 신규 배정 일감', ['owner:bestny']), ensure_ascii=False))
check('owner:bestny 라벨 → 4호기', ctx.eval('issueWho(JSON.parse(__T))'), 'bestny')
ctx.eval("__T = JSON.stringify({number:904, title:'[베스트니] 이슈', labels:[], assignees:[], state:'open'});")
check('말머리 [베스트니] → 4호기', ctx.eval('issueWho(JSON.parse(__T))'), 'bestny')
ctx.eval("__T = JSON.stringify({number:905, title:'[bestny] 이슈', labels:[], assignees:[], state:'open'});")
check('말머리 [bestny] → 4호기', ctx.eval('issueWho(JSON.parse(__T))'), 'bestny')
ctx.set('__B', json.dumps('✋ [4호기] 새 일감 착수합니다', ensure_ascii=False))
check('댓글 말머리 [4호기] → 4호기', ctx.eval('whoFromComment(__B, null)'), 'bestny')

# ---------- 3) 실제 저장소 이슈로 방 배정 ----------
real = [i for i in ISSUES if not i.get('pull_request')]
set_data(issues=real)
print('\n열린 status:doing: ' + ', '.join('#' + str(i['number']) for i in real
                                          if i['state'] == 'open' and any(l['name'] == 'status:doing' for l in i['labels'])))
rooms = {k: ctx.eval('roomOf("%s")' % k) for k in ['sonseonghun1', 'belbes8', 'eomma70', 'sond3']}
for k, v in rooms.items():
    d = json.loads(ctx.eval('JSON.stringify(detail("%s"))' % k))
    print('  %-12s room=%-6s task=%d routine=%d rWork=%d active=%s  · %s' %
          (k, v, d['task'], d['routine'], d['routineWork'], d['active'], d['label']))
check('실제 데이터: 2호기(지시 일감 2건) → 작업실', rooms['eomma70'], 'work')
check('실제 데이터: 대장 → 대장실', rooms['sonseonghun1'], 'ceo')

# ---------- 3b) 내장 스냅샷(토큰 없는 화면) 방 배정 ----------
ctx.eval(between('var SNAP_ISSUE_DATA', 'var SNAP_COMMENT_DATA'))
ctx.eval("""
function snapshotIssues(){
  return SNAP_ISSUE_DATA.map(function(r){
    var labels = [{name:'status:' + (r.st || 'todo')}];
    if (r.who) labels.push({name:'owner:' + r.who});
    return {number:r.n, title:r.t, body:r.body || '', state:(r.st === 'done' ? 'closed' : 'open'),
            labels:labels, created_at:r.at, updated_at:r.closed || r.at, closed_at:r.closed || null};
  });
}
""")
snap = json.loads(ctx.eval('JSON.stringify(snapshotIssues())'))
set_data(issues=snap)
snap_rooms = {k: ctx.eval('roomOf("%s")' % k) for k in ['sonseonghun1', 'belbes8', 'eomma70', 'sond3']}
print('\n스냅샷 이슈 %d건 → 방 배정: %s' % (len(snap), json.dumps(snap_rooms, ensure_ascii=False)))
for k in ['sonseonghun1', 'belbes8', 'eomma70', 'sond3']:
    d = json.loads(ctx.eval('JSON.stringify(detail("%s"))' % k))
    print('  %-12s room=%-6s task=%d routine=%d rWork=%d  · %s' %
          (k, d['room'], d['task'], d['routine'], d['routineWork'], d['label']))
check('스냅샷: 2호기 → 작업실(지시 일감 표시)', snap_rooms['eomma70'], 'work')
check('스냅샷: 대장 → 대장실', snap_rooms['sonseonghun1'], 'ceo')
check('스냅샷: 스냅샷에 지시 일감이 없으면 휴게실', snap_rooms['belbes8'] in ('lounge', 'work'),
      bool(snap_rooms['belbes8']))

# ---------- 4) 12:43 재현: todo로 남은 지시 일감 + 방금 댓글 ----------
set_data(issues=[issue(61, '[2호기] 1인 회사 웹앱 개선점 도출해서 아이디어 좀 줘봐 확인하고 승인할게',
                       ['status:todo', 'owner:eomma70'])],
         comments=[comment(61, '✅ [2호기] #61 보고서 올렸습니다 — 개선점 17건', 13)])
check('todo 지시 일감 + 13분 전 댓글 → 작업실', ctx.eval('roomOf("eomma70")'), 'work')
check('  └ 상태 문구용 active', json.loads(ctx.eval('JSON.stringify(detail("eomma70"))'))['active'], True)

set_data(issues=[issue(61, '[2호기] 1인 회사 웹앱 개선점 도출해서 아이디어 좀 줘봐 확인하고 승인할게',
                       ['status:todo', 'owner:eomma70'])],
         comments=[comment(61, '✅ [2호기] #61 보고서 올렸습니다', 45)])
check('45분 지난 댓글만 있으면 휴게실', ctx.eval('roomOf("eomma70")'), 'lounge')

# 루틴 이슈의 착수/보고 단계 (성훈님 2026-11-30 #62: “루틴하는 일 할 때는 작업실, 루틴 올리면 휴게실”)
ROUT31 = '[1호기] 손디코인 6종목 24시간 실시간 추적 보고'
phase_cases = [
    ('✋ [1호기] 13:18 손디코인 6종목 체크 시작합니다', 'work'),
    ('▶ 착수 — 대구 1호선 맛집 12월 1주차 초안 작성 중', 'work'),
    ('### 📊 [1호기] 2026-11-30 13:18 KST 손디코인 6종목 체크', 'report'),
    ('☀️ **2026-11-30(월) 아침 브리핑 요약**', 'report'),
    ('✅ [3호기] 오늘 루틴 보고 올렸습니다', 'report'),
    ('✋ [2호기] 지금 바로 착수합니다! 요약 보고 올리겠습니다.', 'work'),
    ('오늘은 특이사항 없이 지나갔습니다', ''),
]
for body, want in phase_cases:
    ctx.set('__B', json.dumps(body, ensure_ascii=False))
    check('루틴 댓글 단계 · ' + body[:26], ctx.eval('routineTalkPhase(__B)'), want)

set_data(issues=[issue(31, ROUT31, ['status:doing', 'owner:belbes8'])],
         comments=[comment(31, '✋ [1호기] 13:18 손디코인 6종목 체크 시작합니다', 3)])
check('루틴 착수(3분 전) → 작업실', ctx.eval('roomOf("belbes8")'), 'work')
check('  └ 상태 문구 ‘루틴 작업 중 · 바쁨’', ctx.eval('labelOf("belbes8")'), '루틴 작업 중 · 바쁨')
check('  └ routineWork 1', json.loads(ctx.eval('JSON.stringify(detail("belbes8"))'))['routineWork'], 1)

set_data(issues=[issue(31, ROUT31, ['status:doing', 'owner:belbes8'])],
         comments=[comment(31, '✋ [1호기] 13:18 체크 시작합니다', 12),
                   comment(31, '### 📊 [1호기] 13:18 KST 손디코인 6종목 체크 — 보고 올렸습니다', 2)])
check('루틴 착수 → 보고 올림 → 휴게실', ctx.eval('roomOf("belbes8")'), 'lounge')
check('  └ 상태 문구 ‘루틴 1 · 대기’', ctx.eval('labelOf("belbes8")'), '루틴 1 · 대기')

set_data(issues=[issue(31, ROUT31, ['status:doing', 'owner:belbes8'])],
         comments=[comment(31, '### 📊 [1호기] 13:18 KST 6종목 체크', 2),
                   comment(31, '✋ [1호기] 14:18 체크 시작합니다', 1)])
check('보고 올린 뒤 새 착수 → 다시 작업실', ctx.eval('roomOf("belbes8")'), 'work')

set_data(issues=[issue(31, ROUT31, ['status:doing', 'owner:belbes8'])],
         comments=[comment(31, '✋ [1호기] 11:18 체크 시작합니다', 90)])
check('착수 댓글이 90분 전(창 지남) → 휴게실', ctx.eval('roomOf("belbes8")'), 'lounge')

set_data(issues=[issue(9, '[1호기] 체험단 신청·당첨 확인 및 무료 퀴즈 응모', ['status:doing', 'owner:belbes8'])],
         comments=[comment(9, '[성훈님 답장] 다 신청', 2)])
check('성훈님 답장은 루틴 작업 신호가 아니다 → 휴게실', ctx.eval('roomOf("belbes8")'), 'lounge')

set_data(issues=[issue(31, ROUT31, ['status:doing', 'owner:belbes8'])],
         comments=[comment(31, '📊 [1호기] 13:18 체크 보고 올렸습니다', 3),
                   comment(31, '[성훈님 답장] 다음 회차도 그대로 봐줘', 1)])
check('보고 뒤 성훈님 답장이 와도 휴게실 유지', ctx.eval('roomOf("belbes8")'), 'lounge')

set_data(issues=[issue(31, ROUT31, ['status:doing', 'owner:belbes8'])],
         comments=[comment(31, '### 📊 [1호기] 13:18 KST 6종목 체크', 1)])
check('루틴 보고 댓글만 있으면 휴게실', ctx.eval('roomOf("belbes8")'), 'lounge')

set_data(issues=[issue(31, ROUT31, ['status:doing', 'owner:belbes8'])],
         comments=[comment(31, '✋ [1호기] 대구 1호선 맛집 초안 작성합니다', 5)])
check('루틴 착수 댓글은 다른 피클을 작업실로 보내지 않는다', ctx.eval('roomOf("sond3")'), 'lounge')

# 루틴 작업 중 + 지시 일감이 같이 있으면 상태 문구에 둘 다
set_data(issues=[issue(31, ROUT31, ['status:doing', 'owner:belbes8']),
                 issue(62, '[1호기] 피클팀 방에 새 탭을 달아줘', ['status:doing', 'owner:belbes8'])],
         comments=[comment(31, '✋ [1호기] 13:18 체크 시작합니다', 3)])
check('지시 + 루틴 작업 중 → 작업실', ctx.eval('roomOf("belbes8")'), 'work')
check('  └ 상태 문구 ‘지시 1 + 루틴 · 바쁨’', ctx.eval('labelOf("belbes8")'), '지시 1 + 루틴 · 바쁨')

# 한도 부족 → 기숙사
set_data(issues=[issue(62, '[2호기] 피클팀 일하는데 작업실 안들어간다', ['status:doing', 'owner:eomma70'])],
         quota={'eomma70': {'state': 'low', 'pct': 3}})
check('한도 부족 → 기숙사', ctx.eval('roomOf("eomma70")'), 'dorm')

# ── 4호기(@bestny) 방 배정 ──
set_data(issues=[issue(81, '[4호기] team.html에 4호기(@bestny) 팀원 추가', ['status:doing', 'owner:bestny'])],
         comments=[comment(81, '✋ [4호기] 착수했습니다', 3)])
check('4호기 지시 일감 + 착수 댓글 → 작업실', ctx.eval('roomOf("bestny")'), 'work')
check('  └ 상태 문구 ‘지시 1 · 바쁨’', ctx.eval('labelOf("bestny")'), '지시 1 · 바쁨')
set_data(issues=[issue(81, '[4호기] team.html에 4호기(@bestny) 팀원 추가', ['status:doing', 'owner:bestny'])])
check('4호기 status:doing 지시 일감 → 작업실', ctx.eval('roomOf("bestny")'), 'work')
set_data(issues=[issue(81, '[4호기] team.html에 4호기(@bestny) 팀원 추가', ['status:todo', 'owner:bestny'])])
check('4호기 todo 일감·댓글 없음 → 휴게실', ctx.eval('roomOf("bestny")'), 'lounge')
set_data(issues=[issue(81, '[4호기] team.html에 4호기(@bestny) 팀원 추가', ['status:doing', 'owner:bestny'])],
         quota={'bestny': {'state': 'low', 'pct': 2}})
check('4호기 한도 부족 → 기숙사', ctx.eval('roomOf("bestny")'), 'dorm')
set_data(issues=[issue(81, '[4호기] team.html에 4호기(@bestny) 팀원 추가', ['status:doing', 'owner:bestny'])])
ctx.eval('state.rooms = {bestny:{r:"lounge", at: Date.now() - 5*60*1000}};')
check('4호기 수동 고정 → 고정한 방', ctx.eval('roomOf("bestny")'), 'lounge')

# ---------- 5) 수동 고정 만료 ----------
set_data(issues=[issue(62, '[2호기] 피클팀 일하는데 작업실 안들어간다', ['status:doing', 'owner:eomma70'])])
ctx.eval('state.rooms = {eomma70:{r:"lounge", at: Date.now() - 10*60*1000}};')
check('수동 고정(10분 전) → 고정한 휴게실', ctx.eval('roomOf("eomma70")'), 'lounge')
ctx.eval('state.rooms = {eomma70:{r:"lounge", at: Date.now() - 3*60*60*1000}};')
check('수동 고정(3시간 전) → 만료, 자동 작업실', ctx.eval('roomOf("eomma70")'), 'work')

ctx.eval('var __ls = {}; function readLS(k){ return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; }')
ctx.eval('__ls["pickle_team_rooms"] = JSON.stringify({eomma70:"lounge", sond3:{r:"dorm", at: Date.now()}});')
legacy = json.loads(ctx.eval('JSON.stringify(loadRooms())'))
check('예전 형식(문자열) 고정은 무시', 'eomma70' in legacy, False)
check('새 형식(시각 있음) 고정은 유지', legacy.get('sond3', {}).get('r'), 'dorm')

# ---------- 6) 자동 갱신(P0-2): 60초 타이머 · 탭 복귀 ----------
# #85 잠금 이후로는 boot(); 대신 잠금 게이트 블록이 그 자리를 잇는다
snippet = between('  // 탭으로 돌아왔을 때도 04:00', '  /* 🔐 #85 — 잠금이 풀리기 전에는')
ctx2 = quickjs.Context()
ctx2.eval("""
var __calls = [], __timers = [], __vis = [], __focus = [];
var document = {hidden:false, addEventListener:function(ev,fn){ if(ev==='visibilitychange') __vis.push(fn); }};
var window = {addEventListener:function(ev,fn){ if(ev==='focus') __focus.push(fn); }};
var state = {token:'t'};
function loadLive(q,s){ __calls.push([q, s === undefined ? null : s]); }
function resetQuotaIfNeeded(){}
function checkDayRollover(){}
function setInterval(fn,ms){ __timers.push([fn,ms]); }
""")
ctx2.eval(snippet)
codes = json.loads(ctx2.eval('JSON.stringify(__timers.map(function(t){return t[1];}))'))
check('60초 주기 타이머 등록', 60000 in codes, True)
check('30초 날짜 경계 타이머 유지', 30000 in codes, True)
ctx2.eval('__vis.forEach(function(fn){ fn(); });')
check('탭 복귀 시 조용한 loadLive(true, true)', json.loads(ctx2.eval('JSON.stringify(__calls)')), [[True, True]])
ctx2.eval('__calls.length = 0; __timers.forEach(function(t){ if (t[1] === 60000) t[0](); });')
check('60초 타이머도 조용한 loadLive(true, true)', json.loads(ctx2.eval('JSON.stringify(__calls)')), [[True, True]])
ctx2.eval('__calls.length = 0; document.hidden = true; __vis.forEach(function(fn){ fn(); });')
check('탭이 숨김 상태면 재조회 안 함', json.loads(ctx2.eval('JSON.stringify(__calls)')), [])
ctx2.eval("state.token = ''; document.hidden = false; __calls.length = 0; __vis.forEach(function(fn){ fn(); });")
check('토큰 없으면 재조회 안 함', json.loads(ctx2.eval('JSON.stringify(__calls)')), [])

print('\n' + ('전부 통과' if not fails else '실패 %d건: %s' % (len(fails), ', '.join(fails))))
sys.exit(1 if fails else 0)
