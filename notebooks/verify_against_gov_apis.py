# verify_against_gov_apis.py - independent check of david-medeiros.com against official U.S. government sources.
# Published by the National Public-Interest Evidence Archive (David D. Medeiros), December 7, 2026 (Release FEDWATCH1). License: CC BY 4.0.
# Twin of verify_against_gov_apis.ipynb (same code, cell by cell). Anyone can run it: Python 3.9+ standard library only, no key, no account,
# no personal data. It only READS public pages and public APIs; it sends nothing anywhere else and writes one result file next to itself.
#
#   python verify_against_gov_apis.py            # all checks
#   python verify_against_gov_apis.py --quick    # first 25 awards only
#
# What it checks (each result is PASS, DIFFERENT, NOT FOUND or NOT READ, with the URL it read and the time):
#   1. GAO decision B-415062, B-415062.2 (AdvanceMed Corporation): the live gao.gov page. gao.gov refuses scripted requests (HTTP 403) on many
#      networks; if so, the result says so and the script reads the Internet Archive's latest capture of the same page, labelled as an archived copy.
#   2. Every eCFR section cited on https://www.david-medeiros.com/statutory-remedy-blueprint/ : the current text from the official eCFR API
#      (ecfr.gov/api/versioner), and whether the operative words the page quotes appear in it.
#   3. Every medicaid.gov waiver page used on the site (/datasets/medicaid-waiver-record-links-2026-12-06.json): the page answers and still shows
#      the waiver's control number.
#   4. USAspending awards on https://www.david-medeiros.com/federal-award-reconciler/ : each award re-read on api.usaspending.gov; obligation,
#      period of performance and recipient compared with the site's "as of" snapshot (a later change is reported as DIFFERENT, not as an error).
#   5. SHA-256 of named live site files, recomputed and compared with the site's manifest /for-ai/manifest.json.
# A filing is not a finding. A matching hash proves the file is unchanged, not that its contents are true; that is what checks 1-4 are for.

# %% [cell 1] setup
import datetime, gzip, hashlib, html, json, re, sys, time, urllib.error, urllib.parse, urllib.request

SITE = 'https://www.david-medeiros.com'
UA = {'User-Agent': 'public-records-verifier/1.0 (independent check; read-only)', 'Accept': '*/*', 'Accept-Encoding': 'gzip'}   # eCFR requires compression
QUICK = '--quick' in sys.argv
RESULTS = []


def fetch(url, data=None, tries=3, timeout=90):
    """GET (or POST JSON) and return (status, bytes, final_url). Never raises."""
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                         headers=dict(UA, **({'Content-Type': 'application/json'} if data is not None else {})))
            with urllib.request.urlopen(req, timeout=timeout) as f:
                body = f.read()
                if (f.headers.get('Content-Encoding') or '').lower() == 'gzip':
                    body = gzip.decompress(body)
                return f.status, body, f.geturl()
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404, 410):
                return e.code, e.read(), url
            last = e.code
        except Exception as e:
            last = str(e)[:120]
        time.sleep(1.5 * (k + 1))
    return last, b'', url


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def record(check, item, result, url, detail=''):
    RESULTS.append({'check': check, 'item': item, 'result': result, 'url': url, 'detail': detail, 'read_utc': now()})
    print('%-10s %-12s %-60s %s' % (result, check, item[:60], detail[:110]))


def text_of(b):
    t = b.decode('utf-8', 'replace')
    t = re.sub(r'(?s)<script.*?</script>|<style.*?</style>', ' ', t)
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t))
    return norm(t)


def words_of(s):
    """lower-case words only: punctuation, dashes, quotes and paragraph marks do not count as differences"""
    return ' '.join(re.findall(r'[a-z0-9]+', norm(s)))


def norm(s):
    s = s.replace('“', '"').replace('”', '"').replace('’', "'").replace('‘', "'").replace('§', ' ').replace('\xa0', ' ')
    return re.sub(r'\s+', ' ', s).strip().lower()


# %% [cell 2] check 1: GAO B-415062
GAO = 'https://www.gao.gov/products/b-415062%2Cb-415062.2'
WANT = ['b-415062', 'advancemed', 'sustain']
st, b, _ = fetch(GAO)
if st == 200:
    t = text_of(b)
    miss = [w for w in WANT if w not in t]
    record('gao', 'B-415062 (live gao.gov)', 'PASS' if not miss else 'NOT FOUND', GAO, 'missing words: %s' % miss if miss else 'decision number, protester and outcome found')
