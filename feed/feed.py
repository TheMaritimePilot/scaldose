#!/usr/bin/env python3
"""Fetch live wind and water level forecasts for the Scheldt oil spill simulator.
Writes one compact JSON document (printed to stdout, and to feed.json next to this file).
Sources: Open-Meteo (wind, best-match models incl. KNMI HARMONIE / DWD ICON-D2),
Rijkswaterstaat Waterwebservices (water level forecast 'verwachting' and measurements, NAP)."""
import json, sys, os, datetime as dt, urllib.request, urllib.error
UTC = dt.timezone.utc
now = dt.datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
import time
def get(url, data=None, tries=5):
    for k in range(tries):
        req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None,
                                     headers={'Content-Type': 'application/json', 'User-Agent': 'scheldt-spill-sim'})
        try:
            with urllib.request.urlopen(req, timeout=90) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or k == tries - 1: raise
            time.sleep(20 * (k + 1))
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if k == tries - 1: raise
            time.sleep(15 * (k + 1))
# --- wind: three points along the river
PTS = [('Hemiksem', 51.15, 4.33), ('Antwerpen-Kallo', 51.26, 4.33), ('Doel-Bath', 51.36, 4.25)]
wind = None
try:
  w = get('https://api.open-meteo.com/v1/forecast?latitude=' + ','.join(str(p[1]) for p in PTS) +
          '&longitude=' + ','.join(str(p[2]) for p in PTS) +
          '&hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m&wind_speed_unit=kn&timezone=UTC&past_days=1&forecast_days=4')
  if isinstance(w, dict): w = [w]
  t0 = dt.datetime.fromisoformat(w[0]['hourly']['time'][0]).replace(tzinfo=UTC)
  wind = {'t0': t0.timestamp() / 3600, 'dt': 1, 'pts': []}
  for (n, la, lo), d in zip(PTS, w):
    h = d['hourly']
    wind['pts'].append({'n': n, 'la': la, 'lo': lo, 'kn': [round(v or 0, 1) for v in h['wind_speed_10m']],
                        'dir': [int(v or 0) for v in h['wind_direction_10m']], 'gust': [round(v or 0, 1) for v in h['wind_gusts_10m']]})
  wind['src'] = 'Open-Meteo'
except Exception as e:
  print('open-meteo failed:', e, file=sys.stderr)
if wind is None:  # backup: MET Norway locationforecast (ECMWF-based), resampled to hourly
  try:
    import math
    t0 = now - dt.timedelta(hours=1); wind = {'t0': t0.timestamp() / 3600, 'dt': 1, 'pts': [], 'src': 'MET Norway'}
    for n, la, lo in PTS:
      ts = get(f'https://api.met.no/weatherapi/locationforecast/2.0/complete?lat={la}&lon={lo}')['properties']['timeseries']
      S = [(dt.datetime.fromisoformat(x['time'].replace('Z', '+00:00')), x['data']['instant']['details']) for x in ts]
      kn, di, gu = [], [], []
      for k in range(78):
        t = t0 + dt.timedelta(hours=k)
        i = max([j for j in range(len(S)) if S[j][0] <= t] or [0]); a = S[i]; b = S[min(i + 1, len(S) - 1)]
        f = 0 if b[0] == a[0] else max(0, min(1, (t - a[0]).total_seconds() / (b[0] - a[0]).total_seconds()))
        sp = lambda d, key: d.get(key, d.get('wind_speed', 0)) / 0.514444
        kn.append(round(sp(a[1], 'wind_speed') * (1 - f) + sp(b[1], 'wind_speed') * f, 1))
        gu.append(round(sp(a[1], 'wind_speed_of_gust') * (1 - f) + sp(b[1], 'wind_speed_of_gust') * f, 1))
        da, db = a[1]['wind_from_direction'], b[1]['wind_from_direction']; dd = ((db - da + 540) % 360) - 180
        di.append(int((da + dd * f) % 360))
      wind['pts'].append({'n': n, 'la': la, 'lo': lo, 'kn': kn, 'dir': di, 'gust': gu})
  except Exception as e:
    print('met.no failed:', e, file=sys.stderr); wind = None
