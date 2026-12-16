# 안경테 스마트스토어 일일 등록

`input_products/`에 넣어 둔 안경테 원본 사진을 **한 번에 최대 3개** 읽어, 스마트스토어용 연출 사진과 상세글을 만들고, 기본값으로는 등록 직전 검수 파일만 저장합니다. `.env`의 `DRY_RUN=false`로 바꾼 뒤에만 네이버 커머스 API에 상품을 등록합니다.

사진 1장 = 상품 1개입니다.

## 하루 한 번의 흐름

1. **연출 사진.** 원본을 레퍼런스로 붙여 1:1 사진 3장을 만듭니다.
   - `01_studio.jpg` 화이트·그레이 스튜디오 컷
   - `02_detail.jpg` 힌지·코받침 근접 컷
   - `03_wearing.jpg` 자연광 성인 착용 컷
2. **상세글.** 원본 사진, 파일명의 형태·색 단어, 선택 파일 `products_meta.csv`를 보고 상품명 후보 3개와 소개, 보이는 특징, 착용 팁을 만듭니다. HTML 본문과 마크다운 백업을 같이 저장합니다.
3. **등록 또는 검수 저장.**
   - `DRY_RUN=true`: 이미지 업로드와 상품 등록 API를 호출하지 않습니다. `register_request.json`과 `preview.html`만 저장합니다.
   - `DRY_RUN=false`: 사진 3장을 `POST /v1/product-images/upload`로 올린 뒤, 그 주소로 `POST /v2/products`에 등록하고 `register_response.json`에 결과를 남깁니다.

성공한 원본은 `processed_products/날짜/`로 옮겨 다음 날 같은 파일을 다시 올리지 않습니다. 한 상품이 실패해도 나머지 상품은 계속 진행하고, 이유는 `logs/run-날짜.log`와 `logs/results.jsonl`에 남습니다.

## 폴더

```text
main.py                 매일 실행하는 진입점
lookup_store.py         카테고리, 출고지, 반품지, 묶음배송 번호 조회
config.py               스토어 공통 설정
naver_commerce.py       인증, 이미지 업로드, 상품 등록 본문
image_generator.py      연출 사진 3장
copywriter.py           상품명과 상세글
prompts.py              이미지·글 지시문
safety.py               브랜드, 스타일 접미, 추측 스펙 검사
pipeline.py             3개 제한, 실패 격리, 파일 이동
rendering.py            HTML, 마크다운, 검수 화면
input_products/         오늘 올릴 원본
processed_products/     처리가 끝난 원본
output/날짜/파일명/     연출 사진, preview.html, 등록 JSON
logs/                   실행 로그
products_meta.example.csv
.env.example
run_daily.bat           윈도우 작업 스케줄러용
run_daily.sh            맥 cron용
```

## 운영 규칙

이 규칙은 지시문과 저장 직전 검사에 같이 들어 있습니다.

- 상품명, 소개, 태그, 이미지 지시문에 타사 브랜드와 `OO스타일`, `OO풍` 표현을 넣지 않습니다. 형태, 색, 두께, 광택처럼 보이는 말만 씁니다.
- 원산지, 무게(g), 특수 코팅, 도수, 렌즈 스펙, 합금명은 사진으로 단정하지 않습니다. 판매자가 `products_meta.csv`에 적어 둔 값만 "판매자 입력"으로 보여 줍니다.
- 연출 사진은 원본의 림 형태, 색 계열, 브릿지, 템플, 코받침을 유지하도록 원본 파일을 레퍼런스로 함께 보냅니다.
- 착용 컷은 성인 모델만 요청하고, 유명인 얼굴은 막도록 이미지 설정에 `ALLOW_ADULT`와 `BLOCK_PROMINENT_PEOPLE`을 넣습니다.
- 파일명에 브랜드가 있으면 그 단어는 버리고, 허용된 형태·색 단어만 힌트로 씁니다. 예: `round-black-01.jpg`.
- 기본값은 `DRY_RUN=true`입니다. 사진과 글을 눈으로 본 뒤에만 실등록으로 바꿉니다.
- 한 번 실행에 최대 3개입니다. `MAX_PRODUCTS_PER_RUN`을 더 크게 적어도 3으로 줄입니다.

생성된 그림에는 Google SynthID 워터마크가 들어갑니다. 검수 모드도 이미지 생성 API를 호출하므로 요금이 발생합니다.

## 1. 설치

