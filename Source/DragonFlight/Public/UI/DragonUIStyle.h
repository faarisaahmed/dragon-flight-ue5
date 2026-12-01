#pragma once

#include "CoreMinimal.h"
#include "Fonts/SlateFontInfo.h"
#include "Styling/SlateTypes.h"
#include "Layout/Margin.h"
#include "UI/DragonUITypes.h"

struct FSlateBrush;
struct FCompositeFont;

/**
 * The look, defined once (SYS_UI §1.2-1.5; IMPL_M1C §4 has the tables).
 *
 * COLOUR VALUES ARE sRGB, AS SYS_UI §1.3 WRITES THEM. Token("CCA36B") is FColor(CC,A3,6B) decoded to
 * linear, so Slate (which re-encodes linear to sRGB on output) shows exactly #CCA36B. The first M1C
 * pass read the digits as linear to match the old canvas HUD's numbers; on screen that lifted Glass to
 * slate and Vellum to near-white (art-direction round 1, item 1), so every register now uses the
 * spec's sRGB values and the HUD was retuned to them (Mist alpha 0.90).
 *
 * Fonts: every face is a lazily loaded FCompositeFont from Content/UI/Fonts with EB Garamond as the
 * fallback typeface (place names need ð, ǫ, Þ that Marcellus SC and Barlow may lack) and Noto Sans
 * Runic as a sub-typeface for U+16A0-16FF. Sizes are 1080-reference pixels (Slate points = px x 0.75;
 * the DPI curve scales them). The text-scale setting (80-150 %) multiplies every size here.
 *
 * Tune.json can override any colour ("Color.Ember": "FF9A4D") and the motion/spacing numbers.
 * Colour-blind modes swap Amber/Madder/Moss (SYS_UI §1.3); High contrast raises Faint and Mist.
 *
 * Game thread only (fonts and brushes are created lazily); the MoviePlayer loading screen uses
 * only what SDragonLoadingScreen copied at construction.
 */

/** Colour tokens (SYS_UI §1.3). */
enum class EDragonColor : uint8
{
	// Hall / Sky (dark)
	Night,
	Glass,
	Scrim,
	Frost,
	Mist,
	Faint,
	Bronze,
	BronzeDim,
	Ember,
	Plasma,         // the spark's tint (UI text never says "plasma")
	Amber,
	Madder,
	Rope,
	Moss,
	Woad,
	// Codex (light)
	Vellum,
	VellumShade,
	Ink,
	InkFaded,
	WoadInk,
	MadderInk,
	OchreWash,
	Verdigris,
	// structural
	Shadow,         // text outline / drop shadow: black @ 0.45
	Hairline,       // white @ 0.10: neutral rules inside panels
	Count
};

/** Font faces on disk. */
enum class EDragonFace : uint8
{
	Marcellus,              // MarcellusSC-Regular
	Barlow,                 // Barlow-Regular
	BarlowMedium,
	BarlowSemiBold,
	BarlowCond,             // BarlowCondensed-Medium
	BarlowCondSemiBold,
	Garamond,               // EBGaramond-Regular
	GaramondItalic,
	GaramondMedium,
	Runic,                  // NotoSansRunic-Regular
	Count
};

/** Type styles (SYS_UI §1.4). */
enum class EDragonType : uint8
{
	Display,        // Marcellus 72, tracking 60
	Banner,         // Marcellus 54, 40
	H1,             // Marcellus 40, 30
	H2,             // Marcellus 28, 20
	H3,             // Marcellus 20, 40
	Eyebrow,        // Barlow Cond SemiBold 14, 240, UPPER
	Body,           // Barlow 18
	BodyStrong,     // Barlow Medium 18
	Small,          // Barlow 15, 10
	Micro,          // Barlow Cond Medium 13, 120, UPPER (the floor)
	NumeralXL,      // Barlow Cond SemiBold 64
	Numeral,        // Barlow Cond SemiBold 24 (19-30: pass a size)
	Prose,          // EB Garamond 21
	ProseItalic,    // EB Garamond Italic 21
	Subtitle,       // EB Garamond Medium 30 (S 26 / M 30 / L 36 / XL 44 from the setting)
	MenuItem,       // Marcellus 20, tracking 120, UPPER (the main menu and Journey lists)
	Count
};

