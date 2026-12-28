"""What ship.py exports."""
# cache name -> (file, texture size, alpha cut)
STATIC = {
    "gyr_perched": ("gyrfalcon_perched", 4096), "gannet_body": ("gannet_body", 1024), "gannet_wing_l": ("gannet_wing_l", 1024), "gannet_wing_r": ("gannet_wing_r", 1024),
    "kittiwake_body": ("kittiwake_body", 1024), "kittiwake_wing_l": ("kittiwake_wing_l", 1024), "kittiwake_wing_r": ("kittiwake_wing_r", 1024),
    "herring_lod1": ("herring_body", 1024), "herring": ("herring_hero", 4096), "herring_dead": ("herring_dead", 2048), "herring_dead_b": ("herring_dead_b", 2048), "herring_dried": ("herring_dried", 2048), "cod_dead": ("cod_dead", 2048), "cod_dead_b": ("cod_dead_b", 2048), "cod_dried": ("cod_dried", 2048),
    "gannet_standing": ("gannet_standing", 4096), "gannet_sitting": ("gannet_sitting", 4096), "kittiwake_standing": ("kittiwake_standing", 4096), "kittiwake_sitting": ("kittiwake_sitting", 4096),
    "kittiwake_on_nest": ("kittiwake_on_nest", 4096), "puffin_standing": ("puffin_standing", 4096), "puffin_swimming": ("puffin_swimming", 4096), "guillemot_standing": ("guillemot_standing", 4096),
    "guillemot_row": ("guillemot_row", 4096), "sea_eagle_perched": ("sea_eagle_perched", 4096), "raven_standing": ("raven_standing", 4096), "eider_male_standing": ("eider_male_standing", 4096),
    "eider_female_standing": ("eider_female_standing", 4096), "eider_male_swimming": ("eider_male_swimming", 4096), "eider_female_swimming": ("eider_female_swimming", 4096)}
# cache name -> (SK name, texture size, material slot)
SKINNED = {"gyr_flying": ("Gyrfalcon", 4096), "gannet_flying": ("Gannet", 4096), "kittiwake_flying": ("Kittiwake", 2048), "puffin_flying": ("Puffin", 2048), "raven_flying": ("Raven", 2048), "sea_eagle_flying": ("SeaEagle", 4096)}
