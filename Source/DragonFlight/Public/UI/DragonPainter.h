#pragma once

#include "CoreMinimal.h"
#include "Layout/Geometry.h"
#include "Layout/SlateRect.h"
#include "Rendering/DrawElements.h"
#include "Styling/WidgetStyle.h"
#include "InputCoreTypes.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIAssets.h"

struct FSlateBrush;
enum class EDragonAction : uint8;

/**
 * Immediate-mode drawing over Slate (SYS_UI §1.1): ADragonHUD's Txt/Rect/Line/Img/Diamond/Panel
 * ported one to one onto FSlateDrawElement, plus what the canvas could not do (clipping, rotation,
 * arcs, proper fonts, alpha stacks). Used inside OnPaint of the leaf widgets (SDragonHudLayer,
 * SDragonChart, SDragonRule, SDragonKnot ...), so the old drawing code moves across almost verbatim.
 *
 * Coordinates are the widget's LOCAL units. With the DPI curve in DefaultEngine.ini the viewport's
 * short side is 1080 local units, so the old `* U` factor disappears: write 44.f, not 44.f * U.
 * Sizes passed for text are 1080-reference pixels (the style converts to Slate points).
 *
 * Layers: every call draws on the current layer; NextLayer() moves up (text over a panel). The
 * painter returns the highest layer used (EndLayer()) for OnPaint's return value.
 *
 * Cost: every Txt with an outline is one element; Rect/Line/Diamond one each; arcs and rings are
 * one MakeLines each. GetElementCount() feeds the `UI:` perf line (budget: 600 in the worst HUD).
 */
class DRAGONFLIGHT_API FDragonPainter
{
public:
	FDragonPainter(const FGeometry& InGeometry, const FSlateRect& InCullingRect, FSlateWindowElementList& InOut, int32 InLayer, const FWidgetStyle& InStyle);

	// --- frame ----------------------------------------------------------------------------------
	FVector2D Size() const { return LocalSize; }
	float W() const { return (float)LocalSize.X; }
	float H() const { return (float)LocalSize.Y; }
	int32 Layer() const { return CurrentLayer; }
	int32 NextLayer() { return ++CurrentLayer > MaxLayer ? (MaxLayer = CurrentLayer) : CurrentLayer; }
	int32 EndLayer() const { return MaxLayer; }
	int32 GetElementCount() const { return Elements; }
	const FGeometry& Geometry() const { return Geo; }

	// --- state stacks ---------------------------------------------------------------------------
	/** Multiplies every colour's alpha (module fades). */
	void PushAlpha(float A);
	void PopAlpha();
	float Alpha() const { return AlphaStack.Num() ? AlphaStack.Last() : 1.f; }
	/** Offsets every coordinate (rise, slides). */
	void PushOffset(const FVector2D& Offset);
	void PopOffset();
	/** Clips to a local rect (chart sheet, scroll areas). */
	void PushClip(const FSlateRect& LocalRect);
	void PopClip();

	// --- text -----------------------------------------------------------------------------------
	FVector2D Measure(const FString& S, const FSlateFontInfo& Font) const;
	FVector2D Measure(const FString& S, EDragonType Type, float PxOverride = 0.f) const;
	/** Draws text with a type style (case rule applied). Align: 0 left, 0.5 centre, 1 right, at X. Y is the top. Returns the size. */
	FVector2D Txt(const FString& S, float X, float Y, EDragonType Type, const FLinearColor& C, float Align = 0.f, EDragonTextFx Fx = EDragonTextFx::Outline, float PxOverride = 0.f);
	/** Draws text with an explicit font (as ADragonHUD::Txt did). */
	FVector2D TxtFont(const FString& S, float X, float Y, const FSlateFontInfo& Font, const FLinearColor& C, float Align = 0.f, EDragonTextFx Fx = EDragonTextFx::Outline);
	/**
	 * Numerals that never jitter (SYS_UI §1.4): every digit in a cell as wide as the widest digit
	 * of this font (measured once per font and size); other characters at their own width.
	 */
	FVector2D Digits(const FString& S, float X, float Y, EDragonType Type, const FLinearColor& C, float Align = 0.f, float PxOverride = 0.f);
	/** The width Digits() would use for S. */
	float DigitsWidth(const FString& S, EDragonType Type, float PxOverride = 0.f) const;

