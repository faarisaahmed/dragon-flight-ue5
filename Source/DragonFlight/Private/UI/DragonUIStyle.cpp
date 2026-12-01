#include "UI/DragonUIStyle.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUITune.h"
#include "Brushes/SlateColorBrush.h"
#include "Brushes/SlateNoResource.h"
#include "Fonts/CompositeFont.h"
#include "Fonts/SlateFontInfo.h"
#include "Styling/CoreStyle.h"
#include "Styling/SlateTypes.h"
#include "Internationalization/Text.h"
#include "Misc/DateTime.h"
#include "Misc/Paths.h"
#include "Engine/Engine.h"
#include "GameFramework/GameUserSettings.h"

// The look, in one place (IMPL_M1C §4). Everything here is cached and rebuilt only when
// Invalidate() runs (a settings change in the Style/Access/Hud groups) or Tune.json reloads, because
// the HUD asks for colours and fonts hundreds of times a frame and must not allocate while painting.

namespace
{
	// ------------------------------------------------------------------------------------------
	// Colour tokens (IMPL_M1C §4.1). Hex digits are sRGB, exactly SYS_UI §1.3's table (see the header).
	// ------------------------------------------------------------------------------------------
	struct FTokenDef
	{
		const TCHAR* Name;
		const TCHAR* Hex;
		float Alpha;
	};

	const FTokenDef GTokens[] =
	{
		{ TEXT("Night"),       TEXT("05080C"), 1.f },
		// Glass a touch above SYS_UI's 030508 so a panel over a dark scene still reads as smoked glass,
		// not a hole; 0.90 because the world under it is blurred (Low quality raises it, see Scrim boost).
		{ TEXT("Glass"),       TEXT("0A0E13"), 0.90f },
		{ TEXT("Scrim"),       TEXT("000306"), 0.62f },
		{ TEXT("Frost"),       TEXT("EDF2F5"), 0.96f },
		{ TEXT("Mist"),        TEXT("B8C4CC"), 0.90f },   // sRGB decode darkened it: 0.78 -> 0.90 keeps it readable on the world
		{ TEXT("Faint"),       TEXT("B8C4CC"), 0.52f },
		{ TEXT("Bronze"),      TEXT("CCA36B"), 0.95f },
		{ TEXT("BronzeDim"),   TEXT("CCA36B"), 0.45f },
		{ TEXT("Ember"),       TEXT("FF9A4D"), 1.f },
		{ TEXT("Plasma"),      TEXT("8FB3FF"), 1.f },
		{ TEXT("Amber"),       TEXT("F0B44A"), 1.f },
		{ TEXT("Madder"),      TEXT("D9503A"), 1.f },
		{ TEXT("Rope"),        TEXT("C9B48A"), 1.f },
		{ TEXT("Moss"),        TEXT("9CC48A"), 1.f },
		{ TEXT("Woad"),        TEXT("5D86B8"), 1.f },
		{ TEXT("Vellum"),      TEXT("E8DCC2"), 1.f },
		{ TEXT("VellumShade"), TEXT("D6C6A3"), 1.f },
		{ TEXT("Ink"),         TEXT("2A2219"), 1.f },
		{ TEXT("InkFaded"),    TEXT("5B4C3B"), 1.f },
		{ TEXT("WoadInk"),     TEXT("2F4E73"), 1.f },
		{ TEXT("MadderInk"),   TEXT("9C3B2A"), 1.f },
		{ TEXT("OchreWash"),   TEXT("C79A4A"), 0.5f },
		{ TEXT("Verdigris"),   TEXT("4F8A7A"), 1.f },
		{ TEXT("Shadow"),      TEXT("000000"), 0.45f },
		{ TEXT("Hairline"),    TEXT("FFFFFF"), 0.10f },
	};
	static_assert(UE_ARRAY_COUNT(GTokens) == (int32)EDragonColor::Count, "one token definition per EDragonColor");

	// Speaker colours: today's six (ADragonHUD::DrawCinema), none of them a threat colour.
	// Round 2 (item 20): 8FB3FF was Plasma and 9ECC8F sat beside Moss (success), so two speakers wore
	// semantic colours; these six are warm and cool neutrals that mean nothing else on the screen.
	const TCHAR* const GSpeakerHex[6] = { TEXT("CCA36B"), TEXT("A7C1D9"), TEXT("E3B7A0"), TEXT("D9B3E6"), TEXT("C8C1B0"), TEXT("F2D98C") };

