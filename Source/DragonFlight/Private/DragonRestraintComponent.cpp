#include "DragonRestraintComponent.h"
#include "DragonFlight.h"
#include "DragonPawn.h"
#include "DragonFlightModel.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntEncounter.h"
#include "DragonHuntProjectiles.h"
#include "DragonCaptivity.h"
#include "DragonHuntSfx.h"
#include "DragonPrompts.h"
#include "DragonIds.h"
#include "UI/DragonInput.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUITypes.h"
#include "Core/DragonBindModel.h"
#include "Core/DragonHuntCore.h"
#include "HAL/PlatformTime.h"
#include <cmath>

// What holds him (IMPL_M2 §4; SYS_Hunters §6-7; ROADMAP C5, C6, C10, C11). The rules are the Core's
// (DragonBindModel.h, unit-tested in Tests/Core/test_bind.cpp); this file feeds them the pawn's frame,
// turns their answer into the flight model's FDragonRestraintInput, and talks to the hunt: nets that
// come off fall or burn, the encounter's mercy window, the capture clock and the last struggle.
//
// THE PARITY RULE: with nothing on him and Weariness below 100, FlightInput stays a default-constructed
// FDragonRestraintInput, so FDragonFlightModel::Update runs its pre-M2 instructions bit for bit.
//
// No per-frame allocation in the steady state: the prompt texts are formatted once per key and cached
// until the bindings or the glyph device change; the struggle's stagger list reuses one scratch array.

namespace
{
	namespace RcBind = DragonCore::Hunt::Bind;

	constexpr float RcCrossAxis = 0.55f;            // FDragonFlightModel::AXIS_THRESHOLD: the SNARE_SHAKE crossing
	constexpr float RcStrainingS = 0.5f;            // a wrench crossing counts as straining this long (Condition)
	constexpr float RcRefusedS = 1.5f;
	constexpr float RcBurnReachM = 4.f;             // the ground burn takes every net within this (on him and on the ground)
	constexpr int32 RcBurnShots = 2;
	constexpr float RcSpentWing = 0.6f;             // Weariness 100: both wings at least this (Lift 0.52: glide, no climb)
	constexpr float RcNearHuntersM = 60.f;
	constexpr float RcCaptureReachM = 25.f;
	constexpr float RcStaggerShoveM = 0.6f;         // a won heave: the men on the ropes reel back a step
	constexpr double RcThrowOffRelief = 25.0;       // DragonBindModel.cpp SgThrowOffRelief: the Model gets it too
	constexpr float RcS5Floor = -26.5f;             // IMPL_M2 §7 S5 (the Snare's own -26 is the established feel)
	constexpr float RcS5AfterHitS = 1.f;
	constexpr float RcS5AfterSinkS = 1.f;           // a voluntary descent (sink held) is his, not the restraint's
	constexpr double RcS5ReportEveryS = 5.0;

	const FName RcSource(TEXT("restraint"));

	/** The hunt, or none (no subsystem, -NoHunt / Hunt.Off). */
	UDragonHuntSubsystem* Rc_Hunt(const UObject* Ctx)
	{
		if (UDragonHuntSubsystem::IsHuntDisabled()) return nullptr;
		return UDragonHuntSubsystem::Get(Ctx);
	}

	int32 Rc_Side(float Turn)
	{
		return Turn > RcCrossAxis ? 1 : (Turn < -RcCrossAxis ? -1 : 0);
	}

	bool Rc_IsNet(ERestraintKind K)
	{
		return K == ERestraintKind::HandNet || K == ERestraintKind::ThrowNet;
	}

	DragonCore::Hunt::Bind::StruggleMode Rc_StruggleMode()
	{
		switch (FDragonUISettings::Get().Struggle)
		{
		case EDragonStruggle::HoldAssist: return RcBind::StruggleMode::HoldAssist;
		case EDragonStruggle::Auto: return RcBind::StruggleMode::Auto;
		default: return RcBind::StruggleMode::Alternate;
		}
	}

	const TCHAR* Rc_ModeName(RcBind::StruggleMode M)
	{
		switch (M)
		{
		case RcBind::StruggleMode::HoldAssist: return TEXT("hold");
		case RcBind::StruggleMode::Auto: return TEXT("auto");
		default: return TEXT("alternate");
		}
	}

	/** Beat index of the struggle's chant at time T (-1 inside the letterbox). */
	int32 Rc_BeatIndex(double T)
	{
		if (T < RcBind::Struggle::LetterboxS) return -1;
		return (int32)std::floor((T - RcBind::Struggle::LetterboxS) / RcBind::Struggle::BeatS);
	}

