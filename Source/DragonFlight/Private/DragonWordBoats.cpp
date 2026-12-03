#include "DragonHuntSubsystem.h"
#include "DragonHuntM6b.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonPawn.h"
#include "DragonPlacesSubsystem.h"
#include "DragonSky.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonGroundCore.h"
#include "Core/DragonPlacesCore.h"
#include "Core/DragonRegard.h"
#include "Core/DragonScentCore.h"
#include "Core/DragonShipCore.h"
#include "Core/DragonStickWallCore.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/DecalComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// M6b (IMPL_M6 §17): word-boats and false sign (STORY_BIBLE §6.5 "foul it"). The isles talk to the Tíund by boat: every few
// game hours a settlement sends a færing with word to the nearest Tíund camp. A Kin island's word is FALSE (a sighting on a
// beach he never uses: a false stick, DragonCore::Hunt::Wall::StickWall::RecordFalse, that moves the wall's clusters and
// teaches no doctrine); a Fearful island's is true (where he was last seen on its shores). His own decoy wing-marks on a
// beach where he does not live are false sign too. Gauti's hounds are not fooled: they follow scent, not sticks. And a
// tracker reads tracks: while Gauti is out, any of his tracks still readable within 25 m of him is a stick ("tracks read").

namespace
{
	namespace HW = DragonCore::Hunt::Wall;
	namespace Sh = DragonCore::Hunt::Ship;
	constexpr double WordEveryH = 3.0;          // game hours between the isles' word

	const TCHAR* WordBoats_GroundName(uint8 G)
	{
		static const TCHAR* Names[] = { TEXT("grass"), TEXT("moor"), TEXT("sand"), TEXT("snow"), TEXT("rock"), TEXT("bracken"), TEXT("water") };
		return G < UE_ARRAY_COUNT(Names) ? Names[G] : TEXT("ground");
	}
}

int32 UDragonHuntSubsystem::GetFalseSticks() const
{
	return Wall.Read().Fouled;
}

