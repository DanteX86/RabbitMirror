"""Integration tests for RabbitMirror's SQLAlchemy persistence APIs."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from unittest.mock import patch

import pytest
from redis.exceptions import RedisError
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from rabbitmirror.database import session as database
from rabbitmirror.database.cache import CacheManager
from rabbitmirror.database.config import DatabaseConfig
from rabbitmirror.database.models import (
    AnalysisResult,
    CacheEntry,
    DataRetentionPolicy,
    YouTubeAnalysis,
)
from rabbitmirror.database.retention import RetentionManager
from rabbitmirror.database.session import (
    DatabaseHealthCheck,
    cleanup_database,
    db_session,
    db_transaction,
    get_db_session,
    get_engine,
    init_database,
    reset_database,
)
from rabbitmirror.exceptions import DatabaseError


@pytest.fixture(autouse=True)
def isolated_database_state(monkeypatch):
    """Do not dispose, reset, or reuse a database initialized by other code."""
    monkeypatch.setattr(database, "_engine", None)
    monkeypatch.setattr(database, "_session_factory", None)
    try:
        yield
    finally:
        cleanup_database()


@pytest.fixture
def db_config(tmp_path):
    """Every test gets its own file; never use the ambient database URL."""
    return DatabaseConfig(database_url=f"sqlite:///{tmp_path / 'rabbitmirror.db'}")


@pytest.fixture
def initialized_db(db_config):
    init_database(db_config)
    return db_config


@pytest.fixture
def cache(initialized_db):
    """Exercise the real database fallback without contacting Redis."""
    with patch(
        "rabbitmirror.database.cache.redis.from_url",
        side_effect=RedisError("Redis unavailable in this integration test"),
    ):
        manager = CacheManager(initialized_db)
        assert manager.redis_available is False
        yield manager


@pytest.fixture
def sample_analysis_data():
    return {
        "filename": "test_history.html",
        "analysis_type": "cluster",
        "status": "completed",
        "data_points": 100,
        "processing_time": 5230,
        "results": {
            "trends": {"trend1": "value1", "trend2": "value2"},
            "clusters": {"cluster1": [1, 2, 3], "cluster2": [4, 5, 6]},
            "patterns": {"pattern1": 0.75, "pattern2": 0.85},
        },
        "analysis_metadata": {
            "memory_usage": 1024000,
            "timestamp": "2023-12-15T14:30:45",
        },
    }


EXPECTED_TABLES = {
    "youtube_analyses",
    "analysis_results",
    "cache_entries",
    "data_retention_policies",
    "sessions",
    "audit_logs",
}


def save_analysis(fields):
    """Persist through the supported ORM and return the generated UUID."""
    with db_session() as session:
        record = YouTubeAnalysis(**fields)
        session.add(record)
        session.flush()
        return record.id


@pytest.mark.integration
@pytest.mark.database
class TestDatabaseIntegration:
    def test_database_initialization(self, initialized_db, tmp_path):
        assert (tmp_path / "rabbitmirror.db").is_file()
        engine = get_engine()
        assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES
        assert DatabaseHealthCheck.check_connection() is True

    def test_analysis_data_persistence(self, initialized_db, sample_analysis_data):
        analysis_id = save_analysis(sample_analysis_data)
        # A new session must load the committed data from storage.
        with db_session() as session:
            record = session.get(YouTubeAnalysis, analysis_id)
            assert record is not None
            for field, expected in sample_analysis_data.items():
                assert getattr(record, field) == expected
            assert record.get_results() == sample_analysis_data["results"]
            assert record.created_at is not None

    def test_cache_integration(self, cache):
        value = {"result": [1, 2], "valid": True}
        assert cache.set("analysis", value, ttl=3600, namespace="lab")
        assert cache.set("analysis", {"other": True}, namespace="other")
        assert cache.exists("analysis", namespace="lab")
        assert cache.get("analysis", namespace="lab") == value

        with db_session() as session:
            entry = session.scalars(
                select(CacheEntry).where(CacheEntry.namespace == "lab")
            ).one()
            assert entry.data_type == "json"
            assert entry.ttl == 3600
            assert entry.hit_count == 1

        assert cache.set("analysis", {"updated": True}, namespace="lab")
        assert cache.get("analysis", namespace="lab") == {"updated": True}
        assert cache.clear_namespace("lab") == 1
        assert not cache.exists("analysis", namespace="lab")
        assert cache.get("analysis", namespace="other") == {"other": True}
        assert cache.delete("analysis", namespace="other")
        assert cache.get_stats()["database_entries"] == 0

    def test_retention_manager_integration(self, initialized_db, sample_analysis_data):
        now = datetime.now(timezone.utc)
        # The current retention policy targets AnalysisResult, not YouTubeAnalysis.
        with db_session() as session:
            session.add_all(
                [
                    AnalysisResult(
                        analysis_type="cluster",
                        results={"label": label},
                        expires_at=expiry,
                    )
                    for label, expiry in [
                        ("old", now - timedelta(days=60)),
                        ("recent_expiry", now - timedelta(days=1)),
                        ("future", now + timedelta(days=1)),
                        ("no_expiry", None),
                    ]
                ]
            )
        unrelated_id = save_analysis(
            dict(sample_analysis_data, expires_at=now - timedelta(days=60))
        )

        RetentionManager().create_default_policies()
        RetentionManager().create_default_policies()
        # Policies are loaded at construction; reload after creating defaults.
        manager = RetentionManager()
        with db_session() as session:
            assert session.query(DataRetentionPolicy).count() == 4
        assert manager.get_retention_stats()["analysis_results"] == {
            "total": 4,
            "expired": 2,
            "active": 2,
        }
        assert manager.run_cleanup("analysis_results_cleanup") == {
            "analysis_results_cleanup": 1
        }
        with db_session() as session:
            remaining = session.scalars(select(AnalysisResult)).all()
            assert {row.results["label"] for row in remaining} == {
                "recent_expiry",
                "future",
                "no_expiry",
            }
            assert session.get(YouTubeAnalysis, unrelated_id) is not None

    def test_concurrent_database_reads(self, initialized_db, sample_analysis_data):
        # Exercise independent read sessions across threads, not writes.
        ids = [
            save_analysis(dict(sample_analysis_data, filename=f"concurrent_{i}.html"))
            for i in range(5)
        ]
        barrier = Barrier(len(ids))

        def read_analysis(analysis_id):
            barrier.wait(timeout=10)
            names = set()
            for _ in range(50):
                with db_session() as session:
                    names.add(session.get(YouTubeAnalysis, analysis_id).filename)
            return names

        with ThreadPoolExecutor(max_workers=len(ids)) as executor:
            names = list(executor.map(read_analysis, ids))
        assert names == [{f"concurrent_{i}.html"} for i in range(5)]

    def test_file_database_sessions_do_not_share_a_connection(self, initialized_db):
        with db_session() as first, db_session() as second:
            connections = [
                session.connection().connection.dbapi_connection
                for session in (first, second)
            ]
        assert connections[0] is not connections[1]

    @pytest.mark.parametrize(
        "url",
        [
            "sqlite://",
            "sqlite:///:memory:",
            "sqlite:///file:shared?mode=memory&uri=true",
        ],
    )
    def test_memory_database_is_shared_between_sessions(
        self, url, sample_analysis_data
    ):
        init_database(DatabaseConfig(database_url=url))
        assert isinstance(get_engine().pool, StaticPool)
        analysis_id = save_analysis(sample_analysis_data)
        with db_session() as session:
            assert session.get(YouTubeAnalysis, analysis_id) is not None

    def test_database_transaction_integrity(self, initialized_db, sample_analysis_data):
        # Both public context managers should commit and roll back real writes.
        for context in (db_session, db_transaction):
            with context() as session:
                record = YouTubeAnalysis(**sample_analysis_data)
                session.add(record)
                session.flush()
                committed_id = record.id
            with db_session() as session:
                assert session.get(YouTubeAnalysis, committed_id) is not None

            with pytest.raises(RuntimeError, match="abort transaction"):
                with context() as session:
                    record = YouTubeAnalysis(**sample_analysis_data)
                    session.add(record)
                    session.flush()
                    rolled_back_id = record.id
                    raise RuntimeError("abort transaction")
            with db_session() as session:
                assert session.get(YouTubeAnalysis, rolled_back_id) is None
                assert session.get(YouTubeAnalysis, committed_id) is not None

        # A real constraint violation during commit also leaves the API usable.
        with pytest.raises(IntegrityError):
            with db_session() as session:
                session.add(YouTubeAnalysis(analysis_type="cluster"))
        with db_session() as session:
            assert session.query(YouTubeAnalysis).count() == 2

    def test_database_reopen_preserves_data(self, initialized_db, sample_analysis_data):
        # Reopening is supported; no RabbitMirror backup/restore API exists.
        analysis_id = save_analysis(sample_analysis_data)
        cleanup_database()
        init_database(initialized_db)
        with db_session() as session:
            record = session.get(YouTubeAnalysis, analysis_id)
            assert record is not None
            assert record.get_results() == sample_analysis_data["results"]

    def test_schema_initialization_is_idempotent(
        self, initialized_db, sample_analysis_data
    ):
        # create_all is schema initialization, not an Alembic migration.
        analysis_id = save_analysis(sample_analysis_data)
        cleanup_database()
        init_database(initialized_db)
        assert set(inspect(get_engine()).get_table_names()) == EXPECTED_TABLES
        with db_session() as session:
            assert session.query(YouTubeAnalysis).count() == 1
            assert session.get(YouTubeAnalysis, analysis_id) is not None

    def test_database_large_payload_round_trip(
        self, initialized_db, sample_analysis_data
    ):
        # Verify complete persistence, without environment-dependent timing limits.
        large_results = {
            "trends": {f"trend_{i}": f"value_{i}" for i in range(1000)},
            "clusters": {f"cluster_{i}": list(range(i, i + 10)) for i in range(100)},
            "patterns": {f"pattern_{i}": 0.5 + (i % 100) / 200 for i in range(500)},
        }
        analysis_id = save_analysis(
            dict(sample_analysis_data, results=large_results, data_points=10000)
        )
        with db_session() as session:
            record = session.get(YouTubeAnalysis, analysis_id)
            assert record.data_points == 10000
            assert record.get_results() == large_results

    def test_database_error_handling(self, db_config, tmp_path):
        corrupted = tmp_path / "corrupted.db"
        corrupted.write_bytes(b"not a SQLite database" * 100)
        with pytest.raises(DatabaseError) as error:
            init_database(DatabaseConfig(database_url=f"sqlite:///{corrupted}"))
        assert error.value.error_code == "DATABASE_INIT_FAILED"
        assert DatabaseHealthCheck.check_connection() is False

        cleanup_database()
        init_database(db_config)
        assert DatabaseHealthCheck.check_connection() is True

    def test_config_database_integration(self, db_config, monkeypatch):
        # DatabaseConfig, not ConfigManager, controls the database session API.
        monkeypatch.setenv("DATABASE_URL", db_config.database_url)
        monkeypatch.setenv("CACHE_TTL", "120")
        monkeypatch.setenv("DATABASE_POOL_SIZE", "3")
        # Remove unrelated settings inherited from a developer's environment.
        for name in (
            "DATABASE_ECHO",
            "DATABASE_MAX_OVERFLOW",
            "DATABASE_POOL_TIMEOUT",
            "DATABASE_POOL_RECYCLE",
            "SESSION_LIFETIME",
            "CLEANUP_INTERVAL",
        ):
            monkeypatch.delenv(name, raising=False)
        config = DatabaseConfig.from_environment()
        assert config.cache_ttl == 120
        assert config.pool_size == 3
        init_database(config)
        assert str(get_engine().url) == db_config.database_url
        assert DatabaseHealthCheck.check_connection() is True

    def test_database_indexing_and_queries(self, initialized_db, sample_analysis_data):
        for i in range(10):
            save_analysis(
                dict(
                    sample_analysis_data,
                    filename=f"query_{i}.html",
                    data_points=100 + i * 10,
                    created_at=datetime(2023, 12, 15 + i, tzinfo=timezone.utc),
                )
            )
        indexes = inspect(get_engine()).get_indexes("youtube_analyses")
        assert ["filename"] in [index["column_names"] for index in indexes]
        assert ["created_at"] in [index["column_names"] for index in indexes]
        with db_session() as session:
            statement = (
                select(YouTubeAnalysis.filename)
                .where(
                    YouTubeAnalysis.created_at >= datetime(2023, 12, 17),
                    YouTubeAnalysis.created_at < datetime(2023, 12, 23),
                    YouTubeAnalysis.data_points >= 150,
                )
                .order_by(YouTubeAnalysis.created_at)
            )
            assert session.scalars(statement).all() == [
                "query_5.html",
                "query_6.html",
                "query_7.html",
            ]

    def test_database_reset_and_maintenance(self, initialized_db, sample_analysis_data):
        analysis_id = save_analysis(sample_analysis_data)
        RetentionManager().create_default_policies()
        reset_database()  # The fixture guarantees this is a disposable database.
        assert set(inspect(get_engine()).get_table_names()) == EXPECTED_TABLES
        with db_session() as session:
            assert session.get(YouTubeAnalysis, analysis_id) is None
            assert session.query(DataRetentionPolicy).count() == 0
            assert session.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
        assert save_analysis(sample_analysis_data) != analysis_id

    def test_database_session_lifecycle(self, initialized_db):
        engine = get_engine()
        assert not isinstance(engine.pool, StaticPool)
        with get_db_session() as first, get_db_session() as second:
            assert first is not second
            assert first.get_bind() is second.get_bind() is engine
            assert first.execute(text("SELECT 1")).scalar_one() == 1
            assert second.execute(text("SELECT 1")).scalar_one() == 1

        cleanup_database()
        assert get_engine() is None
        with pytest.raises(DatabaseError) as error:
            get_db_session()
        assert error.value.error_code == "DATABASE_NOT_INITIALIZED"

    def test_cache_expiration_and_invalid_payload(self, cache):
        # Tests real cache expiry/JSON handling, not unsupported encryption.
        assert cache.set("active", {"kept": True})
        assert not cache.set("active", object())
        assert cache.set("expired-read", {"stale": True}, ttl=-60)
        assert cache.set("expired-cleanup", {"stale": True}, ttl=-60)
        assert cache.get("expired-read") is None
        assert cache.cleanup_expired() == 1
        assert not cache.exists("expired-cleanup")
        assert cache.get("active") == {"kept": True}
        with db_session() as session:
            assert session.scalars(select(CacheEntry.cache_key)).all() == ["active"]