	// ------------------------------------------------------------------------------------------
	// Type (IMPL_M1C §4.2), in EDragonType order.
	// ------------------------------------------------------------------------------------------
	const FDragonTypeSpec GTypes[] =
	{
		{ EDragonFace::Marcellus,          72.f,  60, 1.00f, false },  // Display
		{ EDragonFace::Marcellus,          54.f,  40, 1.00f, false },  // Banner
		{ EDragonFace::Marcellus,          40.f,  30, 1.10f, false },  // H1
		{ EDragonFace::Marcellus,          28.f,  20, 1.15f, false },  // H2
		{ EDragonFace::Marcellus,          20.f,  40, 1.20f, false },  // H3
		{ EDragonFace::BarlowCondSemiBold, 14.f, 240, 1.20f, true },   // Eyebrow
		{ EDragonFace::Barlow,             18.f,   0, 1.35f, false },  // Body
		{ EDragonFace::BarlowMedium,       18.f,   0, 1.35f, false },  // BodyStrong
		{ EDragonFace::Barlow,             15.f,  10, 1.30f, false },  // Small
		{ EDragonFace::BarlowCond,         13.f, 120, 1.20f, true },   // Micro
		{ EDragonFace::BarlowCondSemiBold, 64.f,   0, 1.00f, false },  // NumeralXL
		{ EDragonFace::BarlowCondSemiBold, 24.f,   0, 1.00f, false },  // Numeral
		{ EDragonFace::Garamond,           21.f,   0, 1.45f, false },  // Prose
		{ EDragonFace::GaramondItalic,     21.f,   0, 1.45f, false },  // ProseItalic
		{ EDragonFace::GaramondMedium,     30.f,   0, 1.30f, false },  // Subtitle
		{ EDragonFace::Marcellus,          20.f, 120, 1.20f, true },   // MenuItem
	};
	static_assert(UE_ARRAY_COUNT(GTypes) == (int32)EDragonType::Count, "one type spec per EDragonType");

	const TCHAR* const GFaceFiles[] =
	{
		TEXT("MarcellusSC-Regular.ttf"),
		TEXT("Barlow-Regular.ttf"),
		TEXT("Barlow-Medium.ttf"),
		TEXT("Barlow-SemiBold.ttf"),
		TEXT("BarlowCondensed-Medium.ttf"),
		TEXT("BarlowCondensed-SemiBold.ttf"),
		TEXT("EBGaramond-Regular.ttf"),
		TEXT("EBGaramond-Italic.ttf"),
		TEXT("EBGaramond-Medium.ttf"),
		TEXT("NotoSansRunic-Regular.ttf"),
	};
	static_assert(UE_ARRAY_COUNT(GFaceFiles) == (int32)EDragonFace::Count, "one file per EDragonFace");

	constexpr int32 NumTokens = (int32)EDragonColor::Count;
	constexpr int32 NumFaces = (int32)EDragonFace::Count;
	constexpr int32 NumTypes = (int32)EDragonType::Count;

	/** Everything cached, behind one function so nothing is built before the engine is up. */
	struct FStyleState
	{
		uint32 Serial = 1;

		// fonts: composite fonts live for the whole run (the Slate font cache keys glyphs by them)
		TSharedPtr<const FCompositeFont> Faces[NumFaces];
		bool bFaceBuilt[NumFaces] = {};
		int8 FaceExists[NumFaces] = { -1, -1, -1, -1, -1, -1, -1, -1, -1, -1 };
		bool bMissingLogged[NumFaces] = {};

		// type fonts for the default size: [type][0 scaled, 1 unscaled]
		FSlateFontInfo TypeFonts[NumTypes][2];
		bool bTypeFont[NumTypes][2] = {};
		uint32 TypeFontSerial = 0;

		// text block styles; retired ones are kept (a widget may still point at one until it rebuilds)
		TMap<uint32, TSharedRef<FTextBlockStyle>> TextStyles;
		TArray<TSharedRef<FTextBlockStyle>> Retired;
		uint32 TextStyleSerial = 0;

		// colours after remap/contrast/tune
		FLinearColor Colors[NumTokens];
		uint32 ColorSerial = 0;
		uint32 ColorTuneSerial = MAX_uint32;
	};

	FStyleState& State()
	{
		static FStyleState S;
		return S;
	}

	/** Hex digit value, -1 when not a hex digit. */
	int32 HexDigit(TCHAR C)
	{
		if (C >= '0' && C <= '9') return C - '0';
		if (C >= 'a' && C <= 'f') return C - 'a' + 10;
		if (C >= 'A' && C <= 'F') return C - 'A' + 10;
		return -1;
	}

