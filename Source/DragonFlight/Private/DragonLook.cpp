#include "DragonLook.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "Components/SkinnedMeshComponent.h"
#include "Engine/SkinnedAsset.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/Texture2D.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Rendering/SkeletalMeshLODRenderData.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/DateTime.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "UObject/WeakObjectPtrTemplates.h"

// Gestr's look on the stand-in mesh (ROADMAP M3, C35; STORY_BIBLE §3.3, §13; IMPL_M3 §5.3). Everything
// here is a material parameter or a hidden section on the existing SK_DragonFulo: no asset is edited, so
// -OldLook (and any build without the T_Gestr_* textures) is the fan's look, exactly as before.
//
// Parameters are M_FuloSurface's (DragonArchipelagoBuilder.cpp ImportDragonFulo): BaseColorTex, Tint,
// Sheen, RoughMin, GlowTex, GlowColor, and SheenCol (integrator edit B2; a missing parameter is a silent
// no-op on a MID, so this file is safe before B2 lands).
//
// Game thread only: the look is a function-local static, and the per-mesh state (its MIDs, the last
// wetness) is a small array of weak pointers.

namespace
{
	const TCHAR* LookControlsSection = TEXT("/Script/DragonFlight.DragonControls");
	const TCHAR* LookTexturePath = TEXT("/Game/DragonFulo/Textures/");

	/** Slot names compare without case, dots, underscores or spaces: Blender's "Main.001" is "Main_001" in UE. */
	FString Look_NormSlot(const FString& S)
	{
		FString O;
		O.Reserve(S.Len());
		for (TCHAR C : S)
		{
			if (C == TEXT('.') || C == TEXT('_') || C == TEXT(' ')) continue;
			O.AppendChar(FChar::ToLower(C));
		}
		return O;
	}

	FDragonLookSlot Look_Slot(const TCHAR* Name, const TCHAR* Tex, const FLinearColor& Tint)
	{
		FDragonLookSlot S;
		S.Slot = FName(Name);
		S.Texture = Tex ? FName(Tex) : NAME_None;
		S.Tint = Tint;
		return S;
	}

	FDragonLookSlot Look_Hidden(const TCHAR* Name)
	{
		FDragonLookSlot S;
		S.Slot = FName(Name);
		S.bHidden = true;
		return S;
	}

