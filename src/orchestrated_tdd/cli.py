"""CLI for Orchestrated TDD."""

from __future__ import annotations

import argparse
import json

from .core import TDDOrchestrator, TestCase, create_sample_test_suite


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="orchestrated-tdd",
        description="TDD orchestration with agent-driven red-green-refactor loops",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # demo
    dp = subparsers.add_parser("demo", help="Run a demo TDD session with a calculator")
    dp.add_argument("--format", choices=["text", "json"], default="text")

    # run
    rp = subparsers.add_parser("run", help="Run TDD cycle with custom test and implementation")
    rp.add_argument("--test-name", required=True, help="Test name")
    rp.add_argument("--test-code", required=True, help="Test assertion code")
    rp.add_argument("--impl-code", required=True, help="Implementation code")
    rp.add_argument("--working-dir", help="Working directory for test execution")

    args = parser.parse_args()

    if args.command == "demo":
        orch = TDDOrchestrator()
        impl = "def add(a, b): return a + b\ndef multiply(a, b): return a * b\ndef divide(a, b):\n    if b == 0: raise ZeroDivisionError('division by zero')\n    return a / b\n"

        for tc in create_sample_test_suite():
            orch.red_phase(tc)
            orch.green_phase(impl)

        if args.format == "json":
            print(json.dumps(orch.get_report(), indent=2))
        else:
            print(orch.format_report())
            print(f"\nRegression suite: {orch.pass_count} passing, {orch.fail_count} failing")
            results = orch.run_all_tests()
            for r in results:
                icon = "PASS" if r.result.value == "pass" else "FAIL"
                print(f"  [{icon}] {r.test_case.name}")

    elif args.command == "run":
        orch = TDDOrchestrator(working_dir=args.working_dir)
        tc = TestCase(name=args.test_name, code=args.test_code, expected_behavior="Custom test")
        orch.red_phase(tc)
        cycle = orch.green_phase(args.impl_code)
        print(f"Result: {'PASS' if cycle.passed else 'FAIL'}")
        if cycle.green_result and cycle.green_result.error_message:
            print(f"Error: {cycle.green_result.error_message}")


if __name__ == "__main__":
    main()