	/**
	 * hunt.csv prompt texts with their key glyph arguments ({left}, {right}, {interact}), formatted once
	 * and kept until the bindings or the glyph device change: prompts are pushed every frame, and
	 * FText::Format allocates.
	 */
	struct FRcTextCache
	{
		uint32 Serial = MAX_uint32;
		int32 Device = -1;
		TMap<FName, FText> Texts;
	};

	FRcTextCache& Rc_Cache()
	{
		static FRcTextCache C;
		return C;
	}

	FText Rc_KeyText(EDragonAction Action, EUiInputDevice Device)
	{
		const FKey Key = FDragonActions::Get().PrimaryKey(Action, Device);
		if (!Key.IsValid()) return FText::FromString(TEXT("?"));
		return FDragonActions::KeyLabel(Key);
	}

	const FText& Rc_Text(const UObject* Ctx, const TCHAR* Key)
	{
		FRcTextCache& C = Rc_Cache();
		const UDragonUISubsystem* UI = UDragonUISubsystem::Get(Ctx);
		const EUiInputDevice Device = UI ? UI->GetGlyphDevice() : EUiInputDevice::KeyboardMouse;
		const uint32 Serial = FDragonActions::Get().GetSerial();
		if (C.Serial != Serial || C.Device != (int32)Device)
		{
			C.Texts.Reset();
			C.Serial = Serial;
			C.Device = (int32)Device;
		}
		const FName K(Key);
		if (const FText* T = C.Texts.Find(K)) return *T;
		FFormatNamedArguments Args;
		Args.Add(TEXT("left"), Rc_KeyText(EDragonAction::TurnLeft, Device));
		Args.Add(TEXT("right"), Rc_KeyText(EDragonAction::TurnRight, Device));
		Args.Add(TEXT("interact"), Rc_KeyText(EDragonAction::Interact, Device));
		Args.Add(TEXT("fire"), Rc_KeyText(EDragonAction::Fire, Device));
		return C.Texts.Add(K, FDragonStrings::Format(K, Args));
	}

	/** People staggered by a won heave (game thread; reused, never shrunk). */
	TArray<int32>& Rc_Scratch()
	{
		static TArray<int32> S;
		return S;
	}
}

UDragonRestraintComponent::UDragonRestraintComponent()
{
	// The pawn drives it (TickRestraint, before it moves), so its order against the flight is fixed.
	PrimaryComponentTick.bCanEverTick = false;
	bAutoActivate = true;
}

ADragonPawn* UDragonRestraintComponent::GetPawn() const
{
	return Cast<ADragonPawn>(GetOwner());
}

// --- the frame -----------------------------------------------------------------------------------

