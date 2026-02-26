import logging
import math
import time
import xml.etree.ElementTree as ET

import requests

from config import (
    DETAIL_REQUEST_DELAY,
    DISPLAY_COUNT,
    KCI_API_BASE_URL,
    KCI_API_KEY,
    MAX_RETRIES,
    REQUEST_DELAY,
    RETRY_BACKOFF,
)

logger = logging.getLogger("kci_archiver")


class KCIApiError(Exception):
    pass


class KCIAuthError(KCIApiError):
    pass


def _get_text(parent: ET.Element, tag: str) -> str:
    el = parent.find(tag)
    return (el.text or "").strip() if el is not None else ""


def _make_request(params: dict) -> ET.Element:
    """KCI API 호출 + 재시도 로직"""
    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.get(
                KCI_API_BASE_URL, params=params, timeout=30
            )
            resp.raise_for_status()
            resp.encoding = "utf-8"
            root = ET.fromstring(resp.content)

            # 에러 체크 (응답 텍스트에서)
            raw = resp.text
            if "등록되지 않은 key" in raw:
                raise KCIAuthError("등록되지 않은 key입니다")
            if "사용기간이 종료" in raw:
                raise KCIAuthError("사용기간이 종료되었습니다")
            if "필수 요청 파라미터가 없음" in raw:
                raise KCIApiError("필수 요청 파라미터가 없음")

            return root

        except KCIAuthError:
            raise
        except requests.exceptions.Timeout:
            logger.warning(f"Timeout (attempt {attempt + 1}/{MAX_RETRIES})")
        except requests.exceptions.ConnectionError:
            logger.warning(f"Connection error (attempt {attempt + 1}/{MAX_RETRIES})")
        except requests.exceptions.HTTPError as e:
            if e.response is not None and e.response.status_code == 429:
                wait = RETRY_BACKOFF ** (attempt + 2)
                logger.warning(f"Rate limited. Waiting {wait}s")
                time.sleep(wait)
            elif e.response is not None and e.response.status_code >= 500:
                logger.warning(f"Server error {e.response.status_code}")
            else:
                raise KCIApiError(f"HTTP error: {e}")
        except ET.ParseError as e:
            logger.warning(f"XML parse error: {e}")

        if attempt < MAX_RETRIES - 1:
            time.sleep(RETRY_BACKOFF ** attempt)

    raise KCIApiError("Max retries exceeded")


def parse_article_search(root: ET.Element) -> tuple[int, list[dict]]:
    """articleSearch XML 응답 파싱 → (총건수, 논문리스트)"""
    total_el = root.find(".//outputData/result/total")
    total = int(total_el.text) if total_el is not None and total_el.text else 0

    papers = []
    for record in root.findall(".//outputData/record"):
        paper = {}

        # journalInfo
        ji = record.find("journalInfo")
        if ji is not None:
            paper["journal_name"] = _get_text(ji, "journal-name")
            paper["publisher_name"] = _get_text(ji, "publisher-name")
            paper["pub_year"] = _get_text(ji, "pub-year")
            paper["pub_month"] = _get_text(ji, "pub-mon")
            paper["volume"] = _get_text(ji, "volume")
            paper["issue"] = _get_text(ji, "issue")

        # articleInfo
        ai = record.find("articleInfo")
        if ai is not None:
            paper["article_id"] = ai.get("article-id", "")
            paper["article_categories"] = _get_text(ai, "article-categories")

            # 제목
            for title_el in ai.findall(".//title-group/article-title"):
                lang = title_el.get("lang", "")
                text = (title_el.text or "").strip()
                if lang == "original":
                    paper["title_original"] = text
                elif lang == "english":
                    paper["title_english"] = text
                elif lang == "foreign":
                    paper["title_foreign"] = text

            # 저자
            authors = []
            for author_el in ai.findall(".//author-group/author"):
                authors.append({
                    "name": (author_el.text or "").strip(),
                    "name_eng": author_el.get("english", ""),
                    "orc_id": author_el.get("orc-id", ""),
                })
            paper["authors"] = authors

            # 초록
            for abs_el in ai.findall(".//abstract-group/abstract"):
                lang = abs_el.get("lang", "")
                text = (abs_el.text or "").strip()
                if lang == "original":
                    paper["abstract_original"] = text
                elif lang == "english":
                    paper["abstract_english"] = text

            # 기타 필드
            paper["doi"] = _get_text(ai, "doi")
            paper["uci"] = _get_text(ai, "uci")
            paper["url"] = _get_text(ai, "url")
            paper["orte_open_yn"] = _get_text(ai, "orte-open-yn")
            paper["verified"] = _get_text(ai, "verified")
            paper["fpage"] = _get_text(ai, "fpage")
            paper["lpage"] = _get_text(ai, "lpage")

            # 인용수
            cc = ai.find("citation-count")
            if cc is not None:
                paper["citation_count_total"] = int(cc.text or "0")
                paper["citation_count_kci"] = int(cc.get("kci", "0"))
                paper["citation_count_wos"] = int(cc.get("wos", "0"))

            # FWCI
            fwci_el = ai.find("fwci")
            if fwci_el is not None:
                try:
                    paper["fwci"] = float(fwci_el.text) if fwci_el.text else None
                except ValueError:
                    paper["fwci"] = None
                paper["fwci_date"] = fwci_el.get("create-dt", "")

        papers.append(paper)

    return total, papers


