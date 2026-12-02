#include "UI/Hud/DragonHudModel.h"

#include "Core/DragonHudCore.h"
#include "Core/DragonAtlasCore.h"
#include "DragonAtlasSubsystem.h"
#include "DragonCoreBridge.h"
#include "DragonDialogue.h"
#include "DragonFlight.h"
#include "DragonGameInstance.h"
#include "DragonIds.h"
#include "DragonMarkers.h"
#include "DragonPawn.h"
#include "DragonNeedsComponent.h"
#include "DragonPrompts.h"
#include "DragonReport.h"
#include "DragonSaveGame.h"
#include "DragonSceneDirector.h"
#include "DragonSky.h"
#include "DragonStoryDirector.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "SceneView.h"
#include "UnrealClient.h"
#include "UI/DragonInput.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUITune.h"
#include "UI/Hud/DragonHudHunt.h"

namespace
{
	/** The local player's view this frame, ready to project many points (one GetProjectionData per frame). */
	struct FHudProjection
	{
		bool bOk = false;
		FMatrix ViewProj = FMatrix::Identity;
		FIntRect Rect;
		FVector2D PxToLocal = FVector2D(1.0, 1.0);
		FVector CameraCm = FVector::ZeroVector;
		/** Local units per unit of tangent across the view: projected radius = R / depth * Focal. */
		double FocalLocal = 1000.0;
	};

	FHudProjection MakeProjection(APlayerController* PC, const FVector2D& ViewSize)
	{
		FHudProjection Out;
		ULocalPlayer* LP = PC ? PC->GetLocalPlayer() : nullptr;
		if (!LP || !LP->ViewportClient || !LP->ViewportClient->Viewport) return Out;
		FViewport* VP = LP->ViewportClient->Viewport;
		const FIntPoint VS = VP->GetSizeXY();
		if (VS.X <= 0 || VS.Y <= 0) return Out;
		FSceneViewProjectionData PD;
		if (!LP->GetProjectionData(VP, PD)) return Out;
		Out.Rect = PD.GetConstrainedViewRect();
		if (Out.Rect.Width() <= 0 || Out.Rect.Height() <= 0) return Out;
		Out.ViewProj = PD.ComputeViewProjectionMatrix();
		// Viewport pixels -> the HUD layer's local units (the DPI curve's 1080 on the short side).
		Out.PxToLocal = FVector2D(ViewSize.X / VS.X, ViewSize.Y / VS.Y);
		Out.CameraCm = PD.ViewOrigin;
		Out.FocalLocal = PD.ProjectionMatrix.M[0][0] * Out.Rect.Width() * 0.5 * Out.PxToLocal.X;
		Out.bOk = true;
		return Out;
	}

	/**
	 * Projects a point (metres) to local units. Behind the camera the divide by a negative W mirrors
	 * the point through the centre; DragonCore::Hud::EdgePin mirrors it back (bOutBehind).
	 */
	bool ProjectWith(const FHudProjection& Pr, const FVector& PosM, FVector2D& OutLocal, bool& bOutBehind)
	{
		if (!Pr.bOk) return false;
		const FVector Cm = PosM * DragonUnits::M;
		const FVector4 R = Pr.ViewProj.TransformFVector4(FVector4(Cm.X, Cm.Y, Cm.Z, 1.0));
		bOutBehind = R.W <= 0.0;
		const double W = FMath::Abs(R.W) < 1e-6 ? (R.W < 0.0 ? -1e-6 : 1e-6) : R.W;
		const double Nx = FMath::Clamp(R.X / W, -1e6, 1e6), Ny = FMath::Clamp(R.Y / W, -1e6, 1e6);
		const double Px = Pr.Rect.Min.X + (0.5 + Nx * 0.5) * Pr.Rect.Width();
		const double Py = Pr.Rect.Min.Y + (0.5 - Ny * 0.5) * Pr.Rect.Height();
		OutLocal = FVector2D(Px * Pr.PxToLocal.X, Py * Pr.PxToLocal.Y);
		return true;
	}

	/** Compass bearing from A to B (metres, UE axes): north is UE -Y and east +X (ADragonPawn::GetCompassDegrees). */
	float BearingDeg(const FVector& FromM, const FVector& ToM)
	{
		const double Dx = ToM.X - FromM.X, Dy = ToM.Y - FromM.Y;
		double Deg = FMath::RadiansToDegrees(FMath::Atan2(Dx, -Dy));
		if (Deg < 0.0) Deg += 360.0;
		return (float)Deg;
	}

	/** A text from hud.csv, or the literal when the string tables have no such row (never "[key]" on the HUD). */
	FText HudText(const FName Key, const TCHAR* Fallback)
	{
		return FDragonStrings::Find(Key) ? FDragonStrings::Get(Key) : FText::FromString(Fallback);
	}

