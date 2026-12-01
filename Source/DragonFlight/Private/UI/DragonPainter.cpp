#include "UI/DragonPainter.h"
#include "DragonFlight.h"
#include "UI/DragonInput.h"
#include "UI/DragonUIAssets.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISettings.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Layout/Clipping.h"
#include "Rendering/DrawElements.h"
#include "Rendering/RenderingCommon.h"
#include "Rendering/SlateResourceHandle.h"
#include "Styling/CoreStyle.h"
#include "Styling/SlateBrush.h"
#include "Textures/SlateShaderResource.h"

// The canvas HUD's drawing calls (ADragonHUD::Txt/Rect/Line/Img/Diamond/Panel), ported to Slate draw
// elements. Coordinates are local units: the DPI curve already makes the short side 1080, so every
// number that was "N * U" on the canvas is just N here.

namespace
{
	// Below this alpha an element is invisible: skipping it keeps the HUD's element count honest.
	constexpr float KMinA = 0.003f;

	// The band colour of ADragonHUD::DrawFlight (a cold near-black).
	const FLinearColor BandBase(0.f, 0.01f, 0.02f, 1.f);

	UDragonUIAssets* Assets()
	{
		// The game viewport is a valid world context for the subsystem lookup in every game run.
		const UObject* Ctx = (GEngine && GEngine->GameViewport) ? static_cast<const UObject*>(GEngine->GameViewport) : nullptr;
		return UDragonUIAssets::Get(Ctx);
	}

	/** A white texel for custom verts (Tris/Poly): the texture's resource and the UV of its centre. */
	struct FWhiteRes
	{
		FSlateResourceHandle Handle;
		FVector2f UV = FVector2f(0.5f, 0.5f);
		bool bOk = false;
	};

	const FWhiteRes& WhiteRes()
	{
		static FWhiteRes R;
		if (R.bOk) return R;
		auto TryBrush = [](const FSlateBrush* B) -> bool
		{
			if (!B) return false;
			const FSlateResourceHandle& H = B->GetRenderingResource();
			const FSlateShaderResourceProxy* P = H.IsValid() ? H.GetResourceProxy() : nullptr;
			if (!P) return false;
			R.Handle = H;
			// The brush may live in an atlas: sample the middle of its own region, never UV 0.5 of the atlas.
			R.UV = P->StartUV + P->SizeUV * 0.5f;
			R.bOk = true;
			return true;
		};
		// The style's white brush first (it may be a colour brush without a texture), then Slate's own.
		if (!TryBrush(FDragonUIStyle::White())) TryBrush(FCoreStyle::Get().GetBrush("GenericWhiteBox"));
		return R;
	}

	/** Rounded-box brushes give anti-aliased edges (the shader's SDF), which small diamonds and discs need. */
	const FSlateBrush& RoundTemplate()
	{
		static const FSlateRoundedBoxBrush B(FLinearColor::White, 0.75f);
		return B;
	}

	// --- glyph resolution ---------------------------------------------------------------------

	enum class EGlyphKind : uint8 { Cap, Cell, Box, Empty };

	struct FGlyphLook
	{
		EGlyphKind Kind = EGlyphKind::Empty;
		FDragonAtlasCell Cell;
		const FString* Label = nullptr;     // into the label cache: no string copy per frame
		FSlateFontInfo LabelFont;
		FVector2D LabelSize = FVector2D::ZeroVector;
		float W = 0.f;
		float H = 0.f;
	};

	EUiPadFamily PadFamily()
	{
		const FDragonInputPreprocessor* P = FDragonInputPreprocessor::Get();
		return P ? P->GetPadFamily() : EUiPadFamily::Xbox;
	}

	/** Atlas cell names for a pad or mouse key, most specific first (IMPL_M1C §9.6, DragonUIAssets.h). */
	int32 CellNamesFor(const FKey& Key, EUiPadFamily Family, const TCHAR* Out[3])
	{
		const bool bPs = Family == EUiPadFamily::PlayStation;
		int32 N = 0;
		auto Add = [&](const TCHAR* Name) { if (N < 3) Out[N++] = Name; };
		if (Key == EKeys::LeftMouseButton) Add(TEXT("mouse.lmb"));
		else if (Key == EKeys::RightMouseButton) Add(TEXT("mouse.rmb"));
		else if (Key == EKeys::MiddleMouseButton) Add(TEXT("mouse.mmb"));
		else if (Key == EKeys::MouseScrollUp) Add(TEXT("mouse.wheel_up"));
		else if (Key == EKeys::MouseScrollDown) Add(TEXT("mouse.wheel_down"));
		else if (Key == EKeys::MouseX || Key == EKeys::MouseY || Key == EKeys::Mouse2D) Add(TEXT("mouse.move"));
		else if (Key == EKeys::Gamepad_FaceButton_Bottom) Add(bPs ? TEXT("ps.cross") : TEXT("xbox.a"));
		else if (Key == EKeys::Gamepad_FaceButton_Right) Add(bPs ? TEXT("ps.circle") : TEXT("xbox.b"));
		else if (Key == EKeys::Gamepad_FaceButton_Left) Add(bPs ? TEXT("ps.square") : TEXT("xbox.x"));
		else if (Key == EKeys::Gamepad_FaceButton_Top) Add(bPs ? TEXT("ps.triangle") : TEXT("xbox.y"));
		else if (Key == EKeys::Gamepad_LeftShoulder) Add(bPs ? TEXT("ps.l1") : TEXT("xbox.lb"));
		else if (Key == EKeys::Gamepad_RightShoulder) Add(bPs ? TEXT("ps.r1") : TEXT("xbox.rb"));
		else if (Key == EKeys::Gamepad_LeftTrigger || Key == EKeys::Gamepad_LeftTriggerAxis) Add(bPs ? TEXT("ps.l2") : TEXT("xbox.lt"));
		else if (Key == EKeys::Gamepad_RightTrigger || Key == EKeys::Gamepad_RightTriggerAxis) Add(bPs ? TEXT("ps.r2") : TEXT("xbox.rt"));
		else if (Key == EKeys::Gamepad_Special_Left) { Add(bPs ? TEXT("ps.create") : TEXT("xbox.view")); if (bPs) Add(TEXT("ps.touchpad")); }
		else if (Key == EKeys::Gamepad_Special_Right) Add(bPs ? TEXT("ps.options") : TEXT("xbox.menu"));
		else if (Key == EKeys::Gamepad_DPad_Up) { if (bPs) Add(TEXT("ps.dpad_up")); Add(TEXT("pad.dpad_up")); }
		else if (Key == EKeys::Gamepad_DPad_Down) { if (bPs) Add(TEXT("ps.dpad_down")); Add(TEXT("pad.dpad_down")); }
		else if (Key == EKeys::Gamepad_DPad_Left) { if (bPs) Add(TEXT("ps.dpad_left")); Add(TEXT("pad.dpad_left")); }
		else if (Key == EKeys::Gamepad_DPad_Right) { if (bPs) Add(TEXT("ps.dpad_right")); Add(TEXT("pad.dpad_right")); }
		else if (Key == EKeys::Gamepad_LeftThumbstick) { Add(bPs ? TEXT("ps.l3") : TEXT("xbox.ls_click")); Add(TEXT("pad.ls_click")); }
		else if (Key == EKeys::Gamepad_RightThumbstick) { Add(bPs ? TEXT("ps.r3") : TEXT("xbox.rs_click")); Add(TEXT("pad.rs_click")); }
		else if (Key == EKeys::Gamepad_LeftX || Key == EKeys::Gamepad_LeftY || Key == EKeys::Gamepad_Left2D) Add(TEXT("pad.ls"));
		else if (Key == EKeys::Gamepad_RightX || Key == EKeys::Gamepad_RightY || Key == EKeys::Gamepad_Right2D) Add(TEXT("pad.rs"));
		return N;
	}