# --- water level: RWS, cm NAP -> cm LAT (LAT = NAP - offset)
NAP2LAT = {'antwerpen': 310, 'rilland.bath': 295}
def rws(code, proc, start, end):
    q = {'Locatie': {'Code': code}, 'AquoPlusWaarnemingMetadata': {'AquoMetadata': {'Compartiment': {'Code': 'OW'}, 'Grootheid': {'Code': 'WATHTE'}, 'ProcesType': proc}},
         'Periode': {'Begindatumtijd': start.strftime('%Y-%m-%dT%H:%M:%S.000+00:00'), 'Einddatumtijd': end.strftime('%Y-%m-%dT%H:%M:%S.000+00:00')}}
    out = {}
    for wl in get('https://ddapi20-waterwebservices.rijkswaterstaat.nl/ONLINEWAARNEMINGENSERVICES/OphalenWaarnemingen', q).get('WaarnemingenLijst', []):
        if wl['AquoMetadata'].get('Hoedanigheid', {}).get('Code') != 'NAP': continue
        for m in wl['MetingenLijst']:
            v = m['Meetwaarde'].get('Waarde_Numeriek')
            if v is None or abs(v) > 2000: continue
            out[dt.datetime.fromisoformat(m['Tijdstip']).astimezone(UTC)] = v
    return out
wlv = {}
start = now - dt.timedelta(hours=24)
# Astronomical tide (RWS publishes it at Bath only) extends the surge forecast, which ends after about 48 h.
try: astro = {k: v for k, v in rws('rilland.bath', 'astronomisch', now - dt.timedelta(hours=1), now + dt.timedelta(hours=100)).items()}
except Exception as e: print('astronomisch', e, file=sys.stderr); astro = {}
def resample(ser, t, end):
    ks = sorted(ser); out = []; i = 0
    while t <= end:
        while i < len(ks) - 2 and ks[i + 1] < t: i += 1
        a, b = ks[i], ks[min(i + 1, len(ks) - 1)]
        f = 0 if b == a else (t - a).total_seconds() / (b - a).total_seconds()
        out.append(ser[a] + (ser[b] - ser[a]) * max(0, min(1, f))); t += dt.timedelta(minutes=10)
    return out
