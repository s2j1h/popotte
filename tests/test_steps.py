"""Détection des ingrédients mentionnés dans chaque étape (mode cuisine)."""

from sqlalchemy import select

from app.db import db
from app.models import Recipe, RecipeIngredient
from app.seed import get_or_create_ingredient
from app.steps import ingredients_by_step, normalize_tokens


def make_recipe(title, instructions, items):
    recipe = Recipe(title=title, servings=4, instructions=instructions)
    db.add(recipe)
    db.flush()
    for position, (name, quantity, unit) in enumerate(items):
        ingredient = get_or_create_ingredient(name)
        recipe.items.append(
            RecipeIngredient(
                ingredient_id=ingredient.id, quantity=quantity, unit=unit, position=position
            )
        )
    db.flush()
    return recipe


def names_by_step(recipe):
    return [
        [item.ingredient.name for item in step]
        for step in ingredients_by_step(recipe.steps, recipe.items)
    ]


def test_normalisation_identique_des_deux_cotes():
    # les mots de 3 lettres ou moins sont laissés intacts : moins de faux positifs
    assert normalize_tokens("Les œufs battus") == ["les", "oeuf", "battu"]
    assert normalize_tokens("pommes de terre") == ["pomme", "de", "terre"]
    assert normalize_tokens("") == []


def test_omelette_du_jeu_dessai(app):
    recipe = db.scalar(select(Recipe).where(Recipe.title == "Omelette aux champignons"))
    steps = names_by_step(recipe)
    assert "champignon de Paris" in steps[0]  # « émincer les champignons » : mot-tête
    assert "huile d'olive" in steps[1]
    assert "œuf" in steps[2]
    assert "beurre" in steps[3]
    assert "persil" in steps[4]


def test_une_quantite_nest_rappelee_qua_sa_premiere_mention(app):
    """L'omelette parle des œufs aux étapes 3 et 4 : 6 œufs, pas 12."""
    recipe = db.scalar(select(Recipe).where(Recipe.title == "Omelette aux champignons"))
    steps = names_by_step(recipe)
    assert "œuf" in steps[2]
    assert "œuf" not in steps[3]


def test_mot_tete_quand_il_est_sans_ambiguite(app):
    recipe = db.scalar(select(Recipe).where(Recipe.title == "Gâteau au yaourt"))
    steps = names_by_step(recipe)
    assert "yaourt nature" in steps[1]  # « verser le yaourt »
    assert "huile de tournesol" in steps[2]  # « et l'huile »
    assert "levure chimique" in steps[3]  # « et la levure »


def test_mot_tete_ambigu_nest_pas_devine(app):
    """Deux huiles dans la recette : « l'huile » seul ne tranche pas."""
    recipe = make_recipe(
        "Ambiguë",
        "Verser l'huile dans la poêle.\nFinir avec l'huile d'olive.",
        [("huile d'olive", 2, "c. à soupe"), ("huile de tournesol", 10, "cl")],
    )
    steps = names_by_step(recipe)
    assert steps[0] == []
    assert [item.ingredient.name for item in ingredients_by_step(recipe.steps, recipe.items)[1]] == [
        "huile d'olive"
    ]


def test_le_nom_le_plus_long_gagne(app):
    """« pommes de terre » ne doit pas être attribué à « pomme »."""
    recipe = make_recipe(
        "Deux pommes",
        "Éplucher les pommes de terre.",
        [("pomme", 2, "pièce"), ("pomme de terre", 1, "kg")],
    )
    assert names_by_step(recipe) == [["pomme de terre"]]


def test_etape_sans_ingredient(app):
    recipe = db.scalar(select(Recipe).where(Recipe.title == "Poulet rôti et pommes de terre"))
    steps = names_by_step(recipe)
    assert steps[0] == []  # « Préchauffer le four à 200 °C. »
    assert "pomme de terre" in steps[1]
    assert {"ail", "thym"} <= set(steps[3])
    assert "pomme de terre" not in steps[3]  # déjà annoncée à l'étape 2