else:
    record('gao', 'B-415062 (live gao.gov)', 'NOT READ', GAO, 'gao.gov answered HTTP %s to a scripted request; open the URL in a browser' % st)
    st2, b2, _ = fetch('https://archive.org/wayback/available?url=' + urllib.parse.quote('www.gao.gov/products/b-415062,b-415062.2'))
    snap = ((json.loads(b2 or b'{}').get('archived_snapshots') or {}).get('closest') or {}) if st2 == 200 else {}
    if snap.get('url'):
        st3, b3, _ = fetch(snap['url'].replace('http://', 'https://'))
        t = text_of(b3) if st3 == 200 else ''
        miss = [w for w in WANT if w not in t]
        record('gao', 'B-415062 (Internet Archive copy %s)' % snap.get('timestamp'), ('PASS' if not miss else 'NOT FOUND') if st3 == 200 else 'NOT READ',
               snap['url'], 'ARCHIVED COPY, not the live page; ' + ('missing words: %s' % miss if miss else 'decision number, protester and outcome found'))

# %% [cell 3] check 2: eCFR sections cited on the statutory remedy blueprint
st, b, _ = fetch(SITE + '/datasets/conflict-and-remedy-status-2026-12-07.json')
cites = json.loads(b)['citation_checks'] if st == 200 else []
st, b, _ = fetch('https://www.ecfr.gov/api/versioner/v1/titles.json')
asof = {t['number']: t['up_to_date_as_of'] for t in json.loads(b)['titles']} if st == 200 else {}
for c in cites:
    for u in (c['official_url'], c.get('second_url') or ''):
        m = re.match(r'https://www\.ecfr\.gov/current/title-(\d+)/section-([\d.]+)', u or '')
        if not m:
            continue
        title, sec = int(m.group(1)), m.group(2)
        api = 'https://www.ecfr.gov/api/versioner/v1/full/%s/title-%d.xml?section=%s' % (asof.get(title, 'current'), title, sec)
        st, b, _ = fetch(api)
        if st != 200:
            record('ecfr', c['citation'], 'NOT READ', api, 'HTTP %s' % st)
            continue
        t = words_of(text_of(b))
        if u != c['official_url']:   # second official URL (another section): read only, the quoted words belong to the first
            record('ecfr', c['citation'] + ' (second source)', 'PASS', api, 'section read (eCFR up to date as of %s)' % asof.get(title))
            continue
        quote = c.get('operative_words') or ''
        clauses = [x for x in (words_of(q) for q in re.split(r'\s*(?:\.\.\.|…|;|\. )\s*', quote)) if len(x) > 12]
        miss = [x for x in clauses if x not in t]
        record('ecfr', c['citation'], 'PASS' if not miss else 'DIFFERENT', api,
               ('operative words found, word for word (eCFR up to date as of %s)' % asof.get(title)) if clauses and not miss else
               ('section read; no operative words quoted to compare' if not clauses else
                '%d of %d quoted clauses not found word for word in the current text, first: "%s"' % (len(miss), len(clauses), miss[0][:100])))


# %% [cell 4] check 3: medicaid.gov waiver pages used on the site
st, b, _ = fetch(SITE + '/datasets/medicaid-waiver-record-links-2026-12-06.json')
rows = json.loads(b)['rows'] if st == 200 else []
for r in rows:
    st, b, fin = fetch(r['url'])
    if st != 200:
        record('medicaid', r['code'], 'NOT READ', r['url'], 'HTTP %s' % st)
        continue
    t = text_of(b)
    cn = (r.get('control_number_on_page') or '').lower()
    code = r['code'].split('.', 1)[-1].lower()
    ok = (cn and cn in t) or (code and code in t)
    record('medicaid', '%s %s' % (r['code'], r.get('page_title') or ''), 'PASS' if ok else 'DIFFERENT', r['url'],
           'control number %s shown' % (r.get('control_number_on_page') or r['code']) if ok else 'control number not shown on the page today')
    time.sleep(0.4)

