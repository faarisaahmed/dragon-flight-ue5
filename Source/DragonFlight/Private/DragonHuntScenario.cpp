#include "DragonHuntSubsystem.h"
#include "DragonHuntM6b.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonFlightModel.h"
#include "DragonGameInstance.h"
#include "DragonHuntTrap.h"
#include "DragonPawn.h"
#include "DragonPlacesSubsystem.h"
#include "DragonRestraintComponent.h"
#include "DragonSky.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonFalconCore.h"
#include "Core/DragonPlacesCore.h"
#include "Core/DragonScentCore.h"
#include "Core/DragonShipCore.h"
#include "Core/DragonStickWallCore.h"
#include "Core/DragonTrapCore.h"
#include "Engine/World.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// Pass 2 (Docs/Design/FIX_Pass2.md §1): scripted scenarios that fly him into M6b's gear in the running game, so the parts
// the saga's autoplay completes through flags (lure:spring, douse:next, bind.shed) fire for real and are logged:
//
//   harpoon        a harpoon færing strikes (the spade head in his webbing) -> the drogue's line pulls taut -> it drags
//                  (the wing's hold follows the drag; weariness) -> he climbs hard with the float lifted: the line snaps
//   harpoon_roll   the same strike -> he rolls the hand-net off his wing: the head and its line come away with it
//   dropnet        drop-nets over the boil-sites -> a fishing plunge inside one -> it falls on him (a body net at sea) ->
//                  he bites it through in the water -> out of the net
//   curtain        Curtains arrives over the flyway he uses -> a net-curtain at sea -> flown through: both wings -> a roll
//   bracketing     the lure's fleyg-frames with Bracketing -> he passes offshore -> a crank, a throw and the PARTNER frame's
//                  net at the side he would roll to -> he rolls (or sheds)
//   wordboat       a Kin isle and a Fearful one send their færings -> a false sighting and a true one on the wall
//   hounds         Gauti and three elkhounds on his line at Lundr -> they bay him (held 9-16 m off; Gauti beyond 28 m) ->
//                  Gauti reads his tracks -> he wades into water: the line is lost -> whistled in
//   falcon_patrol  Reach 2: a patrol gyrfalcon from the camp -> she marks him -> he drops into the wood -> she loses him
//                  and goes home
//
// Each is a small state machine driven from the hunt's own tick (UDragonHuntSubsystem::TickScenario). He is flown through
// the pawn's scripted input (ADragonPawn::SetScript, as the photo director and -HuntAutoplay do), posed only to set a
// scene up (and for the plunge and the boat's approach, which want an exact line). Everything checked is the game's own
// state; every step is logged "[Scenario] <name> ...". Nothing here changes a rule: they are drivers and assertions.
// Run: automation DragonFlight.Hunt.Scenario.* (Private/Tests/DragonHuntScenarioTest.cpp) or
//      Tools/mini.sh game scen -HuntScenario=all -HuntScenarioQuit -NoSound

struct FHuntScenario
{
	FString Name;
	int32 Phase = 0;
	double T = 0.0;            // scenario seconds (the hunt's clamped tick)
	double PhaseT = 0.0;
	int32 Status = 0;          // 0 running, 1 passed, -1 failed
	FString Verdict;
	ADragonPawn::FDragonScript Script;
	float RollT = -1.f, RollCool = 0.f;
	int32 RollDir = 1, Rolls = 0;
	FVector A = FVector::ZeroVector, B = FVector::ZeroVector, C = FVector::ZeroVector;
	double X0 = 0.0, X1 = 0.0, X2 = 0.0, X3 = 0.0, X4 = 0.0;
	int32 N0 = 0, N1 = 0, N2 = 0, N3 = 0;
	double MinHoundM = 1e9, MinGautiM = 1e9;
	FName Place0, Place1;
	float Regard0 = 0.f, Regard1 = 0.f;
	int32 PrevReach = -1;
	bool bFlag = false, bFlag2 = false;
	// where he was when it started: he is put back there and the world given a few seconds to stream round him again
	// before the verdict is out (the next test then starts from a settled world)
	FVector HomeM = FVector::ZeroVector;
	float HomeYaw = 0.f;
	bool bHome = false;
	float SettleT = -1.f;
	int32 PendingStatus = 0;
};

namespace
{
	namespace Sh = DragonCore::Hunt::Ship;
	namespace Tr = DragonCore::Hunt::Trap;
	namespace HW = DragonCore::Hunt::Wall;
	namespace Fa = DragonCore::Hunt::Falcon;

	const TArray<FString>& Scn_All()
	{
		static const TArray<FString> Names = { TEXT("harpoon"), TEXT("harpoon_roll"), TEXT("dropnet"), TEXT("curtain"), TEXT("bracketing"),
			TEXT("wordboat"), TEXT("hounds"), TEXT("falcon_patrol") };
		return Names;
	}

	double Scn_Limit(const FString& N)
	{
		if (N == TEXT("hounds")) return 260.0;
		if (N == TEXT("falcon_patrol")) return 240.0;
		if (N == TEXT("wordboat")) return 120.0;
		return 120.0;
	}
}

const TArray<FString>& UDragonHuntSubsystem::GetScenarioNames() { return Scn_All(); }

bool UDragonHuntSubsystem::IsScenarioReady() const
{
	return bLoaded && bSpawned && M6b.IsValid() && M6().bSitesSpawned && PawnRef.IsValid() && !bM6bUnattended;
}

bool UDragonHuntSubsystem::IsScenarioRunning() const { return Scn.IsValid() && Scn->Status == 0; }

int32 UDragonHuntSubsystem::GetScenarioStatus(FString* OutVerdict) const
{
	if (!Scn.IsValid()) return 0;
	if (OutVerdict) *OutVerdict = Scn->Verdict;
	return Scn->Status;
}

bool UDragonHuntSubsystem::StartScenario(const FString& Name)
{
	if (!Scn_All().Contains(Name)) { UE_LOG(LogDragon, Warning, TEXT("[Scenario] unknown '%s'"), *Name); return false; }
	if (!IsScenarioReady()) { UE_LOG(LogDragon, Warning, TEXT("[Scenario] %s: the hunt's M6b sites are not up (unattended run, or still loading)"), *Name); return false; }
	Scn = MakeShared<FHuntScenario>();
	Scn->Name = Name;
	if (const ADragonPawn* P = PawnRef.Get()) { Scn->HomeM = P->GetPosM(); Scn->HomeYaw = P->GetActorRotation().Yaw; Scn->bHome = true; }
	UE_LOG(LogDragon, Display, TEXT("[Scenario] %s start"), *Name);
	return true;
}

