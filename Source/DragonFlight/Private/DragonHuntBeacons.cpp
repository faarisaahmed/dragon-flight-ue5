#include "DragonHuntSubsystem.h"
#include "DragonHuntM6b.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHearths.h"
#include "DragonFX.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "DragonHuntStructure.h"
#include "DragonHuntTypes.h"
#include "DragonPawn.h"
#include "DragonSky.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonBeaconCore.h"
#include "Core/DragonStickWallCore.h"
#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

// M6b (IMPL_M6 §13): the Tíund's beacon relay. Hunt.json's "beacons" (Tools/WorldBake/hunt_sites.py: posts on Hestr, Steðji,
// Varpa, Ketill's north rim, Lundr's bluff, Hagey's cairn; edges where two pyres see each other) run on
// DragonCore::Hunt::Beacon::Relay (Tests/Core/test_beacon.cpp); the fires are ADragonHearths' beacons (the cairn on Varpa and
// on Hagey are Places.json's own; the rest are added). A sighting lights a post; each neighbour's keeper sees it after a
// while (longer at night, maybe not at all in fog) and lights his; he can outrun it to the next post and douse the pyre
// wet (a skim first, then hover over it), or a spark lights a cold one. Lit at Ketill, the Tíund knows: boats come.

namespace
{
	namespace Be = DragonCore::Hunt::Beacon;

	/** The hearth beacon a post's fire is: Places.json's cairns keep their own ids. */
	FName Bea_HearthId(const std::string& PostId)
	{
		if (PostId == "beacon_varpa") return FName(TEXT("cairn_varpa"));
		if (PostId == "beacon_hagey") return FName(TEXT("cairn_hagey"));
		return FName(UTF8_TO_TCHAR(PostId.c_str()));
	}
}

void UDragonHuntSubsystem::LoadBeacons()
{
	FHuntM6b& S = M6();
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectDir() / TEXT("Data/World/Hunt.json")))
		&& !FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("WorldData/Hunt.json")))) return;
	TSharedPtr<FJsonObject> J;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J.IsValid()) return;
	const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
	if (!J->TryGetArrayField(TEXT("beacons"), Arr)) return;
	std::vector<Be::Post> Posts;
	TArray<TArray<FString>> Next;
	for (const TSharedPtr<FJsonValue>& V : *Arr)
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		Be::Post P;
		P.Id = DragonBridge::ToStd(O->GetStringField(TEXT("id")));
		P.Island = DragonBridge::ToStd(O->GetStringField(TEXT("island")));
		P.Pos = DragonCore::Vec3(O->GetNumberField(TEXT("x")), O->GetNumberField(TEXT("y")), O->GetNumberField(TEXT("z")));
		P.bOwl = O->GetBoolField(TEXT("owl"));
		P.bEnd = O->GetBoolField(TEXT("end"));
		Posts.push_back(P);
		TArray<FString>& N = Next.AddDefaulted_GetRef();
		const TArray<TSharedPtr<FJsonValue>>* NA = nullptr;
		if (O->TryGetArrayField(TEXT("next"), NA)) for (const TSharedPtr<FJsonValue>& X : *NA) N.Add(X->AsString());
	}
	for (int32 i = 0; i < (int32)Posts.size(); ++i)
		for (const FString& N : Next[i])
			for (int32 j = 0; j < (int32)Posts.size(); ++j)
				if (Posts[(size_t)j].Id == DragonBridge::ToStd(N)) Posts[(size_t)i].Next.push_back(j);
	S.Relay.SetPosts(Posts, 0x4245u);
	S.bRelayLoaded = true;
	// the fires (ADragonHearths draws them, 400 m beacon lights) and, where no cairn stands, the Tíund's cairn
	ADragonHearths* Hs = ADragonHearths::Get(this);
	for (const Be::Post& P : Posts)
	{
		const FName Hid = Bea_HearthId(P.Id);
		const FVector Fire = DragonBridge::ToFVector(P.Pos);
		if (Hs && Hid.ToString().StartsWith(TEXT("beacon_"))) Hs->AddBeacon(Hid, Fire);
		if (Hid.ToString().StartsWith(TEXT("beacon_")) && Def.Camps.Num())
		{
			FHuntStructureDef D;
			D.Id = FName(*(Hid.ToString() + TEXT("_cairn")));
			D.Kind = EHuntStructureKind::Prop;
			D.Mesh = FName(TEXT("cairn_b"));
			D.PosM = FVector(Fire.X, Fire.Y, Terrain.HeightAt(Fire.X, Fire.Y));
			D.RadiusM = 2.6f;
			const int32 Before = Structures.Num();
			SpawnStructure(0, D);
			S.ExtraStructures += Structures.Num() - Before;
		}
	}
	UE_LOG(LogDragon, Log, TEXT("[Hunt] beacon relay: %d posts (Hestr -> Steðji -> Varpa -> Ketill)"), (int32)Posts.size());
}

