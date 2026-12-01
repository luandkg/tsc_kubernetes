import unittest
from unittest.mock import patch

import switch_experiment as switcher


class SwitchSafetyTests(unittest.TestCase):
    def test_refuses_nonlocal_context_before_any_mutation(self):
        with patch.object(switcher, "kubectl", side_effect=["corporate", "https://127.0.0.1:1234"]), \
             patch.object(switcher, "command") as command:
            with self.assertRaisesRegex(RuntimeError, "does not point"):
                switcher.switch("kse", "GreedyLB", "cpu")
        command.assert_not_called()

    def test_refuses_other_workloads_in_kse_namespace(self):
        nodes = [
            {"metadata": {"name": name}}
            for name in ("tsc-local-control-plane", "tsc-local-worker", "tsc-local-worker2")
        ]
        other_workloads = [{"kind": "Deployment", "metadata": {"name": "unrelated"}}]
        with patch.object(switcher, "kubectl", side_effect=["kind-tsc-local", "https://127.0.0.1:1234"]), \
             patch.object(switcher, "objects", side_effect=[nodes, other_workloads]), \
             patch.object(switcher, "command") as command:
            with self.assertRaisesRegex(RuntimeError, "Unexpected workload"):
                switcher.switch("kse", "GreedyLB", "cpu")
        command.assert_not_called()

    def test_refuses_to_switch_with_active_jobs(self):
        nodes = [
            {"metadata": {"name": name}}
            for name in ("tsc-local-control-plane", "tsc-local-worker", "tsc-local-worker2")
        ]
        consumer = {"kind": "Deployment", "metadata": {"name": "masa-consumer"}}
        with patch.object(
            switcher, "kubectl",
            side_effect=["kind-tsc-local", "https://127.0.0.1:1234", '{"pending":0,"running":1}'],
        ), patch.object(switcher, "objects", side_effect=[nodes, [consumer], []]), \
             patch.object(switcher, "command") as command:
            with self.assertRaisesRegex(RuntimeError, "empty queue"):
                switcher.switch("keda", "GreedyLB", "cpu")
        command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