	/** The built-in look: the values Data/Dragon/look.json ships (IMPL_M3 §5.1), used when the file is missing or bad. */
	void Look_Defaults(FDragonLook& L)
	{
		L.Slots.Reset();
		L.Fins.Reset();
		L.Spark = FDragonSparkLook();
		L.GlowTexture = TEXT("T_Gestr_Throat_Glow");
		L.HeatPeak = 0.3f;
		// (critique round 1: neutral-to-cool wet basalt; slate light through the membrane; a dark slate-mauve mouth)
		const FLinearColor Sheen(0.20f, 0.26f, 0.22f);   // a cormorant's green-bronze at grazing light
		const FLinearColor Hide(0.19f, 0.28f, 0.48f);
		const FLinearColor Slate(0.10f, 0.12f, 0.14f);
		const FLinearColor Mauve(0.22f, 0.16f, 0.18f);
		for (const TCHAR* Sl : { TEXT("Body"), TEXT("Fin") })
		{
			const bool bBody = FCString::Strcmp(Sl, TEXT("Body")) == 0;
			FDragonLookSlot S = Look_Slot(Sl, bBody ? TEXT("T_Gestr_Body_D") : TEXT("T_Gestr_Fin_Basalt"), Hide);
			S.SheenColour = Sheen;
			S.SheenDry = 0.02f; S.SheenWet = bBody ? 0.20f : 0.18f;
			if (bBody) { S.RoughMinDry = 0.62f; S.RoughMinWet = 0.38f; }
			S.SubsurfaceColour = Slate; S.SubsurfaceAmount = 0.15f;
			S.Specular = 0.10f;
			L.Slots.Add(S);
		}
		L.Slots.Add(Look_Slot(TEXT("Claws"), nullptr, FLinearColor(0.80f, 0.78f, 0.74f)));
		{
			FDragonLookSlot S = Look_Slot(TEXT("Eyes"), TEXT("T_Gestr_Eye_D"), FLinearColor(0.22f, 0.22f, 0.22f));
			S.Saturation = 0.8f; S.SubsurfaceAmount = 0.f;   // (round 2) a peat iris, not a lit orange disc
			S.Specular = 0.15f; S.RoughMinDry = 0.45f;   // (round 2) a rough cornea: the sky must not grey the pupil
			L.Slots.Add(S);
		}
		L.Slots.Add(Look_Slot(TEXT("EarBumps"), nullptr, FLinearColor(0.020f, 0.022f, 0.024f)));
		{
			FDragonLookSlot S = Look_Slot(TEXT("Mouth"), nullptr, FLinearColor(0.035f, 0.029f, 0.032f));
			S.Saturation = 0.5f; S.SubsurfaceColour = Mauve; S.SubsurfaceAmount = 0.2f; S.Specular = 0.2f; S.RoughMinDry = 0.55f;
			L.Slots.Add(S);
			FDragonLookSlot T = Look_Slot(TEXT("Tongue"), nullptr, FLinearColor(0.020f, 0.016f, 0.018f));
			T.SubsurfaceColour = Mauve; T.SubsurfaceAmount = 0.2f; T.Specular = 0.15f; T.RoughMinDry = 0.6f;
			L.Slots.Add(T);
		}
		for (const TCHAR* H : { TEXT("Metal"), TEXT("Metal2"), TEXT("Material.016"), TEXT("Main.001"), TEXT("Main.002"), TEXT("Main.005"), TEXT("Lining.002") })
			L.Slots.Add(Look_Hidden(H));
		auto Fin = [&L](const TCHAR* Id, const TCHAR* Tex, const TCHAR* Label, const FLinearColor& Swatch)
		{
			FDragonFinLook F;
			F.Id = FName(Id); F.Texture = FName(Tex); F.LabelKey = FName(Label); F.Swatch = Swatch;
			L.Fins.Add(F);
		};
		Fin(TEXT("basalt"), TEXT("T_Gestr_Fin_Basalt"), TEXT("ui.dragon.fin.basalt"), FLinearColor(0.035f, 0.038f, 0.036f));
		Fin(TEXT("tideworn"), TEXT("T_Gestr_Fin_Tideworn"), TEXT("ui.dragon.fin.tideworn"), FLinearColor(0.09f, 0.09f, 0.08f));
		Fin(TEXT("storm"), TEXT("T_Gestr_Fin_Storm"), TEXT("ui.dragon.fin.storm"), FLinearColor(0.02f, 0.024f, 0.03f));
	}

	/** The fan's spark (DragonFX's PlasmaHot/Blue/Violet, ADragonPlasma's light, M_FuloSurface's GlowColor): -OldLook. */
	const FDragonSparkLook& Look_OldSpark()
	{
		static const FDragonSparkLook Old = []()
		{
			FDragonSparkLook S;
			S.Hot = FLinearColor(0.85f, 0.9f, 1.f);
			S.Core = FLinearColor(0.32f, 0.42f, 1.f);
			S.Fringe = FLinearColor(0.55f, 0.28f, 1.f);
			S.Light = FLinearColor(0.45f, 0.55f, 1.f);
			S.GlowColour = FLinearColor(0.2f, 0.6f, 4.f);
			S.bClap = false;
			return S;
		}();
		return Old;
	}

	// ---- reading look.json ------------------------------------------------------------------------

	bool Look_Colour(const TSharedPtr<FJsonObject>& O, const TCHAR* Key, FLinearColor& Out, TArray<FString>& Errors, const FString& Where)
	{
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (!O->TryGetArrayField(Key, A)) return false;
		if (A->Num() < 3 || A->Num() > 4)
		{
			Errors.Add(FString::Printf(TEXT("%s.%s: needs [r, g, b]"), *Where, Key));
			return false;
		}
		float C[4] = { 0.f, 0.f, 0.f, 1.f };
		for (int32 i = 0; i < A->Num(); ++i)
		{
			double V = 0.0;
			if (!(*A)[i].IsValid() || !(*A)[i]->TryGetNumber(V))
			{
				Errors.Add(FString::Printf(TEXT("%s.%s[%d]: not a number"), *Where, Key, i));
				return false;
			}
			C[i] = (float)V;
		}
		Out = FLinearColor(C[0], C[1], C[2], C[3]);
		return true;
	}

