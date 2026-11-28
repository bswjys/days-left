# 남은날수 · 생활 D-day

세탁물 찾는 날, 베페 택배 예정일, 티켓 만료일처럼 **알림이 따로 오지 않는 생활 속 날짜**를
1, 2, 3… 순번과 큰 D-day로 보여 주는 개인용 PWA입니다.

- 배포 주소: https://bswjys.github.io/days-left/
- 아이폰: 사파리에서 열고 **공유 → 홈 화면에 추가** 하면 앱처럼 쓸 수 있어요.

## 기능

1. **번호 리스트 & 큰 D-day** — 지난 항목(`D+N`) → `오늘!` → `D-1` → `D-2` … 임박순 자동 정렬.
   상단에 진행 중 / 오늘·내일 / 완료됨 건수, 종류 필터와 검색.
2. **원터치 생활 프리셋** — 🧺 세탁물 · 📦 택배 · 🎪 베페/예약 · 🔧 수리/AS · 📄 서류/민원 · 🎟️ 티켓/쿠폰.
3. **'며칠 뒤' 계산기** — `+1일`부터 `+1달`까지 누르면 오늘 기준 날짜와 요일(`12월 2일 (화)`)을 바로 표시.
4. **카드에서 바로** — `✓ 완료`, `+1일 미루기`, `+3일 미루기`. 완료함에서 `되돌리기`·`삭제`.
5. **보관증·영수증 사진** — 크롭(자동 맞춤·비율·회전) 후 900px 이하 JPEG로 압축해 저장, 한 줄 메모.
6. **JSON 백업/복원** — 사진까지 한 파일로 내려받고 되살리기.

## 저장과 개인정보

- 데이터는 이 기기의 `localStorage`에만 저장됩니다. 서버로 보내지 않습니다.
- 폰을 바꾸거나 브라우저 데이터를 지우기 전에 **⬇︎ 백업 → JSON 내보내기**를 해 두세요.

## 개발

```bash
# 아이콘 다시 만들기 (Chromium + Pillow)
LD_LIBRARY_PATH=/workspace/.browserlibs/lib python3 make_icons.py

# 자동 검증 (Playwright, 390×844 한국어) — 스크린샷은 ../downloads/days_left/
LD_LIBRARY_PATH=/workspace/.browserlibs/lib python3 test_app.py
```

- `index.html` · `styles.css` · `app.js` · `crop.js` · `sw.js` · `manifest.webmanifest`
- 캐시 버전: `days-left-v1`
