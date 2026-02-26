import argparse
import logging
import sys

from config import DB_PATH, KCI_API_KEY, LOG_FILE, LOG_LEVEL, SEARCH_KEYWORDS
from csv_importer import import_from_csv
from database import get_paper_count, get_summary, get_unfetched_papers, init_db, update_paper_detail
from kci_api import KCIApiError, KCIAuthError, enrich_paper_detail, search_all_pages

logger = logging.getLogger("kci_archiver")


def setup_logging():
    root_logger = logging.getLogger("kci_archiver")
    root_logger.setLevel(getattr(logging, LOG_LEVEL))

    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fh.setLevel(logging.DEBUG)

    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    fh.setFormatter(fmt)
    ch.setFormatter(fmt)

    root_logger.addHandler(fh)
    root_logger.addHandler(ch)


def phase1_csv(conn):
    """Phase 1: CSV에서 관련 논문 필터링 및 DB 저장"""
    logger.info("=" * 60)
    logger.info("Phase 1: CSV 기반 논문 필터링")
    logger.info("=" * 60)

    new_count, dup_count = import_from_csv(conn)
    total = get_paper_count(conn)
    logger.info(f"Phase 1 완료: 총 {total}건의 고유 논문 저장")
    return total


def phase2_api(conn):
    """Phase 2: KCI API로 상세 정보 보강"""
    if not KCI_API_KEY:
        logger.warning("KCI_API_KEY가 설정되지 않았습니다.")
        logger.warning("환경변수 KCI_API_KEY를 설정하거나 config.py를 수정하세요.")
        logger.warning("API 키 발급: https://open.kci.go.kr")
        return

    logger.info("=" * 60)
    logger.info("Phase 2: KCI API 상세 정보 보강")
    logger.info("=" * 60)

    # Phase 2-1: API에서 추가 논문 검색
    logger.info("Phase 2-1: API 키워드 검색으로 추가 논문 탐색")
    for keyword in SEARCH_KEYWORDS:
        try:
            papers = search_all_pages(KCI_API_KEY, keyword)
            logger.info(f"  '{keyword}': API에서 {len(papers)}건 조회")
            # TODO: API 결과를 DB에 추가 (CSV에 없는 논문)
        except KCIAuthError as e:
            logger.error(f"인증 오류: {e}")
            logger.error("API 키를 확인하세요.")
            return
        except KCIApiError as e:
            logger.warning(f"  '{keyword}' 검색 실패: {e}")
            continue

    # Phase 2-2: 기존 논문의 상세 정보 보강
    logger.info("Phase 2-2: 기존 논문 상세 정보 보강")
    unfetched = get_unfetched_papers(conn)
    logger.info(f"상세 정보 미확보 논문: {len(unfetched)}건")

    for i, paper in enumerate(unfetched):
        if not paper.get("article_id"):
            continue
        try:
            detail = enrich_paper_detail(KCI_API_KEY, paper["article_id"])
            if detail:
                update_paper_detail(conn, paper["id"], detail)
            if (i + 1) % 50 == 0:
                logger.info(f"  진행: {i + 1}/{len(unfetched)}")
        except KCIAuthError as e:
            logger.error(f"인증 오류: {e}")
            return
        except KCIApiError as e:
            logger.warning(f"  {paper.get('article_id')} 상세 조회 실패: {e}")
            continue


def print_summary(conn):
    """결과 요약 출력"""
    summary = get_summary(conn)
    logger.info("=" * 60)
    logger.info("아카이빙 결과 요약")
    logger.info("=" * 60)
    logger.info(f"총 논문 수: {summary['total']}건")
    logger.info(f"상세 정보 확보: {summary['detailed']}건")

    if summary["by_keyword"]:
        logger.info("")
        logger.info("키워드별 매칭 수:")
        for keyword, count in summary["by_keyword"]:
            logger.info(f"  {keyword}: {count}건")

    if summary["by_year"]:
        logger.info("")
        logger.info("발행년도별 분포:")
        for year, count in summary["by_year"]:
            logger.info(f"  {year}: {count}건")


def main():
    parser = argparse.ArgumentParser(description="KCI 논문 아카이빙 시스템")
    parser.add_argument("--csv-only", action="store_true", help="Phase 1만 실행 (CSV 필터링)")
    parser.add_argument("--api-only", action="store_true", help="Phase 2만 실행 (API 보강)")
    args = parser.parse_args()

    setup_logging()
    logger.info("KCI 논문 아카이빙 시작")

    conn = init_db(DB_PATH)

    try:
        if args.api_only:
            phase2_api(conn)
        elif args.csv_only:
            phase1_csv(conn)
        else:
            phase1_csv(conn)
            phase2_api(conn)

        print_summary(conn)
    finally:
        conn.close()

    logger.info("완료!")


if __name__ == "__main__":
    main()
