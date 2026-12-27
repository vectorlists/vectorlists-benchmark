"""Overall range and lowest group of every groups.txt given.   python final_ranges.py <groups.txt> ...
'<' marks an upper limit and '>' a lower limit, as in final_groups.py."""
import sys, re
num = lambda x: float(x.strip('<>')); every = []
for f in sys.argv[1:]:
    T = None; out = {}
    for l in open(f):
        if re.match(r'[\w-]+, [\w-]+:', l): T = l.split(':')[0]; out[T] = []
        elif l.startswith('  lists'):
            p = [[y.replace(' ', '') for y in re.findall(r'[<>]?\s?\d+\.\d+', x)] for x in l.split('|')[1:]]; out[T].append((p[2][4], min(p[0][:4] + p[1][:4], key=num)))
    for T, v in out.items(): a = [x[0] for x in v]; print(f'{f}: {T}: all {min(a, key=num)} to {max(a, key=num)}, lowest group {min((x[1] for x in v), key=num)}')
