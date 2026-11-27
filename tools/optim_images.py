#!/usr/bin/env python3
"""Allège les images de site/data/images sans changer leur nom ni leur format.

usage: python3 tools/optim_images.py [--seuil 300] [--max 1600] [--dry-run] [FICHIERS...]

- JPEG : côté le plus long ramené à --max px (proportions conservées), réencodage qualité 82
  progressif ; seule l'orientation EXIF est gardée (les coordonnées GPS des photos de
  téléphone sont supprimées).
- PNG : réduction à 256 couleurs (libimagequant, `pip install imagequant`), transparence
  conservée, et même limite de taille.
- Seuls les fichiers de plus de --seuil Ko sont traités, et un fichier n'est remplacé que s'il
  gagne au moins 20 %.

Les noms ne changent pas : les éléments WebSiCo qui pointent vers ces fichiers restent valides.
Les largeurs/hauteurs d'affichage stockées dans les pages ne dépendent pas des pixels du
fichier (WebSiCo garde l'original dans `uploaded_image` et une copie réduite dans `value`).
Les documents (data/rawdata : scans, délibérations) ne sont pas touchés, pour rester lisibles.
À lancer avant `tools/build.py` ; l'archive légère n'embarque que les fichiers modifiés.
"""
import sys, os, io, glob, argparse
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIENTATION = 0x0112

def shrink(im, maxpx):
    if max(im.size) > maxpx:
        im = im.copy(); im.thumbnail((maxpx, maxpx), Image.LANCZOS)
    return im

def jpeg(path, maxpx):
    im = Image.open(path); im.load()
    exif = im.getexif(); orient = exif.get(ORIENTATION, 1)
    # dimensions « affichées » : une photo tournée par EXIF a largeur/hauteur inversées
    im = shrink(im.convert('RGB'), maxpx)
    keep = Image.Exif()
    if orient != 1: keep[ORIENTATION] = orient
    out = io.BytesIO()
    im.save(out, 'JPEG', quality=82, optimize=True, progressive=True, exif=keep.tobytes())
    return out.getvalue()

def png(path, maxpx):
    import imagequant
    im = Image.open(path); im.load()
    im = shrink(im.convert('RGBA'), maxpx)
    q = imagequant.quantize_pil_image(im, dithering_level=1.0, max_colors=256,
                                      min_quality=60, max_quality=90)
    out = io.BytesIO(); q.save(out, 'PNG', optimize=True)
    return out.getvalue()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='*')
    ap.add_argument('--seuil', type=int, default=300, help='Ko')
    ap.add_argument('--max', type=int, default=1600, help='px, côté le plus long')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    files = a.files or [f for f in
                        glob.glob(os.path.join(ROOT, 'site', 'data', 'images', '**', '*'), recursive=True)]
    before = after = n = 0
    for f in sorted(files):
        if not os.path.isfile(f) or os.path.getsize(f) < a.seuil * 1024: continue
        ext = f.lower().rsplit('.', 1)[-1]
        try:
            if ext in ('jpg', 'jpeg'): data = jpeg(f, a.max)
            elif ext == 'png': data = png(f, a.max)
            else: continue
        except Exception as e:
            print('ignoré', os.path.relpath(f, ROOT), e); continue
        old = os.path.getsize(f)
        if len(data) > old * 0.8: continue
        before += old; after += len(data); n += 1
        print(f'{old//1024:6d} -> {len(data)//1024:5d} Ko  {os.path.relpath(f, ROOT)}')
        if not a.dry_run:
            with open(f, 'wb') as fh: fh.write(data)
    print(f'{n} fichiers : {before/2**20:.1f} -> {after/2**20:.1f} Mo'
          + (' (simulation)' if a.dry_run else ''))

if __name__ == '__main__':
    main()
