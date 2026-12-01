#include "UI/Hud/DragonHudHunt.h"

#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/Hud/DragonHudModules.h"

// SYS_UI §6.1: the almond eye over each person within 480 m. The SHAPE says the state (dot, outline
// with a filling iris, half lid with a sweeping arc, spiked open eye, eye with a line, closed eye with
// circling diamonds), so the marks read in every colour-blind mode; Amber/Madder/Mist only agree.

namespace
{
	constexpr float PopS = 0.18f;           // the alert pop 1.25 -> 1
	constexpr float FadeInS = 0.18f;

	/** Half the eye's height as a share of its width: a long Pictish almond, not a round eye. */
	constexpr float EyeH = 0.30f;

	FLinearColor MarkColor(EUiHuntMark Shape, float A)
	{
		switch (Shape)
		{
		case EUiHuntMark::Suspicious:
		case EUiHuntMark::Searching: return FDragonUIStyle::Color(EDragonColor::Amber, A);
		case EUiHuntMark::Alert:
		case EUiHuntMark::WindingUp: return FDragonUIStyle::Color(EDragonColor::Madder, A);
		default: return FDragonUIStyle::Color(EDragonColor::Mist, A);
		}
	}

	/**
	 * The almond outline: the lower lid, then the upper lid lifted by Open01 (1 open, 0.35 half-lidded),
	 * ending in a short flick at the outer corner (the carved-stone eye, our own mark). Drawn twice: a
	 * dark halo under the line, so it holds over snow, sky and sea alike.
	 */
	void Almond(FDragonPainter& P, float CX, float CY, float W, float Open01, const FLinearColor& C, float Thick)
	{
		constexpr int32 N = 9;
		const float HW = W * 0.5f, HH = W * EyeH;
		FVector2D Lower[N], Upper[N + 1];
		for (int32 i = 0; i < N; ++i)
		{
			const float T = i / (float)(N - 1);
			const float X = CX - HW + W * T;
			const float S = FMath::Sin(T * UE_PI);
			Lower[i] = FVector2D(X, CY + HH * S);
			Upper[i] = FVector2D(X, CY - HH * Open01 * S);
		}
		Upper[N] = FVector2D(CX + HW + W * 0.12f, CY - W * 0.09f);
		const FLinearColor Halo = FDragonUIStyle::Color(EDragonColor::Shadow, C.A * 1.3f);
		P.Lines(TArrayView<const FVector2D>(Lower, N), Halo, Thick + 2.f);
		P.Lines(TArrayView<const FVector2D>(Upper, N + 1), Halo, Thick + 2.f);
		P.Lines(TArrayView<const FVector2D>(Lower, N), C, Thick);
		P.Lines(TArrayView<const FVector2D>(Upper, N + 1), C, Thick);
	}

	/** The iris, filled bottom-up to Fill01 (Suspicious: awareness), with its outline. */
	void Iris(FDragonPainter& P, float CX, float CY, float R, float Fill01, const FLinearColor& C)
	{
		P.Ring(CX, CY, R, C, 1.2f);
		const float F = FMath::Clamp(Fill01, 0.f, 1.f);
		if (F <= 0.02f) return;
		if (F >= 0.98f)
		{
			P.Disc(CX, CY, R, C, 16);
			return;
		}
		P.PushClip(FSlateRect(CX - R - 1.f, CY + R - 2.f * R * F, CX + R + 1.f, CY + R + 1.f));
		P.Disc(CX, CY, R, C, 16);
		P.PopClip();
	}

	/** Closed: the lid as a downward curve with three lashes. Knocked down, unhurt, breathing. */
	void ClosedEye(FDragonPainter& P, float CX, float CY, float W, const FLinearColor& C, float Thick)
	{
		constexpr int32 N = 9;
		const float HW = W * 0.5f, Sag = W * 0.14f;
		FVector2D Lid[N];
		for (int32 i = 0; i < N; ++i)
		{
			const float T = i / (float)(N - 1);
			Lid[i] = FVector2D(CX - HW + W * T, CY + Sag * FMath::Sin(T * UE_PI));
		}
		const FLinearColor Halo = FDragonUIStyle::Color(EDragonColor::Shadow, C.A * 1.3f);
		P.Lines(TArrayView<const FVector2D>(Lid, N), Halo, Thick + 2.f);
		P.Lines(TArrayView<const FVector2D>(Lid, N), C, Thick);
		for (int32 k = -1; k <= 1; ++k)
		{
			const float X = CX + k * W * 0.22f;
			const float Y = CY + Sag * FMath::Sin((0.5f + k * 0.22f) * UE_PI);
			P.Line(X, Y, X + k * W * 0.05f, Y + W * 0.13f, C, Thick * 0.8f);
		}
	}

	/** Square-wave flash; Reduce Flashes holds it steady at 0.8. */
	float Flash(double Now, float Hz, bool bReduceFlashes)
	{
		if (bReduceFlashes) return 0.8f;
		return FMath::Fmod((float)(Now * Hz), 1.f) < 0.5f ? 1.f : 0.35f;
	}
}

