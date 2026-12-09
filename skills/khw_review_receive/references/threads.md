# 리뷰 스레드 가져오기 · 답글 달기

토큰은 환경변수로만 쓰고 출력하지 않는다(명령 기록·보고에 값이 남지 않게). 답글 게시는 사용자가 지시했을 때만 한다.

## GitHub (gh)
```powershell
# 줄 단위 리뷰 댓글(스레드) — id · path · line · body · in_reply_to_id
gh api repos/{owner}/{repo}/pulls/{pr}/comments --paginate --jq '.[] | {id, path, line, in_reply_to_id, user: .user.login, body}'
# 리뷰 본문(전체 의견)
gh api repos/{owner}/{repo}/pulls/{pr}/reviews --jq '.[] | {id, user: .user.login, state, body}'
# 일반 대화 댓글
gh pr view {pr} --comments

# 스레드 안 답글 — 본문은 UTF-8 파일로 넘긴다
gh api repos/{owner}/{repo}/pulls/{pr}/comments/{comment_id}/replies -F body=@reply.md
```

## GitLab (glab 또는 REST)
```powershell
# 토론(스레드) 목록 — 각 discussion 의 notes[0] 이 원 지적 · resolved 여부 포함
glab api "projects/:id/merge_requests/{iid}/discussions?per_page=100" --paginate

# 스레드 안 답글
glab api -X POST "projects/:id/merge_requests/{iid}/discussions/{discussion_id}/notes" -F body=@reply.md
```
glab 이 없으면 REST 로 같은 경로를 부른다(`https://{호스트}/api/v4/projects/{프로젝트 id 또는 URL 인코딩 경로}/...` · 헤더 `PRIVATE-TOKEN` 에 환경변수 값). PowerShell 에서 한글 본문을 보낼 때는 문자열을 그대로 `-Body` 에 넣지 말고 `[Text.Encoding]::UTF8.GetBytes(...)` 로 바이트를 보내고 `ContentType 'application/json; charset=utf-8'` 를 준다.

## 게시 후
- 답글을 다시 읽어 한글이 그대로인지 확인한다. 응답 코드가 성공이어도 본문이 깨졌을 수 있다.
- 스레드 해결(resolve) 처리는 사용자가 지시했을 때만 한다. 리뷰어가 닫는 팀도 있다.
