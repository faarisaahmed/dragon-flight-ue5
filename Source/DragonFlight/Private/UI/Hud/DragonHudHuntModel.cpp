#include "UI/Hud/DragonHudHunt.h"

#include "DragonCaptivity.h"
#include "DragonFlight.h"
#include "DragonGameInstance.h"
#include "DragonHuntProjectiles.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntTypes.h"
#include "DragonHuntVerify.h"
#include "DragonNeedsComponent.h"
#include "DragonIds.h"
#include "DragonPawn.h"
#include "DragonPrompts.h"
#include "DragonRestraintComponent.h"
#include "DragonWorldStateSubsystem.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "SceneView.h"
#include "UnrealClient.h"
#include "UI/DragonInput.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUITune.h"
#include "UI/DragonUITypes.h"

// FUiHuntView from the game, once per frame (IMPL_M2 §6; SYS_UI §6). Reads the hunt subsystem's HUD
// queries (marks, threats, exposure), the pawn's restraint component (Bind, glyphs, the struggle) and
// the captivity (the cart's rock, the objective line). Nothing here traces: occlusion is each person's
// own LOS flag from perception.

namespace
{
	constexpr float MaxTti = 2.5f;          // SYS_UI §6.3: chevrons only inside 2.5 s
	constexpr float LeadS = 0.4f;           // the on-screen hairline runs 0.4 s ahead of the net
	constexpr float ArcMergeDeg = 12.f;
	constexpr int32 MaxArcs = 8;
	constexpr int32 MaxIncoming = 6;
	constexpr int32 MaxMarks = 24;
	constexpr float FirstNetSlowS = 1.2f;   // SYS_UI §6.3: 30 % for 1.2 s, the only time-dilation tutorial
	constexpr float FirstNetSlow = 0.3f;
	constexpr float FirstNetPromptS = 3.5f;

	/**
	 * One projection per frame for every mark, arc and net. FDragonHudModelBuilder::ProjectM computes the
	 * view (GetProjectionData) on every call; with up to 24 marks, 8 arcs and 6 nets that is ~40 view
	 * set-ups a frame for numbers that cannot change within it. Same maths as DragonHudModel.cpp.
	 */
	struct FProj
	{
		bool bOk = false;
		FMatrix ViewProj = FMatrix::Identity;
		FIntRect Rect;
		FVector2D PxToLocal = FVector2D(1.0, 1.0);
	};

	FProj MakeProj(APlayerController* PC, const FVector2D& ViewSize)
	{
		FProj Out;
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
		Out.PxToLocal = FVector2D(ViewSize.X / VS.X, ViewSize.Y / VS.Y);
		Out.bOk = true;
		return Out;
	}

	/** Metres -> local HUD units. Behind the camera the point comes out mirrored through the centre (bBehind). */
	bool Project(const FProj& Pr, const FVector& PosM, FVector2D& OutLocal, bool& bOutBehind)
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

	/** Screen bearing of a projected point from the centre: 0 = up, clockwise (behind: mirrored back). */
	float RingBearing(const FVector2D& Sp, bool bBehind, const FVector2D& ViewSize)
	{
		FVector2D D = Sp - ViewSize * 0.5;
		if (bBehind) D = -D;
		if (D.SizeSquared() < 1e-6) D = FVector2D(0.0, -1.0);
		return (float)FMath::Atan2(D.X, -D.Y);
	}

	bool OnScreen(const FVector2D& Sp, bool bBehind, const FVector2D& ViewSize)
	{
		return !bBehind && Sp.X >= 0.0 && Sp.Y >= 0.0 && Sp.X <= ViewSize.X && Sp.Y <= ViewSize.Y;
	}

	FText Label(const TCHAR* Key, const TCHAR* Fallback)
	{
		const FName K(Key);
		return FDragonStrings::Find(K) ? FDragonStrings::Get(K) : FText::FromString(Fallback);
	}

	EUiHuntStage StageFor(EHuntStage S)
	{
		switch (S)
		{
		case EHuntStage::Shadow: return EUiHuntStage::Shadow;
		case EHuntStage::Pin: return EUiHuntStage::Pin;
		case EHuntStage::Close: return EUiHuntStage::Close;
		case EHuntStage::Bind: return EUiHuntStage::Bind;
		case EHuntStage::Secure: return EUiHuntStage::Secure;
		case EHuntStage::Fallback: return EUiHuntStage::Fallback;
		default: return EUiHuntStage::None;
		}
	}