	/** ADragonPawn::GetModeName returns English; the HUD shows hud.csv's ui.hud.mode.* rows. */
	FText ModeText(const FString& Mode)
	{
		struct FMap { const TCHAR* Name; const TCHAR* Key; };
		static const FMap Map[] = {
			{ TEXT("Flying"), TEXT("ui.hud.mode.flying") }, { TEXT("Hover"), TEXT("ui.hud.mode.hover") },
			{ TEXT("Flat out"), TEXT("ui.hud.mode.flat_out") }, { TEXT("Turbo"), TEXT("ui.hud.mode.turbo") },
			{ TEXT("Drop"), TEXT("ui.hud.mode.drop") }, { TEXT("Zoom climb"), TEXT("ui.hud.mode.zoom_climb") },
			{ TEXT("Stall"), TEXT("ui.hud.mode.stall") }, { TEXT("Dive"), TEXT("ui.hud.mode.dive") },
			{ TEXT("Pull-up"), TEXT("ui.hud.mode.pull_up") }, { TEXT("Landing"), TEXT("ui.hud.mode.landing") },
			{ TEXT("Swimming"), TEXT("ui.hud.mode.swimming") }, { TEXT("Galloping"), TEXT("ui.hud.mode.galloping") },
			{ TEXT("Walking"), TEXT("ui.hud.mode.walking") }, { TEXT("Standing"), TEXT("ui.hud.mode.standing") },
		};
		for (const FMap& M : Map)
			if (Mode.Equals(M.Name, ESearchCase::IgnoreCase)) return HudText(FName(M.Key), M.Name);
		return FText::FromString(Mode);
	}

	/**
	 * The Regard settlement on an island (STORY_BIBLE §3.1: the island's tell). Settlement ids are
	 * place_<isle> except the home harbour and the Tithe's harbour, whose isles are named otherwise.
	 */
	FName SettlementOnIsland(FName IslandId)
	{
		static TMap<FName, FName> Map;
		static bool bBuilt = false;
		if (!bBuilt && FDragonIds::Settlements().Num() > 0)
		{
			bBuilt = true;
			for (const FName& Place : FDragonIds::Settlements())
			{
				FString Suffix = Place.ToString();
				Suffix.RemoveFromStart(TEXT("place_"));
				if (Suffix == TEXT("vardvik")) Suffix = TEXT("vardey");
				else if (Suffix == TEXT("ketilshofn")) Suffix = TEXT("ketill");
				const FName Isle(*(TEXT("isle_") + Suffix));
				if (FDragonIds::IsKnown(Isle)) Map.Add(Isle, Place);
			}
		}
		const FName* Found = Map.Find(IslandId);
		return Found ? *Found : NAME_None;
	}

	bool IsOccluded(const UDragonWorldSubsystem* WS, const FVector& FromCm, const FVector& ToCm)
	{
		// SYS_UI §5.5: a 12-step march over the baked heightmap. Never SolidAtM (a trace per step).
		constexpr int32 Steps = 12;
		for (int32 i = 1; i <= Steps; ++i)
		{
			const FVector P = FMath::Lerp(FromCm, ToCm, i / (double)(Steps + 1));
			if (WS->HeightAt(P.X, P.Y) > P.Z + 100.0) return true;
		}
		return false;
	}
}

void FDragonHudModelBuilder::Reset()
{
	LastIsland = NAME_None;
	LastVisitAt.Reset();
	LastMode.Reset();
	LastModeText = FText::GetEmpty();
	GhostVigour = 1.f;
	GhostHold = 0.f;
	LastShots = 6.f;
	ShotRechargeStart = -1.0;
	LastPromptKey.Reset();
	LastPromptSource = NAME_None;
	OcclusionCheckedAt.Reset();
	OcclusionCache.Reset();
	ToastIds.Reset();
	LastVigour = 1.f;
	MendingLeft = 0.f;
	bFlightCounted = false;
	bTutorial = false;
	TutorialLeftS = 0.f;
	TutorialTextKey = MAX_uint32;
	LastTellIsland = NAME_None;
	LastTellTier = -1;
	// ArrivalSerial and PromptSerial keep counting: modules only compare them for change.
}

bool FDragonHudModelBuilder::ProjectM(APlayerController* PC, const FVector& PosM, const FVector2D& ViewSize, FVector2D& OutLocal, bool& bOutBehind)
{
	const FHudProjection Pr = MakeProjection(PC, ViewSize);
	return ProjectWith(Pr, PosM, OutLocal, bOutBehind);
}