	void Look_Number(const TSharedPtr<FJsonObject>& O, const TCHAR* Key, float& Out)
	{
		double V = 0.0;
		if (O->TryGetNumberField(Key, V)) Out = (float)V;
	}

	/**
	 * Fills L from the JSON text. The slot and fin lists replace the built-in ones only when the file has
	 * them (so a file with just a "spark" block keeps the defaults for the rest). Returns false on a parse
	 * error (L keeps the defaults); field errors are collected and the bad field is skipped.
	 */
	bool Look_Parse(const FString& Text, FDragonLook& L, TArray<FString>& Errors)
	{
		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			Errors.Add(FString::Printf(TEXT("not valid JSON (%s)"), *Reader->GetErrorMessage()));
			return false;
		}
		double Version = 0.0;
		if (Root->TryGetNumberField(TEXT("version"), Version) && (int32)Version != 1)
			Errors.Add(FString::Printf(TEXT("version %d (this build reads 1; reading it anyway)"), (int32)Version));

		const TArray<TSharedPtr<FJsonValue>>* Slots = nullptr;
		if (Root->TryGetArrayField(TEXT("slots"), Slots))
		{
			TArray<FDragonLookSlot> Out;
			for (int32 i = 0; i < Slots->Num(); ++i)
			{
				const FString Where = FString::Printf(TEXT("slots[%d]"), i);
				const TSharedPtr<FJsonObject> O = (*Slots)[i].IsValid() ? (*Slots)[i]->AsObject() : nullptr;
				FString Name;
				if (!O.IsValid() || !O->TryGetStringField(TEXT("slot"), Name) || Name.IsEmpty())
				{
					Errors.Add(Where + TEXT(": needs an object with a \"slot\""));
					continue;
				}
				FDragonLookSlot S;
				S.Slot = FName(*Name);
				FString Tex;
				if (O->TryGetStringField(TEXT("texture"), Tex) && !Tex.IsEmpty()) S.Texture = FName(*Tex);
				Look_Colour(O, TEXT("tint"), S.Tint, Errors, Where);
				Look_Colour(O, TEXT("sheenColour"), S.SheenColour, Errors, Where);
				Look_Number(O, TEXT("sheenDry"), S.SheenDry);
				Look_Number(O, TEXT("sheenWet"), S.SheenWet);
				Look_Number(O, TEXT("roughMinDry"), S.RoughMinDry);
				Look_Number(O, TEXT("roughMinWet"), S.RoughMinWet);
				Look_Colour(O, TEXT("subsurfaceColour"), S.SubsurfaceColour, Errors, Where);
				Look_Number(O, TEXT("subsurfaceAmount"), S.SubsurfaceAmount);
				Look_Number(O, TEXT("saturation"), S.Saturation);
				Look_Number(O, TEXT("specular"), S.Specular);
				O->TryGetBoolField(TEXT("hidden"), S.bHidden);
				Out.Add(S);
			}
			L.Slots = MoveTemp(Out);
		}

		const TSharedPtr<FJsonObject>* Glow = nullptr;
		if (Root->TryGetObjectField(TEXT("glow"), Glow) && Glow->IsValid())
		{
			FString Tex;
			if ((*Glow)->TryGetStringField(TEXT("texture"), Tex)) L.GlowTexture = Tex.IsEmpty() ? NAME_None : FName(*Tex);
			double Peak = 0.0;
			if ((*Glow)->TryGetNumberField(TEXT("heatPeak"), Peak)) L.HeatPeak = FMath::Clamp((float)Peak, 0.f, 4.f);
		}

