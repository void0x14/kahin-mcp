set pagination off
set confirm off
set height 0
set print thread-events off
set follow-fork-mode child
set detach-on-fork off
set breakpoint pending on
set debuginfod enabled off
set disable-randomization on
set logging file /tmp/opencode/gdb_reach.log
set logging overwrite off
set logging redirect on
set logging enabled on

set stop-on-solib-events 1
run

python
import gdb, re
out = gdb.execute("info proc mappings", to_string=True)
base = 0
cands = []
for line in out.splitlines():
    if "/testbuild/chrome" in line:
        tok = line.split()
        if tok and tok[0].startswith("0x"):
            try:
                cands.append(int(tok[0], 16))
            except ValueError:
                pass
if cands:
    base = min(cands)
gdb.write("YUKLEME_TABANI=0x%x\n" % base)
gdb.write(out[:1200] + "\n")
gdb.execute("set $base = %d" % base)
for va in [0x4c7f030, 0x4c81ed0, 0x5d1ce80, 0x5d1fc90, 0xd92cdc0, 0x5d1ded0,
           0xd92cb60, 0xd92cc80, 0x4c80ba0, 0x5315d40, 0xa581fe0, 0x9986d60,
           0x531643a, 0xe885790, 0x67c17b0, 0x73c4bf0]:
    gdb.execute("break *($base + 0x%x)" % va)
end

info breakpoints
continue
