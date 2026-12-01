#include "UI/Screens/SDragonVeil.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonPainter.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Engine/GameViewportClient.h"
#include "GameFramework/Actor.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"
#include "Framework/Application/SlateApplication.h"
#include "Fonts/FontMeasure.h"
#include "Rendering/SlateRenderer.h"
#include "HAL/PlatformTime.h"

// The in-game "loading": Night falls, the work happens in the dark, the world settles while the
// place card shows, and the night lifts. Everything runs on real time: the veil often starts over
// a paused hub, and the fades must not stop with the world.

namespace
{
	constexpr float FadeInS = 0.45f;
	constexpr float FadeOutS = 0.70f;
	constexpr float CardMinS = 1.8f;           // the place card is never a flicker
	constexpr float NearIslandM = 4000.f;      // beyond this the card names the open sea

	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }

	float Measure(const FString& S, const FSlateFontInfo& Font)
	{
		if (S.IsEmpty() || !FSlateApplication::IsInitialized()) return 0.f;
		return (float)FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(S, Font).X;
	}
}

void SDragonVeil::Construct(const FArguments& InArgs)
{
	Job = InArgs._Job;
	Seed = (int32)(FPlatformTime::Cycles() & 0x7fff);
	Proverb = FDragonUIData::Proverb(Seed);
	SetCanTick(true);
	ForceVolatile(true);
}

UWorld* SDragonVeil::GetGameWorld() const
{
	return (GEngine && GEngine->GameViewport) ? GEngine->GameViewport->GetWorld() : nullptr;
}

void SDragonVeil::Enter(EPhase Next)
{
	Phase = Next;
	PhaseAt = DragonUINow();
}

void SDragonVeil::Begin()
{
	bBegun = true;
	Enter(EPhase::FadeIn);
	// The veil owns the keys while it is up: whatever screen is under it must not hear them.
	if (FSlateApplication::IsInitialized()) FSlateApplication::Get().SetAllUserFocus(SharedThis(this), EFocusCause::SetDirectly);
	// The dragon stops where he is for the whole veil (SYS_UI §3.2), and flies on as the night lifts.
	if (UWorld* World = GetGameWorld())
	{
		if (APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0))
		{
			FrozenPawn = Pawn;
			SavedDilation = Pawn->CustomTimeDilation;
			Pawn->CustomTimeDilation = 0.f;
		}
	}
}

void SDragonVeil::ReleasePawn()
{
	if (AActor* Pawn = FrozenPawn.Get()) Pawn->CustomTimeDilation = SavedDilation > 0.f ? SavedDilation : 1.f;
	FrozenPawn.Reset();
}

void SDragonVeil::RunWork()
{
	UWorld* World = GetGameWorld();
	UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
	// A veil from the hub starts over a paused world, and a paused world neither streams nor grows
	// its scatter, so the wait below would only time out. The subsystem re-decides the pause from
	// Job.After when the veil opens it.
	if (World && World->IsPaused()) UGameplayStatics::SetGamePaused(World, false);

	// The change serial, not the top screen's enum: a failed Continue rebuilds the very main menu it
	// started from (and puts its apology over it), so the enum alone would read "nothing opened".
	const uint32 SerialBefore = UI ? UI->GetChangeSerial() : 0;
	if (Job.Work)
	{
		const double T0 = DragonUINow();
		Job.Work(World);
		UE_LOG(LogDragon, Log, TEXT("[UI] veil work done in %.0f ms"), (DragonUINow() - T0) * 1000.0);
	}
	bWorkOpenedScreen = UI && UI->GetChangeSerial() != SerialBefore;

	// The pawn may have been replaced or moved by the work; freeze whoever flies now.
	if (World)
	{
		if (APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0))
		{
			if (Pawn != FrozenPawn.Get())
			{
				ReleasePawn();
				FrozenPawn = Pawn;
				SavedDilation = Pawn->CustomTimeDilation;
				Pawn->CustomTimeDilation = 0.f;
			}
		}
	}
	FindHeading(World);
}

void SDragonVeil::FindHeading(UWorld* World)
{
	Gloss = FText::GetEmpty();
	if (!Job.Heading.IsEmpty())
	{
		Heading = Job.Heading;
	}
	else if (Job.bShowRegion && World)
	{
		const APawn* Pawn = UGameplayStatics::GetPlayerPawn(World, 0);
		double DistCm = 0.0;
		const FName Isle = Pawn ? FDragonIds::IslandAt(World, Pawn->GetActorLocation(), &DistCm) : NAME_None;
		if (!Isle.IsNone() && DistCm < NearIslandM * 100.0)
		{
			Heading = FDragonIds::Display(Isle);
			Gloss = FDragonIds::Gloss(Isle);
		}
		else
		{
			Heading = Str(TEXT("ui.veil.open_sea"));
			Gloss = Str(TEXT("ui.veil.open_sea.gloss"));
		}
	}
	else
	{
		Heading = FText::GetEmpty();
	}

	// Two lines at most, measured once here rather than every paint.
	ProverbLines.Reset();
	const FSlateFontInfo Font = FDragonUIStyle::Font(EDragonType::ProseItalic, 20.f);
	TArray<FString> Words;
	Proverb.ToString().ParseIntoArrayWS(Words);
	FString Line;
	for (const FString& Word : Words)
	{
		const FString Try = Line.IsEmpty() ? Word : Line + TEXT(" ") + Word;
		if (!Line.IsEmpty() && ProverbLines.Num() == 0 && Measure(Try, Font) > 900.f)
		{
			ProverbLines.Add(Line);
			Line = Word;
		}
		else
		{
			Line = Try;
		}
	}
	if (!Line.IsEmpty()) ProverbLines.Add(Line);
}

