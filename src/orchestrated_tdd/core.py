"""Orchestrated TDD — Agent-driven red-green-refactor loops with event coordination.

Implements the TDD orchestration pattern where a test-writer agent creates
failing tests, an implementation agent makes them pass, and a refactorer
cleans up. All coordinated through an event bus with phase enforcement.
"""

from __future__ import annotations

import json
import time
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional


class TDDPhase(Enum):
    RED = "red"
    GREEN = "green"
    REFACTOR = "refactor"
    VERIFY = "verify"


class TestResult(Enum):
    PASS = "pass"
    FAIL = "fail"
    ERROR = "error"
    SKIP = "skip"


class EventType(Enum):
    TEST_WRITTEN = "test_written"
    TEST_RUN = "test_run"
    TEST_PASSED = "test_passed"
    TEST_FAILED = "test_failed"
    IMPLEMENTATION_WRITTEN = "implementation_written"
    REFACTOR_APPLIED = "refactor_applied"
    CYCLE_COMPLETE = "cycle_complete"
    CYCLE_FAILED = "cycle_failed"
    PHASE_TRANSITION = "phase_transition"


@dataclass(frozen=True)
class TDDEvent:
    event_type: EventType
    phase: TDDPhase
    timestamp: str
    data: dict[str, Any] = None

    def __post_init__(self):
        if self.data is None:
            object.__setattr__(self, "data", {})

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type.value,
            "phase": self.phase.value,
            "timestamp": self.timestamp,
            "data": self.data,
        }


@dataclass(frozen=True)
class TestCase:
    name: str
    code: str
    expected_behavior: str
    category: str = "unit"
    boundary_type: Optional[str] = None

    @property
    def test_id(self) -> str:
        slug = "".join(c if c.isalnum() else "_" for c in self.name.lower())
        return f"test_{slug}"


@dataclass(frozen=True)
class TestRunResult:
    test_case: TestCase
    result: TestResult
    output: str = ""
    error_message: str = ""
    duration_ms: float = 0.0
    timestamp: str = ""

    def to_dict(self) -> dict:
        return {
            "test_name": self.test_case.name,
            "result": self.result.value,
            "duration_ms": round(self.duration_ms, 2),
            "error_message": self.error_message,
        }


@dataclass(frozen=True)
class TDDCycle:
    cycle_number: int
    test_case: TestCase
    phase: TDDPhase
    events: tuple[TDDEvent, ...] = ()
    red_result: Optional[TestRunResult] = None
    green_result: Optional[TestRunResult] = None
    refactor_result: Optional[TestRunResult] = None

    @property
    def is_complete(self) -> bool:
        return self.phase == TDDPhase.VERIFY and self.green_result is not None

    @property
    def passed(self) -> bool:
        return (
            self.green_result is not None
            and self.green_result.result == TestResult.PASS
        )

    def to_dict(self) -> dict:
        return {
            "cycle_number": self.cycle_number,
            "test_name": self.test_case.name,
            "phase": self.phase.value,
            "is_complete": self.is_complete,
            "passed": self.passed,
            "events": [e.to_dict() for e in self.events],
        }


class EventBus:
    """Simple event bus for TDD orchestration events."""

    def __init__(self):
        self._listeners: dict[EventType, list[Callable[[TDDEvent], None]]] = {}
        self._history: list[TDDEvent] = []

    def subscribe(self, event_type: EventType, listener: Callable[[TDDEvent], None]) -> None:
        if event_type not in self._listeners:
            self._listeners[event_type] = []
        self._listeners[event_type].append(listener)

    def emit(self, event: TDDEvent) -> None:
        self._history.append(event)
        for listener in self._listeners.get(event.event_type, []):
            listener(event)

    @property
    def history(self) -> tuple[TDDEvent, ...]:
        return tuple(self._history)