Python 3.11 이상이 필요합니다. [python.org](https://www.python.org/downloads/)에서 설치하고, 설치 화면에 **Add python.exe to PATH**를 켜 두세요.

프로젝트 폴더에서:

```bash
python -m venv .venv
```

윈도우:

```bat
.venv\Scripts\activate
pip install -r requirements.txt
```

맥:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

동작 확인:

```bash
python -m pytest
```

이 테스트는 API 키 없이, 하루 3개 제한, 검수 모드에서 등록 API를 호출하지 않는지, 브랜드 문장을 거르는지, 등록 JSON 구조를 확인합니다.

## 2. Gemini API 키

1. [Google AI Studio API 키 페이지](https://aistudio.google.com/apikey)를 엽니다.
2. 키를 만들고 복사합니다.
3. 프로젝트의 `.env.example`을 `.env`로 복사합니다.
4. `GEMINI_API_KEY=` 뒤에 키를 붙여 저장합니다.

```text
GEMINI_API_KEY=여기에_키
GEMINI_TEXT_MODEL=gemini-4-hydrogen
GEMINI_IMAGE_MODEL=gemini-nano-banana-3
```

텍스트 모델과 이미지 모델은 줄이 따로입니다. 모델을 바꾸고 싶으면 이 두 줄만 고칩니다. 기본값은 2026-12-16 Gemini API 모델 목록의 텍스트용 Gemini 4 Hydrogen, 이미지용 Nano Banana 3 (`gemini-nano-banana-3`)입니다.

키는 `.env`에만 두고 Git에 올리지 마세요. `.gitignore`가 `.env`를 제외합니다.

## 3. 네이버 커머스 API 애플리케이션과 ID

### 애플리케이션

1. [커머스API센터](https://apicenter.commerce.naver.com/)에 스마트스토어 계정으로 로그인합니다.
2. **애플리케이션** 메뉴에서 애플리케이션을 등록합니다. 자기 스토어에 직접 붙이는 앱은 **내스토어 애플리케이션**입니다.
3. API 권한에 **상품**과 **판매자 정보**를 포함합니다. 상품 등록, 상품 이미지 업로드, 주소록 조회가 이 권한에 있습니다.
4. 발급된 **애플리케이션 ID**를 `NAVER_CLIENT_ID`에 넣습니다.
5. **애플리케이션 시크릿**은 `$2a$`로 시작합니다. `.env`에서 큰따옴표로 감쌉니다.

```text
NAVER_CLIENT_ID=발급받은ID
NAVER_CLIENT_SECRET="$2a$04$........"
NAVER_TOKEN_TYPE=SELF
```

내스토어 애플리케이션의 토큰 타입은 `SELF`만 됩니다. 시크릿 원문은 요청에 넣지 않고, `client_id + "_" + 밀리초 시각`을 이 시크릿으로 bcrypt 해싱한 뒤 Base64로 만든 `client_secret_sign`만 `POST /v1/oauth2/token`에 보냅니다. 문서에 있는 예시 시크릿 문자열은 실제 키가 아니며, bcrypt가 거절하는 형태입니다. 센터에서 받은 값을 그대로 쓰세요.

### 카테고리, 출고지, 반품지, 배송비

`.env`에 ID와 시크릿을 저장한 뒤:

```bash
python lookup_store.py --keyword 안경
```

출력에서 고릅니다.

| 출력 | `.env` 이름 | 의미 |
| --- | --- | --- |
| 주소록 번호, 출고 유형 | `SHIPPING_ADDRESS_ID` | 출고지 주소록 |
| 주소록 번호, 반품·교환 유형 | `RETURN_ADDRESS_ID` | 반품/교환지 주소록 |
| `리프`라고 표시된 안경테 번호 | `LEAF_CATEGORY_ID` | 상품 등록에 넣는 말단 카테고리 |
| 묶음배송 그룹 번호 | `DELIVERY_BUNDLE_GROUP_ID` | 배송비 묶음 그룹. 없으면 비워 둡니다 |

카테고리는 `last`가 참인 **리프** 번호만 상품 등록에 쓸 수 있습니다. 상위 분류 번호를 넣으면 등록이 거절됩니다.

안경테 고시는 패션잡화 `FASHION_ITEMS`로 본문을 만듭니다. `lookup_store.py` 마지막 구간에서 그 카테고리가 `FASHION_ITEMS`를 허용하는지도 확인합니다. 허용 목록에 없으면 그 카테고리에는 이 프로젝트의 고시 형식이 맞지 않으니, 안경테 리프를 다시 고르세요.

배송비 자체는 묶음 그룹과 별도로 `.env`에서 정합니다.

- `DELIVERY_FEE_TYPE=FREE` 무료
- `CONDITIONAL_FREE` 조건부 무료. `DELIVERY_BASE_FEE`와 `DELIVERY_FREE_CONDITIONAL_AMOUNT`를 함께 넣습니다.
- `PAID` 유료. `DELIVERY_BASE_FEE`와 `DELIVERY_FEE_PAY_TYPE`을 넣습니다.

택배사 코드는 스마트스토어에 등록한 택배와 같아야 합니다. 자주 쓰는 값은 `CJGLS`(CJ대한통운), `HYUNDAI`(롯데), `HANJIN`(한진), `EPOST`(우체국), `LOGEN`(로젠)입니다.

A/S 전화번호 `AS_PHONE`은 실등록 때 필수입니다. 원산지 코드 기본값은 `03`(기타, 상세 설명에 표시)입니다. 사진으로 나라를 단정하지 않기 위한 기본값이며, 실제 원산지를 알고 있으면 `ORIGIN_AREA_CODE`를 그 값으로 바꿉니다. `02` 수입산이면 `IMPORTER_NAME`도 필요합니다.

스마트스토어센터의 **판매자 정보 > 주소록**에서도 주소 이름을 확인할 수 있습니다. API에 넣는 숫자 번호는 `lookup_store.py` 출력이 기준입니다.

## 4. 상품 메타와 원본 사진

`products_meta.example.csv`를 `products_meta.csv`로 복사합니다. 엑셀에서 연다면 UTF-8로 저장하세요. 헤더는 영어와 한글 둘 다 됩니다.

```text
filename,price,stock,material,color,size_note,memo,seller_code
round-black-01.jpg,39000,2,,블랙,,코받침이 보이는 메모,ROUND-BLACK-01
```

- `filename`은 `input_products`의 파일 이름과 같아야 합니다.
- `price`가 비어 있고 `DEFAULT_SALE_PRICE`도 비어 있으면 검수 파일은 만들지만, 실등록은 그 상품을 건너뛰고 원본을 그대로 둡니다.
- `material`, `size_note`, `memo`는 판매자가 확인한 값으로만 상세에 넣습니다. 브랜드가 들어 있는 문장은 빼고 로그에 경고를 남깁니다.
- 이 파일이 없어도 실행됩니다. 그러면 가격은 `DEFAULT_SALE_PRICE`, 재고는 `DEFAULT_STOCK`(기본 1)을 씁니다.

원본 사진은 `input_products/`에 넣습니다. 하위 폴더는 읽지 않습니다.

## 5. 검수 모드로 실행

`.env`는 이렇게 유지합니다.

```text
DRY_RUN=true
```

사진 1장으로 먼저 확인합니다.

```bash
python main.py --limit 1
```

끝나면 `output/날짜/파일명/preview.html`을 브라우저로 엽니다. 볼 것:

- 원본과 연출 3장의 림 형태, 색, 브릿지, 템플, 코받침이 같은지
- 상품명 후보 3개와 본문에 브랜드, `스타일`, `풍` 비유, 무게, 도수, 코팅이 없는지
- `review_notes.json`의 경고
- `register_request.json`의 가격, 카테고리, 배송, 고시

문제가 있으면 원본을 `processed_products`에서 `input_products`로 되돌리고, 해당 `output` 폴더를 지운 뒤 다시 실행합니다. 검수에 통과한 파일은 이미 `processed_products`에 있으므로 다음 실행에서 빠집니다.

실패 원인은 `logs/run-날짜.log`에 있습니다. 실패한 원본은 `input_products`에 남아서 다음 실행 때 다시 집습니다. 그 파일이 맨 앞이면 계속 3칸 중 하나를 차지하니, 고칠 수 없으면 폴더 밖으로 빼 두세요.

## 6. 실등록으로 전환

1. `lookup_store.py`로 `LEAF_CATEGORY_ID`, `SHIPPING_ADDRESS_ID`, `RETURN_ADDRESS_ID`를 채웁니다.
2. `AS_PHONE`, 배송비, 택배사 코드를 실제 스토어 값으로 맞춥니다.
3. 등록할 상품의 가격을 `products_meta.csv` 또는 `DEFAULT_SALE_PRICE`에 넣습니다.
4. `.env`에서 `DRY_RUN=true`를 `DRY_RUN=false`로 바꿉니다.
5. 사진 1장만 넣고 `python main.py --limit 1`을 실행합니다.
6. 스마트스토어센터 상품 목록에서 이미지, 상품명, 가격, 배송, 고시를 확인합니다.
7. 이상이 없으면 매일 자동 실행으로 넘깁니다.

실등록은 연출 사진을 먼저 올리고, 응답의 `images[].url`만 대표 이미지와 추가 이미지에 넣습니다. 외부 이미지 주소를 직접 넣지 않습니다. 등록이 끝난 파일은 `logs/results.jsonl`에 상품 번호가 남아, 원본을 다시 넣어도 등록 API를 한 번 더 호출하지 않습니다.

`DRY_RUN`을 코드 인자가 아니라 `.env`에서만 바꾸는 이유는, 스케줄러가 예전 명령으로 실등록을 켜는 일을 막기 위해서입니다.

## 7. 매일 자동 실행

컴퓨터가 그 시각에 켜져 있어야 합니다. 프로젝트 폴더의 `.env`를 읽으므로, 작업의 시작 위치는 프로젝트 폴더여야 합니다. `run_daily.bat`과 `run_daily.sh`가 자기 폴더로 이동한 뒤 가상환경 파이썬으로 `main.py`를 실행합니다.

### 윈도우 작업 스케줄러

1. 시작 메뉴에서 **작업 스케줄러**를 엽니다.
2. **작업 만들기**를 누릅니다.
3. 일반 탭 이름: `안경테 스마트스토어 등록`. "사용자의 로그온 여부에 관계없이 실행"은 켜지 않아도 됩니다. 매일 쓰는 계정으로 로그온했을 때만 돌려도 됩니다.
4. 트리거 탭에서 **새로 만들기** > 매일 > 시작 시각을 고릅니다. 예: 오전 9:00.
5. 동작 탭에서 **새로 만들기** > 프로그램/스크립트에 `run_daily.bat`의 전체 경로를 넣습니다.  
   예: `C:\Users\이름\dajungwalk\run_daily.bat`  
   **시작 위치**에도 프로젝트 폴더를 넣습니다. 예: `C:\Users\이름\dajungwalk`
6. 조건 탭에서 노트북이라면 "컴퓨터의 AC 전원이 켜져 있을 때만"을 끄면 배터리에서도 실행됩니다.
7. 확인을 누른 뒤, 작업 목록에서 오른쪽 클릭해 **실행**으로 한 번 시험합니다.
8. `logs/run-날짜.log`에 오늘 실행이 기록됐는지 봅니다.

명령으로 등록하려면 경로는 자기 폴더로 바꿉니다.

```bat
schtasks /create /tn "안경테 스마트스토어 등록" /sc daily /st 09:00 /tr "C:\Users\이름\dajungwalk\run_daily.bat"
```

### 맥 cron

크론은 맥의 시간대를 따릅니다. 맥 시간대가 서울인지 시스템 설정에서 확인하세요.

터미널에서 `crontab -e`를 열고 다음 한 줄을 넣습니다. 경로는 자기 프로젝트 폴더로 바꿉니다.

```cron
CRON_TZ=Asia/Seoul
0 9 * * * cd /Users/이름/dajungwalk && ./run_daily.sh >> logs/cron.log 2>&1
```

저장한 뒤 `chmod +x run_daily.sh`를 한 번 실행합니다. 맥이 잠자기 상태면 cron이 그 시각에 돌지 않을 수 있습니다. 잠자기에서 깨운 뒤 밀린 작업을 돌리고 싶으면 에너지 설정에서 잠자기를 조정하거나, 그 시각에 맥이 켜져 있게 두면 됩니다.

처음에는 `DRY_RUN=true`인 채로 스케줄러를 하루 돌려 보고, `output`의 `preview.html`이 마음에 든 다음 `DRY_RUN=false`로 바꿉니다.

## 문제 해결

| 증상 | 확인 |
| --- | --- |
| `GEMINI_API_KEY가 없습니다` | `.env` 위치와 키 값 |
| 전자서명 또는 Invalid salt | 시크릿을 `"$2a$..."` 형태로 감쌌는지, 센터에서 복사한 값인지 |
| 401 `GW.AUTHN` | 토큰이 만료되면 코드가 한 번 다시 발급합니다. 계속되면 ID와 시크릿을 확인 |
| 이미지 URL 오류 | 실등록은 업로드 응답의 `images[].url`만 사용합니다. 검수 JSON의 파일명을 그대로 전송하지 마세요 |
| 카테고리 오류 | 리프 ID인지, 고시가 `FASHION_ITEMS`를 허용하는지 |
| `이전 요청이 진행중입니다` | 이미지 업로드는 스토어당 한 건씩입니다. 코드가 한 번 더 시도합니다 |
| 가격이 없어 실패 | `products_meta.csv`의 `price` 또는 `DEFAULT_SALE_PRICE` |
| 연출이 원본과 다름 | 그 상품은 등록하지 말고 원본을 `input_products`로 되돌려 다시 생성 |

등록 API가 400을 돌려주면 `logs`의 본문과 응답 헤더 `GNCP-GW-Trace-ID`를 커머스API 문의에 함께 적으면 원인 파악이 빨라집니다.

## 테스트를 다시 돌릴 때

```bash
python -m pytest
```

실제 Gemini 호출과 실제 상품 등록은 테스트하지 않습니다. 실등록 전 마지막 확인은 `DRY_RUN=true`의 `preview.html`입니다.
