from pagani_dram import validate, l2_pages

gib=1<<30
step=32<<20
assert validate(0x8c0000000,0x33e000000)==(29,30)
assert validate(0x8c0000000,0x1f0000000,tables=20)==(18,20)
assert validate(0x8c0000000,13*gib)==(29,30)
assert l2_pages(0,1)==1 and l2_pages(1,gib)==2
for n in range(32,417):
    for offset in range(0,gib,step):
        a,b=validate(0x800000000+offset,n*step)
        assert a<=b<=30
for args in ((0x8c0000000,0x33e000000,0xfffffff004000000,20),
             (1,8*gib),(0,gib+1),(0,gib*14),(63*gib,2*gib),(0,0)):
    try:
        validate(*args)
    except ValueError:
        continue
    raise AssertionError(args)
print("PASS 4 KiB ARM bootstrap, 13 GiB cap, aligned UEFI ranges and 36-bit GPU PA bound")