void FDragonHudModelBuilder::Build(UWorld* World, const FVector2D& ViewSize, double RealTime, float RealDt, FUiHudFrame& Out)
{
	if (LastWorld.Get() != World)
	{
		// A new world (title -> flight never travels, but PIE and tests do): no state may leak over.
		Reset();
		LastWorld = World;
	}

	Out.bValid = World != nullptr;
	Out.bFake = false;
	Out.RealTime = RealTime;
	Out.RealDt = RealDt;
	Out.ViewSize = ViewSize;
	Out.bGlance = false;     // the subsystem sets it after Build (UDragonUISubsystem::Glance)
	Out.Flight = FUiFlightView();
	Out.Cinema = FUiCinemaView();
	Out.bSaving = false;
	if (!World) return;

	const UDragonGameInstance* GI = UDragonGameInstance::Get(World);
	Out.bSaga = GI && GI->GetPlayMode() == EDragonPlayMode::Saga;
	APlayerController* PC = World->GetFirstPlayerController();
	ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;

	if (Pawn) BuildFlight(Pawn, RealDt, Out.Flight);
	BuildRegion(World, Pawn, RealTime, Out.Region);

	// Clock, weather, wind (top right).
	{
		FUiClockView& C = Out.Clock;
		C.bSaga = Out.bSaga;
		if (const ADragonSky* Sky = ADragonSky::Get(World))
		{
			C.Hours = Sky->Hours;
			C.Weather = FDragonUIFormat::Weather((uint8)Sky->Weather);
			const FVector Wind = Sky->GetWind() / DragonUnits::M;
			C.WindMS = (float)Wind.Size2D();
			// The wind blows toward Wind: it comes from the opposite bearing.
			C.WindFromDeg = BearingDeg(Wind, FVector::ZeroVector);
		}
		const UDragonWorldStateSubsystem* WSS = UDragonWorldStateSubsystem::Get(World);
		// Day index 0 is the saga's first day: shown as "Day 1".
		C.Day = (Out.bSaga && WSS) ? WSS->GetDay() + 1 : 0;
	}

	BuildObjective(World, Pawn, Out.Objective);
	BuildMarkers(World, PC, Pawn, ViewSize, RealTime, Out.Markers);
	BuildCondition(Pawn, RealDt, Out.Condition);
	// M2: the hunt's marks, threats, exposure, bind and struggle (and Weariness/Strain into the condition).
	FDragonHudHuntModel::Build(World, PC, ViewSize, RealTime, RealDt, Out.Hunt, Out.Condition);

	// The tutorial pushes before the bus is read, so it is resolved with this frame's prompts.
	BuildTutorial(World, PC, RealDt);
	{
		FUiPromptView& Pv = Out.Prompts;
		const UDragonPromptBus* Bus = UDragonPromptBus::Get(World);
		const FDragonPrompt* P1 = Bus ? Bus->GetPrimary() : nullptr;
		const FDragonPrompt* P2 = Bus ? Bus->GetSecondary() : nullptr;
		Pv.bHasPrimary = P1 != nullptr;
		if (P1) Pv.Primary = *P1;
		Pv.bHasSecondary = P2 != nullptr;
		if (P2) Pv.Secondary = *P2;
		// The pill animates in when what it says changes, not when the hold fills.
		const FName Src = P1 ? P1->Source : NAME_None;
		const bool bSameText = P1 ? P1->Text.ToString().Equals(LastPromptKey, ESearchCase::CaseSensitive) : LastPromptKey.IsEmpty();
		if (Src != LastPromptSource || !bSameText)
		{
			++PromptSerial;
			LastPromptSource = Src;
			if (P1) LastPromptKey = P1->Text.ToString();
			else LastPromptKey.Reset();
		}
		Pv.Serial = PromptSerial;
	}

	BuildToasts(World, Out.Toasts);
	BuildSubtitles(World, PC, ViewSize, Out.Subtitles);

	if (const ADragonSceneDirector* Sc = ADragonSceneDirector::Get(World))
	{
		FUiCinemaView& Cv = Out.Cinema;
		Cv.bScene = Sc->IsPlaying();
		Cv.Letterbox01 = Sc->GetLetterbox01();
		Cv.Fade01 = Sc->GetFade01();
		Cv.bSkipPrompt = Cv.bScene && Sc->ShowSkipPrompt();
		Cv.SkipHold01 = Sc->GetSkipHold01();
	}

	if (const UDragonSaveSubsystem* SS = UDragonSaveSubsystem::Get(World)) Out.bSaving = SS->ShouldShowSavingKnot();

	const FString Notice = DragonReport::Notice();
	if (!Notice.Equals(LastNotice, ESearchCase::CaseSensitive))
	{
		LastNotice = Notice;
		LastNoticeText = FText::FromString(Notice);
	}
	Out.Notice = LastNoticeText;
}