void UDragonRestraintComponent::TickRestraint(float Dt, const FRestraintFrame& In)
{
	Dt = FMath::Clamp(Dt, 0.f, 0.1f);
	ADragonPawn* Pawn = GetPawn();
	UDragonHuntSubsystem* Hunt = Rc_Hunt(this);
	UDragonCaptivity* Cap = Hunt ? Hunt->GetCaptivity() : nullptr;
	UDragonHuntEncounter* Enc = Hunt ? Hunt->GetEncounter() : nullptr;
	const bool bCaptivity = Cap && Cap->IsActive();
	// Taken (Taking .. SlipOut). Free is the escape chase: nets land again and the capture clock runs, so
	// a getaway that is not quick enough can end in a new capture (DragonCaptivity.h).
	const bool bCaptiveNow = In.bCaptive || (Cap && Cap->IsCaptive());
	// GetNearestPersonToDragonM is the hunt's last frame (it ticks after the pawn): one frame, unseen.
	const bool bWithin60 = Hunt && Hunt->GetNearestPersonToDragonM() < RcNearHuntersM;

	RefusedT = FMath::Max(0.f, RefusedT - Dt);
	StrainingT = FMath::Max(0.f, StrainingT - Dt);

	// A fresh push to a side (from neutral or from the other side): a heave on the beat, a weight throw.
	const int32 Side = Rc_Side(In.Turn);
	const bool bFreshPush = Side != 0 && Side != Rc_Side(LastTurn);
	if (Side != 0) LastCross = Side;
	LastTurn = In.Turn;

	// While he is on foot out of the cage (the night route's slip-out), the captivity's step input
	// arrives here: the pawn only feeds the captivity while he rides in the cart (TickCaptive).
	if (Cap && Cap->GetPhase() == ECaptivityPhase::SlipOut && !In.bCaptive)
	{
		FCaptiveInput CI;
		CI.Turn = In.Turn;
		CI.bInteractHeld = In.bInteractHeld;
		CI.Dt = Dt;
		Cap->CaptiveInput(CI);
	}

	// --- the last struggle (before the Model, so a relief at its end is swept this same frame) ---
	bool bRelievedNow = false;
	if (Struggle.IsActive())
	{
		const double T0 = Struggle.Elapsed();
		const int32 Wins0 = Struggle.Successes();
		// Hold-assist holds Interact or a turn key through the heave (SYS_UI §6.6).
		const bool bHold = In.bInteractHeld || Side != 0;
		const RcBind::StruggleResult Res = Struggle.Tick(Dt, bFreshPush, bHold);

		// The haul chant: a drum on every beat, the accent on the heaves (every other beat).
		const int32 B0 = Rc_BeatIndex(T0), B1 = Rc_BeatIndex(Struggle.Elapsed());
		if (B1 >= 0 && B1 != B0) DragonHuntSfx::HaulDrum(this, (B1 & 1) == 1);

		if (Struggle.Successes() > Wins0 && Hunt)
		{
			// SYS_Hunters §7.2: each won heave, the men on the ropes stagger.
			TArray<int32>& Near = Rc_Scratch();
			Hunt->QueryPeopleNear(In.PosM, RcCaptureReachM, Near, true);
			for (const int32 i : Near) Hunt->StaggerPerson(i, In.PosM, RcStaggerShoveM);
			UE_LOG(LogDragon, Log, TEXT("[Hunt] struggle heave %d won (bind %.0f)"), Struggle.Successes(), Struggle.GetBind());
		}
		if (Res == RcBind::StruggleResult::ThrewOff || Res == RcBind::StruggleResult::Captured)
		{
			const bool bOff = Res == RcBind::StruggleResult::ThrewOff;
			// The nets give as he heaves: 15 per won pulse, 25 more when he throws them off.
			Model.Relieve(Struggle.BindRelief() + (bOff ? RcThrowOffRelief : 0.0));
			bRelievedNow = true;
			Capture.Reset();
			UE_LOG(LogDragon, Log, TEXT("[Hunt] last struggle ends: %s (won %d of %d, bind now %.0f)"),
				bOff ? TEXT("threw them off") : TEXT("captured"), Struggle.Successes(), RcBind::Struggle::Pulses, Model.GetBind());
			if (Hunt) Hunt->OnStruggleEnded(bOff);
		}
	}

	// --- the ground burn: fire held, aimed down, on the ground, a net on him (SYS_Hunters §6.3) ---
	const bool bHasNet = Model.Has(ERestraintKind::HandNet) || Model.Has(ERestraintKind::ThrowNet);
	const bool bBurnInput = In.bFireHeld && In.bAimingDown && In.bGrounded;
	bool bBurningNow = false;
	if (bBurnInput && bHasNet && !bHooded && !bCaptiveNow && !Struggle.IsActive())
	{
		if (BurnT <= 0.f)
		{
			// The burn costs two spark charges, paid once as it starts.
			bool bPaid = false;
			if (Pawn) bPaid = Pawn->ConsumeShots(RcBurnShots);
			else if (In.Shots >= RcBurnShots) { bPaid = true; bBurnPending = true; }   // a pawn-less owner takes them via ConsumeBurnShots
			if (bPaid)
			{
				BurnT = KINDA_SMALL_NUMBER;
				UE_LOG(LogDragon, Log, TEXT("[Hunt] burn the nets (bind %.0f)"), Model.GetBind());
			}
		}
		if (BurnT > 0.f)
		{
			BurnT += Dt;
			Model.BurnNets(Dt);
			bBurningNow = true;
			if (Hunt) Hunt->GetProjectiles().BurnNear(In.PosM, RcBurnReachM);
		}
	}
	else
	{
		// Let go (or nothing left to burn): the next burn is a new breath and costs again.
		BurnT = 0.f;
	}

	// --- the Model: wrench, roll, bite, decay, sweep ---
	// Captivity's straps (hood, hobble, jesses) come off only by the captivity's own steps; the last
	// struggle's heaves are not wrenches and its held key is not a bite.
	const bool bStrapped = bHooded || Model.Has(ERestraintKind::Hobble) || Model.Has(ERestraintKind::Jesses);
	RcBind::Frame F;
	F.Dt = Dt;
	F.bGrounded = In.bGrounded;
	F.bSwimming = In.bSwimming;
	F.Turn = (bCaptiveNow || Struggle.IsActive()) ? 0.0 : (double)In.Turn;
	F.bRollStarted = In.bRollStarted && !bCaptiveNow;
	F.bInteractHeld = In.bInteractHeld && !bStrapped && !bCaptiveNow && !Struggle.IsActive() && !bBurningNow;
	// Nobody holds the ropes once the lag has given up ("Away") or there is no encounter: then he works
	// free even with men about (playtest round 1: a stalled lag that sounded "Away" must let Bind decay).
	// Captivity keeps its straps on whoever is near.
	const bool bLagHolds = bCaptivity || (Enc && Enc->IsActive() && Enc->GetStage() != EHuntStage::Fallback);
	F.bHuntersWithin60 = bWithin60 && bLagHolds;
	RcBind::Events Ev;
	Model.Tick(F, Ev);
	if (Ev.WrenchCrossings > 0 && Model.GetBind() > 0.0) StrainingT = RcStrainingS;

	for (const int Id : Ev.Shed)
	{
		const TCHAR* By = bBurningNow ? TEXT("burn")
			: bRelievedNow ? TEXT("struggle")
			: (Ev.bBitingNow && Ev.BitingId == Id) ? TEXT("bite")
			: F.bRollStarted ? TEXT("roll")
			: Ev.WrenchCrossings > 0 ? TEXT("wrench")
			: TEXT("decay");
		if (Hunt)
		{
			Hunt->GetProjectiles().Release(Id, bBurningNow);
			if (Enc && Enc->IsActive()) Enc->NoteShed();
		}
		UE_LOG(LogDragon, Log, TEXT("[Hunt] shed id=%d by %s (bind %.0f)"), Id, By, Model.GetBind());
	}

	// --- C5 condition ---
	RcBind::Condition::Frame CF;
	CF.Dt = Dt;
	CF.Bind = Model.GetBind();
	CF.bBurst = In.bBurst;
	CF.bStraining = StrainingT > 0.f;
	CF.bGroundedStill = In.bStillOnGround;
	CF.bCalm = !(Hunt && Hunt->IsRoused());
	Cond.Tick(CF);

	BuildFlightInput();

	// --- the capture clock (C11): Bind 100 (60 spent), grounded, >= 3 standing within 25 m, 1.5 s ---
	bool bClockRan = false;
	if (Hunt && !bCaptiveNow && !bStrapped && !Struggle.IsActive() && In.bGrounded)
	{
		const double Bind = Model.GetBind();
		const double Need = Cond.Weariness >= 100.0 ? 60.0 : 100.0;
		if (Bind >= Need)
		{
			bClockRan = true;
			// Hunt.json "CaptureStanding" is a playtest dial over the Core's 3: the clock is told "3"
			// exactly when the dial's count stands round him.
			static const FName CaptureStandingKey(TEXT("CaptureStanding"));
			const int32 NeedStanding = FMath::Max(1, FMath::RoundToInt(Hunt->GetWorldDef().Tune(CaptureStandingKey, 3.f)));
			const int32 Standing = Hunt->CountStandingWithin(In.PosM, RcCaptureReachM);
			const int32 ForClock = Standing >= NeedStanding ? FMath::Max(Standing, 3) : FMath::Min(Standing, 2);
			if (Capture.Tick(Dt, Bind, Cond.Weariness, true, false, ForClock, Hunt->IsCaptureAllowed()))
			{
				UE_LOG(LogDragon, Log, TEXT("[Hunt] capture clock held 1.5 s (bind %.0f, wear %.0f, standing %d)"), Bind, Cond.Weariness, Standing);
				Hunt->OnCaptureConditionsMet();
				// The subsystem starts the struggle through BeginStruggle; guarded so it starts once.
				if (!Struggle.IsActive() && !(Cap && Cap->IsCaptive())) BeginStruggle();
			}
		}
	}
	if (!bClockRan) Capture.Reset();

	BuildStruggleView(In);
	StruggleView.bBiting = Ev.bBitingNow;
	StruggleView.Bite01 = 0.f;
	if (Ev.bBitingNow)
		if (const RcBind::Restraint* R = Model.Find(Ev.BitingId))
			StruggleView.Bite01 = FMath::Clamp(1.f - (float)R->Integrity, 0.f, 1.f);
	if (BurnT > 0.f)
	{
		// The pinned ring's burn chip shows the burn's own progress while it lasts.
		StruggleView.bCanBurn = true;
	}

	// Captivity speaks through its objective line; the one restraint prompt it keeps is the refusal
	// on foot in the slip-out ("Can't take off: wings strapped").
	if (!In.bCaptive && (!bCaptiveNow || RefusedT > 0.f)) PushPrompts(In);

	// --- S5 (IMPL_M2 §7): a bound dragon is never dragged down faster than the safe closing speed ---
	{
		static float SinceSinkS = 99.f;   // one player pawn: a file static is its own
		if (Pawn)
		{
			const FDragonFlightModel& Fl = Pawn->GetFlight();
			// Any sink he asks for is his own (a pad's half-pulled trigger is analog and never trips the
			// gate's 0.55 threshold, yet sinks him at up to 0.5 x VertRate).
			SinceSinkS = (Fl.VertGate.Dir < 0 || In.Vertical < -0.02f) ? 0.f : SinceSinkS + Dt;
			if (Hunt && FlightInput.IsActive() && !In.bGrounded && !In.bSwimming && !bCaptiveNow
				&& Model.YoungestAge() > RcS5AfterHitS && SinceSinkS > RcS5AfterSinkS
				&& Fl.Mode == EDragonFlightMode::Level && Fl.RollDir == 0 && Fl.ClimbVel < RcS5Floor)
			{
				static double LastReport = -1e9;
				const double Now = FPlatformTime::Seconds();
				if (Now - LastReport > RcS5ReportEveryS)
				{
					LastReport = Now;
					Hunt->SafetyFailed(TEXT("S5 bound sink"), FString::Printf(TEXT("climb %.1f m/s < %.1f (lift %.2f, bind %.0f, wear %.0f)"),
						Fl.ClimbVel, RcS5Floor, FlightInput.Lift(), Model.GetBind(), Cond.Weariness));
				}
			}
		}
	}
}

