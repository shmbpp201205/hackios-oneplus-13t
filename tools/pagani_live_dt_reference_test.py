#!/usr/bin/env python3
"""Self-contained reference and atomic-refresh tests; never calls adb."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pagani_live_dt_reference as guard


def tree(mode=b"normal ", rpc=bytes.fromhex("a73db0c682028cf2a73db0c68202c941")):
    data = bytearray(1340745)
    key = b"oplusboot.mode="
    data[2810:2810+len(key)+len(mode)] = key+mode
    i = 5000
    tag = b"qcom,resource-manager-rpc@"
    data[i:i+len(tag)] = tag
    data[i+26:i+42] = rpc[:8].hex().encode()
    compatible = b"gunyah-resource-manager\0"
    data[i+50:i+50+len(compatible)] = compatible
    data[i+140:i+156] = rpc
    return bytes(data)


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.reference = tree()
        self.legacy = tree(b"reboot ")
        self.changed = tree(b"reboot ", bytes.fromhex("0123456789abcdeffedcba9876543210"))
        for name, value in (
            ("REFERENCE_SHA256", guard.digest(self.reference)),
            ("LEGACY_SHA256", guard.digest(self.legacy)),
            ("CANONICAL_SHA256", guard.digest(guard.canonical(self.reference))),
        ):
            patcher = patch.object(guard, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.target = self.root/"snapshot.dtb"
        self.target.write_bytes(self.reference)
        self.reader = Mock(return_value=self.changed)

    def save(self, relative, data):
        path = self.root/relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def preferred(self):
        return self.save(guard.REFERENCE_PATH, self.reference)

    def refresh(self):
        return guard.refresh(self.root, self.target, "unused-test-serial", self.reader)

    def assert_unchanged(self, expected, exception=ValueError):
        with self.assertRaises(exception):
            self.refresh()
        self.assertEqual(self.target.read_bytes(), expected)
        self.assertEqual(list(self.root.glob(".snapshot.dtb.*")), [])

    def test_preferred_reference_and_allowed_rpc_reason(self):
        self.preferred()
        self.assertEqual(self.refresh(), guard.digest(self.changed))
        self.assertEqual(self.target.read_bytes(), self.changed)
        self.reader.assert_called_once_with("unused-test-serial")

    def test_legacy_fallback(self):
        self.save(guard.LEGACY_PATH, self.legacy)
        self.assertEqual(guard.load_reference(self.root), self.legacy)
        self.refresh()

    def test_both_valid_references(self):
        self.preferred()
        self.save(guard.LEGACY_PATH, self.legacy)
        self.assertEqual(guard.load_reference(self.root), self.reference)

    def test_missing_reference_never_reads_device(self):
        self.assert_unchanged(self.reference, FileNotFoundError)
        self.reader.assert_not_called()

    def test_reference_tamper_never_reads_device(self):
        path = self.preferred()
        path.write_bytes(self.changed)
        self.assert_unchanged(self.reference)
        self.reader.assert_not_called()

    def test_present_bad_legacy_rejected_even_with_valid_preferred(self):
        self.preferred()
        self.save(guard.LEGACY_PATH, self.changed)
        self.assert_unchanged(self.reference)
        self.reader.assert_not_called()

    def test_canonical_reference_digest_is_independently_pinned(self):
        self.preferred()
        with patch.object(guard, "CANONICAL_SHA256", "0"*64):
            self.assert_unchanged(self.reference)
        self.reader.assert_not_called()

    def test_static_saved_tree_change_never_reads_device(self):
        self.preferred()
        modified = bytearray(self.reference)
        modified[4000] = 1
        self.target.write_bytes(modified)
        self.assert_unchanged(bytes(modified))
        self.reader.assert_not_called()

    def test_static_live_tree_change_does_not_write_target(self):
        self.preferred()
        modified = bytearray(self.changed)
        modified[4000] = 1
        self.reader.return_value = bytes(modified)
        self.assert_unchanged(self.reference)

    def test_unobserved_reason_rejected(self):
        self.preferred()
        self.reader.return_value = tree(b"rescue ")
        self.assert_unchanged(self.reference)

    def test_rpc_address_must_match_node_name(self):
        self.preferred()
        modified = bytearray(self.changed)
        modified[5140] ^= 1
        self.reader.return_value = bytes(modified)
        self.assert_unchanged(self.reference)

    def test_layout_size_change_rejected(self):
        self.preferred()
        self.reader.return_value = self.changed+b"\0"
        self.assert_unchanged(self.reference)

    def test_duplicate_reason_and_rpc_tags_rejected(self):
        self.preferred()
        for tag in (b"oplusboot.mode=", b"qcom,resource-manager-rpc@"):
            modified = bytearray(self.changed)
            modified[9000:9000+len(tag)] = tag
            self.reader.return_value = bytes(modified)
            self.assert_unchanged(self.reference)

    def test_reader_failure_does_not_write_target(self):
        self.preferred()
        self.reader.side_effect = TimeoutError("fixture")
        self.assert_unchanged(self.reference, TimeoutError)

    def test_replace_failure_does_not_write_target_or_leave_temporary(self):
        self.preferred()
        with patch.object(guard.os, "replace", side_effect=OSError("fixture")):
            self.assert_unchanged(self.reference, OSError)

    def test_target_changed_during_read_is_not_overwritten(self):
        self.preferred()

        def concurrent_reader(serial):
            self.target.write_bytes(self.legacy)
            return self.changed

        self.reader.side_effect = concurrent_reader
        self.assert_unchanged(self.legacy)


if __name__ == "__main__":
    unittest.main()
