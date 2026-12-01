#include "UI/Hud/DragonHudModules.h"

#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISound.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/Widgets/DragonWidgetCommon.h"

namespace
{
	float ToastMax() { static FDragonTuned V(TEXT("Toast.Max"), 3.f); return V.Get(); }
	constexpr float RowH = 72.f;      // two lines (H3 18 + Small 15) and air between toasts
	constexpr float ColMinW = 336.f;  // the column: measured line + 48, clamped (round 2, item 10)
	constexpr float ColMaxW = 420.f;
	constexpr float TextIn = 32.f;    // the words start after the kind's knot
	constexpr float WashA = 0.42f;

	/** S cut to MaxW with an ellipsis (binary search on the length; toasts are short). */
	FString FitWidth(const FString& S, EDragonType Type, float Px, float MaxW)
	{
		if (S.IsEmpty() || DragonWidgets::Measure(S, Type, Px).X <= MaxW) return S;
		int32 Lo = 0, Hi = S.Len();
		while (Lo < Hi)
		{
			const int32 Mid = (Lo + Hi + 1) / 2;
			if (DragonWidgets::Measure(S.Left(Mid).TrimEnd() + TEXT("\u2026"), Type, Px).X <= MaxW) Lo = Mid;
			else Hi = Mid - 1;
		}
		return S.Left(Lo).TrimEnd() + TEXT("\u2026");
	}

	/** The left knot's colour by kind (SYS_UI §5.10). */
	EDragonColor KindColor(FName Kind)
	{
		static const FName Discovery(TEXT("discovery")), Wildlife(TEXT("wildlife")), Lore(TEXT("lore")),
			Condition(TEXT("condition")), Freed(TEXT("freed")), Hint(TEXT("hint"));
		if (Kind == Discovery || Kind == Lore) return EDragonColor::Woad;
		if (Kind == Wildlife || Kind == Freed) return EDragonColor::Moss;
		if (Kind == Condition) return EDragonColor::Madder;
		if (Kind == Hint) return EDragonColor::Mist;
		return EDragonColor::Bronze;     // saga, folk, hoard, anything new
	}

	/** Which toasts show: the newest Toast.Max (the array is newest last). */
	int32 FirstVisible(const TArray<FUiToastView>& Ts)
	{
		return FMath::Max(0, Ts.Num() - FMath::Max(1, FMath::RoundToInt(ToastMax())));
	}
}

void FHudToasts::Tick(const FHudCtx& Ctx)
{
	const TArray<FUiToastView>& Ts = Ctx.F().Toasts;
	const int32 First = FirstVisible(Ts);
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float Ease = 1.f - FMath::Exp(-12.f * Ctx.Dt);
	for (int32 i = First; i < Ts.Num(); ++i)
	{
		const FUiToastView& T = Ts[i];
		// Newest on top; older ones step down. The column closes up smoothly when one leaves.
		const float Target = (Ts.Num() - 1 - i) * RowH;
		if (!BornAt.Contains(T.Id))
		{
			BornAt.Add(T.Id, Ctx.Now);
			SlotY.Add(T.Id, Target);
			static const FName Discovery(TEXT("discovery"));
			if (Ctx.WorldContext) DragonUISfx::Play(Ctx.WorldContext, T.Kind == Discovery ? EUiSfx::Discovery : EUiSfx::Toast);
		}
		float& Y = SlotY.FindOrAdd(T.Id);
		Y = bReduced ? Target : Y + (Target - Y) * Ease;
		{
			// Line 2 is fitted once per change, here, not measured in Paint every frame.
			const FString L2 = T.Line2.ToString();
			FString& Src = Line2Src.FindOrAdd(T.Id);
			if (!Line2Fit.Contains(T.Id) || !Src.Equals(L2, ESearchCase::CaseSensitive))
			{
				Src = L2;
				Line2Fit.Add(T.Id, FitWidth(L2, EDragonType::Small, 15.f, ColMaxW - TextIn - 48.f));
			}
		}
		if (T.Count > 1)
		{
			// "xN" with a multiplication sign, re-formatted only when the count changes.
			FString& C = CountStr.FindOrAdd(T.Id);
			if (C.Len() < 2 || FCString::Atoi(*C + 1) != T.Count) C = FString::Printf(TEXT("\u00D7%d"), T.Count);
		}
	}
	// Forget toasts that have gone (their slot, their count).
	Gone.Reset();
	for (const TPair<uint32, double>& B : BornAt)
		if (!Ts.ContainsByPredicate([&](const FUiToastView& T) { return T.Id == B.Key; })) Gone.Add(B.Key);
	for (const uint32 Id : Gone)
	{
		BornAt.Remove(Id);
		SlotY.Remove(Id);
		CountStr.Remove(Id);
		Line2Src.Remove(Id);
		Line2Fit.Remove(Id);
	}
}

bool FHudToasts::IsAnimating() const
{
	const double Now = DragonUINow();
	for (const TPair<uint32, double>& B : BornAt)
		if (Now - B.Value < FDragonUIStyle::Motion(EDragonMotion::Small)) return true;
	return false;
}

