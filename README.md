# babys-data (BABYS 장소·나들이 데이터)

BABYS 앱이 내려받아 쓰는 **서울형 키즈카페 목록**(`docs/places.json`)을 매월 자동으로 갱신해 GitHub Pages로 게시하는 저장소입니다.
이 폴더(`deploy/places-data/`)는 BABYS 저장소 안의 **복사해 갈 원본**이고, 실제로는 별도의 공개 저장소로 만들어 씁니다.

## 구성

```
.github/workflows/update-places.yml   매월 4일(+수동) 수집 → 검증 → 바뀌었을 때만 커밋
tools/fetch_places.py                 장소 수집·검증 스크립트 (BABYS의 tools/fetch_places.py 와 같은 파일)
tools/check_vcninfo.py                예방접종 API 변경 점검 스크립트 (BABYS의 tools/check_vcninfo.py 와 같은 파일)
data/kdca-vcninfo-baseline.json     점검의 기준 스냅샷
.github/workflows/check-vcninfo.yml   매주 점검 + 변경 시 이슈 알림
docs/places.json                      게시되는 데이터 (Pages가 /docs 를 게시한다)
(나들이 수집 파일은 아래 "나들이(장소·행사) 수집" 절을 보세요)
docs/.nojekyll                        Jekyll 처리를 끈다
```

- 인증키(Secrets)는 **필요 없습니다.** 서울 열린데이터광장의 공개 조회 주소를 씁니다.
- 수집이 실패하면(응답 구조 변경, 0건, 이전의 절반 미만) **파일을 덮어쓰지 않고** 작업이 실패합니다. 앱은 기존 데이터를 계속 씁니다.
- 앱도 받은 파일을 다시 검증하고(스키마·좌표·https·중복 등), 지금 것보다 오래됐거나 절반 미만이면 버립니다.

## 처음 한 번 하는 일 (사용자)

1. GitHub에서 **새 공개 저장소**를 만듭니다. 이름 예: `babys-data` (README·.gitignore·라이선스는 추가하지 않은 빈 저장소).
2. 이 폴더의 **내용**을 새 저장소 루트로 복사해 올립니다.
   ```bash
   # BABYS 저장소 루트에서
   cp -r deploy/places-data /tmp/babys-data && cd /tmp/babys-data
   git init -b main && git add -A && git commit -m "데이터 저장소 초기화"
   git remote add origin https://github.com/<내 아이디>/babys-data.git
   git push -u origin main
   ```
   (`.github` 폴더는 숨김이라 `cp -r`/`git add -A`에 포함되는지 확인하세요.)
   (`.gitattributes`가 줄바꿈을 LF로 고정합니다. 윈도우에서 CRLF로 바뀐 워크플로는 Actions에서 오류가 납니다.)
3. 저장소 **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, 폴더 = `/docs` → Save.
4. 저장소 **Settings → Actions → General → Workflow permissions**: *Read and write permissions* 선택 → Save.
5. **Actions 탭 → Update places data → Run workflow**로 한 번 수동 실행해 초록색(성공)인지 확인합니다.
6. 아래 주소가 열리는지(JSON이 보이는지) 브라우저로 확인합니다.
   `https://<내 아이디>.github.io/babys-data/places.json`
7. 위 주소를 Claude에게 알려 주면 앱에 연결하고(`PLACES_DATA_URL`) 실제 갱신까지 확인합니다.

## 나들이(장소·행사) 수집 (`update-outing.yml`)

BABYS 앱의 **나들이 탭**(전국 아이 동반 장소·행사 — 2026-11-12 수도권에서 확대)과 홈의 "오늘 이용할 수 있는 곳"이 쓰는 `docs/outing.json`을 **매일 한국 시간 00:15에 예약**(GitHub 사정으로 몇 시간 늦게 시작할 수 있음)에 갱신합니다. 예전에는 `sub_project` 저장소가 수집했고, 이제 이 저장소가 수집·게시합니다(앱은 공공 API를 직접 부르지 않고 이 파일만 받습니다).

