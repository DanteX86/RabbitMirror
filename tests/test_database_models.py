"""Exercise the real SQLAlchemy mappings without an external database service."""

import pickle
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import pytest
from redis.exceptions import RedisError
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DatabaseSession

from rabbitmirror.database.cache import CacheManager
from rabbitmirror.database.config import DatabaseConfig
from rabbitmirror.database.models import (
    AnalysisResult,
    AuditLog,
    Base,
    CacheEntry,
    DataRetentionPolicy,
    Session,
    YouTubeAnalysis,
)
from rabbitmirror.database.retention import RetentionManager
from rabbitmirror.exceptions import RetentionError


@pytest.fixture
def database():
    """Use actual SQLite storage so descriptor and persistence bugs are visible."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with DatabaseSession(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def cache(database, monkeypatch):
    @contextmanager
    def session_context():
        yield database

    monkeypatch.setattr("rabbitmirror.database.cache.db_session", session_context)
    with patch("rabbitmirror.database.cache.redis.from_url", side_effect=RedisError):
        yield CacheManager(DatabaseConfig(database_url="sqlite://"))


def test_models_round_trip_defaults_and_json(database):
    analysis = YouTubeAnalysis(filename="history.html", analysis_type="cluster")
    analysis.set_results({"groups": [1, 2], "count": 2})
    policy = DataRetentionPolicy(
        name="cleanup",
        target_table="analysis_results",
        target_column="expires_at",
        retention_days=30,
    )
    cache = CacheEntry(
        cache_key="groups",
        data=b'{"count": 2}',
        ttl=60,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
    )
    records = [
        analysis,
        policy,
        cache,
        Session(session_key="test", expires_at=datetime.now(timezone.utc)),
        AnalysisResult(analysis_type="cluster", results={"groups": [1, 2]}),
        AuditLog(action="analysis", details={"file": "history.html"}),
    ]
    database.add_all(records)
    database.commit()
    for record in records:
        database.refresh(record)
        assert isinstance(record.id, uuid.UUID)
        assert isinstance(record.created_at, datetime)
        assert isinstance(record.updated_at, datetime)

    assert analysis.status == "pending"
    assert analysis.file_hash is None
    assert analysis.file_size is None
    assert analysis.get_results() == {"groups": [1, 2], "count": 2}
    assert analysis.is_expired() is False
    assert policy.is_active is True
    assert policy.run_count == 0
    assert policy.last_run is None
    assert cache.namespace == "default"
    assert cache.data_type == "json"
    assert cache.data == b'{"count": 2}'
    assert cache.hit_count == 0

    cache.increment_hit_count()
    analysis.set_results({"count": 3})
    database.commit()
    database.refresh(cache)
    database.refresh(analysis)
    assert cache.hit_count == 1
    assert isinstance(cache.last_accessed, datetime)
    assert analysis.get_results() == {"count": 3}


def test_cache_namespace_uniqueness_remains_enforced(database):
    expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    database.add_all(
        [
            CacheEntry(
                cache_key="same", namespace="first", ttl=60, expires_at=expires_at
            ),
            CacheEntry(
                cache_key="same", namespace="second", ttl=60, expires_at=expires_at
            ),
        ]
    )
    database.commit()
    database.add(
        CacheEntry(
            cache_key="same",
            namespace="first",
            ttl=60,
            expires_at=expires_at,
        )
    )
    with pytest.raises(IntegrityError):
        database.commit()
    database.rollback()


def test_optional_database_columns_remain_nullable(database):
    inspector = inspect(database.bind)
    for table, names in {
        "youtube_analyses": ["file_hash", "file_size", "results", "expires_at"],
        "cache_entries": ["data", "last_accessed"],
        "sessions": ["user_id", "last_accessed"],
        "data_retention_policies": ["description", "last_run", "next_run"],
        "analysis_results": ["results", "analysis_metadata", "expires_at"],
        "audit_logs": ["resource", "user_id", "details", "ip_address"],
    }.items():
        columns = {column["name"]: column for column in inspector.get_columns(table)}
        assert all(columns[name]["nullable"] for name in names)
        assert columns["id"]["nullable"] is False
        assert columns["created_at"]["nullable"] is False
        assert columns["updated_at"]["nullable"] is False


@pytest.mark.parametrize("expired", [False, True])
@pytest.mark.parametrize(
    "model, fields",
    [
        (YouTubeAnalysis, {"filename": "history.html", "analysis_type": "cluster"}),
        (AnalysisResult, {"analysis_type": "cluster"}),
        (CacheEntry, {"cache_key": "probe", "ttl": 60}),
        (Session, {"session_key": "probe"}),
    ],
)
def test_expiration_works_after_sqlite_round_trip(database, model, fields, expired):
    delta = timedelta(days=-1 if expired else 1)
    record = model(expires_at=datetime.now(timezone.utc) + delta, **fields)
    database.add(record)
    database.commit()
    database.refresh(record)

    # SQLite returns a naive value even for DateTime(timezone=True).
    assert record.expires_at.tzinfo is None
    assert record.is_expired() is expired


def test_expiration_respects_an_explicit_non_utc_offset():
    eastern_offset = timezone(timedelta(hours=-5))
    record = AnalysisResult(
        analysis_type="cluster",
        expires_at=datetime.now(eastern_offset) + timedelta(hours=1),
    )
    assert record.is_expired() is False


def test_generic_retention_returns_actual_deleted_count(database):
    cutoff = datetime.now(timezone.utc)
    database.add_all(
        [
            Session(session_key="expired", expires_at=cutoff - timedelta(days=1)),
            Session(session_key="active", expires_at=cutoff + timedelta(days=1)),
        ]
    )
    database.commit()
    policy = DataRetentionPolicy(
        name="sessions",
        target_table="sessions",
        target_column="expires_at",
        retention_days=1,
    )
    manager = RetentionManager.__new__(RetentionManager)
    assert manager._generic_cleanup(database, policy, cutoff) == 1
    database.commit()
    assert database.scalars(select(Session.session_key)).all() == ["active"]
    assert manager._generic_cleanup(database, policy, cutoff) == 0


@pytest.mark.parametrize(
    "field, value",
    [
        ("target_table", "sessions; DROP TABLE cache_entries"),
        ("target_column", "expires_at OR 1=1"),
    ],
)
def test_retention_rejects_non_allowlisted_identifiers(database, field, value):
    database.add(Session(session_key="keep", expires_at=datetime.now(timezone.utc)))
    database.commit()
    policy = DataRetentionPolicy(
        name="probe",
        target_table="sessions",
        target_column="expires_at",
        retention_days=1,
    )
    setattr(policy, field, value)
    manager = RetentionManager.__new__(RetentionManager)
    with pytest.raises(RetentionError):
        manager._generic_cleanup(database, policy, datetime.now(timezone.utc))
    assert database.scalars(select(Session.session_key)).all() == ["keep"]
    assert "cache_entries" in inspect(database.bind).get_table_names()


def test_json_cache_round_trip_and_replacement(cache):
    value = {"groups": [1, 2], "label": "research", "valid": True}
    assert cache.set("analysis", value, namespace="lab") is True
    assert cache.exists("analysis", namespace="lab") is True
    assert cache.get("analysis", namespace="lab") == value
    assert cache.set("analysis", {"groups": [3]}, namespace="lab") is True
    assert cache.get("analysis", namespace="lab") == {"groups": [3]}


def test_non_json_cache_write_fails_without_replacing_existing_value(cache):
    assert cache.set("analysis", {"count": 2}) is True
    assert cache.set("analysis", object()) is False
    assert cache.get("analysis") == {"count": 2}


def _executable_cache_callback():
    raise AssertionError("A cache payload must never execute Python code")


class _ExecutableCachePayload:
    def __reduce__(self):
        return (_executable_cache_callback, ())


@pytest.mark.parametrize("backend", ["redis", "database"])
def test_legacy_pickle_is_a_cache_miss_without_code_execution(cache, database, backend):
    payload = pickle.dumps(_ExecutableCachePayload())
    if backend == "redis":
        cache.redis_client = Mock()
        cache.redis_client.get.return_value = payload.hex()
        cache.redis_available = True
    else:
        database.add(
            CacheEntry(
                cache_key="legacy",
                namespace="default",
                data=payload,
                data_type="pickle",
                ttl=60,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            )
        )
        database.commit()

    with patch(f"{__name__}._executable_cache_callback") as callback:
        assert cache.get("legacy") is None
        assert cache.exists("legacy") is False
        callback.assert_not_called()

    # A recomputed JSON value can replace the old entry safely.
    if backend == "redis":
        cache.redis_available = False
    assert cache.set("legacy", {"recomputed": True}) is True
    assert cache.get("legacy") == {"recomputed": True}


def test_unavailable_redis_uses_database_fallback():
    with patch("rabbitmirror.database.cache.redis.from_url", side_effect=RedisError):
        manager = CacheManager(DatabaseConfig(database_url="sqlite://"))
    assert manager.redis_available is False
    assert manager.redis_client is None
    with patch.object(manager, "_get_from_db", return_value={"count": 2}) as get:
        assert manager.get("key", namespace="research") == {"count": 2}
    get.assert_called_once_with("key", "research")


def test_redis_failure_falls_back_after_successful_connection():
    with patch("rabbitmirror.database.cache.redis.from_url") as connect:
        client = connect.return_value
        manager = CacheManager(DatabaseConfig(database_url="sqlite://"))
    client.ping.assert_called_once_with()
    assert manager.redis_available is True
    client.get.side_effect = RedisError("connection lost")
    with patch.object(manager, "_get_from_db", return_value="backup"):
        assert manager.get("key") == "backup"
    assert manager.redis_available is False


def test_clear_namespace_handles_sync_redis_responses_and_preserves_other_keys(cache):
    assert cache.set("stored", {"count": 1}, namespace="lab")
    assert cache.set("other", {"count": 2}, namespace="other")
    client = Mock()
    client.keys.return_value = [
        "rabbitmirror:lab:stored",
        "rabbitmirror:lab:redis-only",
    ]
    client.delete.return_value = 2
    cache.redis_client = client
    cache.redis_available = True

    assert cache.clear_namespace("lab") == 3
    client.keys.assert_called_once_with("rabbitmirror:lab:*")
    client.delete.assert_called_once_with(
        "rabbitmirror:lab:stored", "rabbitmirror:lab:redis-only"
    )
    assert not cache._exists_in_db("stored", "lab")
    assert cache._exists_in_db("other", "other")


@pytest.mark.parametrize("bad_command", ["keys", "delete"])
def test_unexpected_redis_cleanup_response_still_cleans_database(cache, bad_command):
    assert cache.set("stored", {"count": 1}, namespace="lab")
    client = Mock()
    client.keys.return_value = ["rabbitmirror:lab:stored"]
    client.delete.return_value = 1
    getattr(client, bad_command).return_value = object()
    cache.redis_client = client
    cache.redis_available = True

    assert cache.clear_namespace("lab") == 1
    assert cache.redis_available is False
    assert not cache._exists_in_db("stored", "lab")
    if bad_command == "keys":
        client.delete.assert_not_called()


def test_cache_stats_accept_sync_redis_info_and_count_database_entries(cache):
    assert cache.set("stored", {"count": 1})
    client = Mock()
    client.info.return_value = {
        "used_memory_human": "1M",
        "total_connections_received": 2,
        "keyspace_hits": 7,
        "keyspace_misses": 3,
    }
    cache.redis_client = client
    cache.redis_available = True

    assert cache.get_stats() == {
        "redis_available": True,
        "redis_info": {
            "used_memory": "1M",
            "total_connections": 2,
            "keyspace_hits": 7,
            "keyspace_misses": 3,
        },
        "database_entries": 1,
    }


def test_unexpected_redis_info_preserves_database_statistics(cache):
    assert cache.set("stored", {"count": 1})
    client = Mock()
    client.info.return_value = object()
    cache.redis_client = client
    cache.redis_available = True

    assert cache.get_stats() == {
        "redis_available": False,
        "redis_info": {},
        "database_entries": 1,
    }
