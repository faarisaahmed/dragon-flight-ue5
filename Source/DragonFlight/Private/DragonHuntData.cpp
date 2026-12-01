#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonHuntTypes.h"
#include "DragonWorldSubsystem.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

// Data/World/Hunt.json -> FHuntWorldDef (IMPL_M2 §3.1). Parsed by hand so every mistake is reported
// with its path ("camps[0].spots[3].kind: unknown 'bench'") and a bad file leaves the game exactly
// as -NoHunt rather than half a camp.

namespace
{
	/** Collects errors with their JSON path; the loader logs them all, then fails once. */
	struct FHuntDataErrors
	{
		TArray<FString> Lines;
		void Add(const FString& Path, const FString& What) { Lines.Add(FString::Printf(TEXT("%s: %s"), *Path, *What)); }
	};

	bool HuntData_Num(const TSharedPtr<FJsonObject>& O, const TCHAR* Key, double& Out)
	{
		const TSharedPtr<FJsonValue> V = O.IsValid() ? O->TryGetField(Key) : nullptr;
		if (!V.IsValid() || V->Type != EJson::Number) return false;
		Out = V->AsNumber();
		return true;
	}

	/** Optional number: absent keeps Default; present but not a number is an error. */
	double HuntData_OptNum(const TSharedPtr<FJsonObject>& O, const TCHAR* Key, double Default, const FString& Path, FHuntDataErrors& E)
	{
		const TSharedPtr<FJsonValue> V = O->TryGetField(Key);
		if (!V.IsValid() || V->Type == EJson::Null) return Default;
		if (V->Type != EJson::Number) { E.Add(Path + TEXT(".") + Key, TEXT("must be a number")); return Default; }
		return V->AsNumber();
	}

	bool HuntData_OptBool(const TSharedPtr<FJsonObject>& O, const TCHAR* Key, bool Default, const FString& Path, FHuntDataErrors& E)
	{
		const TSharedPtr<FJsonValue> V = O->TryGetField(Key);
		if (!V.IsValid() || V->Type == EJson::Null) return Default;
		if (V->Type != EJson::Boolean) { E.Add(Path + TEXT(".") + Key, TEXT("must be true or false")); return Default; }
		return V->AsBool();
	}

	/** Optional string -> FName (NAME_None when absent). */
	FName HuntData_OptName(const TSharedPtr<FJsonObject>& O, const TCHAR* Key, const FString& Path, FHuntDataErrors& E)
	{
		const TSharedPtr<FJsonValue> V = O->TryGetField(Key);
		if (!V.IsValid() || V->Type == EJson::Null) return NAME_None;
		if (V->Type != EJson::String) { E.Add(Path + TEXT(".") + Key, TEXT("must be a string")); return NAME_None; }
		const FString S = V->AsString();
		return S.IsEmpty() ? NAME_None : FName(*S);
	}

	FName HuntData_ReqName(const TSharedPtr<FJsonObject>& O, const TCHAR* Key, const FString& Path, FHuntDataErrors& E)
	{
		const FName N = HuntData_OptName(O, Key, Path, E);
		if (N.IsNone()) E.Add(Path + TEXT(".") + Key, TEXT("missing"));
		return N;
	}

	/** [x, y] (or [x, y, z]) -> metres. */
	bool HuntData_XY(const TSharedPtr<FJsonValue>& V, FVector& Out, bool& bHasZ)
	{
		bHasZ = false;
		if (!V.IsValid() || V->Type != EJson::Array) return false;
		const TArray<TSharedPtr<FJsonValue>>& A = V->AsArray();
		if (A.Num() < 2 || A.Num() > 3) return false;
		for (const TSharedPtr<FJsonValue>& C : A) if (!C.IsValid() || C->Type != EJson::Number) return false;
		Out = FVector(A[0]->AsNumber(), A[1]->AsNumber(), A.Num() == 3 ? A[2]->AsNumber() : 0.0);
		bHasZ = A.Num() == 3;
		return true;
	}