void FDragonHudModelBuilder::BuildFlight(ADragonPawn* Pawn, float RealDt, FUiFlightView& Out)
{
	Out.bValid = true;
	Out.SpeedMS = FMath::Abs(Pawn->GetSpeedMS());
	const FString Mode = Pawn->GetModeName();
	Out.bModeChanged = !LastMode.IsEmpty() && !Mode.Equals(LastMode, ESearchCase::CaseSensitive);
	if (Out.bModeChanged || LastMode.IsEmpty())
	{
		LastMode = Mode;
		LastModeText = ModeText(Mode);
	}
	Out.ModeName = LastModeText;

	const FDragonFlightModel& Fm = Pawn->GetFlight();
	Out.bGrounded = Pawn->IsGrounded();
	Out.bFlatOut = !Out.bGrounded && (Fm.bBursting || Fm.bTurbo);
	Out.AltitudeM = Pawn->GetAltitudeM();
	Out.AglM = Pawn->GetAGL();
	Out.Shots = Pawn->GetShots();
	Out.MaxShots = 6;
	Out.ShotRecharge01 = FMath::Clamp(Pawn->GetShotRecharge01(), 0.f, 1.f);
	Out.bAiming = Pawn->IsAiming();
	Out.bSwimming = Pawn->IsSwimming();
	Out.bLanding = Pawn->IsApproaching();
	Out.HeadingDeg = Pawn->GetCompassDegrees();
	// The knife charge IS the stamina pool (DragonFlightModel.cpp: rolls draw on it, it refills to
	// KNIFE_HOLD), so full charge = full stamina.
	Out.Stamina01 = FMath::Clamp(Pawn->GetKnifeCharge01(), 0.f, 1.f);
	// M4 (C5): the arc is Wind too, the seconds-scale flight stamina that gates the burst (1 with -NoNeeds).
	if (const UDragonNeedsComponent* Nd = Pawn->GetNeeds()) Out.Stamina01 = FMath::Min(Out.Stamina01, Nd->GetWindArc01());
	Out.bKnifeOrRoll = Fm.RollDir != 0 || FMath::Abs(Fm.KnifeAmount) > 0.3f;
	Out.Health = Pawn->GetHealth();
	(void)RealDt;
}

void FDragonHudModelBuilder::BuildRegion(UWorld* World, ADragonPawn* Pawn, double RealTime, FUiRegionView& Out)
{
	static FDragonTuned RepeatAfterS(TEXT("Banner.RepeatAfterS"), 600.f);

	Out.Tell = FText::GetEmpty();
	if (!Pawn)
	{
		Out.IslandId = NAME_None;
		Out.Name = FText::GetEmpty();
		Out.Gloss = FText::GetEmpty();
		Out.bOver = false;
		Out.DistanceKm = 0.f;
		Out.ArrivalSerial = ArrivalSerial;
		return;
	}

	double DistCm = 0.0;
	const FName Id = FDragonIds::IslandAt(World, Pawn->GetActorLocation(), &DistCm);
	if (Id != Out.IslandId || Out.Name.IsEmpty())
	{
		Out.Name = Id.IsNone() ? FText::GetEmpty() : FDragonIds::Display(Id);
		Out.Gloss = Id.IsNone() ? FText::GetEmpty() : FDragonIds::Gloss(Id);
	}
	Out.IslandId = Id;
	// (M3 round 2: inside Varðvík's harbour mouth the corner read "Open Sea") the region line counts the
	// isle's own bays and sounds as the isle: within RegionBayM of its coast circle. Arrival, discovery
	// and the banner keep the strict test (over the island itself).
	static FDragonTuned RegionBayM(TEXT("Region.BayM"), 600.f);
	const bool bStrictOver = !Id.IsNone() && DistCm < 0.0;
	Out.bOver = !Id.IsNone() && DistCm < RegionBayM.Get() * DragonUnits::M;
	Out.DistanceKm = Id.IsNone() ? 0.f : (float)(FMath::Max(DistCm, 0.0) / 100000.0);

	// Arrival (SYS_UI §5.11): a banner the first time he is over an island, a quieter one on a
	// return, none if he was over it within the last 10 minutes. The canvas reset its "last island"
	// 1.5 km off the coast, so skimming the shore does not re-announce it.
	UDragonWorldStateSubsystem* WSS = UDragonWorldStateSubsystem::Get(World);
	if (bStrictOver)
	{
		if (Id != LastIsland)
		{
			const double* Seen = LastVisitAt.Find(Id);
			const bool bDiscovered = WSS && WSS->IsDiscovered(Id);
			const bool bFirst = !Seen && !bDiscovered;
			if (!Seen || RealTime - *Seen > RepeatAfterS.Get())
			{
				++ArrivalSerial;
				bLastArrivalFirst = bFirst;
			}
			LastIsland = Id;
		}
		LastVisitAt.Add(Id, RealTime);
	}
	else if (DistCm > 1500.0 * DragonUnits::M)
	{
		LastIsland = NAME_None;
	}
	Out.ArrivalSerial = ArrivalSerial;
	Out.bArrivalFirstVisit = bLastArrivalFirst;

	// Saga: what this island's people call him, by their Regard (STORY_BIBLE §3.1, ROADMAP C31).
	const UDragonGameInstance* GI = UDragonGameInstance::Get(World);
	if (GI && GI->GetPlayMode() == EDragonPlayMode::Saga && WSS && !Id.IsNone())
	{
		const FName Place = SettlementOnIsland(Id);
		if (!Place.IsNone())
		{
			// M5: "Gestr" is his name only once Mór has given it (Ch II, the flag gestr_named); Kin before that
			// still call him the Summer-guest.
			int32 Tier = (int32)WSS->GetTier(Place);
			if (Tier == 3 && WSS->GetFlag(TEXT("gestr_named")) == 0) Tier = 2;
			if (Id != LastTellIsland || Tier != LastTellTier)
			{
				static const TCHAR* TierKeys[] = { TEXT("ui.hud.tell.fear"), TEXT("ui.hud.tell.wary"), TEXT("ui.hud.tell.tolerant"), TEXT("ui.hud.tell.kin") };
				FFormatNamedArguments Args;
				Args.Add(TEXT("name"), FDragonStrings::Get(TierKeys[FMath::Clamp(Tier, 0, 3)]));
				LastTellText = FDragonStrings::Format(TEXT("ui.hud.tell.format"), Args);
				LastTellIsland = Id;
				LastTellTier = Tier;
			}
			Out.Tell = LastTellText;
		}
	}
}