	/** How Key is drawn at Px: an atlas cell, a keycap with a live label, or (no atlas) a hairline box with the label. */
	void ResolveGlyph(const FKey& Key, float Px, FGlyphLook& Out)
	{
		Out = FGlyphLook();
		Out.H = Px;
		if (!Key.IsValid())
		{
			Out.Kind = EGlyphKind::Empty;
			Out.W = Px * 1.3f;   // the dash chip
			return;
		}
		UDragonUIAssets* A = Assets();
		const bool bKeyboard = !Key.IsGamepadKey() && !Key.IsMouseButton() && Key != EKeys::MouseX && Key != EKeys::MouseY && Key != EKeys::Mouse2D;
		if (!bKeyboard)
		{
			const TCHAR* Names[3] = {};
			const int32 N = CellNamesFor(Key, PadFamily(), Names);
			for (int32 i = 0; A && i < N; ++i)
			{
				if (A->Glyph(FName(Names[i]), Out.Cell) && Out.Cell.bValid)
				{
					Out.Kind = EGlyphKind::Cell;
					Out.W = Px * (Out.Cell.SizePx.Y > 0.f ? Out.Cell.SizePx.X / Out.Cell.SizePx.Y : 1.f);
					return;
				}
			}
		}

		// Keyboard (or a pad/mouse key the atlas lacks): the key's name, set live in Barlow Cond SemiBold.
		// Labels are cached by key name: the HUD asks for the same few every frame.
		static TMap<FName, FString> LabelCache;
		const FName KeyName = Key.GetFName();
		const FString* Cached = LabelCache.Find(KeyName);
		if (!Cached) Cached = &LabelCache.Add(KeyName, FDragonActions::KeyLabel(Key).ToString());
		Out.Label = Cached;
		// A single letter is set larger (17 px in a 28 px cap) in the full-width SemiBold: Barlow
		// Condensed's Q read as a 0 in a 28 px cap (round 1, item 14), and at 15 px it still did
		// (round 2, item 16). Words ("Enter", "Esc") stay condensed at 0.54 to fit their caps.
		const float LabelPx = FMath::Max(13.f, Px * (Cached->Len() <= 1 ? 0.62f : 0.54f));   // the 13 px floor (Micro)
		Out.LabelFont = FDragonUIStyle::FaceFont(Cached->Len() <= 1 ? EDragonFace::BarlowSemiBold : EDragonFace::BarlowCondSemiBold, LabelPx, 20);
		Out.LabelSize = DragonWidgets::MeasureFont(*Out.Label, Out.LabelFont);

		if (bKeyboard && A)
		{
			// The narrowest blank cap whose label rect holds the label (space has its own long cap).
			static const TCHAR* Caps[] = { TEXT("key.1u"), TEXT("key.1_5u"), TEXT("key.2u"), TEXT("key.space") };
			constexpr int32 NumCaps = (int32)UE_ARRAY_COUNT(Caps);
			const int32 First = Key == EKeys::SpaceBar ? NumCaps - 1 : 0;
			for (int32 i = First; i < NumCaps; ++i)
			{
				FDragonAtlasCell Cell;
				if (!A->Glyph(FName(Caps[i]), Cell) || !Cell.bValid) continue;
				const float CapW = Px * (Cell.SizePx.Y > 0.f ? Cell.SizePx.X / Cell.SizePx.Y : 1.f);
				const float LabelW = CapW * (Cell.LabelUV1.X - Cell.LabelUV0.X);
				Out.Kind = EGlyphKind::Cap;
				Out.Cell = Cell;
				Out.W = CapW;
				if (Out.LabelSize.X <= LabelW || i == NumCaps - 1)
				{
					// Even the widest cap is too short: stretch it rather than clip the name.
					if (Out.LabelSize.X > LabelW) Out.W = CapW + ((float)Out.LabelSize.X - LabelW);
					return;
				}
			}
			if (Out.Kind == EGlyphKind::Cap) return;
		}

		// No atlas: a hairline box with the label, never nothing.
		Out.Kind = EGlyphKind::Box;
		Out.W = FMath::Max(Px, (float)Out.LabelSize.X + Px * 0.55f);
	}

	EUiInputDevice CurrentGlyphDevice()
	{
		const FDragonInputPreprocessor* P = FDragonInputPreprocessor::Get();
		return P ? P->GetGlyphDevice() : EUiInputDevice::KeyboardMouse;
	}
}

// --- frame ----------------------------------------------------------------------------------------

FDragonPainter::FDragonPainter(const FGeometry& InGeometry, const FSlateRect& InCullingRect, FSlateWindowElementList& InOut, int32 InLayer, const FWidgetStyle& InStyle)
	: Geo(InGeometry)
	, Cull(InCullingRect)
	, Out(InOut)
	, Style(InStyle)
	, LocalSize(InGeometry.GetLocalSize())
	, CurrentLayer(InLayer)
	, MaxLayer(InLayer)
{
	// Parent fades (a screen's enter, render opacity) reach painted widgets only through the widget
	// style, so the style's alpha is the base of the alpha stack.
	AlphaStack.Add(InStyle.GetColorAndOpacityTint().A);
}

FPaintGeometry FDragonPainter::PaintRect(float X, float Y, float InW, float InH) const
{
	const FVector2D O = Off();
	return Geo.ToPaintGeometry(FVector2f(InW, InH), FSlateLayoutTransform(1.f, FVector2f((float)(X + O.X), (float)(Y + O.Y))));
}

// --- state stacks ---------------------------------------------------------------------------------

void FDragonPainter::PushAlpha(float A)
{
	AlphaStack.Add(Alpha() * FMath::Clamp(A, 0.f, 1.f));
}

void FDragonPainter::PopAlpha()
{
	// The base entry (the widget style's alpha) always stays.
	if (AlphaStack.Num() > 1) AlphaStack.Pop(EAllowShrinking::No);
}

void FDragonPainter::PushOffset(const FVector2D& Offset)
{
	OffsetStack.Add(Off() + Offset);
}

void FDragonPainter::PopOffset()
{
	if (OffsetStack.Num()) OffsetStack.Pop(EAllowShrinking::No);
}

void FDragonPainter::PushClip(const FSlateRect& LocalRect)
{
	const FVector2D O = Off();
	const FVector2f Sz((float)(LocalRect.Right - LocalRect.Left), (float)(LocalRect.Bottom - LocalRect.Top));
	const FPaintGeometry PG = Geo.ToPaintGeometry(Sz, FSlateLayoutTransform(1.f, FVector2f((float)(LocalRect.Left + O.X), (float)(LocalRect.Top + O.Y))));
	Out.PushClip(FSlateClippingZone(PG));
	++ClipDepth;
}

void FDragonPainter::PopClip()
{
	if (ClipDepth <= 0)
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] painter: PopClip without PushClip"));
		return;
	}
	Out.PopClip();
	--ClipDepth;
}

// --- text -----------------------------------------------------------------------------------------

FVector2D FDragonPainter::Measure(const FString& S, const FSlateFontInfo& Font) const
{
	FVector2D Sz = DragonWidgets::MeasureFont(S, Font);
	if (Font.LetterSpacing != 0) Sz.X = TextWidth(S, Font);   // the width TxtFont draws it at
	return Sz;
}

