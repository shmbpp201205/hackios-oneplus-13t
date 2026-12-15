"""Use the HakiOS software-renderer stack fix in the current HID bridge."""
from pathlib import Path
import sys
src=Path(sys.argv[1])
out=Path(sys.argv[2])
text=(src/"inject.c").read_text()
ref=(src/"inject26.c").read_text()
stacks=ref[ref.index("#define BIG_STACK_MIN"):ref.index("/*\n * What the window server hands")]
stacks=stacks.replace("pthread_attr_setstacksize(&own, BIG_STACK);","""
            if (pthread_attr_setstacksize(&own, BIG_STACK)) {
                pthread_attr_destroy(&own);
                return pthread_create(thread, attr, start, arg);
            }
            static int seen;
            if (!__atomic_exchange_n(&seen,1,__ATOMIC_RELAXED))
                say("PAGANI-HID render stack floor active\\n");""")
stacks=stacks.replace("if ((stack == 0 || stack < BIG_STACK_MIN) && given == NULL)",
                      'if (getprogname() && !strcmp(getprogname(),"backboardd") && stack < BIG_STACK_MIN && given == NULL)')
stacks+="\nDC_INTERPOSE(big_pthread_create, pthread_create);\n"
assert "IOMobileFramebuffer" not in stacks and "PAGANI-HID" in stacks
assert text.count("IOHIDVirtualServiceClientDispatchEvent(screen, hand);")==1
text=text.replace("IOHIDVirtualServiceClientDispatchEvent(screen, hand);", """
    static unsigned logged;
    Boolean accepted=IOHIDVirtualServiceClientDispatchEvent(screen, hand);
    if (logged < 8 && (t->type != HAKIOS_TOUCH_MOVE || !accepted)) {
        ++logged;
        say("PAGANI-HID type=%u accepted=%u\\n",t->type,(unsigned)accepted);
    }""")
text=text.replace('say("hakios: input: sample type %u finger %u at %u %u\\n", t.type, t.finger, t.x, t.y);',
                  'say("PAGANI-HID sample type=%u\\n", t.type);')
if sys.argv[3:]==["--observe-input"]:
    # Only the four board button IDs arriving from the input device count.
    # Exclude tap-to-wake emulation and release_all() during device re-open.
    start=text.index("static void\nsend_button(")
    end=text.index("\n}",start)
    button=text[start:end]
    assert button.count("IOHIDVirtualServiceClientDispatchEvent(buttons, event);")==1
    button=button.replace("static void\n","static Boolean\n").replace("return;","return false;")
    button=button.replace("\tIOHIDEventSetIntegerValue(event,", "\tif (!event) return false;\n\tIOHIDEventSetIntegerValue(event,")
    button=button.replace("IOHIDVirtualServiceClientDispatchEvent(buttons, event);",
                          "Boolean ok=IOHIDVirtualServiceClientDispatchEvent(buttons, event);")
    button=button.replace("CFRelease(event);","CFRelease(event);\n\treturn ok;")
    text=text[:start]+button+text[end:]
    event="""if (buttons != NULL) {
\t\t\t\t\tsend_button(buttons, &t);
\t\t\t\t}"""
    assert text.count(event)==1
    text=text.replace(event,r'''if (t.finger>=HAKIOS_BUTTON_LOCK && t.finger<=HAKIOS_BUTTON_HOME &&
                    (t.type==HAKIOS_BUTTON_DOWN || t.type==HAKIOS_BUTTON_UP)) {
                    static unsigned ordinal;
                    Boolean ok=buttons && send_button(buttons, &t);
                    if (ordinal<64) {
                        ++ordinal;
                        say("PAGANI-HID button n=%u id=%u down=%u accepted=%u\n",ordinal,
                            (unsigned)t.finger,(unsigned)(t.type==HAKIOS_BUTTON_DOWN),(unsigned)ok);
                    }
                }''')
elif sys.argv[3:]:
    raise ValueError("Unknown input build options")
out.write_text(text+"\n"+stacks)