void UDragonHuntSubsystem::TickScenario(float Dt)
{
	// -HuntScenario=all | a+b+c : run them one after another, then (with -HuntScenarioQuit) quit with a summary
	if (!bScnQueueRead)
	{
		bScnQueueRead = true;
		FString Q;
		if (FParse::Value(FCommandLine::Get(), TEXT("HuntScenario="), Q))
		{
			if (Q == TEXT("all")) ScnQueue = Scn_All();
			else Q.ParseIntoArray(ScnQueue, TEXT("+"));
			ScnQueueStartS = PlayS + 6.0;
			bScnFromCmd = ScnQueue.Num() > 0;
		}
	}
	if ((!Scn.IsValid() || Scn->Status != 0) && ScnQueue.Num() && PlayS >= ScnQueueStartS && IsScenarioReady())
	{
		const FString Next = ScnQueue[0];
		ScnQueue.RemoveAt(0);
		if (!StartScenario(Next)) { ++ScnFailed; ScnSummary += FString::Printf(TEXT(" %s=FAIL(start)"), *Next); }
		ScnQueueStartS = PlayS + 3.0;   // a breath between scenarios (the world settles after the reset)
	}
	// the command line's queue is done: a summary (and quit)
	if (bScnFromCmd && ScnQueue.Num() == 0 && !bScnSummaryDone && (!Scn.IsValid() || Scn->Status != 0) && (ScnPassed + ScnFailed) > 0)
	{
		bScnSummaryDone = true;
		UE_LOG(LogDragon, Display, TEXT("[Scenario] summary pass=%d fail=%d:%s"), ScnPassed, ScnFailed, *ScnSummary);
		if (FParse::Param(FCommandLine::Get(), TEXT("HuntScenarioQuit"))) FPlatformMisc::RequestExit(false, TEXT("HuntScenario done"));
	}
	if (!Scn.IsValid() || Scn->Status != 0)
		return;
	FHuntScenario& Z = *Scn;
	if (Z.SettleT >= 0.f)
	{
		Z.SettleT -= Dt;
		if (Z.SettleT < 0.f) Z.Status = Z.PendingStatus;
		return;
	}

	ADragonPawn* Pawn = PawnRef.Get();
	UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	ADragonSky* Sky = ADragonSky::Get(this);
	FHuntM6b& S = M6();
	const FString& N = Z.Name;
	Z.T += Dt;
	Z.PhaseT += Dt;

	auto Log = [&Z](const FString& Msg) { UE_LOG(LogDragon, Display, TEXT("[Scenario] %s t=%.1f: %s"), *Z.Name, Z.T, *Msg); };
	auto Go = [&Z](int32 P) { Z.Phase = P; Z.PhaseT = 0.0; };
	auto End = [&](bool bPass, const FString& Why)
	{
		Z.PendingStatus = bPass ? 1 : -1;
		Z.SettleT = 4.f;
		Z.Verdict = Why;
		if (Pawn) { Z.Script = ADragonPawn::FDragonScript(); Pawn->SetScript(Z.Script); }
		UE_LOG(LogDragon, Display, TEXT("[Scenario] %s %s t=%.1f: %s"), *Z.Name, bPass ? TEXT("PASS") : TEXT("FAIL"), Z.T, *Why);
		if (bPass) ++ScnPassed; else ++ScnFailed;
		ScnSummary += FString::Printf(TEXT(" %s=%s"), *Z.Name, bPass ? TEXT("PASS") : TEXT("FAIL"));
		// leave the world as a player would find it: nothing on him, no boats, the gear lifted
		if (Sky) Sky->bAutoWeather = true;
		ResetLive(false, false);
		if (Z.PrevReach >= 0) SetStoryReach(Z.PrevReach);
		if (WS && !Z.Place0.IsNone()) WS->AddRegard(Z.Place0, Z.Regard0 - WS->GetRegard(Z.Place0));
		if (WS && !Z.Place1.IsNone()) WS->AddRegard(Z.Place1, Z.Regard1 - WS->GetRegard(Z.Place1));
		if (N == TEXT("curtain")) ClearDoctrineHardware();
		if (N == TEXT("hounds")) { KennelPack(FVector::ZeroVector, true); StoryCommand(TEXT("wake")); }
		if (Pawn && Z.bHome) { Pawn->PhotoPose(Z.HomeM, Z.HomeYaw); Pawn->PhotoSpeed(0.f); }
	};
	if (!Pawn || !Rc || !WS || !Sky) { End(false, TEXT("no dragon, restraint, world state or sky")); return; }
	if (Z.T > Scn_Limit(N)) { End(false, FString::Printf(TEXT("timed out in phase %d"), Z.Phase)); return; }

	const FVector D = Pawn->GetPosM();
	const FVector DV = Pawn->GetVelocityM();

	// --- flying him: the hunt autopilot's steering (turn and climb under the 0.55 axis thresholds), a roll as a player's double tap
	auto Steer = [&](const FVector& To, float WantAgl, float WantSpeed, float ClimbGain = 0.06f, float ClimbMax = 0.5f)
	{
		ADragonPawn::FDragonScript& Sc = Z.Script;
		Sc.bOn = true;
		const FDragonFlightModel& F = Pawn->GetFlight();
		const float Want = FMath::Atan2((float)(To.X - D.X), (float)(To.Y - D.Y));
		Sc.Turn = FMath::Clamp(FDragonFlightModel::AngleDelta(F.Heading, Want) * 1.2f, -0.5f, 0.5f);
		Sc.Vertical = FMath::Clamp((WantAgl - Pawn->GetAGL()) * ClimbGain, -ClimbMax, ClimbMax);
		const float Cruise = FMath::Max(F.CurrentForwardSpeed, 1.f);
		Sc.bSprint = WantSpeed > Cruise + 1.f;
		Sc.Move = Sc.bSprint ? FMath::Clamp(WantSpeed / FMath::Max(Cruise, FDragonFlightModel::PEDAL_MAX), 0.f, 1.f) : FMath::Clamp(WantSpeed / Cruise, 0.f, 1.f);
		if (Z.RollT < 0.f) Sc.Knife = 0;
	};
	auto Roll = [&Z](int32 Dir) { if (Z.RollT < 0.f && Z.RollCool <= 0.f) { Z.RollT = 0.f; Z.RollDir = Dir; ++Z.Rolls; } };
	auto Apply = [&]()
	{
		Z.RollCool = FMath::Max(0.f, Z.RollCool - Dt);
		if (Z.RollT >= 0.f)
		{
			const float RT = Z.RollT;
			Z.Script.Knife = (RT < 0.08f || (RT >= 0.16f && RT < 0.24f)) ? Z.RollDir : 0;
			Z.RollT += Dt;
			if (Z.RollT >= 0.26f) { Z.RollT = -1.f; Z.RollCool = 0.9f; Z.Script.Knife = 0; }
		}
		Z.Script.bOn = true;
		Pawn->EditScript() = Z.Script;
	};
	auto Depth = [this](double X, double Y) { return -Terrain.HeightAt(X, Y); };
	// open water at least MinD deep on a disc of radius R round the point (searched outward from Seed)
	auto FindSea = [&](const FVector& Seed, double MinD, double R, FVector& Out) -> bool
	{
		for (double Rr = 0.0; Rr <= 8000.0; Rr += 250.0)
			for (int32 k = 0; k < FMath::Max(1, (int32)(Rr / 120.0)); ++k)
			{
				const double An = 2.0 * UE_DOUBLE_PI * k / FMath::Max(1, (int32)(Rr / 120.0));
				const FVector P(Seed.X + FMath::Cos(An) * Rr, Seed.Y + FMath::Sin(An) * Rr, 0.0);
				bool bOk = Depth(P.X, P.Y) >= MinD;
				for (int32 j = 0; j < 16 && bOk; ++j)
				{
					const double Aj = 2.0 * UE_DOUBLE_PI * j / 16.0;
					bOk = Depth(P.X + FMath::Cos(Aj) * R, P.Y + FMath::Sin(Aj) * R) >= MinD && Depth(P.X + FMath::Cos(Aj) * R * 0.5, P.Y + FMath::Sin(Aj) * R * 0.5) >= MinD;
				}
				if (bOk) { Out = P; return true; }
			}
		return false;
	};
	auto Setup = [&](float Hours)
	{
		ResetLive(false, false);
		Rc->ResetAll();
		Sky->bAutoWeather = false;
		Sky->SetWeather(EDragonWeather::Clear, true);
		Sky->Hours = Hours;
		S.PrevBind = 0.f;
	};
	auto Bind = [&]() { return Rc->GetBind(); };
	const FVector SeaSeed = !S.BayM.IsZero() ? S.BayM : FVector(0.0, -1600.0, 0.0);

	// =========================================================================================================
	if (N == TEXT("harpoon") || N == TEXT("harpoon_roll"))
	{
		const bool bRollEnd = N == TEXT("harpoon_roll");
		if (Z.Phase == 0)
		{
			Setup(13.f);
			FVector P;
			if (!FindSea(SeaSeed, 8.0, 600.0, P)) { End(false, TEXT("no open water 8 m deep near Hagey")); return; }
			Z.A = P;
			const int32 Before = S.Ships.Num();
			LaunchChase(P, 0, 1, FName(TEXT("scenario")));
			if (S.Ships.Num() <= Before) { End(false, TEXT("no harpoon faering launched")); return; }
			Z.N0 = S.HarpoonStrikes;
			Pawn->PhotoPose(FVector(P.X + 32.0, P.Y, 14.0), 0.f);
			Pawn->PhotoSpeed(14.f);
			Z.Script = ADragonPawn::FDragonScript();
			Z.Script.bOn = true;
			Pawn->SetScript(Z.Script);
			Log(FString::Printf(TEXT("a harpoon faering launched at (%.0f, %.0f) on water %.0f m deep; he is 32 m off at 14 m"), P.X, P.Y, Depth(P.X, P.Y)));
			Go(1);
			return;
		}
		// the færing's bow: where the harpooner stands
		const FHuntShipRec* Boat = nullptr;
		for (const FHuntShipRec& Rr : S.Ships) if (Rr.Role == FName(TEXT("chase")) && Rr.Boat.K == Sh::Kind::HarpoonFaering && !Rr.bDone) Boat = &Rr;
		if (Z.Phase == 1)
		{
			// held 30 m off the færing, low over the water, until the harpooner throws (his first throw is ready)
			if (Boat)
			{
				const FVector Bp = DragonBridge::ToFVector(Boat->Boat.Pos);
				FVector Off = (D - Bp).GetSafeNormal2D();
				if (Off.IsNearlyZero()) Off = FVector(1.0, 0.0, 0.0);
				Pawn->PhotoPose(FVector(Bp.X + Off.X * 30.0, Bp.Y + Off.Y * 30.0, 14.0), FMath::RadiansToDegrees(FMath::Atan2((float)Off.Y, (float)Off.X)));
				Pawn->PhotoSpeed(14.f);
			}
			if (S.HarpoonStrikes > Z.N0 && S.Tether.bOn && S.TetherRestraint > 0)
			{
				Z.X0 = Rc->GetWeariness();
				Z.X1 = FMath::Max(Rc->GetWingBind(0), Rc->GetWingBind(1));
				Z.X2 = 0.0; Z.X3 = 0.0; Z.X4 = 0.0; Z.N1 = 0;
				Z.B = D + (D - (Boat ? DragonBridge::ToFVector(Boat->Boat.Pos) : D - FVector(1, 0, 0))).GetSafeNormal2D() * 3000.0;
				Log(FString::Printf(TEXT("STRIKE: harpoon.struck=%d, the spade head in his wing (wing bind %.2f, bind %.1f, weariness %.1f); tether on, drogue at the faering"),
					WS->GetFlag(FName(TEXT("harpoon.struck"))), Z.X1, Bind(), Z.X0));
				Go(2);
			}
			else if (Z.PhaseT > 12.0) { End(false, TEXT("the harpooner never threw (faering within 45 m, he under 25 m)")); return; }
			Apply();
			return;
		}
		if (Z.Phase == 2)
		{
			if (bRollEnd)
			{
				// straight away: he rolls; the hand-net (bind < 35) comes off his wing, and the head with it
				Steer(Z.B, 18.f, 26.f);
				if (Z.PhaseT > 3.0) Roll(1);   // past the hit's 2.5 s snare (rolls are cleared during it)
				if (!S.Tether.bOn && S.TetherRestraint == 0)
				{
					const bool bShed = S.LastTetherEnd == TEXT("shed");
					if (!bShed) { End(false, FString::Printf(TEXT("the line ended '%s', not with the net he rolled off"), *S.LastTetherEnd)); return; }
					Log(FString::Printf(TEXT("ROLL: %d roll(s); the hand-net is off (bind %.1f) and the line with it (harpoon line: %s; harpoon.free=%d)"), Z.Rolls, Bind(), *S.LastTetherEnd,
						WS->GetFlag(FName(TEXT("harpoon.free")))));
					Go(3);
				}
				else if (Z.PhaseT > 20.0) { End(false, FString::Printf(TEXT("rolled %d times, the tether still on (bind %.1f)"), Z.Rolls, Bind())); return; }
				Apply();
				return;
			}
			// away from the boat at speed, low: the line comes taut and the drogue drags
			Steer(Z.B, 16.f, 30.f);
			if (S.Tether.bTaut)
			{
				Z.X2 += Dt;                                            // taut seconds
				Z.X3 = FMath::Max(Z.X3, S.Tether.DragFrac);            // the hardest pull
				Z.X4 += DV.Size() * Dt;                                // speed while taut (mean below)
				++Z.N1;
			}
			if (!S.Tether.bOn) { End(false, FString::Printf(TEXT("the line ended (%s) before it ever dragged"), *S.LastTetherEnd)); return; }
			if (Z.X2 >= 5.0)
			{
				const double WingNow = FMath::Max(Rc->GetWingBind(0), Rc->GetWingBind(1));
				const double Wear = Rc->GetWeariness() - Z.X0;
				Log(FString::Printf(TEXT("DRAG: taut %.1f s, drag up to %.2f, the wing's hold %.2f -> %.2f, weariness +%.2f, %.1f m/s while taut, drogue %.0f m behind"),
					Z.X2, Z.X3, Z.X1, WingNow, Wear, Z.X4 / FMath::Max(1e-3, Z.X2), FVector::Dist2D(DragonBridge::ToFVector(S.Tether.Drogue), D)));
				if (!(Z.X3 > 0.1)) { End(false, TEXT("the drogue never pulled")); return; }
				if (!(WingNow > Z.X1 + 0.02)) { End(false, FString::Printf(TEXT("the drag did not hold the wing harder (%.2f -> %.2f)"), Z.X1, WingNow)); return; }
				if (!(Wear > 0.0)) { End(false, TEXT("the drag did not tire him")); return; }
				Z.X0 = Rc->GetStrain();
				Go(3);
			}
			else if (Z.PhaseT > 25.0) { End(false, FString::Printf(TEXT("the line was taut only %.1f s in 25 s"), Z.X2)); return; }
			Apply();
			return;
		}
		if (Z.Phase == 3)
		{
			if (bRollEnd)
			{
				// a few seconds on: nothing drags, the cord is not drawn, nothing new on him
				Steer(Z.B, 18.f, 26.f);
				if (S.Tether.bOn) { End(false, TEXT("a tether came back")); return; }
				if (Z.PhaseT > 4.0)
				{
					End(Bind() <= 0.f, FString::Printf(TEXT("strike -> roll -> the net and the head shed (line: %s), bind %.1f, strain %.1f (nothing cut)"), *S.LastTetherEnd, Bind(), Rc->GetStrain()));
					return;
				}
				Apply();
				return;
			}
			// climb hard: once the float hangs clear of the water the line parts
			Z.Script.bOn = true;
			Z.Script.Turn = 0.f;
			Z.Script.Vertical = 1.f;
			Z.Script.Move = 1.f;
			Z.Script.bSprint = false;
			Z.X1 = FMath::Max(Z.X1, (double)DV.Z);
			if (!S.Tether.bOn)
			{
				const bool bSnap = S.LastTetherEnd == TEXT("snapped");
				End(bSnap && Bind() <= 0.f, FString::Printf(TEXT("strike -> taut drag -> climb (%.0f m up, climbing up to %.1f m/s): the line %s; bind %.1f, strain %.1f -> %.1f (nothing cut)"),
					D.Z, Z.X1, *S.LastTetherEnd, Bind(), Z.X0, Rc->GetStrain()));
				return;
			}
			if (Z.PhaseT > 30.0) { End(false, FString::Printf(TEXT("climbed 30 s (%.0f m, best %.1f m/s) and the line held"), D.Z, Z.X1)); return; }
			Apply();
			return;
		}
		return;
	}

	// =========================================================================================================
	if (N == TEXT("dropnet"))
	{
		if (Z.Phase == 0)
		{
			Setup(20.5f);   // a low sun: the wet cords glint
			if (!S.bDropNetsOn) SetDropNets(true);
			if (S.DropNets.Num() == 0) { End(false, TEXT("no drop-nets (no logged boil-sites)")); return; }
			const FHuntDropNetRec& Nn = S.DropNets[0];
			Z.C = DragonBridge::ToFVector(Nn.N.Centre);
			const FVector Ex(FMath::Cos(Nn.N.YawRad), FMath::Sin(Nn.N.YawRad), 0.0);
			Z.A = Z.C - Ex * 50.0 + FVector(0.0, 0.0, 25.0);   // the plunge: down through the net's plane well inside the square
			Z.B = Z.C + Ex * 5.0 + FVector(0.0, 0.0, 0.4);
			Z.N0 = S.DropNetsFell;
			Pawn->PhotoPose(Z.A, FMath::RadiansToDegrees((float)Nn.N.YawRad));
			Pawn->PhotoSpeed(18.f);
			Z.Script = ADragonPawn::FDragonScript();
			Z.Script.bOn = true;
			Pawn->SetScript(Z.Script);
			Log(FString::Printf(TEXT("drop-nets hung (%d); the plunge into %s at (%.0f, %.0f): %.0f m square %.0f m over the sea"), S.DropNets.Num(), *Nn.Id.ToString(), Z.C.X, Z.C.Y,
				Nn.N.SizeM, Nn.N.HangM));
			Go(1);
			return;
		}
		if (Z.Phase == 1)
		{
			// a fishing plunge: a straight, steepening line down onto the shoal (posed: an exact line through the net)
			const double F = FMath::Clamp(Z.PhaseT / 2.4, 0.0, 1.0);
			const FVector P = FMath::Lerp(Z.A, Z.B, F);
			Pawn->PhotoPose(FVector(P.X, P.Y, FMath::Max(P.Z, (double)Pawn->SeaAtM(P.X, P.Y) + 0.3)), FMath::RadiansToDegrees(FMath::Atan2((float)(Z.B.Y - Z.A.Y), (float)(Z.B.X - Z.A.X))));
			Pawn->PhotoSpeed(F < 1.0 ? 20.f : 4.f);
			if (S.DropNetsFell > Z.N0 && !Z.bFlag)
			{
				Z.bFlag = true;
				Log(FString::Printf(TEXT("THE NET FALLS: dropnet.fell=%d, bind %.1f (body net: %d), bind.taken=%d"), WS->GetFlag(FName(TEXT("dropnet.fell"))), Bind(),
					Rc->GetModel().Has(DragonCore::Hunt::RestraintKind::ThrowNet) ? 1 : 0, WS->GetFlag(FName(TEXT("bind.taken")))));
			}
			if (F >= 1.0)
			{
				if (!Z.bFlag) { End(false, TEXT("the plunge went through the square and the net did not fall")); return; }
				if (!(Bind() > 0.f)) { End(false, TEXT("the net fell but nothing bound him")); return; }
				Z.Script = ADragonPawn::FDragonScript();
				Z.Script.bOn = true;
				Pawn->SetScript(Z.Script);
				Go(2);
			}
			return;
		}
		if (Z.Phase == 2)
		{
			// under the net at the surface: he comes down onto the water (the land key: a body net will not let him fly
			// on), then bites it through (Interact held while swimming)
			Z.Script.bLand = !(Pawn->IsSwimming() || Pawn->IsGrounded());
			Z.Script.Move = 0.f;
			Z.Script.bInteract = Pawn->IsSwimming() || Pawn->IsGrounded();
			if (Z.Script.bInteract && !Z.bFlag2) { Z.bFlag2 = true; Log(FString::Printf(TEXT("in the sea under the net (swimming %d): biting"), Pawn->IsSwimming() ? 1 : 0)); }
			if (Bind() <= 0.f && Z.bFlag2)
			{
				End(WS->GetFlag(FName(TEXT("bind.shed"))) > 0, FString::Printf(TEXT("plunge -> drop-net fell (dropnet.fell=%d) -> body net (bind.taken=%d) -> bitten through in the sea in %.1f s (bind.shed=%d), strain %.1f"),
					WS->GetFlag(FName(TEXT("dropnet.fell"))), WS->GetFlag(FName(TEXT("bind.taken"))), Z.PhaseT, WS->GetFlag(FName(TEXT("bind.shed"))), Rc->GetStrain()));
				return;
			}
			if (Z.PhaseT > 30.0)
			{
				End(false, FString::Printf(TEXT("still bound %.1f after 30 s (swimming %d grounded %d z=%.1f)"), Bind(), Pawn->IsSwimming() ? 1 : 0, Pawn->IsGrounded() ? 1 : 0, D.Z));
				return;
			}
			Apply();
			return;
		}
		return;
	}

	// =========================================================================================================
	if (N == TEXT("curtain"))
	{
		if (Z.Phase == 0)
		{
			Setup(13.f);
			// a flyway cell over open water (the curtain hangs across its centre, 280 m wide along Y, at sea)
			FVector Cell = FVector::ZeroVector;
			bool bFound = false;
			int32 CI = 0, CJ = 0;
			for (double Rr = 0.0; Rr <= 9000.0 && !bFound; Rr += 1000.0)
				for (int32 k = 0; k < FMath::Max(1, (int32)(Rr / 500.0)) && !bFound; ++k)
				{
					const double An = 2.0 * UE_DOUBLE_PI * k / FMath::Max(1, (int32)(Rr / 500.0));
					const FVector Q(SeaSeed.X + FMath::Cos(An) * Rr, SeaSeed.Y + FMath::Sin(An) * Rr, 0.0);
					const int32 I = FMath::Clamp((int32)((Q.X + HW::HalfExtentM) / HW::FlywayCellM), 0, HW::FlywayRes - 1);
					const int32 J = FMath::Clamp((int32)((Q.Y + HW::HalfExtentM) / HW::FlywayCellM), 0, HW::FlywayRes - 1);
					const FVector Cc(-HW::HalfExtentM + (I + 0.5) * HW::FlywayCellM, -HW::HalfExtentM + (J + 0.5) * HW::FlywayCellM, 0.0);
					bool bOk = true;
					for (double y = -200.0; y <= 200.0 && bOk; y += 50.0)
						for (double x = -450.0; x <= 450.0 && bOk; x += 75.0) bOk = Depth(Cc.X + x, Cc.Y + y) >= 3.0;
					if (bOk) { Cell = Cc; CI = I; CJ = J; bFound = true; }
				}
			if (!bFound) { End(false, TEXT("no flyway cell over open water")); return; }
			// the wall learns the gap: eight low passes through it (each a witnessed stick, 100 s apart on the play clock)
			if (Wall.GetStoryReach() < 1) SetStoryReach(1);
			const std::string Isle = DragonBridge::ToStd(IslandOf(Cell).ToString());
			for (int32 i = 0; i < 8; ++i)
			{
				PlayS += 100.0;
				Wall.Record(HW::Sign::LowPass, GameHoursNow(), PlayS, DragonBridge::ToVec3(Cell + FVector(30.0 * i, 0.0, 20.0)), 20.0, Isle, false, true);
			}
			Z.N0 = Wall.Flyway(CI, CJ);
			Z.C = Cell;
			const int32 Before = S.Curtains.Num();
			if (S.bCurtainsUp && Before == 0) S.bCurtainsUp = false;
			DebugArriveDoctrine(HW::Doctrine::Curtains);
			if (S.Curtains.Num() == 0) { End(false, TEXT("Curtains arrived and no curtain went up")); return; }
			const FHuntCurtainRec& Cu = S.Curtains.Last();
			Z.A = (DragonBridge::ToFVector(Cu.C.A) + DragonBridge::ToFVector(Cu.C.B)) * 0.5;
			if (FVector::Dist2D(Z.A, Cell) > 10.0) Log(FString::Printf(TEXT("(the busiest flyway is elsewhere: the curtain is at (%.0f, %.0f))"), Z.A.X, Z.A.Y));
			Z.N1 = S.CurtainHits;
			Z.B = Z.A + FVector(500.0, 0.0, 0.0);
			const double Base = 0.5 * (Cu.C.A.Z + Cu.C.B.Z);
			Z.X0 = Base;
			Pawn->PhotoPose(FVector(Z.A.X - 220.0, Z.A.Y + 20.0, Base + 20.0), 0.f);
			Pawn->PhotoSpeed(26.f);
			Z.Script = ADragonPawn::FDragonScript();
			Z.Script.bOn = true;
			Pawn->SetScript(Z.Script);
			Log(FString::Printf(TEXT("flyway cell (%d,%d) used %d times -> Curtains arrived -> %s strung at (%.0f, %.0f), %.0f-%.0f m over the sea; he comes at it at 20 m, 26 m/s"),
				CI, CJ, Z.N0, *Cu.Id.ToString(), Z.A.X, Z.A.Y, Cu.C.Z0, Cu.C.Z1));
			Go(1);
			return;
		}
		if (Z.Phase == 1)
		{
			Steer(FVector(Z.B.X, Z.A.Y + 20.0, 0.0), 20.f, 26.f);
			if (S.CurtainHits > Z.N1)
			{
				Z.X1 = Rc->GetWingBind(0); Z.X2 = Rc->GetWingBind(1);
				Log(FString::Printf(TEXT("THROUGH THE CURTAIN at %.0f m/s: wing binds %.2f / %.2f, bind %.1f"), DV.Size(), Z.X1, Z.X2, Bind()));
				if (!(Z.X1 > 0.0 && Z.X2 > 0.0)) { End(false, TEXT("the curtain did not wrap both wings")); return; }
				Go(2);
			}
			else if (Z.PhaseT > 25.0) { End(false, FString::Printf(TEXT("never crossed the curtain (he is at %.0f, %.0f, %.0f m)"), D.X, D.Y, D.Z)); return; }
			Apply();
			return;
		}
		if (Z.Phase == 2)
		{
			Steer(FVector(Z.B.X + 2000.0, Z.A.Y, 0.0), 24.f, 24.f);
			if (Z.PhaseT > 3.0 && Bind() > 0.f) Roll(Z.Rolls % 2 ? -1 : 1);
			if (Bind() <= 0.f)
			{
				End(WS->GetFlag(FName(TEXT("bind.shed"))) > 0, FString::Printf(TEXT("Curtains -> curtain at sea -> flown through at 26 m/s: both wings (%.2f / %.2f) -> %d roll(s): shed (bind.shed=%d)"),
					Z.X1, Z.X2, Z.Rolls, WS->GetFlag(FName(TEXT("bind.shed")))));
				return;
			}
			if (Z.PhaseT > 25.0) { End(false, FString::Printf(TEXT("still bound %.1f after %d rolls"), Bind(), Z.Rolls)); return; }
			Apply();
			return;
		}
		return;
	}

	// =========================================================================================================
	if (N == TEXT("bracketing"))
	{
		if (Z.Phase == 0)
		{
			Setup(13.f);
			if (S.Frames.Num() < 2) { End(false, TEXT("Hagey has fewer than two frames")); return; }
			ArmLure(true);
			DebugArriveDoctrine(HW::Doctrine::Bracketing);
			if (!S.bBracketing) { End(false, TEXT("Bracketing arrived but the frames are not paired")); return; }
			// a pass offshore, parallel to the strand, ~130 m out from the frames, 25 m over the sea
			FVector Fm = FVector::ZeroVector;
			for (const FHuntFrameRec& F : S.Frames) Fm += DragonBridge::ToFVector(F.F.Pos);
			Fm /= S.Frames.Num();
			FVector Sea = (DragonBridge::ToFVector(S.Ring.Centre) - Fm).GetSafeNormal2D();
			if (Sea.IsNearlyZero()) Sea = FVector(0.0, -1.0, 0.0);
			const FVector Along(-Sea.Y, Sea.X, 0.0);
			const FVector Mid = Fm + Sea * 140.0;
			Z.A = Mid - Along * 170.0;
			Z.B = Mid + Along * 400.0;
			Z.N0 = S.FrameShots; Z.N1 = S.PartnerShots;
			Pawn->PhotoPose(FVector(Z.A.X, Z.A.Y, FMath::Max(0.0, Terrain.HeightAt(Z.A.X, Z.A.Y)) + 25.0), FMath::RadiansToDegrees(FMath::Atan2((float)Along.Y, (float)Along.X)));
			Pawn->PhotoSpeed(18.f);
			Z.Script = ADragonPawn::FDragonScript();
			Z.Script.bOn = true;
			Pawn->SetScript(Z.Script);
			Log(FString::Printf(TEXT("the lure set, %d frames paired (Bracketing arrived); a pass 140 m off the frames at 25 m, 18 m/s"), S.Frames.Num()));
			Go(1);
			return;
		}
		if (Z.Phase == 1)
		{
			Steer(Z.B, 25.f, 18.f);
			if (S.PartnerShots > Z.N1 && S.FrameShots > Z.N0)
			{
				const double Apart = FVector::Dist(S.LastShotFromM, S.LastPartnerFromM);
				Log(FString::Printf(TEXT("THE PAIR: a net from (%.0f, %.0f) at him and the partner's from (%.0f, %.0f) at the side he would roll to (%.0f m apart)"),
					S.LastShotFromM.X, S.LastShotFromM.Y, S.LastPartnerFromM.X, S.LastPartnerFromM.Y, Apart));
				if (Apart < 2.0) { End(false, TEXT("both nets of the pair left the same frame")); return; }
				Z.X0 = Apart;
				Z.N2 = WS->GetFlag(FName(TEXT("frames.loosed")));
				Go(2);
			}
			else if (Z.PhaseT > 30.0) { End(false, FString::Printf(TEXT("no paired throw in 30 s (shots %d, partner %d)"), S.FrameShots - Z.N0, S.PartnerShots - Z.N1)); return; }
			Apply();
			return;
		}
		if (Z.Phase == 2)
		{
			// he rolls as the nets come (and again if one clung)
			Steer(Z.B + (Z.B - Z.A).GetSafeNormal2D() * 1000.0, 30.f, 22.f);
			if (Z.PhaseT > 0.4 && Z.PhaseT < 1.5) Roll(1);
			if (Bind() > 0.f && !Z.bFlag) { Z.bFlag = true; Log(FString::Printf(TEXT("a net clung (bind %.1f)"), Bind())); }
			if (Z.PhaseT > 3.0 && Bind() > 0.f) Roll(Z.Rolls % 2 ? -1 : 1);
			if (Z.PhaseT > 6.0 && Bind() <= 0.f)
			{
				End(true, FString::Printf(TEXT("frames winding (frames.loosed=%d) -> the bracketing pair from two frames %.0f m apart -> %d roll(s): %s, bind %.1f"),
					Z.N2, Z.X0, Z.Rolls, Z.bFlag ? TEXT("a net clung and was rolled off") : TEXT("both nets missed"), Bind()));
				return;
			}
			if (Z.PhaseT > 25.0) { End(false, FString::Printf(TEXT("still bound %.1f"), Bind())); return; }
			Apply();
			return;
		}
		return;
	}

	// =========================================================================================================
	if (N == TEXT("wordboat"))
	{
		const UDragonPlacesSubsystem* Pl = UDragonPlacesSubsystem::Get(this);
		if (!Pl || !Pl->IsLoaded()) { End(false, TEXT("no places")); return; }
		if (Z.Phase == 0)
		{
			Setup(13.f);
			if (Wall.GetStoryReach() < 1) SetStoryReach(1);
			// two isles with boats: one made Kin (its word is false), one Fearful (its word is true)
			TArray<FName> Cands;
			for (const DragonCore::Places::Settlement& St : Pl->GetIndex().GetSettlements())
				if (St.RegardIndex >= 0 && !St.Boats.empty()) Cands.Add(DragonBridge::ToName(St.Id));
			if (Cands.Num() < 2) { End(false, TEXT("fewer than two settlements with boats")); return; }
			Z.Place0 = Cands[0]; Z.Place1 = Cands[1];
			Z.Regard0 = WS->GetRegard(Z.Place0); Z.Regard1 = WS->GetRegard(Z.Place1);
			WS->AddRegard(Z.Place0, 65.f - Z.Regard0);
			WS->AddRegard(Z.Place1, -45.f - Z.Regard1);
			Z.N0 = Wall.Read().Fouled;
			Z.N1 = S.TrueWords;
			Z.N2 = S.WordBoatsSent;
			S.NextWordH = GameHoursNow();   // the isles' next word goes now (every 3 game hours)
			Pawn->PhotoPose(FVector(D.X, D.Y, FMath::Max(D.Z, 120.0)), 0.f);
			Log(FString::Printf(TEXT("%s made Kin (regard %.0f -> %.0f), %s Fearful (%.0f -> %.0f); the isles' word is due"), *Z.Place0.ToString(), Z.Regard0, WS->GetRegard(Z.Place0),
				*Z.Place1.ToString(), Z.Regard1, WS->GetRegard(Z.Place1)));
			Go(1);
			return;
		}
		auto Ours = [&](FName P) -> FHuntShipRec* { for (FHuntShipRec& Rr : S.Ships) if (Rr.Role == FName(TEXT("word")) && Rr.FromPlace == P) return &Rr; return nullptr; };
		if (Z.Phase == 1)
		{
			FHuntShipRec* K = Ours(Z.Place0);
			FHuntShipRec* F = Ours(Z.Place1);
			if (K && F)
			{
				// their voyages fast-forwarded (a færing rows ~1.5 m/s: hours of game time): each set 60 m short of its landing
				for (FHuntShipRec* Rr : { K, F })
				{
					const int32 Last = (int32)Rr->Boat.Route.size() - 1;
					if (Last < 0) continue;
					double Km = FVector::Dist2D(DragonBridge::ToFVector(Rr->Boat.Pos), DragonBridge::ToFVector(Rr->Boat.Route[0]));
					for (int32 i = 1; i <= Last; ++i) Km += FVector::Dist2D(DragonBridge::ToFVector(Rr->Boat.Route[i - 1]), DragonBridge::ToFVector(Rr->Boat.Route[i]));
					const FVector End0 = DragonBridge::ToFVector(Rr->Boat.Route[Last]);
					const FVector Prev = Last > 0 ? DragonBridge::ToFVector(Rr->Boat.Route[Last - 1]) : DragonBridge::ToFVector(Rr->Boat.Pos);
					const FVector At = End0 + (Prev - End0).GetSafeNormal2D() * FMath::Min(60.0, FVector::Dist2D(Prev, End0));
					Rr->Boat.Pos = DragonBridge::ToVec3(FVector(At.X, At.Y, 0.0));
					Rr->Boat.Next = Last;
					Rr->Boat.Yaw = FMath::Atan2((float)(End0.Y - At.Y), (float)(End0.X - At.X));
					Log(FString::Printf(TEXT("word-boat %s (%s) for %s: route %d legs %.1f km, brought to 60 m off its landing"), *Rr->FromPlace.ToString(), Rr->bFalseWord ? TEXT("false word") : TEXT("true word"),
						*Rr->ToCamp.ToString(), Last + 1, Km / 1000.0));
				}
				Go(2);
			}
			else if (Z.PhaseT > 6.0)
			{
				End(false, FString::Printf(TEXT("no word-boat from %s (%d) or %s (%d): no landing route to a camp?"), *Z.Place0.ToString(), K ? 1 : 0, *Z.Place1.ToString(), F ? 1 : 0));
				return;
			}
			return;
		}
		if (Z.Phase == 2)
		{
			const int32 Fouled = Wall.Read().Fouled - Z.N0;
			const int32 True = S.TrueWords - Z.N1;
			if (Fouled >= 2 && True >= 1)
			{
				End(true, FString::Printf(TEXT("Kin %s -> a false sighting and landing on the wall (fouled +%d, %d false in all); Fearful %s -> a true sighting (+%d); %d boats sent"),
					*Z.Place0.ToString(), Fouled, Wall.Read().Fouled, *Z.Place1.ToString(), True, S.WordBoatsSent - Z.N2));
				return;
			}
			if (Z.PhaseT > 90.0) { End(false, FString::Printf(TEXT("arrivals: fouled +%d, true +%d"), Fouled, True)); return; }
			return;
		}
		return;
	}

	// =========================================================================================================
	if (N == TEXT("hounds"))
	{
		const FHuntCampDef* Camp = Def.FindCamp(FName(TEXT("camp_lundr")));
		if (!Camp && Def.Camps.Num()) Camp = &Def.Camps[0];
		if (!Camp) { End(false, TEXT("no camp")); return; }
		const FVector LaneA(4540.0, 7004.0, 0.0), LaneB(4380.0, 6985.0, 0.0);
		auto Ground = [&](const FVector& P, float Yaw) { Pawn->PhotoGround(FVector(P.X, P.Y, Terrain.HeightAt(P.X, P.Y)), Yaw); };
		if (Z.Phase > 0 && PackState != EPackState::Off)
		{
			TArray<FHoundView> Hs;
			GetHounds(Hs);
			for (const FHoundView& H : Hs) Z.MinHoundM = FMath::Min(Z.MinHoundM, FVector::Dist2D(H.PosM, D));
			FVector G;
			if (GetHandler(G)) Z.MinGautiM = FMath::Min(Z.MinGautiM, FVector::Dist2D(G, D));
		}
		if (Z.Phase == 0)
		{
			Setup(11.f);
			KennelPack(FVector::ZeroVector, true);
			Scent.Clear();
			StoryCommand(TEXT("quiet"));   // the camp itself keeps out of it: this is the hounds' and the tracker's hunt
			Ground(LaneA, 185.f);
			Z.N0 = S.TracksRead; Z.N1 = S.TrackSticks;
			Log(FString::Printf(TEXT("on foot in Lundr's east lane at (%.0f, %.0f), %s 's camp at (%.0f, %.0f)"), LaneA.X, LaneA.Y, *Camp->Id.ToString(), Camp->CentreM.X, Camp->CentreM.Y));
			Go(1);
			return;
		}
		if (Z.Phase == 1 || Z.Phase == 2)
		{
			// walking west down the lane (~2.7 m/s), laying his line; the pack goes out after 8 s
			const FVector At = FMath::Lerp(LaneA, LaneB, FMath::Clamp(Z.T / 60.0, 0.0, 1.0));
			if (Z.Phase == 1 || SinceBayS > 4.0) Ground(At, 185.f);
			if (Z.Phase == 1 && Z.T > 8.0)
			{
				StartPack(Camp->CentreM, FName(TEXT("scenario")), 3, false);
				Log(FString::Printf(TEXT("the pack out from the camp: %d hounds, his line %d points"), NumHounds, Scent.Num()));
				Go(2);
			}
			if (Z.Phase == 2 && SinceBayS < 2.0 && !Z.bFlag)
			{
				Z.bFlag = true;
				Z.X0 = Z.T;
				Log(FString::Printf(TEXT("BAYED: a hound gives tongue (he is on his feet); nearest hound so far %.1f m, Gauti %.1f m"), Z.MinHoundM, Z.MinGautiM));
			}
			// once they have him at bay: he stands while Gauti comes up and reads the ground (20-40 s), then walks to the water
			if (Z.bFlag && (S.TracksRead > Z.N0 || Z.T - Z.X0 > 40.0))
			{
				Log(FString::Printf(TEXT("TRACKER: Gauti read %d track(s) (%d stick(s) on the wall)"), S.TracksRead - Z.N0, S.TrackSticks - Z.N1));
				// the nearest water within 400 m (a burn, a lake, the sea): he walks there
				FVector Best = FVector::ZeroVector;
				double BestD = 1e9;
				for (double Rr = 20.0; Rr <= 420.0; Rr += 20.0)
					for (int32 k = 0; k < 24; ++k)
					{
						const double An = 2.0 * UE_DOUBLE_PI * k / 24.0;
						const FVector Q(D.X + FMath::Cos(An) * Rr, D.Y + FMath::Sin(An) * Rr, 0.0);
						if (ScentGroundAt(Q) == DragonCore::Hunt::Scent::Ground::Water && Rr < BestD) { BestD = Rr; Best = Q; }
					}
				if (BestD > 1e8) { End(false, TEXT("no water within 420 m to break the line")); return; }
				Z.A = D; Z.B = Best; Z.X1 = BestD; Z.N2 = PackBreaks;
				Log(FString::Printf(TEXT("he walks %.0f m to the water at (%.0f, %.0f)"), BestD, Best.X, Best.Y));
				Go(3);
			}
			else if (Z.T > 170.0) { End(false, FString::Printf(TEXT("the hounds never bayed him (pack %d, line %d points)"), (int32)PackState, Scent.Num())); return; }
			return;
		}
		if (Z.Phase == 3)
		{
			// walking (4 m/s) into the water: the line ends there
			const double Len = FMath::Max(1.0, Z.X1);
			const double F = FMath::Clamp(Z.PhaseT * 4.0 / Len, 0.0, 1.0);
			const FVector At = FMath::Lerp(Z.A, Z.B + (Z.B - Z.A).GetSafeNormal2D() * 6.0, F);
			Ground(At, FMath::RadiansToDegrees(FMath::Atan2((float)(Z.B.Y - Z.A.Y), (float)(Z.B.X - Z.A.X))));
			if (PackBreaks > Z.N2)
			{
				Log(FString::Printf(TEXT("LOST: the hounds lose the line as he goes into the water (breaks=%d, hounds.lost=%d)"), PackBreaks, WS->GetFlag(FName(TEXT("hounds.lost")))));
				RecallPack(FName(TEXT("scenario")));
				Go(4);
			}
			else if (Z.PhaseT > Len / 4.0 + 60.0) { End(false, TEXT("the hounds never lost the line at the water")); return; }
			return;
		}
		if (Z.Phase == 4)
		{
			if (PackState == EPackState::Home || PackState == EPackState::Off || PackState == EPackState::Kennel || Z.PhaseT > 15.0)
			{
				const bool bOk = Z.MinHoundM >= 8.5 && Z.MinGautiM >= 27.5 && S.TracksRead > Z.N0;
				End(bOk, FString::Printf(TEXT("line laid -> pack out -> bayed -> Gauti read %d track(s) (%d stick(s) past the wall's 90 s limit) -> into the water -> line lost -> whistled in; nearest hound %.1f m (rule 9), Gauti %.1f m (rule 28)"),
					S.TracksRead - Z.N0, S.TrackSticks - Z.N1, Z.MinHoundM, Z.MinGautiM));
			}
			return;
		}
		return;
	}

	// =========================================================================================================
	if (N == TEXT("falcon_patrol"))
	{
		const FHuntCampDef* Camp = Def.FindCamp(FName(TEXT("camp_lundr")));
		if (!Camp && Def.Camps.Num()) Camp = &Def.Camps[0];
		if (!Camp) { End(false, TEXT("no camp")); return; }
		const FVector Cc = Camp->CentreM;
		auto Patrol = [&]() -> FHuntFalconRec* { for (FHuntFalconRec& F : S.Falcons) if (F.bPatrol && F.Id.ToString().StartsWith(TEXT("patrol_"))) return &F; return nullptr; };
		if (Z.Phase == 0)
		{
			Setup(11.f);
			Z.PrevReach = Wall.GetStoryReach();
			SetStoryReach(2);
			Wall.SetHeat(DragonBridge::ToStd(Camp->Island), 2.6);
			S.NextPatrolS = PlayS;   // (a patrol may go up now; normally not in a session's first five minutes)
			Z.N0 = S.PatrolsLaunched;
			const FVector P = Cc + FVector(650.0, 0.0, 0.0);
			Pawn->PhotoPose(FVector(P.X, P.Y, FMath::Max(0.0, Terrain.HeightAt(P.X, P.Y)) + 80.0), 90.f);
			Pawn->PhotoSpeed(20.f);
			Z.Script = ADragonPawn::FDragonScript();
			Z.Script.bOn = true;
			Pawn->SetScript(Z.Script);
			Log(FString::Printf(TEXT("Reach 2, %s's Heat %.1f; he circles 650 m from %s at 80 m"), *Camp->Island.ToString(), Wall.GetHeat(DragonBridge::ToStd(Camp->Island)), *Camp->Id.ToString()));
			Go(1);
			return;
		}
		if (Z.Phase == 1 || Z.Phase == 2)
		{
			// a slow circle round the camp, 650 m out
			const double Ang = FMath::Atan2(D.Y - Cc.Y, D.X - Cc.X) + 0.35;
			Steer(Cc + FVector(FMath::Cos(Ang), FMath::Sin(Ang), 0.0) * 650.0, 80.f, 20.f);
			FHuntFalconRec* F = Patrol();
			if (Z.Phase == 1)
			{
				if (S.PatrolsLaunched > Z.N0 && F) { Log(FString::Printf(TEXT("PATROL: %s cast off from the camp (falcon.up=%d)"), *F->Display, WS->GetFlag(FName(TEXT("falcon.up"))))); Go(2); }
				else if (Z.PhaseT > 10.0) { End(false, TEXT("no patrol went up")); return; }
			}
			else if (F && F->bWasMarking)
			{
				Log(FString::Printf(TEXT("MARKING: %s waits on over him (falcon.marking=%d), %.0f m off and %.0f m above him"), *F->Display, WS->GetFlag(FName(TEXT("falcon.marking"))),
					FVector::Dist2D(DragonBridge::ToFVector(F->Mind.Pos), D), F->Mind.Pos.Z - D.Z));
				// the nearest wood thick enough to hide him (the hunt's own forest: what a falcon cannot see through)
				FVector Best = FVector::ZeroVector;
				double BestD = 1e9;
				for (double Rr = 0.0; Rr <= 2000.0; Rr += 40.0)
					for (int32 k = 0; k < 32; ++k)
					{
						const double An = 2.0 * UE_DOUBLE_PI * k / 32.0;
						const FVector Q(D.X + FMath::Cos(An) * Rr, D.Y + FMath::Sin(An) * Rr, 0.0);
						if (Terrain.ForestAt(Q.X, Q.Y) > 0.65 && Terrain.HeightAt(Q.X, Q.Y) > 1.0 && Rr < BestD) { BestD = Rr; Best = Q; }
					}
				if (BestD > 1e8) { End(false, TEXT("no wood within 2 km to drop into")); return; }
				Z.A = Best; Z.X0 = BestD;
				Z.N1 = WS->GetFlag(FName(TEXT("falcon.lost")));
				Log(FString::Printf(TEXT("he makes for the wood at (%.0f, %.0f), %.0f m off"), Best.X, Best.Y, BestD));
				Go(3);
			}
			else if (Z.Phase == 2 && Z.PhaseT > 90.0) { End(false, FString::Printf(TEXT("the patrol never marked him (mode %s)"), F ? UTF8_TO_TCHAR(Fa::ModeName(F->Mind.M)) : TEXT("none"))); return; }
			Apply();
			return;
		}
		if (Z.Phase == 3)
		{
			// low and fast to the wood, then down among the trees and still
			const double Dd = FVector::Dist2D(D, Z.A);
			if (!Z.bFlag)
			{
				Steer(Z.A, Dd > 300.0 ? 60.f : 25.f, 30.f, 0.08f, 0.5f);
				if (Dd < 60.0)
				{
					Z.bFlag = true;
					Pawn->PhotoGround(FVector(Z.A.X, Z.A.Y, Terrain.HeightAt(Z.A.X, Z.A.Y)), 0.f);
					Z.Script = ADragonPawn::FDragonScript();
					Z.Script.bOn = true;
					Z.Script.bCrouch = true;
					Pawn->SetScript(Z.Script);
					Log(FString::Printf(TEXT("down in the wood (forest %.2f), crouched"), Terrain.ForestAt(Z.A.X, Z.A.Y)));
				}
				else if (Z.PhaseT > 90.0) { End(false, TEXT("never reached the wood")); return; }
				Apply();
				return;
			}
			FHuntFalconRec* F = Patrol();
			if (!Z.bFlag2 && WS->GetFlag(FName(TEXT("falcon.lost"))) > Z.N1)
			{
				Z.bFlag2 = true;
				Z.X1 = Z.T;
				Log(FString::Printf(TEXT("LOST: the patrol has lost him under the trees (falcon.lost=%d)"), WS->GetFlag(FName(TEXT("falcon.lost")))));
			}
			if (Z.bFlag2 && F && F->Mind.M == Fa::Mode::Block)
			{
				End(true, FString::Printf(TEXT("Reach 2 patrol up -> marked him -> he dropped into the wood -> lost him %.0f s later -> home on the fist after %.0f s up (falcon.home=%d)"),
					Z.X1 - (Z.T - Z.PhaseT), F->OutS, WS->GetFlag(FName(TEXT("falcon.home")))));
				return;
			}
			if (Z.PhaseT > 150.0) { End(false, FString::Printf(TEXT("lost %d, falcon mode %s"), Z.bFlag2 ? 1 : 0, F ? UTF8_TO_TCHAR(Fa::ModeName(F->Mind.M)) : TEXT("none"))); return; }
			Apply();
			return;
		}
		return;
	}
	End(false, TEXT("no driver"));
}