	/** The token's colour after Tune.json, high contrast and the colour-blind remap (in that order: accessibility wins). */
	FLinearColor ResolveToken(int32 Index, const FDragonUISettings& Set)
	{
		const FTokenDef& D = GTokens[Index];
		FLinearColor C = FDragonUIStyle::Token(D.Hex, D.Alpha);
		C = FDragonUITune::Color(FName(*FString::Printf(TEXT("Color.%s"), D.Name)), C);

		const EDragonColor T = (EDragonColor)Index;
		if (Set.bHighContrast)
		{
			// SYS_UI §1.3 contrast floor: the faint and secondary text and the panel glass get denser.
			if (T == EDragonColor::Faint) C.A = 0.72f;
			else if (T == EDragonColor::Mist) C.A = 1.f;
			else if (T == EDragonColor::Glass) C.A = 0.97f;
		}
		if (Set.ColourBlind != EDragonColourBlind::Off && (T == EDragonColor::Amber || T == EDragonColor::Madder || T == EDragonColor::Moss))
		{
			const bool bTritan = Set.ColourBlind == EDragonColourBlind::Tritan;
			const TCHAR* Hex = nullptr;
			if (T == EDragonColor::Amber) Hex = bTritan ? TEXT("FF9AB0") : TEXT("FFD84F");
			else if (T == EDragonColor::Madder) Hex = bTritan ? TEXT("E0302A") : TEXT("FF4FD8");
			else Hex = bTritan ? TEXT("7FE0A0") : TEXT("4FB3FF");
			C = FDragonUIStyle::Token(Hex, C.A);
		}
		return C;
	}

	void EnsureColors()
	{
		FStyleState& S = State();
		const uint32 TuneSerial = FDragonUITune::GetSerial();
		if (S.ColorSerial == S.Serial && S.ColorTuneSerial == TuneSerial) return;
		const FDragonUISettings& Set = FDragonUISettings::Get();
		for (int32 i = 0; i < NumTokens; ++i) S.Colors[i] = ResolveToken(i, Set);
		S.ColorSerial = S.Serial;
		S.ColorTuneSerial = TuneSerial;
	}

	FName RegularName()
	{
		static const FName N(TEXT("Regular"));
		return N;
	}

	/**
	 * The composite font of a face: the face itself, EB Garamond behind it for any glyph it lacks
	 * (ð, ǫ, Þ in place names), and Noto Sans Runic for the runic block. A missing face falls back to
	 * Barlow (logged once); nullptr only when not even Barlow is on disk (the engine font is used).
	 */
	TSharedPtr<const FCompositeFont> Composite(EDragonFace Face)
	{
		FStyleState& S = State();
		const int32 I = (int32)Face;
		if (S.bFaceBuilt[I]) return S.Faces[I];
		S.bFaceBuilt[I] = true;

		FString Path = FDragonUIStyle::FacePath(Face);
		if (!FDragonUIStyle::HasFace(Face))
		{
			if (!S.bMissingLogged[I])
			{
				S.bMissingLogged[I] = true;
				UE_LOG(LogDragon, Warning, TEXT("[UI] font %s missing: Barlow is used in its place (Content/UI/Fonts, see FONTS.md)"), GFaceFiles[I]);
			}
			Path = FDragonUIStyle::HasFace(EDragonFace::Barlow) ? FDragonUIStyle::FacePath(EDragonFace::Barlow) : FString();
		}
		if (Path.IsEmpty()) return nullptr;

		TSharedRef<FCompositeFont> CF = MakeShared<FCompositeFont>();
		CF->DefaultTypeface.AppendFont(RegularName(), Path, EFontHinting::Default, EFontLoadingPolicy::LazyLoad);
		if (FDragonUIStyle::HasFace(EDragonFace::Garamond))
		{
			CF->FallbackTypeface.Typeface.AppendFont(RegularName(), FDragonUIStyle::FacePath(EDragonFace::Garamond), EFontHinting::Default, EFontLoadingPolicy::LazyLoad);
		}
		if (FDragonUIStyle::HasFace(EDragonFace::Runic))
		{
			FCompositeSubFont& Sub = CF->SubTypefaces.AddDefaulted_GetRef();
			Sub.Typeface.AppendFont(RegularName(), FDragonUIStyle::FacePath(EDragonFace::Runic), EFontHinting::Default, EFontLoadingPolicy::LazyLoad);
			Sub.CharacterRanges.Add(FInt32Range(FInt32Range::BoundsType::Inclusive(0x16A0), FInt32Range::BoundsType::Inclusive(0x16FF)));
		}
		S.Faces[I] = CF;
		return S.Faces[I];
	}