		const TArray<TSharedPtr<FJsonValue>>* Fins = nullptr;
		if (Root->TryGetArrayField(TEXT("fins"), Fins))
		{
			TArray<FDragonFinLook> Out;
			for (int32 i = 0; i < Fins->Num(); ++i)
			{
				const FString Where = FString::Printf(TEXT("fins[%d]"), i);
				const TSharedPtr<FJsonObject> O = (*Fins)[i].IsValid() ? (*Fins)[i]->AsObject() : nullptr;
				FString Id, Tex, Label;
				if (!O.IsValid() || !O->TryGetStringField(TEXT("id"), Id) || !O->TryGetStringField(TEXT("texture"), Tex) || Id.IsEmpty() || Tex.IsEmpty())
				{
					Errors.Add(Where + TEXT(": needs \"id\" and \"texture\""));
					continue;
				}
				FDragonFinLook F;
				F.Id = FName(*Id);
				F.Texture = FName(*Tex);
				F.LabelKey = O->TryGetStringField(TEXT("label"), Label) && !Label.IsEmpty() ? FName(*Label) : FName(*(TEXT("ui.dragon.fin.") + Id));
				Look_Colour(O, TEXT("swatch"), F.Swatch, Errors, Where);
				Out.Add(F);
			}
			if (Out.Num() > 0) L.Fins = MoveTemp(Out);
			else Errors.Add(TEXT("fins: none usable (keeping the built-in three)"));
		}

