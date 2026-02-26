import os

# ── 경로 설정 ──
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "kci_papers.db")
REFERENCES_DIR = os.path.join(BASE_DIR, "references")
CSV_PATH = os.path.join(REFERENCES_DIR, "한국연구재단_KCI논문정보_20240229.csv")
LOG_FILE = os.path.join(BASE_DIR, "kci_archiver.log")

# ── KCI Open API 설정 ──
KCI_API_BASE_URL = "https://open.kci.go.kr/po/openapi/openApiSearch.kci"
KCI_API_KEY = os.environ.get("KCI_API_KEY", "")

# Rate limiting
REQUEST_DELAY = 1.0          # 검색 API 호출 간격 (초)
DETAIL_REQUEST_DELAY = 0.5   # 상세 API 호출 간격 (초)
MAX_RETRIES = 3
RETRY_BACKOFF = 2.0
DISPLAY_COUNT = 100          # 페이지당 최대 결과 수

# ── 검색 키워드 ──
SEARCH_KEYWORDS = [
    # 핵심 지수 (한글)
    "현시비교우위",
    "RCA",
    "무역특화지수",
    "TSI",
    "허핀달",
    "허쉬만",
    "HHI",
    # 수출유망 관련
    "수출유망국가",
    "수출유망시장",
    "수출유망",
    # 비교우위/경쟁력
    "비교우위",
    "무역경쟁력",
    "수출경쟁력",
    # 시장집중/다변화
    "시장집중도",
    "수출다변화",
    "수출집중",
    # 영문 키워드
    "Revealed Comparative Advantage",
    "Trade Specialization Index",
    "Herfindahl",
    "export competitiveness",
    # 추가 관련 키워드
    "무역지수",
    "수출국 선정",
    "수출시장 다변화",
    "교역경쟁력",
    "수출구조",
    "무역구조",
]

# ── 주제분야 필터 ──
# RCA, TSI, HHI 등 짧은 약자는 다른 분야에서도 사용되므로 (화학공학 RCA, 축산학 TSI 등)
# 이런 약자 키워드는 관련 주제분야에서만 매칭하도록 제한
AMBIGUOUS_KEYWORDS = {"RCA", "TSI", "HHI"}

RELEVANT_SUBJECT_PATTERNS = [
    "무역", "경제", "경영", "통상", "국제", "상학",
    "정책", "산업", "농업경제", "농경제", "지역학",
]

# ── 로깅 설정 ──
LOG_LEVEL = "INFO"
