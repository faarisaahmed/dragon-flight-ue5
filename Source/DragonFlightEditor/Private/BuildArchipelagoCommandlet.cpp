#include "BuildArchipelagoCommandlet.h"
#include "DragonCompiler.h"
#include "DragonArchipelagoBuilder.h"
#include "Misc/Parse.h"

UBuildArchipelagoCommandlet::UBuildArchipelagoCommandlet()
{
	IsClient = false;
	IsEditor = true;
	IsServer = false;
	LogToConsole = true;
}

int32 UBuildArchipelagoCommandlet::Main(const FString& Params)
{
	FDragonBuildOptions O;
	FParse::Value(*Params, TEXT("Res="), O.Res);
	O.bModels = !FParse::Param(*Params, TEXT("NoModels"));
	O.bRivers = !FParse::Param(*Params, TEXT("NoRivers"));
	O.bTextures = !FParse::Param(*Params, TEXT("NoTextures"));
	O.bWater = !FParse::Param(*Params, TEXT("NoWater"));
	O.bDragonOnly = FParse::Param(*Params, TEXT("DragonOnly"));
	O.bDragonFulo = FParse::Param(*Params, TEXT("DragonFulo"));
	O.bLandscapeNanite = FParse::Param(*Params, TEXT("LandscapeNanite"));
	O.bVillageOnly = FParse::Param(*Params, TEXT("VillageOnly"));
	O.bHuntOnly = FParse::Param(*Params, TEXT("HuntOnly"));
	O.bPeopleOnly = FParse::Param(*Params, TEXT("PeopleOnly"));
	O.bAnimalKitOnly = FParse::Param(*Params, TEXT("AnimalKitOnly"));
	O.bHoundOnly = FParse::Param(*Params, TEXT("HoundOnly"));
	O.bMaterialsOnly = FParse::Param(*Params, TEXT("MaterialsOnly"));
	O.bUiOnly = FParse::Param(*Params, TEXT("UiOnly"));
	O.bVillageMissingOnly = FParse::Param(*Params, TEXT("VillageMissingOnly"));
	return FDragonArchipelagoBuilder::Build(O) ? 0 : 1;
}