	/** Light text over the dark registers gets a soft 1 px shadow; codex inks on vellum never do. */
	bool IsDarkRegisterToken(EDragonColor C)
	{
		return (int32)C < (int32)EDragonColor::Vellum || C == EDragonColor::Hairline;
	}

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
	}

	FText Fmt(const TCHAR* Key, const FFormatNamedArguments& Args)
	{
		return FDragonStrings::Format(FName(Key), Args);
	}

	FText Two(int32 N)
	{
		return FText::FromString(FString::Printf(TEXT("%02d"), N));
	}

	FText Int(int64 N, bool bGroup = true)
	{
		FNumberFormattingOptions O;
		O.SetUseGrouping(bGroup);
		O.SetMaximumFractionalDigits(0);
		return FText::AsNumber(N, &O);
	}

	FText OneDecimal(double V)
	{
		FNumberFormattingOptions O;
		O.SetUseGrouping(true);
		O.SetMinimumFractionalDigits(1);
		O.SetMaximumFractionalDigits(1);
		return FText::AsNumber(V, &O);
	}
}

// ------------------------------------------------------------------------------------------------
// colours
// ------------------------------------------------------------------------------------------------

FLinearColor FDragonUIStyle::Color(EDragonColor Token, float AlphaMul)
{
	const int32 I = (int32)Token;
	if (I < 0 || I >= NumTokens) return FLinearColor(1.f, 0.f, 1.f, AlphaMul);
	EnsureColors();
	FLinearColor C = State().Colors[I];
	C.A *= AlphaMul;
	return C;
}

FLinearColor FDragonUIStyle::Token(const TCHAR* Hex, float Alpha)
{
	// sRGB, as SYS_UI §1.3 writes it (its contrast figures are sRGB sums): "CCA36B" decodes through
	// FColor to linear (0.60, 0.37, 0.15) and Slate re-encodes it to exactly #CCA36B on screen. Reading
	// the digits as linear (the first M1C pass) washed every dark toward slate and every pigment
	// toward pastel. Alpha is coverage and stays linear.
	if (!Hex) return FLinearColor(1.f, 0.f, 1.f, Alpha);
	if (Hex[0] == '#') ++Hex;
	const int32 Len = FCString::Strlen(Hex);
	if (Len != 6 && Len != 8) return FLinearColor(1.f, 0.f, 1.f, Alpha);
	uint8 Ch[4] = { 0, 0, 0, 255 };
	for (int32 c = 0; c < Len / 2; ++c)
	{
		const int32 Hi = HexDigit(Hex[c * 2]), Lo = HexDigit(Hex[c * 2 + 1]);
		if (Hi < 0 || Lo < 0) return FLinearColor(1.f, 0.f, 1.f, Alpha);
		Ch[c] = (uint8)(Hi * 16 + Lo);
	}
	FLinearColor C = FLinearColor::FromSRGBColor(FColor(Ch[0], Ch[1], Ch[2], 255));
	C.A = (Ch[3] / 255.f) * Alpha;
	return C;
}

FLinearColor FDragonUIStyle::SpeakerColor(int32 Index)
{
	return Token(GSpeakerHex[((Index % 6) + 6) % 6], 0.95f);
}

// ------------------------------------------------------------------------------------------------
// type
// ------------------------------------------------------------------------------------------------

const FDragonTypeSpec& FDragonUIStyle::TypeSpec(EDragonType Type)
{
	const int32 I = FMath::Clamp((int32)Type, 0, NumTypes - 1);
	return GTypes[I];
}

FSlateFontInfo FDragonUIStyle::Font(EDragonType Type, float PxOverride, bool bIgnoreTextScale)
{
	const FDragonTypeSpec& Spec = TypeSpec(Type);
	if (PxOverride > 0.f)
	{
		return FaceFont(Spec.Face, PxOverride * (bIgnoreTextScale ? 1.f : TextScale()), Spec.Tracking);
	}
	// The default sizes are cached per style serial: the HUD asks for these every frame.
	FStyleState& S = State();
	if (S.TypeFontSerial != S.Serial)
	{
		FMemory::Memzero(S.bTypeFont, sizeof(S.bTypeFont));
		S.TypeFontSerial = S.Serial;
	}
	const int32 T = FMath::Clamp((int32)Type, 0, NumTypes - 1);
	const int32 K = bIgnoreTextScale ? 1 : 0;
	if (!S.bTypeFont[T][K])
	{
		S.TypeFonts[T][K] = FaceFont(Spec.Face, Spec.Px * (bIgnoreTextScale ? 1.f : TextScale()), Spec.Tracking);
		S.bTypeFont[T][K] = true;
	}
	return S.TypeFonts[T][K];
}

FSlateFontInfo FDragonUIStyle::FaceFont(EDragonFace Face, float Px, int32 Tracking)
{
	// Slate sizes are points at 96 dpi: px = pt x 96/72, so pt = px x 0.75 (the DPI curve then
	// scales the 1080-reference layout to the screen).
	const float Pt = FMath::Max(1.f, Px * 0.75f);
	TSharedPtr<const FCompositeFont> CF = Composite(Face);
	FSlateFontInfo F = CF.IsValid() ? FSlateFontInfo(CF, Pt, RegularName()) : FCoreStyle::GetDefaultFontStyle(RegularName(), Pt);
	F.LetterSpacing = Tracking;
	return F;
}