FVector2D FDragonPainter::Measure(const FString& S, EDragonType Type, float PxOverride) const
{
	return Measure(FDragonUIStyle::Cased(Type, S), DragonWidgets::PainterFont(Type, PxOverride));
}

FVector2D FDragonPainter::Txt(const FString& S, float X, float Y, EDragonType Type, const FLinearColor& C, float Align, EDragonTextFx Fx, float PxOverride)
{
	if (S.IsEmpty()) return FVector2D::ZeroVector;
	return TxtFont(FDragonUIStyle::Cased(Type, S), X, Y, DragonWidgets::PainterFont(Type, PxOverride), C, Align, Fx);
}

namespace
{
	/** Per-glyph x offsets of tracked text (prefix widths without tracking + i x spacing) and the total. */
	struct FTracked
	{
		TArray<float> X;
		float Width = 0.f;
	};

	bool IsTracked(const FString& S, const FSlateFontInfo& Font)
	{
		return Font.LetterSpacing != 0 && S.Len() >= 2 && S.Len() <= 96;
	}

	const FTracked& TrackedFor(const FString& S, const FSlateFontInfo& Font)
	{
		static TMap<uint32, FTracked> Cache;
		uint32 Key = GetTypeHash(S);
		Key = HashCombine(Key, GetTypeHash(Font.Size));
		Key = HashCombine(Key, GetTypeHash(Font.LetterSpacing));
		Key = HashCombine(Key, GetTypeHash(Font.CompositeFont.Get()));
		Key = HashCombine(Key, GetTypeHash(Font.TypefaceFontName));
		if (const FTracked* Found = Cache.Find(Key)) return *Found;
		if (Cache.Num() > 1024) Cache.Reset();   // a few hundred distinct HUD strings at most; never grows unbounded
		FSlateFontInfo F0 = Font;
		F0.LetterSpacing = 0;
		F0.OutlineSettings = FFontOutlineSettings();
		// Slate sizes are points: 1/1000 em of a Px-tall face, Px = pt / 0.75.
		const float Spacing = Font.LetterSpacing / 1000.f * (Font.Size / 0.75f);
		FTracked T;
		T.X.SetNum(S.Len());
		for (int32 i = 0; i < S.Len(); ++i) T.X[i] = (i == 0 ? 0.f : (float)DragonWidgets::MeasureFont(S.Left(i), F0).X) + Spacing * i;
		T.Width = (float)DragonWidgets::MeasureFont(S, F0).X + Spacing * (S.Len() - 1);
		return Cache.Add(Key, MoveTemp(T));
	}
}

float FDragonPainter::TextWidth(const FString& S, const FSlateFontInfo& Font)
{
	if (S.IsEmpty()) return 0.f;
	return IsTracked(S, Font) ? TrackedFor(S, Font).Width : (float)DragonWidgets::MeasureFont(S, Font).X;
}

void FDragonPainter::EmitText(const FString& S, float X, float Y, float InW, float InH, const FSlateFontInfo& Font, const FLinearColor& C)
{
	if (!IsTracked(S, Font))
	{
		FSlateDrawElement::MakeText(Out, CurrentLayer, PaintRect(X, Y, InW, InH), S, Font, ESlateDrawEffect::None, C);
		++Elements;
		return;
	}
	const FTracked& T = TrackedFor(S, Font);
	for (int32 i = 0; i < S.Len() && i < T.X.Num(); ++i)
	{
		if (FChar::IsWhitespace(S[i])) continue;
		// Start/end indices draw one glyph without building a substring (as Digits does).
		FSlateDrawElement::MakeText(Out, CurrentLayer, PaintRect(X + T.X[i], Y, InW, InH), S, i, i + 1, Font, ESlateDrawEffect::None, C);
		++Elements;
	}
}

FVector2D FDragonPainter::TxtFont(const FString& S, float X, float Y, const FSlateFontInfo& Font, const FLinearColor& C, float Align, EDragonTextFx Fx)
{
	if (S.IsEmpty()) return FVector2D::ZeroVector;
	FVector2D Sz = DragonWidgets::MeasureFont(S, Font);
	if (IsTracked(S, Font)) Sz.X = TrackedFor(S, Font).Width;   // the width it is drawn at (EmitText)
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return Sz;
	const float PX = X - (float)Sz.X * Align;
	switch (Fx)
	{
	case EDragonTextFx::Outline:
	{
		const bool bHigh = FDragonUISettings::Get().bHighContrast;
		if (FDragonUIStyle::IsSerifFont(Font) && !bHigh)
		{
			// Garamond never takes an outline: its hairline strokes and italic counters clotted into
			// black blobs at 19-22 px (round 2, item 3). A firm drop shadow plus a faint 1 px halo
			// (four offset copies) give it a footing over bright cloud instead.
			const FLinearColor Halo(0.f, 0.f, 0.f, 0.2f * Col.A);
			EmitText(S, PX - 1.f, Y, (float)Sz.X, (float)Sz.Y, Font, Halo);
			EmitText(S, PX + 1.f, Y, (float)Sz.X, (float)Sz.Y, Font, Halo);
			EmitText(S, PX, Y - 1.f, (float)Sz.X, (float)Sz.Y, Font, Halo);
			EmitText(S, PX, Y + 1.f, (float)Sz.X, (float)Sz.Y, Font, Halo);
			EmitText(S, PX, Y + 1.5f, (float)Sz.X, (float)Sz.Y, Font, FLinearColor(0.f, 0.f, 0.f, 0.7f * Col.A));
			// The fill one layer up: same font, same atlas, one batch, and Slate does not keep the
			// order of a batch's quads, so on one layer the dark copies could land over the letters.
			++CurrentLayer;
			MaxLayer = FMath::Max(MaxLayer, CurrentLayer);
			EmitText(S, PX, Y, (float)Sz.X, (float)Sz.Y, Font, Col);
			--CurrentLayer;
			break;
		}
		// Outline and fill are one element (FFontOutlineSettings); the outline fades with the text.
		// 1 px @ 0.65 at every size (SYS_UI §1.3; the 2 px rim read as a sticker: round 2, item 4),
		// and the soft drop shadow under it does the separating over bright cloud.
		const FSlateFontInfo F = FDragonUIStyle::WithOutline(Font, 0.65f * Col.A);
		EmitText(S, PX, Y + 1.5f, (float)Sz.X, (float)Sz.Y, Font, FLinearColor(0.f, 0.f, 0.f, 0.6f * Col.A));
		EmitText(S, PX, Y, (float)Sz.X, (float)Sz.Y, F, Col);
		break;
	}
	case EDragonTextFx::Shadow:
		// ADragonHUD::Txt's drop shadow: (1, 1.2) px, black at 55 % of the text's alpha.
		EmitText(S, PX + 1.f, Y + 1.2f, (float)Sz.X, (float)Sz.Y, Font, FLinearColor(0.f, 0.f, 0.f, Col.A * 0.55f));
		EmitText(S, PX, Y, (float)Sz.X, (float)Sz.Y, Font, Col);
		break;
	default:
		EmitText(S, PX, Y, (float)Sz.X, (float)Sz.Y, Font, Col);
		break;
	}
	return Sz;
}

namespace
{
	/** Digit advances for one font: every digit gets the widest digit's cell (SYS_UI §1.4, no tnum in Slate). */
	struct FDigitCells
	{
		float Cell = 0.f;
		float W[10] = {};
		float H = 0.f;
	};