/** How a type style is built. */
struct DRAGONFLIGHT_API FDragonTypeSpec
{
	EDragonFace Face = EDragonFace::Barlow;
	float Px = 18.f;                // 1080-reference pixels
	int32 Tracking = 0;             // 1/1000 em (FSlateFontInfo::LetterSpacing)
	float LineHeight = 1.3f;        // multiple of the size
	bool bUpper = false;
};

/** Spacing tokens (1080-reference px). */
enum class EDragonSpace : uint8
{
	Hair,           // 1
	XXS,            // 4
	XS,             // 8
	S,              // 12
	M,              // 16
	L,              // 24
	XL,             // 32
	XXL,            // 48
	Gutter,         // 96: front end and hub side margin (x safe-area); the HUD uses 64 (SYS_UI §5.1)
	RowH,           // 52: settings / menu row height
	ListRowH,       // 44: virtualised list rows
	ContentTop,     // 232: where a front-end page's content starts under its H1 (round 2, item 13)
	Count
};

/** Motion tokens (SYS_UI §1.5). */
enum class EDragonMotion : uint8
{
	Micro,          // 120 ms hover, focus tint, toggle
	Small,          // 200 ms press, list item in, rise
	Panel,          // 280 ms tab content swap, knot turn
	Screen,         // 420 ms push/pop
	HudIn,          // 180 ms
	HudOut,         // 900 ms
	BannerIn,       // 600 ms
	BannerOut,      // 1200 ms
	InkDraw,        // 360 ms rule draw (the knot leads by 60 ms)
	Stagger,        // 40 ms per list item (capped at 8 items)
	Count
};

/** Text drawing effects. */
enum class EDragonTextFx : uint8
{
	None,
	Outline,        // 1 px black @ 0.65 plus a (0,1.5) drop shadow @ 0.6; Garamond: shadow @ 0.7 + a 1 px halo, no outline (HUD text over the world)
	Shadow          // 1 px drop shadow (panels)
};

struct DRAGONFLIGHT_API FDragonUIStyle
{
	// --- colours ----------------------------------------------------------------------------------
	/** The token after colour-blind remap, high contrast and Tune.json; A multiplied by AlphaMul. */
	static FLinearColor Color(EDragonColor Token, float AlphaMul = 1.f);
	/** Hex "RRGGBB" or "RRGGBBAA" in sRGB (as SYS_UI writes it), decoded to linear; the AA byte and Alpha are coverage. */
	static FLinearColor Token(const TCHAR* Hex, float Alpha = 1.f);
	static FLinearColor WithAlpha(FLinearColor C, float AlphaMul) { C.A *= AlphaMul; return C; }
	/** The six speaker colours for subtitles (avoid the threat tokens). */
	static FLinearColor SpeakerColor(int32 Index);

