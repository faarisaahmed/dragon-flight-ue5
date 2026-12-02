#include "UI/Hud/SDragonHudLayer.h"

#include "DragonWorldStateSubsystem.h"
#include "DragonFlight.h"
#include "DragonGameMode.h"
#include "DragonStoryTypes.h"
#include "Engine/LocalPlayer.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUITune.h"
#include "UI/Hud/DragonHudHunt.h"
#include "UI/Hud/DragonHudMinimap.h"

namespace
{
	namespace Hud = DragonCore::Hud;

	Hud::Mode ToCoreMode(EDragonHudMode M)
	{
		switch (M)
		{
		case EDragonHudMode::Full: return Hud::Mode::Full;
		case EDragonHudMode::Minimal: return Hud::Mode::Minimal;
		case EDragonHudMode::Off: return Hud::Mode::Off;
		default: return Hud::Mode::Contextual;
		}
	}

	Hud::Rule ToCoreRule(EHudElementRule R)
	{
		switch (R)
		{
		case EHudElementRule::Always: return Hud::Rule::Always;
		case EHudElementRule::Never: return Hud::Rule::Never;
		default: return Hud::Rule::Auto;
		}
	}

	/** The machine's numbers (DragonHudCore.h Tuning), live from Tune.json. */
	Hud::Tuning CurrentTuning()
	{
		static FDragonTuned HoldS(TEXT("Hud.HoldS"), 0.6f);
		static FDragonTuned CalmAfterS(TEXT("Hud.CalmAfterS"), 6.f);
		static FDragonTuned CompassCalmA(TEXT("Hud.CompassCalmA"), 0.35f);
		static FDragonTuned CompassCalmOffS(TEXT("Hud.CompassCalmOffS"), 20.f);
		static FDragonTuned ObjectiveHideS(TEXT("Hud.ObjectiveHideS"), 30.f);
		static FDragonTuned ObjectiveFullS(TEXT("Objective.FullS"), 8.f);
		static FDragonTuned GlanceS(TEXT("Hud.GlanceS"), 4.f);
		static FDragonTuned FullFloor(TEXT("Hud.FullFloor"), 0.85f);
		Hud::Tuning T;
		// The context fade IS the HudIn/HudOut motion pair (SYS_UI §1.5): one source for both.
		T.FadeInS = FDragonUIStyle::Motion(EDragonMotion::HudIn);
		T.FadeOutS = FDragonUIStyle::Motion(EDragonMotion::HudOut);
		T.HoldS = HoldS.Get();
		T.CalmAfterS = CalmAfterS.Get();
		T.CompassCalmAlpha = CompassCalmA.Get();
		T.CompassCalmOffS = CompassCalmOffS.Get();
		T.ObjectiveHideS = ObjectiveHideS.Get();
		T.ObjectiveFullS = ObjectiveFullS.Get();
		T.GlanceS = GlanceS.Get();
		T.FullModeFloor = FullFloor.Get();
		return T;
	}
}

float FHudCtx::Alpha(EHudElement E) const
{
	if (!Presence || E >= EHudElement::Count) return 1.f;
	return (float)Presence->Alpha((Hud::Element)(uint8)E);
}