	const FDigitCells& DigitCellsFor(const FSlateFontInfo& Font, EDragonType Type)
	{
		static TMap<uint32, FDigitCells> Cache;
		static uint32 CacheSerial = MAX_uint32;
		const uint32 Serial = FDragonUIStyle::GetSerial();
		if (Serial != CacheSerial)
		{
			// Fonts were rebuilt (text scale, Tune.json): cells measured before may no longer fit.
			Cache.Reset();
			CacheSerial = Serial;
		}
		const uint32 Key = HashCombine(GetTypeHash((uint8)Type), GetTypeHash(FMath::RoundToInt(Font.Size * 100.f)));
		if (const FDigitCells* Found = Cache.Find(Key)) return *Found;
		FDigitCells D;
		TCHAR Ch[2] = { TEXT('0'), 0 };
		for (int32 i = 0; i < 10; ++i)
		{
			Ch[0] = (TCHAR)(TEXT('0') + i);
			const FVector2D S = DragonWidgets::MeasureFont(FString(Ch), Font);
			D.W[i] = (float)S.X;
			D.Cell = FMath::Max(D.Cell, (float)S.X);
			D.H = FMath::Max(D.H, (float)S.Y);
		}
		return Cache.Add(Key, D);
	}

	float DigitsLayoutWidth(const FString& S, const FSlateFontInfo& Font, const FDigitCells& D)
	{
		float Total = 0.f;
		int32 RunStart = -1;
		for (int32 i = 0; i <= S.Len(); ++i)
		{
			const bool bDigit = i < S.Len() && FChar::IsDigit(S[i]);
			const bool bEnd = i == S.Len();
			if ((bDigit || bEnd) && RunStart >= 0)
			{
				Total += (float)DragonWidgets::MeasureFont(S.Mid(RunStart, i - RunStart), Font).X;
				RunStart = -1;
			}
			if (bDigit) Total += D.Cell;
			else if (!bEnd && RunStart < 0) RunStart = i;
		}
		return Total;
	}
}

float FDragonPainter::DigitsWidth(const FString& S, EDragonType Type, float PxOverride) const
{
	const FSlateFontInfo Font = DragonWidgets::PainterFont(Type, PxOverride);
	return DigitsLayoutWidth(S, Font, DigitCellsFor(Font, Type));
}

FVector2D FDragonPainter::Digits(const FString& S, float X, float Y, EDragonType Type, const FLinearColor& C, float Align, float PxOverride)
{
	if (S.IsEmpty()) return FVector2D::ZeroVector;
	const FSlateFontInfo Base = DragonWidgets::PainterFont(Type, PxOverride);
	const FDigitCells& D = DigitCellsFor(Base, Type);
	const float Total = DigitsLayoutWidth(S, Base, D);
	const FVector2D Size(Total, D.H);
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return Size;
	// Numerals sit straight on the world in the HUD: always outlined, like every HUD readout.
	// (The same size rule as Txt: under 22 px a 1 px edge, so small readouts stay crisp.)
	// (Round 2: 1 px @ 0.65 at every size, as Txt; the soft shadow under each run separates.)
	const FSlateFontInfo Font = FDragonUIStyle::WithOutline(Base, 0.65f * Col.A);
	const FLinearColor ShadowC(0.f, 0.f, 0.f, 0.6f * Col.A);

	float CX = X - Total * Align;
	int32 RunStart = -1;
	for (int32 i = 0; i <= S.Len(); ++i)
	{
		const bool bEnd = i == S.Len();
		const bool bDigit = !bEnd && FChar::IsDigit(S[i]);
		if ((bDigit || bEnd) && RunStart >= 0)
		{
			// A run of non-digits (".", ":", "-", units) at its own width, as one element.
			const FString Run = S.Mid(RunStart, i - RunStart);
			const FVector2D RS = DragonWidgets::MeasureFont(Run, Base);
			FSlateDrawElement::MakeText(Out, CurrentLayer, PaintRect(CX, Y + 1.5f, (float)RS.X, (float)RS.Y), Run, Base, ESlateDrawEffect::None, ShadowC);
			FSlateDrawElement::MakeText(Out, CurrentLayer, PaintRect(CX, Y, (float)RS.X, (float)RS.Y), Run, Font, ESlateDrawEffect::None, Col);
			Elements += 2;
			CX += (float)RS.X;
			RunStart = -1;
		}
		if (bDigit)
		{
			const int32 Dg = S[i] - TEXT('0');
			const float DX = CX + (D.Cell - D.W[Dg]) * 0.5f;
			// Start/End indices draw one character without building a substring.
			FSlateDrawElement::MakeText(Out, CurrentLayer, PaintRect(DX, Y + 1.5f, D.W[Dg], D.H), S, i, i + 1, Base, ESlateDrawEffect::None, ShadowC);
			FSlateDrawElement::MakeText(Out, CurrentLayer, PaintRect(DX, Y, D.W[Dg], D.H), S, i, i + 1, Font, ESlateDrawEffect::None, Col);
			Elements += 2;
			CX += D.Cell;
		}
		else if (!bEnd && RunStart < 0)
		{
			RunStart = i;
		}
	}
	return Size;
}

// --- shapes ---------------------------------------------------------------------------------------

void FDragonPainter::Rect(float X, float Y, float InW, float InH, const FLinearColor& C)
{
	if (InW <= 0.f || InH <= 0.f) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	FSlateDrawElement::MakeBox(Out, CurrentLayer, PaintRect(X, Y, InW, InH), FDragonUIStyle::White(), ESlateDrawEffect::None, Col);
	++Elements;
}

void FDragonPainter::RectV(float X, float Y, float InW, float InH, const FLinearColor& Top, const FLinearColor& Bottom)
{
	if (InW <= 0.f || InH <= 0.f) return;
	const FLinearColor T = Apply(Top), B = Apply(Bottom);
	if (T.A <= KMinA && B.A <= KMinA) return;
	// Slate names gradients by their lines: Orient_Horizontal varies along Y.
	TArray<FSlateGradientStop> Stops;
	Stops.Reserve(2);
	Stops.Add(FSlateGradientStop(FVector2f(0.f, 0.f), T));
	Stops.Add(FSlateGradientStop(FVector2f(0.f, InH), B));
	FSlateDrawElement::MakeGradient(Out, CurrentLayer, PaintRect(X, Y, InW, InH), MoveTemp(Stops), Orient_Horizontal);
	++Elements;
}

void FDragonPainter::GradientH(float X, float Y, float InW, float InH, TArrayView<const FLinearColor> Colors)
{
	if (InW <= 0.f || InH <= 0.f || Colors.Num() < 2) return;
	TArray<FSlateGradientStop> Stops;
	Stops.Reserve(Colors.Num());
	for (int32 i = 0; i < Colors.Num(); ++i)
		Stops.Add(FSlateGradientStop(FVector2f(InW * i / (float)(Colors.Num() - 1), 0.f), Apply(Colors[i])));
	FSlateDrawElement::MakeGradient(Out, CurrentLayer, PaintRect(X, Y, InW, InH), MoveTemp(Stops), Orient_Vertical);
	++Elements;
}

void FDragonPainter::RectH(float X, float Y, float InW, float InH, const FLinearColor& Left, const FLinearColor& Right)
{
	if (InW <= 0.f || InH <= 0.f) return;
	const FLinearColor L = Apply(Left), R = Apply(Right);
	if (L.A <= KMinA && R.A <= KMinA) return;
	TArray<FSlateGradientStop> Stops;
	Stops.Reserve(2);
	Stops.Add(FSlateGradientStop(FVector2f(0.f, 0.f), L));
	Stops.Add(FSlateGradientStop(FVector2f(InW, 0.f), R));
	FSlateDrawElement::MakeGradient(Out, CurrentLayer, PaintRect(X, Y, InW, InH), MoveTemp(Stops), Orient_Vertical);
	++Elements;
}

