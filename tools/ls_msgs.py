import json, sys
d = json.load(open(sys.argv[1]))
files = sys.argv[2].split(',')
skip = {'Sprintf','Strcpy','Strcat','impossible','add_menu','putstr','raw_printf'}
if len(sys.argv) > 3: skip = set()
for r in d['calls']:
    if r['file'].split('/')[-1] in files and r['call'] not in skip:
        print(f"{r['file'].split('/')[-1]}:{r['line']} {r['func']} {r['call']}: {r['prefix']}{r['fmt'] if r['fmt'] is not None else '<<'+r['arg0']+'>>'}")