		const TSharedPtr<FJsonObject>* Spark = nullptr;
		if (Root->TryGetObjectField(TEXT("spark"), Spark) && Spark->IsValid())
		{
			const TSharedPtr<FJsonObject>& O = *Spark;
			Look_Colour(O, TEXT("hot"), L.Spark.Hot, Errors, TEXT("spark"));
			Look_Colour(O, TEXT("core"), L.Spark.Core, Errors, TEXT("spark"));
			Look_Colour(O, TEXT("fringe"), L.Spark.Fringe, Errors, TEXT("spark"));
			Look_Colour(O, TEXT("light"), L.Spark.Light, Errors, TEXT("spark"));
			Look_Colour(O, TEXT("glowColour"), L.Spark.GlowColour, Errors, TEXT("spark"));
			O->TryGetBoolField(TEXT("clap"), L.Spark.bClap);
		}
		return true;
	}

	/**
	 * A package has Content/DragonData/look.json (the builder copies it); a dev tree has Data/Dragon/look.json
	 * (mini.sh sync copies it). When both exist the newer wins, so a synced edit is not shadowed by a copy
	 * the builder made before it.
	 */
	FString Look_Path()
	{
		const FString Pkg = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("DragonData/look.json"));
		const FString Dev = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Dragon/look.json"));
		const bool bPkg = FPaths::FileExists(Pkg), bDev = FPaths::FileExists(Dev);
		if (bPkg && bDev) return IFileManager::Get().GetTimeStamp(*Dev) > IFileManager::Get().GetTimeStamp(*Pkg) ? Dev : Pkg;
		return bPkg ? Pkg : (bDev ? Dev : FString());
	}

	TSet<FName>& Look_Warned()
	{
		static TSet<FName> W;
		return W;
	}

	/** One warning per distinct thing per load (a missing texture would otherwise log every fin change). */
	bool Look_WarnOnce(const FString& Key)
	{
		bool bAlready = false;
		Look_Warned().Add(FName(*Key), &bAlready);
		return !bAlready;
	}

	void Look_Load(FDragonLook& L)
	{
		Look_Defaults(L);
		Look_Warned().Reset();
		// The user keeps the original dragon (colours, red fin, spark, sound): the brimdreki look is opt-in, -NewLook.
		L.bOld = !FParse::Param(FCommandLine::Get(), TEXT("NewLook"));
		L.bLoaded = true;
		const FString Path = Look_Path();
		if (Path.IsEmpty())
		{
			UE_LOG(LogDragon, Warning, TEXT("[Look] no look.json (Content/DragonData, Data/Dragon): the built-in look%s"), L.bOld ? TEXT(" (-OldLook: unused)") : TEXT(""));
			return;
		}
		FString Text;
		TArray<FString> Errors;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogDragon, Warning, TEXT("[Look] %s: unreadable: the built-in look"), *Path);
			return;
		}
		FDragonLook Parsed;
		Look_Defaults(Parsed);
		if (!Look_Parse(Text, Parsed, Errors))
		{
			UE_LOG(LogDragon, Warning, TEXT("[Look] %s: %s: the built-in look"), *Path, Errors.Num() ? *Errors[0] : TEXT("unreadable"));
			return;
		}
		L.Slots = MoveTemp(Parsed.Slots);
		L.Fins = MoveTemp(Parsed.Fins);
		L.Spark = Parsed.Spark;
		L.GlowTexture = Parsed.GlowTexture;
		L.HeatPeak = Parsed.HeatPeak;
		for (const FString& E : Errors) UE_LOG(LogDragon, Warning, TEXT("[Look] %s: %s"), *Path, *E);
		int32 Hidden = 0;
		for (const FDragonLookSlot& S : L.Slots) Hidden += S.bHidden ? 1 : 0;
		UE_LOG(LogDragon, Log, TEXT("[Look] %s: %d slots (%d hidden), %d fins, spark %s%s"), *Path, L.Slots.Num(), Hidden, L.Fins.Num(),
			L.Spark.bClap ? TEXT("white-gold, clap") : TEXT("white-gold"), L.bOld ? TEXT(" (-OldLook: the fan's look is kept)") : TEXT(""));
	}

	FDragonLook& Look_Mutable()
	{
		static FDragonLook L;
		if (!L.bLoaded) Look_Load(L);
		return L;
	}

	// ---- the mesh side ------------------------------------------------------------------------------

	/** What Apply made on one mesh: the slots whose sheen/roughness follow the wetness, and their MIDs. */
	struct FLookMeshState
	{
		TWeakObjectPtr<USkinnedMeshComponent> Mesh;
		struct FWetSlot { int32 Slot = INDEX_NONE; TWeakObjectPtr<UMaterialInstanceDynamic> Mid; };
		TArray<FWetSlot> Wet;               // the slots (index into Slots) whose Sheen/RoughMin follow the wetness
		float LastWet = -1.f;
		TWeakObjectPtr<UMaterialInstanceDynamic> HeatMid;   // Body's MID (GlowAmount), set by Apply
		float LastHeat = -1.f;
		int32 Fin = INDEX_NONE;
	};

	TArray<FLookMeshState>& Look_States()
	{
		static TArray<FLookMeshState> States;
		return States;
	}

	FLookMeshState& Look_StateFor(USkinnedMeshComponent* Mesh)
	{
		TArray<FLookMeshState>& States = Look_States();
		States.RemoveAll([](const FLookMeshState& S) { return !S.Mesh.IsValid(); });
		for (FLookMeshState& S : States) if (S.Mesh.Get() == Mesh) return S;
		FLookMeshState& S = States.AddDefaulted_GetRef();
		S.Mesh = Mesh;
		return S;
	}

	FLookMeshState* Look_FindState(const USkinnedMeshComponent* Mesh)
	{
		for (FLookMeshState& S : Look_States()) if (S.Mesh.Get() == Mesh) return &S;
		return nullptr;
	}

	int32 Look_FindMaterial(const USkinnedAsset* Asset, FName Slot)
	{
		if (!Asset || Slot.IsNone()) return INDEX_NONE;
		const FString Want = Look_NormSlot(Slot.ToString());
		const TArray<FSkeletalMaterial>& Mats = Asset->GetMaterials();
		for (int32 m = 0; m < Mats.Num(); ++m)
			if (Look_NormSlot(Mats[m].MaterialSlotName.ToString()) == Want) return m;
#if WITH_EDITORONLY_DATA
		// (an import may keep the source name only as the imported slot name; editor builds only)
		for (int32 m = 0; m < Mats.Num(); ++m)
			if (Look_NormSlot(Mats[m].ImportedMaterialSlotName.ToString()) == Want) return m;
#endif
		return INDEX_NONE;
	}

	/** Shows or hides every section drawn with material MatIndex, on every LOD (SetFinStyle's loop). Returns the count. */
	int32 Look_ShowSlot(USkinnedMeshComponent* Mesh, int32 MatIndex, bool bShow)
	{
		USkinnedAsset* Asset = Mesh ? Mesh->GetSkinnedAsset() : nullptr;
		FSkeletalMeshRenderData* RD = Asset ? Asset->GetResourceForRendering() : nullptr;
		if (!RD || MatIndex == INDEX_NONE) return 0;
		int32 N = 0;
		for (int32 Lod = 0; Lod < RD->LODRenderData.Num(); ++Lod)
		{
			const TArray<FSkelMeshRenderSection>& Sec = RD->LODRenderData[Lod].RenderSections;
			for (int32 s = 0; s < Sec.Num(); ++s)
			{
				if (Sec[s].MaterialIndex != MatIndex) continue;
				Mesh->ShowMaterialSection(MatIndex, s, bShow, Lod);
				++N;
			}
		}
		return N;
	}

	/** The slot's MID: the one already on the component (Apply's, or a test hook's), else a new one. */
	UMaterialInstanceDynamic* Look_Mid(USkinnedMeshComponent* Mesh, int32 MatIndex)
	{
		if (!Mesh || MatIndex == INDEX_NONE) return nullptr;
		if (UMaterialInstanceDynamic* MID = Cast<UMaterialInstanceDynamic>(Mesh->GetMaterial(MatIndex))) return MID;
		return Mesh->CreateDynamicMaterialInstance(MatIndex);
	}

	UTexture2D* Look_Texture(FName Name)
	{
		if (Name.IsNone()) return nullptr;
		const FString S = Name.ToString();
		const FString Path = FString(LookTexturePath) + S + TEXT(".") + S;
		UTexture2D* T = LoadObject<UTexture2D>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!T && Look_WarnOnce(TEXT("tex:") + S))
			UE_LOG(LogDragon, Warning, TEXT("[Look] no texture %s (run Tools/DragonModel/gestr_look.py, then the builder's -DragonFulo): the slot keeps its own, tint only"), *Path);
		return T;
	}

	float Look_Lerp(float Dry, float Wet, float T)
	{
		return Wet < 0.f ? Dry : FMath::Lerp(Dry, Wet, T);
	}

	void Look_SetWet(FLookMeshState& St, const FDragonLook& L, float Wet01)
	{
		for (const FLookMeshState::FWetSlot& W : St.Wet)
		{
			UMaterialInstanceDynamic* MID = W.Mid.Get();
			if (!MID || !L.Slots.IsValidIndex(W.Slot)) continue;
			const FDragonLookSlot& S = L.Slots[W.Slot];
			if (S.SheenDry >= 0.f) MID->SetScalarParameterValue(TEXT("Sheen"), Look_Lerp(S.SheenDry, S.SheenWet, Wet01));
			if (S.RoughMinDry >= 0.f) MID->SetScalarParameterValue(TEXT("RoughMin"), Look_Lerp(S.RoughMinDry, S.RoughMinWet, Wet01));
		}
		St.LastWet = Wet01;
	}
}

