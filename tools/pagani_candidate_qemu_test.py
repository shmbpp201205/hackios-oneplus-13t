"""Host-only regression checks for candidate log and executed payload binding."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pagani_candidate_qemu as candidate


def payload(entries, args=candidate.ARGS):
    body=bytearray()
    for name,value in [*entries,("cmdline",args.encode()+b"\0")]:
        body+=struct.pack("<16sII",name.encode(),len(value),0)+value
        body+=b"\0"*(-len(value)%16)
    body+=b"\0"*24
    return struct.pack("<II",0x50554e58,len(body))+body


def bootstrap(size):
    data=bytearray(4096)
    data[56:60]=b"ARMd"
    struct.pack_into("<Q",data,16,(len(data)+size+4095)&~4095)
    candidate.CONFIG.pack_into(data,0x40,b"ODCF",1,len(data),0xE8000000,80<<20,
                               0,0,0,0,32,0x09000000,0,0)
    return bytes(data)


def packed(entries, args=candidate.ARGS):
    data=payload(entries,args)
    return bootstrap(len(data))+data


def complete_log(name="response"):
    end=(b"loader_return_after expired",b"OpenDuet: reset asked")
    body=b"\n".join(marker for marker in candidate.required_markers(name) if marker not in end)
    return body+b"\nloader_return_after expired\n== END OF LOG ==\nOpenDuet: reset asked\r\n"


class CandidateLogTests(unittest.TestCase):
    def test_complete_log_and_journal_replay(self):
        for name in sorted(candidate.pagani_gx.RESPONSIVE & candidate.pagani_gx.LARGE_RAM):
            data=complete_log(name)
            candidate.validate_log(name,data)
            candidate.validate_log(name,b"\n".join(candidate.required_markers(name))+b"\n"+data)

    def test_each_required_marker_is_enforced(self):
        data=complete_log()
        for marker in candidate.required_markers("response"):
            with self.subTest(marker=marker):
                with self.assertRaises(ValueError):
                    candidate.validate_log("response",data.replace(marker,b"missing"))

    def test_common_memory_checks_cannot_stand_in_for_overlay(self):
        old=(b"size 340000000, claim status 0",b"memory 13311 MB, page size 16384",
             b"35 checks, 0 failed",b"PAGANI-APP SpringBoard pid=",b"PAGANI-APP backboardd pid=",
             b"no AnnibaleGPU service")
        data=b"\n".join(old)+b"\nloader_return_after expired\n== END OF LOG ==\nOpenDuet: reset asked\n"
        with self.assertRaisesRegex(ValueError,"Incomplete candidate log"):
            candidate.validate_log("response",data)

    def test_crashes_guest_mode_and_fake_gpu_are_rejected(self):
        for marker in (b"panic(cpu 0",b"hakios: crash SpringBoard[1]",
                       b"hakios: crash backboardd[1]",b"device class=AnnibaleMetalDevice",
                       b"PAGANI-UI PKX110 ram guest=1"):
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                candidate.validate_log("response",marker+b"\n"+complete_log())

    def test_later_success_does_not_hide_failed_diagnostics(self):
        with self.assertRaisesRegex(ValueError,"failed diagnostics"):
            candidate.validate_log("response",b"35 checks, 1 failed\n"+complete_log())

    def test_incomplete_or_out_of_order_ending_is_rejected(self):
        data=complete_log()
        for changed in (data.replace(b"== END OF LOG ==",b"interrupted"),
                        data+b"another boot started\n",
                        data.replace(b"\nloader_return_after expired",b"")+
                        b"loader_return_after expired\n"):
            with self.subTest(data=changed[-100:]), self.assertRaises(ValueError):
                candidate.validate_log("response",changed)

    def test_unknown_profile_rejected(self):
        with self.assertRaises(ValueError):
            candidate.validate_log("unreviewed",complete_log())


class CandidateInputTests(unittest.TestCase):
    entries=[("loader.efi",b"test loader"),("kernel",b"paired kernel"),
             ("ramdisk",b"paired root"),("identity",b"test identity")]

    def test_input_roundtrip(self):
        candidate.validate_packed_input(packed(self.entries),self.entries)

    def test_each_runtime_input_and_cmdline_is_bound(self):
        for at in range(len(self.entries)):
            changed=self.entries.copy()
            changed[at]=(changed[at][0],b"different")
            with self.subTest(entry=changed[at][0]), self.assertRaises(ValueError):
                candidate.validate_packed_input(packed(changed),self.entries)
        with self.assertRaises(ValueError):
            candidate.validate_packed_input(packed(self.entries,"gpu=1"),self.entries)

    def test_duplicate_extra_truncated_and_trailing_entries_rejected(self):
        valid=packed(self.entries)
        extra=packed([*self.entries,("kernel",b"unreviewed second kernel")])
        for data in (extra,valid[:-1],valid+b"\0",valid[:-24]+b"x"*24):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                candidate.validate_packed_input(data,self.entries)

    def test_openduet_address_bounds_and_arm_header_are_bound(self):
        valid=packed(self.entries)
        for offset in (16,56,0x40,0x48,0x50,0x58,0x78):
            data=bytearray(valid)
            data[offset]^=1
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                candidate.validate_packed_input(bytes(data),self.entries)

    def test_nonzero_entry_padding_is_rejected(self):
        data=bytearray(packed(self.entries))
        data[4096+8+24+len(self.entries[0][1])]=1
        with self.assertRaises(ValueError):
            candidate.validate_packed_input(bytes(data),self.entries)


class CandidateRunTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix="pkx-candidate-run-")
        self.addCleanup(temp.cleanup)
        self.project=Path(temp.name)
        self.work=self.project/"work"
        (self.work/"test").mkdir(parents=True)
        (self.work/"test/qemu.bin").write_bytes(b"fixture bootstrap")
        self.source=self.project/"private/ios27-24B119/build/driver-check/gx-response"
        self.source.mkdir(parents=True)
        self.kernel=b"paired kernel"
        self.root=b"paired root"
        self.identity=b"fixture identity"
        (self.source/"xnu-pagani-a830.kernel").write_bytes(self.kernel)
        (self.source/"root-virt.apfs").write_bytes(self.root)
        (self.source/"integrated.json").write_text(json.dumps(dict(kernel_sha256=candidate.sha(self.kernel))))
        (self.source/"phone.c").write_bytes(b"mount /dev/ufs_dsu readonly")
        (self.source/"virt.c").write_bytes(b"mount /dev/rvblk0 readonly")
        (self.work/"identity.bin").write_bytes(self.identity)
        self.proof=self.source/"dram-qemu.json"
        # Start with an old proof: a failed rerun must invalidate it.
        self.proof.write_text('{"old":true}')
        original_sha=candidate.sha
        def fixture_sha(data):
            if data==self.identity:
                return "4ba23a995e9409554bb5bcc9f3f348053318dca9a931ae0a1e53af35ed063a83"
            return original_sha(data)
        def build_loader(path,flags):
            self.assertIn("-DHAKIOS_PAGANI_DRAM",flags)
            path.write_bytes(b"fixture loader")
        pack=SimpleNamespace(work=self.work,project=self.project,build_loader=build_loader,
            image=SimpleNamespace(payload=payload),
            duet=SimpleNamespace(configure=lambda image,fb,size,**kwargs:bootstrap(size)))
        for override in (
                patch.dict(sys.modules,{"pagani_pack":pack}),
                patch.object(candidate,"sha",fixture_sha),
                patch.dict(candidate.pagani_gx.GRAPHICS,{"response":("unused",original_sha(self.root))})):
            override.start()
            self.addCleanup(override.stop)

    def run_qemu(self,cmd,**kwargs):
        self.assertTrue(kwargs["check"])
        self.assertEqual(kwargs["cwd"],self.work)
        path=Path(cmd[cmd.index("-kernel")+1])
        self.assertEqual(path.name,"candidate.kernel")
        entries=[("loader.efi",b"fixture loader"),("kernel",self.kernel),
                 ("ramdisk",self.root),("identity",self.identity)]
        candidate.validate_packed_input(path.read_bytes(),entries)
        (path.parent/"guest.log").write_bytes(complete_log())
        self.executed=path

    def test_exact_kernel_path_executes_and_proof_binds_snapshot(self):
        with patch.object(candidate.subprocess,"run",self.run_qemu):
            candidate.validate("response")
        proof=json.loads(self.proof.read_text())
        self.assertEqual(proof["test"],hashlib.sha256(self.executed.read_bytes()).hexdigest())
        self.assertEqual(proof["loader"],hashlib.sha256(b"fixture loader").hexdigest())
        self.assertEqual(proof["kernel"],hashlib.sha256(self.kernel).hexdigest())
        self.assertEqual(proof["root"],hashlib.sha256(self.root).hexdigest())
        self.assertEqual((self.source/"qemu-overlay.log").read_bytes(),complete_log())
        self.assertEqual((self.source/"dram-qemu.log").read_bytes(),complete_log())

    def test_cold_kernel_reuses_overlay_and_preserves_reference_proof(self):
        cold=self.source.with_name("gx-response-cold")
        cold.mkdir()
        self.kernel=b"cold kernel"
        (cold/"xnu-pagani-a830.kernel").write_bytes(self.kernel)
        (cold/"integrated.json").write_text(json.dumps(dict(kernel_sha256=candidate.sha(self.kernel))))
        before=self.proof.read_bytes()
        with patch.object(candidate.subprocess,"run",self.run_qemu):
            candidate.validate("response",cold_start=True)
        proof=json.loads((cold/"dram-qemu.json").read_text())
        self.assertEqual(proof["kernel"],hashlib.sha256(self.kernel).hexdigest())
        self.assertEqual(proof["root"],hashlib.sha256(self.root).hexdigest())
        self.assertEqual(self.proof.read_bytes(),before)

    def test_failed_qemu_invalidates_old_proof(self):
        with patch.object(candidate.subprocess,"run",side_effect=subprocess.CalledProcessError(124,["qemu"])):
            with self.assertRaises(subprocess.CalledProcessError):
                candidate.validate("response")
        self.assertFalse(self.proof.exists())

    def test_changed_execution_inputs_cannot_be_receipted(self):
        for target in ("candidate.kernel","qemu.efi"):
            def changed_run(cmd,**kwargs):
                self.run_qemu(cmd,**kwargs)
                (self.executed.parent/target).write_bytes(b"changed during run")
            with self.subTest(target=target), patch.object(candidate.subprocess,"run",changed_run):
                with self.assertRaisesRegex(ValueError,"mismatched candidate boot"):
                    candidate.validate("response")
            self.assertFalse(self.proof.exists())

    def test_changed_pair_or_stage_cannot_be_receipted(self):
        for name in ("xnu-pagani-a830.kernel","root-virt.apfs","phone.c","virt.c"):
            target=self.source/name
            before=target.read_bytes()
            def changed_run(cmd,**kwargs):
                self.run_qemu(cmd,**kwargs)
                target.write_bytes(b"changed during run")
            try:
                with self.subTest(name=name), patch.object(candidate.subprocess,"run",changed_run):
                    with self.assertRaisesRegex(ValueError,"mismatched candidate boot"):
                        candidate.validate("response")
                self.assertFalse(self.proof.exists())
            finally:
                target.write_bytes(before)

    def test_incomplete_overlay_cannot_be_receipted(self):
        def incomplete_run(cmd,**kwargs):
            self.run_qemu(cmd,**kwargs)
            (self.executed.parent/"guest.log").write_bytes(b"35 checks, 0 failed")
        with patch.object(candidate.subprocess,"run",incomplete_run):
            with self.assertRaises(ValueError):
                candidate.validate("response")
        self.assertFalse(self.proof.exists())


if __name__=="__main__":
    unittest.main()