bool UDragonHuntSubsystem::IgniteBeacon(FName PostId, FName Why)
{
	if (!M6b.IsValid() || !M6().bRelayLoaded) return false;
	FHuntM6b& S = M6();
	const int32 I = S.Relay.Find(DragonBridge::ToStd(PostId));
	if (I < 0) { UE_LOG(LogDragon, Warning, TEXT("[Hunt] relay: no post %s"), *PostId.ToString()); return false; }
	const bool bOk = S.Relay.Ignite(I, DragonBridge::ToStd(Why));
	UE_LOG(LogDragon, Display, TEXT("[Hunt] relay: %s's tinder lit (%s)%s"), *PostId.ToString(), *Why.ToString(), bOk ? TEXT("") : TEXT(" (already burning)"));
	return bOk;
}

int32 UDragonHuntSubsystem::CountBeaconsLit() const
{
	return M6b.IsValid() ? M6().Relay.CountIn(Be::State::Lit) : 0;
}

void UDragonHuntSubsystem::TickBeacons(float Dt)
{
	FHuntM6b& S = M6();
	if (!S.bRelayLoaded) return;
	const ADragonPawn* Pawn = PawnRef.Get();
	Be::Env E;
	const ADragonSky* Sky = ADragonSky::Get(this);
	E.bNight = Sky && Sky->IsNight();
	const EDragonWeather Wx = Sky ? Sky->Weather : EDragonWeather::Fair;
	E.Visibility01 = Wx == EDragonWeather::Fog ? 0.2 : (Wx == EDragonWeather::Overcast || Wx == EDragonWeather::Rain || Wx == EDragonWeather::Storm) ? 0.5 : 1.0;
	E.Rain01 = GetRain01();
	if (Pawn)
	{
		E.Dragon = DragonBridge::ToVec3(Pawn->GetPosM());
		E.DragonAglM = Pawn->GetPosM().Z - FMath::Max(0.0, Terrain.HeightAt(Pawn->GetPosM().X, Pawn->GetPosM().Y));
		E.DragonSpeed = Pawn->GetSpeedMS();
		E.DragonWet01 = Pawn->GetWet01();
	}
	// the fire on a lit post is near the pyre's top: hovering at 22 m over the cairn means 17 m over the fire; AGL is the cairn's
	std::vector<Be::Event> Ev;
	S.Relay.Tick(Dt, E, Be::Params(), Ev);
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	ADragonHearths* Hs = ADragonHearths::Get(this);
	for (const Be::Event& X : Ev)
	{
		const Be::Post& P = S.Relay.GetPost(X.PostIndex);
		const FName Hid = Bea_HearthId(P.Id);
		const FString Id = DragonBridge::ToF(P.Id);
		switch (X.What)
		{
		case Be::Event::Kind::Noticed:
			UE_LOG(LogDragon, Display, TEXT("[Hunt] relay: %s's keeper will see %s burning (in %.0f s)"), *Id, *DragonBridge::ToF(X.Why), (float)S.Relay.GetState(X.PostIndex).NoticeAt);
			break;
		case Be::Event::Kind::Catching:
			UE_LOG(LogDragon, Display, TEXT("[Hunt] relay: %s's keeper lights the tinder (%s)"), *Id, *DragonBridge::ToF(X.Why));
			if (Hs) Hs->SetBeaconLit(Hid, true);
			break;
		case Be::Event::Kind::Lit:
			++S.RelayLitCount;
			UE_LOG(LogDragon, Display, TEXT("[Hunt] relay: %s ablaze (%d lit)"), *Id, S.Relay.CountIn(Be::State::Lit));
			if (Hs) Hs->SetBeaconLit(Hid, true);
			if (WS) WS->AddFlag(FName(TEXT("relay.lit")), 1);
			AddIslandHeat(DragonBridge::ToFVector(P.Pos), DragonCore::Hunt::Wall::HeatEvent::BeaconLit);
			break;
		case Be::Event::Kind::Doused:
			UE_LOG(LogDragon, Display, TEXT("[Hunt] relay: he douses %s (the chain stops there)"), *Id);
			if (Hs) Hs->SetBeaconLit(Hid, false);
			if (WS) WS->AddFlag(FName(TEXT("relay.doused")), 1);
			RecordSign(DragonCore::Hunt::Wall::Sign::Snuffed, DragonBridge::ToFVector(P.Pos));
			break;
		case Be::Event::Kind::ReachedEnd:
			UE_LOG(LogDragon, Display, TEXT("[Hunt] relay: the fire reached %s: the Tíund knows; boats come"), *Id);
			if (WS) WS->SetFlag(FName(TEXT("relay.ketill")), 1);
			if (Pawn && (S.bRelayStory || (!bM6bUnattended && Wall.GetStoryReach() >= 2)))
				LaunchChase(DragonBridge::ToFVector(P.Pos), 2, 1, FName(TEXT("relay")));
			break;
		}
	}
	// the relay reads across the sea: past the flames' 250 m a lit post is a big glow (and a smoke column by day) out to 20 km,
	// sized with the distance so a fire on the horizon is still a point of light (the hearths' own far fire stops at 6 km)
	{
		const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
		ADragonFX* FX = ADragonFX::Get(this);
		static float GlowT = 0.f;
		GlowT -= Dt;
		if (PC && PC->PlayerCameraManager && FX && GlowT <= 0.f)
		{
			GlowT = 0.25f;
			const FVector Cam = PC->PlayerCameraManager->GetCameraLocation() / DragonUnits::M;
			for (int32 i = 0; i < S.Relay.Num(); ++i)
			{
				const Be::State St = S.Relay.GetState(i).S;
				if (St != Be::State::Lit && St != Be::State::Catching) continue;
				const FVector Fire = DragonBridge::ToFVector(S.Relay.GetPost(i).Pos);
				const double D = FVector::Dist(Cam, Fire);
				if (D < 250.0 || D > 20000.0) continue;
				const float Grow = St == Be::State::Catching ? 0.45f : 1.f;
				FDragonPuff G;
				G.Channel = 1;
				G.Kind = EDragonPuff::Glow;
				G.Pos = (Fire + FVector(0.0, 0.0, 1.5)) * DragonUnits::M;
				G.Vel = FVector(0.0, 0.0, 120.0);
				G.Life = 0.6f;
				G.Size0 = G.Size1 = (float)FMath::Max(900.0, D * 1.6) * Grow;
				G.Colour0 = FLinearColor(1.f, 0.42f, 0.1f) * 3.f;   // kept low enough that the exposure leaves it orange
				G.Colour1 = FLinearColor(0.9f, 0.28f, 0.05f) * 2.f;
				G.FadeIn = 0.15f;
				FX->Spawn(G);
				if (!E.bNight && D < 9000.0)
				{
					FDragonPuff Sm;
					Sm.Channel = 1;
					Sm.Kind = EDragonPuff::Smoke;
					Sm.Pos = (Fire + FVector(0.0, 0.0, 4.0)) * DragonUnits::M;
					Sm.Vel = FVector(0.0, 0.0, 450.0);
					Sm.Buoyancy = 60.f;
					Sm.Life = 18.f;
					Sm.Size0 = 800.f; Sm.Size1 = 5000.f;
					Sm.Colour0 = FLinearColor(0.12f, 0.115f, 0.11f); Sm.Colour1 = FLinearColor(0.3f, 0.29f, 0.28f);
					Sm.Intensity = 0.7f;
					FX->Spawn(Sm);
				}
			}
		}
	}
	// the dousing in progress: a hint for the HUD's toast (once)
	double Frac = 0.0;
	const int32 Dz = S.Relay.Dousing(&Frac);
	static int32 LastDousing = -1;
	if (Dz >= 0 && Dz != LastDousing) UE_LOG(LogDragon, Display, TEXT("[Hunt] relay: he is over %s's pyre, wet: dousing"), *DragonBridge::ToF(S.Relay.GetPost(Dz).Id));
	LastDousing = Dz;
	// Reach 2 (free roam): a lag that has him sounds Sighted and the nearest post within 2.5 km is lit
	if (!bM6bUnattended && Wall.GetStoryReach() >= 2 && IsRoused() && Pawn)
	{
		static double NextS = 0.0;
		if (PlayS >= NextS)
		{
			NextS = PlayS + 1200.0;
			int32 Best = -1;
			double BestD = 2500.0;
			for (int32 i = 0; i < S.Relay.Num(); ++i)
			{
				const double D = DragonCore::Dist2D(S.Relay.GetPost(i).Pos, E.Dragon);
				if (D < BestD && S.Relay.GetState(i).S == Be::State::Cold) { BestD = D; Best = i; }
			}
			if (Best >= 0) IgniteBeacon(FName(UTF8_TO_TCHAR(S.Relay.GetPost(Best).Id.c_str())), FName(TEXT("sighted")));
		}
	}
}
