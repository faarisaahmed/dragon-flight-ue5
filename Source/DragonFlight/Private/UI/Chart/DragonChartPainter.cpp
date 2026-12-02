#include "UI/Chart/DragonChartPainter.h"

#include "DragonAtlasSubsystem.h"
#include "DragonCoreBridge.h"
#include "DragonFlight.h"
#include "DragonHuntSubsystem.h"
#include "DragonIds.h"
#include "DragonMarkers.h"
#include "DragonPlacesSubsystem.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonAtlasCore.h"
#include "Core/DragonPlacesCore.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Styling/SlateBrush.h"
#include "Templates/Function.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIAssets.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

// Mór's Chart, painted (IMPL_M3 §4; SYS_UI §8). One painter for the hub's sheet and the HUD's disc,
// so the two never disagree. Gather copies everything out of the game on the game thread; the two
// Paint calls only read the frame (no UObject access while painting, no string formatting).

namespace
{
	namespace Atlas = DragonCore::Atlas;
	namespace PlacesNs = DragonCore::Places;

	constexpr uint8 IslandKind = 255;                 // FDragonChartPlace::Kind for an island
	constexpr int32 TrailBuckets = 6;                 // alpha steps for the breadcrumb (one element each)
	constexpr int32 DiscSegments = 64;                // the minimap fan (SYS_UI §8.7)
	constexpr int32 MinimapTrailTail = 120;

	UDragonUIAssets* Assets()
	{
		const UObject* Ctx = (GEngine && GEngine->GameViewport) ? static_cast<const UObject*>(GEngine->GameViewport) : nullptr;
		return UDragonUIAssets::Get(Ctx);
	}

	bool HasResource(const FSlateBrush* B)
	{
		return B && B->GetDrawType() != ESlateBrushDrawType::NoDrawType && (B->GetResourceObject() || !B->GetResourceName().IsNone());
	}

	// FSlateRect's GetCenter/GetSize return the 5.x deprecation wrappers; plain doubles keep the maths unambiguous.
	double RectSide(const FSlateRect& R) { return (double)R.Right - (double)R.Left; }
	FVector2D RectCentre(const FSlateRect& R) { return FVector2D(((double)R.Left + (double)R.Right) * 0.5, ((double)R.Top + (double)R.Bottom) * 0.5); }

	/**
	 * Upper case for place names. FString::ToUpper only knows ASCII, and the isles are called Varðey
	 * and Glóðfell: Latin-1 and Latin Extended-A have regular case pairs, and ǫ/ǭ are spelled out.
	 */
	FString PlaceUpper(const FString& In)
	{
		FString Out = In;
		for (TCHAR& C : Out)
		{
			const uint32 U = (uint32)C;
			if (U >= 'a' && U <= 'z') C = (TCHAR)(U - 32);
			else if (U >= 0xE0 && U <= 0xFE && U != 0xF7) C = (TCHAR)(U - 0x20);
			else if (U >= 0x100 && U <= 0x17F && (U & 1) && U != 0x131 && U != 0x138 && U != 0x149 && U != 0x17F) C = (TCHAR)(U - 1);
			else if (U == 0x1EB || U == 0x1ED) C = (TCHAR)(U - 1);
		}
		return Out;
	}

	/** An island's name size by its radius on screen: 15-30 px; (M3 round 2) an unknown isle's quieter 12-17 px. */
	float LabelPxFor(const FDragonChartLabel& L, double TerrainSizeM, double PxPerUV)
	{
		const float Px = (float)(L.Priority / FMath::Max(TerrainSizeM, 1.0) * PxPerUV) * 0.2f;
		return L.bUnknown ? FMath::Clamp(Px * 0.6f, 12.f, 17.f) : FMath::Clamp(Px, 15.f, 30.f);
	}

	/** Label fonts by face and half-pixel size, rebuilt when the style changes (fonts are not free to make every frame). */
	FSlateFontInfo LabelFont(EDragonFace Face, float Px)
	{
		struct FEntry { EDragonFace Face; int32 HalfPx; FSlateFontInfo Font; };
		static TArray<FEntry> Cache;
		static uint32 Serial = MAX_uint32;
		static float Scale = -1.f;
		// The sheet's text follows the Text scale setting (80-150 %, SYS_UI): FaceFont alone does not apply it.
		const float TextScale = FDragonUIStyle::TextScale();
		if (Serial != FDragonUIStyle::GetSerial() || Scale != TextScale || Cache.Num() > 96)
		{
			Cache.Reset();
			Serial = FDragonUIStyle::GetSerial();
			Scale = TextScale;
		}
		const int32 Half = FMath::Max(2, FMath::RoundToInt(Px * 2.f));
		for (const FEntry& E : Cache)
			if (E.Face == Face && E.HalfPx == Half) return E.Font;
		FEntry& E = Cache.AddDefaulted_GetRef();
		E.Face = Face;
		E.HalfPx = Half;
		E.Font = FDragonUIStyle::FaceFont(Face, Half * 0.5f * TextScale);
		return E.Font;
	}

	bool ChartCell(FName Icon, FDragonAtlasCell& Out)
	{
		UDragonUIAssets* A = Assets();
		const FDragonAtlasCell* C = A ? A->ChartIconCell(Icon) : nullptr;
		if (!C || !C->bValid) return false;
		Out = *C;
		return true;
	}

	/** One chart glyph. bOutline: Eagle's Night outline (four diagonal copies; the caller draws them a layer below). */
	void IconOutline(FDragonPainter& P, FName Icon, float CX, float CY, float Px, float Alpha)
	{
		FDragonAtlasCell Cell;
		if (!ChartCell(Icon, Cell)) return;
		const FLinearColor Night = FDragonUIStyle::Color(EDragonColor::Night, 0.7f * Alpha);
		const float O = FMath::Max(1.f, Px * 0.06f);
		P.Cell(EDragonTex::ChartIcons, Cell, CX - Px * 0.5f - O, CY - Px * 0.5f - O, Px, Px, Night);
		P.Cell(EDragonTex::ChartIcons, Cell, CX - Px * 0.5f + O, CY - Px * 0.5f - O, Px, Px, Night);
		P.Cell(EDragonTex::ChartIcons, Cell, CX - Px * 0.5f - O, CY - Px * 0.5f + O, Px, Px, Night);
		P.Cell(EDragonTex::ChartIcons, Cell, CX - Px * 0.5f + O, CY - Px * 0.5f + O, Px, Px, Night);
	}

	void Icon(FDragonPainter& P, FName Icon, float CX, float CY, float Px, const FLinearColor& C)
	{
		FDragonAtlasCell Cell;
		if (ChartCell(Icon, Cell))
		{
			P.Cell(EDragonTex::ChartIcons, Cell, CX - Px * 0.5f, CY - Px * 0.5f, Px, Px, C);
			return;
		}
		// The atlas is missing (an old Content/UI): still mark the spot, never nothing.
		P.Diamond(CX, CY, Px * 0.28f, C, true);
	}

	/** The pigment of a pin's ink on each sheet (Ink: iron-gall pigments; Eagle: the Hall's brighter twins). */
	FLinearColor PinTint(Atlas::PinInk Ink, EDragonChartSheet Sheet)
	{
		if (Sheet == EDragonChartSheet::Charcoal) return FDragonUIStyle::Color(EDragonColor::Ink, 0.85f);
		const bool bEagle = Sheet == EDragonChartSheet::Eagle;
		switch (Ink)
		{
		case Atlas::PinInk::Woad: return FDragonUIStyle::Color(bEagle ? EDragonColor::Woad : EDragonColor::WoadInk);
		case Atlas::PinInk::Madder: return FDragonUIStyle::Color(bEagle ? EDragonColor::Madder : EDragonColor::MadderInk);
		case Atlas::PinInk::Ochre:
			// OchreWash is a 50 % wash; a pin needs the pigment itself.
			return bEagle ? FDragonUIStyle::Color(EDragonColor::Amber) : FDragonUITune::Color(TEXT("Color.ChartOchre"), FDragonUIStyle::Token(TEXT("8C6424")));
		case Atlas::PinInk::Ink:
		default: return FDragonUIStyle::Color(bEagle ? EDragonColor::Frost : EDragonColor::Ink);
		}
	}

	FLinearColor MarkTint(EDragonChartSheet Sheet, EDragonColor InkPigment)
	{
		return FDragonUIStyle::Color(Sheet == EDragonChartSheet::Eagle ? EDragonColor::Frost : InkPigment);
	}

	FName PinIcon(Atlas::PinShape S)
	{
		static const FName Names[(int32)Atlas::PinShape::Count] = { FName(TEXT("pin.stone")), FName(TEXT("pin.eye")), FName(TEXT("pin.knot")), FName(TEXT("pin.flame")),
			FName(TEXT("pin.tree")), FName(TEXT("pin.wave")), FName(TEXT("pin.question")), FName(TEXT("pin.cross")) };
		const int32 I = FMath::Clamp((int32)S, 0, (int32)Atlas::PinShape::Count - 1);
		return Names[I];
	}

	/** The pawn's pose for the chart: metres, UE yaw in radians. */
	bool DragonPose(UWorld* World, FVector2D& OutPosM, float& OutYawRad)
	{
		const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		const APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		if (!Pawn) return false;
		const FVector L = Pawn->GetActorLocation() / 100.0;
		OutPosM = FVector2D(L.X, L.Y);
		OutYawRad = FMath::DegreesToRadians((float)Pawn->GetActorRotation().Yaw);
		return true;
	}

	/** A display name only for ids Places.csv knows (an unknown id would show itself and warn). */
	bool NameFor(FName Id, FName NameId, FString& Out)
	{
		if (!NameId.IsNone() && FDragonIds::IsKnown(NameId)) { Out = FDragonIds::Display(NameId).ToString(); return true; }
		if (!Id.IsNone() && FDragonIds::IsKnown(Id)) { Out = FDragonIds::Display(Id).ToString(); return true; }
		return false;
	}

	/** "place_austrvarda" -> "austrvarda", "cairn_vardvik" -> "vardvik": the world flag stem (austrvarda_lit). */
	FString FlagStem(const FString& Id)
	{
		int32 Us = INDEX_NONE;
		return Id.FindChar(TEXT('_'), Us) ? Id.Mid(Us + 1) : Id;
	}

