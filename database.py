import json
import sqlite3
from datetime import datetime

from config import DB_PATH


def init_db(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS papers (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            title_korean         TEXT,
            title_foreign        TEXT,
            title_english        TEXT,
            author               TEXT,
            co_authors           TEXT,
            journal_korean       TEXT,
            journal_foreign      TEXT,
            issn                 TEXT,
            publisher_korean     TEXT,
            publisher_english    TEXT,
            registration_type    TEXT,
            foreign_registration TEXT,
            pub_year             TEXT,
            data_date            TEXT,
            volume               TEXT,
            issue                TEXT,
            fpage                TEXT,
            lpage                TEXT,
            keywords_korean      TEXT,
            keywords_foreign     TEXT,
            keywords_english     TEXT,
            subject_area         TEXT,
            matched_keywords     TEXT,
            match_field          TEXT,
            article_id           TEXT,
            abstract_korean      TEXT,
            abstract_english     TEXT,
            doi                  TEXT,
            url                  TEXT,
            citation_count_kci   INTEGER,
            citation_count_wos   INTEGER,
            fwci                 REAL,
            detail_fetched       INTEGER DEFAULT 0,
            created_at           TEXT DEFAULT (datetime('now','localtime')),
            updated_at           TEXT DEFAULT (datetime('now','localtime'))
        );

        CREATE TABLE IF NOT EXISTS search_log (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            keyword         TEXT NOT NULL,
            total_matched   INTEGER,
            source          TEXT,
            completed_at    TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_papers_pub_year ON papers(pub_year);
        CREATE INDEX IF NOT EXISTS idx_papers_journal ON papers(journal_korean);
        CREATE INDEX IF NOT EXISTS idx_papers_detail ON papers(detail_fetched);
        CREATE INDEX IF NOT EXISTS idx_papers_article_id ON papers(article_id);
    """)
    conn.commit()
    return conn


def _make_dedup_key(row: dict) -> str:
    """논문 중복 판별 키: 제목(국문) + 저자 + 발행년 + 학술지"""
    title = (row.get("title_korean") or "").strip()
    author = (row.get("author") or "").strip()
    year = (row.get("pub_year") or "").strip()
    journal = (row.get("journal_korean") or "").strip()
    return f"{title}|{author}|{year}|{journal}"


def find_existing_paper(conn: sqlite3.Connection, row: dict) -> dict | None:
    """제목+저자+발행년+학술지로 기존 논문 검색"""
    cursor = conn.execute(
        """SELECT id, matched_keywords, match_field FROM papers
           WHERE title_korean = ? AND author = ? AND pub_year = ? AND journal_korean = ?""",
        (
            (row.get("title_korean") or "").strip(),
            (row.get("author") or "").strip(),
            (row.get("pub_year") or "").strip(),
            (row.get("journal_korean") or "").strip(),
        ),
    )
    result = cursor.fetchone()
    return dict(result) if result else None


def insert_paper(conn: sqlite3.Connection, paper: dict, search_keyword: str, match_field: str) -> bool:
    """논문 삽입. 중복이면 matched_keywords만 업데이트. 새 삽입이면 True 반환."""
    existing = find_existing_paper(conn, paper)

    if existing:
        # 기존 논문 - matched_keywords에 키워드 추가
        kw_list = json.loads(existing["matched_keywords"]) if existing["matched_keywords"] else []
        if search_keyword not in kw_list:
            kw_list.append(search_keyword)
            # match_field도 병합
            old_field = existing["match_field"] or ""
            if match_field not in old_field:
                new_field = "both" if old_field and old_field != match_field else match_field
            else:
                new_field = old_field
            conn.execute(
                """UPDATE papers SET matched_keywords = ?, match_field = ?,
                   updated_at = datetime('now','localtime') WHERE id = ?""",
                (json.dumps(kw_list, ensure_ascii=False), new_field, existing["id"]),
            )
            conn.commit()
        return False

    # 새 논문 삽입
    conn.execute(
        """INSERT INTO papers (
            title_korean, title_foreign, title_english,
            author, co_authors,
            journal_korean, journal_foreign, issn,
            publisher_korean, publisher_english,
            registration_type, foreign_registration,
            pub_year, data_date, volume, issue, fpage, lpage,
            keywords_korean, keywords_foreign, keywords_english,
            subject_area, matched_keywords, match_field
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            paper.get("title_korean", ""),
            paper.get("title_foreign", ""),
            paper.get("title_english", ""),
            paper.get("author", ""),
            paper.get("co_authors", ""),
            paper.get("journal_korean", ""),
            paper.get("journal_foreign", ""),
            paper.get("issn", ""),
            paper.get("publisher_korean", ""),
            paper.get("publisher_english", ""),
            paper.get("registration_type", ""),
            paper.get("foreign_registration", ""),
            paper.get("pub_year", ""),
            paper.get("data_date", ""),
            paper.get("volume", ""),
            paper.get("issue", ""),
            paper.get("fpage", ""),
            paper.get("lpage", ""),
            paper.get("keywords_korean", ""),
            paper.get("keywords_foreign", ""),
            paper.get("keywords_english", ""),
            paper.get("subject_area", ""),
            json.dumps([search_keyword], ensure_ascii=False),
            match_field,
        ),
    )
    conn.commit()
    return True


def update_paper_detail(conn: sqlite3.Connection, paper_id: int, detail: dict):
    """API에서 가져온 상세 정보로 논문 업데이트"""
    conn.execute(
        """UPDATE papers SET
            article_id = ?, abstract_korean = ?, abstract_english = ?,
            doi = ?, url = ?,
            citation_count_kci = ?, citation_count_wos = ?, fwci = ?,
            detail_fetched = 1, updated_at = datetime('now','localtime')
           WHERE id = ?""",
        (
            detail.get("article_id", ""),
            detail.get("abstract_korean", ""),
            detail.get("abstract_english", ""),
            detail.get("doi", ""),
            detail.get("url", ""),
            detail.get("citation_count_kci"),
            detail.get("citation_count_wos"),
            detail.get("fwci"),
            paper_id,
        ),
    )
    conn.commit()


def get_unfetched_papers(conn: sqlite3.Connection) -> list[dict]:
    """detail_fetched=0인 논문 목록 반환"""
    cursor = conn.execute(
        "SELECT id, title_korean, title_english, author, pub_year FROM papers WHERE detail_fetched = 0"
    )
    return [dict(row) for row in cursor.fetchall()]


def log_search(conn: sqlite3.Connection, keyword: str, total_matched: int, source: str):
    """검색 로그 기록"""
    conn.execute(
        "INSERT INTO search_log (keyword, total_matched, source, completed_at) VALUES (?, ?, ?, ?)",
        (keyword, total_matched, source, datetime.now().isoformat()),
    )
    conn.commit()


def get_paper_count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]


def get_summary(conn: sqlite3.Connection) -> dict:
    """DB 요약 통계 반환"""
    total = get_paper_count(conn)
    detailed = conn.execute("SELECT COUNT(*) FROM papers WHERE detail_fetched=1").fetchone()[0]

    by_year = conn.execute(
        "SELECT pub_year, COUNT(*) as cnt FROM papers GROUP BY pub_year ORDER BY pub_year"
    ).fetchall()

    by_keyword = conn.execute(
        "SELECT keyword, total_matched FROM search_log WHERE source='csv' ORDER BY total_matched DESC"
    ).fetchall()

    return {
        "total": total,
        "detailed": detailed,
        "by_year": [(r["pub_year"], r["cnt"]) for r in by_year],
        "by_keyword": [(r["keyword"], r["total_matched"]) for r in by_keyword],
    }