void UDragonRestraintComponent::BuildFlightInput()
{
	// Parity: nothing on him and not spent -> the default input (IsActive() false).
	if (Model.Count() == 0 && !bHooded && Cond.Weariness < 100.0)
	{
		FlightInput = FDragonRestraintInput();
		return;
	}
	const RcBind::FlightGates G = Model.Gates();
	FDragonRestraintInput R;
	R.WingL = (float)G.WingL;
	R.WingR = (float)G.WingR;
	R.LegBind = (float)G.LegBind;
	if (Cond.Weariness >= 100.0)
	{
		// SPENT (C5): he can glide down, not climb.
		R.WingL = FMath::Max(R.WingL, RcSpentWing);
		R.WingR = FMath::Max(R.WingR, RcSpentWing);
	}
	if (bHooded || IsHobbled())
	{
		// Captivity: the wing-hobble holds both wings to his flanks.
		R.WingL = 1.f;
		R.WingR = 1.f;
	}
	R.bNoBurst = G.bNoBurst;
	R.bNoRoll = G.bNoRoll;
	// The wing and lift gates follow the wings as they are now (spent and captive raise them).
	R.bNoKnife = R.WingL > 0.3f || R.WingR > 0.3f;
	R.bNoManoeuvre = R.Lift() < 0.7f;
	FlightInput = R;
}

