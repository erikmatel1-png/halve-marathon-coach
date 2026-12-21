"""Eenmalige historie-import voor het persoonlijke datawarehouse.

Leest de Strava-Excel en de Garmin-export en schrijft per tabel per maand een
JSON-document, zoals de app ze in haar database verwacht:

    wh/activiteit/m/<JJJJ-MM>  {"a": {<strava-id>: {...}}}
    wh/herstel/m/<JJJJ-MM>     {"d": {<datum>: {...}}}
    wh/prestatie/m/<JJJJ-MM>   {"d": {<datum>: {...}}}
    wh/meta                    bronnen, periodes, bijgewerkt_op

Gebruik: python etl.py <strava.xlsx> <garmin-export-map> <uitvoermap>
"""
import datetime as dt
import glob
import json
import os
import re
import sys
from collections import defaultdict

import openpyxl


def ymd(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):  # epoch ms
        return dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc).strftime('%Y-%m-%d')
    if isinstance(v, dt.datetime):
        return v.strftime('%Y-%m-%d')
    m = re.match(r'(\d{4}-\d\d-\d\d)', str(v))
    return m.group(1) if m else None


def clean(o):
    return {k: v for k, v in o.items() if v not in (None, '', [], {})}


def num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else round(f, 2)


# ---------- Strava-Excel ----------