FSlateFontInfo FDragonUIStyle::WithOutline(FSlateFontInfo Font, float Alpha)
{
	// 1 px at every size (SYS_UI §1.3): the 2 px rim of round 1 read as a cartoon sticker on large
	// type (round 2, item 4). The soft drop shadow the painter lays under it does the separating
	// over bright cloud; high contrast keeps a heavy 3 px rim.
	const bool bHigh = FDragonUISettings::Get().bHighContrast;
	Font.OutlineSettings.OutlineSize = bHigh ? 3 : 1;
	Font.OutlineSettings.OutlineColor = FLinearColor(0.f, 0.f, 0.f, bHigh ? FMath::Max(Alpha, 0.85f) : Alpha);
	return Font;
}

bool FDragonUIStyle::IsSerifFont(const FSlateFontInfo& Font)
{
	const FCompositeFont* CF = Font.CompositeFont.Get();
	if (!CF) return false;
	return CF == Composite(EDragonFace::Garamond).Get() || CF == Composite(EDragonFace::GaramondItalic).Get() || CF == Composite(EDragonFace::GaramondMedium).Get();
}

const FTextBlockStyle& FDragonUIStyle::TextStyle(EDragonType Type, EDragonColor Color)
{
	FStyleState& S = State();
	if (S.TextStyleSerial != S.Serial)
	{
		for (TPair<uint32, TSharedRef<FTextBlockStyle>>& Pair : S.TextStyles) S.Retired.Add(Pair.Value);
		S.TextStyles.Reset();
		S.TextStyleSerial = S.Serial;
		// A handful of settings changes per session: the graveyard stays small, and it means no widget
		// that still holds an old style pointer can ever read freed memory.
	}
	const uint32 Key = ((uint32)Type << 8) | (uint32)Color;
	if (const TSharedRef<FTextBlockStyle>* Found = S.TextStyles.Find(Key)) return Found->Get();

	const FDragonTypeSpec& Spec = TypeSpec(Type);
	TSharedRef<FTextBlockStyle> St = MakeShared<FTextBlockStyle>();
	St->SetFont(Font(Type));
	St->SetColorAndOpacity(FSlateColor(FDragonUIStyle::Color(Color)));
	if (IsDarkRegisterToken(Color))
	{
		St->SetShadowOffset(FVector2D(0.0, 1.0));
		St->SetShadowColorAndOpacity(FDragonUIStyle::Color(EDragonColor::Shadow, 0.7f));
	}
	else
	{
		St->SetShadowOffset(FVector2D::ZeroVector);
		St->SetShadowColorAndOpacity(FLinearColor::Transparent);
	}
	St->SetTransformPolicy(Spec.bUpper ? ETextTransformPolicy::ToUpper : ETextTransformPolicy::None);
	St->SetHighlightColor(FDragonUIStyle::Color(EDragonColor::Ember));
	S.TextStyles.Add(Key, St);
	return St.Get();
}

FText FDragonUIStyle::Cased(EDragonType Type, const FText& Text)
{
	return TypeSpec(Type).bUpper ? Text.ToUpper() : Text;
}

FString FDragonUIStyle::Cased(EDragonType Type, const FString& Text)
{
	return TypeSpec(Type).bUpper ? Text.ToUpper() : Text;
}

float FDragonUIStyle::SubtitlePx()
{
	static const float Sizes[] = { 26.f, 30.f, 36.f, 44.f };
	const int32 I = FMath::Clamp((int32)FDragonUISettings::Get().SubtitleSize, 0, 3);
	return Sizes[I] * TextScale();
}

float FDragonUIStyle::TextScale()
{
	return FMath::Clamp(FDragonUISettings::Get().TextScale, 0.8f, 1.5f);
}

// ------------------------------------------------------------------------------------------------
// spacing and motion
// ------------------------------------------------------------------------------------------------

