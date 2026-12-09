
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from memory import ModelMediatedMemory


def test_m2_operations():

    task = {"id": "controlled_operations_test"}

    candidate = {
        "key": "check_command",
        "text": "The project has a check runner.",
        "source": "run_command",
        "step": 1
    }

    results = {}

    with TemporaryDirectory() as directory:

        store = Path(directory)
        memory = ModelMediatedMemory(store_dir=store)

        # 1. ADD
        memory.apply_operation(
            {
                "operation": "ADD",
                "target_id": None,
                "text": "Use the old check command.",
                "reason": "Initial repository convention"
            },
            candidate,
            task,
            set()
        )

        assert len(memory.entries) == 1

        entry_id = memory.entries[0]["id"]

        results["ADD"] = "PASS"

        # 2. UPDATE
        memory.apply_operation(
            {
                "operation": "UPDATE",
                "target_id": entry_id,
                "text": "Use the new check command.",
                "reason": "Repository convention changed"
            },
            candidate,
            task,
            {entry_id}
        )

        assert len(memory.entries) == 1

        assert (
            memory.entries[0]["text"]
            == "Use the new check command."
        )

        results["UPDATE"] = "PASS"

        # 3. NOOP
        memory.apply_operation(
            {
                "operation": "NOOP",
                "target_id": entry_id,
                "text": "",
                "reason": "Information already known"
            },
            candidate,
            task,
            {entry_id}
        )

        assert len(memory.entries) == 1

        assert (
            memory.entries[0]["text"]
            == "Use the new check command."
        )

        results["NOOP"] = "PASS"

        # 4. DELETE
        memory.apply_operation(
            {
                "operation": "DELETE",
                "target_id": entry_id,
                "text": "",
                "reason": "Convention no longer valid"
            },
            candidate,
            task,
            {entry_id}
        )

        assert len(memory.entries) == 0

        results["DELETE"] = "PASS"

        results["operation_counts"] = dict(
            memory.operations
        )

        results["final_entries"] = len(
            memory.entries
        )

    output_file = (
        Path(__file__).parent
        / "results"
        / "controlled_m2_operations.json"
    )

    output_file.parent.mkdir(
        parents=True, exist_ok=True
    )

    output_file.write_text(
        json.dumps(results, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(results, indent=2))

    print("\nPASS: All four memory operations verified.")

    print(f"Results saved to: {output_file}")


if __name__ == "__main__":
    test_m2_operations()