void FHudHuntMarks::Tick(const FHudCtx& Ctx)
{
	const FUiHuntView& H = Ctx.F().Hunt;
	for (const FUiHuntMark& M : H.Marks)
	{
		float& S = Shown.FindOrAdd(M.Id);
		S = FMath::Min(1.f, S + Ctx.Dt / FadeInS);
		const bool bAlert = M.Shape == EUiHuntMark::Alert || M.Shape == EUiHuntMark::WindingUp;
		if (bAlert)
		{
			if (!AlertSince.Contains(M.Id)) AlertSince.Add(M.Id, Ctx.Now);
		}
		else AlertSince.Remove(M.Id);
	}

	// Gone people lose their state (a mark that returns fades in and pops again). At most 24 marks:
	// a linear look-up per entry is cheaper than a set, and allocates nothing.
	auto Present = [&H](uint32 Id)
	{
		for (const FUiHuntMark& M : H.Marks) if (M.Id == Id) return true;
		return false;
	};
	for (auto It = Shown.CreateIterator(); It; ++It) if (!Present(It.Key())) It.RemoveCurrent();
	for (auto It = AlertSince.CreateIterator(); It; ++It) if (!Present(It.Key())) It.RemoveCurrent();
}

bool FHudHuntMarks::IsAnimating() const
{
	for (const TPair<uint32, float>& S : Shown) if (S.Value < 1.f) return true;
	const double Now = DragonUINow();
	for (const TPair<uint32, double>& A : AlertSince) if (Now - A.Value < PopS) return true;
	return false;
}

