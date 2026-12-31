"""Shared names and paths of the join step (bodies + clothes -> game files)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SHIPPED = os.path.join(ROOT, "Data", "Photoreal", "People")
OUT = os.environ.get("PR_PEOPLE_OUT", SHIPPED)                            # another folder for trials, so that nobody meets half-made files
TEX = os.path.join(OUT, "textures")
PARTS = os.path.join(SHIPPED, "parts")
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "people")
REVIEW = os.path.join(ROOT, "Data", "Photoreal", "_review", "people")
PY = os.path.join(ROOT, "Data", "Photoreal", "_cache", "outfits", "venv", "bin", "python")
IDS = ["tiund_lagleader", "tiund_netthrower", "tiund_thrownetter", "tiund_hornman", "tiund_smokeman", "tiund_watch", "islander_woman", "islander_oldman", "islander_gaelwoman"]
# material slots, in this order; all but the last are names today's importer (DragonPeopleImport.cpp) already knows
SLOTS = ["skin", "eyes", "lashes", "brows", "beard", "hair", "outfit", "outfit_masked", "cornea"]


def full(c):
    return c if "_" in c else ("islander_" if c in ("woman", "oldman", "gaelwoman") else "tiund_") + c