void FDragonHudModelBuilder::BuildObjective(UWorld* World, ADragonPawn* Pawn, FUiObjectiveView& Out)
{
	Out.DistanceM = -1.f;
	Out.BearingDeg = 0.f;
	Out.DeltaHeightM = 0.f;

	// M3: a pin or place the player tracks on Mór's Chart reads "Tracking: nest?" under the story's line
	// (or alone in free flight), and the distance and bearing follow it (SYS_UI §8.6). The text is
	// formatted only when the track changes, never per frame.
	static uint32 TrackHash = 0;
	static FText TrackText;
	static FVector2D TrackPosM = FVector2D::ZeroVector;
	bool bTrack = false;
	if (const UDragonAtlasSubsystem* Atlas = UDragonAtlasSubsystem::Get(World))
	{
		using DragonCore::Atlas::TrackKind;
		const DragonCore::Atlas::Track& T = Atlas->GetTrack();
		if (T.Kind == TrackKind::Pin || T.Kind == TrackKind::Place)
		{
			// The atlas names it as the chart does (never the raw id: "Tracking: view_vardey", fix round 2).
			const FString Label = Atlas->GetTrackLabel().ToString();
			const uint32 H = HashCombine(GetTypeHash(Label), HashCombine((uint32)T.Kind + 1u, GetTypeHash(DragonBridge::ToF(T.Id)))) | 1u;
			if (H != TrackHash)
			{
				FFormatNamedArguments Args;
				Args.Add(TEXT("label"), FText::FromString(Label));
				TrackText = FDragonStrings::Format(TEXT("ui.hud.tracking"), Args);
				TrackHash = H;
			}
			TrackPosM = FVector2D(T.X, T.Y);
			bTrack = true;
		}
	}
	auto ApplyTrack = [&]()
	{
		if (!bTrack || !Pawn || Out.bTold) return;
		const FVector P = Pawn->GetPosM();
		const FVector At(TrackPosM.X, TrackPosM.Y, P.Z);
		Out.DistanceM = (float)FVector::Dist2D(P, At);
		Out.BearingDeg = BearingDeg(P, At);
		Out.DeltaHeightM = 0.f;
	};

	const UDragonStoryDirector* SD = UDragonStoryDirector::Get(World);
	if (!SD || !SD->IsRunning() || !SD->GetObjective().IsVisible())
	{
		if (bTrack)
		{
			// Free flight (or between beats): the tracked waypoint alone is the objective block.
			if (Out.Objective.Serial != TrackHash) { Out.Objective = FDragonObjective(); Out.Objective.Line = TrackText; Out.Objective.Serial = TrackHash; }
			Out.bTold = FDragonUISettings::Get().Guidance == EDragonGuidance::Told;
			ApplyTrack();
			return;
		}
		if (Out.Objective.IsVisible() || Out.Objective.Serial != 0) Out.Objective = FDragonObjective();
		Out.bTold = false;
		return;
	}
	const FDragonObjective& O = SD->GetObjective();
	const uint32 Serial = bTrack ? HashCombine(O.Serial, TrackHash) : O.Serial;
	if (Serial != Out.Objective.Serial || !Out.Objective.IsVisible())
	{
		Out.Objective = O;
		if (bTrack) { Out.Objective.Sub = TrackText; Out.Objective.Serial = Serial; }
	}
	// Told guidance never shows a distance; nor does a beat that gives directions (as the canvas did).
	Out.bTold = FDragonUISettings::Get().Guidance == EDragonGuidance::Told || !O.Directions.IsEmpty();
	if (bTrack) { ApplyTrack(); return; }
	if (O.bHasTarget && Pawn)
	{
		const FVector P = Pawn->GetPosM();
		Out.DistanceM = (float)FVector::Dist2D(P, O.TargetM);
		Out.BearingDeg = BearingDeg(P, O.TargetM);
		Out.DeltaHeightM = (float)(O.TargetM.Z - P.Z);
	}
}

