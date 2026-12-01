#include "UI/Hud/DragonHudHunt.h"

#include "DragonHuntTypes.h"
#include "DragonIds.h"
#include "DragonPrompts.h"
#include "UI/DragonInput.h"
#include "UI/DragonUITypes.h"
#include "UI/Widgets/DragonWidgetCommon.h"

// -UiFake hunt scenes (IMPL_M2 §6, §8.5: ui_hud_near, _hunted, _snared, _pinned, _captive). Every value is
// a function of the scene time, so a frozen AutoShot frame shows the same marks, arcs and rings each run
// (the modules' own pulses run on real time, as every other HUD shot's do). Player-facing words are the
// real hunt.csv rows; the scenes invent only positions and numbers.

namespace
{
	FText Str(const TCHAR* Key, const TCHAR* Fallback)
	{
		const FName K(Key);
		return FDragonStrings::Find(K) ? FDragonStrings::Get(K) : FText::FromString(Fallback);
	}

	FText KeyText(EDragonAction A)
	{
		const FKey K = FDragonActions::Get().PrimaryKey(A, DragonWidgets::GlyphDevice());
		return K.IsValid() ? FDragonActions::KeyLabel(K) : FText::FromString(TEXT("-"));
	}

	/** A hunt.csv line with the live keys ({left} {right} {interact} {fire}), as the restraint component formats them. */
	FText Keyed(const TCHAR* Key)
	{
		FFormatNamedArguments Args;
		Args.Add(TEXT("left"), KeyText(EDragonAction::TurnLeft));
		Args.Add(TEXT("right"), KeyText(EDragonAction::TurnRight));
		Args.Add(TEXT("interact"), KeyText(EDragonAction::Interact));
		Args.Add(TEXT("fire"), KeyText(EDragonAction::Fire));
		return FDragonStrings::Format(FName(Key), Args);
	}

	/** 0..1 sawtooth over Period seconds of scene time. */
	float Saw(double T, double Period) { return (float)(FMath::Fmod(FMath::Max(0.0, T), Period) / Period); }

	FUiHuntMark Mark(uint32 Id, EUiHuntMark Shape, const FVector2D& Pos, float DistanceM, float Aware, bool bOccluded = false)
	{
		FUiHuntMark M;
		M.Id = Id;
		M.Shape = Shape;
		M.ScreenPos = Pos;
		M.bOnScreen = true;
		M.DistanceM = DistanceM;
		M.SizePx = FMath::Lerp(24.f, 14.f, FMath::Clamp((DistanceM - 50.f) / 150.f, 0.f, 1.f));
		M.StemFrom = Pos + FVector2D(0.0, 6.0 + M.SizePx * 0.32f);   // the head under the floating eye (as the live model)
		M.Aware01 = Aware;
		M.bOccluded = bOccluded;
		return M;
	}

	FUiThreatArc Arc(float Deg, float Aware, bool bAlert, int32 Count = 1)
	{
		FUiThreatArc A;
		A.AngleRad = FMath::DegreesToRadians(Deg);
		A.Aware01 = Aware;
		A.bAlert = bAlert;
		A.Count = Count;
		return A;
	}

	FUiIncoming Net(uint32 Id, EUiIncomingKind Kind, float Deg, float Tti)
	{
		FUiIncoming N;
		N.Id = Id;
		N.Kind = Kind;
		N.AngleRad = FMath::DegreesToRadians(Deg);
		N.Tti = Tti;
		return N;
	}

	FUiRestraintGlyph Glyph(EUiAttach Where, ERestraintKind Kind, float Integrity, float Bite = 0.f)
	{
		FUiRestraintGlyph G;
		G.Where = Where;
		G.Kind = (uint8)Kind;
		G.Integrity01 = Integrity;
		G.Bite01 = Bite;
		return G;
	}