	/**
	 * The mark's shape from the mind (SYS_UI §6.1). Down beats everything (he is out, unhurt); the swing
	 * beats Alert (it is the tell); a calm man gets the Faint dot only when the dragon is on foot within
	 * 60 m (bFaintOk), otherwise no mark at all (returns Count).
	 */
	EUiHuntMark ShapeFor(const FHuntMarkInfo& M, bool bFaintOk)
	{
		if (M.bDown) return EUiHuntMark::Down;
		if (M.bWindingUp) return EUiHuntMark::WindingUp;
		switch (M.State)
		{
		case EHuntState::Alert: return EUiHuntMark::Alert;
		case EHuntState::Investigate:
		case EHuntState::Search:
		case EHuntState::Staggered: return EUiHuntMark::Searching;
		case EHuntState::Suspicious:
		case EHuntState::Fleeing:
		case EHuntState::Regroup: return EUiHuntMark::Suspicious;
		case EHuntState::GettingUp: return EUiHuntMark::Down;
		default: break;
		}
		// Calm, or a duty in captivity (hauling, the guard): by what he has noticed of the dragon.
		if (M.Aware >= 1.f) return EUiHuntMark::Alert;
		if (M.Aware >= 0.3f) return EUiHuntMark::Suspicious;
		return bFaintOk && M.DistanceM <= 60.f ? EUiHuntMark::Faint : EUiHuntMark::Count;
	}

	/** Builder state that must outlive a frame (the view itself is a snapshot). One per process: one HUD. */
	struct FHuntModelState
	{
		TWeakObjectPtr<UWorld> World;
		TArray<FHuntMarkInfo> Marks;
		TArray<FHuntThreat> Threats;
		TArray<FHuntRestraintView> Restraints;
		TArray<FUiThreatArc> ArcIn;
		// Labels, looked up once.
		bool bLabels = false;
		FText Thrash, Burn, Bite, Hold, InjuryBruised, InjuryTorn;
		// The first-net tutorial.
		double SlowUntil = -1.0;
		float SavedDilation = 1.f;
		double PromptUntil = -1.0;
		FText TutorialText;
		uint32 TutorialKey = MAX_uint32;
	};

	FHuntModelState& State()
	{
		static FHuntModelState S;
		return S;
	}

	void LoadLabels(FHuntModelState& S)
	{
		if (S.bLabels) return;
		S.bLabels = true;
		S.Thrash = Label(TEXT("ui.hunt.struggle.thrash"), TEXT("Thrash"));
		S.Burn = Label(TEXT("ui.hunt.struggle.burn"), TEXT("Spark down to burn"));
		S.Bite = Label(TEXT("ui.hunt.struggle.bite"), TEXT("Bite"));
		S.Hold = Label(TEXT("ui.hunt.struggle.hold"), TEXT("Hold"));
		S.InjuryBruised = Label(TEXT("ui.hud.injury.bruised"), TEXT("Bruised"));
		S.InjuryTorn = Label(TEXT("ui.hud.injury.torn"), TEXT("Torn membrane"));
	}

	void AddChip(FUiStruggleView& V, const FText& Text, const TCHAR* Action, float Cooldown01, bool bReady)
	{
		FUiStruggleChip& C = V.Chips.AddDefaulted_GetRef();
		C.Label = Text;
		C.Action = FName(Action);
		C.Cooldown01 = Cooldown01;
		C.bReady = bReady;
	}

