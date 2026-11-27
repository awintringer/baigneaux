#!/usr/bin/env python3
"""27/11/2026 — Comptes rendus du conseil municipal des 31 août et 5 octobre 2026.

Fournis en .docx par Adrien, convertis en PDF (LibreOffice) :
  site/data/rawdata/cr_31082026.pdf, site/data/rawdata/cr_05102026.pdf
- « Réunion du 31 août (à venir) » : la ligne existait sans fichier (lien vers le dossier
  data/rawdata/, 404) ; elle reçoit le PDF et perd la mention « à venir ».
- « Réunion du 5 octobre » : nouvelle ligne en tête de la liste 2026 (copie de la précédente).
Idempotent.
"""
import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from sitelib import Page, SITE

PATH = os.path.join(SITE, 'pages', 'p153-pv-conseil.json')
for f in ('cr_31082026.pdf', 'cr_05102026.pdf'):
    assert os.path.exists(os.path.join(SITE, 'data', 'rawdata', f)), f

def walk(n, par=None):
    if isinstance(n, dict):
        if '$class' in n: yield n, par
        for v in n.values(): yield from walk(v, n if '$class' in n else par)
    elif isinstance(n, list):
        for v in n: yield from walk(v, par)

def set_file(d, label, fname):
    d['value'] = d['decoded_value'] = label
    d['data_filename'] = {'$arr': [[fname, fname]]}

j = json.load(open(PATH, encoding='utf-8'))
downloads = [(n, p) for n, p in walk(j) if n['$class'] == 'WssDownload']
labels = {n['value']: n for n, _ in downloads}

aout = labels.get('Réunion du 31 août (à venir)') or labels.get('Réunion du 31 août')
set_file(aout, 'Réunion du 31 août', 'cr_31082026.pdf')

if 'Réunion du 5 octobre' not in labels:
    parent = next(p for n, p in downloads if n is aout)
    new = Page.clone(aout)
    set_file(new, 'Réunion du 5 octobre', 'cr_05102026.pdf')
    parent['contents'].insert(parent['contents'].index(aout), new)
    Page.reindex(parent)

with open(PATH, 'w', encoding='utf-8') as fh:
    json.dump(j, fh, ensure_ascii=False, indent=1); fh.write('\n')
print('ok')
