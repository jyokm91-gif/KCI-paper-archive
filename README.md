# KCI 논문 아카이빙 시스템

RCA, TSI, HHI 등 정량분석 기반 **수출유망국가 선정** 연구논문을 KCI(한국학술지인용색인)에서 수집하여 SQLite DB로 아카이빙하는 도구입니다.

## 목적

1. 수출유망국가 선정에 활용되는 정량분석 방법론 관련 논문 수집
2. 수집된 논문 DB를 기반으로 분석 기준 및 방법론 도출
3. 최종적으로 RCA/TSI/HHI 정량분석 자동화 프로세스 구축

## 프로젝트 구조

```
C:\KCI api\
├── README.md               # 이 파일
├── config.py               # 설정 (검색 키워드, API 키, 경로)
├── database.py             # SQLite 스키마 및 CRUD 함수
├── csv_importer.py         # CSV → DB 필터링 임포트
├── kci_api.py              # KCI Open API 클라이언트
├── main.py                 # 실행 진입점
├── kci_papers.db           # SQLite DB (실행 시 생성)
├── kci_archiver.log        # 실행 로그 (실행 시 생성)
└── references/             # 참고자료
    ├── KCI Open API Service 활용가이드.pdf
    ├── dbpia_openapi_manual.pdf
    └── 한국연구재단_KCI논문정보_20240229.csv  (109,482건)
```

## 실행 방법

### 사전 요구사항

- Python 3.10+
- pandas (`pip install pandas`)
- requests (`pip install requests`)

### Phase 1: CSV 기반 논문 필터링 (API 키 불필요)

`references/` 폴더의 CSV(한국연구재단 KCI 논문정보)에서 관련 논문을 필터링하여 DB에 저장합니다.

```bash
python main.py --csv-only
```

### Phase 2: KCI API로 상세정보 보강 (API 키 필요)

CSV에 포함되지 않은 연도의 논문을 추가 수집하고, 초록/DOI/인용수 등 상세정보를 보강합니다.

```bash
# 1. KCI API 키 발급: https://open.kci.go.kr
# 2. 환경변수 설정
set KCI_API_KEY=발급받은키

# 3. API 보강 실행
python main.py --api-only
```

### 전체 실행 (Phase 1 + 2)

```bash
set KCI_API_KEY=발급받은키
python main.py
```

## 검색 키워드

| 분류 | 키워드 |
|------|--------|
| 핵심 지수 | 현시비교우위, RCA, 무역특화지수, TSI, 허핀달, 허쉬만, HHI |
| 수출유망 | 수출유망국가, 수출유망시장, 수출유망 |
| 경쟁력 | 비교우위, 무역경쟁력, 수출경쟁력 |
| 시장구조 | 시장집중도, 수출다변화, 수출집중 |
| 영문 | Revealed Comparative Advantage, Trade Specialization Index, Herfindahl, export competitiveness |
| 기타 | 무역지수, 수출국 선정, 수출시장 다변화, 교역경쟁력, 수출구조, 무역구조 |

> RCA, TSI, HHI 등 짧은 약자는 다른 분야(화학공학, 축산학 등)에서도 사용되므로, 무역/경제 관련 주제분야에서만 매칭되도록 필터링합니다.

## DB 스키마 (papers 테이블)

| 컬럼 | 설명 | 출처 |
|------|------|------|
| title_korean / english / foreign | 논문 제목 | CSV |
| author, co_authors | 저자 정보 | CSV |
| journal_korean, issn | 학술지 정보 | CSV |
| pub_year, volume, issue | 발행 정보 | CSV |
| keywords_korean / english | 키워드 | CSV |
| subject_area | 주제분야 | CSV |
| matched_keywords | 매칭된 검색 키워드 (JSON) | 자동생성 |
| abstract_korean / english | 초록 | API (Phase 2) |
| doi, url | 식별자 | API (Phase 2) |
| citation_count_kci / wos | 인용수 | API (Phase 2) |
| fwci | Field-Weighted Citation Impact | API (Phase 2) |

## 현재 상태

- Phase 1 완료: CSV(2023년 논문)에서 **76건** 필터링 저장
- Phase 2 대기: API 키 발급 후 전체 연도(2000~2024) 논문 수집 및 상세정보 보강 예정