# %% [cell 5] check 4: USAspending awards on the federal award reconciler
st, b, _ = fetch(SITE + '/datasets/federal-award-reconciler-2026-12-07.json')
rec = json.loads(b) if st == 200 else {'awards': []}
awards = rec.get('awards', [])[: (25 if QUICK else None)]
for a in awards:
    api = 'https://api.usaspending.gov/api/v2/awards/%s/' % a['generated_award_id']
    st, b, _ = fetch(api)
    if st != 200:
        record('usaspending', a['award_id'], 'NOT READ', api, 'HTTP %s' % st)
        continue
    d = json.loads(b)
    pop = d.get('period_of_performance') or {}
    live = {'total_obligation': d.get('total_obligation'), 'pop_end': pop.get('end_date'), 'recipient_uei': (d.get('recipient') or {}).get('recipient_uei')}
    diff = []
    if a.get('total_obligation') is not None and live['total_obligation'] is not None and abs(float(a['total_obligation']) - float(live['total_obligation'])) > 0.5:
        diff.append('obligation %s -> %s' % (a['total_obligation'], live['total_obligation']))
    if (a.get('pop_end') or '')[:10] != (live['pop_end'] or '')[:10]:
        diff.append('end %s -> %s' % (a.get('pop_end'), live['pop_end']))
    if a.get('recipient_uei') and live['recipient_uei'] and a['recipient_uei'] != live['recipient_uei']:
        diff.append('UEI %s -> %s' % (a['recipient_uei'], live['recipient_uei']))
    record('usaspending', '%s %s' % (a['award_id'], a.get('recipient_name') or ''), 'PASS' if not diff else 'DIFFERENT', api,
           'same as the site snapshot of %s' % rec.get('as_of') if not diff else 'changed since %s: %s' % (rec.get('as_of'), '; '.join(diff)))
    time.sleep(0.2)

# %% [cell 6] check 5: SHA-256 of named live site files against /for-ai/manifest.json
NAMED = ['datasets/federal-award-reconciler-2026-12-07.json', 'datasets/federal-award-reconciler-2026-12-07.csv',
         'datasets/company-federal-ids-crosswalk-2026-12-06.json', 'datasets/medicaid-waiver-record-links-2026-12-06.json',
         'datasets/conflict-and-remedy-status-2026-12-07.json', 'datasets/federal-program-integrity-award-obligations-fy2021-2027-2026-12-05.csv',
         'data/verify_against_gov_apis.py', 'data/archive-2026.sqlite']
st, b, _ = fetch(SITE + '/for-ai/manifest.json')
man = {e.get('path'): e for e in json.loads(b.decode('utf-8-sig')).get('files', []) if isinstance(e, dict)} if st == 200 else {}
for p in NAMED:
    e = man.get(p)
    st, b, _ = fetch(SITE + '/' + p + '?verify=' + str(int(time.time())))
    if st != 200:
        record('sha256', p, 'NOT READ', SITE + '/' + p, 'HTTP %s' % st)
        continue
    h = hashlib.sha256(b).hexdigest()
    if not e:
        record('sha256', p, 'NOT FOUND', SITE + '/for-ai/manifest.json', 'file not listed in the manifest; live SHA-256 %s' % h)
    else:
        record('sha256', p, 'PASS' if h == e.get('sha256') else 'DIFFERENT', SITE + '/' + p,
               'live SHA-256 equals the manifest (%d bytes)' % len(b) if h == e.get('sha256') else 'live %s, manifest %s' % (h[:16], (e.get('sha256') or '')[:16]))

# %% [cell 7] summary and result file
from collections import Counter
summary = Counter((r['check'], r['result']) for r in RESULTS)
for k in sorted(summary):
    print('%-12s %-10s %d' % (k[0], k[1], summary[k]))
out = {'tool': 'verify_against_gov_apis (david-medeiros.com, Release FEDWATCH1)', 'run_utc': now(), 'quick': QUICK,
       'summary': {'%s %s' % k: v for k, v in sorted(summary.items())}, 'results': RESULTS,
       'note': 'A filing is not a finding. DIFFERENT means the official source changed or differs from the site; read the detail and the URL.'}
name = 'verify_against_gov_apis_result_%s.json' % datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
json.dump(out, open(name, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
print('wrote', name)