void SDragonHudLayer::Construct(const FArguments& InArgs)
{
	Owner = InArgs._Owner;
	SetVisibility(EVisibility::HitTestInvisible);
	// The HUD changes every frame (heading, numbers, fades): volatile, so a global-invalidation
	// root repaints it each frame without invalidating any layout around it.
	ForceVolatile(true);

	// Paint order, bottom to top (header comment). The flag says which survive a hidden HUD: the
	// cinema layer the canvas HUD drew even with the display off (DrawCinema), plus the report notice.
	// M2: three more flags per module. Captive: still drawn while he is taken. Always: drawn whatever
	// the HUD mode (outside a scene). Dim: a general flight module that steps back while pinned.
	enum : uint8 { Cin = 1, Cap = 2, Alw = 4, Dim = 8, Top = 16 };
	auto Add = [this](FDragonHudModule* M, uint8 Flags)
	{
		Modules.Add(TUniquePtr<FDragonHudModule>(M));
		CinemaModule.Add((Flags & Cin) != 0);
		CaptiveModule.Add((Flags & Cap) != 0);
		AlwaysModule.Add((Flags & Alw) != 0);
		PinDimModule.Add((Flags & Dim) != 0);
		TopBandModule.Add((Flags & Top) != 0);
	};
	Add(new FHudBands(), Dim);
	Add(new FHudHuntMarks(), Cap);
	Add(new FHudMarkers(), Dim);
	Add(new FHudReticle(), Dim);
	Add(new FHudThreatRing(), Alw);
	Add(new FHudStamina(), Dim);
	Add(new FHudCompass(), Dim | Top);
	Add(new FHudRegion(), Dim | Top);
	Add(new FHudClock(), Dim | Top);
	Add(new FHudMinimap(), Dim | Top);   // M3: Mór's chart in the corner (hidden unless the setting is on)
	Add(new FHudObjective(), Dim);
	Add(new FHudInstruments(), Dim);
	Add(new FHudCondition(), Dim);
	Add(new FHudBindCords(), 0);
	Add(new FHudExposure(), Cap);
	Add(new FHudToasts(), Dim);
	{
		FHudBanners* B = new FHudBanners();
		BannersModule = B;
		Add(B, Dim);
	}
	Add(new FHudStruggle(), Cap | Alw);
	Add(new FHudPrompts(), Cap);
	Add(new FHudSubtitles(), Cin | Cap);
	Add(new FHudLetterbox(), Cin | Cap);
	Add(new FHudSaveKnot(), Cin);
	Add(new FHudNotice(), Cin);

	Presence.Reset();
	Presence.SetTuning(CurrentTuning());
	Manoeuvre.Reset();
	GeneralShown.Value = 0.f;
	UE_LOG(LogDragon, Log, TEXT("[UI] hud layer: %d modules"), Modules.Num());
}

bool SDragonHudLayer::IsAnimating() const
{
	for (const TUniquePtr<FDragonHudModule>& M : Modules)
		if (M && M->IsAnimating()) return true;
	for (int32 i = 0; i < Hud::NumElements; ++i)
	{
		const Hud::Element E = (Hud::Element)i;
		if (FMath::Abs(Presence.Alpha(E) - Presence.Target(E)) > 0.01) return true;
	}
	return GeneralShown.Value > 0.01f && GeneralShown.Value < 0.99f;
}

FHudCtx SDragonHudLayer::MakeCtx(const FVector2D& Size, double Now, float Dt) const
{
	FHudCtx Ctx;
	const UDragonUISubsystem* UI = Owner.Get();
	Ctx.Frame = UI ? &UI->GetHudFrame() : nullptr;
	Ctx.Presence = &Presence;
	Ctx.Settings = &FDragonUISettings::Get();
	Ctx.WorldContext = UI;
	Ctx.Size = Size;
	Ctx.Now = Now;
	Ctx.Dt = Dt;
	Ctx.ArrivalCover = BannersModule ? BannersModule->ArrivalAlpha(Now) : 0.f;

	// The safe box (SYS_UI §5.1): 64 px sides and 44 px top/bottom at 100 %. The setting shrinks the
	// HUD toward the centre (85 % keeps it inside 85 % of the screen, the TV overscan meaning), so
	// at 100 % it is exactly today's layout. Ultrawide "16:9" first clamps to a centred 16:9 box.
	const FDragonUISettings& S = *Ctx.Settings;
	const float W = (float)Size.X, H = (float)Size.Y;
	float L = 0.f, R = W;
	if (S.Ultrawide == EDragonUltrawide::Clamp16x9 && W > H * 16.f / 9.f + 1.f)
	{
		const float W169 = H * 16.f / 9.f;
		L = (W - W169) * 0.5f;
		R = L + W169;
	}
	const float Area = FMath::Clamp(S.SafeArea, 0.5f, 1.f);
	const float InsetX = 64.f + (R - L) * (1.f - Area) * 0.5f;
	const float InsetY = 44.f + H * (1.f - Area) * 0.5f;
	Ctx.Safe = FSlateRect(L + InsetX, InsetY, R - InsetX, H - InsetY);
	return Ctx;
}

