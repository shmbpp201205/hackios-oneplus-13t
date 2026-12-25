"""A receipt binds the three outputs and rejects stale or unexpected inputs."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pagani_driver_manifest as receipt


class DriverReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pkx-driver-receipt-")
        self.addCleanup(self.temp.cleanup)
        self.stage = Path(self.temp.name)
        self.folder = self.stage / "metal.Abc12345"
        for name in receipt.FILES:
            file = self.folder / "lib" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(("test output: " + name).encode())
        archive = self.folder / "src/annibalemetal_archive.inc"
        archive.parent.mkdir()
        archive.write_text("test archive implementation")
        # Use a synthetic pinned source rather than an SDK or external build.
        override = patch.object(receipt, "ARCHIVE", receipt.digest(archive))
        override.start()
        self.addCleanup(override.stop)
        self.path = receipt.write(self.folder)

    def test_roundtrip(self):
        lib, files = receipt.load(self.path, self.stage)
        self.assertEqual(lib, self.folder / "lib")
        self.assertEqual(set(files), set(receipt.FILES))

    def test_modified_binary_rejected(self):
        (self.folder / "lib/libannibaleair.dylib").write_bytes(b"changed after build")
        with self.assertRaisesRegex(ValueError, "Metal build changed"):
            receipt.load(self.path, self.stage)

    def test_foreign_file_rejected(self):
        data = json.loads(self.path.read_text())
        data["files"]["../foreign.dylib"] = "0" * 64
        self.path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Unexpected Metal receipt"):
            receipt.load(self.path, self.stage)

    def test_changed_archive_source_rejected(self):
        (self.folder / "src/annibalemetal_archive.inc").write_text("changed implementation")
        with self.assertRaisesRegex(ValueError, "Review binary archive"):
            receipt.load(self.path, self.stage)

    def test_wrong_build_parent_rejected(self):
        elsewhere = self.stage / "elsewhere"
        elsewhere.mkdir()
        with self.assertRaisesRegex(ValueError, "local Metal build receipt"):
            receipt.load(self.path, elsewhere)

    def test_malformed_schema_rejected(self):
        valid = json.loads(self.path.read_text())
        for data in (None, [], dict(valid, format=True), dict(valid, files=list(receipt.FILES))):
            self.path.write_text(json.dumps(data))
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, "Unexpected Metal receipt"):
                receipt.load(self.path, self.stage)

    def test_malformed_hash_rejected(self):
        data = json.loads(self.path.read_text())
        data["files"][receipt.FILES[0]] = None
        self.path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Metal build changed"):
            receipt.load(self.path, self.stage)

    def test_failed_write_keeps_existing_receipt(self):
        before = self.path.read_bytes()
        (self.folder / "src/annibalemetal_archive.inc").write_text("unreviewed archive")
        with self.assertRaises(ValueError):
            receipt.write(self.folder)
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
