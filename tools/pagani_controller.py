"""Build the existing HakiOS BlueTool adapter for an offline PKX110 guest.

When there is no Darwin controller, complete the request with a failure
instead of waiting for Apple's Wi-Fi provider. Leave the original service
alone on boards with a controller, including devices still booting one.
"""
import hashlib
from pathlib import Path
import plistlib
import sys

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"upstream/hakios-xnu-kernel/darwin/userland/inject_bluetool.c"
DIGEST="414de36319d42082e8ef2e9fe60e0c90edec33081b0fff047b16c328e3c87a9e"


def validate(job):
    if (job.get("Label")!="com.apple.BlueTool" or
        job.get("ProgramArguments")!=["/usr/sbin/BlueTool","-R"] or
        job.get("MachServices")!={"com.apple.BlueTool":True} or
        job.get("Disabled")):
        raise ValueError("Unknown BlueTool service")


def adapt(raw,diagnostic):
    if hashlib.sha256(raw).hexdigest()!=DIGEST:
        raise ValueError("Check the HakiOS BlueTool source before building")
    src=raw.decode()
    start=src.index("/* boot and init: done by the kernel")
    end=src.index("__attribute__((constructor))",start)
    # Use the normal launchd listener and the upstream dual result format.
    # No request bodies, scripts, commands, addresses or identifiers logged.
    answer=r'''
#include <fcntl.h>
static void
answer(xpc_connection_t peer, xpc_object_t message)
{
    xpc_object_t reply=xpc_dictionary_create_reply(message);
    if (!reply) return;
    xpc_object_t inner=xpc_dictionary_create(NULL,NULL,0);
    xpc_dictionary_set_int64(reply,"result",1);
    xpc_dictionary_set_string(reply,"output","");
    if (inner) {
        xpc_dictionary_set_int64(inner,"result",1);
        xpc_dictionary_set_string(inner,"output","");
        xpc_dictionary_set_value(reply,"kMsgArgs",inner);
        xpc_release(inner);
    }
    xpc_connection_send_message(peer,reply);
    xpc_release(reply);
#ifdef PKX_CONTROLLER_TEST
    static unsigned reported;
    if (!__atomic_exchange_n(&reported,1u,__ATOMIC_RELAXED)) {
        const char note[]="PKX-ART ctl unavailable\n";
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) { (void)write(fd,note,sizeof(note)-1); close(fd); }
    }
#endif
}

'''
    src=src[:start]+answer+src[end:]
    anchor='\tlistener = xpc_connection_create_mach_service('
    if src.count(anchor)!=1:raise ValueError("unexpected listener")
    src=src.replace(anchor,'''    int state=bt_state();
    if (state!=-2 && state!=-1 && state!=0 && state!=3) return;
'''+anchor)
    return ("#define PKX_CONTROLLER_TEST 1\n" if diagnostic else "")+src


if __name__=="__main__":
    system=Path("/tmp/ios27-24B119/pagani-image-tree")
    job=system/"System/Library/LaunchDaemons/com.apple.BlueTool.plist"
    validate(plistlib.loads(job.read_bytes()))
    if len(sys.argv)!=3 or sys.argv[2] not in ("live","lab"):
        raise SystemExit("expected output source and live/lab")
    Path(sys.argv[1]).write_text(adapt(SOURCE.read_bytes(),sys.argv[2]=="lab"))