float FDragonUIStyle::Space(EDragonSpace Token)
{
	static const FDragonTuned Tuned[] =
	{
		FDragonTuned(TEXT("Space.Hair"), 1.f),
		FDragonTuned(TEXT("Space.XXS"), 4.f),
		FDragonTuned(TEXT("Space.XS"), 8.f),
		FDragonTuned(TEXT("Space.S"), 12.f),
		FDragonTuned(TEXT("Space.M"), 16.f),
		FDragonTuned(TEXT("Space.L"), 24.f),
		FDragonTuned(TEXT("Space.XL"), 32.f),
		FDragonTuned(TEXT("Space.XXL"), 48.f),
		FDragonTuned(TEXT("Space.Gutter"), 96.f),   // front end + hub (round 1, item 6); the HUD keeps its own 64 (Region.X, Instr.X)
		FDragonTuned(TEXT("Space.RowH"), 52.f),
		FDragonTuned(TEXT("Space.ListRowH"), 44.f),
		FDragonTuned(TEXT("Space.ContentTop"), 232.f),
	};
	static_assert(UE_ARRAY_COUNT(Tuned) == (int32)EDragonSpace::Count, "one tuned spacing per EDragonSpace");
	const int32 I = FMath::Clamp((int32)Token, 0, (int32)EDragonSpace::Count - 1);
	float V = Tuned[I].Get();
	if (Token == EDragonSpace::Gutter)
	{
		// The safe-area setting (85-100 %) is a title-safe box: the side margin grows by the inset
		// it asks for, on the 1920-wide reference.
		V += (1.f - FMath::Clamp(FDragonUISettings::Get().SafeArea, 0.85f, 1.f)) * 960.f;
	}
	return V;
}

FMargin FDragonUIStyle::Pad(EDragonSpace Horizontal, EDragonSpace Vertical)
{
	return FMargin(Space(Horizontal), Space(Vertical));
}

float FDragonUIStyle::Motion(EDragonMotion Token)
{
	static const FDragonTuned Tuned[] =
	{
		FDragonTuned(TEXT("Motion.Micro"), 120.f),
		FDragonTuned(TEXT("Motion.Small"), 200.f),
		FDragonTuned(TEXT("Motion.Panel"), 280.f),
		FDragonTuned(TEXT("Motion.Screen"), 420.f),
		FDragonTuned(TEXT("Motion.HudIn"), 180.f),
		FDragonTuned(TEXT("Motion.HudOut"), 900.f),
		FDragonTuned(TEXT("Motion.BannerIn"), 600.f),
		FDragonTuned(TEXT("Motion.BannerOut"), 1200.f),
		FDragonTuned(TEXT("Motion.InkDraw"), 360.f),
		FDragonTuned(TEXT("Motion.Stagger"), 40.f),
	};
	static_assert(UE_ARRAY_COUNT(Tuned) == (int32)EDragonMotion::Count, "one tuned duration per EDragonMotion");
	const int32 I = FMath::Clamp((int32)Token, 0, (int32)EDragonMotion::Count - 1);
	if (IsReducedMotion())
	{
		// SYS_UI §1.5: every slide, scale, rise and draw becomes a 120 ms crossfade, and lists no longer
		// cascade. Context fades and banners are colour changes, so they keep their timing.
		switch (Token)
		{
		case EDragonMotion::Small:
		case EDragonMotion::Panel:
		case EDragonMotion::Screen:
		case EDragonMotion::InkDraw:
			return 0.12f;
		case EDragonMotion::Stagger:
			return 0.f;
		default:
			break;
		}
	}
	return FMath::Max(0.f, Tuned[I].Get()) / 1000.f;
}

bool FDragonUIStyle::IsLowQuality()
{
	const UGameUserSettings* S = GEngine ? GEngine->GetGameUserSettings() : nullptr;
	return S && S->GetOverallScalabilityLevel() == 0;
}

bool FDragonUIStyle::IsReducedMotion()
{
	return FDragonUISettings::Get().bReduceMotion;
}

// ------------------------------------------------------------------------------------------------
// brushes, names, lifetime
// ------------------------------------------------------------------------------------------------

const FSlateBrush* FDragonUIStyle::White()
{
	static const FSlateColorBrush Brush(FLinearColor::White);
	return &Brush;
}

const FSlateBrush* FDragonUIStyle::None()
{
	static const FSlateNoResource Brush;
	return &Brush;
}

FText FDragonUIStyle::GameTitle()
{
	// THE ONLY place the title comes from (ROADMAP Q3 is open): DragonUI.csv "story.title".
	return FDragonStrings::Get(FName(TEXT("story.title")));
}

FText FDragonUIStyle::TagLine()
{
	return FDragonStrings::Get(FName(TEXT("ui.title.tagline")));
}

void FDragonUIStyle::Invalidate()
{
	FStyleState& S = State();
	++S.Serial;
	if (S.Serial == 0) S.Serial = 1;   // 0 never matches a widget's "not cached yet"
}

uint32 FDragonUIStyle::GetSerial()
{
	return State().Serial;
}

FString FDragonUIStyle::FacePath(EDragonFace Face)
{
	const int32 I = FMath::Clamp((int32)Face, 0, NumFaces - 1);
	return FPaths::ProjectContentDir() / TEXT("UI/Fonts") / GFaceFiles[I];
}