	void Chip(FUiStruggleView& S, const FText& Label, const TCHAR* Action, float Cooldown, bool bReady)
	{
		FUiStruggleChip C;
		C.Label = Label;
		C.Action = FName(Action);
		C.Cooldown01 = Cooldown;
		C.bReady = bReady;
		S.Chips.Add(C);
	}

	void Prompt(FUiHudFrame& Frame, const FText& Text, uint32 Serial)
	{
		FUiPromptView& P = Frame.Prompts;
		P = FUiPromptView();
		P.bHasPrimary = true;
		P.Primary.Source = FName(TEXT("restraint"));
		P.Primary.Text = Text;
		P.Primary.Priority = EDragonPromptPriority::Struggle;
		P.Serial = Serial;
	}
}

bool FDragonUIFakeHunt::Fill(const FString& SceneName, double Time, FUiHudFrame& Frame)
{
	enum class EScene : uint8 { Near, Hunted, Snared, Pinned, Captive };
	EScene Scene = EScene::Near;
	if (SceneName == TEXT("near")) Scene = EScene::Near;
	else if (SceneName == TEXT("hunted")) Scene = EScene::Hunted;
	else if (SceneName == TEXT("snared")) Scene = EScene::Snared;
	else if (SceneName == TEXT("pinned")) Scene = EScene::Pinned;
	else if (SceneName == TEXT("captive")) Scene = EScene::Captive;
	else return false;

	const FVector2D V = Frame.ViewSize;
	const double T = Time;
	const uint32 Serial = 0xFA4E5000u + (uint32)Scene * 16u;
	Frame.bFake = true;
	Frame.bValid = true;

	// The hunt shots show the hunt HUD over a quiet frame: no objective, pins, toasts or chatter.
	Frame.Objective = FUiObjectiveView();
	Frame.Markers.Reset();
	Frame.Toasts.Reset();
	Frame.Subtitles = FUiSubtitleView();
	Frame.Prompts = FUiPromptView();
	Frame.Condition = FUiConditionView();
	Frame.Cinema = FUiCinemaView();

	FUiHuntView& H = Frame.Hunt;
	H = FUiHuntView();
	H.bActive = true;
	H.bNearPeople = true;
	H.bShowExposure = true;

	switch (Scene)
	{
	case EScene::Near:
	{
		// Over the camp's edge at 180 m: one man has half a sense of him, one searches, one behind a
		// rise; one more is off to the left behind him (an Amber arc).
		Frame.Flight.bGrounded = false;
		Frame.Flight.SpeedMS = 34.f;
		H.Exposure = 0.38f;
		H.Marks.Add(Mark(1, EUiHuntMark::Suspicious, FVector2D(V.X * 0.56, V.Y * 0.47), 180.f, 0.55f));
		H.Marks.Add(Mark(2, EUiHuntMark::Searching, FVector2D(V.X * 0.44, V.Y * 0.50), 230.f, 0.4f));
		H.Marks.Add(Mark(3, EUiHuntMark::Suspicious, FVector2D(V.X * 0.63, V.Y * 0.52), 320.f, 0.32f, true));
		H.Arcs.Add(Arc(250.f, 0.35f, false));
		break;
	}
	case EScene::Hunted:
	{
		// The lag is up: two alert, one swinging the fleyg-net (its 0.8 s wind-up loops), one knocked down
		// and breathing, two off-screen (one Madder, two merged Amber); two nets in the air.
		Frame.Flight.bGrounded = false;
		Frame.Flight.SpeedMS = 41.f;
		H.bHunted = true;
		H.bRoused = true;
		H.Stage = EUiHuntStage::Pin;
		H.Exposure = 0.86f;
		H.bInLight = true;
		H.Marks.Add(Mark(1, EUiHuntMark::Alert, FVector2D(V.X * 0.60, V.Y * 0.46), 70.f, 1.f));
		FUiHuntMark Wind = Mark(2, EUiHuntMark::WindingUp, FVector2D(V.X * 0.38, V.Y * 0.53), 55.f, 1.f);
		Wind.WindUp01 = Saw(T, 0.8);
		Wind.LineTo = V * 0.5 + FVector2D(0.0, V.Y * 0.04);
		H.Marks.Add(Wind);
		H.Marks.Add(Mark(3, EUiHuntMark::Searching, FVector2D(V.X * 0.70, V.Y * 0.51), 140.f, 0.6f));
		H.Marks.Add(Mark(4, EUiHuntMark::Down, FVector2D(V.X * 0.47, V.Y * 0.58), 40.f, 0.f));
		H.Arcs.Add(Arc(118.f, 1.f, true));
		H.Arcs.Add(Arc(214.f, 0.6f, false, 2));
		H.Incoming.Add(Net(101, EUiIncomingKind::Net, 72.f, 2.5f * (1.f - Saw(T, 2.5))));
		FUiIncoming On = Net(102, EUiIncomingKind::Net, 290.f, 1.1f);
		On.bOnScreen = true;
		On.ScreenPos = FVector2D(V.X * 0.40, V.Y * 0.40);
		On.LeadTo = FVector2D(V.X * 0.445, V.Y * 0.44);
		H.Incoming.Add(On);
		Frame.Condition.Vigour01 = 0.8f;
		Frame.Condition.VigourGhost01 = 0.86f;
		break;
	}
	case EScene::Snared:
	{
		// A hand net on his left wing in the air: the snare ring drains over 4 s, one knot already undone,
		// the expected side swapping every 0.6 s.
		Frame.Flight.bGrounded = false;
		Frame.Flight.SpeedMS = 22.f;
		H.bHunted = true;
		H.bBound = true;
		H.Stage = EUiHuntStage::Close;
		H.Exposure = 0.7f;
		H.Bind01 = 0.24f;
		H.Restraints.Add(Glyph(EUiAttach::WingL, ERestraintKind::HandNet, 0.7f));
		H.Marks.Add(Mark(1, EUiHuntMark::Alert, FVector2D(V.X * 0.57, V.Y * 0.55), 60.f, 1.f));
		H.Marks.Add(Mark(2, EUiHuntMark::Alert, FVector2D(V.X * 0.36, V.Y * 0.57), 90.f, 1.f));
		H.Arcs.Add(Arc(160.f, 0.9f, true));
		H.Incoming.Add(Net(103, EUiIncomingKind::Net, 140.f, 1.8f));
		FUiStruggleView& S = H.Struggle;
		S.Mode = FUiStruggleView::EMode::Snared;
		S.Ring01 = FMath::Lerp(0.66f, 0.2f, Saw(T, 4.0));
		S.Knots = 3;
		S.KnotsLeft = 2;
		S.ExpectNext = Saw(T, 1.2) < 0.5f ? -1 : 1;
		Prompt(Frame, Keyed(TEXT("ui.hunt.prompt.netted_air")), Serial + 1);
		Frame.Condition.Vigour01 = 0.66f;
		Frame.Condition.VigourGhost01 = 0.72f;
		Frame.Condition.Bind01 = H.Bind01;
		break;
	}
	case EScene::Pinned:
	{
		// On the ground under a throw-net and a hand net, three hood-men close, one down; the bind arc at
		// 78 %, the spark-down burn ready, a bite 40 % through the hand net.
		Frame.Flight.bGrounded = true;
		Frame.Flight.SpeedMS = 0.f;
		H.bHunted = true;
		H.bBound = true;
		H.Stage = EUiHuntStage::Close;
		H.Exposure = 0.82f;
		H.Bind01 = 0.78f;
		H.Restraints.Add(Glyph(EUiAttach::Body, ERestraintKind::ThrowNet, 0.85f));
		H.Restraints.Add(Glyph(EUiAttach::WingR, ERestraintKind::HandNet, 0.5f, 0.4f));
		H.Marks.Add(Mark(1, EUiHuntMark::Alert, FVector2D(V.X * 0.34, V.Y * 0.48), 18.f, 1.f));
		H.Marks.Add(Mark(2, EUiHuntMark::Alert, FVector2D(V.X * 0.66, V.Y * 0.47), 22.f, 1.f));
		H.Marks.Add(Mark(3, EUiHuntMark::Alert, FVector2D(V.X * 0.74, V.Y * 0.53), 30.f, 1.f));
		H.Marks.Add(Mark(4, EUiHuntMark::Down, FVector2D(V.X * 0.27, V.Y * 0.56), 14.f, 0.f));
		H.Arcs.Add(Arc(180.f, 1.f, true, 2));
		FUiStruggleView& S = H.Struggle;
		S.Mode = FUiStruggleView::EMode::Pinned;
		S.Ring01 = 0.78f;
		Chip(S, Str(TEXT("ui.hunt.struggle.thrash"), TEXT("Thrash")), TEXT("TurnLeft"), 0.f, true);
		Chip(S, Str(TEXT("ui.hunt.struggle.burn"), TEXT("Spark down to burn")), TEXT("Fire"), 0.f, true);
		Chip(S, Str(TEXT("ui.hunt.struggle.bite"), TEXT("Bite")), TEXT("Interact"), 0.4f, true);
		// No prompt line: the chips carry the verbs (UDragonRestraintComponent::PushPrompts does the same).
		(void)Serial;
		Frame.Condition.Vigour01 = 0.35f;
		Frame.Condition.VigourGhost01 = 0.41f;
		Frame.Condition.Bind01 = H.Bind01;
		FUiInjury Bruise;
		Bruise.Kind = EUiInjury::Bruised;
		Bruise.Name = Str(TEXT("ui.hud.injury.bruised"), TEXT("Bruised"));
		Bruise.Remaining01 = 0.6f;
		Frame.Condition.Injuries.Add(Bruise);
		break;
	}
	case EScene::Captive:
	{
		// In the cage at the ford: the haul chant's 0.9 s beat, two of four throws landed; the guard
		// watching and two haulers close by on foot.
		Frame.Flight.bGrounded = true;
		Frame.Flight.SpeedMS = 0.f;
		H.bCaptive = true;
		H.bBound = true;
		H.Exposure = 0.3f;
		H.Bind01 = 0.8f;
		H.Restraints.Add(Glyph(EUiAttach::Head, ERestraintKind::Hood, 1.f));
		H.Restraints.Add(Glyph(EUiAttach::Body, ERestraintKind::Hobble, 1.f));
		H.Restraints.Add(Glyph(EUiAttach::Legs, ERestraintKind::Jesses, 1.f));
		H.Marks.Add(Mark(1, EUiHuntMark::Searching, FVector2D(V.X * 0.62, V.Y * 0.44), 8.f, 0.45f));
		H.Marks.Add(Mark(2, EUiHuntMark::Faint, FVector2D(V.X * 0.30, V.Y * 0.50), 12.f, 0.1f));
		H.Marks.Add(Mark(3, EUiHuntMark::Faint, FVector2D(V.X * 0.25, V.Y * 0.52), 14.f, 0.1f));
		FUiStruggleView& S = H.Struggle;
		S.Mode = FUiStruggleView::EMode::Rock;
		const float Beat = Saw(T, 0.9);
		S.BeatPhase01 = Beat;
		S.bHeaveNow = Beat > 0.84f || Beat < 0.16f;
		S.Needed = 4;
		S.Successes = 2;
		S.Ring01 = 0.5f;
		Chip(S, Str(TEXT("ui.hunt.struggle.thrash"), TEXT("Thrash")), TEXT("TurnLeft"), 0.f, true);
		H.CaptiveObjective = Keyed(TEXT("ui.hunt.cap.ford"));
		H.CaptiveStep01 = 0.5f;
		Frame.Condition.Vigour01 = 0.55f;
		Frame.Condition.VigourGhost01 = 0.55f;
		Frame.Condition.Bind01 = H.Bind01;
		break;
	}
	}
	return true;
}