	bool HuntData_SpotKind(const FString& S, EHuntSpotKind& Out)
	{
		static const TCHAR* const Names[] = { TEXT("seat"), TEXT("work"), TEXT("pile"), TEXT("bed"), TEXT("post"), TEXT("fire"), TEXT("gate"), TEXT("slot"), TEXT("way") };
		static_assert((int32)UE_ARRAY_COUNT(Names) == (int32)EHuntSpotKind::Count, "spot kind names");
		for (int32 i = 0; i < (int32)UE_ARRAY_COUNT(Names); ++i)
			if (S.Equals(Names[i], ESearchCase::IgnoreCase)) { Out = (EHuntSpotKind)i; return true; }
		return false;
	}

	bool HuntData_StructureKind(const FString& S, EHuntStructureKind& Out)
	{
		static const TCHAR* const Names[] = { TEXT("netrack"), TEXT("brazier"), TEXT("hornpost"), TEXT("leanto"), TEXT("cagecart"), TEXT("prop") };
		static_assert((int32)UE_ARRAY_COUNT(Names) == (int32)EHuntStructureKind::Count, "structure kind names");
		for (int32 i = 0; i < (int32)UE_ARRAY_COUNT(Names); ++i)
			if (S.Equals(Names[i], ESearchCase::IgnoreCase)) { Out = (EHuntStructureKind)i; return true; }
		return false;
	}

	bool HuntData_Role(const FString& S, EHuntRole& Out)
	{
		// DragonCore::Hunt::Role order.
		static const TCHAR* const Names[] = { TEXT("lagleader"), TEXT("netthrower"), TEXT("thrownetter"), TEXT("hornman"), TEXT("watch"), TEXT("crew") };
		static_assert((int32)UE_ARRAY_COUNT(Names) == (int32)EHuntRole::Count, "role names");
		for (int32 i = 0; i < (int32)UE_ARRAY_COUNT(Names); ++i)
			if (S.Equals(Names[i], ESearchCase::IgnoreCase)) { Out = (EHuntRole)i; return true; }
		return false;
	}

	/** A work spot's "act" (the web ATTN names; the acts a routine can do at a spot). */
	bool HuntData_Act(const FString& S, EHuntAct& Out)
	{
		struct FPair { const TCHAR* Name; EHuntAct Act; };
		static const FPair Acts[] = {
			{ TEXT("sleep"), EHuntAct::Sleep }, { TEXT("eat"), EHuntAct::Eat }, { TEXT("sit"), EHuntAct::Sit },
			{ TEXT("chat"), EHuntAct::Chat }, { TEXT("work"), EHuntAct::Work }, { TEXT("tend"), EHuntAct::Tend },
			{ TEXT("stoop"), EHuntAct::Stoop }, { TEXT("haul"), EHuntAct::Haul }, { TEXT("walk"), EHuntAct::Walk },
			{ TEXT("patrol"), EHuntAct::Patrol }, { TEXT("guard"), EHuntAct::Guard } };
		for (const FPair& P : Acts)
			if (S.Equals(P.Name, ESearchCase::IgnoreCase)) { Out = P.Act; return true; }
		return false;
	}

	/** Each array member must be an object; reports the ones that are not. */
	const TArray<TSharedPtr<FJsonValue>>* HuntData_Array(const TSharedPtr<FJsonObject>& O, const TCHAR* Key, const FString& Path, FHuntDataErrors& E, bool bRequired)
	{
		const TSharedPtr<FJsonValue> V = O->TryGetField(Key);
		if (!V.IsValid() || V->Type == EJson::Null)
		{
			if (bRequired) E.Add(Path + TEXT(".") + Key, TEXT("missing"));
			return nullptr;
		}
		if (V->Type != EJson::Array) { E.Add(Path + TEXT(".") + Key, TEXT("must be an array")); return nullptr; }
		return &V->AsArray();
	}

	/** Ground height (m) for the z snap; 0 with a warning when the heightmap is missing. */
	double HuntData_Ground(const FHuntTerrain& T, double X, double Y) { return T.HeightAt(X, Y); }
}

// --- FHuntRoadDef / FHuntCampDef / FHuntWorldDef -------------------------------------------------

