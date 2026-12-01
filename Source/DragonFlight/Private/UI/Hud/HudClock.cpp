#include "UI/Hud/DragonHudModules.h"

#include "UI/DragonPainter.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

void FHudClock::Tick(const FHudCtx& Ctx)
{
	const FUiClockView& C = Ctx.F().Clock;
	// Re-formatted once a game minute (and when the 12/24 h setting flips), never in paint.
	const int32 Minute = FMath::FloorToInt(FMath::Fmod(FMath::Max(C.Hours, 0.f), 24.f) * 60.f);
	const bool bClock24 = Ctx.Settings ? Ctx.Settings->bClock24 : true;
	if (Minute != LastMinute || bClock24 != bLastClock24)
	{
		LastMinute = Minute;
		bLastClock24 = bClock24;
		ClockStr = FDragonUIFormat::Clock(C.Hours).ToString();
	}
	if (!C.Weather.ToString().Equals(WeatherStr, ESearchCase::CaseSensitive)) WeatherStr = C.Weather.ToString();
	const int64 Day = (C.bSaga && C.Day > 0) ? C.Day : 0;
	if (Day != LastDay)
	{
		LastDay = Day;
		DayStr = Day > 0 ? FDragonUIFormat::Day(Day).ToString() : FString();
	}
}

void FHudClock::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned RegionX(TEXT("Region.X"), 64.f);
	static FDragonTuned ClockY(TEXT("Clock.Y"), 30.f);
	static FDragonTuned ClockPx(TEXT("Clock.Px"), 30.f);
	static FDragonTuned WeatherPx(TEXT("Clock.WeatherPx"), 18.f);
	static FDragonTuned RuleW(TEXT("Clock.RuleW"), 96.f);

	const float A = Ctx.Alpha(EHudElement::Clock);
	if (A <= 0.003f || ClockStr.IsEmpty()) return;
	P.PushAlpha(A);

	// Mirrors the region block: the same inset from the right edge, the same incised rule (shorter,
	// its diamond toward the centre), so the top band reads as one composition.
	const float X = Ctx.FromRight(1920.f - RegionX.Get());
	// M3: the minimap takes the top-right corner when it is on; the clock block steps down under it.
	static FDragonTuned MinimapSize(TEXT("Minimap.Size"), 200.f);
	const float Down = Ctx.F().Minimap.bOn ? MinimapSize.Get() + 16.f : 0.f;
	const float Y = Ctx.FromTop(ClockY.Get() + Down);
	P.Digits(ClockStr, X, Y, EDragonType::Numeral, FDragonUIStyle::Color(EDragonColor::Frost), 1.f, ClockPx.Get());

	const float RuleY = Y + ClockPx.Get() * 1.15f + 3.f;
	const float L = X - RuleW.Get();
	P.Line(L, RuleY + 1.f, X, RuleY + 1.f, FDragonUIStyle::Color(EDragonColor::Shadow, 0.7f), 1.f);
	P.Line(L, RuleY, X, RuleY, FDragonUIStyle::Color(EDragonColor::BronzeDim), 1.f);
	P.Diamond(L, RuleY, 3.f, FDragonUIStyle::Color(EDragonColor::Bronze), true);

	float LineY = RuleY + 7.f;
	if (!WeatherStr.IsEmpty())
	{
		const FVector2D Sz = P.Txt(WeatherStr, X, LineY, EDragonType::H3, FDragonUIStyle::Color(EDragonColor::Bronze), 1.f, EDragonTextFx::Outline, WeatherPx.Get());
		LineY += FMath::Max((float)Sz.Y, WeatherPx.Get() * 1.2f) + 2.f;
	}
	if (!DayStr.IsEmpty())
		P.Txt(DayStr, X, LineY, EDragonType::Micro, FDragonUIStyle::Color(EDragonColor::Mist), 1.f, EDragonTextFx::Outline);

	P.PopAlpha();
}
