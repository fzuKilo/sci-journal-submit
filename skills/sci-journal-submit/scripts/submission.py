"""Local-only journal submission inventory, comparison and checkpoints. Python 3.9+."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile

EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
FIG = re.compile(r"^(?:fig(?:ure)?[. _-]*|图)(\d+)([a-z]?)(?:[. _-]|$)", re.I)
LIMIT = 512 * 1024**2
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
HEAD = re.compile(r"^(abstract|summary|practical applications?|key\s*words?|introduction|background|data availability(?: statement)?|acknowledg[e]?ments?|funding(?: information)?|author contributions?|credit authorship contribution statement|declaration of competing interest[s]?|conflicts? of interest|disclaimer|摘要|关键词|引言|作者贡献|基金项目|利益冲突)(?:\s*[:：.]\s*|\s*$)(.*)$", re.I)
STAGES = ('identified','files','questionnaire','metadata','proof','handoff','pending','submitted','unknown')


def norm(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())


def digest(b):
    return sha256(b).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, obj):
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')
    os.replace(f.name, path)


def selected_files(src):
    if src.is_symlink():
        raise ValueError("Use an explicit source, not a symlink.")
    if src.is_dir():
        total = 0
        for item in sorted(src.iterdir()):
            if item.name.startswith(('.', '~$')):
                continue
            if item.is_symlink() or not item.is_file():
                raise ValueError("Use a clean, flat directory of regular files.")
            total += item.stat().st_size
            if total > LIMIT:
                raise ValueError("Bundle exceeds 512 MiB. Review oversized files separately.")
            yield item.name, item.read_bytes()
    else:
        with ZipFile(src) as z:
            if sum(i.file_size for i in z.infolist()) > LIMIT or len(z.infolist()) > 500:
                raise ValueError("Large archive: inspect separately.")
            for i in z.infolist():
                parts = i.filename.replace('\\','/').split('/')
                if '..' in parts or not parts[0] or stat.S_ISLNK(i.external_attr >> 16):
                    raise ValueError("Unsafe archive entry.")
                if i.is_dir() or any(p.startswith(('.', '~$', '__MACOSX')) for p in parts):
                    continue
                yield parts[-1], z.read(i)


def classify(name, main, letter):
    stem = Path(name).stem
    if name == main:
        return 'Manuscript'
    if name == letter:
        return 'Cover Letter'
    if re.search(r'(^|[ _.-])(review|checklist|preview|proof|notes|readme)([ _.-]|$)|核对|说明|校样|审阅', stem, re.I):
        return 'Review locally'
    if FIG.match(name) and Path(name).suffix.lower() in {'.tif','.tiff','.eps','.ps','.pdf','.png','.jpg','.jpeg','.svg'}:
        return 'Figure'
    if Path(name).suffix.lower() not in {'.doc','.docx','.rtf','.odt','.tex','.pdf'}:
        return 'Review locally'
    if re.search(r'cover[ _-]*letter|投稿信', stem, re.I):
        return 'Cover Letter'
    if re.search(r'^(manuscript|main)(?:[ _.-]|$)|^主稿', stem, re.I):
        return 'Manuscript'
    return 'Review locally'


def paragraphs(data):
    with ZipFile(BytesIO(data)) as z:
        i = z.getinfo('word/document.xml')
        if i.file_size > 32 * 1024**2:
            raise ValueError("Inspect large DOCX manually.")
        root = ET.fromstring(z.read(i))
    result = []
    for p in root.iter(W+'p'):
        line = norm(''.join(el.text or '' if el.tag == W+'t' else ' ' if el.tag in (W+'tab', W+'br') else '' for el in p.iter()))
        if line:
            result.append(line)
    return result


def extract(ps):
    fields, evidence = {}, {}
    first = None
    for i, text in enumerate(ps):
        m = HEAD.match(text)
        if not m:
            continue
        key, value = m[1].lower(), m[2]
        if key in ('abstract','summary','摘要'):
            first = i if first is None else first
            key = 'abstract'
        if key in ('keywords','key words','keyword','key word','关键词'):
            key = 'keywords'
        if key in ('introduction','引言','background'):
            continue
        if not value and i+1 < len(ps) and not HEAD.match(ps[i+1]):
            value = ps[i+1]
        if value:
            value = re.split(r'\s+(?=(?:Practical Applications?|Key\s*words?|关键词)\s*[:：])', value, flags=re.I)[0]
            fields.setdefault(key, value)
        evidence.setdefault(key, []).append(i+1)
    front = ps[:first if first is not None else min(10, len(ps))]
    corr = [p for p in front if re.search('corresponding author|correspondence|通讯作者',p,re.I)]
    corr_mails = sorted(set(e for p in corr for e in EMAIL.findall(p)))
    return dict(title=front[0] if front else '', byline_and_affiliations=front[1:],
                corresponding_email=corr_mails[0] if len(corr_mails)==1 else '',
                contact_candidates=corr, sections=fields, paragraph_numbers=evidence,
                abstract_words=len(fields.get('abstract','').split()),
                funding_and_disclosure_evidence=[p for p in ps if re.search(r'\b(?:grant number|grant no|funded by|supported by|ChatGPT|generative AI)\b|资助|基金号',p,re.I)][:12])


def prep(args):
    root, src = args.work, args.source
    if src.is_dir() and src.resolve() in root.resolve().parents:
        raise ValueError("Work directory must be outside the source.")
    if root.exists():
        raise ValueError("Work directory exists. Use a new revision; do not overwrite checkpoints.")
    items, docs, issues, names = [], {}, [], set()
    for name, data in selected_files(src):
        tag = unicodedata.normalize('NFC', name).casefold()
        if tag in names or ':' in name or not name.strip() or any(ord(c)<32 for c in name):
            raise ValueError("Ambiguous, duplicate or unsafe name: "+repr(name))
        names.add(tag)
        kind = classify(name, args.main, args.cover)
        if not data:
            issues.append("Empty file: "+name)
        if kind == 'Review locally':
            issues.append('Unassigned; do not upload: '+name)
        item = dict(name=name, kind=kind, bytes=len(data), sha256=digest(data))
        if kind == 'Figure':
            m = FIG.match(name)
            item['number'] = int(m[1])
            item['panel'] = m[2].lower()
        if kind in ('Manuscript','Cover Letter') and name.lower().endswith('.docx'):
            docs[name] = paragraphs(data)
        items.append((item,data))
    for explicit in [args.main, args.cover]:
        if explicit and explicit not in [i['name'] for i,_ in items]:
            raise ValueError("Requested filename not found: "+explicit)
    if args.main and args.main == args.cover:
        raise ValueError("Main and cover files must be different.")
    main = [i['name'] for i,_ in items if i['kind']=='Manuscript']
    cover = [i['name'] for i,_ in items if i['kind']=='Cover Letter']
    if len(main)!=1 or len(cover)>1:
        raise ValueError("Need exactly one manuscript and at most one cover. Use an isolated, current packet.")
    if len({i['sha256'] for i,_ in items}) != len(items):
        issues.append('Duplicate file content: check versions.')
    ps = docs.get(main[0], [])
    meta = extract(ps)
    if not meta['title'] or not meta['abstract_words']:
        issues.append('Title or abstract not extracted: read source manually.')
    if not meta['corresponding_email']:
        issues.append('Verify corresponding author manually (may be blinded).')
    if cover and meta['corresponding_email']:
        addrs = EMAIL.findall(' '.join(docs.get(cover[0],[])))
        if addrs and meta['corresponding_email'].lower() not in [e.lower() for e in addrs]:
            issues.append('Corresponding email differs between manuscript and cover.')
    figs = [(i['number'],i['panel']) for i,_ in items if i['kind']=='Figure']
    caps = {int(m[1]) for p in ps for m in [re.match(r'^(?:Fig(?:ure)?\.?\s*|图)(\d+)[.：:\s]', p, re.I)] if m}
    ids = {n for n,_ in figs}
    if len(set(figs))!=len(figs) or (ids and (min(ids)!=1 or max(ids)!=len(ids))):
        issues.append('Check figure sequence, duplicate numbers or panels.')
    if ids and caps and ids!=caps:
        issues.append('Caption numbers differ from supplied figure numbers.')
    manifest = [i for i,_ in sorted(items,key=lambda x:(x[0]['kind'], x[0].get('number',0), x[0]['name']))]
    record = dict(journal=args.journal, platform=args.platform, files=manifest, issues=issues, candidates=meta)
    root.mkdir(mode=0o700, parents=True)
    stage = root/'files'
    stage.mkdir(mode=0o700)
    for item,data in items:
        if item['kind']!='Review locally':
            (stage/item['name']).write_bytes(data)
    write_json(root/'packet.json', record)
    print(json.dumps(dict(staged=len(list(stage.iterdir())), figures=len(figs),
                          abstract_words=meta['abstract_words'], manual_review=issues),ensure_ascii=False))


def fingerprint(packet):
    return digest(json.dumps(packet, sort_keys=True, ensure_ascii=False).encode())


def stale_files(root, packet):
    found = {p.name: digest(p.read_bytes()) if p.is_file() and not p.is_symlink() else None
             for p in (root/'files').iterdir() if not p.name.startswith('.')}
    expected = {i['name']:i['sha256'] for i in packet['files'] if i['kind']!='Review locally'}
    return sorted(n for n in found.keys() | expected.keys() if n not in expected or found.get(n)!=expected[n])


def check(args):
    root = args.work
    packet = read_json(root/'packet.json')
    expected = {'journal':packet['journal'],'platform':packet['platform'],
                'title':packet['candidates']['title'],
                'abstract':packet['candidates']['sections'].get('abstract',''),
                'corresponding_email':packet['candidates']['corresponding_email']}
    if args.expected:
        extra = read_json(args.expected)
        if not isinstance(extra,dict):
            raise ValueError('Expected fields must be a JSON object.')
        if set(extra) & {'journal','platform','files'}:
            raise ValueError('Change packet identity or files through a new revision.')
        expected.update(extra)
    if args.proof:
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ValueError("Use Python with pypdf for optional proof screening, or review the proof manually.")
        reader=PdfReader(args.proof)
        txt=norm(' '.join(p.extract_text() or '' for p in reader.pages)).casefold()
        print(json.dumps({'pages':len(reader.pages),'text_found':bool(txt),
              'title_literal':bool(expected['title']) and norm(expected['title']).casefold() in txt,
              'corresponding_email_literal':bool(expected['corresponding_email']) and expected['corresponding_email'].lower() in txt,
              'warning':'Text screen only; inspect page images, submission type, anonymity and file visibility manually.'}))
    drift = stale_files(root,packet)
    res = dict(changed_local=drift, packet_review=packet['issues'], missing=[], different=[], same=[])
    log = root/'progress.jsonl'
    if log.exists():
        entries=[json.loads(l) for l in log.read_text().splitlines() if l.strip()]
        if entries:
            res['last']=entries[-1]
            res['checkpoint_stale']=bool(drift or res['last']['packet']!=fingerprint(packet))
    if args.observed:
        seen = read_json(args.observed)
        if not isinstance(seen,dict) or not isinstance(seen.get('files',[]),list) or any(
                not isinstance(row,dict) for row in seen.get('files',[])):
            raise ValueError('Use a JSON object with a list of file records.')
        for k,v in expected.items():
            if k not in seen or v is None or v=='' or seen[k] is None:
                res['missing'].append(k)
                continue
            a,b = v,seen[k]
            if isinstance(a,str) and isinstance(b,str):
                a,b = norm(a),norm(b)
                if k=='corresponding_email':
                    a,b = a.lower(),b.lower()
            equal = (type(a) is type(b) and a==b)
            res['same' if equal else 'different'].append(k)
        files = [i for i in packet['files'] if i['kind']!='Review locally']
        if 'files' not in seen:
            res['missing'].append('files')
        else:
            def pairs(rows):
                return Counter((x['name'],x['kind']) for x in rows)
            desired,actual=pairs(files),pairs(seen['files'])
            res['add_or_reclassify']=list((desired-actual).elements())
            res['unexpected_or_duplicate']=list((actual-desired).elements())
            res['figure_order_changed']=([x['name'] for x in files if x['kind']=='Figure']!=
                                         [x['name'] for x in seen['files'] if x['kind']=='Figure'])
            if desired!=actual or res['figure_order_changed']:
                res['different'].append('files')
            res['version_unverified']=[]
            indexed = {f['name']:f for f in files}
            for f in seen['files']:
                if f['name'] not in indexed:
                    continue
                if not f.get('sha256'):
                    res['version_unverified'].append(f['name'])
                elif f['sha256']!=indexed[f['name']]['sha256']:
                    res['different'].append('sha256:'+f['name'])
    print(json.dumps(res,ensure_ascii=False,indent=2))
    if drift or res['different'] or res['missing'] or res.get('checkpoint_stale'):
        return 2
    return 0


def checkpoint(args):
    packet = read_json(args.work/'packet.json')
    if stale_files(args.work,packet):
        raise ValueError('Files changed. Prepare a new revision and recheck online state.')
    if any(re.search(r'https?://|[?&](token|session|key)=|cookie:|password|[\r\n]',s,re.I)
           for s in (args.note,args.status,args.draft)):
        raise ValueError('Use short plain text only, never URLs, secrets or session data.')
    path = args.work/'progress.jsonl'
    record = dict(at=datetime.now(timezone.utc).isoformat(), journal=packet['journal'],
                  platform=packet['platform'], packet=fingerprint(packet), draft=args.draft,
                  stage=args.stage,status=args.status,note=args.note)
    if path.exists():
        last = json.loads(path.read_text().strip().splitlines()[-1])
        if last['packet']!=record['packet']:
            raise ValueError('Packet differs from checkpoint. Start a new revision.')
        if last['draft']!='unassigned' and last['draft']!=args.draft:
            raise ValueError('Different draft identifier; verify target first.')
        if last['stage']=='submitted' and args.stage!='submitted':
            raise ValueError('Already marked submitted. Check status; use a separate revision for revisions.')
    with path.open('a',encoding='utf-8') as fp:
        fp.write(json.dumps(record,ensure_ascii=False)+'\n')
    print('Local observation recorded. No portal action taken.')


def main():
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    subs=cli.add_subparsers(dest='action',required=True)
    for name,fn in [('prepare',prep),('check',check),('record',checkpoint)]:
        p=subs.add_parser(name)
        p.set_defaults(run=fn)
        p.add_argument('work',type=Path)
        if name=='prepare':
            p.add_argument('source',type=Path)
            p.add_argument('--journal',required=True)
            p.add_argument('--platform',choices=['EM','ScholarOne','Other'],required=True)
            p.add_argument('--main')
            p.add_argument('--cover')
        if name=='check':
            p.add_argument('--expected',type=Path)
            p.add_argument('--observed',type=Path)
            p.add_argument('--proof',type=Path)
        if name=='record':
            p.add_argument('--stage',choices=STAGES,required=True)
            p.add_argument('--draft',required=True)
            p.add_argument('--status',required=True)
            p.add_argument('--note',required=True)
    args=cli.parse_args()
    return args.run(args)


if __name__=='__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, BadZipFile, ET.ParseError, TypeError) as exc:
        sys.exit('Check input: '+str(exc))
