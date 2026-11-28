"""Behavioral regressions for the legacy timeout decorator and its fallback."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from rabbitmirror.error_recovery import with_timeout
from rabbitmirror.exceptions import CustomTimeoutError


def test_fractional_timer_restores_previous_handler():
    previous_handler = Mock()
    with (
        patch("signal.signal", return_value=previous_handler) as mock_signal,
        patch("signal.setitimer", create=True) as mock_timer,
        patch("signal.ITIMER_REAL", 0, create=True),
        patch("signal.SIGALRM", 14, create=True),
    ):

        @with_timeout(0.01)
        def fast_function():
            return "completed"

        assert fast_function() == "completed"
        mock_timer.assert_any_call(0, 0.01)
        mock_timer.assert_any_call(0, 0)
        mock_signal.assert_called_with(14, previous_handler)


def test_function_exception_cancels_timer_and_is_preserved():
    original_error = ValueError("operation failed")
    previous_handler = Mock()
    with (
        patch("signal.signal", return_value=previous_handler) as mock_signal,
        patch("signal.setitimer", create=True) as mock_timer,
        patch("signal.ITIMER_REAL", 0, create=True),
        patch("signal.SIGALRM", 14, create=True),
    ):

        @with_timeout(0.01)
        def failing_function():
            raise original_error

        with pytest.raises(ValueError) as error:
            failing_function()
        assert error.value is original_error
        mock_timer.assert_called_with(0, 0)
        mock_signal.assert_called_with(14, previous_handler)


def test_missing_signal_capability_uses_thread_timeout():
    with patch("rabbitmirror.error_recovery.signal", SimpleNamespace()):

        @with_timeout(0.01)
        def slow_function():
            time.sleep(0.05)

        with pytest.raises(CustomTimeoutError) as error:
            slow_function()
        assert error.value.error_code == "OPERATION_TIMEOUT"


def test_worker_thread_timeout_does_not_install_signal_handlers():
    @with_timeout(0.01)
    def slow_function():
        time.sleep(0.05)

    with patch("signal.signal") as mock_signal:
        with ThreadPoolExecutor(max_workers=1) as executor:
            with pytest.raises(CustomTimeoutError):
                executor.submit(slow_function).result(timeout=1)
        mock_signal.assert_not_called()


@pytest.mark.parametrize("worker_thread", [False, True])
def test_zero_timeout_runs_in_calling_thread(worker_thread):
    @with_timeout(0)
    def operation():
        time.sleep(0.01)
        return threading.get_ident()

    def invoke():
        calling_thread = threading.get_ident()
        return calling_thread, operation()

    if worker_thread:
        with ThreadPoolExecutor(max_workers=1) as executor:
            caller, worker = executor.submit(invoke).result(timeout=1)
    else:
        caller, worker = invoke()
    assert caller == worker


def test_negative_timeout_rejected():
    @with_timeout(-0.01)
    def operation():
        return "should not run"

    with pytest.raises(ValueError, match="non-negative"):
        operation()


def test_timeout_decorator_preserves_metadata_and_return_value():
    @with_timeout(1)
    def documented_function():
        """Documented operation."""
        return "result"

    assert documented_function() == "result"
    assert documented_function.__name__ == "documented_function"
    assert documented_function.__doc__ == "Documented operation."
    assert documented_function.__wrapped__() == "result"
