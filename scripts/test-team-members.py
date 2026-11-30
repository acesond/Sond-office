#!/usr/bin/env python3
"""team.html 팀원 등록 검증 — 4호기(@bestny) 추가 (#81)

검증 항목
 1. PEOPLE / ORDER — 4호기(name '4호기', handle '@bestny')가 등록되고, 1·2·3호기·대장이 그대로 남아 있다
 2. 담당자 선택 목록(#selTarget) · TARGET_LABEL(말머리 '[4호기]') · DUTY · AUTO_POOL
    - AUTO_POOL 에 4호기 포함, 대장은 제외(자동 배정 마지막 순위 유지)
 3. 말머리 판정(HEAD_MAP · headOf) — [4호기]·[베스트니]·[bestny] → bestny,
    1·2·3호기·손디 말머리는 그대로 (회귀 금지)
 4. 앱 바로가기 — 4호기는 확인된 대화방 room_id 가 없어 **가짜 링크를 넣지 않는다**
    (PICKLE_CHAT 키 없음, room_id 총 3개 그대로, 상세 시트에는 안내 문구만)
 5. 오피스 방 배치 — 방마다 자리(spots) 4개 이상, 자리 좌표가 방 사각형 안
 6. 구조 일관성 — ORDER 키가 PEOPLE·TARGET_LABEL·DUTY·AUTO_POOL 과 어긋나지 않는다
 7. 인라인 <script> 문법 검사 (quickjs 컴파일)

사용법: python3 scripts/test-team-members.py [team.html]
"""
import json
import re
import sys

import quickjs

SRC = open(sys.argv[1] if len(sys.argv) > 1 else 'team.html', encoding='utf-8').read()

fails = []


def check(name, got, want):
    ok = got == want
    print(('PASS ' if ok else 'FAIL ') + name + ' -> ' + json.dumps(got, ensure_ascii=False) +
          ('' if ok else '   (기대: ' + json.dumps(want, ensure_ascii=False) + ')'))
    if not ok:
        fails.append(name)


def check_true(name, got):
    check(name, bool(got), True)


def block_from(marker, start_at=0):
    i = SRC.index(marker, start_at)
    j = SRC.index('{', i)
    depth = 0
    for k in range(j, len(SRC)):
        c = SRC[k]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return SRC[i:k + 1]
    raise SystemExit('블록을 찾지 못함: ' + marker)


def between(a, b):
    return SRC[SRC.index(a):SRC.index(b)]


# ---------- quickjs 컨텍스트: 데이터 블록을 실제 소스 그대로 실행 ----------
parts = [
    block_from('var PEOPLE = {'),
    between('var ORDER = ', '/* 💬 피클 앱 대화방 바로가기'),
    block_from('var PICKLE_CHAT = {'),
    block_from('var PICKLE_APP = {'),
    block_from('function appURL('),
    block_from('function appLabel('),
    block_from('function appOpenHTML('),
    between('var TARGET_LABEL = {', '/* 📌 피클별 전담 업무'),
    block_from('var DUTY = {'),
    block_from('var AUTO_POOL'),
    "var LEADER      = 'sonseonghun1';",
    block_from('var OFFICE_ROOMS = {'),
    between('var HEAD_MAP', 'function headKey'),
    block_from('function headKey('),
    block_from('function headOf('),
    block_from('function esc('),
]
ctx = quickjs.Context()
try:
    ctx.eval('\n'.join(parts))
except Exception as e:  # noqa: BLE001
    print('FAIL 소스 블록 실행 실패: %s' % e)
    sys.exit(1)

people = json.loads(ctx.eval('JSON.stringify(PEOPLE)'))
order = json.loads(ctx.eval('JSON.stringify(ORDER)'))
targets = json.loads(ctx.eval('JSON.stringify(TARGET_LABEL)'))
duty = json.loads(ctx.eval('JSON.stringify(DUTY)'))
pool = json.loads(ctx.eval('JSON.stringify(AUTO_POOL)'))
pickle_chat = json.loads(ctx.eval('JSON.stringify(PICKLE_CHAT)'))
rooms = json.loads(ctx.eval('JSON.stringify(OFFICE_ROOMS)'))

print('\n== 1. PEOPLE · ORDER ==')
check('PEOPLE 에 4호기(bestny) 등록', 'bestny' in people, True)
check('   └ 이름 4호기', people.get('bestny', {}).get('name'), '4호기')
check('   └ 핸들 @bestny', people.get('bestny', {}).get('handle'), '@bestny')
check('   └ 아바타 숫자 4', people.get('bestny', {}).get('initial'), '4')
check('   └ 색·역할·상태 필드 채움',
      [bool(people.get('bestny', {}).get(k)) for k in ('color', 'light', 'role', 'status')],
      [True, True, True, True])
check('ORDER 에 4호기 포함', 'bestny' in order, True)
check('ORDER 순서 = 대장 · 1 · 2 · 3 · 4호기', order,
      ['sonseonghun1', 'belbes8', 'eomma70', 'sond3', 'bestny'])
check('기존 팀원 유지', sorted([k for k in order if k != 'bestny']),
      ['belbes8', 'eomma70', 'sond3', 'sonseonghun1'])
check('PEOPLE 키 = ORDER 키 (누락 없음)', sorted(people.keys()), sorted(order))
for k, nm in (('sonseonghun1', '대장'), ('belbes8', '1호기'), ('eomma70', '2호기'), ('sond3', '3호기')):
    check('   └ %s 이름 %s 유지' % (k, nm), people.get(k, {}).get('name'), nm)

