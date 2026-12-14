"""Apply parsed vocabulary entries to the database."""

from __future__ import annotations

from database.db import Database
from utils.vocab_import import (
    VocabImportReport,
    format_import_report,
    parse_vocab_bulk_text,
    should_try_offline_import,
)


def apply_vocab_import(db: Database, text: str) -> tuple[VocabImportReport, list[str], str]:
    """Parse text and upsert all entries. Returns (report, parse_errors, message)."""
    parsed = parse_vocab_bulk_text(text)
    report = VocabImportReport()

    for entry in parsed.entries:
        try:
            existed_id = db.find_vocabulary_id(entry.kanji, entry.category)
            if existed_id is not None:
                db.update_vocabulary(
                    existed_id,
                    entry.kanji,
                    entry.reading,
                    entry.meaning_zh,
                    entry.example_ja,
                    entry.category,
                )
                report.updated += 1
                report.vocab_ids.append(existed_id)
            else:
                vid = db.add_vocabulary(
                    entry.kanji,
                    entry.reading,
                    entry.meaning_zh,
                    entry.example_ja,
                    entry.category,
                )
                report.added += 1
                report.vocab_ids.append(vid)
        except (ValueError, Exception) as e:
            report.failed += 1
            report.error_lines.append(f"{entry.kanji}：{e}")

    message = format_import_report(report, parsed.errors)
    return report, parsed.errors, message


def try_offline_vocab_import(db: Database, text: str) -> tuple[bool, str]:
    """
    If text looks like a bulk import, parse and save.
    Returns (handled, message). handled=True means caller should skip API.
    """
    if not should_try_offline_import(text):
        return False, ""

    report, parse_errors, message = apply_vocab_import(db, text)

    if report.added + report.updated > 0:
        return True, message
    if parse_errors or report.error_lines:
        return True, message
    return False, ""