void FHudHuntMarks::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned Thick(TEXT("Hunt.MarkThick"), 1.6f);
	static FDragonTuned FaintPx(TEXT("Hunt.MarkFaintPx"), 6.f);
	static FDragonTuned LineThick(TEXT("Hunt.WindLineThick"), 1.5f);

	const FUiHudFrame& F = Ctx.F();
	const FUiHuntView& H = F.Hunt;
	if (!H.bActive || H.Marks.Num() == 0) return;
	// IMPL_M2 §6: the markers' presence, raised to full while hunted (and in the cage: the guard's eye).
	float A = Ctx.Alpha(EHudElement::Markers);
	if (H.bHunted || H.bCaptive) A = 1.f;
	if (A <= 0.003f) return;
	P.PushAlpha(A);

	// The model projected into the frame's view size; the layer's own size is the same in practice.
	const FVector2D Scale(F.ViewSize.X > 1.0 ? Ctx.Size.X / F.ViewSize.X : 1.0, F.ViewSize.Y > 1.0 ? Ctx.Size.Y / F.ViewSize.Y : 1.0);
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const bool bNoFlash = Ctx.Settings && Ctx.Settings->bReduceFlashes;
	const float T = Thick.Get();

	// Far first, so the nearest (the ones that matter) sit on top.
	for (int32 i = H.Marks.Num() - 1; i >= 0; --i)
	{
		const FUiHuntMark& M = H.Marks[i];
		if (!M.bOnScreen) continue;
		const float* S = Shown.Find(M.Id);
		const float MA = (S ? *S : 0.f) * (M.bOccluded ? 0.35f : 1.f);
		if (MA <= 0.01f) continue;
		const FVector2D Pos = M.ScreenPos * Scale;
		const float W = FMath::Max(M.SizePx, 8.f);
		const FLinearColor C = MarkColor(M.Shape, MA);

		// The stem down to his head (the eye floats clear of him), and the count of a merged eye.
		if (M.Shape != EUiHuntMark::Faint)
		{
			const FVector2D Head = M.StemFrom * Scale;
			const float Y0 = (float)Pos.Y + W * EyeH + 1.f;
			if (Head.Y > Y0)
			{
				P.Line(Head.X, Y0, Head.X, Head.Y, FDragonUIStyle::Color(EDragonColor::Shadow, MA), 3.f);
				P.Line(Head.X, Y0, Head.X, Head.Y, FDragonUIStyle::WithAlpha(C, 0.8f * MA), 1.f);
			}
			if (M.Count > 1)
				P.Txt(FString::FromInt(M.Count), Pos.X + W * 0.62f, Pos.Y - W * 0.55f, EDragonType::Small, C, 0.f, EDragonTextFx::Outline);
		}

		switch (M.Shape)
		{
		case EUiHuntMark::Faint:
		{
			// Calm, on foot within 60 m: a dot, just enough to say "someone is there".
			const float R = FaintPx.Get() * 0.5f;
			P.Disc(Pos.X, Pos.Y, R + 1.f, FDragonUIStyle::Color(EDragonColor::Shadow, MA), 10);
			P.Disc(Pos.X, Pos.Y, R, FDragonUIStyle::Color(EDragonColor::Mist, 0.8f * MA), 10);
			break;
		}
		case EUiHuntMark::Suspicious:
		{
			Almond(P, Pos.X, Pos.Y, W, 1.f, C, T);
			Iris(P, Pos.X, Pos.Y, W * 0.17f, M.Aware01, C);
			break;
		}
		case EUiHuntMark::Searching:
		{
			// Half-lidded, the lid drawn straight across; the arc above sweeps +-40 deg at 0.8 Hz.
			Almond(P, Pos.X, Pos.Y, W, 0.35f, C, T);
			const float HH = W * EyeH * 0.35f;
			P.Line(Pos.X - W * 0.38f, Pos.Y - HH, Pos.X + W * 0.38f, Pos.Y - HH, C, T);
			Iris(P, Pos.X, Pos.Y + W * 0.04f, W * 0.13f, 1.f, C);
			const float Sweep = bReduced ? 0.f : FMath::DegreesToRadians(40.f) * FMath::Sin((float)Ctx.Now * 2.f * UE_PI * 0.8f);
			const float Mid = -UE_HALF_PI + Sweep, Half = FMath::DegreesToRadians(22.f);
			const float R = W * 0.62f;
			P.Arc(Pos.X, Pos.Y + W * 0.1f, R, Mid - Half, Mid + Half, FDragonUIStyle::Color(EDragonColor::Shadow, MA), T + 2.f, 8);
			P.Arc(Pos.X, Pos.Y + W * 0.1f, R, Mid - Half, Mid + Half, C, T, 8);
			break;
		}
		case EUiHuntMark::Alert:
		case EUiHuntMark::WindingUp:
		{
			// Pops in at 1.25 then pulses at 2 Hz (scale stays within 1.04: SYS_UI §1.5).
			const double* Since = AlertSince.Find(M.Id);
			const float Age = Since ? (float)(Ctx.Now - *Since) : 1.f;
			float K = 1.f;
			if (!bReduced)
			{
				K = Age < PopS ? FMath::Lerp(1.25f, 1.f, DragonEase::Out(Age / PopS))
					: 1.f + 0.04f * (0.5f + 0.5f * FMath::Sin((float)Ctx.Now * 2.f * UE_PI * 2.f));
			}
			float LA = 1.f;
			if (M.Shape == EUiHuntMark::WindingUp)
			{
				// The swing's tell: the line flashes at 2 Hz, then 6 Hz in the last 0.4 s of the 0.8 s swing.
				LA = Flash(Ctx.Now, M.WindUp01 >= 0.5f ? 6.f : 2.f, bNoFlash);
				const FVector2D To = M.LineTo * Scale;
				FVector2D D = To - Pos;
				const float Len = (float)D.Size();
				if (Len > W)
				{
					D /= Len;
					const FVector2D From = Pos + D * (W * 0.7f);
					P.Line(From.X, From.Y, To.X, To.Y, FDragonUIStyle::Color(EDragonColor::Shadow, MA * LA), LineThick.Get() + 2.f);
					P.Line(From.X, From.Y, To.X, To.Y, FDragonUIStyle::Color(EDragonColor::Madder, MA * LA), LineThick.Get());
				}
			}
			const float EW = W * K;
			Almond(P, Pos.X, Pos.Y, EW, 1.f, C, T);
			Iris(P, Pos.X, Pos.Y, EW * 0.17f, 1.f, C);
			// Six spikes outward (the "!" of the old marks, shaped so it reads without colour).
			for (int32 k = 0; k < 6; ++k)
			{
				const float Ang = -UE_HALF_PI + k * (UE_PI / 3.f);
				const FVector2D Dir(FMath::Cos(Ang), FMath::Sin(Ang) * 0.8f);
				const FVector2D A0 = Pos + Dir * (EW * 0.62f), A1 = Pos + Dir * (EW * 0.84f);
				P.Line(A0.X, A0.Y, A1.X, A1.Y, FDragonUIStyle::Color(EDragonColor::Shadow, MA), T + 2.f);
				P.Line(A0.X, A0.Y, A1.X, A1.Y, C, T);
			}
			break;
		}
		case EUiHuntMark::Down:
		{
			// Knocked flat, unhurt (STORY_BIBLE §2.1): a closed eye breathing at 0.5 Hz, three small
			// diamonds circling once per 6 s (the slowest spin the motion rules allow).
			const float B = bReduced ? 1.f : DragonEase::Breathe(Ctx.Now, 2.f);
			const FLinearColor Cb = FDragonUIStyle::WithAlpha(C, FMath::Lerp(0.6f, 1.f, B));
			ClosedEye(P, Pos.X, Pos.Y, W, Cb, T);
			const float Turn = bReduced ? 0.f : (float)FMath::Fmod(Ctx.Now / 6.0, 1.0) * 2.f * UE_PI;
			for (int32 k = 0; k < 3; ++k)
			{
				const float Ang = Turn + k * (2.f * UE_PI / 3.f);
				const float DX = Pos.X + FMath::Cos(Ang) * W * 0.62f;
				const float DY = Pos.Y - W * 0.18f + FMath::Sin(Ang) * W * 0.22f;
				P.Diamond(DX, DY, FMath::Max(2.f, W * 0.07f), Cb, true);
			}
			break;
		}
		default: break;
		}
	}
	P.PopAlpha();
}