```
.github/workflows/update-outing.yml   매일(+수동) 시험 → 수집 → 바뀌었을 때만 커밋
scripts/outing-lib.mjs                선택 기준·정규화 같은 순수 함수 (키워드로 아이 동반 장소·행사를 고른다)
scripts/fetch-outing.mjs              TourAPI·서울 API 호출, 캐시, 안전장치, 저장
scripts/*.test.mjs                    수집 코드 시험 (가짜 API 서버로 흐름 전체를 시험, 인증키·네트워크 불필요)
data/outing-overrides.json            직접 보정: add(수집에 없는 곳 추가) / patch(id별 덮어쓰기) / exclude(뺄 id)
data/outing-cache.json                TourAPI 상세 조회 결과 (Actions 캐시로만 보관, 커밋하지 않는다)
docs/outing.json                      게시되는 데이터
```

### 필요한 설정 (사용자)

1. 저장소 **Settings → Secrets and variables → Actions → New repository secret**에 두 개를 등록합니다. 값은 로그에 출력되지 않습니다.
   - `SEOUL_API_KEY`: 서울 열린데이터광장 인증키
   - `DATA_GO_KR_API_KEY`: 공공데이터포털 일반 인증키 — 예방접종 점검(`check-vcninfo`)에 이미 등록해 둔 것을 **그대로** 씁니다(새로 만들지 않습니다). 일반 인증키는 계정 하나로 승인된 API 전부에 쓰이므로, **한국관광공사 「국문 관광정보 서비스」 활용신청이 그 키의 계정에서 승인되어 있어야 합니다.**
   (한쪽 키만 있어도 그 소스만 수집하지만, 결과가 지금 게시된 건수의 절반 미만이면 파일을 갱신하지 않고 실패합니다.)
2. 위 `places` 안내의 3·4번(Pages `/docs`, Workflow permissions *Read and write*)이 이미 되어 있으면 추가 설정은 없습니다.
3. **Actions 탭 → Update outing data → Run workflow**로 한 번 수동 실행해 초록색(성공)인지 확인합니다.
4. 아래 주소가 열리는지 브라우저로 확인합니다: `https://<내 아이디>.github.io/babys-data/outing.json`
5. 주소를 Claude에게 알려 주면 앱의 `OUTING_DATA_URL`을 바꿉니다(그 전에 바꾸면 앱이 404를 받아 번들 데이터로만 동작합니다).
6. 앱 연결을 확인한 뒤 **`sub_project`의 예약 수집을 멈춥니다**(`update-data.yml`의 `schedule:` 삭제 또는 저장소 보관). 같은 인증키의 하루 호출 한도(TourAPI 개발계정 1,000회)를 두 저장소가 나눠 쓰지 않게 하려는 것입니다.

### 동작과 안전장치

- 앱이 쓰는 필드(제목·지역·주소·좌표·기간·공식 사이트·전화·요약·출처·**분류**)만 만듭니다. 분류(`category`)는 출처가 주는 값 그대로입니다(한국관광공사 장소는 `contenttypeid`를 관광지·문화시설·레포츠로, 서울 행사는 분류명 `CODENAME`). 제목에서 추정하지 않으며 출처에 없으면 키를 만들지 않습니다. **이미지와, 글에서 추정한 연령·무료·실내는 만들지 않습니다.**
- 수집 결과가 **0건이거나 지금 게시된 파일의 절반 미만이면** 파일을 덮어쓰지 않고 작업이 실패합니다(앱은 기존 데이터를 계속 씁니다). 앱도 받은 파일을 다시 검증합니다.
- 내용이 그대로면 파일을 건드리지 않고, 바뀌었을 때만 `updatedAt`을 새로 적어 커밋합니다 → 앱의 "자료 기준일"은 **마지막으로 내용이 바뀐 날**입니다.
- TourAPI 개발계정은 하루 1,000회라 호출 상한(`MAX_TOUR_CALLS`, 기본 850)을 두고, 상세 조회는 캐시에 저장해 **다음 날 이어서 채웁니다.** 장소는 한 건당 1회, 행사는 2회입니다. 캐시가 비어 있는 **처음 며칠은** 장소가 일부만 들어갈 수 있고, 앱은 지금보다 절반 미만이면 받지 않아 번들 데이터를 지킵니다.
- 휴대전화 번호(010 등)는 개인 번호일 수 있어 뺍니다. 외부 주소는 http(s)만 남깁니다.
- 수집 코드를 고쳤을 때는 `node --test "scripts/*.test.mjs"`를 돌립니다(워크플로도 수집 전에 같은 시험을 돌려 깨졌으면 멈춥니다).