def parse_article_detail(root: ET.Element) -> dict:
    """articleDetail XML 응답 파싱"""
    detail = {}
    record = root.find(".//outputData/record")
    if record is None:
        return detail

    # journalInfo
    ji = record.find("journalInfo")
    if ji is not None:
        detail["journal_id"] = ji.get("journal-id", "")
        detail["issn"] = _get_text(ji, "issn")
        detail["kci_registration"] = _get_text(ji, "kci-registration")

    # articleInfo
    ai = record.find("articleInfo")
    if ai is not None:
        detail["article_id"] = ai.get("article-id", "")
        detail["article_language"] = _get_text(ai, "article-language")

        # 초록
        for abs_el in ai.findall("abstract"):
            lang = abs_el.get("lang", "")
            text = (abs_el.text or "").strip()
            if lang == "original":
                detail["abstract_korean"] = text
            elif lang == "english":
                detail["abstract_english"] = text

        # 키워드
        keywords = []
        for kw_el in ai.findall(".//keyword-group/keyword"):
            if kw_el.text:
                keywords.append(kw_el.text.strip())
        detail["keywords"] = keywords

        detail["doi"] = _get_text(ai, "doi")
        detail["url"] = _get_text(ai, "url")

        cc = ai.find("citation-count")
        if cc is not None:
            detail["citation_count_kci"] = int(cc.get("kci", "0"))
            detail["citation_count_wos"] = int(cc.get("wos", "0"))

    return detail


def search_articles(api_key: str, title: str, page: int = 1,
                    display_count: int = DISPLAY_COUNT) -> tuple[int, list[dict]]:
    """articleSearch API 호출"""
    params = {
        "apiCode": "articleSearch",
        "key": api_key,
        "title": title,
        "page": page,
        "displayCount": display_count,
    }
    root = _make_request(params)
    return parse_article_search(root)


def get_article_detail(api_key: str, article_id: str) -> dict:
    """articleDetail API 호출"""
    params = {
        "apiCode": "articleDetail",
        "key": api_key,
        "id": article_id,
    }
    root = _make_request(params)
    return parse_article_detail(root)


def search_all_pages(api_key: str, keyword: str, max_pages: int = 100) -> list[dict]:
    """키워드로 전체 페이지 검색"""
    all_papers = []
    total, papers = search_articles(api_key, keyword, page=1)
    all_papers.extend(papers)

    if total == 0:
        return all_papers

    total_pages = min(math.ceil(total / DISPLAY_COUNT), max_pages)
    logger.info(f"  API 검색 '{keyword}': {total}건, {total_pages}페이지")

    for page in range(2, total_pages + 1):
        time.sleep(REQUEST_DELAY)
        _, papers = search_articles(api_key, keyword, page=page)
        all_papers.extend(papers)

    return all_papers


def enrich_paper_detail(api_key: str, article_id: str) -> dict:
    """논문 상세 정보 조회 (rate limiting 포함)"""
    time.sleep(DETAIL_REQUEST_DELAY)
    return get_article_detail(api_key, article_id)