const FDragonLook& FDragonLook::Get()
{
	return Look_Mutable();
}

bool FDragonLook::Reload()
{
	FDragonLook& L = Look_Mutable();
	Look_Load(L);
	// re-apply to every live mesh the look was put on, keeping each one's fin and wetness
	struct FLive { TWeakObjectPtr<USkinnedMeshComponent> Mesh; int32 Fin; float Wet; };
	TArray<FLive> Live;
	for (const FLookMeshState& S : Look_States())
		if (S.Mesh.IsValid()) Live.Add(FLive{ S.Mesh, S.Fin, S.LastWet });
	for (const FLive& E : Live)
	{
		USkinnedMeshComponent* Mesh = E.Mesh.Get();
		if (!Mesh) continue;
		Apply(Mesh);
		ApplyFin(Mesh, E.Fin >= 0 ? E.Fin : SavedFin());
		if (E.Wet >= 0.f)
			if (FLookMeshState* St = Look_FindState(Mesh)) Look_SetWet(*St, L, E.Wet);
	}
	UE_LOG(LogDragon, Log, TEXT("[Look] reloaded, re-applied to %d mesh(es)"), Live.Num());
	return L.Slots.Num() > 0;
}

const FDragonSparkLook& FDragonLook::SparkLook()
{
	const FDragonLook& L = Get();
	return L.bOld ? Look_OldSpark() : L.Spark;
}

