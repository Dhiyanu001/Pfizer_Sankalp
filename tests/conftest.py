"""Every test gets an empty claims store and audit log, so a developer's own data/claims_store.jsonl
never changes a test result and tests never write to it.

Postgres (agent/pg.py) is tested only against a throwaway database in TEST_DATABASE_URL, whose name must
contain "test":
- tests/test_postgres.py runs whenever TEST_DATABASE_URL is set;
- CLAIMS_TEST_BACKEND=postgres reruns every store and audit test on that database instead of the files,
  e.g. CLAIMS_TEST_BACKEND=postgres TEST_DATABASE_URL=... pytest -q tests/test_intake.py tests/test_api.py
  tests/test_qa_fixes.py tests/test_check_set.py"""
import os

import pytest

from agent import audit, store

PG_RUN = os.getenv("CLAIMS_TEST_BACKEND") == "postgres"
FILE_ONLY = {"test_d03_half_written_registration_is_never_served",  # writes a half line into the JSONL file
             "test_decision_is_recorded"}                           # asserts the JSONL file exists


def test_database_url() -> str | None:
    url = os.getenv("TEST_DATABASE_URL")
    if url and "test" not in url.rsplit("/", 1)[-1].split("?")[0]:
        raise RuntimeError("TEST_DATABASE_URL must name a throwaway database with 'test' in its name")
    return url


test_database_url.__test__ = False  # a helper, not a test


def empty_test_database(monkeypatch):
    """Point the store and audit log at the test database, emptied. Only ever TEST_DATABASE_URL."""
    from agent import pg
    url = test_database_url()
    monkeypatch.setenv("DATABASE_URL", url)
    with pg.connect() as conn, conn.transaction():
        conn.execute("TRUNCATE claim_events, audit_log RESTART IDENTITY")  # test database only
    store._CACHE.clear()


def pytest_collection_modifyitems(config, items):
    if PG_RUN:
        if not test_database_url():
            raise pytest.UsageError("CLAIMS_TEST_BACKEND=postgres needs TEST_DATABASE_URL")
        for item in items:
            if item.originalname in FILE_ONLY:
                item.add_marker(pytest.mark.skip(reason="about the JSONL file itself"))


@pytest.fixture(autouse=True)
def _isolated_files(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)  # tests use the files; the Postgres tests opt in
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.setattr(store, "PATH", tmp_path / "claims_store.jsonl")
    monkeypatch.setattr(audit, "LOG", tmp_path / "audit_log.jsonl")
    if PG_RUN:
        empty_test_database(monkeypatch)


@pytest.fixture
def pg_db(monkeypatch):
    """The test database, emptied, as the store and audit log (tests/test_postgres.py)."""
    if not test_database_url():
        pytest.skip("set TEST_DATABASE_URL to a throwaway Postgres database")
    empty_test_database(monkeypatch)
