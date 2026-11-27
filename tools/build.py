#!/usr/bin/env python3
"""Rebuild an importable WebSiCo archive (.ws_data) from `site/`.

usage: python3 tools/build.py [OUT.ws_data] [--target dev|prod|local|asis|URL] [--light]
                              [--with-prefs] [--site site] [--verify ORIGINAL.ws_data]

--target      host for the site's absolute links (default: dev = https://dev.baigneaux.fr;
              prod = https://www.baigneaux.fr; local = http://127.0.0.1:8080; asis = untouched).
              Sources keep the production URLs; see tools/urls.py.

Default: full archive WITHOUT data/ws_preferences.php. WebSiCo's import is a plain
`unzip -o` + SQL replay, so leaving the preferences out keeps the target site's own
preferences and admin password untouched (and the build needs no secret at all).

--light       only _mysql_dump + files that are new/changed vs the base export
              (existing files stay on the server: unzip never deletes, and the purge only
              removes files that are no longer referenced). Much smaller upload.
--with-prefs  include data/ws_preferences.php, re-injecting the password hash from
              secrets/ws_pwd (or env WS_PWD). Needed only for a byte-identical rebuild.
--verify F    fail unless the output is byte-identical to F (use with --with-prefs --target asis).
--no-root     leave out the site-root files (see below).

Site-root files: everything in site/root/ (robots.txt, favicon.ico, apple-touch-icon*.png) plus a
sitemap.xml generated from the published pages (no_robots = 0) are added at the archive root.
The import is a plain `unzip -o` in the site directory, so they land next to index.php, where
Apache serves them directly (.htaccess only rewrites missing files). Exports never contain them
and the purge ignores the site root: they stay in place until replaced. The sitemap always
lists https://www.baigneaux.fr URLs (it is only meaningful in production).

Unchanged files keep their original zip metadata (order, dates, owner).
"""
import sys, os, json, hashlib, subprocess, shutil, tempfile, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wsdata import Dump
from codec import dec_cell
import urls

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def build_dump(site, base=None):
    layout = json.load(open(os.path.join(site, 'layout.json'), encoding='utf-8'))
    lines = []
    for e in layout:
        if 'raw' in e: lines.append(['RAW', e['raw'].encode('utf-8')]); continue
        j = json.load(open(os.path.join(site, e['file']), encoding='utf-8'))
        if base: j = urls.rewrite_json(j, base)
        cells = []
        for c in j['row']:
            if isinstance(c, dict) and '$file' in c:
                cells.append(open(os.path.join(site, c['$file']), 'rb').read())
            else:
                cells.append(dec_cell(c))
        lines.append(['INSERT', j['table'], cells])
    d = Dump(b''); d.lines = lines
    return d.to_bytes()

def sitemap(site):
    """sitemap.xml of the published, indexable pages (production URLs)."""
    import glob
    from xml.sax.saxutils import escape
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for f in sorted(glob.glob(os.path.join(site, 'pages', '*.json'))):
        row = json.load(open(f, encoding='utf-8'))['row']
        root = row[-1].get('$php', {}) if isinstance(row[-1], dict) else {}
        if str(root.get('no_robots', '0')) == '1': continue
        url_id = row[2]
        loc = urls.CANONICAL + ('/' if url_id == 'home' else f'/{url_id}.html')
        out.append(f'  <url><loc>{escape(loc)}</loc></url>')  # pas de lastmod : les dates WebSiCo ne suivent pas les modifications
    out.append('</urlset>')
    return ('\n'.join(out) + '\n').encode('utf-8')

def password():
    pw = os.environ.get('WS_PWD')
    p = os.path.join(ROOT, 'secrets', 'ws_pwd')
    if not pw and os.path.exists(p): pw = open(p).read().strip()
    if not pw: sys.exit('missing password hash: put it in secrets/ws_pwd or WS_PWD (see README)')
    return pw.encode()