void FDragonLook::Apply(USkinnedMeshComponent* Mesh)
{
	const FDragonLook& L = Get();
	USkinnedAsset* Asset = Mesh ? Mesh->GetSkinnedAsset() : nullptr;
	if (L.bOld || !Asset) return;

	FLookMeshState& St = Look_StateFor(Mesh);
	St.Wet.Reset();
	int32 Dressed = 0, HiddenSections = 0;
	for (int32 i = 0; i < L.Slots.Num(); ++i)
	{
		const FDragonLookSlot& S = L.Slots[i];
		const int32 M = Look_FindMaterial(Asset, S.Slot);
		if (M == INDEX_NONE)
		{
			// a hidden slot that is not there is what gestr_fin.py's mesh is meant to be (no prosthetic)
			if (S.bHidden) continue;
			if (Look_WarnOnce(TEXT("slot:") + S.Slot.ToString()))
				UE_LOG(LogDragon, Warning, TEXT("[Look] %s has no material slot '%s' (look.json names the glb's slots)"), *Asset->GetName(), *S.Slot.ToString());
			continue;
		}
		if (S.bHidden)
		{
			// the prosthetic's metal and leather: every section, every LOD (Mesh is forced to LOD 0 today,
			// but a shot or a far LOD must not show a strap either)
			HiddenSections += Look_ShowSlot(Mesh, M, false);
			continue;
		}
		UMaterialInstanceDynamic* MID = Look_Mid(Mesh, M);
		if (!MID) continue;
		if (UTexture2D* T = Look_Texture(S.Texture)) MID->SetTextureParameterValue(TEXT("BaseColorTex"), T);
		MID->SetVectorParameterValue(TEXT("Tint"), S.Tint);
		if (S.SheenColour.R >= 0.f) MID->SetVectorParameterValue(TEXT("SheenCol"), S.SheenColour);
		if (S.SubsurfaceColour.R >= 0.f) MID->SetVectorParameterValue(TEXT("SubsurfaceTint"), S.SubsurfaceColour);
		if (S.SubsurfaceAmount >= 0.f) MID->SetScalarParameterValue(TEXT("SubsurfaceAmount"), S.SubsurfaceAmount);
		if (S.Saturation >= 0.f) MID->SetScalarParameterValue(TEXT("Saturation"), S.Saturation);
		if (S.Specular >= 0.f) MID->SetScalarParameterValue(TEXT("Specular"), S.Specular);
		if (S.SheenDry >= 0.f || S.RoughMinDry >= 0.f)
		{
			FLookMeshState::FWetSlot& W = St.Wet.AddDefaulted_GetRef();
			W.Slot = i;
			W.Mid = MID;
		}
		++Dressed;
	}
	// (round 2) no spine glow ever: the glow texture is the throat's ember (or none), the colour the spark's
	// white-gold so the two agree; SetHeat drives GlowAmount
	if (UMaterialInstanceDynamic* Body = Look_Mid(Mesh, Look_FindMaterial(Asset, TEXT("Body"))))
	{
		UTexture2D* G = Look_Texture(L.GlowTexture);
		if (G) Body->SetTextureParameterValue(TEXT("GlowTex"), G);
		else
		{
			// (fix round 2) No throat glow loaded (not baked, or a content folder from before it): the master's
			// default GlowTex is the stand-in's dorsal spine glow, so it goes black and the heat drives nothing,
			// or every spark would light the spine plates the film-species tell round 2 removed.
			Body->SetScalarParameterValue(TEXT("GlowAmount"), 0.f);
			if (UTexture2D* Black = LoadObject<UTexture2D>(nullptr, TEXT("/Engine/EngineResources/Black.Black"), nullptr, LOAD_NoWarn | LOAD_Quiet))
				Body->SetTextureParameterValue(TEXT("GlowTex"), Black);
		}
		Body->SetVectorParameterValue(TEXT("GlowColor"), L.Spark.GlowColour);
		St.HeatMid = G ? Body : nullptr;
		St.LastHeat = -1.f;
	}
	Look_SetWet(St, L, FMath::Max(St.LastWet, 0.f));
	UE_LOG(LogDragon, Log, TEXT("[Look] applied to %s: %d slots dressed, %d sections hidden, %d wet-following"),
		*Asset->GetName(), Dressed, HiddenSections, St.Wet.Num());
}