	bool IsCampId(const FString& Id)
	{
		return Id.StartsWith(TEXT("camp_")) || Id.StartsWith(TEXT("works_"));
	}

	// --- the breadcrumb ------------------------------------------------------------------------

	enum class ETrailLook : uint8 { Dashed, Soft, Charcoal };

	/**
	 * The trail as a handful of elements: each segment becomes quads (dashed on Ink/Eagle, a soft
	 * continuous stroke in charcoal) sorted into TrailBuckets alpha steps, one Tris call per step.
	 * Segments longer than BreakM (a load, a teleport) are left out.
	 */
	void PaintTrail(FDragonPainter& P, const FDragonChartFrame& F, TFunctionRef<FVector2D(const FVector2D&)> ToLocal,
		TFunctionRef<bool(const FVector2D&)> Inside, const FLinearColor& C, float Width, ETrailLook Look, float Fade = 1.f)
	{
		const int32 N = FMath::Min(F.TrailUV.Num(), F.TrailAlpha.Num());
		if (N < 2 || C.A * Fade <= 0.003f) return;
		static TArray<FVector2D> Quads[TrailBuckets];
		static TArray<FVector2D> Feather[TrailBuckets];
		for (int32 b = 0; b < TrailBuckets; ++b) { Quads[b].Reset(); Feather[b].Reset(); }

		const double BreakUV = 1500.0 / FMath::Max(F.TerrainSizeM, 1.0);
		const float DashPx = 7.f, GapPx = 5.f;
		const float Half = Width * 0.5f, FeatherHalf = Width * 1.2f;
		double Phase = 0.0;
		auto AddQuad = [](TArray<FVector2D>& Out, const FVector2D& A, const FVector2D& B, const FVector2D& Nrm)
		{
			Out.Add(A + Nrm); Out.Add(B + Nrm); Out.Add(B - Nrm);
			Out.Add(A + Nrm); Out.Add(B - Nrm); Out.Add(A - Nrm);
		};
		FVector2D Prev = ToLocal(F.TrailUV[0]);
		for (int32 i = 1; i < N; ++i)
		{
			const FVector2D Cur = ToLocal(F.TrailUV[i]);
			const bool bBreak = FVector2D::Distance(F.TrailUV[i - 1], F.TrailUV[i]) > BreakUV;
			const FVector2D A = Prev, B = Cur;
			Prev = Cur;
			if (bBreak || !Inside(A) || !Inside(B)) { Phase = 0.0; continue; }
			const FVector2D D = B - A;
			const double Len = D.Size();
			if (Len < 0.05) continue;
			const FVector2D Dir = D / Len, Nrm(-Dir.Y, Dir.X);
			const float Al = FMath::Clamp((F.TrailAlpha[i - 1] + F.TrailAlpha[i]) * 0.5f, 0.f, 1.f);
			const int32 Bk = FMath::Clamp((int32)((Al - 0.15f) / 0.85f * TrailBuckets), 0, TrailBuckets - 1);
			if (Look == ETrailLook::Soft)
			{
				AddQuad(Quads[Bk], A, B, Nrm * Half);
				AddQuad(Feather[Bk], A, B, Nrm * FeatherHalf);
				continue;
			}
			if (Look == ETrailLook::Charcoal)
			{
				// (M3 round 2: the soft stroke read as a wide grey ruled bar) a stick of charcoal dragged along:
				// 2-3 px, wandering a pixel or so either side, its width breathing, the vellum's tooth
				// breaking it here and there, and a lighter second pass a little off the first.
				auto Hash = [](uint32 X) { X ^= X >> 16; X *= 0x7feb352dU; X ^= X >> 15; X *= 0x846ca68bU; X ^= X >> 16; return (X & 0xFFFF) / 65535.f; };
				const int32 Pieces = FMath::Max(1, (int32)(Len / 5.0));
				for (int32 k = 0; k < Pieces; ++k)
				{
					const double D0 = Phase + Len * k / Pieces, D1 = Phase + Len * (k + 1) / Pieces;
					auto Jit = [](double D, double Ph) { return (float)(0.9 * FMath::Sin(D * 0.21 + Ph) + 0.55 * FMath::Sin(D * 0.057 + 1.3 + Ph)); };
					const float G = Hash((uint32)(i * 131 + k * 7 + 17));
					if (G < 0.10f) continue;                      // the tooth: a skipped grain
					const FVector2D P0 = A + Dir * (D0 - Phase) + Nrm * Jit(D0, 0.0), P1 = A + Dir * (D1 - Phase) + Nrm * Jit(D1, 0.0);
					const float Wk = Half * (0.65f + 0.55f * Hash((uint32)(i * 977 + k * 3 + 5)));
					const int32 Bg = FMath::Clamp(Bk - (G < 0.30f ? 1 : 0), 0, TrailBuckets - 1);
					AddQuad(Quads[Bg], P0, P1, Nrm * Wk);
					if (Hash((uint32)(i * 59 + k * 11 + 3)) < 0.55f)
					{
						const FVector2D Q0 = A + Dir * (D0 - Phase) + Nrm * (1.4f + Jit(D0, 2.1)), Q1 = A + Dir * (D1 - Phase) + Nrm * (1.4f + Jit(D1, 2.1));
						AddQuad(Feather[Bk], Q0, Q1, Nrm * (Half * 0.55f));
					}
				}
				Phase += Len;
				continue;
			}
			// Dashes run on along the line, so the pattern never restarts at every point.
			double S = 0.0;
			while (S < Len)
			{
				const double Cycle = DashPx + GapPx;
				const double InCycle = FMath::Fmod(Phase, Cycle);
				if (InCycle < DashPx)
				{
					const double Run = FMath::Min(DashPx - InCycle, Len - S);
					AddQuad(Quads[Bk], A + Dir * S, A + Dir * (S + Run), Nrm * Half);
					S += Run;
					Phase += Run;
				}
				else
				{
					const double Run = FMath::Min(Cycle - InCycle, Len - S);
					S += Run;
					Phase += Run;
				}
			}
		}
		for (int32 b = 0; b < TrailBuckets; ++b)
		{
			const float A = (0.15f + (b + 0.5f) / TrailBuckets * 0.85f) * Fade;
			if (Feather[b].Num() >= 3) P.Tris(TArrayView<const FVector2D>(Feather[b].GetData(), Feather[b].Num()), FDragonPainter::WithA(C, A * 0.3f));
		}
		P.NextLayer();
		for (int32 b = 0; b < TrailBuckets; ++b)
		{
			const float A = (0.15f + (b + 0.5f) / TrailBuckets * 0.85f) * Fade;
			if (Quads[b].Num() >= 3) P.Tris(TArrayView<const FVector2D>(Quads[b].GetData(), Quads[b].Num()), FDragonPainter::WithA(C, A));
		}
	}

	/** The dragon: an arrowhead pointing along Dir (screen), with a Bronze edge, the 2 s pulse ring and a heading needle. */
	void PaintDragon(FDragonPainter& P, const FVector2D& Pt, const FVector2D& Dir, float Len, bool bInk, double Now, bool bReduced, bool bPulse)
	{
		const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
		const FLinearColor Fill = bInk ? FDragonUIStyle::Color(EDragonColor::Ink) : FDragonUIStyle::Color(EDragonColor::Frost);
		const FLinearColor Shade = bInk ? FDragonUIStyle::Color(EDragonColor::InkFaded) : FLinearColor(0.78f, 0.82f, 0.86f, 0.96f);
		const FLinearColor Ring = bInk ? FDragonUIStyle::Color(EDragonColor::Ink, 0.55f) : FDragonUIStyle::Color(EDragonColor::Frost, 0.5f);
		const FVector2D Rt(-Dir.Y, Dir.X);
		if (bPulse)
		{
			if (bReduced) P.Ring((float)Pt.X, (float)Pt.Y, Len * 1.35f, FDragonPainter::WithA(Ring, 0.6f), 1.2f);
			else
			{
				const float Pulse = (float)FMath::Fmod(Now, 2.0) / 2.f;
				P.Ring((float)Pt.X, (float)Pt.Y, Len * 0.66f + Len * 1.75f * Pulse, FDragonPainter::WithA(Ring, 1.f - Pulse), 1.2f);
			}
		}
		const FVector2D Tip = Pt + Dir * Len, BL = Pt - Dir * Len * 0.6 + Rt * Len * 0.6, BR = Pt - Dir * Len * 0.6 - Rt * Len * 0.6, Notch = Pt - Dir * Len * 0.25;
		// The heading needle: a fine line ahead of the tip (kept from M1C's arrow, now explicit).
		P.Line((float)Tip.X, (float)Tip.Y, (float)(Tip.X + Dir.X * Len * 0.7), (float)(Tip.Y + Dir.Y * Len * 0.7), FDragonPainter::WithA(Bronze, 0.8f), 1.2f);
		const FVector2D Left[] = { Tip, BL, Notch };
		const FVector2D Right[] = { Tip, Notch, BR };
		P.Tris(MakeArrayView(Left), Fill);
		P.Tris(MakeArrayView(Right), Shade);
		const FVector2D Edge[] = { Tip, BL, Notch, BR };
		P.Lines(MakeArrayView(Edge), Bronze, 1.5f, true);
	}

	/** A dashed circle (search areas): 24 dashes. */
	void DashedCircle(FDragonPainter& P, float CX, float CY, float R, const FLinearColor& C, float Thick)
	{
		constexpr int32 Dashes = 24;
		const float Step = 2.f * UE_PI / Dashes;
		for (int32 i = 0; i < Dashes; ++i)
		{
			const float A0 = i * Step;
			P.Arc(CX, CY, R, A0, A0 + Step * 0.55f, C, Thick, 4);
		}
	}

	/** 5 km grid captions, made once. */
	const FString& GridCaption(bool bLetter, int32 I)
	{
		static FString Letters[10], Numbers[10];
		static bool bMade = false;
		if (!bMade)
		{
			for (int32 k = 0; k < 10; ++k)
			{
				Letters[k] = FString::Chr((TCHAR)('A' + k));
				Numbers[k] = FString::FromInt(k + 1);
			}
			bMade = true;
		}
		const int32 K = FMath::Clamp(I, 0, 9);
		return bLetter ? Letters[K] : Numbers[K];
	}