	// --- shapes ---------------------------------------------------------------------------------
	void Rect(float X, float Y, float W, float H, const FLinearColor& C);
	/** Vertical gradient (Top at Y, Bottom at Y+H). */
	void RectV(float X, float Y, float W, float H, const FLinearColor& Top, const FLinearColor& Bottom);
	/** (Round 2) A horizontal gradient through evenly spaced colours, as one element (no seams between cells). */
	void GradientH(float X, float Y, float W, float H, TArrayView<const FLinearColor> Colors);
	/** Horizontal gradient (the main menu's left scrim). */
	void RectH(float X, float Y, float W, float H, const FLinearColor& Left, const FLinearColor& Right);
	/**
	 * The HUD's soft dark edge band (ADragonHUD::DrawFlight): alpha AMax*(1-t)^Exponent over Height from
	 * the top (bFromTop) or up from Y0. Drawn as one gradient with matched stops: no scanlines.
	 */
	void Band(float Y0, float Height, float AMax, bool bFromTop, float Exponent = 2.f);
	/** (Round 1) A soft elliptical scrim: C at the centre falling smoothly to clear at (RX, RY); a vignette behind type. */
	void SoftEllipse(float CX, float CY, float RX, float RY, const FLinearColor& C);
	/** (Round 1) A filled rect whose edge feathers outward over Feather px to clear: drop shadows. */
	void SoftRect(float X, float Y, float W, float H, float Feather, const FLinearColor& C);
	void Line(float X0, float Y0, float X1, float Y1, const FLinearColor& C, float Thick = 1.f);
	void Lines(TArrayView<const FVector2D> Points, const FLinearColor& C, float Thick = 1.f, bool bClosed = false);
	void Diamond(float CX, float CY, float R, const FLinearColor& C, bool bFilled, float Thick = 1.2f);
	/** Arc from A0 to A1 (radians, 0 = right, clockwise on screen). Segments 0 = automatic. */
	void Arc(float CX, float CY, float R, float A0, float A1, const FLinearColor& C, float Thick = 1.f, int32 Segments = 0);
	void Ring(float CX, float CY, float R, const FLinearColor& C, float Thick = 1.f);
	/** Filled triangles: Points holds 3 per triangle. */
	void Tris(TArrayView<const FVector2D> Points, const FLinearColor& C);
	/** Filled convex polygon. */
	void Poly(TArrayView<const FVector2D> Convex, const FLinearColor& C);
	void Disc(float CX, float CY, float R, const FLinearColor& C, int32 Segments = 24);

	// --- images ---------------------------------------------------------------------------------
	void Img(EDragonTex Tex, float X, float Y, float W, float H, const FLinearColor& C,
		FVector2D UV0 = FVector2D(0.0, 0.0), FVector2D UV1 = FVector2D(1.0, 1.0), float RotDeg = 0.f);
	void ImgBrush(const FSlateBrush* Brush, float X, float Y, float W, float H, const FLinearColor& C,
		FVector2D UV0 = FVector2D(0.0, 0.0), FVector2D UV1 = FVector2D(1.0, 1.0), float RotDeg = 0.f);
	/**
	 * (M3) A textured mesh in LOCAL units (offset stack applied), one UV per vertex, triangles by index,
	 * colour multiplied by the alpha stack: FSlateDrawElement::MakeCustomVerts with the brush's resource
	 * handle. The chart's minimap disc (a 64-segment fan sampling the map heading-up) and the fog/heat
	 * overlays inside it. Nothing is drawn when the brush has no resource yet. Implemented in
	 * Private/UI/Chart/DragonPainterMesh.cpp (IMPL_M3 P7).
	 */
	void TexturedMesh(const FSlateBrush* Brush, TArrayView<const FVector2D> LocalPoints, TArrayView<const FVector2D> UVs,
		TArrayView<const uint16> Indices, const FLinearColor& C);
	/**
	 * (Round 2) An image strip as ONE element whose alpha eases in over FadeL and out over FadeR (in
	 * local units) at its ends, by vertex colour: abutting slices with their own alpha showed seams
	 * every slice (the Taken card's rope read as a barber pole: art direction round 2, item 17).
	 */
	void ImgFadeH(EDragonTex Tex, float X, float Y, float W, float H, const FLinearColor& C, FVector2D UV0, FVector2D UV1, float FadeL, float FadeR);
	/** An atlas cell (Glyphs/Icons) into a rect. */
	void Cell(EDragonTex Atlas, const FDragonAtlasCell& Cell, float X, float Y, float W, float H, const FLinearColor& C, float RotDeg = 0.f);
	/** An icon from Icons.json centred at (CX, CY), Px tall. Missing icon: a small diamond (never nothing). */
	void Icon(FName IconName, float CX, float CY, float Px, const FLinearColor& C, float RotDeg = 0.f);
	/** The knot (Knot.png) centred, rotated. */
	void Knot(float CX, float CY, float Px, const FLinearColor& C, float RotDeg = 0.f);
	/**
	 * Rule.png centred at CX with its top at Y, Width wide (height Width/16), drawn with the "ink
	 * draw" UV window widening from the centre: Draw01 0 = just the knot, 1 = the whole rule.
	 */
	void RuleInk(float CX, float Y, float Width, float Draw01, const FLinearColor& C);