	/** Merges arcs closer than 12 deg (around the wrap too), then keeps the 8 most aware. */
	void MergeArcs(TArray<FUiThreatArc>& In, TArray<FUiThreatArc>& Out)
	{
		Out.Reset();
		if (In.Num() == 0) return;
		In.Sort([](const FUiThreatArc& A, const FUiThreatArc& B) { return A.AngleRad < B.AngleRad; });
		const float MergeRad = FMath::DegreesToRadians(ArcMergeDeg);
		auto Absorb = [](FUiThreatArc& Into, const FUiThreatArc& A)
		{
			// The merged arc sits between them, weighted by awareness (unwrapped next to Into).
			float Ang = A.AngleRad;
			while (Ang - Into.AngleRad > UE_PI) Ang -= 2.f * UE_PI;
			while (Ang - Into.AngleRad < -UE_PI) Ang += 2.f * UE_PI;
			const float WI = FMath::Max(Into.Aware01, 0.05f) * Into.Count, WA = FMath::Max(A.Aware01, 0.05f) * A.Count;
			Into.AngleRad = FMath::UnwindRadians((Into.AngleRad * WI + Ang * WA) / (WI + WA));
			Into.Aware01 = FMath::Max(Into.Aware01, A.Aware01);
			Into.bAlert = Into.bAlert || A.bAlert;
			Into.Count += A.Count;
		};
		for (const FUiThreatArc& A : In)
		{
			if (Out.Num() > 0 && FMath::Abs(FMath::FindDeltaAngleRadians(Out.Last().AngleRad, A.AngleRad)) < MergeRad) Absorb(Out.Last(), A);
			else Out.Add(A);
		}
		if (Out.Num() > 1 && FMath::Abs(FMath::FindDeltaAngleRadians(Out.Last().AngleRad, Out[0].AngleRad)) < MergeRad)
		{
			Absorb(Out[0], Out.Last());
			Out.Pop(EAllowShrinking::No);
		}
		if (Out.Num() > MaxArcs)
		{
			Out.Sort([](const FUiThreatArc& A, const FUiThreatArc& B) { return A.bAlert != B.bAlert ? A.bAlert : A.Aware01 > B.Aware01; });
			Out.SetNum(MaxArcs, EAllowShrinking::No);
		}
	}

	/** The first net ever at him in this saga: 30 % time for 1.2 s and the roll prompt (SYS_UI §6.3). */
	void FirstNet(UWorld* World, double RealTime, bool bIncoming, FHuntModelState& S, FUiHuntView& Out)
	{
		static const FName Flag(TEXT("hunt_first_net"));
		if (bIncoming && S.SlowUntil < 0.0 && S.PromptUntil < 0.0)
		{
			UDragonWorldStateSubsystem* WSS = UDragonWorldStateSubsystem::Get(World);
			UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
			// Unattended runs, shots, -UiFake and the hunt's own verifier never slow time: their frames and
			// timings must not depend on the player's history.
			const bool bQuiet = UDragonGameInstance::IsUnattendedRun() || FDragonUIFake::IsOn() || (UI && UI->IsShotMode())
				|| UDragonHuntVerify::IsRequested();
			if (WSS && !bQuiet && WSS->GetFlag(Flag) == 0)
			{
				WSS->SetFlag(Flag, 1);
				S.SavedDilation = UGameplayStatics::GetGlobalTimeDilation(World);
				UGameplayStatics::SetGlobalTimeDilation(World, FirstNetSlow);
				S.SlowUntil = RealTime + FirstNetSlowS;
				S.PromptUntil = RealTime + FirstNetPromptS;
				UE_LOG(LogDragon, Log, TEXT("[UI] hunt: the first net at him: %.0f %% time for %.1f s and the roll tutorial"), FirstNetSlow * 100.f, FirstNetSlowS);
			}
		}
		if (S.SlowUntil >= 0.0 && RealTime >= S.SlowUntil)
		{
			UGameplayStatics::SetGlobalTimeDilation(World, S.SavedDilation);
			S.SlowUntil = -1.0;
		}
		Out.bFirstIncoming = S.SlowUntil >= 0.0;

		if (S.PromptUntil < 0.0) return;
		if (RealTime >= S.PromptUntil)
		{
			S.PromptUntil = -1.0;
			return;
		}
		// The keys are the live bindings on the device in use (re-formatted only when they change).
		UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
		const EUiInputDevice Dev = UI ? UI->GetGlyphDevice() : EUiInputDevice::KeyboardMouse;
		const FDragonActions& Act = FDragonActions::Get();
		const uint32 Key = (uint32)Dev * 1000003u + Act.GetSerial();
		if (Key != S.TutorialKey)
		{
			S.TutorialKey = Key;
			const FKey L = Act.PrimaryKey(EDragonAction::KnifeLeft, Dev), R = Act.PrimaryKey(EDragonAction::KnifeRight, Dev);
			FString Keys = L.IsValid() ? FDragonActions::KeyLabel(L).ToString() : FString(TEXT("-"));
			if (R.IsValid()) Keys += TEXT(" / ") + FDragonActions::KeyLabel(R).ToString();
			FFormatNamedArguments Args;
			Args.Add(TEXT("knife"), FText::FromString(Keys));
			S.TutorialText = FDragonStrings::Format(TEXT("ui.hunt.tutorial.first_net"), Args);
		}
		if (UDragonPromptBus* Bus = UDragonPromptBus::Get(World))
		{
			// Story priority: above the pawn's movement lines, under the restraint's own Struggle prompt
			// (if the net lands, "Netted. Thrash..." is the more useful line).
			static const FName Source(TEXT("hunt.tutorial"));
			FDragonPrompt Pr;
			Pr.Source = Source;
			Pr.Text = S.TutorialText;
			Pr.Priority = EDragonPromptPriority::Story;
			Bus->Push(Pr);
		}
	}