void UDragonRestraintComponent::BuildStruggleView(const FRestraintFrame& In)
{
	using EMode = FRestraintStruggleView::EMode;
	FRestraintStruggleView V;
	V.ExpectNext = (int8)(LastCross != 0 ? -LastCross : -1);
	const bool bCaptive = In.bCaptive || bHooded || IsHobbled();
	const bool bNet = Model.Has(ERestraintKind::HandNet) || Model.Has(ERestraintKind::ThrowNet);

	if (Struggle.IsActive())
	{
		V.Mode = EMode::LastStruggle;
		const double Total = RcBind::Struggle::LetterboxS + RcBind::Struggle::BeatS
			+ (RcBind::Struggle::Pulses - 1) * 2.0 * RcBind::Struggle::BeatS + RcBind::Struggle::WindowS;
		V.Ring01 = (float)FMath::Clamp(Struggle.Elapsed() / Total, 0.0, 1.0);
		V.Knots = RcBind::Struggle::Pulses;
		V.KnotsLeft = FMath::Max(0, RcBind::Struggle::Pulses - Struggle.PulsesDone());
		V.BeatPhase01 = (float)Struggle.BeatPhase01();
		V.NextHeaveS = (float)Struggle.SecondsToNextHeave();
		V.Successes = Struggle.Successes();
	}
	else if (!bCaptive && bNet && (In.bGrounded || In.bSwimming))
	{
		V.Mode = EMode::Pinned;
		V.Ring01 = FMath::Clamp(GetBind() / 100.f, 0.f, 1.f);
		V.bCanBurn = In.bGrounded && In.Shots >= RcBurnShots && !bHooded;
		V.Successes = 0;
	}
	else if (!bCaptive && !In.bGrounded && !In.bSwimming && SnareLeft > 0.f && SnareStart > 0.f)
	{
		V.Mode = EMode::Snared;
		V.Ring01 = FMath::Clamp(SnareLeft / SnareStart, 0.f, 1.f);
		V.Knots = 3;
		// Each reversal takes SNARE_SHAKE off the snare: a knot per third of it (SYS_UI §6.6).
		V.KnotsLeft = FMath::Clamp(FMath::CeilToInt(V.Ring01 * 3.f), 0, 3);
	}
	StruggleView = V;
}

