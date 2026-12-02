import csv
from collections.abc import Iterator
from io import StringIO

from sqlalchemy.orm import Session

CSV_COLUMNS = (
    "id", "project_id", "title", "status", "created_at", "updated_at",
    "attempt_count", "last_run_id", "last_run_status",
)
FORMULA_PREFIXES = ("=", "+", "-", "@", "＝", "＋", "－", "＠")
BATCH_SIZE = 500


def spreadsheet_text(title: str) -> str:
    if title.startswith(("\t", "\r", "\n")) or title.lstrip().startswith(FORMULA_PREFIXES):
        return "'" + title
    return title


def stream_task_csv(bind, query) -> Iterator[str]:
    with Session(bind) as session:
        result = session.execute(query.execution_options(yield_per=BATCH_SIZE)).mappings()
        with StringIO(newline="") as output:
            writer = csv.writer(output)
            writer.writerow(CSV_COLUMNS)
            yield "\ufeff" + output.getvalue()
            for batch in result.partitions(BATCH_SIZE):
                output.seek(0)
                output.truncate(0)
                for task in batch:
                    writer.writerow((
                        task["id"], task["project_id"], spreadsheet_text(task["title"]),
                        task["status"], task["created_at"].isoformat(), task["updated_at"].isoformat(),
                        task["attempt_count"], task["last_run_id"], task["last_run_status"],
                    ))
                yield output.getvalue()
