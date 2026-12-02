# 한성쇼케이스 정보 유튜브 자동화 웹앱 (`hansung_yt`)

로컬 웹앱 주소: `http://127.0.0.1:47870/hansung`

## 핵심 아키텍처
1. **기획 · 조사 (`webapp/hy/drive.py`, `researcher.py`, `router.py`)**
   - 구글 드라이브 2개 폴더 3분 주기 자동 수집 (`source/drive_1qP9F/`, `source/drive_10uD6/`)
   - `router.classify_episode()` 의도/장비군 분류 + `research/facts_bank.json` 검증 팩트 팩 로드
   - `skills/claude_marketing/` 73종 마케팅 스킬(`SKILL.md`)을 `hy/skills.py`의 `build_skill_prompt_block()`으로 실제 프롬프트에 주입
2. **대본 · 제목 · 썸네일 (`webapp/hy/generator.py`, `rules.py`, `tools/thumb_jisik.py`)**
   - 주력 원고 모델: `gemini-4-carbon`, 심판/구조화: `gemini-4-neon`, 폴백: `claude-opus-5-5`
   - 5대 품질 규칙 + 하드 게이트 v2 (호칭 '대표님', 100% 중립 정보성, 자사명/전화번호/판매문구 금지, 불필요한 제목 꼬리표 금지)
3. **8단계 영상 제작 (`webapp/hy/stages.py` + `collage_scene.py` · 종이 콜라주 스톱모션 + 실물 영상 스티커)**
   - 레퍼런스: `https://www.threads.com/@thedalbee/post/DbfwnUGiBxx`
   - 장면 = 자막 3~4줄 = 배경색 1개(크림↔올리브 교차) = 컷아웃 1~3개 누적. 자막 한 줄마다 새 요소 1개, 장면 경계는 붓 와이프, 섹션 끝은 대형 핵심어 정리 장면, 실물 영상은 사진 스티커 창으로 섹션마다 1회 이상
   - ElevenLabs `scribe_v2` 전사 → ffmpeg 컷편집 → HeyGen 로직남 TTS + 대본 정합 단문 SRT(1줄 18자 호흡) → HDR/SDR 자동 색보정 → Pexels/Unsplash 이미지 보충 → PIL 프레임(12fps 상태, 초당 6회 boil) → Mixkit BGM + 와이프 효과음 → ffmpeg 최종 1080p 합성(검정 박스 흰 글씨 자막 `BorderStyle=3`)
   - 옛 다크 스튜디오 엔진은 `visual_engine: "dalbee"` 로 남아 있다
4. **유튜브 업로드 (`webapp/hy/youtube.py`)**
   - Claude Code 플러그인 `posty@posty-agent` (Posty MCP) 우선 연동 + Google OAuth 2.0 직접 연동 폴백
   - `skills.py`의 `youtube-publishing-and-metadata` (INDEX) SEO 설명란·타임스탬프 챕터·태그·첫 댓글 자동 적용

## 운영 수칙
- `episodes/ep01/script.md`의 확정 본문은 임의로 덮어쓰지 않는다.
- 자격 증명은 `.env` 환경변수(또는 Windows `~/.claude/tools/cred.ps1`)로만 조회하며 코드/로그/커밋에 절대 노출하지 않는다.
- 유튜브 자동 업로드는 기본값 `unlisted`(일부공개) 검수 후 공개를 권장한다.

## Git 즉시 커밋 · 멀티세션 충돌 방지 수칙 (필수)
- **수정 즉시 커밋**: 코드·문서·설정을 수정하고 검증이 끝나면 **반드시 바로 `git commit`** 한다.
- **타 세션 파일 혼입 금지 (`git add .` / `-A` 금지)**: 본인이 수정한 파일 경로만 `git add <파일...>` 하고 커밋 전 `git diff --cached --stat` 로 확인한다.
- **사전 점검 & 충돌 방지**: 수정 전 `git status -s` · `git log -n 5 --oneline` 으로 다른 세션 작업 여부를 확인하고, 타 세션이 편집 중인 파일은 덮어쓰거나 되돌리지 않는다(`git checkout --` / `git reset --hard` / `git push --force` 금지). 큰 병렬 작업은 별도 브랜치 또는 `git worktree` 로 격리한다.
- **원격 동기화**: `git push` 전 `git fetch origin` 으로 원격 선행 커밋 여부를 확인하고, 분기된 경우 강제 푸시하지 않는다.
- **테스트 격리**: 테스트 시 현재 작업 중인 `ep01` 등 실제 에피소드는 건드리지 않고 임시 에피소드로 검증 후 삭제한다.