def fit_astro(fc):
    """Fit fc(t) = a*astro(t-lag)+b over the overlap; return (a, b, lag_steps) or None."""
    if len(astro) < 50 or len(fc) < 50: return None
    ak = sorted(astro); t0 = max(min(fc), ak[0] + dt.timedelta(hours=3)); t1 = min(max(fc), ak[-1])
    if t1 - t0 < dt.timedelta(hours=24): return None
    A = resample(astro, ak[0], ak[-1]); F = resample(fc, t0, t1); off = int((t0 - ak[0]).total_seconds() // 600)
    best = None
    for lag in range(-12, 13):
        X = [A[off + j - lag] for j in range(len(F)) if 0 <= off + j - lag < len(A)]
        if len(X) < len(F): continue
        n = len(F); mx = sum(X) / n; my = sum(F) / n
        sxx = sum((x - mx) ** 2 for x in X); a = sum((x - mx) * (y - my) for x, y in zip(X, F)) / sxx; b = my - a * mx
        err = sum((a * x + b - y) ** 2 for x, y in zip(X, F)) / n
        if best is None or err < best[3]: best = (a, b, lag, err)
    print('astro fit a=%.3f b=%.1f lag=%d min rms=%.1f cm' % (best[0], best[1], best[2] * 10, best[3] ** .5), file=sys.stderr)
    return best[:3]
for code, key in [('antwerpen', 'antwerpen'), ('rilland.bath', 'bath')]:
    ser = {}; fc = {}
    try: ser.update(rws(code, 'meting', start, now))
    except Exception as e: print('meting', code, e, file=sys.stderr)
    try:
        fc = {k: v for k, v in rws(code, 'verwachting', now - dt.timedelta(hours=1), now + dt.timedelta(hours=100)).items() if k >= now - dt.timedelta(minutes=10)}
        ser.update(fc)
    except Exception as e: print('verwachting', code, e, file=sys.stderr)
    if not ser: continue
    ks = sorted(ser); fcEnd = ks[-1]
    fit = fit_astro(fc)
    if fit:
        a, b, lag = fit; ak = sorted(astro); A = resample(astro, ak[0], ak[-1])
        def ast(t):
            i = int((t - ak[0]).total_seconds() // 600) - lag
            return a * A[i] + b if 0 <= i < len(A) else None
        resid = ser[fcEnd] - (ast(fcEnd) or ser[fcEnd]); t = fcEnd + dt.timedelta(minutes=10)
        while True:
            v = ast(t)
            if v is None: break
            w = max(0.0, 1 - (t - fcEnd).total_seconds() / 43200)  # surge residual fades out over 12 h
            ser[t] = v + resid * w; t += dt.timedelta(minutes=10)
        ks = sorted(ser)
    vals = [round(v + NAP2LAT[code]) for v in resample(ser, ks[0], ks[-1])]
    wlv[key] = {'t0': ks[0].timestamp() / 3600, 'dt': 1 / 6, 'v': vals, 'measuredUntil': now.timestamp() / 3600, 'forecastUntil': fcEnd.timestamp() / 3600}
# --- water temperature at Bath (RWS, OW T, deg C): drives evaporation
twat = None
try:
    q = {'Locatie': {'Code': 'rilland.bath'}, 'AquoPlusWaarnemingMetadata': {'AquoMetadata': {'Compartiment': {'Code': 'OW'}, 'Grootheid': {'Code': 'T'}}},
         'Periode': {'Begindatumtijd': (now - dt.timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%S.000+00:00'), 'Einddatumtijd': (now + dt.timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%S.000+00:00')}}
    ms = [m for wl in get('https://ddapi20-waterwebservices.rijkswaterstaat.nl/ONLINEWAARNEMINGENSERVICES/OphalenWaarnemingen', q).get('WaarnemingenLijst', []) for m in wl['MetingenLijst']
          if m['Meetwaarde'].get('Waarde_Numeriek') is not None and -2 < m['Meetwaarde']['Waarde_Numeriek'] < 35]
    if ms:
        ms.sort(key=lambda m: m['Tijdstip']); last = ms[-6:]
        twat = {'v': round(sum(m['Meetwaarde']['Waarde_Numeriek'] for m in last) / len(last), 1), 'at': dt.datetime.fromisoformat(last[-1]['Tijdstip']).timestamp() / 3600, 'src': 'RWS Bath'}
        print('water temperature %.1f C' % twat['v'], file=sys.stderr)
except Exception as e: print('water temperature', e, file=sys.stderr)
# --- upstream discharge of the Zeeschelde at Schelle (HIC, Waterbouwkundig Laboratorium / Vlaamse Waterweg)
# HIC's own Schelle series is computed afterwards and is not real time, so it is estimated from the gauged tributaries:
# Q_Schelle = 1.109 Melle (Zeeschelde) + 1.255 Eppegem (Zenne) + 7.535 Grobbendonk (Kleine Nete), 3-day means;
# fitted on HIC daily means 2018-2025 (r2 0.94, median error 12 %).
qup = None
try:
    HIC = 'https://hicws.vlaanderen.be/KiWIS/KiWIS?service=kisters&type=queryServices&datasource=4&format=json&request=getTimeseriesValues'
    fr = (now - dt.timedelta(hours=72)).strftime('%Y-%m-%dT%H:%M:%S')
    parts = {}
    for name, tsid, coef in [('Melle/Zeeschelde', 72583010, 1.109), ('Eppegem/Zenne', 66510010, 1.255), ('Grobbendonk/Kleine Nete', 67860010, 7.535)]:
        rows = [r[1] for r in get(HIC + '&ts_id=%d&from=%s' % (tsid, fr))[0]['data'] if r[1] is not None]
        if len(rows) < 48: raise ValueError('too few values for ' + name)
        parts[name] = (sum(rows) / len(rows), coef)
    q = sum(m * c for m, c in parts.values())
    qup = {'v': round(q), 'at': now.timestamp() / 3600, 'parts': {k: round(m, 1) for k, (m, c) in parts.items()},
           'src': 'HIC (hicws.vlaanderen.be), 3-daags gemiddelde van Melle, Eppegem en Grobbendonk, omgerekend naar Schelle'}
    print('discharge Schelle %.0f m3/s' % q, file=sys.stderr)
except Exception as e: print('discharge', e, file=sys.stderr)
doc = {'updated': dt.datetime.now(UTC).isoformat(timespec='minutes'), 'wind': wind, 'wl': wlv, 'q': qup, 'tw': twat,
       'src': 'Wind: ' + (('Open-Meteo (KNMI HARMONIE, DWD ICON and ECMWF best match)' if wind['src'] == 'Open-Meteo' else 'MET Norway locationforecast (ECMWF)') if wind else 'unavailable this run') + '. Water levels: Rijkswaterstaat Waterwebservices, measured and forecast (incl. surge) for about 48 h, then the astronomical tide fitted to that forecast; NAP converted to LAT (Antwerpen +3.10 m, Bath +2.95 m).' + (' Upstream discharge: HIC, estimated for Schelle from Melle, Zenne and Kleine Nete.' if qup else '')}
s = json.dumps(doc, separators=(',', ':'))
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'feed.json'), 'w').write(s)
print(s)
