#include "DragonHuntSubsystem.h"
#include "DragonActTwo.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntStructure.h"
#include "DragonHuntTypes.h"
#include "DragonIds.h"
#include "DragonPawn.h"
#include "DragonStoryDirector.h"
#include "DragonStorySfx.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonScentCore.h"
#include "Core/DragonStickWallCore.h"
#include "Dom/JsonObject.h"
#include "Engine/World.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

// M6a (IMPL_M6 §5): the story's hunt commands, Lundr's site props (the measuring camp's table, pole frame and the
// gear he can read) and gear-read itself (each Tíund tool he inspects on foot adds its time-to-impact tag to the
// threat ring: the world flags gear.fleyg / gear.harpoon / gear.sinker, which the HUD reads).

namespace
{
	namespace Sc = DragonCore::Hunt::Scent;

	bool HuntStory_LoadSite(TSharedPtr<FJsonObject>& Out)
	{
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectDir() / TEXT("Data/Sites/lundr.json")))
			&& !FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("WorldData/Sites/lundr.json")))) return false;
		return FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Out) && Out.IsValid();
	}
}

void UDragonHuntSubsystem::SpawnSiteProps()
{
	SiteProps.Reset();
	TSharedPtr<FJsonObject> J;
	if (!HuntStory_LoadSite(J)) return;
	const TArray<TSharedPtr<FJsonValue>>* K = nullptr;
	if (J->TryGetArrayField(TEXT("kennel"), K) && K->Num() >= 2)
	{
		SiteKennelM = FVector((*K)[0]->AsNumber(), (*K)[1]->AsNumber(), 0.0);
		SiteKennelM.Z = Terrain.HeightAt(SiteKennelM.X, SiteKennelM.Y);
	}
	const TArray<TSharedPtr<FJsonValue>>* Props = nullptr;
	if (!J->TryGetArrayField(TEXT("props"), Props)) return;
	for (const TSharedPtr<FJsonValue>& V : *Props)
	{
		const TSharedPtr<FJsonObject>* O = nullptr;
		if (!V->TryGetObject(O)) continue;
		FSiteProp P;
		P.Id = FName(*(*O)->GetStringField(TEXT("id")));
		P.Mesh = FName(*(*O)->GetStringField(TEXT("mesh")));
		P.PosM = FVector((*O)->GetNumberField(TEXT("x")), (*O)->GetNumberField(TEXT("y")), 0.0);
		P.PosM.Z = Terrain.HeightAt(P.PosM.X, P.PosM.Y);
		P.YawDeg = (float)(*O)->GetNumberField(TEXT("yaw"));
		P.RadiusM = (float)(*O)->GetNumberField(TEXT("radius"));
		FString Gear;
		if ((*O)->TryGetStringField(TEXT("gear"), Gear)) P.Gear = FName(*Gear);
		SiteProps.Add(P);
		// A camp prop (no light, no burn, a steering obstacle): the structure base class does the rest.
		FHuntStructureDef S;
		S.Id = P.Id;
		S.Kind = EHuntStructureKind::Prop;
		S.Mesh = P.Mesh;
		S.PosM = P.PosM;
		S.YawRad = FMath::DegreesToRadians(P.YawDeg);
		S.RadiusM = P.RadiusM;
		if (Def.Camps.Num()) SpawnStructure(0, S);
	}
	UE_LOG(LogDragon, Log, TEXT("[Hunt] lundr site: %d props (the measuring camp, %d gear), kennel at (%.0f, %.0f)"), SiteProps.Num(),
		SiteProps.FilterByPredicate([](const FSiteProp& P) { return !P.Gear.IsNone(); }).Num(), SiteKennelM.X, SiteKennelM.Y);
}

void UDragonHuntSubsystem::TickGearRead()
{
	// Gear-read: on his feet within 4 m of a Tíund tool, still for a moment (the 1 Hz upkeep sees him there twice).
	const ADragonPawn* Pawn = PawnRef.Get();
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (!Pawn || !WS || !Pawn->IsGrounded() || Pawn->GetSpeedMS() > 2.5f) return;
	static FName LastNear;
	FName Near;
	for (const FSiteProp& P : SiteProps)
		if (!P.Gear.IsNone() && FVector::Dist2D(P.PosM, Pawn->GetPosM()) < 4.0 + P.RadiusM) Near = P.Gear;
	if (Near.IsNone()) { LastNear = NAME_None; return; }
	if (Near != LastNear) { LastNear = Near; return; }
	const FName Flag(*(TEXT("gear.") + Near.ToString()));
	if (WS->GetFlag(Flag) != 0) return;
	WS->SetFlag(Flag, 1);
	UE_LOG(LogDragon, Display, TEXT("[Hunt] gear-read: %s (the threat ring now ticks its time to impact)"), *Near.ToString());
	if (UDragonStoryDirector* SD = UDragonStoryDirector::Get(this))
		SD->PushToast(FName(TEXT("hunt")), FDragonStrings::Get(TEXT("ui.hunt.gear.title")), FDragonStrings::Get(FName(*(TEXT("ui.hunt.gear.") + Near.ToString()))));
}