void SDragonHudLayer::FeedMachine(const FUiHudFrame& Frame, float Dt)
{
	const FUiFlightView& Fl = Frame.Flight;
	static FDragonTuned StaminaHideAfter(TEXT("Stamina.HideAfterS"), 1.2f);

	// Manoeuvring (SYS_UI §5.2): speed change, low AGL, knife edge or roll, stamina use, mode change.
	const bool bStaminaDraining = Fl.bValid && Fl.Stamina01 < LastStamina01 - 1e-4f;
	if (Fl.bValid)
		Manoeuvre.Tick(Dt, Fl.SpeedMS, Fl.AglM, Fl.bGrounded, Fl.bKnifeOrRoll, bStaminaDraining, Fl.bModeChanged);
	if (Fl.bValid && Fl.Stamina01 < 0.999f) StaminaFullAt = NowS;
	LastStamina01 = Fl.bValid ? Fl.Stamina01 : 1.f;

	Hud::Inputs In;
	In.bCutscene = Frame.Cinema.bScene;
	In.bBound = Frame.Hunt.bBound;            // M2: the hunt (FDragonHudHuntModel)
	In.bHunted = Frame.Hunt.bHunted;
	In.bNearPeople = Frame.Hunt.bNearPeople;
	In.bAiming = Fl.bValid && Fl.bAiming;
	In.bManoeuvring = Fl.bValid && Manoeuvre.IsActive();
	In.bGrounded = Fl.bValid && Fl.bGrounded;
	const FDragonObjective& O = Frame.Objective.Objective;
	In.bHasObjective = O.IsVisible();
	In.bObjectiveChanged = In.bHasObjective && O.Serial != LastObjectiveSerial;
	LastObjectiveSerial = O.Serial;
	In.bNearObjective = In.bHasObjective && Frame.Objective.DistanceM >= 0.f && Frame.Objective.DistanceM < 1000.f;
	In.bGlance = Frame.bGlance;
	In.bConditionNominal = Frame.Condition.IsNominal();
	In.bSparkLow = Fl.bValid && (Fl.Shots < Fl.MaxShots || Fl.ShotRecharge01 > 0.f);
	// The arc stays HideAfterS past the refill (SYS_UI §5.7), then the machine's own fade takes it.
	In.bStaminaUsed = Fl.bValid && NowS - StaminaFullAt < StaminaHideAfter.Get();

	const FDragonUISettings& S = FDragonUISettings::Get();
	// F6 (and the old "Show the flight display" toggle) is the Off mode: prompts and subtitles stay.
	// M5: the Prologue wakes him with no HUD (STORY_BIBLE §8: "There is no HUD" until the wings open): the story's
	// world flag hud.hidden is the Off mode while it is set (prompts and subtitles stay, as for F6).
	const UDragonUISubsystem* HudUI = Owner.Get();
	const UDragonWorldStateSubsystem* WSH = HudUI ? UDragonWorldStateSubsystem::Get(HudUI) : nullptr;
	const bool bStoryHidden = WSH && WSH->GetFlag(TEXT("hud.hidden")) != 0;
	const Hud::Mode M = (S.bShowHud && !bStoryHidden) ? ToCoreMode(S.HudMode) : Hud::Mode::Off;
	Hud::Rule Rules[Hud::NumElements];
	for (int32 i = 0; i < Hud::NumElements; ++i) Rules[i] = ToCoreRule(S.Rule((EHudElement)i));

	Presence.SetTuning(CurrentTuning());
	Presence.Tick(Dt, In, M, Rules);
}