bool FDragonUIStyle::HasFace(EDragonFace Face)
{
	FStyleState& S = State();
	const int32 I = FMath::Clamp((int32)Face, 0, NumFaces - 1);
	if (S.FaceExists[I] < 0) S.FaceExists[I] = FPaths::FileExists(FacePath(Face)) ? 1 : 0;
	return S.FaceExists[I] == 1;
}

// ------------------------------------------------------------------------------------------------
// FDragonUIFormat
// ------------------------------------------------------------------------------------------------

FText FDragonUIFormat::Distance(float Metres)
{
	const double M = FMath::Abs((double)Metres);
	FFormatNamedArguments A;
	if (FDragonUISettings::Get().Units == EDragonUnits::Imperial)
	{
		const double Ft = M * 3.28084;
		if (Ft < 3000.0)
		{
			A.Add(TEXT("n"), Int(FMath::RoundToInt64(Ft / 10.0) * 10));
			return Fmt(TEXT("ui.fmt.ft"), A);
		}
		const double Mi = M / 1609.344;
		A.Add(TEXT("n"), Mi < 10.0 ? OneDecimal(Mi) : Int(FMath::RoundToInt64(Mi)));
		return Fmt(TEXT("ui.fmt.mi"), A);
	}
	if (M < 1000.0)
	{
		// whole tens beyond 100 m: a readout that ticks by single metres at speed is noise
		const int64 R = M < 100.0 ? FMath::RoundToInt64(M) : FMath::RoundToInt64(M / 10.0) * 10;
		A.Add(TEXT("n"), Int(R));
		return Fmt(TEXT("ui.fmt.m"), A);
	}
	const double Km = M / 1000.0;
	A.Add(TEXT("n"), Km < 100.0 ? OneDecimal(Km) : Int(FMath::RoundToInt64(Km)));
	return Fmt(TEXT("ui.fmt.km"), A);
}

int32 FDragonUIFormat::SpeedValue(float MetresPerSecond)
{
	const float V = FMath::Abs(MetresPerSecond);
	// MPH is the canvas HUD's own conversion (m/s / 0.44704), so the numbers do not move.
	if (FDragonUISettings::Get().Units == EDragonUnits::Metric) return FMath::RoundToInt(V * 3.6f);
	return FMath::RoundToInt(V / 0.44704f);
}

FText FDragonUIFormat::SpeedUnit()
{
	return Str(FDragonUISettings::Get().Units == EDragonUnits::Metric ? TEXT("ui.fmt.kmh") : TEXT("ui.fmt.mph"));
}

FText FDragonUIFormat::Altitude(float Metres)
{
	FFormatNamedArguments A;
	if (FDragonUISettings::Get().Units == EDragonUnits::Imperial)
	{
		A.Add(TEXT("n"), Int(FMath::RoundToInt64(Metres * 3.28084)));
		return Fmt(TEXT("ui.fmt.ft"), A);
	}
	A.Add(TEXT("n"), Int(FMath::RoundToInt64(Metres)));
	return Fmt(TEXT("ui.fmt.m"), A);
}

FText FDragonUIFormat::Clock(float Hours)
{
	const int32 Total = ((FMath::FloorToInt(Hours * 60.f) % 1440) + 1440) % 1440;
	const int32 H = Total / 60, M = Total % 60;
	FFormatNamedArguments A;
	A.Add(TEXT("mm"), Two(M));
	if (FDragonUISettings::Get().bClock24)
	{
		A.Add(TEXT("hh"), Two(H));
		return Fmt(TEXT("ui.fmt.clock24"), A);
	}
	const int32 H12 = H % 12 == 0 ? 12 : H % 12;
	A.Add(TEXT("h"), FText::AsNumber(H12));
	return Fmt(H < 12 ? TEXT("ui.fmt.clock_am") : TEXT("ui.fmt.clock_pm"), A);
}

FText FDragonUIFormat::Playtime(float Seconds)
{
	const int64 Minutes = FMath::Max<int64>(0, FMath::FloorToInt64(Seconds / 60.0));
	FFormatNamedArguments A;
	A.Add(TEXT("m"), Int(Minutes % 60, false));
	if (Minutes >= 60)
	{
		A.Add(TEXT("h"), Int(Minutes / 60));
		return Fmt(TEXT("ui.fmt.playtime_hm"), A);
	}
	return Fmt(TEXT("ui.fmt.playtime_m"), A);
}