void UDragonHuntSubsystem::TickWordBoats(float Dt)
{
	FHuntM6b& S = M6();
	if (bM6bUnattended && !FParse::Param(FCommandLine::Get(), TEXT("HuntWordDemo"))) return;
	ADragonPawn* Pawn = PawnRef.Get();
	const UDragonPlacesSubsystem* Pl = UDragonPlacesSubsystem::Get(this);
	const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (!Pawn || !Pl || !Pl->IsLoaded() || !WS || Def.Camps.Num() == 0) return;
	const double NowH = GameHoursNow();
	const ADragonSky* Sky = ADragonSky::Get(this);
	const bool bNight = Sky && Sky->IsNight();

	// --- arrivals: the word is given at the camp -------------------------------------------------------------
	for (FHuntShipRec& Rr : S.Ships)
	{
		if (Rr.Role != FName(TEXT("word")) || Rr.bDone || !Rr.Boat.bArrived) continue;
		Rr.bDone = true;
		const std::string Isle = DragonBridge::ToStd(Rr.WordIsland);
		if (Rr.bFalseWord)
		{
			Wall.RecordFalse(HW::Sign::Sighting, NowH, DragonBridge::ToVec3(Rr.WordAt), 25.0, Isle, bNight);
			Wall.RecordFalse(HW::Sign::Landing, NowH, DragonBridge::ToVec3(Rr.WordAt), 0.0, Isle, bNight);
			++S.FalseSticks;
			UE_LOG(LogDragon, Display, TEXT("[Hunt] word-boat from %s reaches %s: a false sighting on %s at (%.0f, %.0f) (the wall holds %d false sticks)"),
				*Rr.FromPlace.ToString(), *Rr.ToCamp.ToString(), *Rr.WordIsland.ToString(), Rr.WordAt.X, Rr.WordAt.Y, Wall.Read().Fouled);
		}
		else
		{
			++S.TrueWords;
			Wall.Record(HW::Sign::Sighting, NowH, PlayS, DragonBridge::ToVec3(Rr.WordAt), 25.0, Isle, bNight, true);
			UE_LOG(LogDragon, Display, TEXT("[Hunt] word-boat from %s reaches %s: a true sighting on %s at (%.0f, %.0f)"),
				*Rr.FromPlace.ToString(), *Rr.ToCamp.ToString(), *Rr.WordIsland.ToString(), Rr.WordAt.X, Rr.WordAt.Y);
		}
		DrainWallEvents();
	}

	// --- departures: one word-boat at a time from each isle, every few game hours, once the Tíund is about -------
	if (Wall.GetStoryReach() >= 1)
	{
		if (S.NextWordH < 0.0) S.NextWordH = NowH + 1.0;
		if (NowH >= S.NextWordH)
		{
			S.NextWordH = NowH + WordEveryH;
			Sh::DepthFn Depth = [this](double X, double Y) { return -Terrain.HeightAt(X, Y); };
			for (const DragonCore::Places::Settlement& St : Pl->GetIndex().GetSettlements())
			{
				if (St.RegardIndex < 0 || St.Boats.empty()) continue;
				const FName Id = DragonBridge::ToName(St.Id);
				const EDragonRegardTier Tier = WS->GetTier(Id);
				const bool bKin = Tier == EDragonRegardTier::Kin;
				const bool bFear = Tier == EDragonRegardTier::Fear;
				if (!bKin && !bFear) continue;
				if (S.Ships.ContainsByPredicate([Id](const FHuntShipRec& Rr) { return Rr.Role == FName(TEXT("word")) && Rr.FromPlace == Id && !Rr.bDone; })) continue;
				// the nearest camp, and the sea off it. The isle's boat is often drawn up on the shingle (Settlements.json puts
				// færings at the nausts): it is launched into the nearest water a færing floats in (Pass 2: an isle whose first
				// boat lay ashore never sent its word, the route planner starting on dry land).
				FVector From = DragonBridge::ToFVector(St.Boats[0].PosM);
				if (-Terrain.HeightAt(From.X, From.Y) < 1.2)
				{
					bool bWet = false;
					for (double Rr = 10.0; Rr <= 900.0 && !bWet; Rr += 10.0)
						for (int32 k = 0; k < 24 && !bWet; ++k)
						{
							const double A = k * UE_DOUBLE_PI / 12.0;
							const FVector Q(From.X + FMath::Cos(A) * Rr, From.Y + FMath::Sin(A) * Rr, 0.0);
							if (-Terrain.HeightAt(Q.X, Q.Y) >= 1.5) { From = Q; bWet = true; }
						}
					if (!bWet) continue;
				}
				int32 Best = 0;
				for (int32 c = 1; c < Def.Camps.Num(); ++c)
					if (FVector::Dist2D(Def.Camps[c].CentreM, From) < FVector::Dist2D(Def.Camps[Best].CentreM, From)) Best = c;
				FVector To = Def.Camps[Best].CentreM;
				for (double Rr = 0.0; Rr < 3000.0 && -Terrain.HeightAt(To.X, To.Y) < 1.5; Rr += 50.0)
					To = Def.Camps[Best].CentreM + (From - Def.Camps[Best].CentreM).GetSafeNormal2D() * Rr;
				std::vector<DragonCore::Vec3> Route;
				if (!Sh::PlanRoute(DragonBridge::ToVec3(From), DragonBridge::ToVec3(To), 1.0, Depth, Route, 100.0, 1500.0)
					&& !Sh::PlanRoute(DragonBridge::ToVec3(From), DragonBridge::ToVec3(To), 1.0, Depth, Route, 150.0, 4000.0))   // round a headland
				{
					UE_LOG(LogDragon, Log, TEXT("[Hunt] word-boat: no sea route from %s to %s"), *Id.ToString(), *Def.Camps[Best].Id.ToString());
					continue;
				}
				const int32 Idx = SpawnShip(Sh::Kind::WordBoat, FName(TEXT("word")), From, 0.f);
				if (Idx == INDEX_NONE) continue;
				FHuntShipRec& Rr = S.Ships[Idx];
				Rr.Boat.Route = Route;
				Rr.FromPlace = Id;
				Rr.ToCamp = Def.Camps[Best].Id;
				Rr.WordIsland = DragonBridge::ToName(St.IslandId);
				Rr.bFalseWord = bKin;
				// a Kin isle names a beach on its own shore where he never comes; a Fearful one where he was
				const FVector C = DragonBridge::ToFVector(St.CentreM);
				if (bKin)
				{
					FVector Beach = C;
					for (int32 k = 0; k < 24; ++k)
					{
						const double A = (k * 2.39996) + (double)(GetTypeHash(Id) % 7);
						const FVector Q = C + FVector(FMath::Cos(A), FMath::Sin(A), 0.0) * (St.RadiusM + 300.0 + 40.0 * k);
						const double H = Terrain.HeightAt(Q.X, Q.Y);
						if (H > 0.4 && H < 4.0 && FVector::Dist2D(Q, Pawn->GetPosM()) > 1500.0) { Beach = Q; break; }
					}
					Rr.WordAt = Beach;
				}
				else Rr.WordAt = Pawn->GetPosM();
				++S.WordBoatsSent;
				UE_LOG(LogDragon, Display, TEXT("[Hunt] word-boat out from %s (%s) for %s: %s"), *Id.ToString(), bKin ? TEXT("Kin") : TEXT("Fearful"),
					*Rr.ToCamp.ToString(), bKin ? TEXT("a false word") : TEXT("true word"));
			}
		}
	}

	// --- his own decoy wing-marks on a beach where he does not live ---------------------------------------------
	double& PrevMarkKey = S.PrevMarkKey;
	const std::vector<DragonCore::Evidence::DragMark>& All = Pawn->GetDragMarks().All();
	const double MarkKey = All.empty() ? 0.0 : (double)All.back().Day * 24.0 + All.back().Hours + All.back().PosM.X * 1e-3;
	if (PrevMarkKey >= 0.0 && MarkKey != PrevMarkKey && !All.empty() && Wall.GetStoryReach() >= 1)
	{
		const FVector At = DragonBridge::ToFVector(All.back().PosM);
		int32 I = 0, J = 0;
		const bool bCell = HW::StickWall::HabitCellOf(At.X, At.Y, I, J);
		if (bCell && Wall.Habit(I, J) < 1.0f && !IsWitnessedNow())
		{
			Wall.RecordFalse(HW::Sign::Landing, NowH, DragonBridge::ToVec3(At), 0.0, DragonBridge::ToStd(IslandOf(At)), bNight);
			UE_LOG(LogDragon, Display, TEXT("[Hunt] decoy wing-marks on a beach he does not use (%.0f, %.0f): false sign for the wall"), At.X, At.Y);
			DrainWallEvents();
		}
	}
	PrevMarkKey = MarkKey;

	// --- a tracker reads his tracks: Gauti (the hound handler) walking within 25 m of a readable track ------------
	if (PackState == EPackState::Out && HandlerActor)
	{
		double& NextReadS = S.NextTrackReadS;
		if (PlayS >= NextReadS)
		{
			NextReadS = PlayS + 20.0;
			const double Rain = GetRain01();
			for (int32 i = Scent.Num() - 1; i >= FMath::Max(0, Scent.Num() - 400); --i)
			{
				const DragonCore::Hunt::Scent::Point& P = Scent.At(i);
				if (!DragonCore::Hunt::Scent::Trail::TrackVisible(P, NowH, Rain)) continue;
				if (FVector::Dist2D(DragonBridge::ToFVector(P.Pos), Handler.PosM) > 25.0) continue;
				const int32 SticksBefore = (int32)Wall.GetSticks().size();
				RecordSign(HW::Sign::Tracks, DragonBridge::ToFVector(P.Pos), true);
				const bool bCut = (int32)Wall.GetSticks().size() > SticksBefore;   // the wall takes one "tracks" stick per isle per 90 s
				++S.TracksRead;
				S.TrackSticks += bCut ? 1 : 0;
				UE_LOG(LogDragon, Display, TEXT("[Hunt] Gauti reads his tracks at (%.0f, %.0f): %s, %.0f min old, %.0f m from him (%s; %d read this outing)"), P.Pos.X, P.Pos.Y,
					WordBoats_GroundName((uint8)P.G), (NowH - P.T) * 60.0, FVector::Dist2D(DragonBridge::ToFVector(P.Pos), Handler.PosM),
					bCut ? TEXT("a \"tracks read\" stick") : TEXT("the wall already has his tracks here this minute"), S.TracksRead);
				break;
			}
		}
	}
	(void)Dt;
}