void FHudToasts::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned ToastY(TEXT("Toast.Y"), 230.f);
	static FDragonTuned SlidePx(TEXT("Toast.SlidePx"), 24.f);

	const TArray<FUiToastView>& Ts = Ctx.F().Toasts;
	const float A = Ctx.Alpha(EHudElement::Toasts);
	if (A <= 0.003f || Ts.Num() == 0) return;
	P.PushAlpha(A);

	// The column hangs from the right safe edge (64 px), as wide as its longest line + 48 within
	// 336-420, so 150 % text widens it instead of running into the screen edge (round 2, item 10).
	const float Y0 = Ctx.FromTop(ToastY.Get());
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float InS = FDragonUIStyle::Motion(EDragonMotion::Small);
	const int32 First = FirstVisible(Ts);
	float LineW = 0.f, StackA = 0.f, Bottom = Y0;
	for (int32 i = First; i < Ts.Num(); ++i)
	{
		const FUiToastView& T = Ts[i];
		float L1W = (float)P.Measure(T.Line1.ToString(), EDragonType::H3, 18.f).X;
		if (T.Count > 1)
			if (const FString* C = CountStr.Find(T.Id)) L1W += 8.f + P.DigitsWidth(*C, EDragonType::Numeral, 16.f);
		LineW = FMath::Max(LineW, L1W);
		if (const FString* L2 = Line2Fit.Find(T.Id)) LineW = FMath::Max(LineW, (float)P.Measure(*L2, EDragonType::Small, 15.f).X);
		const double* Born = BornAt.Find(T.Id);
		const float In = DragonEase::Out(Born ? (float)((Ctx.Now - *Born) / FMath::Max(InS, 1e-3f)) : 1.f);
		const float Out = FMath::Clamp((T.Duration - T.Age) / 0.4f, 0.f, 1.f);
		StackA = FMath::Max(StackA, In * Out);
		const float* Slot = SlotY.Find(T.Id);
		Bottom = FMath::Max(Bottom, Y0 + (Slot ? *Slot : 0.f) + RowH - 14.f);
	}
	const float W = FMath::Clamp(TextIn + LineW + 48.f, ColMinW, ColMaxW);
	const float X0 = Ctx.FromRight(1856.f) - W;   // the right safe edge (64 px in at 1920)

	// ONE continuous wash behind the whole stack (three hard-edged slabs read as grey boxes: round 2,
	// item 10): 0.42, feathered 48 px in from the left, 80 px out to the right and 16 px at the top
	// and bottom (the vertical feathers as thin strips: Slate gradients run along one axis only).
	if (StackA > 0.003f)
	{
		P.PushAlpha(StackA);
		const float BX = X0 - 18.f, BW = W + 18.f + 40.f;
		const float Top = Y0 - 8.f;
		const float Feather = 16.f;
		const FLinearColor Clear(0.f, 0.f, 0.f, 0.f);
		auto Strip = [&](float SY, float SH, float StripA)
		{
			const FLinearColor Wash(0.f, 0.f, 0.f, StripA);
			P.RectH(BX, SY, 48.f, SH, Clear, Wash);
			P.Rect(BX + 48.f, SY, BW - 128.f, SH, Wash);
			P.RectH(BX + BW - 80.f, SY, 80.f, SH, Wash, Clear);
		};
		constexpr int32 NF = 6;
		const float StepH = Feather / NF;
		for (int32 k = 0; k < NF; ++k)
		{
			const float FeatherA = WashA * DragonEase::Out((k + 0.5f) / NF);
			Strip(Top + k * StepH, StepH, FeatherA);
			Strip(Bottom + Feather - (k + 1) * StepH, StepH, FeatherA);
		}
		Strip(Top + Feather, FMath::Max(0.f, Bottom - Top - Feather), WashA);
		P.PopAlpha();
	}

	for (int32 i = First; i < Ts.Num(); ++i)
	{
		const FUiToastView& T = Ts[i];
		const double* Born = BornAt.Find(T.Id);
		const float* Slot = SlotY.Find(T.Id);
		// In: from +24 px over 200 ms. Out: fade over the last 400 ms of its time.
		const float In = DragonEase::Out(Born ? (float)((Ctx.Now - *Born) / FMath::Max(InS, 1e-3f)) : 1.f);
		const float Out = FMath::Clamp((T.Duration - T.Age) / 0.4f, 0.f, 1.f);
		const float TA = In * Out;
		if (TA <= 0.003f) continue;
		const float X = X0 + (bReduced ? 0.f : SlidePx.Get() * (1.f - In));
		const float Y = Y0 + (Slot ? *Slot : 0.f);
		P.PushAlpha(TA);

		// Each toast's only mark on the shared wash: a 2 px bar in the kind's colour at the left.
		const FLinearColor KindC = FDragonUIStyle::Color(KindColor(T.Kind));
		P.Rect(X - 4.f, Y - 1.f, 2.f, RowH - 30.f, KindC);

		P.Knot(X + 15.f, Y + 12.f, 18.f, KindC);
		const FVector2D L1 = P.Txt(T.Line1.ToString(), X + TextIn, Y, EDragonType::H3, FDragonUIStyle::Color(EDragonColor::Frost), 0.f, EDragonTextFx::Outline, 18.f);
		if (T.Count > 1)
			if (const FString* C = CountStr.Find(T.Id))
				P.Digits(*C, X + 32.f + (float)L1.X + 8.f, Y + 2.f, EDragonType::Numeral, FDragonUIStyle::Color(EDragonColor::Bronze), 0.f, 16.f);
		if (const FString* L2 = Line2Fit.Find(T.Id))
			P.Txt(*L2, X + 32.f, Y + FMath::Max((float)L1.Y, 22.f) + 2.f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist), 0.f, EDragonTextFx::Outline, 15.f);
		P.PopAlpha();
	}
	P.PopAlpha();
}
