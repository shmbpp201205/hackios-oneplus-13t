"""Verify source edits reject drift without changing application queue delivery."""
from pathlib import Path
import tempfile
import unittest

from pagani_qos import apply


class QoSPatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pkx-qos-")
        self.addCleanup(self.temp.cleanup)
        self.src = Path(self.temp.name)
        self.parts = {
            "annibalemetal_commandbuffer.inc": "#include <pthread.h>\n",
            "annibalemetal_commandbuffer_submit.inc":
                'queue = dispatch_queue_create("annibale.metal.eventwait", DISPATCH_QUEUE_SERIAL);\n',
            "annibalemetal_completion.inc": """
dispatch_async(queue != nil ? queue : rw_handler_queue(), ^{
    deliver_handlers();
});
queue = dispatch_queue_create("annibale.metal.handlers", DISPATCH_QUEUE_SERIAL);
\tpthread_setname_np("annibale.metal.completion");
wait_for_fence();
write_back();
publish_completed();
""",
        }
        for name, data in self.parts.items():
            (self.src / name).write_text(data)

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.src.iterdir()}

    def test_preserves_queue_choice_and_completion_order(self):
        apply(self.src)
        done = (self.src / "annibalemetal_completion.inc").read_text()
        self.assertIn("dispatch_async(queue != nil ? queue : rw_handler_queue(), ^{", done)
        self.assertIn("wait_for_fence();\nwrite_back();\npublish_completed();", done)
        self.assertEqual(done.count('pkx_ui_serial("annibale.metal.handlers")'), 1)
        self.assertEqual(done.count("pkx_ui_completion_qos();"), 1)
        self.assertEqual((self.src / "pagani_qos.h").read_bytes(),
                         Path(__file__).with_name("pagani_qos.h").read_bytes())

    def test_unknown_app_queue_branch_rejected_without_mutation(self):
        file = self.src / "annibalemetal_completion.inc"
        file.write_text(file.read_text().replace("queue != nil ? queue : rw_handler_queue()", "queue"))
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "application-selected"):
            apply(self.src)
        self.assertEqual(self.snapshot(), before)

    def test_late_anchor_failure_does_not_partially_apply(self):
        file = self.src / "annibalemetal_completion.inc"
        file.write_text(file.read_text().replace("annibale.metal.completion", "new.worker"))
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "Unexpected QoS source"):
            apply(self.src)
        self.assertEqual(self.snapshot(), before)

    def test_reapplication_rejected_without_mutation(self):
        apply(self.src)
        before = self.snapshot()
        with self.assertRaises(ValueError):
            apply(self.src)
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