// --- footprints (IMPL_M6 §17): his tracks where the ground holds them, as long as the trail says they last ------------------
// Each print is four small decals (the broad pad and three toes splayed forward) on M_Scorch with its glow off: a dark, pressed
// mark. A ring of 24 prints (96 decals) made once; a print fades with its track's life (DragonCore::Hunt::Scent::TrackLifeH:
// snow 6 h, moor 3 h, sand 2 h, grass and bracken 1 h; rain thirds it) and is hidden beyond 350 m of the camera.

void UDragonHuntSubsystem::TickFootprints(float Dt)
{
	namespace Sc = DragonCore::Hunt::Scent;
	FHuntM6b& S = M6();
	AActor* Holder = S.SiteHolder.Get();
	if (!Holder) return;
	constexpr int32 NumPrints = 24;
	if (S.PrintDecals.Num() == 0)
	{
		UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/Materials/M_Scorch.M_Scorch"), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!Mat) return;
		S.Prints.SetNum(NumPrints);
		for (int32 i = 0; i < NumPrints * 4; ++i)
		{
			UDecalComponent* D = NewObject<UDecalComponent>(Holder, NAME_None, RF_Transient);
			D->SetAbsolute(true, true, true);
			D->SetupAttachment(Holder->GetRootComponent());
			D->RegisterComponent();
			UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Mat, Holder);
			MID->SetScalarParameterValue(TEXT("Glow"), 0.f);
			MID->SetScalarParameterValue(TEXT("Seed"), 3.7f * (float)i);
			MID->SetScalarParameterValue(TEXT("Fade"), 0.f);
			D->SetDecalMaterial(MID);
			D->SetFadeScreenSize(0.003f);
			D->SetVisibility(false);
			S.PrintDecals.Add(D);
			S.PrintMIDs.Add(MID);
		}
	}
	const double NowH = GameHoursNow();
	const double Rain = GetRain01();
	// a new point on his line: a print, if the ground keeps one
	if (Scent.Num() > 0 && Scent.LastSeq() != S.PrintSeq)
	{
		S.PrintSeq = Scent.LastSeq();
		const Sc::Point& P = *Scent.Newest();
		const double Life = Sc::TrackLifeH(P.G) / (1.0 + 2.0 * Rain);
		if (Life > 0.0)
		{
			FVector Dir(1.0, 0.0, 0.0);
			if (Scent.Num() > 1)
			{
				const Sc::Point& Q = Scent.At(Scent.Num() - 2);
				if (!P.bBreakBefore) Dir = (DragonBridge::ToFVector(P.Pos) - DragonBridge::ToFVector(Q.Pos)).GetSafeNormal2D();
			}
			if (Dir.IsNearlyZero()) Dir = FVector(1.0, 0.0, 0.0);
			const FVector Side(-Dir.Y, Dir.X, 0.0);
			S.bPrintLeft = !S.bPrintLeft;
			FHuntM6b::FPrint& Pr = S.Prints[S.PrintNext];
			Pr.PosM = DragonBridge::ToFVector(P.Pos) + Side * (S.bPrintLeft ? 1.0 : -1.0);
			Pr.PosM.Z = Terrain.HeightAt(Pr.PosM.X, Pr.PosM.Y);
			Pr.YawDeg = FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X));
			Pr.LaidH = P.T;
			Pr.LifeH = Life;
			Pr.bOn = true;
			const FRotator Down(-90.f, Pr.YawDeg, 0.f);
			const FVector Fw = Dir;
			struct FPart { double Fwd, Sd; float W, L, YawOff; };
			const FPart Parts[4] = { { -0.15, 0.0, 34.f, 44.f, 0.f }, { 0.55, -0.32, 10.f, 22.f, -28.f }, { 0.62, 0.0, 10.f, 24.f, 0.f }, { 0.55, 0.32, 10.f, 22.f, 28.f } };
			for (int32 k = 0; k < 4; ++k)
			{
				UDecalComponent* D = S.PrintDecals[S.PrintNext * 4 + k].Get();
				if (!D) continue;
				const FVector At = Pr.PosM + Fw * Parts[k].Fwd + Side * Parts[k].Sd;
				D->SetWorldLocationAndRotation(FVector(At.X, At.Y, Terrain.HeightAt(At.X, At.Y)) * DragonUnits::M, FRotator(-90.f, Pr.YawDeg + Parts[k].YawOff, 0.f));
				D->DecalSize = FVector(60.f, Parts[k].W, Parts[k].L);
				D->MarkRenderStateDirty();
			}
			(void)Down;
			S.PrintNext = (S.PrintNext + 1) % NumPrints;
		}
	}
	// fade with the track's life, hidden far off (1 Hz)
	S.PrintT -= Dt;
	if (S.PrintT > 0.f) return;
	S.PrintT = 1.f;
	FVector Cam = FVector::ZeroVector;
	const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (PC && PC->PlayerCameraManager) Cam = PC->PlayerCameraManager->GetCameraLocation() / DragonUnits::M;
	for (int32 i = 0; i < S.Prints.Num(); ++i)
	{
		FHuntM6b::FPrint& Pr = S.Prints[i];
		const double Age = NowH - Pr.LaidH;
		const float Fade = Pr.bOn ? (float)FMath::Clamp(1.0 - Age / FMath::Max(0.01, Pr.LifeH), 0.0, 1.0) : 0.f;
		if (Fade <= 0.f) Pr.bOn = false;
		const bool bShow = Pr.bOn && FVector::Dist(Cam, Pr.PosM) < 350.0;
		for (int32 k = 0; k < 4; ++k)
		{
			UDecalComponent* D = S.PrintDecals.IsValidIndex(i * 4 + k) ? S.PrintDecals[i * 4 + k].Get() : nullptr;
			if (!D) continue;
			if (D->IsVisible() != bShow) D->SetVisibility(bShow);
			if (UMaterialInstanceDynamic* M = S.PrintMIDs[i * 4 + k].Get()) M->SetScalarParameterValue(TEXT("Fade"), 0.75f * Fade);
		}
	}
}
