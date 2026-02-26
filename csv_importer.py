import logging
import re

import pandas as pd

from config import AMBIGUOUS_KEYWORDS, CSV_PATH, RELEVANT_SUBJECT_PATTERNS, SEARCH_KEYWORDS
from database import insert_paper, log_search

logger = logging.getLogger("kci_archiver")

# CSV 컬럼 → DB 필드 매핑
CSV_COLUMN_MAP = {
    "논문명(국문)": "title_korean",
    "논문명(외국어)": "title_foreign",
    "논문명(영어)": "title_english",
    "저자": "author",
    "공동저자": "co_authors",
    "학술지명(국문)": "journal_korean",
    "학술지명(외국어)": "journal_foreign",
    "국제표준연속간행물": "issn",
    "발행기관명(국문)": "publisher_korean",
    "발행기관명(영문)": "publisher_english",
    "등재구분": "registration_type",
    "해외 등재 구분": "foreign_registration",
    "발행년": "pub_year",
    "데이터기준일": "data_date",
    "권": "volume",
    "호": "issue",
    "시작페이지": "fpage",
    "끝페이지": "lpage",
    "키워드(국문)": "keywords_korean",
    "키워드(외국어)": "keywords_foreign",
    "키워드(영문)": "keywords_english",
    "주제분야": "subject_area",
}


def load_csv(csv_path: str = CSV_PATH) -> pd.DataFrame:
    """CSV 파일 로드"""
    logger.info(f"CSV 로드 중: {csv_path}")
    df = pd.read_csv(csv_path, encoding="utf-8", dtype=str, keep_default_na=False)
    logger.info(f"CSV 로드 완료: {len(df)}건")
    return df


def _row_to_dict(row: pd.Series) -> dict:
    """pandas row를 DB 삽입용 dict로 변환"""
    return {db_field: str(row.get(csv_col, "")).strip() for csv_col, db_field in CSV_COLUMN_MAP.items()}


def _matches_keyword(text: str, keyword: str) -> bool:
    """키워드가 텍스트에 포함되는지 확인 (대소문자 무관)"""
    if not text or not keyword:
        return False
    return keyword.lower() in text.lower()


def search_keyword_in_row(row: pd.Series, keyword: str) -> str | None:
    """논문 1건에서 키워드 검색. 매칭된 필드 반환 ("title", "keyword", "both", None)"""
    # 제목 필드 검색
    title_match = any(
        _matches_keyword(str(row.get(col, "")), keyword)
        for col in ["논문명(국문)", "논문명(외국어)", "논문명(영어)"]
    )

    # 키워드 필드 검색
    keyword_match = any(
        _matches_keyword(str(row.get(col, "")), keyword)
        for col in ["키워드(국문)", "키워드(외국어)", "키워드(영문)"]
    )

    if title_match and keyword_match:
        return "both"
    elif title_match:
        return "title"
    elif keyword_match:
        return "keyword"
    return None


def _is_relevant_subject(subject_area: str) -> bool:
    """주제분야가 무역/경제 관련인지 확인"""
    if not subject_area:
        return False
    subject_lower = subject_area.lower()
    return any(pattern in subject_lower for pattern in RELEVANT_SUBJECT_PATTERNS)


def import_from_csv(conn, csv_path: str = CSV_PATH):
    """CSV에서 관련 논문을 필터링하여 DB에 저장"""
    df = load_csv(csv_path)

    # 검색 대상 컬럼을 하나의 텍스트로 합침 (빠른 사전 필터링용)
    search_cols = [
        "논문명(국문)", "논문명(외국어)", "논문명(영어)",
        "키워드(국문)", "키워드(외국어)", "키워드(영문)",
    ]
    df["_search_text"] = df[search_cols].apply(
        lambda row: " ".join(str(v) for v in row), axis=1
    ).str.lower()

    total_new = 0
    total_dup = 0
    total_filtered = 0

    for keyword in SEARCH_KEYWORDS:
        logger.info(f"키워드 검색 중: '{keyword}'")
        is_ambiguous = keyword in AMBIGUOUS_KEYWORDS

        # 사전 필터링: 해당 키워드를 포함하는 행만 추출
        mask = df["_search_text"].str.contains(re.escape(keyword.lower()), na=False)
        candidates = df[mask]

        new_count = 0
        dup_count = 0
        filtered_count = 0

        for _, row in candidates.iterrows():
            # 모호한 약자 키워드는 주제분야 필터 적용
            if is_ambiguous:
                subject = str(row.get("주제분야", ""))
                if not _is_relevant_subject(subject):
                    filtered_count += 1
                    continue

            match_field = search_keyword_in_row(row, keyword)
            if match_field is None:
                continue

            paper = _row_to_dict(row)
            is_new = insert_paper(conn, paper, keyword, match_field)
            if is_new:
                new_count += 1
            else:
                dup_count += 1

        log_search(conn, keyword, new_count + dup_count, "csv")
        filtered_msg = f", {filtered_count}건 분야필터" if filtered_count else ""
        logger.info(
            f"  '{keyword}': {len(candidates)}건 후보 → {new_count}건 신규, {dup_count}건 중복{filtered_msg}"
        )

        total_new += new_count
        total_dup += dup_count
        total_filtered += filtered_count

    logger.info(f"CSV 임포트 완료: 신규 {total_new}건, 중복 {total_dup}건, 분야필터 {total_filtered}건")
    return total_new, total_dup