print('\n== 2. 담당자 목록 · 말머리 · 전담 · 자동 배정 ==')
sel = between('<select id="selTarget"', '</select>')
check('대상 피클 선택 목록에 4호기 option',
      re.search(r'<option value="bestny">4호기</option>', sel) is not None, True)
check('   └ 기존 option 4개 유지', re.findall(r'<option value="(\w+)">', sel),
      ['all', 'auto', 'sonseonghun1', 'belbes8', 'eomma70', 'sond3', 'bestny'])
check('TARGET_LABEL 에 말머리 [4호기]', targets.get('bestny'), '[4호기]')
check('DUTY 에 4호기 항목', 'bestny' in duty, True)
check('   └ 전담 업무를 지어내지 않음(배정 대기 문구)',
      '대기' in (duty.get('bestny', {}).get('duty', '') + duty.get('bestny', {}).get('now', '')), True)
check('AUTO_POOL = 실무 팀원 4명', pool, ['belbes8', 'eomma70', 'sond3', 'bestny'])
check('   └ 대장은 AUTO_POOL 에 없음(마지막 순위 유지)', 'sonseonghun1' in pool, False)

print('\n== 3. 말머리 판정 (회귀 포함) ==')
heads = [('손디', 'sonseonghun1'), ('대장', 'sonseonghun1'),
         ('1호기', 'belbes8'), ('벨벳', 'belbes8'),
         ('2호기', 'eomma70'), ('엄마', 'eomma70'),
         ('3호기', 'sond3'), ('3번', 'sond3'),
         ('4호기', 'bestny'), ('베스트니', 'bestny'), ('bestny', 'bestny')]
for word, key in heads:
    ctx.set('__T', '[%s] 일감 제목' % word)
    check('headOf [%s] → %s' % (word, key), ctx.eval('headOf(__T, 1)'), key)
    ctx.set('__W', word)
    check('headKey %s → %s' % (word, key), ctx.eval('headKey(__W)'), key)
ctx.set('__T', '[성훈님 답장] 다음에 봐주세요')
check('사용자 답장 말머리는 담당 판정과 무관', ctx.eval('headOf(__T, 1)'), None)
ctx.set('__T', '말머리 없는 제목입니다')
check('말머리 없으면 null', ctx.eval('headOf(__T, 1)'), None)

print('\n== 4. 앱 바로가기 (가짜 room_id 금지) ==')
check('PICKLE_CHAT 에 4호기 없음', 'bestny' in pickle_chat, False)
check('   └ 확인된 대화방 링크 3개 그대로', sorted(pickle_chat.keys()), ['belbes8', 'eomma70', 'sond3'])
check('   └ 문서 전체 room_id 개수 3개', len(re.findall(r'room_id=', SRC)), 3)
check('   └ bestny 에 room_id 링크를 넣지 않음',
      re.search(r"bestny\s*:\s*'pickle://chat\?room_id", SRC) is None, True)
ctx.set('__K', 'bestny')
note = ctx.eval('appOpenHTML(__K)')
check('4호기 앱 열기 버튼 없음(href 없음)', 'href' in note, False)
check('   └ 대신 안내 문구', '직접 열어' in note, True)
ctx.set('__K', 'eomma70')
check('2호기 앱 버튼은 그대로', '/chat?room_id=01a220e3' in ctx.eval('appOpenHTML(__K)'), True)

print('\n== 5. 오피스 방 배치 (자리 겹침 방지) ==')
check('방 4개 유지', sorted(rooms.keys()), ['ceo', 'dorm', 'lounge', 'work'])
for r, R in rooms.items():
    spots = R.get('spots') or []
    check('%s 자리 4개 이상' % r, len(spots) >= 4, True)
    x, y, w, h = R['rect']
    inside = all(x <= sx <= x + w and y <= sy <= y + h for sx, sy in spots)
    check('   └ %s 자리 좌표가 방 안' % r, inside, True)

print('\n== 6. 구조 일관성 ==')
check('ORDER 전부 TARGET_LABEL 있음', [k for k in order if k not in targets], [])
check('ORDER 전부 DUTY 있음', [k for k in order if k not in duty], [])
check('AUTO_POOL 전부 ORDER 안', [k for k in pool if k not in order], [])
check('AUTO_POOL 전부 PEOPLE 안', [k for k in pool if k not in people], [])
check('ORDER[0] = 대장', order[0], 'sonseonghun1')

print('\n== 7. 인라인 스크립트 문법 ==')
scripts = re.findall(r'<script>(.*?)</script>', SRC, re.S)
# #85 비밀번호 잠금(head 확인·검증 1블록)이 더해져 3블록 — 앱 2 + 잠금 1
check('스크립트 블록 3개(#85 잠금 포함)', len(scripts), 3)
for i, body in enumerate(scripts, 1):
    body2 = body.replace('})();', '})', 1) if body.rstrip().endswith('})();') else body
    try:
        quickjs.Context().eval('function __syntax' + str(i) + '(){' + body2 + '}')
        print('PASS script %d 문법 OK' % i)
    except Exception as e:  # noqa: BLE001
        print('FAIL script %d 문법: %s' % (i, e))
        fails.append('script %d 문법' % i)

print()
if fails:
    print('실패 %d건: %s' % (len(fails), ', '.join(fails)))
    sys.exit(1)
print('전부 통과')