void UDragonRestraintComponent::PushPrompts(const FRestraintFrame& In)
{
	UDragonPromptBus* Bus = UDragonPromptBus::Get(this);
	if (!Bus) return;
	FDragonPrompt P;
	P.Source = RcSource;
	P.Priority = EDragonPromptPriority::Struggle;

	const bool bHandNet = Model.Has(ERestraintKind::HandNet);
	const bool bNet = bHandNet || Model.Has(ERestraintKind::ThrowNet);
	if (Struggle.IsActive())
	{
		if (Rc_StruggleMode() == RcBind::StruggleMode::HoldAssist)
		{
			P.Text = Rc_Text(this, TEXT("ui.hunt.prompt.struggle_hold"));
			P.Action = FDragonActions::EnumToId(EDragonAction::Interact);
		}
		else
		{
			P.Text = Rc_Text(this, TEXT("ui.hunt.prompt.struggle"));
		}
	}
	else if (RefusedT > 0.f)
	{
		// The blocked style says why and what fixes it (SYS_Hunters §6.2.6).
		P.bBlocked = true;
		if (IsHobbled())
		{
			P.Text = Rc_Text(this, TEXT("ui.hunt.prompt.cant_takeoff_hobble"));
		}
		else
		{
			P.Text = Rc_Text(this, TEXT("ui.hunt.prompt.cant_takeoff"));
			if (bNet) P.Reason = Rc_Text(this, TEXT("ui.hunt.prompt.netted_ground"));
		}
	}
	else if (BurnT > 0.f)
	{
		P.Text = Rc_Text(this, TEXT("ui.hunt.prompt.burning"));
		P.Hold = FMath::Clamp(BurnT / 1.5f, 0.f, 1.f);
		P.Action = FDragonActions::EnumToId(EDragonAction::Fire);
	}
	else if (StruggleView.bBiting)
	{
		P.Text = Rc_Text(this, TEXT("ui.hunt.prompt.biting"));
		P.Hold = StruggleView.Bite01;
		P.Action = FDragonActions::EnumToId(EDragonAction::Interact);
	}
	else if (bHandNet && !In.bGrounded && !In.bSwimming)
	{
		P.Text = Rc_Text(this, TEXT("ui.hunt.prompt.netted_air"));
	}
	else if (bNet && (In.bGrounded || In.bSwimming) && StruggleView.Mode != FRestraintStruggleView::EMode::Pinned)
	{
		// (Pinned shows the same verbs as chips round the ring: the prompt line would only repeat them.)
		P.Text = Rc_Text(this, TEXT("ui.hunt.prompt.netted_ground"));
		P.Action = FDragonActions::EnumToId(EDragonAction::Interact);
	}
	else
	{
		return;
	}
	Bus->Push(P);
}

// --- hits and shedding ---------------------------------------------------------------------------

int32 UDragonRestraintComponent::AddHit(const FHuntHit& Hit)
{
	ADragonPawn* Pawn = GetPawn();
	const UDragonHuntSubsystem* Hunt = Rc_Hunt(this);
	const UDragonCaptivity* Cap = Hunt ? Hunt->GetCaptivity() : nullptr;
	// Nothing more lands on him once he is taken or in the last struggle (the fair-play rules). Free (the
	// escape chase) is not taken: the escorts' nets land then.
	if (Struggle.IsActive() || bHooded || (Cap && Cap->IsCaptive()) || (Pawn && Pawn->IsCaptive())) return 0;
	if (!Rc_IsNet(Hit.Kind)) return 0;
	// C10: Bind is not live before capture is (Saga before Ch V): no net binds him; the lag only chases.
	if (Hunt && !Hunt->IsCaptureAllowed()) return 0;

	const int32 Id = Model.Add(Hit.Kind, Hit.Attach, Hit.BindMul > 0.f ? (double)Hit.BindMul : 1.0);
	const RcBind::KindDef& D = RcBind::Def(Hit.Kind);
	// The established first moment (Flight.Snare: x0.55 airspeed, rolls cleared, Level), then the
	// per-wing terms carry it; the pawn also shakes the camera and plays the thump.
	if (Pawn) Pawn->ApplyHuntHit(Hit, (float)D.SnareS);
	Cond.AddWeariness(D.WearinessOnHit);
	BuildFlightInput();
	return Id;
}