void FDragonHudModelBuilder::BuildMarkers(UWorld* World, APlayerController* PC, ADragonPawn* Pawn, const FVector2D& ViewSize, double RealTime, TArray<FUiMarkerView>& Out)
{
	static FDragonTuned MaxM(TEXT("Markers.MaxM"), 1500.f);
	static FDragonTuned SideInset(TEXT("Markers.SideInset"), 64.f);
	static FDragonTuned TopBottomInset(TEXT("Markers.TopBottomInset"), 150.f);
	static FDragonTuned CompassPlaceM(TEXT("Compass.PlaceM"), 3000.f);
	constexpr int32 Budget = 16;    // SYS_UI §5.5 (the 24 hunter marks are M2's)

	Out.Reset();
	if (!Pawn || !PC) return;
	const FHudProjection Pr = MakeProjection(PC, ViewSize);
	const FVector MeM = Pawn->GetPosM();
	const float Heading = Pawn->GetCompassDegrees();
	const UGameInstance* GInst = World->GetGameInstance();
	const UDragonWorldSubsystem* WS = GInst ? GInst->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const float FadeFrom = 300.f, FadeTo = FMath::Max(MaxM.Get(), FadeFrom + 1.f);

	auto AddOne = [&](FName Id, EDragonMarkerKind Kind, const FVector& PosM, float RadiusM, const FText& Label, FName Icon, bool bPrecise)
	{
		if (Out.Num() >= Budget) return;
		const float Dist = (float)FVector::Dist2D(MeM, PosM);
		const bool bStory = Kind == EDragonMarkerKind::Story;
		// Places and pins: on the compass within 3 km, in the world within MaxM, fading from 300 m.
		if (!bStory && Dist > FMath::Max(CompassPlaceM.Get(), FadeTo)) return;
		// The objective ring hides when he is on it (within 40 m, or inside its search circle).
		if (bStory && (Dist < 40.f || (RadiusM > 0.f && Dist < RadiusM))) return;

		FUiMarkerView& V = Out.AddDefaulted_GetRef();
		V.Id = Id;
		V.Kind = Kind;
		V.Label = Label;
		V.Icon = Icon;
		V.bPrecise = bPrecise;
		V.DistanceM = Dist;
		V.BearingDeg = BearingDeg(MeM, PosM);
		V.CompassOffsetDeg = (float)DragonCore::Hud::CompassOffset(V.BearingDeg, Heading);
		V.Alpha = bStory ? 1.f : FMath::Clamp(1.f - (Dist - FadeFrom) / (FadeTo - FadeFrom), 0.f, 1.f);

		// A ground marker (Z unknown or under the terrain) floats 3 m over the ground, so the ring
		// does not sink into the hill it marks and the occlusion march does not hit its own ground.
		FVector TargetM = PosM;
		if (WS)
		{
			const double GroundM = WS->HeightAt(PosM.X * DragonUnits::M, PosM.Y * DragonUnits::M) / DragonUnits::M;
			TargetM.Z = FMath::Max(TargetM.Z, GroundM + 3.0);
		}

		FVector2D Sp;
		bool bBehind = false;
		if (!ProjectWith(Pr, TargetM, Sp, bBehind))
		{
			V.bOnScreen = false;
			V.ScreenPos = ViewSize * 0.5;
			return;
		}
		double X = 0.0, Y = 0.0, Ang = 0.0;
		const bool bPinned = DragonCore::Hud::EdgePin(Sp.X, Sp.Y, bBehind, ViewSize.X, ViewSize.Y, SideInset.Get(), TopBottomInset.Get(), X, Y, Ang);
		V.bOnScreen = !bPinned;
		V.ScreenPos = FVector2D(X, Y);
		V.EdgeAngleRad = (float)Ang;
		if (RadiusM > 0.f && !bBehind)
		{
			const double DepthM = FMath::Max(FVector::Dist(Pr.CameraCm / DragonUnits::M, TargetM), 1.0);
			V.RadiusPx = (float)FMath::Min(RadiusM / DepthM * Pr.FocalLocal, ViewSize.Y);
		}

		// Behind terrain: drawn at 35 % without a label. Checked at most every 0.2 s per marker.
		if (WS && V.bOnScreen)
		{
			const double* At = OcclusionCheckedAt.Find(Id);
			if (!At || RealTime - *At >= 0.2)
			{
				OcclusionCheckedAt.Add(Id, RealTime);
				OcclusionCache.Add(Id, IsOccluded(WS, Pr.CameraCm, TargetM * DragonUnits::M));
			}
			V.bOccluded = OcclusionCache.FindRef(Id);
		}
	};

	bool bHaveStory = false;
	NearestScratch.Reset();
	if (const UDragonMarkerSubsystem* MS = UDragonMarkerSubsystem::Get(World)) MS->GetNearest(MeM, Budget, NearestScratch);
	for (const FDragonMarker* M : NearestScratch)
	{
		if (!M || !M->bVisible) continue;
		bHaveStory |= M->Kind == EDragonMarkerKind::Story;
		AddOne(M->Id, M->Kind, M->PosM, M->RadiusM, M->Label, M->Icon, M->bPrecise);
	}

	// The objective's own target when the story set no marker for it (Marked guidance only: under
	// Told the objective is found by its directions, SYS_UI §5.4).
	if (!bHaveStory)
	{
		const UDragonStoryDirector* SD = UDragonStoryDirector::Get(World);
		const bool bMarked = FDragonUISettings::Get().Guidance == EDragonGuidance::Marked;
		if (SD && SD->IsRunning() && bMarked)
		{
			const FDragonObjective& O = SD->GetObjective();
			if (O.IsVisible() && O.bHasTarget && O.Directions.IsEmpty())
			{
				static const FName ObjectiveId(TEXT("ui.objective"));
				AddOne(ObjectiveId, EDragonMarkerKind::Story, O.TargetM, O.AreaRadiusM, FText::GetEmpty(), NAME_None, O.AreaRadiusM <= 0.f);
				if (Out.Num() > 1) Out.Sort([](const FUiMarkerView& A, const FUiMarkerView& B) { return A.DistanceM < B.DistanceM; });
			}
		}
	}

	// Forget the occlusion of markers that are gone (a few times a minute; the maps stay tiny).
	if (RealTime >= OcclusionPruneAt)
	{
		OcclusionPruneAt = RealTime + 10.0;
		for (auto It = OcclusionCheckedAt.CreateIterator(); It; ++It)
		{
			if (!Out.ContainsByPredicate([&](const FUiMarkerView& V) { return V.Id == It.Key(); }))
			{
				OcclusionCache.Remove(It.Key());
				It.RemoveCurrent();
			}
		}
	}
}

