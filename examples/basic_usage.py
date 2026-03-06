"""Basic usage of Orchestrated TDD."""

from orchestrated_tdd.core import TDDOrchestrator, TestCase

# Create orchestrator
orch = TDDOrchestrator()

# Define implementation
calculator_impl = """
def add(a, b):
    return a + b

def subtract(a, b):
    return a - b

def multiply(a, b):
    return a * b

def divide(a, b):
    if b == 0:
        raise ZeroDivisionError("Cannot divide by zero")
    return a / b
"""

# TDD Cycle 1: Basic addition
print("=== Cycle 1: Addition ===")
tc1 = TestCase(name="add_basics", code="assert add(2, 3) == 5\nassert add(-1, 1) == 0", expected_behavior="Basic addition")
orch.red_phase(tc1)
cycle1 = orch.green_phase(calculator_impl)
print(f"  Result: {'PASS' if cycle1.passed else 'FAIL'}")

# TDD Cycle 2: Division by zero
print("\n=== Cycle 2: Division by Zero ===")
tc2 = TestCase(
    name="divide_by_zero",
    code="try:\n    divide(10, 0)\n    assert False, 'Should raise'\nexcept ZeroDivisionError:\n    pass",
    expected_behavior="Raises ZeroDivisionError",
    boundary_type="error_handling",
)
orch.red_phase(tc2)
cycle2 = orch.green_phase(calculator_impl)
print(f"  Result: {'PASS' if cycle2.passed else 'FAIL'}")

# TDD Cycle 3: Float precision
print("\n=== Cycle 3: Float Precision ===")
tc3 = TestCase(
    name="float_precision",
    code="result = add(0.1, 0.2)\nassert abs(result - 0.3) < 1e-9, f'Got {result}'",
    expected_behavior="0.1 + 0.2 approximately equals 0.3",
    boundary_type="float_precision",
)
orch.red_phase(tc3)
cycle3 = orch.green_phase(calculator_impl)
print(f"  Result: {'PASS' if cycle3.passed else 'FAIL'}")

# Full report
print(orch.format_report())

# Run all tests as regression suite
print("Regression Suite:")
for r in orch.run_all_tests():
    print(f"  [{r.result.value.upper()}] {r.test_case.name} ({r.duration_ms:.0f}ms)")