void FDragonPainter::Band(float Y0, float Height, float AMax, bool bFromTop, float Exponent)
{
	if (Height <= 0.f || AMax * Alpha() <= KMinA) return;
	// AMax*(1-t)^Exponent sampled at matched stops of ONE gradient: the canvas needed 12 abutting strips
	// to avoid scanlines; Slate interpolates between stops, so nine are plenty for the curve.
	constexpr int32 NS = 8;
	TArray<FSlateGradientStop> Stops;
	Stops.Reserve(NS + 1);
	for (int32 k = 0; k <= NS; ++k)
	{
		// Stops must ascend in position: from the top band's top, or from the bottom band's inner edge.
		const float T = bFromTop ? k / (float)NS : 1.f - k / (float)NS;
		FLinearColor Cc = BandBase;
		Cc.A = AMax * FMath::Pow(FMath::Max(1.f - T, 0.f), FMath::Max(Exponent, 0.5f));
		Stops.Add(FSlateGradientStop(FVector2f(0.f, (k / (float)NS) * Height), Apply(Cc)));
	}
	const float Top = bFromTop ? Y0 : Y0 - Height;
	FSlateDrawElement::MakeGradient(Out, CurrentLayer, PaintRect(0.f, Top, W(), Height), MoveTemp(Stops), Orient_Horizontal);
	++Elements;
}

void FDragonPainter::Line(float X0, float Y0, float X1, float Y1, const FLinearColor& C, float Thick)
{
	// Straight hairlines as thin boxes (as the canvas did): crisp, pixel-snapped, and they blend.
	const float T = FMath::Max(Thick, 1.f);
	if (FMath::Abs(Y0 - Y1) < 0.01f) { Rect(FMath::Min(X0, X1), Y0 - T * 0.5f, FMath::Abs(X1 - X0), T, C); return; }
	if (FMath::Abs(X0 - X1) < 0.01f) { Rect(X0 - T * 0.5f, FMath::Min(Y0, Y1), T, FMath::Abs(Y1 - Y0), C); return; }
	const FVector2D P[2] = { FVector2D(X0, Y0), FVector2D(X1, Y1) };
	Lines(MakeArrayView(P, 2), C, Thick, false);
}

void FDragonPainter::Lines(TArrayView<const FVector2D> Points, const FLinearColor& C, float Thick, bool bClosed)
{
	if (Points.Num() < 2) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	const FVector2D O = Off();
	TArray<FVector2f> P;
	P.Reserve(Points.Num() + 1);
	for (const FVector2D& V : Points) P.Add(FVector2f((float)(V.X + O.X), (float)(V.Y + O.Y)));
	if (bClosed) { const FVector2f First = P[0]; P.Add(First); }   // (a copy: TArray asserts on adding its own element)
	FSlateDrawElement::MakeLines(Out, CurrentLayer, Geo.ToPaintGeometry(), MoveTemp(P), ESlateDrawEffect::None, Col, true, Thick);
	++Elements;
}

void FDragonPainter::Diamond(float CX, float CY, float R, const FLinearColor& C, bool bFilled, float Thick)
{
	if (R <= 0.f) return;
	if (bFilled)
	{
		const FLinearColor Col = Apply(C);
		if (Col.A <= KMinA) return;
		// A square turned 45° with the rounded-box shader: anti-aliased edges, unlike raw triangles.
		const float S = R * UE_SQRT_2;
		FSlateDrawElement::MakeRotatedBox(Out, CurrentLayer, PaintRect(CX - S * 0.5f, CY - S * 0.5f, S, S), &RoundTemplate(),
			ESlateDrawEffect::None, UE_PI * 0.25f, TOptional<FVector2f>(), FSlateDrawElement::RelativeToElement, Col);
		++Elements;
		return;
	}
	const FVector2D P[4] = { FVector2D(CX, CY - R), FVector2D(CX + R, CY), FVector2D(CX, CY + R), FVector2D(CX - R, CY) };
	Lines(MakeArrayView(P, 4), C, Thick, true);
}

void FDragonPainter::Arc(float CX, float CY, float R, float A0, float A1, const FLinearColor& C, float Thick, int32 Segments)
{
	if (R <= 0.f || FMath::IsNearlyEqual(A0, A1)) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	// About one segment per 5 px of arc: smooth at any size without hundreds of points.
	const int32 N = Segments > 0 ? Segments : FMath::Clamp(FMath::CeilToInt(FMath::Abs(A1 - A0) * R / 5.f), 6, 96);
	const FVector2D O = Off();
	TArray<FVector2f> P;
	P.Reserve(N + 1);
	for (int32 i = 0; i <= N; ++i)
	{
		const float A = FMath::Lerp(A0, A1, i / (float)N);
		P.Add(FVector2f((float)(CX + O.X + FMath::Cos(A) * R), (float)(CY + O.Y + FMath::Sin(A) * R)));
	}
	FSlateDrawElement::MakeLines(Out, CurrentLayer, Geo.ToPaintGeometry(), MoveTemp(P), ESlateDrawEffect::None, Col, true, Thick);
	++Elements;
}

void FDragonPainter::Ring(float CX, float CY, float R, const FLinearColor& C, float Thick)
{
	Arc(CX, CY, R, 0.f, 2.f * UE_PI, C, Thick);
}

void FDragonPainter::Tris(TArrayView<const FVector2D> Points, const FLinearColor& C)
{
	const int32 N = Points.Num() / 3 * 3;
	if (N < 3) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	const FWhiteRes& WR = WhiteRes();
	const FSlateRenderTransform& RT = Geo.GetAccumulatedRenderTransform();
	// Custom verts skip the batcher's colour packing, so pack the same way it does (sRGB vertex colours).
	const FColor VC = Col.ToFColor(true);
	const FVector2D O = Off();
	TArray<FSlateVertex> Verts;
	TArray<SlateIndex> Idx;
	Verts.Reserve(N);
	Idx.Reserve(N);
	for (int32 i = 0; i < N; ++i)
	{
		Verts.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(RT, FVector2f((float)(Points[i].X + O.X), (float)(Points[i].Y + O.Y)), WR.UV, VC));
		Idx.Add((SlateIndex)i);
	}
	FSlateDrawElement::MakeCustomVerts(Out, CurrentLayer, WR.Handle, Verts, Idx, nullptr, 0, 0);
	++Elements;
}

void FDragonPainter::Poly(TArrayView<const FVector2D> Convex, const FLinearColor& C)
{
	const int32 N = Convex.Num();
	if (N < 3) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	const FWhiteRes& WR = WhiteRes();
	const FSlateRenderTransform& RT = Geo.GetAccumulatedRenderTransform();
	const FColor VC = Col.ToFColor(true);
	const FVector2D O = Off();
	TArray<FSlateVertex> Verts;
	TArray<SlateIndex> Idx;
	Verts.Reserve(N);
	Idx.Reserve((N - 2) * 3);
	for (int32 i = 0; i < N; ++i)
		Verts.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(RT, FVector2f((float)(Convex[i].X + O.X), (float)(Convex[i].Y + O.Y)), WR.UV, VC));
	// A fan from the first point: correct for any convex outline.
	for (int32 i = 1; i + 1 < N; ++i)
	{
		Idx.Add(0);
		Idx.Add((SlateIndex)i);
		Idx.Add((SlateIndex)(i + 1));
	}
	FSlateDrawElement::MakeCustomVerts(Out, CurrentLayer, WR.Handle, Verts, Idx, nullptr, 0, 0);
	++Elements;
}