void FDragonHudModelBuilder::BuildCondition(ADragonPawn* Pawn, float RealDt, FUiConditionView& Out)
{
	static FDragonTuned GhostHoldS(TEXT("Cond.GhostHoldS"), 0.6f);
	static FDragonTuned GhostDrain(TEXT("Cond.GhostDrain"), 0.4f);

	// M1C: vigour mirrors the pawn's health; bind and injuries arrive with the hunt (M2).
	Out.Bind01 = 0.f;
	Out.Injuries.Reset();
	Out.Fed01 = 1.f;
	Out.Wet01 = 0.f;
	Out.bShowFed = Out.bShowWet = false;
	if (!Pawn)
	{
		Out.Vigour01 = Out.VigourGhost01 = 1.f;
		Out.bMending = false;
		return;
	}
	// M4: Fed and Wet wings. Fed shows when he is hungry and for 4 s after a catch; Wet while his wings are wet.
	if (const UDragonNeedsComponent* Nd = Pawn->GetNeeds(); Nd && Nd->IsEnabled())
	{
		Out.Fed01 = FMath::Clamp(Nd->GetFed01(), 0.f, 1.f);
		Out.Wet01 = FMath::Clamp(Nd->GetWet01(), 0.f, 1.f);
		if (LastFed01 >= 0.f && Out.Fed01 > LastFed01 + 0.005f) FedShowLeft = 4.f;
		FedShowLeft = FMath::Max(0.f, FedShowLeft - RealDt);
		LastFed01 = Out.Fed01;
		Out.bShowFed = Nd->IsHungry() || FedShowLeft > 0.f;
		Out.bShowWet = Out.Wet01 > 0.1f;
	}
	const float V = FMath::Clamp(Pawn->GetHealth() / 100.f, 0.f, 1.f);
	// The Madder ghost shows how much the last hit took: it holds, then drains at 40 %/s. A new hit
	// restarts the hold.
	if (V < LastVigour - 1e-4f) GhostHold = 0.f;
	if (V >= GhostVigour)
	{
		GhostVigour = V;
		GhostHold = 0.f;
	}
	else
	{
		GhostHold += RealDt;
		if (GhostHold > GhostHoldS.Get()) GhostVigour = FMath::Max(V, GhostVigour - GhostDrain.Get() * RealDt);
	}
	MendingLeft = V > LastVigour + 1e-5f ? 0.5f : FMath::Max(0.f, MendingLeft - RealDt);
	LastVigour = V;
	Out.Vigour01 = V;
	Out.VigourGhost01 = GhostVigour;
	Out.bMending = MendingLeft > 0.f && V < 0.999f;
}

void FDragonHudModelBuilder::BuildToasts(UWorld* World, TArray<FUiToastView>& Out)
{
	Out.Reset();
	SeenToastKeys.Reset();
	if (const UDragonStoryDirector* SD = UDragonStoryDirector::Get(World))
	{
		for (const FDragonToast& T : SD->GetToasts())
		{
			// Story toasts have no id: the same kind and text is the same toast (its slide-in plays once).
			const uint32 Key = HashCombine(GetTypeHash(T.Kind), GetTypeHash(T.Line1.ToString()));
			uint32* Id = ToastIds.Find(Key);
			if (!Id) Id = &ToastIds.Add(Key, NextToastId++);
			SeenToastKeys.Add(Key);
			FUiToastView& V = Out.AddDefaulted_GetRef();
			V.Id = *Id;
			V.Kind = T.Kind;
			V.Line1 = T.Line1;
			V.Line2 = T.Line2;
			V.Age = T.Age;
			V.Duration = T.Duration;
			V.Count = T.Count;
		}
	}
	// A toast that left and comes back later is a new toast (it slides in again).
	if (ToastIds.Num() > SeenToastKeys.Num())
		for (auto It = ToastIds.CreateIterator(); It; ++It)
			if (!SeenToastKeys.Contains(It.Key())) It.RemoveCurrent();
}