FVector FHuntRoadDef::AtDistance(float S, FVector* OutDir) const
{
	if (PointsM.Num() == 0) { if (OutDir) *OutDir = FVector::ForwardVector; return FVector::ZeroVector; }
	if (PointsM.Num() == 1 || CumM.Num() != PointsM.Num()) { if (OutDir) *OutDir = FVector::ForwardVector; return PointsM[0]; }
	const float D = FMath::Clamp(S, 0.f, LengthM);
	// 16 vertices: a linear walk is as quick as a binary search and reads plainly.
	int32 i = 0;
	while (i < PointsM.Num() - 2 && CumM[i + 1] < D) ++i;
	const float SegLen = FMath::Max(1e-3f, CumM[i + 1] - CumM[i]);
	const float T = FMath::Clamp((D - CumM[i]) / SegLen, 0.f, 1.f);
	const FVector A = PointsM[i], B = PointsM[i + 1];
	if (OutDir)
	{
		const FVector Dir = (B - A).GetSafeNormal();
		*OutDir = Dir.IsNearlyZero() ? FVector::ForwardVector : Dir;
	}
	return FMath::Lerp(A, B, T);
}

const FHuntSpot* FHuntCampDef::FindSpot(FName SpotId) const
{
	if (SpotId.IsNone()) return nullptr;
	for (const FHuntSpot& S : Spots) if (S.Id == SpotId) return &S;
	return nullptr;
}

const FHuntCampDef* FHuntWorldDef::FindCamp(FName Id) const
{
	for (const FHuntCampDef& C : Camps) if (C.Id == Id) return &C;
	return nullptr;
}

const FHuntRoadDef* FHuntWorldDef::FindRoad(FName Id) const
{
	for (const FHuntRoadDef& R : Roads) if (R.Id == Id) return &R;
	return nullptr;
}

// --- the loader ----------------------------------------------------------------------------------