	/** The rim's compass letters (hud.csv), resolved once. */
	const FString& RimLetter(int32 I)
	{
		static FString L[4];
		if (L[0].IsEmpty())
		{
			static const TCHAR* Keys[4] = { TEXT("ui.hud.compass.n"), TEXT("ui.hud.compass.e"), TEXT("ui.hud.compass.s"), TEXT("ui.hud.compass.w") };
			static const TCHAR* Fallback[4] = { TEXT("N"), TEXT("E"), TEXT("S"), TEXT("W") };
			for (int32 k = 0; k < 4; ++k)
				L[k] = FDragonStrings::Find(Keys[k]) ? FDragonStrings::Get(Keys[k]).ToString() : FString(Fallback[k]);
		}
		return L[FMath::Clamp(I, 0, 3)];
	}
}

// --- the view ----------------------------------------------------------------------------------

FVector2D FDragonChartPainter::FView::UVToLocal(const FVector2D& UV) const
{
	return RectCentre(SheetLocal) + (UV - CentreUV) * (double)Zoom * RectSide(SheetLocal);
}

FVector2D FDragonChartPainter::FView::LocalToUV(const FVector2D& Local) const
{
	const double Sz = FMath::Max(RectSide(SheetLocal), 1.0);
	return CentreUV + (Local - RectCentre(SheetLocal)) / (Sz * (double)FMath::Max(Zoom, 0.01f));
}

void FDragonChartPainter::FView::VisibleUV(FVector2D& OutUV0, FVector2D& OutUV1) const
{
	const double Half = 0.5 / FMath::Max((double)Zoom, 0.01);
	OutUV0 = CentreUV - FVector2D(Half, Half);
	OutUV1 = CentreUV + FVector2D(Half, Half);
}

FVector2D FDragonChartPainter::MToUV(const FVector2D& PosM, double TerrainSizeM)
{
	const double S = FMath::Max(TerrainSizeM, 1.0);
	return FVector2D((PosM.X + S * 0.5) / S, (PosM.Y + S * 0.5) / S);
}

FVector2D FDragonChartPainter::UVToM(const FVector2D& UV, double TerrainSizeM)
{
	const double S = FMath::Max(TerrainSizeM, 1.0);
	return FVector2D(UV.X * S - S * 0.5, UV.Y * S - S * 0.5);
}

float FDragonChartPainter::MinimapRangeTargetM(float SpeedMS, float AglM, bool bGrounded)
{
	// SYS_UI §8.7, the web game's law: wider the faster and higher he flies, tight on foot.
	if (bGrounded) return 480.f;
	return 900.f + FMath::Min(1500.f, 9.f * FMath::Max(SpeedMS, 0.f) + 2.f * FMath::Max(AglM, 0.f));
}

// --- gather (game thread) ------------------------------------------------------------------------