void FDragonPainter::Disc(float CX, float CY, float R, const FLinearColor& C, int32 Segments)
{
	if (R <= 0.f) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	// A rounded box whose radius is half its size is an anti-aliased circle (Segments is kept for
	// the canvas-era signature; the shader needs none).
	(void)Segments;
	FSlateBrush B = RoundTemplate();
	B.OutlineSettings.CornerRadii = FVector4(R, R, R, R);
	FSlateDrawElement::MakeBox(Out, CurrentLayer, PaintRect(CX - R, CY - R, R * 2.f, R * 2.f), &B, ESlateDrawEffect::None, Col);
	++Elements;
}

void FDragonPainter::SoftEllipse(float CX, float CY, float RX, float RY, const FLinearColor& C)
{
	if (RX <= 0.f || RY <= 0.f) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	// Concentric rings of vertices with a (1-t^2)^2 alpha profile (near-gaussian, no visible edge):
	// one custom-vert mesh, vertex colours interpolated by the rasteriser.
	constexpr int32 Seg = 40, Rings = 6;
	const FWhiteRes& WR = WhiteRes();
	const FSlateRenderTransform& RT = Geo.GetAccumulatedRenderTransform();
	const FVector2D O = Off();
	TArray<FSlateVertex> Verts;
	TArray<SlateIndex> Idx;
	Verts.Reserve(1 + Seg * Rings);
	Idx.Reserve(Seg * 3 + (Rings - 1) * Seg * 6);
	auto Vc = [&](float T)
	{
		FLinearColor K = Col;
		K.A = Col.A * FMath::Square(1.f - T * T);
		return K.ToFColor(true);
	};
	const FVector2f Ctr((float)(CX + O.X), (float)(CY + O.Y));
	Verts.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(RT, Ctr, WR.UV, Vc(0.f)));
	for (int32 r = 1; r <= Rings; ++r)
	{
		const float T = r / (float)Rings;
		const FColor K = Vc(T);
		for (int32 i = 0; i < Seg; ++i)
		{
			const float A = 2.f * UE_PI * i / (float)Seg;
			Verts.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(RT, FVector2f(Ctr.X + FMath::Cos(A) * RX * T, Ctr.Y + FMath::Sin(A) * RY * T), WR.UV, K));
		}
	}
	for (int32 i = 0; i < Seg; ++i)
	{
		Idx.Add(0);
		Idx.Add((SlateIndex)(1 + i));
		Idx.Add((SlateIndex)(1 + (i + 1) % Seg));
	}
	for (int32 r = 1; r < Rings; ++r)
	{
		const int32 In0 = 1 + (r - 1) * Seg, Out0 = 1 + r * Seg;
		for (int32 i = 0; i < Seg; ++i)
		{
			const int32 j = (i + 1) % Seg;
			Idx.Add((SlateIndex)(In0 + i)); Idx.Add((SlateIndex)(Out0 + i)); Idx.Add((SlateIndex)(Out0 + j));
			Idx.Add((SlateIndex)(In0 + i)); Idx.Add((SlateIndex)(Out0 + j)); Idx.Add((SlateIndex)(In0 + j));
		}
	}
	FSlateDrawElement::MakeCustomVerts(Out, CurrentLayer, WR.Handle, Verts, Idx, nullptr, 0, 0);
	++Elements;
}

void FDragonPainter::SoftRect(float X, float Y, float InW, float InH, float Feather, const FLinearColor& C)
{
	if (InW <= 0.f || InH <= 0.f) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	const float F = FMath::Max(Feather, 0.f);
	// The solid core, then an outer ring of 4 edge quads and 4 corner quads fading to clear. The
	// corners are quads to the diagonal point, which reads as a soft rounded corner at shadow alphas.
	const FWhiteRes& WR = WhiteRes();
	const FSlateRenderTransform& RT = Geo.GetAccumulatedRenderTransform();
	const FVector2D O = Off();
	FLinearColor Clear = Col;
	Clear.A = 0.f;
	const FColor In = Col.ToFColor(true), OutC = Clear.ToFColor(true);
	const float X0 = (float)(X + O.X), Y0 = (float)(Y + O.Y), X1 = X0 + InW, Y1 = Y0 + InH;
	// 0-3 inner corners (TL TR BR BL), 4-11 outer: TL-top, TR-top, TR-right, BR-right, BR-bottom, BL-bottom, BL-left, TL-left, then 12-15 outer diagonals.
	const FVector2f P[16] =
	{
		{ X0, Y0 }, { X1, Y0 }, { X1, Y1 }, { X0, Y1 },
		{ X0, Y0 - F }, { X1, Y0 - F }, { X1 + F, Y0 }, { X1 + F, Y1 }, { X1, Y1 + F }, { X0, Y1 + F }, { X0 - F, Y1 }, { X0 - F, Y0 },
		{ X0 - F * 0.7f, Y0 - F * 0.7f }, { X1 + F * 0.7f, Y0 - F * 0.7f }, { X1 + F * 0.7f, Y1 + F * 0.7f }, { X0 - F * 0.7f, Y1 + F * 0.7f },
	};
	TArray<FSlateVertex> Verts;
	Verts.Reserve(16);
	for (int32 i = 0; i < 16; ++i) Verts.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(RT, P[i], WR.UV, i < 4 ? In : OutC));
	const SlateIndex Q[] =
	{
		0, 1, 2, 0, 2, 3,                 // core
		0, 4, 5, 0, 5, 1,                 // top
		1, 6, 7, 1, 7, 2,                 // right
		2, 8, 9, 2, 9, 3,                 // bottom
		3, 10, 11, 3, 11, 0,              // left
		0, 11, 12, 0, 12, 4,              // TL corner
		1, 5, 13, 1, 13, 6,               // TR
		2, 7, 14, 2, 14, 8,               // BR
		3, 9, 15, 3, 15, 10,              // BL
	};
	TArray<SlateIndex> Idx;
	Idx.Append(Q, UE_ARRAY_COUNT(Q));
	FSlateDrawElement::MakeCustomVerts(Out, CurrentLayer, WR.Handle, Verts, Idx, nullptr, 0, 0);
	++Elements;
}

// --- images ---------------------------------------------------------------------------------------

void FDragonPainter::Img(EDragonTex Tex, float X, float Y, float InW, float InH, const FLinearColor& C, FVector2D UV0, FVector2D UV1, float RotDeg)
{
	UDragonUIAssets* A = Assets();
	if (!A) return;
	ImgBrush(A->Brush(Tex), X, Y, InW, InH, C, UV0, UV1, RotDeg);
}

void FDragonPainter::ImgBrush(const FSlateBrush* Brush, float X, float Y, float InW, float InH, const FLinearColor& C, FVector2D UV0, FVector2D UV1, float RotDeg)
{
	if (!Brush || InW <= 0.f || InH <= 0.f) return;
	// A missing texture's brush must draw nothing: forcing DrawAs=Image on it would paint a white box.
	if (Brush->GetDrawType() == ESlateBrushDrawType::NoDrawType) return;
	if (!Brush->GetResourceObject() && Brush->GetResourceName().IsNone()) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	// Resolve the resource on the shared brush once, so the per-call copies below inherit the handle.
	Brush->GetRenderingResource();
	FSlateBrush B = *Brush;
	B.DrawAs = ESlateBrushDrawType::Image;
	B.Tiling = ESlateBrushTileType::NoTile;
	B.Margin = FMargin(0.f);
	if (UV0 != FVector2D(0.0, 0.0) || UV1 != FVector2D(1.0, 1.0))
	{
		// UV regions may be "inverted" (UV0 > UV1): that mirrors the image (Corner.png's four corners).
		B.SetUVRegion(FBox2f(FVector2f((float)UV0.X, (float)UV0.Y), FVector2f((float)UV1.X, (float)UV1.Y)));
	}
	if (RotDeg != 0.f)
	{
		FSlateDrawElement::MakeRotatedBox(Out, CurrentLayer, PaintRect(X, Y, InW, InH), &B, ESlateDrawEffect::None,
			FMath::DegreesToRadians(RotDeg), TOptional<FVector2f>(), FSlateDrawElement::RelativeToElement, Col);
	}
	else
	{
		FSlateDrawElement::MakeBox(Out, CurrentLayer, PaintRect(X, Y, InW, InH), &B, ESlateDrawEffect::None, Col);
	}
	++Elements;
}

