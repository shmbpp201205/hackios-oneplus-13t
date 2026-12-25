"""Replay the checked-in loader patch without SDK, upstream, logs or a phone."""
from pathlib import Path
import re
import subprocess
import tempfile


def patched_filter(patch):
    """Extract complete, contiguous final filter code from its unified hunk."""
    path="arch/arm64/boot/src/logstore.c"
    marker=f"diff --git a/{path} b/{path}\n"
    assert patch.count(marker)==1,"Expected one checked-in logstore patch"
    section=patch.split(marker,1)[1].split("\ndiff --git ",1)[0]
    chunks=[]
    lines=section.splitlines(keepends=True)
    cursor=0
    while cursor<len(lines):
        header=re.fullmatch(r"@@ -\d+(?:,\d+)? \+\d+(?:,(\d+))? @@[^\n]*\n",
                            lines[cursor])
        cursor+=1
        if not header:
            continue
        expected=int(header[1]) if header[1] is not None else 1
        final=[]
        while cursor<len(lines) and not lines[cursor].startswith("@@ "):
            line=lines[cursor]
            cursor+=1
            if line.startswith((" ","+")):
                final.append(line[1:])
            else:
                assert line.startswith(("-","\\ No newline")) or not line.strip(),line
        assert len(final)==expected,"Incomplete final-side logstore hunk"
        chunks.append("".join(final))
    start="static int\nline_has"
    end="\n#else\n\tefi_block_io *bio = find_log_partition();"
    complete=[chunk for chunk in chunks if start in chunk and end in chunk]
    assert len(complete)==1,"The entire loader filter must be present in one contiguous hunk"
    source=complete[0]
    assert source.count(start)==source.count(end)==1
    code=source[source.index(start):source.index(end)]
    assert "static void\nwrite_logs" in code
    return code+"\n#endif\n}\n"


def test():
    root=Path(__file__).resolve().parents[1]
    code=patched_filter((root/"patches/pkx110-hakios.patch").read_text())
    header=r'''
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#define HAKIOS_PAGANI_ONLY
#define HAKIOS_PAGANI_DSU_TEST
#define HAKIOS_PAGANI_ENDURANCE
#define HAKIOS_PAGANI_AUDIO
#define HAKIOS_PAGANI_GX_CLIENTS
#define HAKIOS_PAGANI_HOME
#define HAKIOS_PAGANI_TEXTURE
#define HAKIOS_PAGANI_PACE
#define HAKIOS_PAGANI_BLUR
#define HAKIOS_PAGANI_WALL
#define HAKIOS_PAGANI_GRID
#define HAKIOS_PAGANI_ART
#define HAKIOS_PAGANI_INTERACTION
#define str_len strlen
#define compose_logs(a,b) ((void)0)
#define put_char putchar
struct sink { int output_string; } con={1};
struct table { struct sink *con_out; } st={&con}, *ST=&st;
'''
    main=r'''
int main(void) {
    static char log[2<<20];
    size_t n=fread(log,1,sizeof(log),stdin);
    if(!feof(stdin)) return 2;
    write_logs(log,n);
}
'''
    timing=b""
    for i in range(2):
        timing+=f"PKX-ART cold {i} 1,702,5400000,5400000,5400000,702,702,5400000,5400000,1\n".encode()
        timing+=f"PKX-ART starts {i} 31,167400000,5400000,31\n".encode()
    timing+=b"PKX-ART unlock 32,32,9999,9967,69000000,5400000,5400000,9999,9999,99999999,5400000,32\n"
    timing+=b"PKX-ART unlockdiag 95999999,95999999,95999999,95999999,9999,8\n"
    fault=b"PKX-ART fault 999999,31,ffffffffffffffff,ffffffffffffffff,ffffffffffffffff\n"
    lifecycle=(b"PKX-ART load 999999 225000\nPKX-ART active 999999 1 225500\n"
               b"PKX-ART exit 1,999999,-1,11,2,0xb\n"
               b"PKX-ART frames 0 25,160,3222222,31000,50001,8,1\n"
               b"PKX-ART frames 1 25,893,15555777,34000,92001,95,4\n"
               b"PKX-ART chain "+b"BK"*13+b"Aw"*13+b" 3ffffff,3ffffff\n")
    preserved=(b"PKX-EXIT SpringBoard pid=32 status=-1 signal=9 ns=20 code=0x1\n"
               b"PAGANI-APP SpringBoard pid=32 loaded 1000\n"
               b"PAGANI-APP backboardd pid=36 loaded 1500\n"
               b"PAGANI-APP SpringBoard pid=32 main-queue 270\n"
               b"PAGANI-APP backboardd pid=36 main-queue 270\n"
               b"=== 35 checks, 0 failed ===\n"
               b"pagani: A830 reset retained=1 cb0=1 cb3=1 xfer=4 lost=0\n")
    noise=(b"PKX-ART stack 0,"+b"1234567890,"*12+b"1234567890\n")*200
    noise+=(b"PKX-FX work bo 36,1024,949,114\n")*200
    noise+=(b"PKX-FX warning 1,1 "+b"w"*92+b"\n")*200
    with tempfile.TemporaryDirectory() as tmp:
        binary=Path(tmp)/"filter"
        for flags in ([],["-DHAKIOS_PAGANI_BACKING"],
                      ["-DHAKIOS_PAGANI_BACKING","-DHAKIOS_PAGANI_CHAIN"]):
            translated=(header+code+main).replace("print(","printf(").replace("%d","%lu")
            subprocess.run(["cc","-O2",*flags,"-x","c","-","-o",binary],
                           input=translated.encode(),check=True)
            for nl in (b"\n",b"\r\n"):
                payload=(noise+fault+lifecycle+timing+preserved).replace(b"\n",nl)
                wrapped=b"PKX JOURNAL BEGIN\n"+payload+b"PKX JOURNAL END\n"
                output=subprocess.run([binary],input=wrapped,check=True,capture_output=True).stdout
                for line in (fault+lifecycle+timing+preserved).splitlines():
                    assert line in output,(flags,nl,line)
                assert len(output)+output.count(b"\n")<13500
    print("PASS independent timing/fault budgets under stack/BO floods, all ART modes and CRLF")


if __name__=="__main__":
    test()