void FDragonChartPainter::Gather(UWorld* World, EDragonChartStyle Style, const bool LayerOn[(int32)EDragonChartLayer::Count],
	FDragonChartFrame& Out, bool bForMinimap, const FVector2D& CentreM, float RangeM)
{
	Out.Style = Style;
	for (int32 i = 0; i < (int32)EDragonChartLayer::Count; ++i)
	{
		Out.bLayer[i] = LayerOn[i];
		Out.Count[i] = 0;
		Out.Total[i] = 0;
	}
	Out.Labels.Reset();
	Out.Marks.Reset();
	Out.TrailUV.Reset();
	Out.TrailAlpha.Reset();

	const UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	UDragonAtlasSubsystem* AtlasSys = UDragonAtlasSubsystem::Get(World);
	const UDragonPlacesSubsystem* Places = UDragonPlacesSubsystem::Get(World);
	const UDragonWorldStateSubsystem* WState = UDragonWorldStateSubsystem::Get(World);
	const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	UDragonUIAssets* UIA = Assets();

	Out.TerrainSizeM = WS && WS->GetTerrainSize() > 1.0 ? WS->GetTerrainSize() / 100.0 : Atlas::WorldSizeM;
	const double S = Out.TerrainSizeM;

	// The sheet: Ink resolves to Mór's charcoal until the flag chart_inked (C30).
	Out.Sheet = AtlasSys ? AtlasSys->SheetFor(Style) : (Style == EDragonChartStyle::Eagle ? EDragonChartSheet::Eagle : EDragonChartSheet::Ink);
	const EDragonTex SheetTex = Out.Sheet == EDragonChartSheet::Eagle ? EDragonTex::Map : Out.Sheet == EDragonChartSheet::Ink ? EDragonTex::MapInk : EDragonTex::MapCharcoal;
	Out.SheetBrush = UIA ? UIA->Brush(SheetTex) : nullptr;
	Out.BlankBrush = UIA ? UIA->Brush(EDragonTex::MapBlank) : nullptr;
	Out.FogBrush = AtlasSys ? AtlasSys->GetFogBrush() : nullptr;
	const bool bCharcoal = Out.Sheet == EDragonChartSheet::Charcoal;
	// The heat composite is rebuilt on request when dirty (~8 ms): only for the hub's sheet, never per HUD frame.
	Out.HeatBrush = (!bForMinimap && AtlasSys && !bCharcoal && LayerOn[(int32)EDragonChartLayer::Hunters]) ? AtlasSys->GetHeatBrush() : nullptr;

	// The dragon.
	FVector2D MeM = FVector2D::ZeroVector;
	float Yaw = 0.f;
	Out.bHaveDragon = DragonPose(World, MeM, Yaw);
	if (Out.bHaveDragon)
	{
		Out.DragonUV = MToUV(MeM, S);
		Out.DragonYawRad = Yaw;
	}

	// Home: Austrvarða (Varðvík's cairn) once the bake knows it, else World.json's home. The ink spreads from there.
	{
		const DragonCore::Places::Place* Home = Places ? Places->FindPlace(FName(TEXT("place_austrvarda"))) : nullptr;
		if (Home) Out.HomeUV = MToUV(FVector2D(Home->PosM.X, Home->PosM.Y), S);
		else if (WS) Out.HomeUV = MToUV(FVector2D(WS->GetHome().X, WS->GetHome().Y) / 100.0, S);
		Out.InkRevealOriginUV = Out.HomeUV;
	}

	// Within the minimap's reach (marks beyond it are not copied; the objective and the track always are).
	const double Reach2 = bForMinimap ? FMath::Square((double)FMath::Max(RangeM, 1.f)) : -1.0;
	auto InReach = [&](const FVector2D& PosM) { return Reach2 < 0.0 || FVector2D::DistSquared(PosM, CentreM) <= Reach2; };

	const Atlas::Track* TrackPtr = AtlasSys ? &AtlasSys->GetTrack() : nullptr;
	auto IsTracked = [&](Atlas::TrackKind K, const FString& Id)
	{
		return TrackPtr && TrackPtr->Kind == K && DragonBridge::ToF(TrackPtr->Id) == Id;
	};

	static const FString UnknownIsle = FDragonStrings::Get(TEXT("ui.chart.unknown_isle")).ToString();
	const bool bSheetLabels = !bForMinimap && !bCharcoal;

	// --- islands and places (Mór's ink: nothing of this in charcoal) -----------------------------------
	if (AtlasSys && !bCharcoal)
	{
		const Atlas::HeatGrid& Heat = AtlasSys->GetData().Heat;
		for (const FDragonChartPlace& Pl : AtlasSys->GetChartPlaces())
		{
			const FString IdStr = Pl.Id.ToString();
			const bool bSeen = Pl.SeenState != Atlas::Seen::None;
			const bool bFound = Pl.SeenState == Atlas::Seen::Discovered;
			const FVector2D UV = MToUV(Pl.PosM, S);

			if (Pl.Kind == IslandKind && !Pl.bSettlement)
			{
				// (M6a) the Tíund on this isle: Heat hatching and the hood-stamp of their Reach (seen isles only)
				if (Hunt && bSeen && !bForMinimap && LayerOn[(int32)EDragonChartLayer::Hunters])
				{
					const double H = Hunt->GetWall().GetHeat(DragonBridge::ToStd(IdStr));
					const int32 Reach = Hunt->GetReachAt(Pl.Id);
					if (H >= 1.0 || Reach >= 1)
					{
						FDragonChartFrame::FHeatIsle I;
						I.UV = UV;
						I.RadiusUV = (float)(FMath::Max(Pl.RadiusM, 600.f) / S);
						I.Level = FMath::Clamp(FMath::FloorToInt32((float)H), 0, 5);
						I.Reach = Reach;
						Out.HeatIsles.Add(I);
						if (Reach >= 1)
						{
							FDragonChartMark M;
							M.Id = FName(*(IdStr + TEXT("_reach")));
							M.Layer = EDragonChartLayer::Hunters;
							M.Icon = FName(TEXT("legend.hunters"));
							M.UV = UV + FVector2D(0.0, (double)I.RadiusUV * 0.55);
							M.Tint = MarkTint(Out.Sheet, EDragonColor::MadderInk);
							M.Label = FString::Printf(TEXT("Reach %d"), Reach);
							Out.Marks.Add(M);
						}
					}
				}
				if (!bSheetLabels || !bSeen) continue;
				FDragonChartLabel& L = Out.Labels.AddDefaulted_GetRef();
				L.Id = Pl.Id;
				L.UV = UV;
				L.Tier = 0;
				L.bUnknown = !bFound || !NameFor(Pl.Id, Pl.NameId, L.Text);
				if (L.bUnknown) L.Text = UnknownIsle;
				L.Upper = L.bUnknown ? L.Text : PlaceUpper(L.Text);
				L.Px = 30.f;
				// Islands order the collision pass by size (the painter sizes their names by radius, 15-30 px).
				L.Priority = FMath::Max(Pl.RadiusM, 1.f);
				continue;
			}

			FDragonChartMark M;
			M.Id = Pl.Id;
			M.UV = UV;
			FString Name;
			const bool bNamed = NameFor(Pl.Id, Pl.NameId, Name);
			M.Label = Name;
			int32 LabelTier = -1;

			if (Pl.bSettlement && IsCampId(IdStr))
			{
				// The Tíund's camps and works (Hunters): "?" when only sighted, the tent once scouted
				// (discovered, or its heat held), struck through once disrupted.
				M.Layer = EDragonChartLayer::Hunters;
				++Out.Total[(int32)M.Layer];
				if (!bSeen) continue;
				const bool bScouted = bFound || Heat.HeldSources().count(DragonBridge::ToStd(IdStr)) > 0
					|| Heat.HeldSources().count(DragonBridge::ToStd(TEXT("camp_") + IdStr)) > 0;
				const bool bDisrupted = WState && WState->GetFlag(FName(*(IdStr + TEXT("_disrupted")))) != 0;
				if (bScouted) ++Out.Count[(int32)M.Layer];
				// A "?" camp is not his to name yet: its card reads "A camp?" (fix round 2: it carried the name).
				else M.Label.Reset();
				M.Icon = !bScouted ? FName(TEXT("chart.camp_unknown")) : bDisrupted ? FName(TEXT("chart.camp_disrupted")) : FName(TEXT("chart.camp"));
				M.Tint = MarkTint(Out.Sheet, EDragonColor::MadderInk);
				LabelTier = bScouted && bNamed ? 1 : -1;
			}
			else if (Pl.bSettlement)
			{
				M.Layer = EDragonChartLayer::Places;
				++Out.Total[(int32)M.Layer];
				if (bFound) ++Out.Count[(int32)M.Layer];
				if (!bSeen) continue;
				// (M3 round 2: a fresh start read "Places 0 of 109" over a dozen glyphs) a glyph once found
				if (!bFound) continue;
				M.Icon = FName(TEXT("chart.settlement"));
				M.Tint = MarkTint(Out.Sheet, EDragonColor::Ink);
				LabelTier = bFound && bNamed ? 1 : -1;
			}
			else
			{
				const PlacesNs::Kind K = (PlacesNs::Kind)FMath::Min<uint8>(Pl.Kind, (uint8)PlacesNs::Kind::Count);
				if (K == PlacesNs::Kind::Perch || K == PlacesNs::Kind::Count) continue;
				M.Layer = EDragonChartLayer::Places;
				// Lair candidates unlock after Ch VIII (C19, M8): not counted, and shown only once found.
				if (K != PlacesNs::Kind::LairCandidate) ++Out.Total[(int32)M.Layer];
				if (bFound) ++Out.Count[(int32)M.Layer];
				const DragonCore::Places::Place* Src = Places ? Places->FindPlace(Pl.Id) : nullptr;
				const bool bFire = Src && Src->FireHeightM >= 0.0;
				const bool bLit = (Src && Src->Has(PlacesNs::Flag::Lit)) || (WState && WState->GetFlag(FName(*(FlagStem(IdStr) + TEXT("_lit")))) != 0);
				switch (K)
				{
				case PlacesNs::Kind::Viewpoint:
					if (!bFound) continue;
					M.Icon = FName(TEXT("chart.viewpoint"));
					M.Tint = MarkTint(Out.Sheet, EDragonColor::WoadInk);
					break;
				case PlacesNs::Kind::PictureStone:
					if (!bFound) continue;
					M.Icon = FName(TEXT("chart.stone"));
					M.Tint = MarkTint(Out.Sheet, EDragonColor::WoadInk);
					break;
				case PlacesNs::Kind::LairCandidate:
					if (!bFound) continue;
					M.Icon = FName(TEXT("chart.lair"));
					M.Tint = MarkTint(Out.Sheet, EDragonColor::Ink);
					break;
				case PlacesNs::Kind::StoryLair:
					if (!bFound) continue;
					M.Icon = FName(TEXT("chart.lair_story"));
					M.Tint = MarkTint(Out.Sheet, EDragonColor::MadderInk);
					break;
				case PlacesNs::Kind::Cairn:
				case PlacesNs::Kind::Landmark:
				default:
					// (round 2) only what he has found, but Austrvarða: the harbour's beacon is seen from the sea
					if (!bFound && !(bSeen && IdStr == TEXT("place_austrvarda"))) continue;
					if (K == PlacesNs::Kind::Cairn || bFire)
					{
						M.Icon = bLit ? FName(TEXT("chart.cairn_lit")) : FName(TEXT("chart.cairn"));
						M.Tint = MarkTint(Out.Sheet, bLit ? EDragonColor::MadderInk : EDragonColor::Ink);
					}
					else
					{
						M.Icon = FName(TEXT("chart.landmark"));
						M.Tint = MarkTint(Out.Sheet, EDragonColor::Ink);
					}
					break;
				}
				// Minor places carry a name only when Places.json gives them one.
				LabelTier = bFound && bNamed && !Pl.NameId.IsNone() ? 2 : -1;
			}

			if (!InReach(Pl.PosM)) continue;
			M.bTracked = IsTracked(Atlas::TrackKind::Place, IdStr);
			if (bSheetLabels && LabelTier >= 1)
			{
				FDragonChartLabel& L = Out.Labels.AddDefaulted_GetRef();
				L.Id = Pl.Id;
				L.UV = UV;
				L.Tier = (uint8)LabelTier;
				L.Text = Name;
				L.Upper = Name;
				L.Px = LabelTier == 1 ? 14.f : 12.f;
				L.Priority = LabelTier == 1 ? 2.f : 1.f;
			}
			Out.Marks.Add(MoveTemp(M));
		}
	}

	// --- story markers (Story; never in charcoal: the objective stays on the HUD compass) ----------------
	if (!bCharcoal)
	{
		if (const UDragonMarkerSubsystem* MS = UDragonMarkerSubsystem::Get(World))
		{
			const FName TrackId = UDragonAtlasSubsystem::TrackMarkerId();
			for (const FDragonMarker& Mk : MS->GetAll())
			{
				// The atlas's own track marker is the tracked thing itself (drawn with its ring); hunt marks are the Hunters layer's business.
				if (!Mk.bVisible || Mk.Id == TrackId || Mk.Kind == EDragonMarkerKind::Hunt || Mk.Kind == EDragonMarkerKind::Pin) continue;
				const FVector2D PosM(Mk.PosM.X, Mk.PosM.Y);
				const bool bObjective = Mk.Kind == EDragonMarkerKind::Story;
				++Out.Total[(int32)EDragonChartLayer::Story];
				++Out.Count[(int32)EDragonChartLayer::Story];
				const bool bTracked = IsTracked(Atlas::TrackKind::Story, Mk.Id.ToString());
				if (!bObjective && !InReach(PosM)) continue;
				if (bForMinimap && bObjective && !bTracked && !InReach(PosM) && TrackPtr && TrackPtr->Kind != Atlas::TrackKind::None) continue;
				FDragonChartMark& M = Out.Marks.AddDefaulted_GetRef();
				M.Id = Mk.Id;
				M.Layer = EDragonChartLayer::Story;
				M.UV = MToUV(PosM, S);
				M.RadiusUV = Mk.RadiusM > 0.f ? (float)(Mk.RadiusM / S) : 0.f;
				M.bObjective = bObjective;
				M.bTracked = bTracked;
				M.Icon = bObjective ? (M.RadiusUV > 0.f ? FName(TEXT("chart.search")) : FName(TEXT("chart.objective"))) : FName(TEXT("chart.landmark"));
				M.Tint = bObjective ? FDragonUIStyle::Color(EDragonColor::Ember) : MarkTint(Out.Sheet, EDragonColor::MadderInk);
				M.Label = Mk.Label.ToString();
			}
		}
	}

	// --- pins (his own: in charcoal too) -----------------------------------------------------------------
	if (AtlasSys)
	{
		const Atlas::PinBook& Book = AtlasSys->GetData().Pins;
		Out.Total[(int32)EDragonChartLayer::Pins] = Atlas::MaxPins;
		Out.Count[(int32)EDragonChartLayer::Pins] = (int32)Book.All().size();
		for (const Atlas::Pin& Pn : Book.All())
		{
			const FVector2D PosM(Pn.X, Pn.Y);
			const FString IdStr = FString::FromInt(Pn.Id);
			const bool bTracked = IsTracked(Atlas::TrackKind::Pin, IdStr);
			if (!bTracked && !InReach(PosM)) continue;
			FDragonChartMark& M = Out.Marks.AddDefaulted_GetRef();
			M.Id = FName(*(TEXT("pin_") + IdStr));
			M.Layer = EDragonChartLayer::Pins;
			M.Icon = PinIcon(Pn.Shape);
			M.UV = MToUV(PosM, S);
			M.Tint = PinTint(Pn.Ink, Out.Sheet);
			M.bTracked = bTracked;
			M.Label = DragonBridge::ToF(Pn.Label);
			M.PinId = Pn.Id;
		}
	}

	// --- the trail (oldest first; alpha by age on the playtime clock) ---------------------------------------
	if (AtlasSys)
	{
		const std::vector<Atlas::TrailPoint> Pts = AtlasSys->GetData().Breadcrumbs.Points();
		if (!Pts.empty())
		{
			// The trail is aged on the clock that laid it (the saga's playtime, or this session's seconds in
			// free flight: fix round 2, a saga's leftover playtime aged a new free-flight trail by hours);
			// a clock behind the newest point (a shot's fixed trail) counts from that point instead.
			double Now = Pts.back().T;
			const double Clock = AtlasSys->GetClockS();
			if (Clock >= Now) Now = Clock;
			const size_t First = bForMinimap && Pts.size() > (size_t)MinimapTrailTail ? Pts.size() - MinimapTrailTail : 0;
			Out.TrailUV.Reserve((int32)(Pts.size() - First));
			Out.TrailAlpha.Reserve((int32)(Pts.size() - First));
			for (size_t i = First; i < Pts.size(); ++i)
			{
				Out.TrailUV.Add(MToUV(FVector2D(Pts[i].X, Pts[i].Y), S));
				Out.TrailAlpha.Add((float)Atlas::Trail::AlphaForAge(Now - Pts[i].T));
			}
			Out.Count[(int32)EDragonChartLayer::Trail] = (int32)Pts.size();
		}
	}
}

// --- the sheet -----------------------------------------------------------------------------------