def main():
    ap = argparse.ArgumentParser(description='Build an importable .ws_data archive from site/')
    ap.add_argument('out', nargs='?')
    ap.add_argument('--target', default='dev')
    ap.add_argument('--site', default='site')
    ap.add_argument('--light', action='store_true')
    ap.add_argument('--with-prefs', action='store_true')
    ap.add_argument('--verify')
    ap.add_argument('--no-root', action='store_true')
    a = ap.parse_args()
    site = os.path.join(ROOT, a.site); verify = a.verify; base = urls.resolve(a.target)
    tag = a.target if a.target in urls.TARGETS or a.target == 'asis' else 'custom'
    out = os.path.abspath(a.out or os.path.join(ROOT, 'dist', time.strftime(f'baigneaux-{tag}-%Y%m%d-%H%M')
                                                + ('-light' if a.light else '') + '.ws_data'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    zm = json.load(open(os.path.join(site, 'zipmeta.json')))
    meta = {m['name']: m for m in zm['entries']}
    tmp = tempfile.mkdtemp(); stage = os.path.join(tmp, 'site'); os.makedirs(stage)
    shutil.copytree(os.path.join(site, 'data'), os.path.join(stage, 'data'))
    prefs = os.path.join(stage, 'data', 'ws_preferences.php')
    if os.path.exists(prefs):
        if a.with_prefs:
            t = open(prefs, 'rb').read().replace(b'__WS_PWD__', password())
            open(prefs, 'wb').write(t)
        else:
            os.remove(prefs)
    root_files = []
    if not a.no_root and not verify:
        rootdir = os.path.join(site, 'root')
        for nm in sorted(os.listdir(rootdir)) if os.path.isdir(rootdir) else []:
            shutil.copy2(os.path.join(rootdir, nm), os.path.join(stage, nm)); root_files.append(nm)
        open(os.path.join(stage, 'sitemap.xml'), 'wb').write(sitemap(site)); root_files.append('sitemap.xml')
    dump = build_dump(site, base)
    open(os.path.join(stage, '_mysql_dump'), 'wb').write(dump)
    # order: original entries first, then new ones
    order = [n for n in meta if os.path.exists(os.path.join(stage, n.rstrip('/')))]
    known = set(order)
    for r, dirs, files in os.walk(stage):
        dirs.sort(); files.sort(); rel = os.path.relpath(r, stage)
        for nm in [x + '/' for x in dirs] + files:
            n = os.path.normpath(os.path.join(rel, nm)) + ('/' if nm.endswith('/') else '')
            if n in known or n in root_files or (n.endswith('/') and n.count('/') == 1): continue
            order.append(n)
    now = int(time.time()); changed = []
    for n in sorted(order, key=lambda x: -x.count('/')):
        p = os.path.join(stage, n.rstrip('/')); m = meta.get(n)
        same = False
        if m and not n.endswith('/'):
            h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
            same = (h == m.get('sha256'))
        elif m:
            same = True
        if not same and not n.endswith('/'): changed.append(n)
        mode = (m or {}).get('mode', 0o100644) & 0o7777
        os.chmod(p, mode)
        try: os.chown(p, (m or {}).get('uid', 100), (m or {}).get('gid', 101))
        except PermissionError: pass
        if n == '_mysql_dump' and not same and m:
            same = hashlib.sha256(open(p, 'rb').read()).hexdigest() == zm.get('dump_sha256')
        if same: os.utime(p, (m.get('atime', m['mtime']), m['mtime']))
        else: os.utime(p, (now, now))
    if a.light:
        order = [n for n in order if n in changed or n == '_mysql_dump']
    order += root_files
    if os.path.exists(out): os.remove(out)
    subprocess.run(['zip', '-q', '-@', out], cwd=stage, input='\n'.join(order).encode(), check=True)
    shutil.rmtree(tmp)
    print(f'built {out} ({os.path.getsize(out)} bytes, {len(order)} entries), links -> {base or "as is"}')
    print('changed vs export:', ', '.join(changed) if changed else 'nothing')
    if verify:
        same = open(verify, 'rb').read() == open(out, 'rb').read()
        print('VERIFY:', 'byte-identical to' if same else 'DIFFERENT from', verify)
        if not same: sys.exit(1)

if __name__ == '__main__':
    main()