	// --- type -------------------------------------------------------------------------------------
	static const FDragonTypeSpec& TypeSpec(EDragonType Type);
	/** Font for a style; PxOverride > 0 replaces the size. Text scale applied unless bIgnoreTextScale (HUD numerals keep their size). */
	static FSlateFontInfo Font(EDragonType Type, float PxOverride = 0.f, bool bIgnoreTextScale = false);
	/** A face at a size (px), letter spacing in 1/1000 em. */
	static FSlateFontInfo FaceFont(EDragonFace Face, float Px, int32 Tracking = 0);
	/** Adds the HUD outline to a font: 1 px black @ Alpha (high contrast: 3 px, at least 0.85). */
	static FSlateFontInfo WithOutline(FSlateFontInfo Font, float Alpha = 0.65f);
	/**
	 * (Round 2) Is this one of the EB Garamond faces? Their thin strokes and closed italic counters
	 * clot under an FFontOutlineSettings outline, so the painter seats them on a shadow and halo instead.
	 */
	static bool IsSerifFont(const FSlateFontInfo& Font);
	/** A text block style (font + colour + shadow) for STextBlock/SRichTextBlock; cached per (type, colour, scale). */
	static const FTextBlockStyle& TextStyle(EDragonType Type, EDragonColor Color = EDragonColor::Frost);
	/** Applies the style's case rule (Eyebrow, Micro, MenuItem are upper case). */
	static FText Cased(EDragonType Type, const FText& Text);
	static FString Cased(EDragonType Type, const FString& Text);
	/** The subtitle size from the setting (S 26 / M 30 / L 36 / XL 44), times text scale. */
	static float SubtitlePx();
	/** The current text scale (0.8-1.5). */
	static float TextScale();

	// --- spacing and motion -----------------------------------------------------------------------
	static float Space(EDragonSpace Token);
	static FMargin Pad(EDragonSpace Horizontal, EDragonSpace Vertical);
	/** Seconds; under Reduce Motion every slide/scale/rise/draw becomes a 0.12 s crossfade (callers ask IsReducedMotion). */
	static float Motion(EDragonMotion Token);
	static bool IsReducedMotion();
	/** (Round 1) Overall scalability Low: no background blur, so panel glass is denser (0.94). */
	static bool IsLowQuality();

	// --- brushes ----------------------------------------------------------------------------------
	/** A plain white brush (tinted by the caller). */
	static const FSlateBrush* White();
	/** No brush (transparent). */
	static const FSlateBrush* None();

	// --- names ------------------------------------------------------------------------------------
	/**
	 * The game's title, from ONE place: DragonUI.csv "story.title" (working title "Gestr"; ROADMAP
	 * Q3 is still open). Never hard-code it anywhere else; the wordmark draws this string.
	 */
	static FText GameTitle();
	/** The tag line under the wordmark ("a saga of the Brimeyjar"): DragonUI.csv "ui.title.tagline". */
	static FText TagLine();

	// --- lifetime ---------------------------------------------------------------------------------
	/** Rebuilds fonts/styles after a text-scale or colour setting change, or a Tune.json reload. */
	static void Invalidate();
	/** Changes whenever Invalidate ran: widgets that cache fonts compare it in Tick. */
	static uint32 GetSerial();
	/** Content/UI/Fonts/<file> for a face, and whether it exists. */
	static FString FacePath(EDragonFace Face);
	static bool HasFace(EDragonFace Face);
};

/** Text formatting that follows the settings (units, clock) and the string tables. */
struct DRAGONFLIGHT_API FDragonUIFormat
{
	/** "820 m" / "2.4 km" (metric) or "0.6 mi" / "2,690 ft" (imperial units setting). */
	static FText Distance(float Metres);
	/** Speed number only (no unit), in the units setting: MPH (default), km/h or mph. */
	static int32 SpeedValue(float MetresPerSecond);
	/** "MPH" / "KM/H". */
	static FText SpeedUnit();
	/** Altitude number and unit: "420 m" / "1,378 ft". */
	static FText Altitude(float Metres);
	/** "06:40" or "6:40 am". */
	static FText Clock(float Hours);
	/** "7 h 12 m". */
	static FText Playtime(float Seconds);
	/** "just now", "2 h ago", "Yesterday", "Sat 14:02", "12 Mar". */
	static FText Ago(const FDateTime& UtcThen);
	/** 1 -> "I" ... 12 -> "XII"; 0 -> "Prologue" string. */
	static FText Roman(int32 N);
	/** "Day 6". */
	static FText Day(int64 Day);
	/** Display name of a weather preset (Clear, Fair...). */
	static FText Weather(uint8 WeatherPreset);
};