	/** Restores time if a slow-down was cut short (the world went away, the hunt switched off). */
	void EndSlow(UWorld* World, FHuntModelState& S)
	{
		if (S.SlowUntil >= 0.0 && World) UGameplayStatics::SetGlobalTimeDilation(World, S.SavedDilation);
		S.SlowUntil = -1.0;
		S.PromptUntil = -1.0;
	}

	void ResetView(FUiHuntView& Out)
	{
		// Field by field, so the arrays keep their capacity (no allocation once warm).
		Out.bRoused = false;
		Out.AlarmLeftS = 0.f;
		Out.Exposure = 0.f;
		Out.bInLight = false;
		Out.HeardBearingsDeg.Reset();
		Out.bActive = Out.bNearPeople = Out.bHunted = Out.bBound = Out.bCaptive = Out.bShowExposure = false;
		Out.Stage = EUiHuntStage::None;
		Out.Marks.Reset();
		Out.Arcs.Reset();
		Out.Incoming.Reset();
		Out.Restraints.Reset();
		Out.Bind01 = 0.f;
		FUiStruggleView& Sv = Out.Struggle;
		Sv.Mode = FUiStruggleView::EMode::None;
		Sv.Ring01 = 0.f;
		Sv.Knots = 3;
		Sv.KnotsLeft = 3;
		Sv.ExpectNext = 0;
		Sv.BeatPhase01 = 0.f;
		Sv.bHeaveNow = false;
		Sv.Successes = 0;
		Sv.Needed = 3;
		Sv.Chips.Reset();
		Sv.bHoldAssist = false;
		Out.CaptiveObjective = FText::GetEmpty();
		Out.CaptiveStep01 = 0.f;
		Out.bFirstIncoming = false;
	}
}

