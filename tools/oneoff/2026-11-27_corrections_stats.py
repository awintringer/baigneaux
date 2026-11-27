#!/usr/bin/env python3
"""27/11/2026 — Corrections relevées dans les statistiques du serveur (sept.–nov. 2026).

1. Liens mail cassés : `href="&quot;mailto:…"` (guillemet en trop, collé depuis un traitement de
   texte) donnait une adresse relative `/"mailto:…` en 404 au lieu d'ouvrir la messagerie.
   Corrigé dans toutes les pages, modèles et brouillons.
2. Comptes rendus du conseil en Word (.doc/.docx) : convertis en PDF (LibreOffice), lisibles sur
   tous les téléphones sans application ; les liens de téléchargement (WssDownload) suivent.
   Les anciens fichiers Word ne sont plus référencés : la purge de WebSiCo les retire à l'import.

Rejouable sur un export frais (idempotent). Images : voir tools/optim_images.py ;
robots.txt, sitemap.xml et icônes à la racine : voir site/root/ et tools/build.py.
"""
import os, sys, glob, json, re, subprocess, tempfile, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SITE = os.path.join(ROOT, 'site')
RAW = os.path.join(SITE, 'data', 'rawdata')
JSONS = sorted(glob.glob(os.path.join(SITE, d, '*.json')) for d in ('pages', 'models', 'drafts'))
JSONS = [f for g in JSONS for f in g]

# ---------- 1. liens mailto ----------
BAD = re.compile(r'href=\\"(?:&quot;|%22)+(mailto:)')
n_mail = 0
for f in JSONS:
    t = open(f, encoding='utf-8').read()
    t2, k = BAD.subn(r'href=\\"\1', t)
    if k:
        open(f, 'w', encoding='utf-8').write(t2); n_mail += k
        print(f'mailto corrigé x{k} : {os.path.relpath(f, ROOT)}')

# ---------- 2. Word -> PDF ----------
def walk(n):
    if isinstance(n, dict):
        yield n
        for v in n.values(): yield from walk(v)
    elif isinstance(n, list):
        for v in n: yield from walk(v)

def pdf_name(name):
    return re.sub(r'\.docx?$', '.pdf', name, flags=re.I)

converted = {}
for f in JSONS:
    j = json.load(open(f, encoding='utf-8')); touched = False
    for n in walk(j):
        if n.get('$class') != 'WssDownload' or not isinstance(n.get('data_filename'), dict): continue
        pair = n['data_filename'].get('$arr') or []
        # WebSiCo : tableau [nom d'origine => fichier sur le serveur]
        if not pair or not re.search(r'\.docx?$', pair[0][1], re.I): continue
        orig, stored = pair[0]
        new = pdf_name(stored)
        if stored not in converted:
            src = os.path.join(RAW, stored)
            if not os.path.exists(os.path.join(RAW, new)):
                if not os.path.exists(src):
                    print('ABSENT, non converti :', stored); continue
                tmp = tempfile.mkdtemp()
                subprocess.run(['soffice', '--headless', '--convert-to', 'pdf', '--outdir', tmp, src],
                               check=True, capture_output=True)
                shutil.move(os.path.join(tmp, os.path.basename(new)), os.path.join(RAW, new))
                shutil.rmtree(tmp)
            converted[stored] = new
        pair[0] = [pdf_name(orig), new]
        touched = True
    if touched:
        with open(f, 'w', encoding='utf-8') as fh:
            json.dump(j, fh, ensure_ascii=False, indent=1); fh.write('\n')
        print('téléchargements Word -> PDF :', os.path.relpath(f, ROOT))
for old in converted:
    still = any(old in open(f, encoding='utf-8').read() for f in JSONS)
    if not still and os.path.exists(os.path.join(RAW, old)): os.remove(os.path.join(RAW, old))
print(f'ok : {n_mail} lien(s) mail, {len(converted)} document(s) Word converti(s)')