### 데이터 출처 표시

- 서울 열린데이터광장 「서울시 문화행사 정보」(서울특별시, **공공누리 제1유형: 출처표시, 상업적 이용·변경 가능**, 원본: 서울문화포털).
- 한국관광공사 「국문 관광정보 서비스」(공공데이터포털, 이용허락범위 제한 없음). **사진은 공공누리 1·3유형이 섞여 있어 쓰지 않습니다.**
- 항목마다 `source`(`tour`/`seoul`)가 들어 있고 앱이 출처와 기준일을 함께 보여 줍니다.

### 수동 점검

```bash
node --test "scripts/*.test.mjs"                  # 수집 코드 시험 (키 불필요)
DATA_GO_KR_API_KEY=키 SEOUL_API_KEY=키 node scripts/fetch-outing.mjs --dry   # 실제 호출로 요약만 확인 (TourAPI 호출이 실제로 일어난다. 저장 안 함)
```

## 놀이·장난감 자료 (`docs/play.json`, `check-play.yml`)

앱 "놀이" 탭의 놀이 방법·장난감 활용법. 수집하지 않고 직접 쓴 글이며, **검수를 마친 항목만** 이 저장소에 올린다(초안은 앱 저장소에만 있다).

- 올리는 법(사용자): 앱 저장소에서 `python tools/build_play_bundle.py --publish ../babys-data/docs/play.json` → 이 저장소에 커밋·푸시. 승인 항목이 없으면 만들지 않는다.
- `check-play.yml` 이 올린 파일을 앱과 같은 규칙(형식 1, https 출처, 번호 중복·없는 관련 항목·월령 범위, 모두 `approved`)으로 검사하고, 어기면 실패한다.
- 앱은 하루 한 번 받아 보고, 규칙을 어기거나 받지 못하면 마지막 정상본(처음엔 앱에 들어 있는 자료)을 계속 쓴다.

## 주간 예방접종 API 점검 (`check-vcninfo.yml`)

앱의 예방접종 정보는 질병관리청 API(공공데이터포털 15084296)의 글을 사람이 구조화해 앱에 넣어 둔 정적 데이터라, 일정이 개정되어도 앱은 알 수 없습니다. 이 워크플로가 **매주 월요일**(한국 시간 12시) API를 다시 호출해 기준 스냅샷(`data/kdca-vcninfo-baseline.json`)과 비교합니다.

- **변경이 없으면** 아무 일도 일어나지 않습니다(로그에 "변경 없음").
- **변경이 있으면** 바뀐 감염병과 변경 부분을 담은 **이슈**를 만듭니다. 제목의 12자리 값(다이제스트)이 같은 변경은 한 번만 알립니다.
- **점검 자체가 실패하면**(API 오류, 응답 형식 변경, 키 문제 등) 작업이 빨간색 실패가 되고 GitHub이 알림 메일을 보냅니다.
- 필요한 설정: 저장소 **Settings → Secrets and variables → Actions → New repository secret**에 이름 `DATA_GO_KR_API_KEY`, 값은 공공데이터포털 일반 인증키(Encoding/Decoding 어느 쪽이든 됩니다). 이 값은 점검 단계의 환경변수로만 쓰이고 로그에 출력되지 않습니다.
- **이슈를 받으면:** 원문으로 접종 일정 변경 여부를 확인하고, 영향이 있으면 BABYS 앱의 `vaccination.json`을 고쳐 앱을 새로 배포합니다. 확인이 끝나면 기준을 새 내용으로 바꿉니다.
  ```bash
  DATA_GO_KR_API_KEY=키 python tools/check_vcninfo.py --update-baseline    # 로컬에서, 키는 .env 에 두어도 됩니다
  ```
  그 뒤 `data/kdca-vcninfo-baseline.json`을 커밋·푸시합니다. 기준을 바꾸지 않으면 같은 변경은 다시 알리지 않고, 또 다른 변경이 생기면 새 이슈가 만들어집니다.