void FDragonHudHuntModel::Build(UWorld* World, APlayerController* PC, const FVector2D& ViewSize, double RealTime, float RealDt, FUiHuntView& Out, FUiConditionView& InOutCondition)
{
	static FDragonTuned MarkMinPx(TEXT("Hunt.MarkMinPx"), 14.f);
	static FDragonTuned MarkMaxPx(TEXT("Hunt.MarkMaxPx"), 24.f);
	static FDragonTuned MarkLift(TEXT("Hunt.MarkLift"), 0.25f);
	static FDragonTuned MarkStemPx(TEXT("Hunt.MarkStemPx"), 6.f);
	static FDragonTuned MarkMergePx(TEXT("Hunt.MarkMergePx"), 34.f);   // 28 px at 900 p
	static FDragonTuned MarkMaxM(TEXT("Hunt.MarkMaxM"), 480.f);
	(void)RealDt;

	FHuntModelState& S = State();
	if (S.World.Get() != World)
	{
		// A new world: nothing carries over (and a slow-down left running is not ours to keep).
		S.SlowUntil = -1.0;
		S.PromptUntil = -1.0;
		S.World = World;
	}
	ResetView(Out);

	UDragonHuntSubsystem* Hunt = World ? UDragonHuntSubsystem::Get(World) : nullptr;
	if (!Hunt || UDragonHuntSubsystem::IsHuntDisabled() || Hunt->GetWorldDef().Camps.Num() == 0)
	{
		EndSlow(World, S);
		return;
	}
	LoadLabels(S);
	ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;

	Out.bActive = true;
	Out.bRoused = Hunt->IsRoused();
	Out.AlarmLeftS = Hunt->GetAlarmLeft();
	Out.Exposure = Hunt->GetExposure();
	Out.bInLight = Hunt->IsDragonInLight();
	Out.Stage = StageFor(Hunt->GetStage());
	Out.bNearPeople = Hunt->IsNearPeople();
	Out.bHunted = Out.bRoused;

	const UDragonCaptivity* Cap = Hunt->GetCaptivity();
	Out.bCaptive = Cap && Cap->IsCaptive();
	Out.bShowExposure = Out.bNearPeople || Out.bCaptive;

	const FProj Pr = MakeProj(PC, ViewSize);
	const bool bOnFoot = Pawn && Pawn->IsGrounded();

	// The dragon on screen: the swing's line ends here (the screen centre when he cannot be projected).
	FVector2D DragonSp = ViewSize * 0.5;
	if (Pawn)
	{
		FVector2D Sp;
		bool bBehind = false;
		if (Project(Pr, Pawn->GetPosM() + FVector(0.0, 0.0, 1.5), Sp, bBehind) && !bBehind) DragonSp = Sp;
	}

	// --- marks and arcs -------------------------------------------------------------------------------
	Hunt->GetAwarenessMarks(S.Marks, MarkMaxM.Get(), MaxMarks);
	S.Marks.Sort([](const FHuntMarkInfo& A, const FHuntMarkInfo& B) { return A.DistanceM < B.DistanceM; });
	S.ArcIn.Reset();
	const TArray<FHuntPerson>& People = Hunt->GetPeople();
	static const FName WindUpKey(TEXT("WindUpS"));
	const float WindUpS = FMath::Max(0.1f, Hunt->GetWorldDef().Tune(WindUpKey, 0.8f));
	const float MinPx = MarkMinPx.Get(), MaxPx = MarkMaxPx.Get();
	for (const FHuntMarkInfo& M : S.Marks)
	{
		const EUiHuntMark Shape = ShapeFor(M, bOnFoot);
		if (Shape == EUiHuntMark::Count) continue;
		FVector2D Sp = ViewSize * 0.5;
		bool bBehind = true;
		const bool bProj = Project(Pr, M.HeadM + FVector(0.0, 0.0, MarkLift.Get()), Sp, bBehind);
		const bool bOn = bProj && OnScreen(Sp, bBehind, ViewSize);

		FUiHuntMark& V = Out.Marks.AddDefaulted_GetRef();
		V.Id = (uint32)(M.Person + 1);
		V.Shape = Shape;
		V.bOnScreen = bOn;
		// 24 px at 50 m and closer, 14 px at 200 m and beyond, floating on a 6 px stem above his head
		// (playtest round 2: 40 px eyes stacked on the dragon's back while the men were 10 px specks).
		V.SizePx = FMath::Lerp(MaxPx, MinPx, FMath::Clamp((M.DistanceM - 50.f) / 150.f, 0.f, 1.f));
		V.StemFrom = Sp;
		V.ScreenPos = Sp - FVector2D(0.0, MarkStemPx.Get() + V.SizePx * 0.32f);
		V.Aware01 = FMath::Clamp(M.Aware, 0.f, 1.f);
		V.DistanceM = M.DistanceM;
		V.bOccluded = !M.bLos;
		if (Shape == EUiHuntMark::WindingUp && People.IsValidIndex(M.Person))
		{
			// A throw-net's spread-and-cast is the difficulty's (1.0 s, Gentle 1.4), not the hand net's 0.8 s.
			static const FName CastKey(TEXT("CastWindUpS"));
			const float Swing = People[M.Person].Role == EHuntRole::NetThrower ? WindUpS
				: FMath::Max(0.6f, Hunt->GetWorldDef().Tune(CastKey, (float)Hunt->GetTuning().CastWindUpS));
			V.WindUp01 = FMath::Clamp(People[M.Person].WindUp / Swing, 0.f, 1.f);
		}
		V.LineTo = DragonSp;

		// Off-screen or behind, and aware of him: an arc on the threat ring instead (SYS_UI §6.2).
		if (bProj && !bOn && !M.bDown && M.Aware >= 0.3f)
		{
			FUiThreatArc& A = S.ArcIn.AddDefaulted_GetRef();
			A.AngleRad = RingBearing(Sp, bBehind, ViewSize);
			A.Aware01 = FMath::Clamp(M.Aware, 0.f, 1.f);
			A.bAlert = Shape == EUiHuntMark::Alert || Shape == EUiHuntMark::WindingUp;
			A.Count = 1;
		}
	}
	MergeArcs(S.ArcIn, Out.Arcs);

	// Marks within 28 px of each other are one eye: the most urgent shape, with a count (a crowd round
	// him read as a stack of eyes on his back). Nearest first, so the kept eye is the nearer man's.
	{
		auto Urgency = [](const FUiHuntMark& K)
		{
			switch (K.Shape)
			{
			case EUiHuntMark::WindingUp: return 6.f;
			case EUiHuntMark::Alert: return 5.f;
			case EUiHuntMark::Suspicious: return 3.f + K.Aware01;
			case EUiHuntMark::Searching: return 2.5f;
			case EUiHuntMark::Down: return 1.f;
			default: return 0.f;
			}
		};
		const double R2 = (double)MarkMergePx.Get() * MarkMergePx.Get();
		for (int32 i = 0; i < Out.Marks.Num(); ++i)
		{
			FUiHuntMark& A = Out.Marks[i];
			if (!A.bOnScreen) continue;
			for (int32 j = Out.Marks.Num() - 1; j > i; --j)
			{
				const FUiHuntMark& B = Out.Marks[j];
				if (!B.bOnScreen || FVector2D::DistSquared(A.StemFrom, B.StemFrom) > R2) continue;
				if (Urgency(B) > Urgency(A))
				{
					// The urgent one's shape (and its swing line) on the nearer man's place.
					const FVector2D Pos = A.ScreenPos, Stem = A.StemFrom;
					const float Size = FMath::Max(A.SizePx, B.SizePx);
					const int32 N = A.Count;
					A = B;
					A.ScreenPos = Pos;
					A.StemFrom = Stem;
					A.SizePx = Size;
					A.Count = N;
				}
				A.Count += B.Count;
				Out.Marks.RemoveAt(j, EAllowShrinking::No);
			}
		}
	}

	// --- nets in the air at him ---------------------------------------------------------------------------
	Hunt->GetThreats(S.Threats);
	S.Threats.Sort([](const FHuntThreat& A, const FHuntThreat& B) { return A.Tti < B.Tti; });
	for (const FHuntThreat& T : S.Threats)
	{
		// Every net gets its chevron from the first moment of the wind-up (playtest round 1: a throw-net cast
		// from behind him had no warning until it was in the air); the swing's is hollow.
		if (T.Tti > MaxTti) continue;
		if (Out.Incoming.Num() >= MaxIncoming) break;
		FVector2D Sp;
		bool bBehind = true;
		if (!Project(Pr, T.PosM, Sp, bBehind)) continue;
		FUiIncoming& In = Out.Incoming.AddDefaulted_GetRef();
		In.Id = (uint32)T.Id;
		In.Kind = T.Gear == EHuntGear::ThrowNet ? EUiIncomingKind::ThrowNet : EUiIncomingKind::Net;
		In.AngleRad = RingBearing(Sp, bBehind, ViewSize);
		In.bOnScreen = OnScreen(Sp, bBehind, ViewSize);
		In.ScreenPos = Sp;
		In.Tti = T.Tti;
		In.bWindingUp = T.bWindingUp;
		// M6a gear-read (STORY_BIBLE §8 III.3): in a saga the time-to-impact ring waits until he has read the gear on
		// foot (the fleyg-net for a hand net, the sinkers for a throw-net); free flight knows it all.
		{
			const UDragonGameInstance* GI = UDragonGameInstance::Get(World);
			const UDragonWorldStateSubsystem* GW = UDragonWorldStateSubsystem::Get(World);
			if (GI && GW && GI->GetPlayMode() == EDragonPlayMode::Saga)
				In.bTtiRead = GW->GetFlag(T.Gear == EHuntGear::ThrowNet ? FName(TEXT("gear.sinker")) : FName(TEXT("gear.fleyg"))) != 0;
		}
		In.LeadTo = Sp;
		if (In.bOnScreen && !T.bWindingUp)
		{
			// Where it will be in 0.4 s on its ballistic arc.
			const FVector Ahead = T.PosM + T.VelM * LeadS - FVector(0.0, 0.0, 0.5 * FDragonHuntProjectiles::Gravity * LeadS * LeadS);
			FVector2D La;
			bool bLaBehind = false;
			if (Project(Pr, Ahead, La, bLaBehind) && !bLaBehind) In.LeadTo = La;
		}
	}

	// --- restraints, the struggle, captivity -----------------------------------------------------------
	const UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
	const bool bHoldAssist = FDragonUISettings::Get().Struggle == EDragonStruggle::HoldAssist;
	FUiStruggleView& Sv = Out.Struggle;
	Sv.bHoldAssist = bHoldAssist;
	if (Rc)
	{
		Out.Bind01 = FMath::Clamp(Rc->GetBind() / 100.f, 0.f, 1.f);
		S.Restraints.Reset();
		Rc->GetRestraintViews(S.Restraints);
		float Bite01 = 0.f;
		for (const FHuntRestraintView& R : S.Restraints)
		{
			Bite01 = FMath::Max(Bite01, R.BiteProgress01);
			FUiRestraintGlyph& G = Out.Restraints.AddDefaulted_GetRef();
			G.Where = (EUiAttach)FMath::Clamp((int32)R.Attach, 0, (int32)EUiAttach::Count - 1);
			G.Kind = (uint8)R.Kind;
			G.Integrity01 = FMath::Clamp(R.Integrity, 0.f, 1.f);
			G.Bite01 = FMath::Clamp(R.BiteProgress01, 0.f, 1.f);
		}

		const FRestraintStruggleView& RS = Rc->GetStruggleView();
		switch (RS.Mode)
		{
		case FRestraintStruggleView::EMode::Snared:
			Sv.Mode = FUiStruggleView::EMode::Snared;
			Sv.Ring01 = FMath::Clamp(RS.Ring01, 0.f, 1.f);
			Sv.Knots = RS.Knots;
			Sv.KnotsLeft = RS.KnotsLeft;
			Sv.ExpectNext = RS.ExpectNext;
			break;
		case FRestraintStruggleView::EMode::Pinned:
			Sv.Mode = FUiStruggleView::EMode::Pinned;
			Sv.Ring01 = FMath::Clamp(RS.Ring01, 0.f, 1.f);
			// SYS_UI §6.6: Thrash, Spark down to burn, Bite; each chip's arc is its own progress.
			AddChip(Sv, bHoldAssist ? S.Hold : S.Thrash, bHoldAssist ? TEXT("Interact") : TEXT("TurnLeft"), 0.f, true);
			AddChip(Sv, S.Burn, TEXT("Fire"), 0.f, RS.bCanBurn);
			// The bite's progress: the component's own, else the restraint being bitten (the glyphs carry it).
			AddChip(Sv, S.Bite, TEXT("Interact"), FMath::Clamp(RS.bBiting ? RS.Bite01 : Bite01, 0.f, 1.f), true);
			break;
		case FRestraintStruggleView::EMode::LastStruggle:
		{
			Sv.Mode = FUiStruggleView::EMode::LastStruggle;
			Sv.Ring01 = FMath::Clamp(RS.Ring01, 0.f, 1.f);
			Sv.BeatPhase01 = FMath::Clamp(RS.BeatPhase01, 0.f, 1.f);
			// Inside the +-0.15 s window round a heave: just before it, or just after (the next heave is
			// then two beats away).
			using FStruggle = DragonCore::Hunt::Bind::Struggle;
			const float Win = (float)FStruggle::WindowS, Two = 2.f * (float)FStruggle::BeatS;
			Sv.bHeaveNow = RS.NextHeaveS <= Win || RS.NextHeaveS >= Two - Win;
			Sv.Successes = RS.Successes;
			Sv.Needed = FStruggle::Pulses;
			break;
		}
		default: break;
		}
	}

	if (Out.bCaptive && Sv.Mode == FUiStruggleView::EMode::None)
	{
		Out.CaptiveObjective = Cap->GetObjectiveLine();
		Out.CaptiveStep01 = FMath::Clamp(Cap->GetStepProgress01(), 0.f, 1.f);
		const ECaptivityPhase Ph = Cap->GetPhase();
		const float Step = Out.CaptiveStep01;
		switch (Ph)
		{
		case ECaptivityPhase::Riding:
		case ECaptivityPhase::Ford:
		{
			// The haul chant drives the ring from the moment he wakes on the road: by the ford he knows the beat.
			constexpr int32 Throws = 4;
			Sv.Mode = FUiStruggleView::EMode::Rock;
			Sv.Ring01 = Ph == ECaptivityPhase::Ford ? Step : 0.f;
			Sv.BeatPhase01 = Cap->GetBeatPhase01();
			Sv.bHeaveNow = Cap->IsOnBeat();
			Sv.Needed = Throws;
			Sv.Successes = Ph == ECaptivityPhase::Ford ? FMath::Clamp(FMath::RoundToInt(Step * Throws), 0, Throws) : 0;
			if (Ph == ECaptivityPhase::Ford)
				AddChip(Sv, bHoldAssist ? S.Hold : S.Thrash, bHoldAssist ? TEXT("Interact") : TEXT("TurnLeft"), 0.f, true);
			break;
		}
		case ECaptivityPhase::Tipped:
		case ECaptivityPhase::Hood:
			Sv.Mode = FUiStruggleView::EMode::Rock;
			Sv.Ring01 = Step;
			Sv.Needed = 0;
			AddChip(Sv, bHoldAssist ? S.Hold : S.Thrash, bHoldAssist ? TEXT("Interact") : TEXT("TurnLeft"), 0.f, true);
			AddChip(Sv, S.Bite, TEXT("Interact"), Step, true);
			break;
		case ECaptivityPhase::Pin:
		case ECaptivityPhase::SlipOut:
			Sv.Mode = FUiStruggleView::EMode::Rock;
			Sv.Ring01 = Step;
			Sv.Needed = 0;
			// Chip 0 sits on the left of the ring: the bite is the one verb here.
			AddChip(Sv, S.Bite, TEXT("Interact"), Step, true);
			break;
		default: break;
		}
	}

	Out.bBound = Out.Bind01 > 0.f || Sv.Mode == FUiStruggleView::EMode::Snared || Sv.Mode == FUiStruggleView::EMode::Pinned
		|| Sv.Mode == FUiStruggleView::EMode::LastStruggle;

	// --- the condition cluster (C5: Weariness and Strain replace Health) ---------------------------------
	if (Rc)
	{
		// M4 (C5): one Weariness on the bar: the hunt's exertion or the needs' (missed sleep, chill), the worse.
		float Wear = Rc->GetWeariness();
		if (const UDragonNeedsComponent* Nd = Pawn ? Pawn->GetNeeds() : nullptr) Wear = FMath::Max(Wear, Nd->GetWeariness01() * 100.f);
		const float V = FMath::Clamp(1.f - Wear / 100.f, 0.f, 1.f);
		InOutCondition.Vigour01 = V;
		InOutCondition.VigourGhost01 = FMath::Max(InOutCondition.VigourGhost01, V);
		InOutCondition.Bind01 = Out.Bind01;
		const int32 Band = Rc->GetStrainBand();
		if (Band >= 1)
		{
			// What is left of this band to heal (Strain eases 0.05/s when calm; a band is 25).
			FUiInjury& Inj = InOutCondition.Injuries.AddDefaulted_GetRef();
			Inj.Kind = Band >= 2 ? EUiInjury::TornMembrane : EUiInjury::Bruised;
			Inj.Name = Band >= 2 ? S.InjuryTorn : S.InjuryBruised;
			Inj.Remaining01 = FMath::Clamp((Rc->GetStrain() - 25.f * Band) / 25.f, 0.f, 1.f);
		}
	}

	FirstNet(World, RealTime, Out.Incoming.Num() > 0, S, Out);
}
