"""Wekelijkse Excel-back-up van het datawarehouse.

Gebruik: python backup.py <uit.xlsx> activiteit=<bestand> herstel=<bestand> prestatie=<bestand> [checkins=<bestand>] [eten=<bestand>]
Elk bestand is een db_list-export (as_file): per regel een JSON-object met id en data.
"""
import json
import sys

import openpyxl
from openpyxl.styles import Font


def docs(path):
    out = []
    with open(path, encoding='utf8') as f:
        for line in f:
            line = line.strip()
            if line.startswith('{'):
                o = json.loads(line)
                if isinstance(o.get('data'), dict):
                    out.append((o.get('id'), o['data']))
    return out


def sheet(wb, title, rows, first):
    ws = wb.create_sheet(title)
    cols = [first] + sorted({k for _, r in rows for k in r if k != first and not isinstance(r[k], (dict, list))})
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True)
    for key, r in sorted(rows, key=lambda x: str(x[0])):
        ws.append([key] + [r.get(c) for c in cols[1:]])
    ws.freeze_panes = 'B2'


def main(out, *args):
    src = dict(a.split('=', 1) for a in args)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    if 'activiteit' in src:
        rows = []
        for _, d in docs(src['activiteit']):
            for aid, a in (d.get('a') or {}).items():
                a = dict(a)
                if a.get('z'):
                    for i, v in enumerate(a['z'][:5], 1):
                        a[f'z{i}_min'] = v
                if a.get('sets'):
                    a['krachtsets'] = len(a['sets'])
                rows.append((aid, a))
        sheet(wb, 'Activiteiten', [(r.get('d', '') + ' ' + k, r) for k, r in rows], 'datum + id')
    for tab, title in (('herstel', 'Herstel (Garmin)'), ('prestatie', 'Prestatie (Garmin)')):
        if tab in src:
            rows = [(day, v) for _, d in docs(src[tab]) for day, v in (d.get('d') or {}).items()]
            sheet(wb, title, rows, 'datum')
    if 'checkins' in src:
        rows = [(day, v) for _, d in docs(src['checkins']) for day, v in (d.get('m') or {}).items()]
        sheet(wb, 'Check-ins', rows, 'datum')
    if 'eten' in src:
        sheet(wb, 'Eten', docs(src['eten']), 'datum')
    wb.save(out)
    print('opgeslagen', out, [ws.title for ws in wb.worksheets])


if __name__ == '__main__':
    main(*sys.argv[1:])
