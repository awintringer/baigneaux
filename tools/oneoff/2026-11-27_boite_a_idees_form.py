#!/usr/bin/env python3
"""27/11/2026 — Boîte à idées : le bouton « Envoyer » ne faisait rien.

Cause : le WssForm créé le 29/10 portait le drapeau « conteneur vertical » (WS_VERTICAL_CONTAINER).
WebSiCo affiche alors un conteneur système orienté en <div>, sans la balise <form> ni son
script de contrôle (WsContainer::Display n'utilise le préfixe « <form » que pour un conteneur
utilisateur, non orienté). Le bouton était donc un bouton orphelin : aucun envoi.
Les tests du 29/10 postaient directement les champs au serveur, sans passer par le navigateur.

Correctif : le formulaire redevient un conteneur utilisateur non orienté (comme ceux que crée
l'éditeur), et ses champs sont regroupés dans un conteneur système vertical. Idempotent.
"""
import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from sitelib import new_id, SITE

WS_HORIZONTAL, WS_VERTICAL, WS_SYSTEM, WS_CONTAINER = 1, 2, 16, 8192
ORIENT = WS_HORIZONTAL | WS_VERTICAL
PATH = os.path.join(SITE, 'pages', 'p332-boite-a-idees.json')

def walk(n):
    if isinstance(n, dict):
        yield n
        for v in n.values(): yield from walk(v)
    elif isinstance(n, list):
        for v in n: yield from walk(v)

j = json.load(open(PATH, encoding='utf-8'))
forms = [n for n in walk(j) if n.get('$class') == 'WssForm']
assert len(forms) == 1, forms
form = forms[0]
if form['properties'] & ORIENT:
    fields = form['contents']
    for i, f in enumerate(fields): f['index'] = i
    form['properties'] &= ~ORIENT
    form['contents'] = [{
        '$class': 'WsContainer', 'valign': None, 'model_id': 0, 'contents': fields,
        'id': new_id('Z'), 'properties': WS_CONTAINER | WS_SYSTEM | WS_VERTICAL,
        'owner': {'$owner': 'R'}, 'index': 0, 'user_style': 0, 'more_classes': '',
        'embedded_css_rules': ''}]
    with open(PATH, 'w', encoding='utf-8') as fh:
        json.dump(j, fh, ensure_ascii=False, indent=1); fh.write('\n')
    print('formulaire corrigé : propriétés', form['properties'])
else:
    print('déjà correct')
