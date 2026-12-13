#!/usr/bin/env python3
import hashlib,json,re,ssl,urllib.request
from datetime import datetime,timezone
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[2]
REG=ROOT/'partener-eu'/'ingest'/'mff_2028_source_registry.json'
STATE=ROOT/'partener-eu'/'ingest'/'state'/'mff_2028_health.json'
UA='Mozilla/5.0 CIVORA-PARTENER-EU/1.0 (+mff-2028-validation)'

MAX_RESPONSE_BYTES = 3000000

def now(): return datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
def sem(raw,ctype):
    if 'html' not in (ctype or '').lower(): return raw
    t=raw.decode('utf-8','ignore')
    t=re.sub(r'<script\b[^>]*>.*?</script>',' ',t,flags=re.I|re.S)
    t=re.sub(r'<style\b[^>]*>.*?</style>',' ',t,flags=re.I|re.S)
    t=re.sub(r'<[^>]+>',' ',t)
    t=re.sub(r'\s+',' ',t).strip()
    return t.encode()
def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':UA,'Accept':'text/html,application/xhtml+xml,*/*;q=0.8','Accept-Encoding':'identity'})
    with urllib.request.urlopen(req,timeout=25,context=ssl.create_default_context()) as r:
        final_url = r.geturl()
        ctype = r.headers.get('content-type') or ''
        # Only a complete HTML representation from the registered HTTPS origin
        # can advance the watch digest; transport success alone is insufficient.
        origin, final = urlsplit(url), urlsplit(final_url)
        if (origin.scheme, origin.netloc) != (final.scheme, final.netloc) or final.scheme != 'https':
            raise ValueError('MFF response origin differs from registered HTTPS origin')
        # A same-origin homepage/login/error redirect is not the registered document.
        if (origin.path, origin.query) != (final.path, final.query):
            raise ValueError('MFF response document differs from registered endpoint')
        if r.status != 200 or ctype.split(';', 1)[0].strip().lower() not in ('text/html', 'application/xhtml+xml'):
            raise ValueError('MFF response is not a full HTML representation')
        # urllib does not decode arbitrary Content-Encoding before hashing.
        encoding = (r.headers.get('content-encoding') or 'identity').strip().lower()
        if encoding != 'identity':
            raise ValueError('MFF response encoding is not identity')
        raw = r.read(MAX_RESPONSE_BYTES + 1)
        if not raw or len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError('MFF response empty or exceeds byte limit')
        declared = r.headers.get('content-length')
        if declared is not None and (not declared.isdecimal() or int(declared) != len(raw)):
            raise ValueError('MFF response length mismatch')
        # An exact official URL can still return a 200 WAF/login/error page.
        title_match = re.search(r'<title\b[^>]*>(.*?)</title\s*>', raw.decode('utf-8', 'replace'), flags=re.I|re.S)
        if title_match:
            title = re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]*>', ' ', title_match.group(1)))).strip().casefold()
            if title.startswith(('access denied', 'just a moment', 'verify you are human',
                                 'attention required', 'bot verification', 'sign in to',
                                 'service unavailable', 'page not found', 'forbidden', 'error 503')):
                raise ValueError('MFF response is a known interstitial/error page')
        s = sem(raw, ctype)
        if not s.strip():
            raise ValueError('MFF response has no semantic text')
        return {'ok':True,'http_status':r.status,'final_url':final_url,'bytes':len(raw),'raw_sha256':hashlib.sha256(raw).hexdigest(),'semantic_sha256':hashlib.sha256(s).hexdigest()}

def valid_digest(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None

def retain_review(row, prior, previous_observed_at, observed_at):
    """Keep unresolved watch signals and historical digest separate from current evidence."""
    if prior and any(prior.get(k) != row.get(k) for k in ('id', 'url', 'tier', 'class', 'stage')):
        raise ValueError('MFF source identity changed; review prior ledger before reuse')
    last = prior.get('last_known_semantic_sha256')
    last_at = prior.get('last_known_observed_at')
    if prior.get('ok') is True and prior.get('health') == 'PASS':
        last = prior.get('semantic_sha256')
        last_at = previous_observed_at
    if last is not None and not valid_digest(last):
        raise ValueError('invalid MFF historical semantic digest')
    pending = prior.get('review_required') is True
    row['semantic_hash_changed'] = False
    if row.get('ok') is True and row.get('health') == 'PASS':
        current = row.get('semantic_sha256')
        if not valid_digest(current):
            raise ValueError('invalid MFF current semantic digest')
        row['semantic_hash_changed'] = bool(last and last != current)
        last, last_at = current, observed_at
    else:
        row.pop('semantic_sha256', None)
    row['last_known_semantic_sha256'] = last
    row['last_known_observed_at'] = last_at
    row['review_required'] = pending or row['semantic_hash_changed']
    row['review_pending_since'] = (
        (prior.get('review_pending_since') or previous_observed_at) if pending
        else observed_at if row['semantic_hash_changed'] else None
    )
    row['auto_promote_legislative_stage'] = False
    row['open_call_authorized'] = False
    row['publish_authorized'] = False
    return row

def main():
    reg=json.loads(REG.read_text(encoding='utf-8')); prev={}; previous_observed_at=None
    if STATE.exists():
        previous=json.loads(STATE.read_text(encoding='utf-8'))
        rows=previous['sources']
        previous_observed_at=previous['observed_at']
        prev={x['id']:x for x in rows}
        if len(prev)!=len(rows):
            raise ValueError('duplicate MFF historical source identity')
    sources=reg['sources']
    ids=[src['id'] for src in sources]
    if not ids or any(not isinstance(i, str) or not i.strip() for i in ids) or len(set(ids))!=len(ids):
        raise ValueError('empty or invalid/duplicate MFF current source identity')
    if set(prev)-set(ids):
        raise ValueError('MFF source removal requires reviewed ledger migration')
    out={'schema_version':'1.0','observed_at':now(),'policy':'health-hash-stage-only-no-auto-adoption','sources':[]}
    for src in sources:
        row={'id':src['id'],'tier':src['tier'],'class':src['class'],'stage':src.get('stage'),'url':src['url']}
        try:
            row.update(fetch(src['url']))
            row['health']='PASS' if row['ok'] else 'FAIL'
        except Exception as e:
            row.update({'ok':False,'health':'FAIL','error':f'{type(e).__name__}: {e}','semantic_hash_changed':False,'review_required':False,'auto_promote_legislative_stage':False})
        out['sources'].append(retain_review(row, prev.get(src['id'],{}), previous_observed_at, out['observed_at']))
    out['summary']={'total':len(out['sources']),'pass':sum(x['health']=='PASS' for x in out['sources']),'fail':sum(x['health']=='FAIL' for x in out['sources']),'review_required':sum(bool(x.get('review_required')) for x in out['sources'])}
    STATE.parent.mkdir(parents=True,exist_ok=True); STATE.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(out['summary']))
if __name__=='__main__': main()