	// --- input glyphs ---------------------------------------------------------------------------
	/**
	 * The glyph of an action on the current glyph device (FDragonInputPreprocessor::GetGlyphDevice):
	 * a pad glyph from Glyphs.png, or a keycap with the key's label drawn live (KeyLabel). Px is the
	 * glyph height. bHold draws the hold ring. Returns the drawn size. Unbound: "[ ]" in Faint.
	 */
	FVector2D Glyph(EDragonAction Action, float X, float Y, float Px, const FLinearColor& C, float Align = 0.f, bool bHold = false, float Hold01 = -1.f);
	FVector2D GlyphKey(const FKey& Key, float X, float Y, float Px, const FLinearColor& C, float Align = 0.f);
	/** (P3 addition) The size GlyphKey draws for Key at Px (keycaps widen with their label), without drawing: widgets' desired sizes. */
	static FVector2D GlyphSize(const FKey& Key, float Px);
	/**
	 * (P3 addition) The hold mark under a glyph drawn in (X, Y, W, H): a hairline that fills left to
	 * right (round 1: the ring read as a radio button). Hold01 >= 0 fills it; < 0 is the track only.
	 */
	void HoldMark(float X, float Y, float W, float H, const FLinearColor& C, float Hold01);

	// --- Hall furniture -------------------------------------------------------------------------
	/**
	 * Dark glass with a faint top lift and ONE ornament per edge (SYS_UI §1.2 rule 2): a 1 px BronzeDim
	 * hairline along the top and bottom edges. Ring-chain corners (32 px) only on hero surfaces
	 * (modal, Taken, title): art-direction round 1, item 4 (the old 6 px inlay frame + 46 px corners
	 * read as a picture frame).
	 */
	void Panel(float X, float Y, float W, float H, float Alpha = 1.f, bool bHero = false);
	/** Ring-chain corners only (Corner.png mirrored by UV). */
	void Corners(float X, float Y, float W, float H, float CornerPx, const FLinearColor& C);
	/** The prompt pill: black @ 0.32, bronze diamond end caps 22 px outside the text. */
	void Pill(float X, float Y, float W, float H, const FLinearColor& Fill, const FLinearColor& Caps);

	static FLinearColor WithA(FLinearColor C, float A) { C.A *= A; return C; }
	/**
	 * The drawn width of S in Font, tracking included (see EmitText). Public since round 2: layout code
	 * must measure tracked type at the width the painter sets it, not Slate's own LetterSpacing measure
	 * (a tab bar measured that way ran "MOUSE" into "GAMEPAD").
	 */
	static float TextWidth(const FString& S, const FSlateFontInfo& Font);

private:
	FPaintGeometry PaintRect(float X, float Y, float W, float H) const;
	FLinearColor Apply(const FLinearColor& C) const { FLinearColor O = C; O.A *= Alpha(); return O; }
	FVector2D Off() const { return OffsetStack.Num() ? OffsetStack.Last() : FVector2D::ZeroVector; }
	/**
	 * (Round 1) One text element, honouring Font.LetterSpacing: Slate's simple text element draws
	 * without tracking (only the measure applies it), so tracked type (Eyebrow, Micro, the title's tag
	 * line) is set a glyph at a time at cached advances.
	 */
	void EmitText(const FString& S, float X, float Y, float W, float H, const FSlateFontInfo& Font, const FLinearColor& C);
	const FGeometry& Geo;
	FSlateRect Cull;
	FSlateWindowElementList& Out;
	FWidgetStyle Style;
	FVector2D LocalSize;
	int32 CurrentLayer = 0;
	int32 MaxLayer = 0;
	int32 Elements = 0;
	TArray<float, TInlineAllocator<8>> AlphaStack;
	TArray<FVector2D, TInlineAllocator<8>> OffsetStack;
	int32 ClipDepth = 0;
};
