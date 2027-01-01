# 우리의 첫 집

동탄에서 가까운 순서로 공공임대·분양·빈집(남은 집) 공고를 모아 보여 주는 웹앱입니다. 로그인과 데이터베이스 없이 GitHub만으로 운영됩니다.

## 구조

| 부분 | 하는 일 |
| --- | --- |
| `collector/` | 공식 기관을 조회해 `public/data/*.json`으로 정리 (Python) |
| `.github/workflows/collect.yml` | 15분마다 서버(GitHub Actions)에서 조회하고 배포. 아무도 앱을 열지 않아도 작동 |
| `public/` | 화면. 빌드 과정이 없는 HTML·CSS·JS |
| `tests/` | 수집 규칙, 비용 계산, 화면 검수 |

## 배포 (처음 한 번, 약 10분)

1. GitHub에서 **Public** 저장소를 만들고 이 폴더의 파일을 모두 올립니다. `.github` 폴더가 빠지지 않았는지 확인하세요.
2. 저장소 **Settings → Pages → Source**를 **GitHub Actions**로 바꿉니다.
3. [공공데이터포털](https://www.data.go.kr)에 가입하고 아래 API를 활용신청합니다. 이용허락범위는 모두 '제한 없음'이고 무료이며 키 하나를 같이 씁니다.
   - [LH 분양임대공고문 조회](https://www.data.go.kr/data/15058530/openapi.do)
   - [LH 공고별 공급정보 조회](https://www.data.go.kr/data/15056765/openapi.do)
   - [LH 공고별 상세정보 조회](https://www.data.go.kr/data/15057999/openapi.do)
   - [마이홈포털 공공주택 모집공고 조회](https://www.data.go.kr/data/15108420/openapi.do)
   - [청약홈 분양정보 조회](https://www.data.go.kr/data/15098547/openapi.do)
   - 추가로 쓰는 것: [예비입주자 대기현황](https://www.data.go.kr/data/15108378/openapi.do), [공공임대 단지정보](https://www.data.go.kr/data/15110581/openapi.do), [LH 공지사항 목록](https://www.data.go.kr/data/15058222/openapi.do), [LH 공지사항 상세](https://www.data.go.kr/data/15058449/openapi.do)
4. **Settings → Secrets and variables → Actions → New repository secret**에 이름 `DATA_GO_KR_KEY`, 값에 인증키를 넣습니다. 코드나 채팅에는 적지 마세요.
5. **Actions → 공고 수집과 배포 → Run workflow**를 누릅니다. 끝나면 Pages 주소가 나옵니다.

인증키 없이도 LH 공개 목록, GH, 경기주거복지포털, 화성시는 조회를 시도합니다. 마이홈과 청약홈은 키가 있어야 하며, 없으면 앱에 "인증키 필요"로 표시됩니다.

## 휴대폰 알림 (선택, 앱 설치 없음)

1. 알림을 받을 휴대폰에서 앱의 **공식 사이트 → 알림 받기 → 알림 켜기**를 누르고, 나온 코드를 저장소 관리자에게 보냅니다. 아이폰은 먼저 홈 화면에 추가한 뒤 그 아이콘으로 들어가야 합니다.
2. 관리자는 **Settings → Secrets and variables → Actions → New repository secret**에 이름 `PUSH_CODE`, 값에 코드를 넣습니다. 휴대폰이 여러 대면 한 줄에 하나씩 적습니다.
3. 다음 조회 때 "알림이 연결됐어요"라는 알림이 옵니다.

코드에는 그 휴대폰의 알림 주소와 열쇠가 들어 있으니 채팅방, 이슈, 코드에 올리지 마세요. 이름·전화번호·이메일은 받지 않습니다. 공개 자료에는 주소를 되돌릴 수 없는 12자리 지문만 남습니다.

## 비용과 다른 방법

- **GitHub Actions + Pages (채택)**: 공개 저장소는 무료. PDF·엑셀·한글 파일을 Python으로 읽을 수 있습니다. 예약 시각이 밀리거나 건너뛸 수 있어 아래 "15분마다 정확히 깨우기"를 함께 씁니다. 저장소에 60일간 변화가 없으면 예약이 꺼질 수 있습니다.
- **Cloudflare Workers**: 예약이 더 정확하지만 무료 요금제의 연산 시간이 짧아 첨부파일 분석에 맞지 않습니다.
- **Vercel**: 무료 요금제의 예약 작업은 하루 단위라 매시간 조회에 맞지 않습니다.

요금과 한도는 바뀔 수 있으니 각 서비스 안내를 확인하세요.

## 표시 규칙

- **지역**: 공급 주소와 단지명을 먼저 보고, 없으면 제목을 봅니다. 제목만으로 판단한 공고는 상세에 "제목 기준"이라고 적습니다. "경기남부" 공고를 동탄으로 단정하지 않습니다.
- **빈집·남은 집**: 잔여·미계약·무순위·선착순 등은 `남은 집`, 추가·수시 모집은 `추가 모집`, 예비입주자는 `예비 순번`입니다. 예비 순번은 빈집 수에 넣지 않습니다.
- **금액**: 공식 표의 머리글 단위(원·천원·만원)로만 바꿉니다. 단위를 모르거나 값이 비정상이면 미확인으로 둡니다.
- **조회 상태**: 정상 조회 후 없음, 일부 기관만 성공, 수집 실패를 다른 문구로 표시합니다. 실패한 기관의 공고는 지우지 않습니다.
- **정정·변경**: 정정 전 공고는 목록에서 내리고 새 공고로 연결합니다. 날짜·금액이 바뀌면 상세의 변경 이력에 남습니다.

## 알려진 한계

- LH는 `robots.txt`로 첨부파일(`lhFile.do`) 자동 접근을 막고 있어 내려받지 않습니다. LH 집별 정보는 공식 API가 주는 범위까지만 나오며, 매입임대의 집별 주소·금액은 앱에서 파일 이름을 확인한 뒤 LH 화면에서 봐야 할 때가 많습니다.
- GH 공사 게시판도 `robots.txt`로 자동 접근을 막고 있어 조회하지 않습니다.
- LH 공지사항은 최근 한 달 글만 봅니다. 공가 선착순 안내처럼 마감일이 없는 글은 30일이 지나면 공가 숫자와 알림에서 빠집니다.
- 공고 없이 전화로만 나가는 공가는 알 수 없습니다.
- 경기주거복지포털은 최신 10건, 화성시는 최근 3쪽만 봅니다.
- 네이버 부동산·직방·다방 매물은 가져오지 않고 링크만 제공합니다.
- 기관이 화면 구조를 바꾸면 해당 기관은 "실패"로 표시되며 코드를 고쳐야 합니다.

## 내 컴퓨터에서 확인

```bash
pip install -r requirements.txt
DATA_GO_KR_KEY=발급키 python -m collector.run
python -m unittest tests.test_collector && node --test tests/calc.test.js
python -m http.server -d public 8000
```

## 15분마다 정확히 깨우기 (선택)

GitHub 예약 실행은 늦거나 빠질 수 있습니다. 본인 구글 계정의 Apps Script가 15분마다 수집을 시작하게 할 수 있습니다.

1. GitHub → Settings → Developer settings → Fine-grained tokens에서 토큰을 만듭니다. 저장소는 `our-first-home` 하나만, 권한은 **Actions: Read and write** 하나만 고릅니다.
2. script.google.com에서 새 프로젝트를 만들고 아래 코드를 붙여 넣습니다.
3. 프로젝트 설정 → 스크립트 속성에 이름 `GITHUB_TOKEN`, 값에 토큰을 넣습니다. 코드에는 적지 않습니다.
4. 트리거 → 추가 → 함수 `wake`, 시간 기반, 분 단위, 15분마다.

```js
function wake() {
  const token = PropertiesService.getScriptProperties().getProperty("GITHUB_TOKEN");
  UrlFetchApp.fetch("https://api.github.com/repos/chanwoo-12345/our-first-home/actions/workflows/collect.yml/dispatches", {
    method: "post", contentType: "application/json",
    headers: { Authorization: "Bearer " + token, Accept: "application/vnd.github+json" },
    payload: JSON.stringify({ ref: "main" })
  });
}
```

## 자료 이용 기준

- 공공기관이 공개한 공고와 공공데이터만 씁니다. 네이버 부동산, 직방, 다방 같은 민간 매물 사이트는 수집하지 않고 링크만 둡니다.
- 수집 전에 robots.txt를 확인하고, 막힌 주소는 읽지 않습니다. API가 없는 화면은 한 시간에 한 번만 조회합니다.
- HUG 든든전세주택: HUG 저작권 정책(공공저작물 자유이용)과 공공데이터포털 15143827(이용허락범위 제한 없음)을 2027-01-02에 확인했습니다.