void FDragonChartPainter::PaintSheet(FDragonPainter& P, const FDragonChartFrame& F, const FView& V, double Now, bool bReduceMotion)
{
	const FSlateRect& R = V.SheetLocal;
	const float MX = R.Left, MY = R.Top, Sz = (float)RectSide(R);
	if (Sz <= 2.f) return;
	FVector2D UV0, UV1;
	V.VisibleUV(UV0, UV1);
	const bool bCharcoal = F.Sheet == EDragonChartSheet::Charcoal;
	const bool bEagle = F.Sheet == EDragonChartSheet::Eagle;
	const bool bRevealing = F.InkReveal01 >= 0.f && F.Sheet == EDragonChartSheet::Ink;
	const float ZoomSide = Sz * V.Zoom;
	const float Margin = 40.f;
	auto Shown = [&](const FVector2D& L) { return L.X > R.Left - Margin && L.X < R.Right + Margin && L.Y > R.Top - Margin && L.Y < R.Bottom + Margin; };

	P.PushClip(R);

	// 1. The vellum and the sheet. A missing sheet still shows blank vellum, never a hole.
	if (!HasResource(F.SheetBrush) || bRevealing)
	{
		if (HasResource(F.BlankBrush)) P.ImgBrush(F.BlankBrush, MX, MY, Sz, Sz, FLinearColor::White, UV0, UV1);
		else P.Rect(MX, MY, Sz, Sz, FDragonUIStyle::Color(EDragonColor::Vellum));
	}
	if (bRevealing)
	{
		// The hand-over (C30): Mór's ink spreads from Austrvarða over his charcoal. The charcoal sheet,
		// then the ink sheet inside a growing disc with a feathered edge of concentric alpha rings.
		UDragonUIAssets* UIA = Assets();
		const FSlateBrush* Charcoal = UIA ? UIA->Brush(EDragonTex::MapCharcoal) : nullptr;
		if (HasResource(Charcoal)) P.ImgBrush(Charcoal, MX, MY, Sz, Sz, FLinearColor::White, UV0, UV1);
		if (HasResource(F.SheetBrush))
		{
			const FVector2D O = V.UVToLocal(F.InkRevealOriginUV);
			const float Rad = F.InkReveal01 * 1.5f * ZoomSide;
			const float Feather = 0.06f * ZoomSide;
			static TArray<FVector2D> Pts, UVs;
			static TArray<uint16> Idx;
			auto Ring = [&](float R0, float R1, float Alpha)
			{
				if (R1 <= 0.5f) return;
				Pts.Reset(); UVs.Reset(); Idx.Reset();
				constexpr int32 Seg = 64;
				const bool bFan = R0 <= 0.5f;
				if (bFan) { Pts.Add(O); UVs.Add(V.LocalToUV(O)); }
				for (int32 i = 0; i < Seg; ++i)
				{
					const float A = 2.f * UE_PI * i / Seg;
					const FVector2D D(FMath::Cos(A), FMath::Sin(A));
					if (!bFan) { const FVector2D In = O + D * R0; Pts.Add(In); UVs.Add(V.LocalToUV(In)); }
					const FVector2D Ou = O + D * R1;
					Pts.Add(Ou);
					UVs.Add(V.LocalToUV(Ou));
				}
				for (int32 i = 0; i < Seg; ++i)
				{
					const int32 j = (i + 1) % Seg;
					if (bFan) { Idx.Add(0); Idx.Add((uint16)(1 + i)); Idx.Add((uint16)(1 + j)); }
					else
					{
						const uint16 I0 = (uint16)(i * 2), O0 = (uint16)(i * 2 + 1), I1 = (uint16)(j * 2), O1 = (uint16)(j * 2 + 1);
						Idx.Add(I0); Idx.Add(O0); Idx.Add(O1);
						Idx.Add(I0); Idx.Add(O1); Idx.Add(I1);
					}
				}
				P.TexturedMesh(F.SheetBrush, Pts, UVs, Idx, FLinearColor(1.f, 1.f, 1.f, Alpha));
			};
			const float Core = FMath::Max(Rad - Feather, 0.f);
			Ring(0.f, Core, 1.f);
			const float Steps[3] = { 0.75f, 0.5f, 0.25f };
			for (int32 k = 0; k < 3; ++k)
				Ring(Core + Feather * k / 3.f, Core + Feather * (k + 1) / 3.f, Steps[k]);
		}
	}
	else if (HasResource(F.SheetBrush))
	{
		P.ImgBrush(F.SheetBrush, MX, MY, Sz, Sz, FLinearColor::White, UV0, UV1);
	}
	P.NextLayer();

	// 2. The veil: blank vellum over what he has not seen (A from the atlas: Explored-only in charcoal).
	// (round 1) On Eagle the veil is dark cloud and sea haze over the relief, not vellum: the same alpha, tinted.
	// (round 2: on Eagle the explored sea read as a hard-edged navy tube through flat grey fog) Eagle's veil is
	// cloud-white, and its edge softened by a ring of faint offset copies (display only)
	if (HasResource(F.FogBrush))
	{
		const FLinearColor Cloud(0.80f, 0.83f, 0.86f, 1.f);
		P.ImgBrush(F.FogBrush, MX, MY, Sz, Sz, bEagle ? Cloud : FLinearColor::White, UV0, UV1);
		if (bEagle)
		{
			const float Soft = FMath::Clamp(0.010f * ZoomSide, 4.f, 28.f);
			for (int32 k = 0; k < 8; ++k)
			{
				const float Ang = k * UE_PI * 0.25f + 0.39f;
				for (float Ring : { 0.5f, 1.f })
					P.ImgBrush(F.FogBrush, MX + FMath::Cos(Ang) * Soft * Ring, MY + FMath::Sin(Ang) * Soft * Ring, Sz, Sz, FLinearColor(Cloud.R, Cloud.G, Cloud.B, 0.09f), UV0, UV1);
			}
		}
	}

	// 3. Hunter-activity heat, as ink hatching (never in charcoal: Mór has not inked it).
	if (!bCharcoal && F.LayerOn(EDragonChartLayer::Hunters) && HasResource(F.HeatBrush))
		P.ImgBrush(F.HeatBrush, MX, MY, Sz, Sz, bEagle ? FDragonUIStyle::Color(EDragonColor::Frost, 0.85f) : FDragonUIStyle::Color(EDragonColor::MadderInk, 0.9f), UV0, UV1);
	// 3b. (M6a) Island Heat: each hot isle hatched across its disc, denser with the tier (Talk 1 .. Great Hunt 5), and
	// the Tíund's hood-stamp where their Reach stands (drawn with the glyphs below).
	if (!bCharcoal && F.LayerOn(EDragonChartLayer::Hunters))
	{
		const FLinearColor HC = bEagle ? FDragonUIStyle::Color(EDragonColor::Frost, 0.5f) : FDragonUIStyle::Color(EDragonColor::MadderInk, 0.55f);
		for (const FDragonChartFrame::FHeatIsle& H : F.HeatIsles)
		{
			if (H.Level <= 0) continue;
			const FVector2D Ctr = V.UVToLocal(H.UV);
			const float Rad = FMath::Max(10.f, H.RadiusUV * Sz * V.Zoom);
			const float Gap = FMath::Max(3.f, Rad / (2.5f + 2.5f * H.Level));
			for (int32 Pass = 0; Pass < (H.Level >= 3 ? 2 : 1); ++Pass)
				for (float Off = -Rad + Gap * 0.5f; Off < Rad; Off += Gap)
				{
					// a chord at offset Off across the disc, at 45 degrees (and -45 for cross-hatching from tier 3)
					const float Half = FMath::Sqrt(FMath::Max(0.f, Rad * Rad - Off * Off));
					const FVector2D Dir = Pass == 0 ? FVector2D(0.7071f, 0.7071f) : FVector2D(0.7071f, -0.7071f);
					const FVector2D Nrm(-Dir.Y, Dir.X);
					const FVector2D A0 = Ctr + Nrm * Off - Dir * Half, B0 = Ctr + Nrm * Off + Dir * Half;
					P.Line((float)A0.X, (float)A0.Y, (float)B0.X, (float)B0.Y, HC, 1.f);
				}
			P.Ring((float)Ctr.X, (float)Ctr.Y, Rad, FDragonPainter::WithA(HC, 0.8f), 1.5f);
		}
	}
	P.NextLayer();

	// 4. The 5 km grid (A-I / 1-9), off by default.
	if (F.LayerOn(EDragonChartLayer::Grid))
	{
		const FLinearColor GC = bEagle ? FDragonUIStyle::Color(EDragonColor::Frost, 0.28f) : FDragonUIStyle::Color(EDragonColor::InkFaded, 0.45f);
		const int32 Cells = FMath::Clamp(FMath::RoundToInt((float)(F.TerrainSizeM / 5000.0)), 1, 10);
		for (int32 k = 0; k <= Cells; ++k)
		{
			const double U = (double)k / Cells;
			const FVector2D A = V.UVToLocal(FVector2D(U, 0.0)), B = V.UVToLocal(FVector2D(U, 1.0));
			const FVector2D C = V.UVToLocal(FVector2D(0.0, U)), D = V.UVToLocal(FVector2D(1.0, U));
			P.Line((float)A.X, (float)A.Y, (float)B.X, (float)B.Y, GC, 1.f);
			P.Line((float)C.X, (float)C.Y, (float)D.X, (float)D.Y, GC, 1.f);
		}
		const FLinearColor TC = bEagle ? FDragonUIStyle::Color(EDragonColor::Frost, 0.7f) : FDragonUIStyle::Color(EDragonColor::InkFaded, 0.85f);
		const FSlateFontInfo GF = LabelFont(EDragonFace::Garamond, 13.f);
		for (int32 k = 0; k < Cells; ++k)
		{
			const double Mid = (k + 0.5) / Cells;
			const FVector2D Col = V.UVToLocal(FVector2D(Mid, 0.0)), Row = V.UVToLocal(FVector2D(0.0, Mid));
			// Captions ride the visible edge, so they stay readable when zoomed in.
			P.TxtFont(GridCaption(true, k), (float)Col.X, FMath::Max((float)Col.Y, MY) + 4.f, GF, TC, 0.5f, EDragonTextFx::None);
			P.TxtFont(GridCaption(false, k), FMath::Max((float)Row.X, MX) + 6.f, (float)Row.Y - 8.f, GF, TC, 0.f, EDragonTextFx::None);
		}
		P.NextLayer();
	}

	// 5. The trail: dashed Madder on Ink, Frost on Eagle, a soft charcoal stroke in charcoal.
	if (F.LayerOn(EDragonChartLayer::Trail))
	{
		auto ToLocal = [&V](const FVector2D& UV) { return V.UVToLocal(UV); };
		if (bCharcoal) PaintTrail(P, F, ToLocal, Shown, FDragonUIStyle::Color(EDragonColor::Ink, 0.62f), 2.6f, ETrailLook::Charcoal);   // (round 2) a grained, jittered 2-3 px charcoal line, not a ruled bar
		else if (bEagle) PaintTrail(P, F, ToLocal, Shown, FDragonUIStyle::Color(EDragonColor::Frost, 0.9f), 2.f, ETrailLook::Dashed);
		else PaintTrail(P, F, ToLocal, Shown, FDragonUIStyle::Color(EDragonColor::MadderInk, 0.9f), 2.f, ETrailLook::Dashed);
		P.NextLayer();
	}

	// 6. Marks. Areas and rings first, then (Eagle) outlines, then the glyphs a layer above.
	const float Breath = bReduceMotion ? 1.f : DragonEase::Breathe(Now);
	const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
	const FLinearColor Night = FDragonUIStyle::Color(EDragonColor::Night);
	const float IconPx = FMath::Clamp(18.f + 2.f * V.Zoom, 20.f, 32.f);
	auto MarkOn = [&](const FDragonChartMark& M)
	{
		if (!F.LayerOn(M.Layer)) return false;
		// Charcoal: bare hide, only his own pins (C30).
		return !bCharcoal || M.Layer == EDragonChartLayer::Pins;
	};
	for (const FDragonChartMark& M : F.Marks)
	{
		if (!MarkOn(M)) continue;
		const FVector2D Pt = V.UVToLocal(M.UV);
		const float Rpx = M.RadiusUV * ZoomSide;
		if (!Shown(Pt) && Rpx < 1.f) continue;
		if (M.RadiusUV > 0.f) DashedCircle(P, (float)Pt.X, (float)Pt.Y, FMath::Max(Rpx, 12.f), FDragonPainter::WithA(Ember, FMath::Lerp(0.6f, 0.95f, Breath)), 2.f);
		if (M.bObjective && M.RadiusUV <= 0.f)
		{
			const float Rr = 12.f * FMath::Lerp(0.92f, 1.f, Breath);
			P.Ring((float)Pt.X, (float)Pt.Y, Rr + 1.5f, FDragonPainter::WithA(Night, bEagle ? 0.45f : 0.2f), 3.f);
			P.Ring((float)Pt.X, (float)Pt.Y, Rr, FDragonPainter::WithA(Ember, FMath::Lerp(0.7f, 1.f, Breath)), 2.f);
		}
		if (M.bTracked) Icon(P, FName(TEXT("chart.track")), (float)Pt.X, (float)Pt.Y, IconPx * 1.7f, FDragonPainter::WithA(Ember, FMath::Lerp(0.75f, 1.f, Breath)));
	}
	P.NextLayer();
	// (round 1: at z1 a settlement was a black tower of overlapping glyphs, and every minor landmark's
	// glyph showed.) Which glyphs draw: below zoom 2 the minor landmarks (stacks, squares, posts) wait for
	// zoom, and glyphs within ~1 icon of an earlier, more important one fold into it with a count.
	static TArray<int32> GlyphIdx, GlyphCount;
	GlyphIdx.Reset();
	GlyphCount.Reset();
	{
		auto Rank = [](const FDragonChartMark& M) -> int32
		{
			if (M.bObjective) return 0;
			if (M.Layer == EDragonChartLayer::Pins || M.bTracked) return 1;
			if (M.Icon == FName(TEXT("chart.settlement"))) return 2;
			if (M.Icon == FName(TEXT("chart.camp")) || M.Icon == FName(TEXT("chart.camp_disrupted")) || M.Icon == FName(TEXT("chart.camp_unknown"))) return 3;
			if (M.Icon == FName(TEXT("chart.cairn_lit")) || M.Icon == FName(TEXT("chart.lair_story"))) return 4;
			return 5;
		};
		static TArray<int32> Cand;
		Cand.Reset();
		for (int32 i = 0; i < F.Marks.Num(); ++i)
		{
			const FDragonChartMark& M = F.Marks[i];
			if (!MarkOn(M) || !Shown(V.UVToLocal(M.UV))) continue;
			// (round 2: a dozen identical landmark glyphs piled into ~100 px at Varðvík) minor landmarks from zoom 4
			if (V.Zoom < 4.f - 1e-3f && Rank(M) >= 5 && M.Icon == FName(TEXT("chart.landmark"))) continue;
			// nothing minor under the live rose (it is in the collision pass too)
			if (Rank(M) >= 2 && V.Reserved.Right > V.Reserved.Left)
			{
				const FVector2D Pt = V.UVToLocal(M.UV);
				if (Pt.X > V.Reserved.Left - IconPx * 0.4f && Pt.X < V.Reserved.Right + IconPx * 0.4f && Pt.Y > V.Reserved.Top - IconPx * 0.4f && Pt.Y < V.Reserved.Bottom + IconPx * 0.4f) continue;
			}
			Cand.Add(i);
		}
		Cand.StableSort([&](int32 A, int32 B) { return Rank(F.Marks[A]) < Rank(F.Marks[B]); });
		const float Merge = V.Zoom < 2.f - 1e-3f ? IconPx * 0.95f : IconPx * 0.45f;
		for (int32 i : Cand)
		{
			const FDragonChartMark& M = F.Marks[i];
			const FVector2D Pt = V.UVToLocal(M.UV);
			int32 Into = INDEX_NONE;
			if (Rank(M) >= 2)
				for (int32 k = 0; k < GlyphIdx.Num(); ++k)
				{
					const FDragonChartMark& G = F.Marks[GlyphIdx[k]];
					if (Rank(G) >= 2 && FVector2D::Distance(Pt, V.UVToLocal(G.UV)) < Merge) { Into = k; break; }
				}
			if (Into != INDEX_NONE) { ++GlyphCount[Into]; continue; }
			// (round 2: the "nest?" pin was overdrawn by a glyph) pins and the objective keep their room:
			// a lesser glyph on one of them (or on a pin's words) folds into it
			if (Rank(M) >= 2)
				for (int32 k = 0; k < GlyphIdx.Num() && Into == INDEX_NONE; ++k)
				{
					const FDragonChartMark& G = F.Marks[GlyphIdx[k]];
					if (Rank(G) >= 2) continue;
					const FVector2D Gp = V.UVToLocal(G.UV);
					const bool bOnGlyph = FVector2D::Distance(Pt, Gp) < IconPx * 0.9f;
					const bool bOnWords = G.Layer == EDragonChartLayer::Pins && !G.Label.IsEmpty() && Pt.Y > Gp.Y - 16.f && Pt.Y < Gp.Y + 14.f
						&& Pt.X > Gp.X + IconPx * 0.3f && Pt.X < Gp.X + IconPx * 0.55f + 8.f * G.Label.Len() + IconPx * 0.4f;
					if (bOnGlyph || bOnWords) Into = k;
				}
			if (Into != INDEX_NONE) { ++GlyphCount[Into]; continue; }
			GlyphIdx.Add(i);
			GlyphCount.Add(0);
		}
	}
	if (bEagle)
	{
		for (int32 i : GlyphIdx)
		{
			const FDragonChartMark& M = F.Marks[i];
			if (M.bObjective) continue;
			const FVector2D Pt = V.UVToLocal(M.UV);
			IconOutline(P, M.Icon, (float)Pt.X, (float)Pt.Y, IconPx, 1.f);
		}
		P.NextLayer();
	}
	const FSlateFontInfo CountFont = LabelFont(EDragonFace::Garamond, 12.f);
	for (int32 g = 0; g < GlyphIdx.Num(); ++g)
	{
		const FDragonChartMark& M = F.Marks[GlyphIdx[g]];
		const FVector2D Pt = V.UVToLocal(M.UV);
		if (M.bObjective)
		{
			if (M.RadiusUV <= 0.f) P.Diamond((float)Pt.X, (float)Pt.Y, 4.f, Ember, true);
			else Icon(P, M.Icon, (float)Pt.X, (float)Pt.Y, IconPx * 0.8f, Ember);
			continue;
		}
		Icon(P, M.Icon, (float)Pt.X, (float)Pt.Y, IconPx, M.Tint);
		if (GlyphCount[g] > 0)
		{
			// "+3": the glyphs folded into this one (zoom in to part them)
			const FString N = FString::Printf(TEXT("+%d"), GlyphCount[g]);
			P.TxtFont(N, (float)Pt.X + IconPx * 0.42f, (float)Pt.Y - IconPx * 0.62f, CountFont,
				bEagle ? FDragonUIStyle::Color(EDragonColor::Frost) : FDragonUIStyle::Color(EDragonColor::InkFaded), 0.f, EDragonTextFx::None);
		}
	}
	P.NextLayer();

	// His pins' own words beside them, in their ink (in charcoal too: they are his).
	if (F.LayerOn(EDragonChartLayer::Pins))
	{
		const FSlateFontInfo PinFont = LabelFont(EDragonFace::GaramondItalic, 14.f);
		const FLinearColor PinHalo = bEagle ? FLinearColor(0.f, 0.02f, 0.04f, 0.55f) : FDragonUIStyle::Color(EDragonColor::Vellum, 0.75f);
		for (int32 Pass = 0; Pass < 2; ++Pass)
		{
			for (const FDragonChartMark& M : F.Marks)
			{
				if (M.Layer != EDragonChartLayer::Pins || M.Label.IsEmpty()) continue;
				const FVector2D Pt = V.UVToLocal(M.UV);
				if (!Shown(Pt)) continue;
				float X = (float)Pt.X + IconPx * 0.55f;
				const float Y = (float)Pt.Y - 10.f;
				if (V.Reserved.Right > V.Reserved.Left)
				{
					// (round 2: on 21:9 the rose covered "fish") words that would run under the rose go left of the pin
					const float Wd = (float)P.Measure(M.Label, PinFont).X;
					if (X + Wd > V.Reserved.Left && X < V.Reserved.Right && Y + 16.f > V.Reserved.Top && Y < V.Reserved.Bottom) X = (float)Pt.X - IconPx * 0.55f - Wd;
				}
				if (Pass == 0)
				{
					for (int32 o = 0; o < 4; ++o)
					{
						const float Ang = UE_PI * 0.25f + o * UE_PI * 0.5f;
						P.TxtFont(M.Label, X + FMath::Cos(Ang) * 1.4f, Y + FMath::Sin(Ang) * 1.4f, PinFont, PinHalo, 0.f, EDragonTextFx::None);
					}
				}
				else
				{
					P.TxtFont(M.Label, X, Y, PinFont, M.Tint, 0.f, EDragonTextFx::None);
				}
			}
			P.NextLayer();
		}
	}

	// 7. Labels: sized, then a greedy collision pass (tier first, then size), halos a layer below the names.
	if (!bCharcoal && F.Labels.Num() > 0)
	{
		static TArray<int32> Order;
		static TArray<FSlateRect> Taken;
		Order.Reset();
		Taken.Reset();
		const double PxPerUV = ZoomSide;
		// (round 1) Labels keep clear of the drawn glyphs and the live rose: a label that lands on a glyph tries
		// below it, then above; an island's name that finds no clear spot keeps its own (it never disappears).
		static TArray<FSlateRect> GlyphBoxes;
		GlyphBoxes.Reset();
		for (int32 g = 0; g < GlyphIdx.Num(); ++g)
		{
			const FVector2D Pt = V.UVToLocal(F.Marks[GlyphIdx[g]].UV);
			GlyphBoxes.Add(FSlateRect((float)Pt.X - IconPx * 0.4f, (float)Pt.Y - IconPx * 0.4f, (float)Pt.X + IconPx * 0.4f, (float)Pt.Y + IconPx * 0.4f));
		}
		if (V.Reserved.Right > V.Reserved.Left) Taken.Add(V.Reserved);
		// (round 1: ~20 "Unknown isle" captions floated on empty vellum at z1 and read as debug) below zoom 2 a
		// sighted isle is a small inked "?"; from zoom 2 only the six nearest the view's centre are named.
		static TArray<int32> UnknownNear;
		static TArray<FVector2D> UnknownQ;
		UnknownNear.Reset();
		UnknownQ.Reset();
		const FVector2D ViewC((R.Left + R.Right) * 0.5, (R.Top + R.Bottom) * 0.5);
		for (int32 i = 0; i < F.Labels.Num(); ++i)
		{
			const FDragonChartLabel& L = F.Labels[i];
			L.bShown = false;
			if ((L.Tier == 1 && V.Zoom < 2.f - 1e-3f) || (L.Tier == 2 && V.Zoom < 4.f - 1e-3f)) continue;
			const FVector2D At = V.UVToLocal(L.UV);
			if (!Shown(At)) continue;
			if (L.Tier == 0 && L.bUnknown)
			{
				// (round 2: ~20 "?" littered blank sea) nothing below zoom 2: the ghost coast under the veil says it
				if (V.Zoom < 2.f - 1e-3f) continue;
				UnknownNear.Add(i);
			}
			float Px = L.Px;
			if (L.Tier == 0) Px = LabelPxFor(L, F.TerrainSizeM, PxPerUV);
			const bool bUpper = L.Tier == 0 && !L.bUnknown && Px > 17.f;
			const FSlateFontInfo Font = LabelFont(L.Tier == 0 && !L.bUnknown ? EDragonFace::Marcellus : EDragonFace::GaramondItalic, Px);
			const FVector2D Size = P.Measure(bUpper ? L.Upper : L.Text, Font);
			L.SizeLocal = Size;
			// Islands centre on their anchor; settlements and minor places sit under their glyph.
			const float Y = L.Tier == 0 ? (float)At.Y - (float)Size.Y * 0.6f : (float)At.Y + IconPx * 0.45f;
			// (round 2: "nknown isle" clipped at the 21:9 sheet's edge) kept inside the visible sheet
			const double Lx = FMath::Clamp(At.X - Size.X * 0.5, (double)R.Left + 4.0, FMath::Max((double)R.Left + 4.0, (double)R.Right - Size.X - 4.0));
			const double Ly = FMath::Clamp((double)Y, (double)R.Top + 2.0, FMath::Max((double)R.Top + 2.0, (double)R.Bottom - Size.Y - 2.0));
			L.Local = FVector2D(Lx, Ly);
			Order.Add(i);
		}
		if (UnknownNear.Num() > 6)
		{
			UnknownNear.Sort([&](int32 A, int32 B) { return FVector2D::DistSquared(V.UVToLocal(F.Labels[A].UV), ViewC) < FVector2D::DistSquared(V.UVToLocal(F.Labels[B].UV), ViewC); });
			for (int32 k = 6; k < UnknownNear.Num(); ++k) Order.Remove(UnknownNear[k]);
		}
		Order.Sort([&F](int32 A, int32 B)
		{
			const FDragonChartLabel& La = F.Labels[A];
			const FDragonChartLabel& Lb = F.Labels[B];
			if (La.Tier != Lb.Tier) return La.Tier < Lb.Tier;
			return La.Priority > Lb.Priority;
		});
		auto Hits = [](const FSlateRect& Box, const TArray<FSlateRect>& In)
		{
			for (const FSlateRect& T : In)
				if (Box.Left < T.Right && Box.Right > T.Left && Box.Top < T.Bottom && Box.Bottom > T.Top) return true;
			return false;
		};
		for (int32 i : Order)
		{
			const FDragonChartLabel& L = F.Labels[i];
			const float Shifts[3] = { 0.f, IconPx * 0.75f, -(IconPx * 0.75f + (float)L.SizeLocal.Y * 0.5f) };
			bool bPlaced = false;
			for (int32 k = 0; k < 3 && !bPlaced; ++k)
			{
				const float Y0 = (float)L.Local.Y + Shifts[k];
				const FSlateRect Box((float)L.Local.X - 3.f, Y0 - 1.f, (float)(L.Local.X + L.SizeLocal.X) + 3.f, Y0 + (float)L.SizeLocal.Y + 1.f);
				if (Hits(Box, Taken) || Hits(Box, GlyphBoxes)) continue;
				L.Local.Y = Y0;
				Taken.Add(Box);
				bPlaced = true;
			}
			if (!bPlaced && L.Tier == 0 && !L.bUnknown)
			{
				const FSlateRect Box((float)L.Local.X - 3.f, (float)L.Local.Y - 1.f, (float)(L.Local.X + L.SizeLocal.X) + 3.f, (float)(L.Local.Y + L.SizeLocal.Y) + 1.f);
				if (!Hits(Box, Taken)) { Taken.Add(Box); bPlaced = true; }
			}
			L.bShown = bPlaced;
		}
		Taken.Append(GlyphBoxes);

		// Ink: dark names on a vellum halo; Eagle: Frost names on M1C's dark halo.
		// (round 1: the Eagle halo was a heavy blue blur) Eagle: Frost names with a 1 px Night outline (SYS_UI §8.2)
		const FLinearColor HaloC = bEagle ? FDragonUIStyle::Color(EDragonColor::Night, 0.9f) : FDragonUIStyle::Color(EDragonColor::Vellum, 0.9f);
		const FLinearColor NameC = bEagle ? FDragonUIStyle::Color(EDragonColor::Frost) : FDragonUIStyle::Color(EDragonColor::Ink);
		const FLinearColor FadedC = bEagle ? FDragonUIStyle::Color(EDragonColor::Mist) : FDragonUIStyle::Color(EDragonColor::InkFaded);
		const double RevealUV = F.InkReveal01 * 1.5;
		auto LabelAlpha = [&](const FDragonChartLabel& L)
		{
			if (!bRevealing) return 1.f;
			// Names come in behind the ink as it passes them.
			return FMath::Clamp((float)((RevealUV - FVector2D::Distance(L.UV, F.InkRevealOriginUV)) / 0.05), 0.f, 1.f);
		};
		for (int32 Pass = 0; Pass < 2; ++Pass)
		{
			for (const FDragonChartLabel& L : F.Labels)
			{
				if (!L.bShown) continue;
				const float A = LabelAlpha(L);
				if (A <= 0.01f) continue;
				const float Px = L.Tier == 0 ? LabelPxFor(L, F.TerrainSizeM, PxPerUV) : L.Px;
				const bool bUpper = L.Tier == 0 && !L.bUnknown && Px > 17.f;
				const FString& Text = bUpper ? L.Upper : L.Text;
				const FSlateFontInfo Font = LabelFont(L.Tier == 0 && !L.bUnknown ? EDragonFace::Marcellus : EDragonFace::GaramondItalic, Px);
				const float X = (float)L.Local.X, Y = (float)L.Local.Y;
				if (Pass == 0)
				{
					// (round 2: the Lundr name drowned in the red hatch) a 2 px vellum halo, drawn over the hatch
					const int32 Ways = bEagle ? 4 : 12;
					const float Off = bEagle ? 1.f : 2.f;
					for (int32 o = 0; o < Ways; ++o)
					{
						const float Ang = o * 2.f * UE_PI / Ways;
						P.TxtFont(Text, X + FMath::Cos(Ang) * Off, Y + FMath::Sin(Ang) * Off, Font, FDragonPainter::WithA(HaloC, A), 0.f, EDragonTextFx::None);
					}
				}
				else
				{
					P.TxtFont(Text, X, Y, Font, FDragonPainter::WithA(L.bUnknown ? FadedC : NameC, A), 0.f, EDragonTextFx::None);
				}
			}
			P.NextLayer();
		}
		(void)UnknownQ;
	}

	// 8. The dragon (clamped to the sheet's edge when off it, so he is never lost).
	if (F.bHaveDragon)
	{
		FVector2D Pt = V.UVToLocal(F.DragonUV);
		Pt.X = FMath::Clamp(Pt.X, (double)MX + 8.0, (double)(MX + Sz) - 8.0);
		Pt.Y = FMath::Clamp(Pt.Y, (double)MY + 8.0, (double)(MY + Sz) - 8.0);
		const FVector2D Dir(FMath::Cos(F.DragonYawRad), FMath::Sin(F.DragonYawRad));
		PaintDragon(P, Pt, Dir, 15.f, !bEagle, Now, bReduceMotion, true);
		P.NextLayer();
	}

	P.PopClip();
}