void FDragonLook::ApplyWetness(USkinnedMeshComponent* Mesh, float Wet01)
{
	if (!Mesh) return;
	FLookMeshState* St = Look_FindState(Mesh);
	if (!St || St->Wet.Num() == 0) return;
	const float W = FMath::Clamp(Wet01, 0.f, 1.f);
	// hysteresis: a 0.02 step is invisible and this runs every tick; the ends are always reached exactly
	const bool bEnd = (W <= 0.f || W >= 1.f) && W != St->LastWet;
	if (!bEnd && St->LastWet >= 0.f && FMath::Abs(W - St->LastWet) < 0.02f) return;
	Look_SetWet(*St, Get(), W);
}

void FDragonLook::SetHeat(USkinnedMeshComponent* Mesh, float Heat01)
{
	FLookMeshState* St = Mesh ? Look_FindState(Mesh) : nullptr;
	UMaterialInstanceDynamic* MID = St ? St->HeatMid.Get() : nullptr;
	if (!MID) return;
	const float H = FMath::Clamp(Heat01, 0.f, 1.f);
	if (St->LastHeat >= 0.f && FMath::Abs(H - St->LastHeat) < 0.01f && !(H == 0.f && St->LastHeat != 0.f)) return;
	MID->SetScalarParameterValue(TEXT("GlowAmount"), H * Get().HeatPeak);
	St->LastHeat = H;
}

void FDragonLook::ApplyFin(USkinnedMeshComponent* Mesh, int32 FinIndex)
{
	const FDragonLook& L = Get();
	USkinnedAsset* Asset = Mesh ? Mesh->GetSkinnedAsset() : nullptr;
	if (L.bOld || !Asset || L.Fins.Num() == 0) return;
	const int32 Index = FMath::Clamp(FinIndex, 0, L.Fins.Num() - 1);
	const int32 M = Look_FindMaterial(Asset, TEXT("Fin"));
	if (M == INDEX_NONE) return;
	// the fan's "bare frame" style hid the cloth; every hide here has one (unless look.json hides the slot)
	bool bHiddenByLook = false;
	for (const FDragonLookSlot& S : L.Slots)
		if (S.bHidden && Look_NormSlot(S.Slot.ToString()) == TEXT("fin")) bHiddenByLook = true;
	if (bHiddenByLook) return;
	Look_ShowSlot(Mesh, M, true);
	if (UMaterialInstanceDynamic* MID = Look_Mid(Mesh, M))
		if (UTexture2D* T = Look_Texture(L.Fins[Index].Texture)) MID->SetTextureParameterValue(TEXT("BaseColorTex"), T);
	Look_StateFor(Mesh).Fin = Index;
}

int32 FDragonLook::SavedFin()
{
	const FDragonLook& L = Get();
	FString Id;
	if (GConfig) GConfig->GetString(LookControlsSection, TEXT("FinLook"), Id, GGameUserSettingsIni);
	FParse::Value(FCommandLine::Get(), TEXT("FinLook="), Id);   // test runs
	for (int32 i = 0; i < L.Fins.Num(); ++i)
		if (L.Fins[i].Id.ToString().Equals(Id, ESearchCase::IgnoreCase)) return i;
	return 0;   // basalt
}

void FDragonLook::SaveFin(int32 FinIndex)
{
	const FDragonLook& L = Get();
	if (!GConfig || !L.Fins.IsValidIndex(FinIndex)) return;
	GConfig->SetString(LookControlsSection, TEXT("FinLook"), *L.Fins[FinIndex].Id.ToString(), GGameUserSettingsIni);
	GConfig->Flush(false, GGameUserSettingsIni);
}

int32 FDragonLook::NumFins()
{
	return Get().Fins.Num();
}

FText FDragonLook::FinName(int32 FinIndex)
{
	const FDragonLook& L = Get();
	return L.Fins.IsValidIndex(FinIndex) ? FDragonStrings::Get(L.Fins[FinIndex].LabelKey) : FText::GetEmpty();
}

#if !UE_BUILD_SHIPPING
// Edit Data/Dragon/look.json on the mini (or sync it), then type this: the dragon re-dresses in place.
static FAutoConsoleCommand CmdLookReload(
	TEXT("DF.Look.Reload"),
	TEXT("Re-read look.json (Content/DragonData or Data/Dragon) and re-apply the dragon's look, fin and wet sheen."),
	FConsoleCommandDelegate::CreateLambda([]()
	{
		FDragonLook::Reload();
	}));
#endif
