# Orchestrated TDD

TDD orchestration with agent-driven red-green-refactor loops and event-based test coordination. A test-writer agent creates failing tests, an implementation agent makes them pass, and a refactorer cleans up.

## Quick Start

```bash
pip install -e .
orchestrated-tdd demo
orchestrated-tdd demo --format json
orchestrated-tdd run --test-name "add_test" --test-code "assert add(2,3)==5" --impl-code "def add(a,b): return a+b"
```

## Architecture

```mermaid
graph TD
    A[Test Case] --> B[RED Phase]
    B --> C[Run Test - Expect FAIL]
    C --> D[GREEN Phase]
    D --> E[Write Implementation]
    E --> F[Run Test - Expect PASS]
    F --> G{Pass?}
    G -->|No| E
    G -->|Yes| H[REFACTOR Phase]
    H --> I[Clean Up Code]
    I --> J[Run Test - Verify PASS]
    J --> K[Cycle Complete]
    K --> L[Next Test Case]
```

## Usage

```python
from orchestrated_tdd.core import TDDOrchestrator, TestCase

orch = TDDOrchestrator()
tc = TestCase(name="add_test", code="assert add(2,3)==5", expected_behavior="2+3=5")

orch.red_phase(tc)           # Write failing test
orch.green_phase(impl_code)  # Make it pass
orch.refactor_phase(clean)   # Clean up

print(orch.format_report())
```

## Part of Agentic Development Series

Post 57 of "Agentic Development: 21 Lessons from 8,481 AI Coding Sessions" by Nick Krzemienski.