void SDragonVeil::OpenAfter()
{
	UDragonUISubsystem* UI = UDragonUISubsystem::Get(GetGameWorld());
	if (!UI) return;
	// "Fly" after a Work that put a screen up itself (a failed load showing the menu) would throw
	// that screen away: the Work knows better.
	if (bWorkOpenedScreen && Job.After == EDragonScreen::None) return;
	UI->ResetTo(Job.After, Job.AfterArgs);
}

void SDragonVeil::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	if (!bBegun) Begin();
	const double Now = DragonUINow();
	const float T = (float)(Now - PhaseAt);

	switch (Phase)
	{
	case EPhase::FadeIn:
		Dark = DragonEase::OutCubic(T / FadeInS);
		if (T >= FadeInS)
		{
			Dark = 1.f;
			Enter(EPhase::Work);
		}
		break;

	case EPhase::Work:
		RunWork();
		WaitFrom = DragonUINow();
		Enter(EPhase::Wait);
		break;

	case EPhase::Wait:
	{
		UWorld* World = GetGameWorld();
		const bool bSettled = !Job.bWaitForWorld || FDragonUIFlow::IsWorldSettled(World, WaitFrom, Job.MinSeconds);
		if (bSettled)
		{
			Enter(EPhase::Card);
		}
		else if (T >= Job.MaxSeconds)
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] veil timeout after %.1f s; continuing"), T);
			Enter(EPhase::Card);
		}
		break;
	}

	case EPhase::Card:
		// The card has shown since the wait began; it stays at least CardMinS in all.
		if (!bHeld && (Now - WaitFrom >= CardMinS || (Heading.IsEmpty() && Now - WaitFrom >= Job.MinSeconds)))
		{
			OpenAfter();
			ReleasePawn();
			Enter(EPhase::FadeOut);
		}
		break;

	case EPhase::FadeOut:
		Dark = 1.f - DragonEase::Out(T / FadeOutS);
		if (T >= FadeOutS)
		{
			Dark = 0.f;
			Enter(EPhase::Done);
			if (Job.OnDone) Job.OnDone();
			if (UDragonUISubsystem* UI = UDragonUISubsystem::Get(GetGameWorld())) UI->OnVeilFinished();
		}
		break;

	case EPhase::Done:
		break;
	}
}

int32 SDragonVeil::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	if (Dark <= 0.f && Phase != EPhase::FadeIn) return LayerId;
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	const double Now = DragonUINow();

	P.Rect(0.f, 0.f, W, H, FDragonUIStyle::Color(EDragonColor::Night, Dark));
	P.NextLayer();

	// The card shows from the start of the wait (the place is known once the work is done) and
	// leaves with the night.
	const bool bCard = Phase == EPhase::Wait || Phase == EPhase::Card || Phase == EPhase::FadeOut;
	if (bCard)
	{
		const float Since = (float)(Now - WaitFrom);
		const float CardA = DragonEase::Out(Since / FDragonUIStyle::Motion(EDragonMotion::BannerIn)) * Dark;
		P.PushAlpha(CardA);
		const float CY = H * 0.42f;
		if (!Heading.IsEmpty())
		{
			const FVector2D Rise = DragonRise(Now, WaitFrom, 0.f);
			P.Txt(Heading.ToString(), W * 0.5f, CY - 70.f + (float)Rise.X, EDragonType::Banner, FDragonUIStyle::Color(EDragonColor::Frost), 0.5f, EDragonTextFx::None);
			// The rule draws outward from its knot once the name has landed.
			const float InkT = FDragonUIStyle::IsReducedMotion() ? 1.f : DragonEase::Out((Since - 0.25f) / FDragonUIStyle::Motion(EDragonMotion::InkDraw));
			P.RuleInk(W * 0.5f, CY - 6.f, 440.f, InkT, FDragonUIStyle::Color(EDragonColor::Bronze));
			if (!Gloss.IsEmpty())
			{
				const FVector2D GRise = DragonRise(Now, WaitFrom, 0.35f);
				P.PushAlpha((float)GRise.Y);
				P.Txt(Gloss.ToString(), W * 0.5f, CY + 36.f + (float)GRise.X, EDragonType::ProseItalic, FDragonUIStyle::Color(EDragonColor::Mist), 0.5f, EDragonTextFx::None, 22.f);
				P.PopAlpha();
			}
		}
		// The proverb, low and quiet.
		const FVector2D PRise = DragonRise(Now, WaitFrom, 0.6f);
		P.PushAlpha((float)PRise.Y);
		const float LineH = 20.f * 1.45f * FDragonUIStyle::TextScale();
		const float PY = H - 150.f - (ProverbLines.Num() - 1) * LineH;
		for (int32 i = 0; i < ProverbLines.Num(); ++i)
		{
			P.Txt(ProverbLines[i], W * 0.5f, PY + i * LineH + (float)PRise.X, EDragonType::ProseItalic, FDragonUIStyle::Color(EDragonColor::Faint), 0.5f, EDragonTextFx::None, 20.f);
		}
		P.PopAlpha();
		P.PopAlpha();
	}

	// While the work and the wait run: the knot turning in the corner (one turn per 6 s, the cap).
	if (Phase == EPhase::Work || Phase == EPhase::Wait || (Phase == EPhase::FadeIn && Dark > 0.6f))
	{
		const float Rot = FDragonUIStyle::IsReducedMotion() ? 0.f : (float)FMath::Fmod(Now * 60.0, 360.0);
		P.Knot(W - 64.f - 18.f, H - 44.f - 18.f, 30.f, FDragonUIStyle::Color(EDragonColor::Bronze, 0.7f * Dark), Rot);
	}
	return P.EndLayer();
}
