"""Write each library nickname's embedded symbols from a .kicad_sch to <out>/<nick>.kicad_sym."""
import sys, os, re
sch, out = open(sys.argv[1]).read(), sys.argv[2]

def end_of(s, i):  # index past the s-expr starting at s[i] == '('
    depth, q = 0, False
    while True:
        c = s[i]
        if q:
            if c == '\\': i += 1
            elif c == '"': q = False
        elif c == '"': q = True
        elif c == '(': depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0: return i + 1
        i += 1

ls = sch.index('(lib_symbols'); le = end_of(sch, ls)
libs, i = {}, ls + 1
while (i := sch.find('(symbol "', i, le)) != -1:
    j = end_of(sch, i); body = sch[i:j]
    name = re.match(r'\(symbol "([^"]*)"', body).group(1)
    if ':' in name:  # nickname-less entries are per-instance edits (lib_name), not library symbols
        nick, item = name.split(':', 1)
        libs.setdefault(nick, []).append(body.replace(f'"{name}"', f'"{item}"', 1))
    i = j
os.makedirs(out, exist_ok=True)
for nick, syms in libs.items():
    if nick == 'power': continue  # stock KiCad library
    with open(os.path.join(out, nick + '.kicad_sym'), 'w') as f:
        f.write('(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "extract_symbols")\n\t' + '\n\t'.join(syms) + '\n)\n')
    print(nick, len(syms))