// --- the disc --------------------------------------------------------------------------------------

void FDragonChartPainter::PaintDisc(FDragonPainter& P, const FDragonChartFrame& F, const FVector2D& CentreLocal, float RadiusLocal,
	const FVector2D& CentreM, float RangeM, float HeadingRad, double Now)
{
	if (RadiusLocal <= 4.f || RangeM <= 1.f) return;
	const bool bCharcoal = F.Sheet == EDragonChartSheet::Charcoal;
	const bool bEagle = F.Sheet == EDragonChartSheet::Eagle;
	const double S = FMath::Max(F.TerrainSizeM, 1.0);
	const float CX = (float)CentreLocal.X, CY = (float)CentreLocal.Y, R = RadiusLocal;

	// Heading-up: rotate the world so his heading (cos h, sin h on screen axes) points to -Y.
	const double Phi = -UE_DOUBLE_HALF_PI - (double)HeadingRad;
	const double CosP = FMath::Cos(Phi), SinP = FMath::Sin(Phi);
	const double PxPerM = R / RangeM;
	auto WorldToLocal = [&](const FVector2D& PosM)
	{
		const FVector2D D = PosM - CentreM;
		return CentreLocal + FVector2D(D.X * CosP - D.Y * SinP, D.X * SinP + D.Y * CosP) * PxPerM;
	};
	auto UVToLocal = [&](const FVector2D& UV) { return WorldToLocal(UVToM(UV, S)); };
	auto LocalToUV = [&](const FVector2D& L)
	{
		const FVector2D O = (L - CentreLocal) / PxPerM;
		// The inverse rotation (by -Phi).
		const FVector2D D(O.X * CosP + O.Y * SinP, -O.X * SinP + O.Y * CosP);
		return MToUV(CentreM + D, S);
	};

	// The disc as a convex 64-gon, clipped to the sheet's UV square [0,1]² (fix round 2: clamping each rim
	// vertex's UV squashed every wedge that left the world along its whole length, so near the world's
	// edge the coast was drawn up to ~2x out of place under the trail and the marks). UV is affine in the
	// disc's local space, so clipping in UV and mapping back is exact; past the edge the bare disc shows.
	static TArray<FVector2D> Pts, UVs, ClipA, ClipB;
	static TArray<uint16> Idx;
	ClipA.Reset();
	for (int32 i = 0; i < DiscSegments; ++i)
	{
		const float A = 2.f * UE_PI * i / DiscSegments;
		ClipA.Add(LocalToUV(CentreLocal + FVector2D(FMath::Cos(A), FMath::Sin(A)) * R));
	}
	for (int32 Edge = 0; Edge < 4 && ClipA.Num() >= 3; ++Edge)
	{
		// Keep Value(UV) >= 0: U >= 0, U <= 1, V >= 0, V <= 1.
		auto Value = [Edge](const FVector2D& UV)
		{
			switch (Edge) { case 0: return UV.X; case 1: return 1.0 - UV.X; case 2: return UV.Y; default: return 1.0 - UV.Y; }
		};
		ClipB.Reset();
		for (int32 i = 0; i < ClipA.Num(); ++i)
		{
			const FVector2D& Cur = ClipA[i];
			const FVector2D& Nxt = ClipA[(i + 1) % ClipA.Num()];
			const double VC = Value(Cur), VN = Value(Nxt);
			if (VC >= 0.0) ClipB.Add(Cur);
			if ((VC >= 0.0) != (VN >= 0.0)) ClipB.Add(Cur + (Nxt - Cur) * (VC / (VC - VN)));
		}
		Swap(ClipA, ClipB);
	}
	Pts.Reset();
	UVs.Reset();
	Idx.Reset();
	if (ClipA.Num() >= 3)
	{
		for (const FVector2D& UV : ClipA)
		{
			UVs.Add(UV);
			Pts.Add(UVToLocal(UV));
		}
		// Convex: a fan from the first vertex.
		for (int32 i = 1; i + 1 < ClipA.Num(); ++i)
		{
			Idx.Add(0);
			Idx.Add((uint16)i);
			Idx.Add((uint16)(i + 1));
		}
	}
	P.Disc(CX, CY, R, FDragonUIStyle::Color(bEagle ? EDragonColor::Night : EDragonColor::VellumShade, 0.9f));
	P.NextLayer();
	// (round 1: the cream disc was the brightest thing in the top-right over a dark sea) the vellum at x0.8,
	// the disc at 85 %
	const FLinearColor DiscTint = bEagle ? FLinearColor(0.9f, 0.9f, 0.9f, 0.85f) : FLinearColor(0.8f, 0.78f, 0.74f, 0.85f);
	if (HasResource(F.SheetBrush)) P.TexturedMesh(F.SheetBrush, Pts, UVs, Idx, DiscTint);
	P.NextLayer();
	if (HasResource(F.FogBrush))
		P.TexturedMesh(F.FogBrush, Pts, UVs, Idx, bEagle ? FLinearColor(0.80f, 0.83f, 0.86f, 1.f) : FLinearColor(0.8f, 0.78f, 0.74f, 1.f));   // (round 2) Eagle: cloud-white, as on the sheet
	P.NextLayer();

	const float Inner = R - 3.f;
	auto Inside = [&](const FVector2D& L) { return FVector2D::DistSquared(L, CentreLocal) < (double)(Inner * Inner); };

	// The trail's tail.
	if (F.LayerOn(EDragonChartLayer::Trail))
	{
		if (bCharcoal) PaintTrail(P, F, UVToLocal, Inside, FDragonUIStyle::Color(EDragonColor::Ink, 0.55f), 2.2f, ETrailLook::Charcoal);
		else PaintTrail(P, F, UVToLocal, Inside, bEagle ? FDragonUIStyle::Color(EDragonColor::Frost, 0.9f) : FDragonUIStyle::Color(EDragonColor::MadderInk, 0.9f), 1.6f, ETrailLook::Dashed);
		P.NextLayer();
	}

	// Marks inside the disc; the objective and the track pinned to the rim when beyond it.
	const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
	const float IconPx = 16.f;
	for (int32 Pass = 0; Pass < 2; ++Pass)
	{
		for (const FDragonChartMark& M : F.Marks)
		{
			if (!F.LayerOn(M.Layer) || (bCharcoal && M.Layer != EDragonChartLayer::Pins)) continue;
			// (M3 round 2: four landmark glyphs cluttered a 200 px disc) the disc shows only the settlements,
			// the camps, the objective and what he tracks; the HUD pins an off-disc objective as a chevron
			if (!M.bObjective && !M.bTracked)
			{
				if (M.Layer == EDragonChartLayer::Pins || M.Layer == EDragonChartLayer::Story) continue;
				if (M.Layer == EDragonChartLayer::Places && M.Icon != FName(TEXT("chart.settlement"))) continue;
			}
			FVector2D L = UVToLocal(M.UV);
			const bool bIn = Inside(L);
			const bool bRim = M.bTracked && !M.bObjective;
			if (!bIn && !bRim) continue;
			if (!bIn)
			{
				const FVector2D D = (L - CentreLocal).GetSafeNormal();
				L = CentreLocal + D * (R - 9.f);
			}
			if (Pass == 0)
			{
				if (bEagle && !M.bObjective) IconOutline(P, M.Icon, (float)L.X, (float)L.Y, IconPx, 1.f);
				continue;
			}
			if (M.bObjective)
			{
				P.Ring((float)L.X, (float)L.Y, 6.f, Ember, 2.f);
				P.Disc((float)L.X, (float)L.Y, 1.8f, Ember, 8);
			}
			else
			{
				if (M.bTracked) P.Ring((float)L.X, (float)L.Y, IconPx * 0.62f, Ember, 1.6f);
				Icon(P, M.Icon, (float)L.X, (float)L.Y, bIn ? IconPx : IconPx * 0.8f, M.Tint);
			}
		}
		P.NextLayer();
	}

	// The dragon at the centre, always pointing up.
	PaintDragon(P, CentreLocal, FVector2D(0.0, -1.0), 9.f, !bEagle, Now, FDragonUIStyle::IsReducedMotion(), false);
	P.NextLayer();

	// The Night ring with a hairline, then the turning letters on it (N in Bronze).
	static FDragonTuned RingPx(TEXT("Minimap.Ring"), 3.f);
	P.Ring(CX, CY, R + RingPx.Get() * 0.5f, FDragonUIStyle::Color(EDragonColor::Night, 0.85f), RingPx.Get());
	// a bronze bezel (round 1)
	P.Ring(CX, CY, R + RingPx.Get() + 1.5f, FDragonUIStyle::Color(EDragonColor::Bronze, 0.9f), 2.f);
	P.NextLayer();
	for (int32 k = 0; k < 4; ++k)
	{
		// North is -Y in the world: its screen direction after the turn.
		const double Ang = k * UE_DOUBLE_HALF_PI;
		const FVector2D W(FMath::Sin(Ang), -FMath::Cos(Ang));
		const FVector2D D(W.X * CosP - W.Y * SinP, W.X * SinP + W.Y * CosP);
		const FVector2D L = CentreLocal + D * (R + RingPx.Get() * 0.5f);
		const FLinearColor C = k == 0 ? FDragonUIStyle::Color(EDragonColor::Bronze) : FDragonUIStyle::Color(EDragonColor::Frost);
		P.Disc((float)L.X, (float)L.Y, 8.f, FDragonUIStyle::Color(EDragonColor::Night, 0.85f));
		P.Txt(RimLetter(k), (float)L.X, (float)L.Y - 8.5f, EDragonType::Numeral, C, 0.5f, EDragonTextFx::None, 13.f);
	}
	P.NextLayer();
}