bool UDragonRestraintComponent::RemoveRestraint(int32 Id, bool bBurn)
{
	if (!Model.Remove(Id)) return false;
	if (UDragonHuntSubsystem* Hunt = Rc_Hunt(this))
	{
		Hunt->GetProjectiles().Release(Id, bBurn);
		if (UDragonHuntEncounter* Enc = Hunt->GetEncounter())
			if (Enc->IsActive()) Enc->NoteShed();
	}
	BuildFlightInput();
	return true;
}

bool UDragonRestraintComponent::SetRestraintBindMul(int32 Id, float BindMul)
{
	if (!Model.SetBindMul(Id, (double)BindMul)) return false;
	BuildFlightInput();
	return true;
}

void UDragonRestraintComponent::ClearAll()
{
	if (UDragonHuntSubsystem* Hunt = Rc_Hunt(this))
		for (const RcBind::Restraint& R : Model.GetAll())
			if (Rc_IsNet(R.Kind)) Hunt->GetProjectiles().Release(R.Id, false);
	Model.Clear();
	Capture.Reset();
	bHooded = false;
	BurnT = 0.f;
	bBurnPending = false;
	SnareLeft = SnareStart = 0.f;
	BuildFlightInput();
}

void UDragonRestraintComponent::ResetAll()
{
	ClearAll();
	Struggle = RcBind::Struggle();
	Cond = RcBind::Condition();
	StruggleView = FRestraintStruggleView();
	RefusedT = 0.f;
	StrainingT = 0.f;
	LastTurn = 0.f;
	LastCross = 0;
	BuildFlightInput();
}

void UDragonRestraintComponent::ApplyCaptiveRestraints()
{
	// C12: falconry restraints, no muzzle. The nets he was taken in fall away first.
	ClearAll();
	Model.Add(ERestraintKind::Hobble, ERestraintAttach::Body, 1.0);
	Model.Add(ERestraintKind::Jesses, ERestraintAttach::Legs, 1.0);
	bHooded = true;
	BuildFlightInput();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] captive: hood, wing-hobble, jesses (bind %.0f)"), Model.GetBind());
}

void UDragonRestraintComponent::SetHooded(bool bHood)
{
	if (bHooded == bHood) return;
	bHooded = bHood;
	BuildFlightInput();
}

bool UDragonRestraintComponent::IsHobbled() const
{
	return Model.Has(ERestraintKind::Hobble);
}

bool UDragonRestraintComponent::ConsumeBurnShots()
{
	if (!bBurnPending) return false;
	bBurnPending = false;
	return true;
}

// --- reads -----------------------------------------------------------------------------------------

float UDragonRestraintComponent::GetBind() const
{
	return (float)Model.GetBind();
}

float UDragonRestraintComponent::GetWingBind(int32 Side) const
{
	return Side == 0 ? FlightInput.WingL : FlightInput.WingR;
}

bool UDragonRestraintComponent::CanTakeOff(FText* OutWhy) const
{
	const ADragonPawn* Pawn = GetPawn();
	const bool bHobble = IsHobbled();
	const UDragonHuntSubsystem* Hunt = Rc_Hunt(this);
	const UDragonCaptivity* Cap = Hunt ? Hunt->GetCaptivity() : nullptr;
	// Taken (the 2.5 s fade and the card) holds him where he went down, before the cage does.
	if ((Pawn && Pawn->IsCaptive()) || bHooded || bHobble || Struggle.IsActive() || (Cap && Cap->IsBeingTaken()))
	{
		if (OutWhy) *OutWhy = Rc_Text(this, bHobble ? TEXT("ui.hunt.prompt.cant_takeoff_hobble") : TEXT("ui.hunt.prompt.cant_takeoff"));
		return false;
	}
	if (Model.Count() == 0) return true;
	if (Model.Gates().bNoTakeOff)
	{
		if (OutWhy) *OutWhy = Rc_Text(this, TEXT("ui.hunt.prompt.cant_takeoff"));
		return false;
	}
	return true;
}

float UDragonRestraintComponent::GetWalkScale() const
{
	return Model.Count() == 0 ? 1.f : (float)Model.Gates().WalkScale;
}