void FDragonPainter::ImgFadeH(EDragonTex Tex, float X, float Y, float InW, float InH, const FLinearColor& C, FVector2D UV0, FVector2D UV1, float FadeL, float FadeR)
{
	if (InW <= 0.f || InH <= 0.f) return;
	UDragonUIAssets* A = Assets();
	const FSlateBrush* Brush = A ? A->Brush(Tex) : nullptr;
	if (!Brush || Brush->GetDrawType() == ESlateBrushDrawType::NoDrawType) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinA) return;
	const FSlateResourceHandle& Handle = Brush->GetRenderingResource();
	const FSlateShaderResourceProxy* Proxy = Handle.IsValid() ? Handle.GetResourceProxy() : nullptr;
	if (!Proxy) return;
	// Stops across the strip: dense through the two fades (a smoothstep in 6 steps each), none between.
	constexpr int32 FadeSteps = 6;
	TArray<float, TInlineAllocator<16>> T, Al;
	const float FL = FMath::Clamp(FadeL / InW, 0.f, 0.5f), FR = FMath::Clamp(FadeR / InW, 0.f, 0.5f);
	for (int32 i = 0; i <= FadeSteps; ++i) { const float K = i / (float)FadeSteps; T.Add(FL * K); Al.Add(FL > 0.f ? FMath::SmoothStep(0.f, 1.f, K) : 1.f); }
	for (int32 i = 0; i <= FadeSteps; ++i) { const float K = i / (float)FadeSteps; T.Add(1.f - FR + FR * K); Al.Add(FR > 0.f ? FMath::SmoothStep(0.f, 1.f, 1.f - K) : 1.f); }
	const FSlateRenderTransform& RT = Geo.GetAccumulatedRenderTransform();
	const FVector2D O = Off();
	TArray<FSlateVertex> Verts;
	TArray<SlateIndex> Idx;
	Verts.Reserve(T.Num() * 2);
	Idx.Reserve((T.Num() - 1) * 6);
	for (int32 i = 0; i < T.Num(); ++i)
	{
		const float PX = X + InW * T[i] + (float)O.X;
		// Map the brush UV into the resource (the texture may sit in an atlas).
		const float U = (float)FMath::Lerp(UV0.X, UV1.X, (double)T[i]);
		const FVector2f UVTop = Proxy->StartUV + Proxy->SizeUV * FVector2f(U, (float)UV0.Y);
		const FVector2f UVBot = Proxy->StartUV + Proxy->SizeUV * FVector2f(U, (float)UV1.Y);
		FLinearColor VCol = Col;
		VCol.A *= Al[i];
		const FColor VC = VCol.ToFColor(true);
		Verts.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(RT, FVector2f(PX, Y + (float)O.Y), UVTop, VC));
		Verts.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(RT, FVector2f(PX, Y + InH + (float)O.Y), UVBot, VC));
		if (i > 0)
		{
			const SlateIndex B = (SlateIndex)((i - 1) * 2);
			Idx.Append({ B, (SlateIndex)(B + 1), (SlateIndex)(B + 2), (SlateIndex)(B + 2), (SlateIndex)(B + 1), (SlateIndex)(B + 3) });
		}
	}
	FSlateDrawElement::MakeCustomVerts(Out, CurrentLayer, Handle, Verts, Idx, nullptr, 0, 0);
	++Elements;
}

void FDragonPainter::Cell(EDragonTex Atlas, const FDragonAtlasCell& InCell, float X, float Y, float InW, float InH, const FLinearColor& C, float RotDeg)
{
	if (!InCell.bValid) return;
	Img(Atlas, X, Y, InW, InH, C, FVector2D(InCell.UV0.X, InCell.UV0.Y), FVector2D(InCell.UV1.X, InCell.UV1.Y), RotDeg);
}

void FDragonPainter::Icon(FName IconName, float CX, float CY, float Px, const FLinearColor& C, float RotDeg)
{
	FDragonAtlasCell IconCell;
	UDragonUIAssets* A = Assets();
	if (A && A->Icon(IconName, IconCell) && IconCell.bValid)
	{
		const float IW = Px * (IconCell.SizePx.Y > 0.f ? IconCell.SizePx.X / IconCell.SizePx.Y : 1.f);
		Cell(EDragonTex::Icons, IconCell, CX - IW * 0.5f, CY - Px * 0.5f, IW, Px, C, RotDeg);
		return;
	}
	// A missing icon still marks the spot (the header's promise: never nothing).
	Diamond(CX, CY, Px * 0.3f, C, true);
}

void FDragonPainter::Knot(float CX, float CY, float Px, const FLinearColor& C, float RotDeg)
{
	UDragonUIAssets* A = Assets();
	const FSlateBrush* B = A ? A->Brush(EDragonTex::Knot) : nullptr;
	if (!B || (!B->GetResourceObject() && B->GetResourceName().IsNone()))
	{
		Diamond(CX, CY, Px * 0.28f, C, false, 1.2f);
		return;
	}
	ImgBrush(B, CX - Px * 0.5f, CY - Px * 0.5f, Px, Px, C, FVector2D(0.0, 0.0), FVector2D(1.0, 1.0), RotDeg);
}

void FDragonPainter::RuleInk(float CX, float Y, float Width, float Draw01, const FLinearColor& C)
{
	if (Width <= 0.f) return;
	// The rule's knot spans about 7 % of Rule.png; the window never shrinks below it, so at 0 the
	// knot alone shows and the hairlines grow out of it symmetrically.
	constexpr float KnotFrac = 0.07f;
	const float Half = FMath::Max(KnotFrac, FMath::Clamp(Draw01, 0.f, 1.f)) * 0.5f;
	const float H = Width / 16.f;
	Img(EDragonTex::Rule, CX - Width * Half, Y, Width * Half * 2.f, H, C, FVector2D(0.5f - Half, 0.0), FVector2D(0.5f + Half, 1.0));
}

// --- input glyphs ---------------------------------------------------------------------------------

FVector2D FDragonPainter::GlyphSize(const FKey& Key, float Px)
{
	FGlyphLook L;
	ResolveGlyph(Key, Px, L);
	return FVector2D(L.W, L.H);
}

FVector2D FDragonPainter::Glyph(EDragonAction Action, float X, float Y, float Px, const FLinearColor& C, float Align, bool bHold, float Hold01)
{
	const FKey Key = FDragonActions::Get().PrimaryKey(Action, CurrentGlyphDevice());
	const FVector2D Sz = GlyphKey(Key, X, Y, Px, C, Align);
	if (bHold) HoldMark(X - (float)Sz.X * Align, Y, (float)Sz.X, (float)Sz.Y, C, Hold01);
	return Sz;
}