def strava(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = list(wb['Activiteiten'].iter_rows(values_only=True))
    H = {h: i for i, h in enumerate(rows[0])}
    acts = {}
    for r in rows[1:]:
        if not r[H['Activiteit ID']]:
            continue
        g = lambda k: r[H[k]]
        aid = str(g('Activiteit ID'))
        acts[aid] = clean({
            'id': aid, 'd': ymd(g('Datum')), 't': g('Starttijd'), 'n': g('Naam'),
            'sport': g('Sport'), 'sport_nl': g('Sport (NL)'),
            'km': num(g('Afstand (km)')), 's': num(g('Beweegtijd (s)')),
            'tempo_s': num(g('Tempo (s/km)')), 'kmu': num(g('Gem. snelheid (km/u)')),
            'hm': num(g('Hoogtemeters (m)')), 'cad': num(g('Cadans')),
            're': num(g('Relative Effort')), 'hr': num(g('Gem. hartslag (bpm)')),
            'hr_max': num(g('Max hartslag (bpm)')), 'zone': g('Zone gem. hartslag'),
            'kcal': num(g('Calorieën (kcal)')), 'binnen': g('Binnen/trainer'),
            'temp': num(g('Temp (°C)')), 'bron': 'strava-excel',
        })
    # tijd per zone (hardlopen)
    rows = list(wb['Hartslag hardlopen'].iter_rows(values_only=True))
    H = {h: i for i, h in enumerate(rows[0])}
    for r in rows[1:]:
        m = re.search(r'activities/(\d+)', str(r[H['Strava-link']] or ''))
        if m and m.group(1) in acts:
            a = acts[m.group(1)]
            a['z'] = [num(r[H[f'Z{i} min']]) or 0 for i in range(1, 6)]
            a['mph'] = num(r[H['Meter per hartslag']])
            a['loopband'] = r[H['Loopband']] == 'ja'
    # krachtsets
    rows = list(wb['Krachttraining sets'].iter_rows(values_only=True))
    for r in rows[1:]:
        aid = str(r[7] or '')
        if aid in acts:
            acts[aid].setdefault('sets', []).append(
                [r[2], num(r[3]), num(r[4]), num(r[5])])  # oefening, set, kg, herh.
    # notities
    rows = list(wb['Notities'].iter_rows(values_only=True))
    for r in rows[1:]:
        d = ymd(r[0])
        for a in acts.values():
            if a.get('d') == d and a.get('n') == r[1]:
                a['notitie'] = r[3]
    info = {r[0]: r[1] for r in wb['Info'].iter_rows(values_only=True) if r[0]}
    return acts, ymd(info.get('Bijgewerkt t/m'))


# ---------- Garmin-export ----------

def load_list(pattern):
    out = []
    for f in sorted(glob.glob(pattern)):
        d = json.load(open(f, encoding='utf8'))
        if isinstance(d, dict):
            d = next((v for v in d.values() if isinstance(v, list)), [])
        out += [x for x in d if isinstance(x, dict)]
    return out


def garmin(root):
    W = os.path.join(root, 'DI_CONNECT', 'DI-Connect-Wellness')
    A = os.path.join(root, 'DI_CONNECT', 'DI-Connect-Aggregator')
    M = os.path.join(root, 'DI_CONNECT', 'DI-Connect-Metrics')
    her = defaultdict(dict)
    pre = defaultdict(dict)

    for x in load_list(W + '/*sleepData.json'):
        d = ymd(x.get('calendarDate'))
        if not d or 'deepSleepSeconds' not in x:
            continue
        sc = x.get('sleepScores') or {}
        deep, light, rem = (x.get(k) or 0 for k in ('deepSleepSeconds', 'lightSleepSeconds', 'remSleepSeconds'))
        her[d].update(clean({
            'slaap_s': deep + light + rem, 'diep_s': deep, 'licht_s': light, 'rem_s': rem,
            'wakker_s': x.get('awakeSleepSeconds'), 'slaapscore': sc.get('overallScore'),
            'adem': num(x.get('averageRespiration')), 'slaapstress': num(x.get('avgSleepStress')),
            'wakker_n': x.get('awakeCount'),
        }))

    for x in load_list(W + '/*healthStatusData.json'):
        d = ymd(x.get('calendarDate'))
        for m in x.get('metrics') or []:
            v = m.get('value')
            if v is None or m.get('status') == 'UNKNOWN':
                continue
            key = {'HRV': 'hrv', 'HR': 'hr_nacht', 'SPO2': 'spo2', 'SKIN_TEMP_C': 'huidtemp', 'RESPIRATION': 'adem_nacht'}.get(m.get('type'))
            if key:
                her[d][key] = num(v)
                if key == 'hrv':
                    her[d]['hrv_band'] = [num(m.get('baselineLowerLimit')), num(m.get('baselineUpperLimit'))]

    for x in load_list(A + '/UDSFile_*.json'):
        d = ymd(x.get('calendarDate'))
        if not d:
            continue
        bb = {s.get('bodyBatteryStatType'): s.get('statsValue') for s in ((x.get('bodyBattery') or {}).get('bodyBatteryStatList') or [])}
        st = next((a for a in ((x.get('allDayStress') or {}).get('aggregatorList') or []) if a.get('type') == 'TOTAL'), {})
        her[d].update(clean({
            'rhr': x.get('restingHeartRate'), 'stappen': x.get('totalSteps'),
            'kcal_actief': num(x.get('activeKilocalories')),
            'int_min': (x.get('moderateIntensityMinutes') or 0) + 2 * (x.get('vigorousIntensityMinutes') or 0),
            'bb_max': bb.get('HIGHEST'), 'bb_min': bb.get('LOWEST'), 'stress': st.get('averageStressLevel'),
        }))

    drink = defaultdict(int)
    for x in load_list(A + '/HydrationLogFile_*.json'):
        d = ymd(x.get('calendarDate'))
        if d and x.get('valueInML'):
            drink[d] += x['valueInML']
    for d, ml in drink.items():
        her[d]['drinken_ml'] = int(ml)

    def take(pattern, fn):
        for x in load_list(M + '/' + pattern):
            d = ymd(x.get('calendarDate'))
            if d:
                pre[d].update(clean(fn(x)))

    # gereedheid: per dag het laatste record (Garmin rekent na elke activiteit opnieuw); recoveryTime is in minuten
    last = {}
    for x in load_list(M + '/TrainingReadinessDTO_*'):
        d = ymd(x.get('calendarDate'))
        if d and str(x.get('timestamp') or '') >= str((last.get(d) or {}).get('timestamp') or ''):
            last[d] = x
    for d, x in last.items():
        pre[d].update(clean({'gereed': x.get('score'), 'gereed_niveau': x.get('level'),
                             'hersteltijd_min': x.get('recoveryTime'), 'hersteltijd_ts': x.get('timestamp')}))
    take('MetricsAcuteTrainingLoad_*', lambda x: {'last_acuut': x.get('dailyTrainingLoadAcute'), 'last_chronisch': x.get('dailyTrainingLoadChronic'), 'acwr': num(x.get('dailyAcuteChronicWorkloadRatio')), 'acwr_status': x.get('acwrStatus')})
    take('RunRacePredictions_*', lambda x: {'pred_5k': x.get('raceTime5K'), 'pred_10k': x.get('raceTime10K'), 'pred_hm': x.get('raceTimeHalf'), 'pred_m': x.get('raceTimeMarathon')})
    take('MetricsMaxMetData_*', lambda x: {'vo2max': num(x.get('vo2MaxValue'))} if x.get('sport') == 'RUNNING' else {})
    take('TrainingHistory_*', lambda x: {'status': x.get('trainingStatus')})
    take('RunningTolerance_*', lambda x: {'tolerantie': x.get('acuteTolerance'), 'impact': x.get('acuteImpactLoad')})
    take('EnduranceScore_*', lambda x: {'uithouding': x.get('overallScore')})
    take('HillScore_*', lambda x: {'heuvel': x.get('overallScore')})
    for v in her.values():
        v['bron'] = 'garmin-export'
    for v in pre.values():
        v['bron'] = 'garmin-export'
    return her, pre


def by_month(items, key):
    out = defaultdict(dict)
    for k, v in items.items():
        d = v.get('d') if key == 'a' else k
        if d:
            out[d[:7]][k] = v
    return out


def main(xlsx, groot, outdir):
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    acts, tm = strava(xlsx)
    her, pre = garmin(groot)
    docs = {}
    for m, v in by_month(acts, 'a').items():
        docs[f'wh/activiteit/m/{m}'] = {'a': v, 'bijgewerkt_op': now}
    for m, v in by_month(her, 'd').items():
        docs[f'wh/herstel/m/{m}'] = {'d': v, 'bijgewerkt_op': now}
    for m, v in by_month(pre, 'd').items():
        docs[f'wh/prestatie/m/{m}'] = {'d': v, 'bijgewerkt_op': now}
    rng = lambda ks: [min(ks), max(ks)] if ks else None
    docs['wh/meta'] = {
        'versie': 1, 'bijgewerkt_op': now,
        'bronnen': {
            'strava': {'periode': rng([a['d'] for a in acts.values() if a.get('d')]), 'aantal': len(acts), 'tm': tm, 'via': 'Strava-Excel (eenmalig), daarna ochtendrun'},
            'garmin_herstel': {'periode': rng(list(her)), 'aantal': len(her), 'via': 'Garmin-export 21-12-2026, daarna athletedata'},
            'garmin_prestatie': {'periode': rng(list(pre)), 'aantal': len(pre), 'via': 'Garmin-export 21-12-2026, daarna athletedata'},
            'checkin': {'pad': 'app/checkins', 'via': 'app'},
            'eten': {'pad': 'food/<datum>', 'via': 'app'},
        },
        'tabellen': {
            'activiteit': 'wh/activiteit/m/<JJJJ-MM> -> a.<strava-id>',
            'herstel': 'wh/herstel/m/<JJJJ-MM> -> d.<datum>',
            'prestatie': 'wh/prestatie/m/<JJJJ-MM> -> d.<datum>',
            'rapport': 'wh/rapport/w/<JJJJ-Www>',
        },
    }
    os.makedirs(outdir, exist_ok=True)
    for path, doc in docs.items():
        with open(os.path.join(outdir, path.replace('/', '__') + '.json'), 'w', encoding='utf8') as f:
            json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
    print(len(acts), 'activiteiten,', len(her), 'herstel-dagen,', len(pre), 'prestatie-dagen,', len(docs), 'documenten')


if __name__ == '__main__':
    main(*sys.argv[1:4])