void FDragonHudModelBuilder::BuildSubtitles(UWorld* World, APlayerController* PC, const FVector2D& ViewSize, FUiSubtitleView& Out)
{
	Out.Lines.Reset();
	Out.OffscreenSide.Reset();
	Out.bHasCard = false;
	const UDragonDialogueSubsystem* D = UDragonDialogueSubsystem::Get(World);
	if (!D) return;

	const FDragonUISettings& S = FDragonUISettings::Get();
	const ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	FHudProjection Pr;
	bool bProjMade = false;
	for (const FDragonSubtitle& L : D->GetVisible())
	{
		// SYS_UI §5.12: ambient chatter beyond 80 m only with "All"; story lines always show.
		if (L.bAmbient)
		{
			if (S.AmbientSubs == EDragonAmbientSubs::Off) continue;
			if (S.AmbientSubs == EDragonAmbientSubs::NearOnly && L.bHasSource && Pawn && FVector::Dist(Pawn->GetPosM(), L.SourceM) > 80.0) continue;
		}
		Out.Lines.Add(L);
		int8 Side = 0;
		if (L.bHasSource && PC)
		{
			if (!bProjMade)
			{
				Pr = MakeProjection(PC, ViewSize);
				bProjMade = true;
			}
			FVector2D Sp;
			bool bBehind = false;
			if (ProjectWith(Pr, L.SourceM, Sp, bBehind) && (bBehind || Sp.X < 0.0 || Sp.X > ViewSize.X))
			{
				double Dx = Sp.X - ViewSize.X * 0.5;
				if (bBehind) Dx = -Dx;
				Side = Dx < 0.0 ? -1 : 1;
			}
		}
		Out.OffscreenSide.Add(Side);
	}
	if (const FDragonSpeakerCard* C = D->GetSpeakerCard())
	{
		Out.bHasCard = true;
		Out.Card = *C;
	}
}

void FDragonHudModelBuilder::BuildTutorial(UWorld* World, APlayerController* PC, float RealDt)
{
	static FDragonTuned TutorialS(TEXT("Tutorial.KeysS"), 40.f);
	static FDragonTuned TutorialFlights(TEXT("Tutorial.KeysFlights"), 3.f);

	UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
	const bool bFlying = UI && UI->IsFlying() && PC && Cast<ADragonPawn>(PC->GetPawn()) != nullptr;
	if (!bFlightCounted && bFlying)
	{
		// One flight = one world started and flown. Unattended runs, -UiFake and shots never count
		// (and never show it): the gallery and the bench must not depend on the player's history.
		bFlightCounted = true;
		const bool bQuiet = UDragonGameInstance::IsUnattendedRun() || FDragonUIFake::IsOn() || UI->IsShotMode();
		const int32 Started = FDragonUISettings::Get().FlightsStarted;
		if (!bQuiet && Started < FMath::RoundToInt(TutorialFlights.Get()))
		{
			bTutorial = true;
			TutorialLeftS = TutorialS.Get();
			FDragonUISettings::Edit(EDragonSettingsGroup::None, [](FDragonUISettings& S) { ++S.FlightsStarted; });
			UE_LOG(LogDragon, Log, TEXT("[UI] tutorial: the keys prompt for flight %d"), Started + 1);
		}
	}
	if (!bTutorial) return;
	// Only time in the air counts: an open hub does not use up the first 40 seconds.
	if (bFlying) TutorialLeftS -= RealDt;
	if (TutorialLeftS <= 0.f)
	{
		bTutorial = false;
		return;
	}
	if (!bFlying) return;

	// The keys are the live bindings on the device the player is using (rebinding, pad).
	const EUiInputDevice Dev = UI->GetGlyphDevice();
	const FDragonActions& Act = FDragonActions::Get();
	const uint32 Key = (uint32)Dev * 1000003u + Act.GetSerial();
	if (Key != TutorialTextKey)
	{
		TutorialTextKey = Key;
		auto Label = [&](EDragonAction A)
		{
			const FKey K = Act.PrimaryKey(A, Dev);
			return K.IsValid() ? FDragonActions::KeyLabel(K) : FText::FromString(TEXT("-"));
		};
		FFormatNamedArguments Args;
		Args.Add(TEXT("pause"), Label(EDragonAction::Pause));
		Args.Add(TEXT("chart"), Label(EDragonAction::Chart));
		Args.Add(TEXT("controls"), Label(EDragonAction::ControlsRef));
		// The pad has no Controls button: its line names only the two it has.
		const bool bPadLine = Dev == EUiInputDevice::Gamepad && !Act.PrimaryKey(EDragonAction::ControlsRef, Dev).IsValid();
		TutorialText = FDragonStrings::Format(bPadLine ? TEXT("ui.hud.tutorial.keys_pad") : TEXT("ui.hud.tutorial.keys"), Args);
	}
	if (UDragonPromptBus* Bus = UDragonPromptBus::Get(World))
	{
		static const FName Source(TEXT("ui.tutorial"));
		FDragonPrompt Pr;
		Pr.Source = Source;
		Pr.Text = TutorialText;
		Pr.Priority = EDragonPromptPriority::Tutorial;
		Bus->Push(Pr);
	}
}