FText FDragonUIFormat::Ago(const FDateTime& UtcThen)
{
	static const TCHAR* const Dow[] = { TEXT("ui.fmt.dow.mon"), TEXT("ui.fmt.dow.tue"), TEXT("ui.fmt.dow.wed"), TEXT("ui.fmt.dow.thu"), TEXT("ui.fmt.dow.fri"), TEXT("ui.fmt.dow.sat"), TEXT("ui.fmt.dow.sun") };
	static const TCHAR* const Mon[] = { TEXT("ui.fmt.mon.1"), TEXT("ui.fmt.mon.2"), TEXT("ui.fmt.mon.3"), TEXT("ui.fmt.mon.4"), TEXT("ui.fmt.mon.5"), TEXT("ui.fmt.mon.6"),
		TEXT("ui.fmt.mon.7"), TEXT("ui.fmt.mon.8"), TEXT("ui.fmt.mon.9"), TEXT("ui.fmt.mon.10"), TEXT("ui.fmt.mon.11"), TEXT("ui.fmt.mon.12") };

	const FDateTime UtcNow = FDateTime::UtcNow();
	const double Secs = (UtcNow - UtcThen).GetTotalSeconds();
	if (Secs < 60.0) return Str(TEXT("ui.fmt.ago_now"));
	FFormatNamedArguments A;
	if (Secs < 3600.0)
	{
		A.Add(TEXT("n"), Int(FMath::FloorToInt64(Secs / 60.0)));
		return Fmt(TEXT("ui.fmt.ago_min"), A);
	}
	// Calendar words are about the player's own day, so compare local dates.
	const FTimespan LocalOffset = FDateTime::Now() - UtcNow;
	const FDateTime LocalThen = UtcThen + LocalOffset;
	const FDateTime LocalNow = UtcNow + LocalOffset;
	if (Secs < 6.0 * 3600.0 || LocalThen.GetDate() == LocalNow.GetDate())
	{
		A.Add(TEXT("n"), Int(FMath::FloorToInt64(Secs / 3600.0)));
		return Fmt(TEXT("ui.fmt.ago_h"), A);
	}
	if (LocalThen.GetDate() == LocalNow.GetDate() - FTimespan::FromDays(1.0)) return Str(TEXT("ui.fmt.yesterday"));
	if (Secs < 6.0 * 86400.0)
	{
		A.Add(TEXT("dow"), Str(Dow[FMath::Clamp((int32)LocalThen.GetDayOfWeek(), 0, 6)]));
		A.Add(TEXT("time"), Clock(LocalThen.GetHour() + LocalThen.GetMinute() / 60.f));
		return Fmt(TEXT("ui.fmt.weekday_time"), A);
	}
	A.Add(TEXT("d"), FText::AsNumber(LocalThen.GetDay()));
	A.Add(TEXT("mon"), Str(Mon[FMath::Clamp(LocalThen.GetMonth() - 1, 0, 11)]));
	if (LocalThen.GetYear() != LocalNow.GetYear())
	{
		A.Add(TEXT("y"), Int(LocalThen.GetYear(), false));
		return Fmt(TEXT("ui.fmt.date_year"), A);
	}
	return Fmt(TEXT("ui.fmt.date"), A);
}

FText FDragonUIFormat::Roman(int32 N)
{
	if (N <= 0) return Str(TEXT("ui.fmt.prologue"));
	static const int32 Values[] = { 1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1 };
	static const TCHAR* const Symbols[] = { TEXT("M"), TEXT("CM"), TEXT("D"), TEXT("CD"), TEXT("C"), TEXT("XC"), TEXT("L"), TEXT("XL"), TEXT("X"), TEXT("IX"), TEXT("V"), TEXT("IV"), TEXT("I") };
	FString Out;
	int32 Left = FMath::Min(N, 3999);
	for (int32 i = 0; i < UE_ARRAY_COUNT(Values); ++i)
	{
		while (Left >= Values[i])
		{
			Out += Symbols[i];
			Left -= Values[i];
		}
	}
	return FText::FromString(Out);
}

FText FDragonUIFormat::Day(int64 Day)
{
	FFormatNamedArguments A;
	A.Add(TEXT("n"), Int(Day, false));
	return Fmt(TEXT("ui.fmt.day"), A);
}

FText FDragonUIFormat::Weather(uint8 WeatherPreset)
{
	// EDragonWeather order (DragonSky.h): Clear, Fair, Overcast, Rain, Storm, Fog.
	static const TCHAR* const Keys[] = { TEXT("ui.fmt.weather.clear"), TEXT("ui.fmt.weather.fair"), TEXT("ui.fmt.weather.overcast"),
		TEXT("ui.fmt.weather.rain"), TEXT("ui.fmt.weather.storm"), TEXT("ui.fmt.weather.fog") };
	return Str(Keys[FMath::Min<int32>(WeatherPreset, 5)]);
}