void UDragonHuntSubsystem::StoryCommand(const FString& Cmd)
{
	ADragonPawn* Pawn = PawnRef.IsValid() ? PawnRef.Get() : GetPawn();
	const FVector Kennel = SiteKennelM.IsZero() && Def.Camps.Num() ? Def.Camps[0].CentreM + FVector(0.0, 30.0, 0.0) : SiteKennelM;
	if (Cmd.StartsWith(TEXT("reach:")))
	{
		SetStoryReach(FCString::Atoi(*Cmd.Mid(6)));
	}
	else if (Cmd == TEXT("quiet") || Cmd == TEXT("wake"))
	{
		// Ch III's white night: the measuring crew sleeps sound and the watch nods (perception reach x0.35, awareness
		// slower); the hounds are the danger. "wake" gives the camp its eyes back.
		bCampQuiet = Cmd == TEXT("quiet");
		RefreshTuning();
		UE_LOG(LogDragon, Log, TEXT("[Hunt] the camp %s"), bCampQuiet ? TEXT("sleeps sound (reach x0.35)") : TEXT("is awake"));
	}
	else if (Cmd == TEXT("kennel")) KennelPack(Kennel);
	else if (Cmd == TEXT("hounds"))
	{
		if (PackState == EPackState::Off) KennelPack(Kennel);
		StartPack(Kennel, FName(TEXT("story")), 3, true);
	}
	else if (Cmd == TEXT("recall")) RecallPack(FName(TEXT("story")));
	else if (Cmd == TEXT("off")) KennelPack(FVector::ZeroVector, true);
	else if (Cmd == TEXT("thoka"))
	{
		// The set piece (STORY_BIBLE §8 III): hounds giving tongue in the lane while he lies flat in the bracken;
		// Þoka comes up to him, stops, looks straight at him; Gauti, unsure, whistles her back.
		if (!Pawn) return;
		const FVector D = Pawn->GetPosM();
		FVector Toward = (Kennel - D).GetSafeNormal2D();
		if (Toward.IsNearlyZero()) Toward = FVector(-1.0, 0.0, 0.0);
		const FVector Side(-Toward.Y, Toward.X, 0.0);
		TArray<FVector> H = { D + Toward * 30.0 + Side * 6.0, D + Toward * 36.0 - Side * 5.0, D + Toward * 11.0 + Side * 2.0 };
		StagePack(H, { (uint8)Sc::Mode::Bay, (uint8)Sc::Mode::Bay, (uint8)Sc::Mode::Heel }, D + Toward * 48.0, FMath::Atan2(-Toward.Y, -Toward.X), 0.f);
		Handler.HornT = 6.f;   // the whistle
		ThokaT = 7.f;
		ThokaAtM = D;
		UE_LOG(LogDragon, Display, TEXT("[Hunt] Þoka finds him in the bracken at (%.0f, %.0f); Gauti whistles her back"), D.X, D.Y);
	}
	else if (Cmd.StartsWith(TEXT("gear:")))
	{
		if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(FName(*(TEXT("gear.") + Cmd.Mid(5))), 1);
	}
	else if (StoryCommandM6b(Cmd)) {}
	else
	{
		// M8a: Ch VI (DragonActTwo.h)
		UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(GetWorld());
		if (!A2 || !A2->StoryCommand(Cmd))
			UE_LOG(LogDragon, Warning, TEXT("[Hunt] story command '%s' unknown (act2 %s in %s)"), *Cmd, A2 ? TEXT("did not take it") : TEXT("missing"),
				GetWorld() ? *GetWorld()->GetName() : TEXT("no world"));
	}
}

void UDragonHuntSubsystem::DebugArriveDoctrine(DragonCore::Hunt::Wall::Doctrine D)
{
	if (Wall.GetStoryReach() < 1) SetStoryReach(1);
	Wall.DebugArrive(D, GameHoursNow());
	DrainWallEvents();
	bWallUnattended = false;   // the shot asked for the doctrine in the world
	UpdateLanternSeason();
	UpdateDoctrineHardware();   // M6b: curtains, bracketing, hides and straw, lure-rings
}

void UDragonHuntSubsystem::DebugLayTrail(const TArray<FVector>& PtsM, float AgeMin)
{
	Scent.Clear();
	const double Now = GameHoursNow();
	for (int32 i = 0; i < PtsM.Num(); ++i)
	{
		const double Age = AgeMin / 60.0 * (1.0 - (double)i / FMath::Max(1, PtsM.Num() - 1));
		FVector P = PtsM[i];
		P.Z = Terrain.HeightAt(P.X, P.Y);
		Scent.Lay(DragonBridge::ToVec3(P), Now - Age, ScentGroundAt(P), false);
	}
}

void UDragonHuntSubsystem::DebugTiund()
{
	namespace HW = DragonCore::Hunt::Wall;
	SetStoryReach(1);
	Wall.MarkPresence("isle_lundr");
	double S = PlayS + 1000.0;
	Wall.SetHeat("isle_lundr", 3.6);
	Wall.SetHeat("isle_vardey", 1.6);
	Wall.SetHeat("isle_hagey", 2.3);
	const double T = GameHoursNow();
	for (int32 k = 0; k < 5; ++k) { S += 200.0; Wall.Record(HW::Sign::Roll, T, S, DragonCore::Vec3(4300.0, 6900.0, 0.0), 30.0, "isle_lundr", false, true); }
	for (int32 k = 0; k < 6; ++k) { S += 200.0; Wall.Record(HW::Sign::Sighting, T, S, DragonCore::Vec3(4230.0 + 20.0 * k, 6962.0, 0.0), 40.0, "isle_lundr", true, true); }
	Wall.Tick(T, "isle_lundr", true);
	Wall.DebugArrive(HW::Doctrine::LanternSeason, T);
	DrainWallEvents();
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this))
		for (const TCHAR* F : { TEXT("folk.gauti"), TEXT("folk.kolbeinn"), TEXT("gear.fleyg"), TEXT("gear.sinker") }) WS->SetFlag(FName(F), 1);
	UE_LOG(LogDragon, Display, TEXT("[Hunt] the Tíund's wall filled for a shot: reach=%d heat lundr %.1f vardey %.1f hagey %.1f"), Wall.GetStoryReach(),
		Wall.GetHeat("isle_lundr"), Wall.GetHeat("isle_vardey"), Wall.GetHeat("isle_hagey"));
}
