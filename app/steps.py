"""Lecture des étapes d'une recette : quels ingrédients chaque étape mentionne.

Sert au mode cuisine, pour rappeler la quantité au moment où l'on s'en sert.
La correspondance est volontairement limitée aux ingrédients **de la recette
affichée** : « l'huile » ne peut désigner que la seule huile de la recette, ce
qui rend la reconnaissance partielle sûre sans dictionnaire ni configuration.
"""

from __future__ import annotations

import re
from collections import Counter

from .units import strip_accents


def _singular(word: str) -> str:
    """Dépluralisation minimale, suffisante pour du vocabulaire de cuisine."""
    if len(word) > 3 and word.endswith("aux"):
        return word[:-3] + "al"
    if len(word) > 3 and word.endswith(("s", "x")):
        return word[:-1]
    return word


def normalize_tokens(text: str) -> list[str]:
    """Découpe un texte en mots normalisés.

    Même traitement des deux côtés de la comparaison (nom d'ingrédient et texte
    de l'étape) : minuscules, œ -> oe, accents retirés, singulier.
    C'est aussi la base de la clé de dédoublonnage du référentiel
    (`ingredient_slug`), pour que « Œufs » dans une étape retrouve « œuf ».
    """
    value = (text or "").lower().replace("œ", "oe").replace("æ", "ae")
    value = strip_accents(value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return [_singular(word) for word in value.split()]


def _find(tokens: list[str], needle: list[str], consumed: list[bool]) -> int | None:
    """Position de `needle` dans `tokens`, en ignorant les mots déjà attribués."""
    if not needle or len(needle) > len(tokens):
        return None
    for start in range(len(tokens) - len(needle) + 1):
        window = range(start, start + len(needle))
        if any(consumed[index] for index in window):
            continue
        if all(tokens[index] == needle[offset] for offset, index in enumerate(window)):
            return start
    return None


def ingredients_by_step(steps: list[str], items: list) -> list[list]:
    """Pour chaque étape, les ingrédients qu'elle mentionne **pour la première fois**.

    La règle de première mention évite de réafficher « 20 g de beurre » à deux
    étapes différentes, ce qui se lirait comme 40 g au total.
    """
    named = []
    for item in items:
        tokens = normalize_tokens(item.ingredient.name)
        if tokens:
            named.append((item, tokens))

    # Un premier mot partagé par deux ingrédients ne peut pas les départager :
    # on exigera alors le nom complet (« huile d'olive » vs « huile de tournesol »).
    heads = Counter(tokens[0] for _, tokens in named)
    # Les noms les plus longs d'abord : « pomme de terre » doit gagner sur « pomme ».
    named.sort(key=lambda pair: len(pair[1]), reverse=True)

    result: list[list] = []
    announced: set[int] = set()

    for step in steps:
        tokens = normalize_tokens(step)
        consumed = [False] * len(tokens)
        found = []
        for item, name_tokens in named:
            if item.ingredient_id in announced:
                continue
            needle = name_tokens
            position = _find(tokens, needle, consumed)
            if position is None and len(name_tokens) > 1 and heads[name_tokens[0]] == 1:
                needle = name_tokens[:1]  # « la levure » pour « levure chimique »
                position = _find(tokens, needle, consumed)
            if position is None:
                continue
            for index in range(position, position + len(needle)):
                consumed[index] = True
            found.append(item)
        for item in found:
            announced.add(item.ingredient_id)
        found.sort(key=lambda item: item.position)
        result.append(found)

    return result
