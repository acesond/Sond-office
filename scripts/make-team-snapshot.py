#!/usr/bin/env python3
"""team.html 내장 스냅샷(이슈·결과물)을 저장소 실제 상태로 다시 채운다.

토큰 없는 화면(대부분의 열람자)은 team.html 에 박힌 스냅샷으로 방을 배정하므로,
이 스냅샷이 오래되면 ‘일하는데 작업실에 없다’가 된다. 이 스크립트로 갱신한다.

사용법:
    python3 scripts/make-team-snapshot.py            # 현재 팀 저장소에서 받아 team.html 갱신
    python3 scripts/make-team-snapshot.py --check    # 바꾸지 않고 차이만 확인

갱신 대상:
    var SNAP_AT = '...';             대화(댓글) 스냅샷 시각
    var SNAP_ISSUES_AT = '...';      이슈 스냅샷 시각
    var SNAP_ISSUE_DATA = [ ... ];   열린 이슈 전체 + 최근 닫힌 이슈
    var SNAP_COMMENT_DATA = [ ... ]; 최근 댓글 (대화 타임라인)
    var SNAP_FILES = [ ... ];        팀 저장소 outputs/ 아래 실제 파일
"""
import datetime
import json
import re
import subprocess
import sys

TEAM_REPO = 'acesond/pickle-team-workspace'
OFFICE_REPO = 'acesond/Sond-office'
HTML = 'team.html'
CLOSED_KEEP = 20
COMMENT_KEEP = 60
BODY_MAX = 1600
COMMENT_MAX = 1200


def gh(path):
    out = subprocess.run(['gh', 'api', path], capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit('gh api 실패: ' + path + '\n' + out.stderr[:400])
    return json.loads(out.stdout)


def all_issues(state, limit_pages=5):
    got = []
    for page in range(1, limit_pages + 1):
        chunk = gh('repos/%s/issues?state=%s&per_page=100&sort=updated&page=%d' % (TEAM_REPO, state, page))
        got += [i for i in chunk if not i.get('pull_request')]
        if len(chunk) < 100:
            break
    return got


def owner_of(issue):
    for lab in issue.get('labels') or []:
        name = lab['name'] if isinstance(lab, dict) else str(lab)
        if name.startswith('owner:'):
            return name[6:]
    return None


def status_of(issue):
    names = [lab['name'] if isinstance(lab, dict) else str(lab) for lab in issue.get('labels') or []]
    if 'status:done' in names:
        return 'done'
    if 'status:doing' in names:
        return 'doing'
    return 'todo'


def body_of(issue):
    body = (issue.get('body') or '').strip()
    if len(body) > BODY_MAX:
        body = body[:BODY_MAX].rstrip() + ' …'
    return body


def js_list(issues):
    rows = []
    for i in issues:
        rows.append(
            "    {n:%d, t:%s, st:'%s', who:%s, at:'%s', closed:%s,\n     body:%s}" % (
                i['number'],
                json.dumps(i['title'], ensure_ascii=False),
                status_of(i),
                ("'" + owner_of(i) + "'") if owner_of(i) else 'null',
                i['created_at'],
                ("'" + i['closed_at'] + "'") if i.get('closed_at') else 'null',
                json.dumps(body_of(i), ensure_ascii=False),
            ))
    return '  var SNAP_ISSUE_DATA = [\n' + ',\n'.join(rows) + '\n  ];'


def comment_rows(comments):
    rows = []
    for c in comments:
        n = re.search(r'/issues/(\d+)(?:/comments)?$', c.get('issue_url') or '')
        if not n:
            continue
        body = (c.get('body') or '').strip()
        if len(body) > COMMENT_MAX:
            body = body[:COMMENT_MAX].rstrip() + ' …'
        rows.append("    {n:%s, at:'%s', b:%s}" % (n.group(1), c['created_at'],
                                                   json.dumps(body, ensure_ascii=False)))
    return '  var SNAP_COMMENT_DATA = [\n' + ',\n'.join(rows) + '\n  ];'


def main():
    check_only = '--check' in sys.argv
    src = open(HTML, encoding='utf-8').read()

    opened = sorted(all_issues('open'), key=lambda i: -i['number'])
    closed = sorted(all_issues('closed'), key=lambda i: i.get('closed_at') or '')[-CLOSED_KEEP:]
    closed = list(reversed(closed))
    issues = opened + closed

    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    stamp = now.strftime('%m-%d %H:%M')

    files = gh('repos/%s/git/trees/main?recursive=1' % TEAM_REPO)['tree']
    out_files = [{'path': f['path']} for f in files
                 if f.get('type') == 'blob' and f['path'].startswith('outputs/')]
    files_js = '  var SNAP_FILES = [' + ', '.join(
        '{path:' + json.dumps(f['path'], ensure_ascii=False) + '}' for f in out_files) + '];'

    comments = gh('repos/%s/issues/comments?per_page=100&sort=created&direction=desc' % TEAM_REPO)
    comments = list(reversed(comments))[-COMMENT_KEEP:]

    new_src = re.sub(r'  var SNAP_ISSUES_AT = \'[^\']*\';',
                     "  var SNAP_ISSUES_AT = '%s';" % stamp, src, count=1)
    new_src = re.sub(r'  var SNAP_AT = \'[^\']*\';',
                     "  var SNAP_AT = '%s';" % stamp, new_src, count=1)
    new_src = re.sub(r'  var SNAP_COMMENT_DATA = \[.*?\n  \];', lambda m: comment_rows(comments),
                     new_src, count=1, flags=re.S)
    # re.sub 의 치환 문자열은 \\n 을 개행으로 풀어 버리므로 함수 치환을 쓴다
    new_src = re.sub(r'  var SNAP_ISSUE_DATA = \[.*?\n  \];', lambda m: js_list(issues), new_src,
                     count=1, flags=re.S)
    new_src = re.sub(r'  var SNAP_FILES = \[.*?\];', lambda m: files_js, new_src, count=1, flags=re.S)

    changed = new_src != src
    print('이슈 %d건(열림 %d · 닫힘 %d) · 댓글 %d건 · 결과물 %d건 · 스냅샷 시각 %s' %
          (len(issues), len(opened), len(closed), len(comments), len(out_files), stamp))
    print('변경 %s' % ('있음' if changed else '없음'))
    if check_only or not changed:
        return
    open(HTML, 'w', encoding='utf-8').write(new_src)
    print(HTML + ' 갱신 완료')


if __name__ == '__main__':
    main()