bool UDragonHuntSubsystem::LoadData()
{
	// A reload (Hunt.Reload) replaces the defs the spawned structures point into (the cart holds its
	// road by pointer): take the camp down first, the caller spawns it again.
	if (bSpawned) TearDownSites();
	bLoaded = false;
	Def = FHuntWorldDef();

	// Dev: Data/World (mini.sh sync copies it); a package: Content/WorldData (the builder copies it).
	const FString DevPath = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/World/Hunt.json"));
	const FString PkgPath = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("WorldData/Hunt.json"));
	const FString Path = FPaths::FileExists(DevPath) ? DevPath : PkgPath;
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *Path))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Hunt] data: no Hunt.json (%s, %s): no camp, the game runs as -NoHunt"), *DevPath, *PkgPath);
		return false;
	}
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		UE_LOG(LogDragon, Error, TEXT("[Hunt] data %s: not valid JSON (%s): no camp"), *Path, *Reader->GetErrorMessage());
		return false;
	}

	// The z snap reads the heightfield: make sure the world data is in (Load is idempotent).
	if (UWorld* W = GetWorld())
		if (UGameInstance* GI = W->GetGameInstance())
			if (UDragonWorldSubsystem* WS = GI->GetSubsystem<UDragonWorldSubsystem>())
				if (!WS->IsLoaded()) WS->Load();

	FHuntDataErrors E;
	FHuntWorldDef D;
	double Version = 0.0;
	if (!HuntData_Num(Root, TEXT("version"), Version)) E.Add(TEXT("version"), TEXT("missing or not a number"));
	D.Version = (int32)Version;
	if (D.Version != 1 && Version != 0.0) E.Add(TEXT("version"), FString::Printf(TEXT("unsupported %d (this build reads 1)"), D.Version));

	// roads first: camps name them
	if (const TArray<TSharedPtr<FJsonValue>>* Roads = HuntData_Array(Root, TEXT("roads"), TEXT("roads"), E, false))
	{
		for (int32 r = 0; r < Roads->Num(); ++r)
		{
			const FString RP = FString::Printf(TEXT("roads[%d]"), r);
			const TSharedPtr<FJsonObject> O = (*Roads)[r].IsValid() ? (*Roads)[r]->AsObject() : nullptr;
			if (!O.IsValid()) { E.Add(RP, TEXT("must be an object")); continue; }
			FHuntRoadDef Road;
			Road.Id = HuntData_ReqName(O, TEXT("id"), RP, E);
			if (const TArray<TSharedPtr<FJsonValue>>* Pts = HuntData_Array(O, TEXT("points"), RP, E, true))
			{
				for (int32 k = 0; k < Pts->Num(); ++k)
				{
					FVector P; bool bZ = false;
					if (!HuntData_XY((*Pts)[k], P, bZ)) { E.Add(FString::Printf(TEXT("%s.points[%d]"), *RP, k), TEXT("must be [x, y]")); continue; }
					if (!bZ) P.Z = HuntData_Ground(Terrain, P.X, P.Y);
					Road.PointsM.Add(P);
				}
			}
			if (Road.PointsM.Num() < 2) E.Add(RP + TEXT(".points"), TEXT("needs at least 2 points"));
			Road.FordIndex = (int32)HuntData_OptNum(O, TEXT("ford"), -1.0, RP, E);
			if (Road.FordIndex != INDEX_NONE && !Road.PointsM.IsValidIndex(Road.FordIndex))
				E.Add(RP + TEXT(".ford"), FString::Printf(TEXT("vertex %d is not on the road (%d points)"), Road.FordIndex, Road.PointsM.Num()));
			Road.FordRadiusM = (float)HuntData_OptNum(O, TEXT("fordRadius"), Road.FordRadiusM, RP, E);
			Road.FordDepthM = (float)HuntData_OptNum(O, TEXT("fordDepth"), Road.FordDepthM, RP, E);
			Road.WakeBeforeFordM = (float)HuntData_OptNum(O, TEXT("wakeBeforeFord"), Road.WakeBeforeFordM, RP, E);
			Road.SpeedMS = (float)HuntData_OptNum(O, TEXT("speed"), Road.SpeedMS, RP, E);
			if (Road.SpeedMS <= 0.f) E.Add(RP + TEXT(".speed"), TEXT("must be > 0"));
			// Lengths along the ground's plan (the validator's numbers: road=722 m, ford=609 m).
			Road.CumM.SetNum(Road.PointsM.Num());
			float Acc = 0.f;
			for (int32 k = 0; k < Road.PointsM.Num(); ++k)
			{
				if (k > 0) Acc += (float)FVector::Dist2D(Road.PointsM[k - 1], Road.PointsM[k]);
				Road.CumM[k] = Acc;
			}
			Road.LengthM = Acc;
			for (const FHuntRoadDef& Other : D.Roads) if (Other.Id == Road.Id) E.Add(RP + TEXT(".id"), FString::Printf(TEXT("duplicate '%s'"), *Road.Id.ToString()));
			D.Roads.Add(MoveTemp(Road));
		}
	}

	if (const TArray<TSharedPtr<FJsonValue>>* Camps = HuntData_Array(Root, TEXT("camps"), TEXT("camps"), E, true))
	{
		for (int32 c = 0; c < Camps->Num(); ++c)
		{
			const FString CP = FString::Printf(TEXT("camps[%d]"), c);
			const TSharedPtr<FJsonObject> O = (*Camps)[c].IsValid() ? (*Camps)[c]->AsObject() : nullptr;
			if (!O.IsValid()) { E.Add(CP, TEXT("must be an object")); continue; }
			FHuntCampDef Camp;
			Camp.Id = HuntData_ReqName(O, TEXT("id"), CP, E);
			Camp.Island = HuntData_OptName(O, TEXT("island"), CP, E);
			Camp.Lag = HuntData_OptName(O, TEXT("lag"), CP, E);
			{
				FVector C; bool bZ = false;
				if (!HuntData_XY(O->TryGetField(TEXT("centre")), C, bZ)) E.Add(CP + TEXT(".centre"), TEXT("must be [x, y]"));
				if (!bZ) C.Z = HuntData_Ground(Terrain, C.X, C.Y);
				Camp.CentreM = C;
			}
			Camp.RadiusM = (float)HuntData_OptNum(O, TEXT("radius"), Camp.RadiusM, CP, E);
			Camp.ClearingInnerM = (float)HuntData_OptNum(O, TEXT("clearingInner"), Camp.ClearingInnerM, CP, E);
			Camp.ClearingOuterM = (float)HuntData_OptNum(O, TEXT("clearingOuter"), Camp.ClearingOuterM, CP, E);
			if (Camp.ClearingOuterM <= Camp.ClearingInnerM) E.Add(CP + TEXT(".clearingOuter"), TEXT("must be greater than clearingInner"));
			Camp.Road = HuntData_OptName(O, TEXT("road"), CP, E);
			if (!Camp.Road.IsNone() && !D.FindRoad(Camp.Road)) E.Add(CP + TEXT(".road"), FString::Printf(TEXT("unknown road '%s'"), *Camp.Road.ToString()));
			Camp.NetsStock = (int32)HuntData_OptNum(O, TEXT("netsStock"), Camp.NetsStock, CP, E);

			if (const TArray<TSharedPtr<FJsonValue>>* Spots = HuntData_Array(O, TEXT("spots"), CP, E, true))
			{
				for (int32 s = 0; s < Spots->Num(); ++s)
				{
					const FString SP = FString::Printf(TEXT("%s.spots[%d]"), *CP, s);
					const TSharedPtr<FJsonObject> SO = (*Spots)[s].IsValid() ? (*Spots)[s]->AsObject() : nullptr;
					if (!SO.IsValid()) { E.Add(SP, TEXT("must be an object")); continue; }
					FHuntSpot Spot;
					Spot.Id = HuntData_ReqName(SO, TEXT("id"), SP, E);
					FString Kind;
					if (!SO->TryGetStringField(TEXT("kind"), Kind)) E.Add(SP + TEXT(".kind"), TEXT("missing"));
					else if (!HuntData_SpotKind(Kind, Spot.Kind)) E.Add(SP + TEXT(".kind"), FString::Printf(TEXT("unknown '%s'"), *Kind));
					double X = 0.0, Y = 0.0;
					if (!HuntData_Num(SO, TEXT("x"), X) || !HuntData_Num(SO, TEXT("y"), Y)) E.Add(SP, TEXT("x and y must be numbers"));
					double Z = 0.0;
					Spot.PosM = FVector(X, Y, HuntData_Num(SO, TEXT("z"), Z) ? Z : HuntData_Ground(Terrain, X, Y));
					Spot.YawRad = FMath::DegreesToRadians((float)HuntData_OptNum(SO, TEXT("yaw"), 0.0, SP, E));
					FString ActName;
					if (SO->TryGetStringField(TEXT("act"), ActName) && !HuntData_Act(ActName, Spot.Act)) E.Add(SP + TEXT(".act"), FString::Printf(TEXT("unknown '%s'"), *ActName));
					Spot.Structure = HuntData_OptName(SO, TEXT("structure"), SP, E);
					for (const FHuntSpot& Other : Camp.Spots) if (Other.Id == Spot.Id) E.Add(SP + TEXT(".id"), FString::Printf(TEXT("duplicate '%s'"), *Spot.Id.ToString()));
					Camp.Spots.Add(Spot);
				}
			}

			if (const TArray<TSharedPtr<FJsonValue>>* LinkArr = HuntData_Array(O, TEXT("links"), CP, E, false))
			{
				for (int32 l = 0; l < LinkArr->Num(); ++l)
				{
					const FString LP = FString::Printf(TEXT("%s.links[%d]"), *CP, l);
					const TSharedPtr<FJsonValue>& V = (*LinkArr)[l];
					if (!V.IsValid() || V->Type != EJson::Array || V->AsArray().Num() != 2) { E.Add(LP, TEXT("must be [spotId, spotId]")); continue; }
					const FName A(*V->AsArray()[0]->AsString()), B(*V->AsArray()[1]->AsString());
					if (!Camp.FindSpot(A)) E.Add(LP, FString::Printf(TEXT("unknown spot '%s'"), *A.ToString()));
					if (!Camp.FindSpot(B)) E.Add(LP, FString::Printf(TEXT("unknown spot '%s'"), *B.ToString()));
					Camp.Links.Add(TPair<FName, FName>(A, B));
				}
			}

			if (const TArray<TSharedPtr<FJsonValue>>* Structs = HuntData_Array(O, TEXT("structures"), CP, E, false))
			{
				for (int32 s = 0; s < Structs->Num(); ++s)
				{
					const FString SP = FString::Printf(TEXT("%s.structures[%d]"), *CP, s);
					const TSharedPtr<FJsonObject> SO = (*Structs)[s].IsValid() ? (*Structs)[s]->AsObject() : nullptr;
					if (!SO.IsValid()) { E.Add(SP, TEXT("must be an object")); continue; }
					FHuntStructureDef St;
					St.Id = HuntData_ReqName(SO, TEXT("id"), SP, E);
					FString Kind;
					if (!SO->TryGetStringField(TEXT("kind"), Kind)) E.Add(SP + TEXT(".kind"), TEXT("missing"));
					else if (!HuntData_StructureKind(Kind, St.Kind)) E.Add(SP + TEXT(".kind"), FString::Printf(TEXT("unknown '%s'"), *Kind));
					St.Mesh = HuntData_OptName(SO, TEXT("mesh"), SP, E);
					double X = 0.0, Y = 0.0, Z = 0.0;
					if (!HuntData_Num(SO, TEXT("x"), X) || !HuntData_Num(SO, TEXT("y"), Y)) E.Add(SP, TEXT("x and y must be numbers"));
					St.PosM = FVector(X, Y, HuntData_Num(SO, TEXT("z"), Z) ? Z : HuntData_Ground(Terrain, X, Y));
					St.YawRad = FMath::DegreesToRadians((float)HuntData_OptNum(SO, TEXT("yaw"), 0.0, SP, E));
					St.RadiusM = (float)HuntData_OptNum(SO, TEXT("radius"), St.RadiusM, SP, E);
					St.bLitAtStart = HuntData_OptBool(SO, TEXT("lit"), false, SP, E);
					for (const FHuntStructureDef& Other : Camp.Structures) if (Other.Id == St.Id) E.Add(SP + TEXT(".id"), FString::Printf(TEXT("duplicate '%s'"), *St.Id.ToString()));
					Camp.Structures.Add(St);
				}
			}
			// A spot that names a structure must name one of this camp's.
			for (int32 s = 0; s < Camp.Spots.Num(); ++s)
			{
				const FName SId = Camp.Spots[s].Structure;
				if (SId.IsNone()) continue;
				bool bFound = false;
				for (const FHuntStructureDef& St : Camp.Structures) bFound |= St.Id == SId;
				if (!bFound) E.Add(FString::Printf(TEXT("%s.spots[%d].structure"), *CP, s), FString::Printf(TEXT("unknown structure '%s'"), *SId.ToString()));
			}

			if (const TArray<TSharedPtr<FJsonValue>>* PeopleArr = HuntData_Array(O, TEXT("people"), CP, E, false))
			{
				for (int32 p = 0; p < PeopleArr->Num(); ++p)
				{
					const FString PP = FString::Printf(TEXT("%s.people[%d]"), *CP, p);
					const TSharedPtr<FJsonObject> PO = (*PeopleArr)[p].IsValid() ? (*PeopleArr)[p]->AsObject() : nullptr;
					if (!PO.IsValid()) { E.Add(PP, TEXT("must be an object")); continue; }
					FHuntPersonDef Pd;
					Pd.Id = HuntData_ReqName(PO, TEXT("id"), PP, E);
					FString Role;
					if (!PO->TryGetStringField(TEXT("role"), Role)) E.Add(PP + TEXT(".role"), TEXT("missing"));
					else if (!HuntData_Role(Role, Pd.Role)) E.Add(PP + TEXT(".role"), FString::Printf(TEXT("unknown '%s'"), *Role));
					Pd.Bed = HuntData_ReqName(PO, TEXT("bed"), PP, E);
					if (!Pd.Bed.IsNone())
					{
						const FHuntSpot* Bed = Camp.FindSpot(Pd.Bed);
						if (!Bed) E.Add(PP + TEXT(".bed"), FString::Printf(TEXT("unknown spot '%s'"), *Pd.Bed.ToString()));
						else if (Bed->Kind != EHuntSpotKind::Bed) E.Add(PP + TEXT(".bed"), FString::Printf(TEXT("'%s' is not a bed"), *Pd.Bed.ToString()));
					}
					Pd.Post = HuntData_OptName(PO, TEXT("post"), PP, E);
					if (!Pd.Post.IsNone() && !Camp.FindSpot(Pd.Post)) E.Add(PP + TEXT(".post"), FString::Printf(TEXT("unknown spot '%s'"), *Pd.Post.ToString()));
					Pd.bOwl = HuntData_OptBool(PO, TEXT("owl"), false, PP, E);
					Pd.bTorchAtNight = HuntData_OptBool(PO, TEXT("torchAtNight"), false, PP, E);
					Pd.Kit = HuntData_OptName(PO, TEXT("kit"), PP, E);
					Pd.Seed = (uint32)FMath::Max(0.0, HuntData_OptNum(PO, TEXT("seed"), (double)(p + 1) * 7.0, PP, E));
					for (const FHuntPersonDef& Other : Camp.People) if (Other.Id == Pd.Id) E.Add(PP + TEXT(".id"), FString::Printf(TEXT("duplicate '%s'"), *Pd.Id.ToString()));
					Camp.People.Add(Pd);
				}
			}
			for (const FHuntCampDef& Other : D.Camps) if (Other.Id == Camp.Id) E.Add(CP + TEXT(".id"), FString::Printf(TEXT("duplicate '%s'"), *Camp.Id.ToString()));
			D.Camps.Add(MoveTemp(Camp));
		}
	}

	if (const TSharedPtr<FJsonValue> TV = Root->TryGetField(TEXT("tuning")); TV.IsValid() && TV->Type != EJson::Null)
	{
		const TSharedPtr<FJsonObject> TO = TV->Type == EJson::Object ? TV->AsObject() : nullptr;
		if (!TO.IsValid()) E.Add(TEXT("tuning"), TEXT("must be an object"));
		else
			for (const TPair<FString, TSharedPtr<FJsonValue>>& KV : TO->Values)
			{
				if (KV.Key.StartsWith(TEXT("_"))) continue;   // "_note" style comments
				if (!KV.Value.IsValid() || KV.Value->Type != EJson::Number) { E.Add(TEXT("tuning.") + KV.Key, TEXT("must be a number")); continue; }
				D.Tuning.Add(FName(*KV.Key), (float)KV.Value->AsNumber());
			}
	}

	if (E.Lines.Num() > 0)
	{
		for (const FString& L : E.Lines) UE_LOG(LogDragon, Error, TEXT("[Hunt] data %s"), *L);
		UE_LOG(LogDragon, Error, TEXT("[Hunt] data: %d error(s) in %s: no camp, the game runs as -NoHunt"), E.Lines.Num(), *Path);
		return false;
	}

	int32 NumPeople = 0, NumStructures = 0;
	for (const FHuntCampDef& C : D.Camps) { NumPeople += C.People.Num(); NumStructures += C.Structures.Num(); }
	Def = MoveTemp(D);
	bLoaded = true;
	RefreshTuning();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] data camps=%d people=%d structures=%d roads=%d"), Def.Camps.Num(), NumPeople, NumStructures, Def.Roads.Num());
	UE_LOG(LogDragon, Verbose, TEXT("[Hunt] data from %s"), *Path);
	for (const FHuntRoadDef& Road : Def.Roads)
		UE_LOG(LogDragon, Log, TEXT("[Hunt] data road %s length=%.0f m ford=%.0f m"), *Road.Id.ToString(), Road.LengthM, Road.FordDistance());
	return true;
}