- 처음 설정 후 Actions 탭에서 **Check vaccination API changes → Run workflow**로 한 번 실행해 "변경 없음"으로 성공하는지 확인합니다.

## 수집 점검 (`watch-collectors.yml`)

- **무엇을 하나:** 매일 한국 시간 10:30(수집이 끝난 뒤)에 수집 워크플로(나들이·달빛병원·약국 매일, 키즈카페 월 1회, 예방접종 점검 주 1회)의 **상태와 최근 실행 기록**만 읽어, 제때 성공하고 있는지 확인합니다. 데이터 파일·인증키·사용자 정보는 다루지 않습니다(GitHub API 읽기 전용).
- **왜 필요한가:** GitHub 은 실패한 예약 실행의 메일은 보내지만, 예약 실행이 **조용히 멈추거나**(워크플로가 꺼짐·실행 누락) 며칠째 실패하는 것은 따로 알려 주지 않습니다. 그동안 앱은 지금 게시된 자료로 계속 동작하고 자료 기준일만 오래됩니다.
- **문제로 보는 기준(`scripts/watch-collectors-lib.mjs`의 `RULES`):** 매일 수집은 마지막 성공이 3일을 넘었거나 연속 2번 실패, 키즈카페 월 1회는 40일을 넘었거나 1번 실패, 주 1회 점검은 10일을 넘었거나 연속 2번 실패, 워크플로가 꺼져 있거나 없는 경우. 취소·건너뜀·진행 중인 실행은 무시합니다.
- **알림 방식:** 문제가 처음 생기면 `collector-alert` 라벨의 **이슈를 새로 만들어**(저장소 소유자에게 메일이 갑니다), 계속되는 동안에는 새 메일 없이 이슈 본문만 갱신하고, 정상으로 돌아오면 이슈를 **자동으로 닫습니다**(닫힘 댓글).
- **점검 자체가 실패하면**(GitHub API 오류 등) 작업이 실패로 표시되어 GitHub 의 기본 실패 메일이 갑니다.
- **처음 한 번:** 푸시한 뒤 Actions 탭 → *Watch collectors* → *Run workflow*로 수동 실행해 초록색인지 확인하세요(문제가 없으면 이슈는 만들어지지 않습니다).
- **로컬 점검:** `node scripts/watch-collectors.mjs report.md`(공개 API를 인증 없이 읽음, 종료코드 0 정상·10 문제), `WATCH_NOW=2026-12-31T01:30:00Z`로 기준 시각을 바꿔 문제 감지를 모의할 수 있습니다.

## 보안 메모

- 이 저장소의 `docs/places.json`을 바꿀 수 있는 사람은 앱이 보여 주는 장소·전화번호를 바꿀 수 있습니다. 앱의 검증은 **형식만** 확인하므로(전화번호가 진짜인지는 모릅니다), 계정에 **2단계 인증**을 켜고 쓰기 권한을 가진 사람/토큰을 최소로 유지하세요.
- 워크플로의 `actions/checkout@v7`, `actions/setup-python@v7`은 태그로 고정되어 있고, 러너는 `ubuntu-24.04`로 고정했습니다(2026-10-19부터 `ubuntu-latest`가 Ubuntu 26으로 바뀐다는 GitHub 안내가 있었습니다). 더 엄격히 하려면 커밋 SHA로 고정하세요.
- 앱은 https 주소만 받고, 사용자 정보·위치는 보내지 않습니다(User-Agent도 `BABYS`만). GitHub Pages 서버에는 접속 IP가 남을 수 있습니다(앱의 정보 이용 안내에 적혀 있습니다).

## 데이터 출처 표시

서울특별시 여성가족실 아이돌봄담당관, 「서울형 키즈카페 시설현황정보」(서울 열린데이터광장 OA-21716), **공공누리 제1유형(출처표시)**.
`places.json`의 `source` 항목에 출처가 들어 있고 앱 화면에도 표시됩니다. 연락처 중 휴대전화 번호(010 등)는 개인 번호일 수 있어 일부러 뺍니다.

## 수동 점검

```bash
python tools/fetch_places.py --dry                    # 5건만 받아 구조 확인 (저장 안 함)
python tools/fetch_places.py --out docs/places.json   # 전체 수집·검증·저장
```
