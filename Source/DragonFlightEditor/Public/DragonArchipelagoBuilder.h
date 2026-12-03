#pragma once

#include "CoreMinimal.h"

class UTexture2D;
class UMaterial;
class UMaterialInterface;
class UStaticMesh;

struct FDragonBuildOptions
{
	/** Heightmap vertices per side: 4033 (laptop / Mac), 8129 (default), 16321 (max). 0 = pick for this machine. */
	int32 Res = 0;
	bool bTextures = true;
	bool bModels = true;
	bool bLandscape = true;
	bool bWater = true;
	/** Also place Water-plugin bodies (ocean, lakes, rivers). Their meshes need the interactive editor. */
	bool bWaterPlugin = false;
	bool bRivers = true;
	bool bSave = true;
	/** Only (re)import the dragon; leave textures, models and the map alone. */
	bool bDragonOnly = false;
	/** Only (re)import the Fulonimation Studios dragon (Data/Dragon/Fulo, Tools/DragonModel/export_fulo.py). */
	bool bDragonFulo = false;
	/** Build a Nanite representation of the landscape. At 8129^2 this needs ~16 GB in one go: off by default (24 GB machines thrash). */
	bool bLandscapeNanite = false;
	/** Only (re)import the village kit. */
	bool bVillageOnly = false;
	/** Only (re)import the hunt kit (Data/Hunt). */
	bool bHuntOnly = false;
	/** IMPL_People2: only (re)import the skeletal people (Data/People -> /Game/People). */
	bool bPeopleOnly = false;
	/** M4b: only (re)import the wildlife and lair kits (Data/Wildlife, Data/LairKit -> /Game/World/Wildlife, /Game/World/Lair) and copy their data. */
	bool bAnimalKitOnly = false;
	/** M6a: only (re)import the elkhound (Data/Hound -> /Game/Hunt/Hound; Tools/Hound/build_hound.py). */
	bool bHoundOnly = false;
	/** Only rebuild the materials (landscape, water, effects...) and copy the runtime data. */
	bool bMaterialsOnly = false;
	/** M3: only import the UI art (Content/UI maps -> /Game/UI, DXT1 + mips) and copy the runtime data. */
	bool bUiOnly = false;
	/** M3: with -VillageOnly, import only the kit meshes that are not in /Game/World/Village yet. */
	bool bVillageMissingOnly = false;
};

/**
 * Builds the whole playable world from files on disk, no hand work:
 *
 *   Data/Downloads/Textures  -> /Game/World/Textures   (Tools/fetch_assets.py)
 *   Data/Downloads/Models    -> /Game/World/Models     (glTF, Nanite on)
 *   code                     -> /Game/World/Materials  (landscape, foliage, rock, plasma)
 *   Data/World/Heightmap_N   -> Landscape, 45 km square (Tools/WorldBake)
 *   Data/World/World.json    -> ocean, lakes, rivers, spawn
 *   -> /Game/Maps/Archipelago
 *
 * Run it from the editor (Tools > Dragon Flight > Build Archipelago, or the
 * console: Dragon.BuildArchipelago 8129) or headless:
 *   UnrealEditor-Cmd DragonFlight.uproject -run=BuildArchipelago -Res=8129
 */
class DRAGONFLIGHTEDITOR_API FDragonArchipelagoBuilder
{
public:
	static bool Build(const FDragonBuildOptions& Options);

	// Steps, public so they can be re-run on their own.
	static void ImportGroundTextures();
	static UMaterial* CreateLandscapeMaterial();
	static void CreateMasterMaterials();
	static TMap<FName, TArray<TSoftObjectPtr<UStaticMesh>>> ImportModels();
	/** Data/Dragon/SK_Dragon.fbx (+ Textures/) -> /Game/Dragon. */
	static bool ImportDragon();
	static bool ImportDragonFulo();
	/** The Norse building kit: Data/Village/<kind>_<variant>.glb -> /Game/World/Village/<name>/ (Nanite). */
	static int32 ImportVillage(bool bMissingOnly = false);
	/** The hunt kit: Data/Hunt/<name>.glb -> /Game/World/Hunt/<name>/ (structures Nanite + collision; person parts and props neither). */
	static int32 ImportHuntKit();
	/** M4b (IMPL_M4 §11): Data/Wildlife (*.glb) -> /Game/World/Wildlife/<n>/<n>, Data/LairKit (*.glb) -> /Game/World/Lair/<n>/<n>, slots on M_VillageSurface. */
	static int32 ImportAnimalKit();
	/** M4b: Species.json and LairKit.json into Content/WorldData (beside World.json). */
	static void CopyAnimalData();
	/** IMPL_People2: the skeletal people (DragonPeopleImport.cpp). */
	static int32 ImportPeople();
	/** Data/People/people_runtime.json -> Content/WorldData/People (CopyRuntimeData calls it too). */
	static void CopyPeopleData();
	/** M6a (IMPL_M6 §3.4): Data/Hound/SK_Elkhound_LOD0/1.fbx + T_Elkhound_* -> /Game/Hunt/Hound/SK_Elkhound (its own skeleton; M_PersonOutfit). */
	static int32 ImportHound();
	/** M6b: the gyrfalcon (Tools/Falcon/build_falcon.py -> Data/Falcon): /Game/Hunt/Falcon/SK_Gyrfalcon (run with -HoundOnly). */
	static int32 ImportFalcon();
	/** M3: Content/UI/{Map_4096,Map_Ink_4096,Map_Charcoal_2048,Map_Blank_1024,ChartIcons} -> /Game/UI/T_* (fresh each run). */
	static int32 ImportUiArt();
	static bool BuildLevel(const FDragonBuildOptions& Options, const TMap<FName, TArray<TSoftObjectPtr<UStaticMesh>>>& Meshes);

	static UTexture2D* ImportTexture(const FString& File, const FString& PackagePath, const FString& AssetName, bool bNormal, bool bLinear);
	static FString DownloadsDir();
};