void UDragonRestraintComponent::GetRestraintViews(TArray<FHuntRestraintView>& Out) const
{
	Out.Reset();
	for (const RcBind::Restraint& R : Model.GetAll())
	{
		FHuntRestraintView V;
		V.Id = R.Id;
		V.Kind = R.Kind;
		V.Attach = R.Where;
		V.Integrity = (float)R.Integrity;
		const double BiteS = RcBind::Def(R.Kind).BiteS;
		V.BiteProgress01 = BiteS > 0.0 ? FMath::Clamp((float)(R.BiteProgress / BiteS), 0.f, 1.f) : 0.f;
		Out.Add(V);
	}
	if (bHooded)
	{
		// The hood is a flag, not a Model restraint (it binds nothing; only captivity steps take it off).
		FHuntRestraintView V;
		V.Id = 0;
		V.Kind = ERestraintKind::Hood;
		V.Attach = ERestraintAttach::Head;
		Out.Add(V);
	}
}

// --- condition (C5) -------------------------------------------------------------------------------

void UDragonRestraintComponent::AddImpactDamage(float Damage)
{
	// The old Health damage becomes Strain at 0.6 (C5): nothing wounds him past bearing.
	if (Damage > 0.f) Cond.AddStrain(0.6 * Damage);
}

void UDragonRestraintComponent::AddScrapeDamage(float Damage)
{
	if (Damage > 0.f) Cond.AddStrain(0.6 * Damage);
}

bool UDragonRestraintComponent::WantsCollapse() const
{
	if (Struggle.IsActive() || bHooded || IsHobbled()) return false;
	const UDragonHuntSubsystem* Hunt = Rc_Hunt(this);
	const bool bWithin60 = Hunt && Hunt->GetNearestPersonToDragonM() < RcNearHuntersM;
	return Cond.WantsCollapse(bWithin60);
}

void UDragonRestraintComponent::AfterCollapse()
{
	// C5: he wakes rested to 40 and a band easier; whatever holds him still holds him.
	Cond.Weariness = 40.0;
	Cond.Strain = FMath::Max(0.0, Cond.Strain - 25.0);
	Cond.SinceWearyGain = 99.0;
	Capture.Reset();
	BuildFlightInput();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] after collapse: wear %.0f strain %.0f"), Cond.Weariness, Cond.Strain);
}

// --- capture and the last struggle ------------------------------------------------------------------

void UDragonRestraintComponent::BeginStruggle()
{
	if (Struggle.IsActive()) return;
	const RcBind::StruggleMode Mode = Rc_StruggleMode();
	// The Core's verdict is "Bind < 85 at the end throws them off" on a 100 scale. A spent dragon is
	// taken at Bind 60 (C5), so his Bind is read against what took him: 60 of 60 is a full hold, and
	// he must win two heaves of three either way. (Starting the Core at 60 would make it a throw-off
	// with no heave won at all.)
	const double Need = Cond.Weariness >= 100.0 ? 60.0 : 100.0;
	const double Held = FMath::Min(100.0, Model.GetBind() * 100.0 / Need);
	static uint32 Count = 0;
	// Auto (accessibility) wins each heave at the difficulty's chance (Tuning::StruggleAutoChance).
	const UDragonHuntSubsystem* HuntS = UDragonHuntSubsystem::Get(this);
	const double AutoChance = HuntS ? HuntS->GetTuning().StruggleAutoChance : 0.6;
	Struggle.Start(Held, Mode, 7u + Count++, AutoChance);
	Capture.Reset();
	BurnT = 0.f;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] last struggle begins: bind %.0f (held %.0f), mode %s"), Model.GetBind(), Held, Rc_ModeName(Mode));
}

// --- save ----------------------------------------------------------------------------------------------

bool UDragonRestraintComponent::BlocksSave() const
{
	return Model.Count() > 0 || GetBind() > 0.f || Struggle.IsActive() || bHooded;
}

// --- tests / shots --------------------------------------------------------------------------------------

int32 UDragonRestraintComponent::DebugAdd(ERestraintKind Kind, ERestraintAttach Attach)
{
	const ADragonPawn* Pawn = GetPawn();
	const UDragonHuntSubsystem* Hunt = Rc_Hunt(this);
	const UDragonCaptivity* Cap = Hunt ? Hunt->GetCaptivity() : nullptr;
	if (Struggle.IsActive() || (Pawn && Pawn->IsCaptive()) || (Cap && Cap->IsCaptive())) return 0;
	if (Kind == ERestraintKind::Hood)
	{
		// The hood is a flag (no Model id): -1 says "on" without naming a restraint.
		SetHooded(true);
		return -1;
	}
	const int32 Id = Model.Add(Kind, Attach, 1.0);
	BuildFlightInput();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] debug restraint %d kind=%d attach=%d (bind %.0f)"), Id, (int32)Kind, (int32)Attach, Model.GetBind());
	return Id;
}