FVector2D FDragonPainter::GlyphKey(const FKey& Key, float X, float Y, float Px, const FLinearColor& C, float Align)
{
	FGlyphLook L;
	ResolveGlyph(Key, Px, L);
	const float GX = X - L.W * Align;
	switch (L.Kind)
	{
	case EGlyphKind::Cell:
		Cell(EDragonTex::Glyphs, L.Cell, GX, Y, L.W, L.H, C);
		break;
	case EGlyphKind::Cap:
	{
		Cell(EDragonTex::Glyphs, L.Cell, GX, Y, L.W, L.H, C);
		// The label rect is in cap UVs; a stretched cap keeps its margins and widens the rect.
		const float CapW = L.H * (L.Cell.SizePx.Y > 0.f ? L.Cell.SizePx.X / L.Cell.SizePx.Y : 1.f);
		const float Extra = L.W - CapW;
		const float LX0 = GX + CapW * L.Cell.LabelUV0.X;
		const float LX1 = GX + CapW * L.Cell.LabelUV1.X + Extra;
		const float LY0 = Y + L.H * L.Cell.LabelUV0.Y;
		const float LY1 = Y + L.H * L.Cell.LabelUV1.Y;
		TxtFont(*L.Label, (LX0 + LX1) * 0.5f, (LY0 + LY1) * 0.5f - (float)L.LabelSize.Y * 0.5f, L.LabelFont, C, 0.5f, EDragonTextFx::None);
		break;
	}
	case EGlyphKind::Box:
	{
		// No atlas: a hairline keycap drawn here, label centred (reads the same as the art).
		const FLinearColor Frame = WithA(C, 0.75f);
		Line(GX, Y + 0.5f, GX + L.W, Y + 0.5f, Frame);
		Line(GX, Y + L.H - 0.5f, GX + L.W, Y + L.H - 0.5f, Frame);
		Line(GX + 0.5f, Y, GX + 0.5f, Y + L.H, Frame);
		Line(GX + L.W - 0.5f, Y, GX + L.W - 0.5f, Y + L.H, Frame);
		TxtFont(*L.Label, GX + L.W * 0.5f, Y + L.H * 0.5f - (float)L.LabelSize.Y * 0.5f, L.LabelFont, C, 0.5f, EDragonTextFx::None);
		break;
	}
	default:
	{
		// Unbound: a dash in a soft Faint chip. An empty hairline cap read as a texture that failed to
		// load (round 2, item 5); the dash says "no key" in so many words.
		const FLinearColor Fa = FDragonUIStyle::Color(EDragonColor::Faint, C.A);
		Pill(GX, Y + L.H * 0.12f, L.W, L.H * 0.76f, WithA(Fa, 0.28f), FLinearColor::Transparent);
		const FSlateFontInfo DashFont = FDragonUIStyle::FaceFont(EDragonFace::BarlowSemiBold, FMath::Max(13.f, Px * 0.56f));
		const FVector2D DS = DragonWidgets::MeasureFont(TEXT("\u2014"), DashFont);
		TxtFont(TEXT("\u2014"), GX + L.W * 0.5f, Y + (L.H - (float)DS.Y) * 0.5f, DashFont, Fa, 0.5f, EDragonTextFx::None);
		break;
	}
	}
	return FVector2D(L.W, L.H);
}

void FDragonPainter::HoldMark(float X, float Y, float InW, float InH, const FLinearColor& C, float Hold01)
{
	// A hairline under the glyph that fills left to right, for every glyph shape: the ring round a
	// single key read as a radio button (art-direction round 1, items 8 and 14).
	// Only while a hold is under way: a permanent track under every hold key in a footer read as a
	// stray underline (round 2, item 16).
	if (Hold01 <= 0.f) return;
	const float LY = Y + InH + 3.f;
	Line(X, LY, X + InW, LY, WithA(C, 0.3f), 1.5f);
	if (Hold01 > 0.f) Line(X, LY, X + InW * FMath::Clamp(Hold01, 0.f, 1.f), LY, FDragonUIStyle::Color(EDragonColor::Ember, C.A), 2.f);
}

// --- Hall furniture -------------------------------------------------------------------------------

void FDragonPainter::Panel(float X, float Y, float InW, float InH, float PanelAlpha, bool bHero)
{
	// Without the blur behind it (Low quality) the glass is denser, so the world never reads through.
	FLinearColor Glass = FDragonUIStyle::Color(EDragonColor::Glass);
	if (FDragonUIStyle::IsLowQuality()) Glass.A = FMath::Max(Glass.A, 0.94f);
	Rect(X, Y, InW, InH, FDragonUIStyle::WithAlpha(Glass, PanelAlpha));
	// Light on glass: a soft lift fading down from the top edge.
	RectV(X, Y, InW, FMath::Min(InH * 0.3f, 48.f), FLinearColor(1.f, 1.f, 1.f, 0.03f * PanelAlpha), FLinearColor(1.f, 1.f, 1.f, 0.f));
	// One ornament per edge: a BronzeDim hairline on the top and bottom edges only, fading out at
	// both ends so it reads as inlay, not a box.
	const FLinearColor Edge = FDragonUIStyle::Color(EDragonColor::Bronze, 0.35f * PanelAlpha);
	const FLinearColor EdgeClear = FDragonUIStyle::WithAlpha(Edge, 0.f);
	const float Fade = FMath::Min(96.f, InW * 0.2f);
	const float EdgeYs[2] = { Y, Y + InH - 1.f };
	for (const float EY : EdgeYs)
	{
		RectH(X, EY, Fade, 1.f, EdgeClear, Edge);
		Rect(X + Fade, EY, InW - 2.f * Fade, 1.f, Edge);
		RectH(X + InW - Fade, EY, Fade, 1.f, Edge, EdgeClear);
	}
	if (bHero) Corners(X, Y, InW, InH, 32.f, FDragonUIStyle::Color(EDragonColor::Bronze, 0.85f * PanelAlpha));
}

void FDragonPainter::Corners(float X, float Y, float InW, float InH, float CornerPx, const FLinearColor& C)
{
	// Corner.png's knot sits at its top-left; the others are the same image mirrored by UV.
	const float Cn = CornerPx;
	Img(EDragonTex::Corner, X - 2.f, Y - 2.f, Cn, Cn, C, FVector2D(0, 0), FVector2D(1, 1));
	Img(EDragonTex::Corner, X + InW - Cn + 2.f, Y - 2.f, Cn, Cn, C, FVector2D(1, 0), FVector2D(0, 1));
	Img(EDragonTex::Corner, X - 2.f, Y + InH - Cn + 2.f, Cn, Cn, C, FVector2D(0, 1), FVector2D(1, 0));
	Img(EDragonTex::Corner, X + InW - Cn + 2.f, Y + InH - Cn + 2.f, Cn, Cn, C, FVector2D(1, 1), FVector2D(0, 0));
}

void FDragonPainter::Pill(float X, float Y, float InW, float InH, const FLinearColor& Fill, const FLinearColor& Caps)
{
	const FLinearColor Col = Apply(Fill);
	if (Col.A > KMinA && InW > 0.f && InH > 0.f)
	{
		FSlateBrush B = RoundTemplate();
		const float R = InH * 0.5f;
		B.OutlineSettings.CornerRadii = FVector4(R, R, R, R);
		FSlateDrawElement::MakeBox(Out, CurrentLayer, PaintRect(X, Y, InW, InH), &B, ESlateDrawEffect::None, Col);
		++Elements;
	}
	// Bronze diamond caps inside the rounded ends: the pill's only ornament.
	const float CY = Y + InH * 0.5f;
	const float Inset = FMath::Max(8.f, InH * 0.32f);
	Diamond(X + Inset, CY, 3.5f, Caps, true);
	Diamond(X + InW - Inset, CY, 3.5f, Caps, true);
}