class TestRunner:
    """Executes test code and captures results."""

    def __init__(self, working_dir: Optional[str] = None):
        self._working_dir = Path(working_dir) if working_dir else Path(tempfile.mkdtemp())
        self._working_dir.mkdir(parents=True, exist_ok=True)

    @property
    def working_dir(self) -> Path:
        return self._working_dir

    def run_test(self, test_case: TestCase, implementation_code: str = "") -> TestRunResult:
        """Run a test case against implementation code."""
        test_file = self._working_dir / f"{test_case.test_id}.py"
        impl_file = self._working_dir / "implementation.py"

        if implementation_code:
            impl_file.write_text(implementation_code, encoding="utf-8")

        full_test = f"import sys\nsys.path.insert(0, '{self._working_dir}')\n"
        if implementation_code:
            full_test += "from implementation import *\n"
        full_test += test_case.code

        test_file.write_text(full_test, encoding="utf-8")

        start = time.monotonic()
        try:
            result = subprocess.run(
                ["python3", str(test_file)],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(self._working_dir),
            )
            duration = (time.monotonic() - start) * 1000

            if result.returncode == 0:
                return TestRunResult(
                    test_case=test_case,
                    result=TestResult.PASS,
                    output=result.stdout,
                    duration_ms=duration,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
            else:
                return TestRunResult(
                    test_case=test_case,
                    result=TestResult.FAIL,
                    output=result.stdout,
                    error_message=result.stderr,
                    duration_ms=duration,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
        except subprocess.TimeoutExpired:
            return TestRunResult(
                test_case=test_case,
                result=TestResult.ERROR,
                error_message="Test timed out after 30 seconds",
                duration_ms=30000,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        except Exception as exc:
            return TestRunResult(
                test_case=test_case,
                result=TestResult.ERROR,
                error_message=str(exc),
                duration_ms=(time.monotonic() - start) * 1000,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )


class TDDOrchestrator:
    """Orchestrates the full TDD loop with event-driven phase transitions."""

    def __init__(self, working_dir: Optional[str] = None, max_green_attempts: int = 3):
        self._runner = TestRunner(working_dir)
        self._bus = EventBus()
        self._cycles: list[TDDCycle] = []
        self._max_green_attempts = max_green_attempts
        self._implementation_code = ""

    @property
    def event_bus(self) -> EventBus:
        return self._bus

    @property
    def cycles(self) -> tuple[TDDCycle, ...]:
        return tuple(self._cycles)

    @property
    def working_dir(self) -> Path:
        return self._runner.working_dir

    @property
    def pass_count(self) -> int:
        return sum(1 for c in self._cycles if c.passed)

    @property
    def fail_count(self) -> int:
        return sum(1 for c in self._cycles if c.is_complete and not c.passed)

    def red_phase(self, test_case: TestCase) -> TDDCycle:
        """RED: Write a failing test and verify it fails."""
        cycle = TDDCycle(
            cycle_number=len(self._cycles) + 1,
            test_case=test_case,
            phase=TDDPhase.RED,
        )

        self._bus.emit(TDDEvent(
            EventType.TEST_WRITTEN, TDDPhase.RED,
            datetime.now(timezone.utc).isoformat(),
            {"test_name": test_case.name},
        ))

        result = self._runner.run_test(test_case, self._implementation_code)

        self._bus.emit(TDDEvent(
            EventType.TEST_RUN, TDDPhase.RED,
            datetime.now(timezone.utc).isoformat(),
            {"result": result.result.value, "test_name": test_case.name},
        ))

        if result.result == TestResult.PASS:
            self._bus.emit(TDDEvent(
                EventType.TEST_PASSED, TDDPhase.RED,
                datetime.now(timezone.utc).isoformat(),
                {"message": "Test passed during RED phase — test may be trivial or implementation already exists"},
            ))

        cycle = TDDCycle(
            cycle_number=cycle.cycle_number,
            test_case=test_case,
            phase=TDDPhase.GREEN,
            events=self._bus.history[-2:],
            red_result=result,
        )
        self._cycles.append(cycle)
        return cycle

    def green_phase(self, implementation_code: str) -> TDDCycle:
        """GREEN: Provide implementation that should make the test pass."""
        if not self._cycles:
            raise RuntimeError("No active cycle — call red_phase first")

        current = self._cycles[-1]
        self._implementation_code = implementation_code

        self._bus.emit(TDDEvent(
            EventType.IMPLEMENTATION_WRITTEN, TDDPhase.GREEN,
            datetime.now(timezone.utc).isoformat(),
            {"code_length": len(implementation_code)},
        ))

        result = self._runner.run_test(current.test_case, implementation_code)

        event_type = EventType.TEST_PASSED if result.result == TestResult.PASS else EventType.TEST_FAILED
        self._bus.emit(TDDEvent(
            event_type, TDDPhase.GREEN,
            datetime.now(timezone.utc).isoformat(),
            result.to_dict(),
        ))

        updated = TDDCycle(
            cycle_number=current.cycle_number,
            test_case=current.test_case,
            phase=TDDPhase.REFACTOR if result.result == TestResult.PASS else TDDPhase.GREEN,
            events=current.events + tuple(self._bus.history[-2:]),
            red_result=current.red_result,
            green_result=result,
        )
        self._cycles[-1] = updated
        return updated

    def refactor_phase(self, refactored_code: str) -> TDDCycle:
        """REFACTOR: Clean up implementation while keeping tests green."""
        if not self._cycles:
            raise RuntimeError("No active cycle")

        current = self._cycles[-1]
        self._implementation_code = refactored_code

        self._bus.emit(TDDEvent(
            EventType.REFACTOR_APPLIED, TDDPhase.REFACTOR,
            datetime.now(timezone.utc).isoformat(),
            {"code_length": len(refactored_code)},
        ))

        result = self._runner.run_test(current.test_case, refactored_code)
        passed = result.result == TestResult.PASS

        event_type = EventType.CYCLE_COMPLETE if passed else EventType.CYCLE_FAILED
        self._bus.emit(TDDEvent(
            event_type, TDDPhase.VERIFY,
            datetime.now(timezone.utc).isoformat(),
            {"passed": passed},
        ))

        updated = TDDCycle(
            cycle_number=current.cycle_number,
            test_case=current.test_case,
            phase=TDDPhase.VERIFY,
            events=current.events + tuple(self._bus.history[-2:]),
            red_result=current.red_result,
            green_result=result,
            refactor_result=result,
        )
        self._cycles[-1] = updated
        return updated

    def run_all_tests(self) -> list[TestRunResult]:
        """Run all test cases from completed cycles against current implementation."""
        results = []
        for cycle in self._cycles:
            r = self._runner.run_test(cycle.test_case, self._implementation_code)
            results.append(r)
        return results

    def get_report(self) -> dict[str, Any]:
        """Generate a full TDD session report."""
        return {
            "total_cycles": len(self._cycles),
            "passed": self.pass_count,
            "failed": self.fail_count,
            "cycles": [c.to_dict() for c in self._cycles],
            "total_events": len(self._bus.history),
        }

    def format_report(self) -> str:
        """Format report as human-readable text."""
        lines = []
        lines.append("=" * 50)
        lines.append("  TDD ORCHESTRATION REPORT")
        lines.append("=" * 50)
        lines.append(f"  Cycles: {len(self._cycles)}")
        lines.append(f"  Passed: {self.pass_count}")
        lines.append(f"  Failed: {self.fail_count}")
        lines.append("")

        for cycle in self._cycles:
            icon = "[PASS]" if cycle.passed else "[FAIL]" if cycle.is_complete else "[....]"
            lines.append(f"  {icon} Cycle {cycle.cycle_number}: {cycle.test_case.name}")
            lines.append(f"    Category: {cycle.test_case.category}")
            if cycle.test_case.boundary_type:
                lines.append(f"    Boundary: {cycle.test_case.boundary_type}")
            if cycle.red_result:
                lines.append(f"    Red:   {cycle.red_result.result.value} ({cycle.red_result.duration_ms:.0f}ms)")
            if cycle.green_result:
                lines.append(f"    Green: {cycle.green_result.result.value} ({cycle.green_result.duration_ms:.0f}ms)")
            if cycle.refactor_result:
                lines.append(f"    Refactor: {cycle.refactor_result.result.value} ({cycle.refactor_result.duration_ms:.0f}ms)")
            lines.append("")

        lines.append("=" * 50)
        return "\n".join(lines)


def create_sample_test_suite() -> list[TestCase]:
    """Create sample test cases for a calculator module."""
    return [
        TestCase(
            name="add_two_positive_numbers",
            code="assert add(2, 3) == 5, f'Expected 5, got {add(2, 3)}'",
            expected_behavior="2 + 3 = 5",
            category="basic_arithmetic",
        ),
        TestCase(
            name="add_negative_numbers",
            code="assert add(-1, -1) == -2, f'Expected -2, got {add(-1, -1)}'",
            expected_behavior="-1 + -1 = -2",
            category="basic_arithmetic",
            boundary_type="negative",
        ),
        TestCase(
            name="divide_by_zero_raises",
            code="try:\n    divide(1, 0)\n    assert False, 'Should have raised'\nexcept ZeroDivisionError:\n    pass",
            expected_behavior="Division by zero raises ZeroDivisionError",
            category="error_handling",
            boundary_type="zero_division",
        ),
        TestCase(
            name="multiply_large_numbers",
            code="assert multiply(10**15, 10**15) == 10**30",
            expected_behavior="Large number multiplication",
            category="boundary",
            boundary_type="large_numbers",
        ),
        TestCase(
            name="float_precision",
            code="result = add(0.1, 0.2)\nassert abs(result - 0.3) < 1e-9, f'Float precision: {result}'",
            expected_behavior="0.1 + 0.2 ≈ 0.3",
            category="boundary",
            boundary_type="float_precision",
        ),
    ]