void SDragonHudLayer::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);

	// Real time: the HUD animates while the game is paused (under the hub's scrim) and the fake
	// clock of -UiFake shots is applied by the frame, not here. A hitch must not skip a fade.
	NowS = FPlatformTime::Seconds();
	DtS = FMath::Clamp(InDeltaTime, 0.f, 0.1f);
	LastSize = FVector2D(AllottedGeometry.GetLocalSize());

	UDragonUISubsystem* UI = Owner.Get();
	if (!UI) return;
	const FUiHudFrame& Frame = UI->GetHudFrame();
	FeedMachine(Frame, DtS);

	// The canvas HUD drew nothing of the flight display while a scene played or with the photo
	// director's bShowHud off; only the cinema layer (letterbox, subtitles, skip ring, knot, fade).
	bool bShowGeneral = Frame.bValid && !Frame.Cinema.bScene;
	if (const ULocalPlayer* LP = UI->GetLocalPlayer())
		if (const ADragonPlayerController* PC = Cast<ADragonPlayerController>(LP->GetPlayerController(nullptr)))
			bShowGeneral = bShowGeneral && PC->bShowHud;
	// In at HudIn; out almost at once, as the canvas did (a cutscene cut must not show a fading HUD).
	GeneralShown.Tick(DtS, bShowGeneral ? 1.f : 0.f, FDragonUIStyle::Motion(EDragonMotion::HudIn), 0.12f);
	// Pinned or in the last struggle the top band (compass, region, clock) fades right out: the nets and
	// the men round him are the whole screen (playtest round 2).
	{
		const FUiStruggleView::EMode SM = Frame.Hunt.Struggle.Mode;
		const bool bHeld = SM == FUiStruggleView::EMode::Pinned || SM == FUiStruggleView::EMode::LastStruggle;
		TopBandShown += ((bHeld ? 0.f : 1.f) - TopBandShown) * FMath::Min(1.f, DtS * 5.f);
	}

	const FHudCtx Ctx = MakeCtx(LastSize, NowS, DtS);
	if (!Ctx.Frame) return;
	for (TUniquePtr<FDragonHudModule>& M : Modules)
		if (M) M->Tick(Ctx);
	bTicked = true;
}

int32 SDragonHudLayer::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	UDragonUISubsystem* UI = Owner.Get();
	if (!UI || !bTicked) return LayerId;
	const double T0 = FPlatformTime::Seconds();

	const float Visible = 1.f - FMath::Clamp(ScreenCover, 0.f, 1.f);
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	if (Visible > 0.003f)
	{
		const FHudCtx Ctx = MakeCtx(FVector2D(AllottedGeometry.GetLocalSize()), NowS, DtS);
		if (Ctx.Frame && Ctx.Frame->bValid)
		{
			P.PushAlpha(Visible);
			const FUiHuntView& Hv = Ctx.Frame->Hunt;
			const bool bPinned = Hv.Struggle.Mode == FUiStruggleView::EMode::Pinned;
			for (int32 i = 0; i < Modules.Num(); ++i)
			{
				// Taken: only what he can still act on. Otherwise the cinema layer always, the threat ring and
				// the struggle always outside a scene, the rest with the general fade (x0.4 while pinned).
				float A = Hv.bCaptive ? (CaptiveModule[i] ? 1.f : 0.f)
					: CinemaModule[i] ? 1.f : (AlwaysModule[i] && !Ctx.Frame->Cinema.bScene ? 1.f : GeneralShown.Value);
				if (bPinned && !Hv.bCaptive && PinDimModule[i]) A *= 0.4f;
				if (TopBandModule[i]) A *= TopBandShown;
				if (A <= 0.003f || !Modules[i]) continue;
				P.PushAlpha(A);
				Modules[i]->Paint(P, Ctx);
				P.PopAlpha();
				// Each module on its own layer: Slate batches by layer, so text of one module can never
				// be sorted under another module's shapes.
				P.NextLayer();
			}
			P.PopAlpha();
		}
	}

	UI->ReportHudPaint((FPlatformTime::Seconds() - T0) * 1000.0, P.GetElementCount());
	return FMath::Max(LayerId, P.EndLayer());
}
