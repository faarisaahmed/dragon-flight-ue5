#include "UI/Chart/SDragonChart.h"
#include "UI/DragonUIFake.h"

#include "Core/DragonAtlasCore.h"
#include "DragonAtlasSubsystem.h"
#include "DragonCoreBridge.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "DragonMarkers.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Input/Events.h"
#include "Input/NavigationReply.h"
#include "InputCoreTypes.h"
#include "UI/DragonInput.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"

// Mór's Chart: the view, input and actions (IMPL_M3 §4.2; SYS_UI §8.5-8.6). The paint is in
// ChartPanel.cpp (the widget's furniture) and DragonChartPainter.cpp (the sheet itself). The M1C
// chart's feel is kept: eased zoom about the cursor, drag to pan, the pad's soft cursor at
// 380·d² px/s (1100 after 0.6 s) with magnetism, right-stick pan, trigger zoom, Retina-safe hit
// tests (everything in local units from the geometry, never screen pixels).

// Defined in DragonAtlasFake.cpp (P7): while a -UiFake chart scene is applied, the view it wants.
namespace DragonAtlasFakeLink
{
	bool ChartView(EDragonChartStyle& OutStyle, FVector2D& OutCentreUV, float& OutZoom);
}

namespace
{
	namespace Atlas = DragonCore::Atlas;

	constexpr float GZoomMin = 1.f;
	constexpr float GZoomMax = 8.f;
	constexpr float GZoomPerNotch = 1.25f;
	// Pad (SYS_UI §8.5): cursor 380·d² px/s, 1100 after a 0.6 s hold; right stick pans 900 px/s;
	// triggers zoom 1.8x per second; magnetism within 28 px (50 % speed, snaps on release).
	constexpr float GStickDead = 0.18f;
	constexpr float GCursorSlow = 380.f;
	constexpr float GCursorFast = 1100.f;
	constexpr float GCursorRampAfter = 0.6f;
	constexpr float GPanSpeed = 900.f;
	constexpr float GTriggerZoomPerS = 1.8f;
	constexpr float GMagnetPx = 28.f;
	constexpr float GNavPanStep = 90.f;
	constexpr float GMouseHitPx = 14.f;
	constexpr double GRevealS = 6.0;
	constexpr double GPinHoldS = 0.4;
	constexpr int32 GLegendRows = 1 + (int32)EDragonChartLayer::Count;

	UWorld* ChartWorld()
	{
		return GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	/** Radial dead zone with the live range rescaled to 0..1 (no jump at the edge of the dead zone). */
	FVector2D DeadZone(const FVector2D& V)
	{
		const double M = V.Size();
		if (M < GStickDead) return FVector2D::ZeroVector;
		const double Out = FMath::Min((M - GStickDead) / (1.0 - GStickDead), 1.0);
		return V / M * Out;
	}

	FVector2D RectCentre(const FSlateRect& R) { return FVector2D(((double)R.Left + (double)R.Right) * 0.5, ((double)R.Top + (double)R.Bottom) * 0.5); }
	double RectSide(const FSlateRect& R) { return (double)R.Right - (double)R.Left; }
	bool InRect(const FSlateRect& R, const FVector2D& P) { return P.X >= R.Left && P.X <= R.Right && P.Y >= R.Top && P.Y <= R.Bottom; }

	bool IsPadDevice()
	{
		const UDragonUISubsystem* UI = UDragonUISubsystem::Get(ChartWorld());
		return UI ? UI->GetDevice() == EUiInputDevice::Gamepad : DragonWidgets::GlyphDevice() == EUiInputDevice::Gamepad;
	}

	/** The pawn's pose (metres, UE yaw radians, altitude above the sea in metres). */
	bool DragonPose(UWorld* World, FVector2D& OutPosM, float& OutYawRad, float* OutAltM = nullptr)
	{
		const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		const APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		if (!Pawn) return false;
		const FVector L = Pawn->GetActorLocation() / 100.0;
		OutPosM = FVector2D(L.X, L.Y);
		OutYawRad = FMath::DegreesToRadians((float)Pawn->GetActorRotation().Yaw);
		if (OutAltM) *OutAltM = (float)L.Z;
		return true;
	}

	/** Compass bearing (0 north = -Y, 90 east) from A to B, metres. */
	int32 BearingDeg(const FVector2D& From, const FVector2D& To)
	{
		const FVector2D D = To - From;
		const double Deg = FMath::RadiansToDegrees(FMath::Atan2(D.X, -D.Y));
		return (FMath::RoundToInt((float)Deg) % 360 + 360) % 360;
	}

	int32 CodePoints(const FString& S)
	{
		int32 N = 0;
		for (const TCHAR C : S)
		{
			// A low surrogate completes a pair already counted (UTF-16 TCHAR platforms).
			if ((uint32)C >= 0xDC00 && (uint32)C <= 0xDFFF && sizeof(TCHAR) == 2) continue;
			++N;
		}
		return N;
	}

	FDragonActionBarItem BarItem(EDragonAction Action, const FString& Label, bool bHold = false, bool bEnabled = true)
	{
		FDragonActionBarItem Item;
		Item.Action = (uint8)Action;
		Item.Label = FText::FromString(Label);
		Item.bHold = bHold;
		Item.bEnabled = bEnabled;
		return Item;
	}

	/** The mark or island label nearest At within reach (charcoal: pins only). Returns false when none. */
	bool NearestTarget(const FDragonChartFrame& F, const FDragonChartPainter::FView& V, const FVector2D& At, float ReachPx,
		int32& OutMark, int32& OutLabel, FVector2D& OutLocal)
	{
		OutMark = OutLabel = INDEX_NONE;
		const bool bCharcoal = F.Sheet == EDragonChartSheet::Charcoal;
		double Best = TNumericLimits<double>::Max();
		for (int32 i = 0; i < F.Marks.Num(); ++i)
		{
			const FDragonChartMark& M = F.Marks[i];
			if (!F.LayerOn(M.Layer) || (bCharcoal && M.Layer != EDragonChartLayer::Pins)) continue;
			const FVector2D L = V.UVToLocal(M.UV);
			// Pins win a tie with what they were placed on (a pin on a cairn is the pin).
			const double D = FVector2D::Distance(At, L) - (M.Layer == EDragonChartLayer::Pins ? 4.0 : 0.0);
			if (D < ReachPx && D < Best) { Best = D; OutMark = i; OutLocal = L; }
		}
		if (OutMark != INDEX_NONE || bCharcoal) return OutMark != INDEX_NONE;
		const double SidePx = RectSide(V.SheetLocal) * V.Zoom;
		for (int32 i = 0; i < F.Labels.Num(); ++i)
		{
			const FDragonChartLabel& L = F.Labels[i];
			if (L.Tier != 0) continue;
			const FVector2D P = V.UVToLocal(L.UV);
			const double Rpx = L.Priority / FMath::Max(F.TerrainSizeM, 1.0) * SidePx;
			const double D = FVector2D::Distance(At, P);
			if (D < FMath::Max(Rpx * 0.7, (double)ReachPx) && D < Best) { Best = D; OutLabel = i; OutLocal = P; }
		}
		return OutLabel != INDEX_NONE;
	}
}

// --- construction and strings ------------------------------------------------------------------

void SDragonChart::Construct(const FArguments& InArgs)
{
	bAllowInput = InArgs._bAllowInput;
	ResolveStrings();
	// Q13: Mór's ink by default; the player's last choice persists (FDragonUISettings::ChartStyle).
	Style = FDragonUISettings::Get().ChartStyle == (uint8)EDragonChartStyle::Eagle ? EDragonChartStyle::Eagle : EDragonChartStyle::Ink;
	OpenedAt = DragonUINow();
	// The first view without consuming the ink reveal: the page may be built long before it is shown.
	GatherNow(true);
	Centre = Frame.bHaveDragon ? Frame.DragonUV : FVector2D(0.5, 0.5);
	ZoomLevel = ZoomTarget = Frame.bHaveDragon ? 2.f : 1.f;
	bCursorToCentre = true;
	ClampView();
}

void SDragonChart::ResolveStrings()
{
	auto S = [](const TCHAR* Key) { return FDragonStrings::Get(Key).ToString(); };
	TitleInk = S(TEXT("ui.chart.title_ink"));
	TitleEagle = S(TEXT("ui.chart.title_eagle"));
	NorthStr = S(TEXT("ui.chart.north"));
	UnknownIsle = S(TEXT("ui.chart.unknown_isle"));
	ScaleStr[0] = S(TEXT("ui.chart.scale.half"));
	const int32 Kms[3] = { 1, 2, 5 };
	for (int32 i = 0; i < 3; ++i)
	{
		FFormatNamedArguments Args;
		Args.Add(TEXT("n"), FText::AsNumber(Kms[i]));
		ScaleStr[i + 1] = FDragonStrings::Format(TEXT("ui.chart.scale.km"), Args).ToString();
	}
	static const TCHAR* LayerKeys[(int32)EDragonChartLayer::Count] = { TEXT("ui.chart.layer.story"), TEXT("ui.chart.layer.places"),
		TEXT("ui.chart.layer.hunters"), TEXT("ui.chart.layer.trail"), TEXT("ui.chart.layer.pins"), TEXT("ui.chart.layer.grid") };
	for (int32 i = 0; i < (int32)EDragonChartLayer::Count; ++i) LayerNames[i] = S(LayerKeys[i]);
	StyleNames[0] = S(TEXT("ui.chart.style.ink"));
	StyleNames[1] = S(TEXT("ui.chart.style.eagle"));

	static const TCHAR* ShapeKeys[8] = { TEXT("ui.chart.pin_shape.stone"), TEXT("ui.chart.pin_shape.eye"), TEXT("ui.chart.pin_shape.knot"),
		TEXT("ui.chart.pin_shape.flame"), TEXT("ui.chart.pin_shape.tree"), TEXT("ui.chart.pin_shape.wave"), TEXT("ui.chart.pin_shape.question"),
		TEXT("ui.chart.pin_shape.cross") };
	static const TCHAR* InkKeys[4] = { TEXT("ui.chart.pin_ink.ink"), TEXT("ui.chart.pin_ink.woad"), TEXT("ui.chart.pin_ink.madder"), TEXT("ui.chart.pin_ink.ochre") };
	static const TCHAR* PresetKeys[8] = { TEXT("ui.chart.pin_preset.0"), TEXT("ui.chart.pin_preset.1"), TEXT("ui.chart.pin_preset.2"),
		TEXT("ui.chart.pin_preset.3"), TEXT("ui.chart.pin_preset.4"), TEXT("ui.chart.pin_preset.5"), TEXT("ui.chart.pin_preset.6"),
		TEXT("ui.chart.pin_preset.7") };
	for (int32 i = 0; i < 8; ++i) { Str.Shapes[i] = S(ShapeKeys[i]); Str.Presets[i] = S(PresetKeys[i]); }
	for (int32 i = 0; i < 4; ++i) Str.Inks[i] = S(InkKeys[i]);
	Str.PickerTitle[0] = S(TEXT("ui.chart.picker.shape"));
	Str.PickerTitle[1] = S(TEXT("ui.chart.picker.ink"));
	Str.PickerTitle[2] = S(TEXT("ui.chart.picker.label"));
	Str.TypeHint = S(TEXT("ui.chart.picker.type_hint"));
	Str.PadHint = S(TEXT("ui.chart.picker.pad_hint"));
	Str.CharcoalNote = S(TEXT("ui.chart.charcoal_note"));
	Str.Unfinished = S(TEXT("ui.chart.unfinished"));
	Str.MorNote[0] = S(TEXT("ui.chart.mor_note.1"));
	Str.MorNote[1] = S(TEXT("ui.chart.mor_note.2"));
	Str.MorNote[2] = S(TEXT("ui.chart.mor_note.sign"));
	Str.Legend = S(TEXT("ui.chart.legend"));
	Str.StyleHint = S(TEXT("ui.chart.style"));
	Str.Me = S(TEXT("ui.chart.me"));
	Str.InkReveal = S(TEXT("ui.chart.ink_reveal"));
	Str.Track = S(TEXT("ui.chart.track"));
	Str.Untrack = S(TEXT("ui.chart.untrack"));
	Str.Pin = S(TEXT("ui.chart.pin"));
	Str.Unpin = S(TEXT("ui.chart.unpin"));
	Str.Inspect = S(TEXT("ui.chart.inspect"));
	Str.Choose = S(TEXT("ui.chart.choose"));
	Str.SetPin = S(TEXT("ui.chart.set_pin"));
	Str.Cancel = S(TEXT("ui.chart.cancel"));
	Str.Toggle = S(TEXT("ui.chart.toggle"));
}

// --- view --------------------------------------------------------------------------------------

FDragonChartPainter::FView SDragonChart::ViewFor(const FVector2D& Size) const
{
	FDragonChartPainter::FView V;
	V.SheetLocal = SheetRectFor(Size);
	V.CentreUV = Centre;
	V.Zoom = ZoomLevel;
	return V;
}

void SDragonChart::ClampView()
{
	ZoomLevel = FMath::Clamp(ZoomLevel, GZoomMin, GZoomMax);
	ZoomTarget = FMath::Clamp(ZoomTarget, GZoomMin, GZoomMax);
	const double Half = 0.5 / ZoomLevel;
	Centre.X = FMath::Clamp(Centre.X, Half, 1.0 - Half);
	Centre.Y = FMath::Clamp(Centre.Y, Half, 1.0 - Half);
}

void SDragonChart::ResetView()
{
	GatherNow(true);
	// SYS_UI §8.5: every opening centres on him at zoom 2 (M1C opened the whole sheet at 1).
	ZoomLevel = ZoomTarget = Frame.bHaveDragon ? 2.f : 1.f;
	Centre = Frame.bHaveDragon ? Frame.DragonUV : FVector2D(0.5, 0.5);
	ZoomAnchor = FVector2D(-1.0, -1.0);
	NavPan = StickPan = StickCursor = FVector2D::ZeroVector;
	TriggerL = TriggerR = 0.f;
	StickHeldSince = -1.0;
	bDragging = false;
	// Reset mid-drag (the tab switched with the button held): the tabs and action bar need the mouse back.
	DragonWidgets::DropMouseCapture(*this);
	Picker.bOpen = false;
	bLegendFocus = false;
	HoldPinId = 0;
	Hover = FHover();
	LastHoverId = NAME_None;
	LastHoverPin = 0;
	CardKey = 0;
	bShotView = false;
	OpenedAt = DragonUINow();

	// The hand-over (C30): the first opening after chart_inked plays Mór's ink spreading over his charcoal.
	MaybeStartInkReveal();

	// A pad user gets the soft cursor at once, in the middle of the sheet.
	bPadCursor = bAllowInput && IsPadDevice();
	Cursor = RectCentre(SheetRectFor(CachedSize));
	bCursorToCentre = true;
	ClampView();
}

void SDragonChart::Zoom(float Notches, const FVector2D& AboutLocal)
{
	ZoomTarget = FMath::Clamp(ZoomTarget * FMath::Pow(GZoomPerNotch, Notches), GZoomMin, GZoomMax);
	ZoomAnchor = AboutLocal;
	if (FDragonUIStyle::IsReducedMotion())
	{
		// No eased zoom under Reduce Motion: jump, keeping the anchor still.
		const FDragonChartPainter::FView V = ViewFor(CachedSize);
		const FVector2D Anchor = (AboutLocal.X < 0.0 || AboutLocal.Y < 0.0) ? RectCentre(V.SheetLocal) : AboutLocal;
		const FVector2D At = V.LocalToUV(Anchor);
		Centre = At + (Centre - At) * (ZoomLevel / ZoomTarget);
		ZoomLevel = ZoomTarget;
		ClampView();
	}
}

void SDragonChart::Pan(const FVector2D& DeltaLocal)
{
	const double Sz = FMath::Max(RectSide(SheetRectFor(CachedSize)), 1.0);
	Centre += DeltaLocal / Sz / ZoomLevel;
	ClampView();
}

void SDragonChart::CentreOnDragon(float InZoom)
{
	ZoomLevel = ZoomTarget = FMath::Clamp(InZoom, GZoomMin, GZoomMax);
	if (Frame.bHaveDragon) Centre = Frame.DragonUV;
	ClampView();
	if (bPadCursor) Cursor = ViewFor(CachedSize).UVToLocal(Frame.DragonUV);
	bLegendFocus = false;
	DragonWidgets::Sound(EUiSfx::Step);
}

void SDragonChart::SetShotView(const FVector2D& CentreUV, float InZoom)
{
	bShotView = true;
	Centre = CentreUV;
	ZoomLevel = ZoomTarget = FMath::Clamp(InZoom, GZoomMin, GZoomMax);
	ZoomAnchor = FVector2D(-1.0, -1.0);
	NavPan = StickPan = StickCursor = FVector2D::ZeroVector;
	bPadCursor = false;
	bMouseInside = false;
	bDragging = false;
	RevealStartedAt = -1.0;
	Frame.InkReveal01 = -1.f;
	Hover = FHover();
	ClampView();
	FrameSerial = MAX_uint32;
}

void SDragonChart::SetShotPickerOpen(bool bOpen)
{
	Picker.bOpen = bOpen;
	Picker.AtUV = Centre;
	Picker.Stage = 0;
	Picker.Shape = (int32)Atlas::PinShape::Eye;
	Picker.Ink = (int32)Atlas::PinInk::Woad;
	Picker.Label.Reset();
	Picker.Preset = 0;
}

// --- style and layers ----------------------------------------------------------------------------

void SDragonChart::SetStyle(EDragonChartStyle InStyle)
{
	if (InStyle == Style) return;
	Style = InStyle;
	FrameSerial = MAX_uint32;
	CardKey = 0;
	// The player's choice persists (a shot's view never does).
	if (!bShotView)
	{
		FDragonUISettings::Edit(EDragonSettingsGroup::Hud, [InStyle](FDragonUISettings& S) { S.ChartStyle = (uint8)InStyle; });
	}
	// A chart opened in Eagle kept the hand-over for the first Ink view: this is it.
	MaybeStartInkReveal();
}

void SDragonChart::MaybeStartInkReveal()
{
	// (fix round 2) The reveal is consumed (and saved as played) only when the Ink sheet will show it: a
	// player whose chart opens in Eagle relief would otherwise lose Mór's hand-over for good.
	if (!bAllowInput || bShotView || RevealStartedAt >= 0.0) return;
	UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(ChartWorld());
	if (!A || A->SheetFor(Style) != EDragonChartSheet::Ink || !A->ConsumeInkReveal()) return;
	RevealStartedAt = FDragonUIStyle::IsReducedMotion() ? -1.0 : DragonUINow();
	Frame.InkReveal01 = RevealStartedAt >= 0.0 ? 0.f : -1.f;
	UE_LOG(LogDragon, Log, TEXT("[UI] chart: the ink reveal%s"), RevealStartedAt >= 0.0 ? TEXT("") : TEXT(" (instant: reduce motion)"));
}

void SDragonChart::ToggleStyle()
{
	SetStyle(Style == EDragonChartStyle::Ink ? EDragonChartStyle::Eagle : EDragonChartStyle::Ink);
	DragonWidgets::Sound(EUiSfx::Tab);
}

void SDragonChart::SetLayer(EDragonChartLayer Layer, bool bOn)
{
	if (Layer >= EDragonChartLayer::Count) return;
	Frame.bLayer[(int32)Layer] = bOn;
	FrameSerial = MAX_uint32;
}

void SDragonChart::ToggleLegendRow(int32 Row)
{
	if (Row <= 0)
	{
		ToggleStyle();
		return;
	}
	const EDragonChartLayer L = (EDragonChartLayer)FMath::Clamp(Row - 1, 0, (int32)EDragonChartLayer::Count - 1);
	const bool bInkOnly = L == EDragonChartLayer::Story || L == EDragonChartLayer::Places || L == EDragonChartLayer::Hunters;
	if (bInkOnly && Frame.Sheet == EDragonChartSheet::Charcoal)
	{
		// "Mór has not inked it yet": the row is greyed and refuses.
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	SetLayer(L, !IsLayerOn(L));
	DragonWidgets::Sound(EUiSfx::Step);
}

// --- gathering (game thread) -------------------------------------------------------------------------

void SDragonChart::GatherNow(bool bForce)
{
	UWorld* World = ChartWorld();
	const UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(World);
	const UDragonMarkerSubsystem* MS = UDragonMarkerSubsystem::Get(World);
	uint32 Layers = 0;
	for (int32 i = 0; i < (int32)EDragonChartLayer::Count; ++i)
		if (Frame.bLayer[i]) Layers |= 1u << i;
	uint32 Key = HashCombine(GetTypeHash(A ? A->GetSerial() : 0u), GetTypeHash(MS ? MS->GetSerial() : 0u));
	Key = HashCombine(Key, GetTypeHash(((uint32)Style << 8) | Layers | (A ? 0x10000u : 0u) | (MS ? 0x20000u : 0u)));
	if (Key == MAX_uint32) Key = 0;

	if (bForce || Key != FrameSerial)
	{
		bool On[(int32)EDragonChartLayer::Count];
		for (int32 i = 0; i < (int32)EDragonChartLayer::Count; ++i) On[i] = Frame.bLayer[i];
		const float Reveal = Frame.InkReveal01;
		FDragonChartPainter::Gather(World, Style, On, Frame);
		Frame.InkReveal01 = Reveal;
		FrameSerial = Key;
		CardKey = 0;
		// The legend's counts ("Cairns 3 of 12" style: places, camps scouted, pins of 64).
		for (int32 i = 0; i < (int32)EDragonChartLayer::Count; ++i)
		{
			const EDragonChartLayer L = (EDragonChartLayer)i;
			const bool bCounted = L == EDragonChartLayer::Places || L == EDragonChartLayer::Hunters || L == EDragonChartLayer::Pins;
			if (bCounted && Frame.Total[i] > 0)
			{
				FFormatNamedArguments Args;
				Args.Add(TEXT("n"), FText::AsNumber(Frame.Count[i]));
				Args.Add(TEXT("total"), FText::AsNumber(Frame.Total[i]));
				CountStr[i] = FDragonStrings::Format(TEXT("ui.chart.count"), Args).ToString();
			}
			else
			{
				CountStr[i].Reset();
			}
		}
		return;
	}

	// The dragon moves every frame (the hub pauses the game, but the chart is not only the hub's).
	FVector2D PosM;
	float Yaw = 0.f;
	Frame.bHaveDragon = DragonPose(World, PosM, Yaw);
	if (Frame.bHaveDragon)
	{
		Frame.DragonUV = FDragonChartPainter::MToUV(PosM, Frame.TerrainSizeM);
		Frame.DragonYawRad = Yaw;
	}
}

// --- tick ----------------------------------------------------------------------------------------

void SDragonChart::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	const double Now = DragonUINow();
	const float Dt = FMath::Clamp(InDeltaTime, 0.f, 0.1f);
	CachedSize = AllottedGeometry.GetLocalSize();
	const bool bReduced = FDragonUIStyle::IsReducedMotion();

	// -UiFake chart shots: the scene's fixed view, re-applied if anything (an OnShown) reset it.
	{
		EDragonChartStyle ShotStyle = Style;
		FVector2D ShotCentre;
		float ShotZoom = 1.f;
		if (DragonAtlasFakeLink::ChartView(ShotStyle, ShotCentre, ShotZoom))
		{
			if (!bShotView || !Centre.Equals(ShotCentre, 1e-6) || !FMath::IsNearlyEqual(ZoomLevel, FMath::Clamp(ShotZoom, GZoomMin, GZoomMax)))
				SetShotView(ShotCentre, ShotZoom);
			SetStyle(ShotStyle);
		}
	}

	if (bCursorToCentre)
	{
		// The size is only known now (ResetView can run before the first layout).
		bCursorToCentre = false;
		Cursor = RectCentre(SheetRectFor(CachedSize));
	}

	GatherNow(false);

	// The ink reveal: 6 s, then the ink is simply there.
	if (RevealStartedAt >= 0.0)
	{
		const double T = (Now - RevealStartedAt) / GRevealS;
		if (T >= 1.0 || Frame.Sheet != EDragonChartSheet::Ink)
		{
			RevealStartedAt = -1.0;
			Frame.InkReveal01 = -1.f;
		}
		else
		{
			Frame.InkReveal01 = (float)T;
		}
	}
	else
	{
		Frame.InkReveal01 = -1.f;
	}

	// Eased zoom toward the target, keeping the anchor point still under the cursor.
	if (!FMath::IsNearlyEqual(ZoomLevel, ZoomTarget, 1e-4f))
	{
		const FDragonChartPainter::FView V = ViewFor(CachedSize);
		const FVector2D Anchor = (ZoomAnchor.X < 0.0 || ZoomAnchor.Y < 0.0) ? RectCentre(V.SheetLocal) : ZoomAnchor;
		const FVector2D At = V.LocalToUV(Anchor);
		float NewZoom = bReduced ? ZoomTarget : FMath::Lerp(ZoomLevel, ZoomTarget, 1.f - FMath::Exp(-16.f * Dt));
		if (FMath::Abs(NewZoom - ZoomTarget) < ZoomTarget * 0.002f) NewZoom = ZoomTarget;
		Centre = At + (Centre - At) * (ZoomLevel / NewZoom);
		ZoomLevel = NewZoom;
		ClampView();
	}

	const bool bFree = !bShotView && !Picker.bOpen;

	// Pad: the triggers zoom continuously about the cursor (or the centre).
	const float Trig = TriggerR - TriggerL;
	if (bFree && FMath::Abs(Trig) > 0.08f)
	{
		const FDragonChartPainter::FView V = ViewFor(CachedSize);
		const FVector2D Anchor = bPadCursor && InRect(V.SheetLocal, Cursor) ? Cursor : RectCentre(V.SheetLocal);
		const FVector2D At = V.LocalToUV(Anchor);
		const float NewZoom = FMath::Clamp(ZoomLevel * FMath::Pow(GTriggerZoomPerS, Trig * Dt), GZoomMin, GZoomMax);
		Centre = At + (Centre - At) * (ZoomLevel / NewZoom);
		ZoomLevel = ZoomTarget = NewZoom;
		ClampView();
	}

	// Pad: the right stick pans (constant on screen, so slower over the land the closer you are).
	const FVector2D PanStick = DeadZone(StickPan);
	if (!bShotView && !PanStick.IsNearlyZero()) Pan(PanStick * GPanSpeed * Dt);

	// Keys and D-pad: each step glides rather than jumps.
	if (NavPan.SizeSquared() > 0.25)
	{
		const FVector2D Step = bReduced ? NavPan : NavPan * (1.f - FMath::Exp(-14.f * Dt));
		Pan(Step);
		NavPan -= Step;
	}
	else
	{
		NavPan = FVector2D::ZeroVector;
	}

	const FDragonChartPainter::FView V = ViewFor(CachedSize);
	const FSlateRect Sheet = V.SheetLocal;
	const FVector2D Move = DeadZone(StickCursor);

	if (Picker.bOpen && Picker.Stage < 2)
	{
		// The radial picker: the stick points at a slot (top first, clockwise).
		if (Move.Size() > 0.5)
		{
			const float Deg = FMath::RadiansToDegrees(FMath::Atan2((float)Move.Y, (float)Move.X)) + 90.f;
			const int32 Slots = Picker.Stage == 0 ? 8 : 4;
			const int32 Slot = ((FMath::RoundToInt(Deg / (360.f / Slots)) % Slots) + Slots) % Slots;
			int32& Sel = Picker.Stage == 0 ? Picker.Shape : Picker.Ink;
			if (Sel != Slot) { Sel = Slot; DragonWidgets::Sound(EUiSfx::Focus); }
		}
	}
	else if (!bShotView && !Picker.bOpen)
	{
		// Pad: the soft cursor on the left stick, slowed and then caught by marks and isles near it.
		int32 NearMark = INDEX_NONE, NearLabel = INDEX_NONE;
		FVector2D NearLocal;
		const bool bNear = InRect(Sheet, Cursor) && NearestTarget(Frame, V, Cursor, GMagnetPx, NearMark, NearLabel, NearLocal)
			&& FVector2D::Distance(Cursor, NearLocal) < GMagnetPx;
		if (!Move.IsNearlyZero())
		{
			bPadCursor = true;
			if (StickHeldSince < 0.0) StickHeldSince = Now;
			const double M = Move.Size();
			const float Ramp = FMath::Clamp((float)((Now - StickHeldSince - GCursorRampAfter) / 0.5), 0.f, 1.f);
			float Speed = FMath::Lerp(GCursorSlow, GCursorFast, Ramp) * (float)(M * M);
			if (bNear) Speed *= 0.5f;
			Cursor += Move / M * Speed * Dt;
			// The legend's rows are reachable to the right of the sheet; elsewhere pushing against the
			// sheet's edge pans instead, so the cursor never has to leave to look further.
			const FSlateRect Leg0 = LegendRowRect(CachedSize, 0), LegN = LegendRowRect(CachedSize, GLegendRows - 1);
			const bool bLegendBand = Cursor.Y >= Leg0.Top && Cursor.Y <= LegN.Bottom;
			FVector2D Push = FVector2D::ZeroVector;
			if (Cursor.X < Sheet.Left + 24.f && Move.X < 0.0) Push.X = Move.X;
			if (Cursor.X > Sheet.Right - 24.f && Move.X > 0.0 && !bLegendBand && !InRect(Leg0, Cursor)) Push.X = Move.X;
			if (Cursor.Y < Sheet.Top + 24.f && Move.Y < 0.0 && Cursor.X <= Sheet.Right) Push.Y = Move.Y;
			if (Cursor.Y > Sheet.Bottom - 24.f && Move.Y > 0.0 && Cursor.X <= Sheet.Right) Push.Y = Move.Y;
			if (!Push.IsNearlyZero()) Pan(Push * GPanSpeed * 0.6f * Dt);
		}
		else
		{
			StickHeldSince = -1.0;
			if (bPadCursor && bNear)
			{
				// Released near a mark or an isle: settle onto it.
				Cursor = bReduced ? NearLocal : FMath::Lerp(Cursor, NearLocal, 1.f - FMath::Exp(-14.f * Dt));
			}
		}
		if (bPadCursor)
		{
			const FSlateRect Leg0 = LegendRowRect(CachedSize, 0), LegN = LegendRowRect(CachedSize, GLegendRows - 1);
			const bool bBand = Cursor.Y >= Leg0.Top && Cursor.Y <= LegN.Bottom;
			// The gap between the sheet and the legend is crossed in one step, whichever way he pushes.
			if (bBand && Cursor.X > Sheet.Right - 6.0 && Cursor.X < Leg0.Left + 6.0)
				Cursor.X = Move.X > 0.0 ? (double)Leg0.Left + 6.0 : Move.X < 0.0 ? (double)Sheet.Right - 6.0 : Cursor.X;
			const bool bInLegend = bBand && Cursor.X >= Leg0.Left;
			if (bInLegend)
			{
				Cursor.X = FMath::Clamp(Cursor.X, (double)Leg0.Left + 6.0, (double)Leg0.Right - 6.0);
				// The pad's cursor over a row is the legend's focus (A toggles it).
				for (int32 Row = 0; Row < GLegendRows; ++Row)
				{
					if (InRect(LegendRowRect(CachedSize, Row), Cursor))
					{
						if (!bLegendFocus || LegendRow != Row) DragonWidgets::Sound(EUiSfx::Focus);
						bLegendFocus = true;
						LegendRow = Row;
						break;
					}
				}
			}
			else
			{
				bLegendFocus = false;
				Cursor.X = FMath::Clamp(Cursor.X, (double)Sheet.Left + 6.0, (double)Sheet.Right - 6.0);
				Cursor.Y = FMath::Clamp(Cursor.Y, (double)Sheet.Top + 6.0, (double)Sheet.Bottom - 6.0);
			}
		}
	}

	// [X] held on a pin: it goes after 0.4 s (the hold mark fills on the card).
	if (HoldPinId != 0 && HoldStartedAt >= 0.0 && Now - HoldStartedAt >= GPinHoldS)
	{
		if (UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(ChartWorld()))
		{
			const bool bGone = A->RemovePin(HoldPinId);
			DragonWidgets::Sound(bGone ? EUiSfx::Back : EUiSfx::Deny);
		}
		HoldPinId = 0;
		HoldStartedAt = -1.0;
		FrameSerial = MAX_uint32;
	}

	UpdateHover(ViewFor(CachedSize), Now);
	UpdateInspect();
	UpdateReadout();
	// The pulse ring never rests and the copies above changed what OnPaint reads: repaint (cheap, and
	// correct even if the viewport ever runs under global invalidation).
	Invalidate(EInvalidateWidgetReason::Paint);
}

// --- hover, card and readout ----------------------------------------------------------------------------

void SDragonChart::UpdateHover(const FDragonChartPainter::FView& V, double Now)
{
	FHover New;
	const bool bPointer = (bMouseInside || bPadCursor) && !bDragging && !bShotView && !Picker.bOpen && !bLegendFocus;
	if (bPointer && InRect(V.SheetLocal, Cursor))
	{
		int32 MarkI = INDEX_NONE, LabelI = INDEX_NONE;
		FVector2D L;
		if (NearestTarget(Frame, V, Cursor, bPadCursor ? GMagnetPx : GMouseHitPx, MarkI, LabelI, L))
		{
			if (MarkI != INDEX_NONE)
			{
				const FDragonChartMark& M = Frame.Marks[MarkI];
				New.Kind = M.Layer == EDragonChartLayer::Pins ? FHover::EKind::Pin : M.Layer == EDragonChartLayer::Story ? FHover::EKind::Marker : FHover::EKind::Place;
				New.Id = M.Id;
				New.PinId = M.PinId;
				New.UV = M.UV;
			}
			else
			{
				const FDragonChartLabel& Lb = Frame.Labels[LabelI];
				New.Kind = FHover::EKind::Island;
				New.Id = Lb.Id;
				New.UV = Lb.UV;
			}
		}
	}

	const bool bSame = New.Kind == Hover.Kind && New.Id == Hover.Id && New.PinId == Hover.PinId;
	if (!bSame)
	{
		if (New.Kind != FHover::EKind::None) DragonWidgets::Sound(EUiSfx::Focus);
		// A hold on a pin ends when the cursor leaves it.
		if (HoldPinId != 0 && New.PinId != HoldPinId) { HoldPinId = 0; HoldStartedAt = -1.0; }
		Hover.Kind = New.Kind;
		Hover.Id = New.Id;
		Hover.PinId = New.PinId;
		Hover.UV = New.UV;
		LastHoverId = New.Id;
		LastHoverPin = New.PinId;
	}
	// The card's lines change only when the thing or its tenth of a kilometre does.
	const int32 Tenths = (Hover.Kind != FHover::EKind::None && Frame.bHaveDragon)
		? FMath::RoundToInt((float)(FVector2D::Distance(Hover.UV, Frame.DragonUV) * Frame.TerrainSizeM / 100.0)) : -1;
	uint32 Key = HashCombine(GetTypeHash(Hover.Id), GetTypeHash(Hover.PinId));
	Key = HashCombine(Key, GetTypeHash(((uint32)Hover.Kind << 24) ^ (uint32)(Tenths + 1)));
	Key = HashCombine(Key, GetTypeHash(FrameSerial));
	if (Key == 0) Key = 1;
	if (Key != CardKey)
	{
		CardKey = Key;
		BuildCard();
	}
}

void SDragonChart::UpdateInspect()
{
	// The isle under him, else the nearest he has discovered (the panel is never an empty box).
	const FDragonChartLabel* Best = nullptr;
	double BestD = TNumericLimits<double>::Max();
	if (Frame.bHaveDragon)
		for (const FDragonChartLabel& L : Frame.Labels)
		{
			if (L.Tier != 0 || L.bUnknown) continue;
			const double D = FVector2D::DistSquared(L.UV, Frame.DragonUV);
			if (D < BestD) { BestD = D; Best = &L; }
		}
	const int32 Tenths = Best ? FMath::RoundToInt((float)(FMath::Sqrt(BestD) * Frame.TerrainSizeM / 100.0)) : -1;
	uint32 Key = HashCombine(GetTypeHash(Best ? Best->Id : NAME_None), GetTypeHash(Tenths + 1));
	Key = HashCombine(Key, GetTypeHash(FrameSerial));
	if (Key == 0) Key = 1;
	if (Key == InspectKey) return;
	InspectKey = Key;
	Inspect = FHover();
	if (!Best) return;
	Inspect.Kind = FHover::EKind::Island;
	Inspect.Id = Best->Id;
	Inspect.UV = Best->UV;
	// BuildCard fills the hovered card; run it on the inspector's
	Swap(Hover, Inspect);
	BuildCard();
	Swap(Hover, Inspect);
}

void SDragonChart::BuildCard()
{
	Hover.Title.Reset();
	Hover.Gloss.Reset();
	Hover.Line1.Reset();
	Hover.Line2.Reset();
	Hover.Line3.Reset();
	Hover.bTracked = false;
	if (Hover.Kind == FHover::EKind::None) return;

	UWorld* World = ChartWorld();
	const UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(World);
	if (A)
	{
		const Atlas::Track& T = A->GetTrack();
		switch (Hover.Kind)
		{
		case FHover::EKind::Pin: Hover.bTracked = T.Kind == Atlas::TrackKind::Pin && T.Id == std::to_string(Hover.PinId); break;
		case FHover::EKind::Marker: Hover.bTracked = T.Kind == Atlas::TrackKind::Story && T.Id == DragonBridge::ToStd(Hover.Id); break;
		default: Hover.bTracked = T.Kind == Atlas::TrackKind::Place && T.Id == DragonBridge::ToStd(Hover.Id); break;
		}
	}
	const FDragonChartMark* Mark = nullptr;
	for (const FDragonChartMark& M : Frame.Marks)
	{
		if (Hover.Kind == FHover::EKind::Pin ? M.PinId == Hover.PinId && M.PinId != 0 : M.Id == Hover.Id) { Mark = &M; break; }
	}
	auto KindLine = [](FName Icon) -> FString
	{
		static const TPair<const TCHAR*, const TCHAR*> Map[] = {
			{ TEXT("chart.settlement"), TEXT("ui.chart.kind.settlement") }, { TEXT("chart.cairn"), TEXT("ui.chart.kind.cairn") },
			{ TEXT("chart.cairn_lit"), TEXT("ui.chart.kind.cairn_lit") }, { TEXT("chart.stone"), TEXT("ui.chart.kind.stone") },
			{ TEXT("chart.viewpoint"), TEXT("ui.chart.kind.viewpoint") }, { TEXT("chart.lair"), TEXT("ui.chart.kind.lair") },
			{ TEXT("chart.lair_story"), TEXT("ui.chart.kind.lair") }, { TEXT("chart.landmark"), TEXT("ui.chart.kind.landmark") },
			{ TEXT("chart.camp"), TEXT("ui.chart.kind.camp") }, { TEXT("chart.camp_unknown"), TEXT("ui.chart.kind.camp_unknown") },
			{ TEXT("chart.camp_disrupted"), TEXT("ui.chart.kind.camp_disrupted") }, { TEXT("chart.objective"), TEXT("ui.chart.kind.objective") },
			{ TEXT("chart.search"), TEXT("ui.chart.kind.objective") } };
		for (const auto& E : Map)
			if (Icon == FName(E.Key)) return FDragonStrings::Get(E.Value).ToString();
		return FString();
	};

	switch (Hover.Kind)
	{
	case FHover::EKind::Pin:
		if (Mark)
		{
			Hover.Title = Mark->Label.IsEmpty() ? FDragonStrings::Get(TEXT("ui.chart.kind.pin")).ToString() : Mark->Label;
			if (const Atlas::Pin* Pn = A ? A->GetData().Pins.Find(Hover.PinId) : nullptr)
				Hover.Gloss = Str.Shapes[FMath::Clamp((int32)Pn->Shape, 0, 7)] + TEXT(" · ") + Str.Inks[FMath::Clamp((int32)Pn->Ink, 0, 3)];
			Hover.Line1 = FDragonStrings::Get(TEXT("ui.chart.kind.pin")).ToString();
		}
		break;
	case FHover::EKind::Place:
	case FHover::EKind::Marker:
		if (Mark)
		{
			Hover.Line1 = KindLine(Mark->Icon);
			Hover.Title = Mark->Label.IsEmpty() ? Hover.Line1 : Mark->Label;
			if (FDragonIds::IsKnown(Hover.Id)) Hover.Gloss = FDragonIds::Gloss(Hover.Id).ToString();
		}
		break;
	case FHover::EKind::Island:
	{
		const FDragonChartLabel* Label = Frame.Labels.FindByPredicate([this](const FDragonChartLabel& L) { return L.Id == Hover.Id && L.Tier == 0; });
		const bool bUnknown = !Label || Label->bUnknown;
		Hover.Title = bUnknown ? UnknownIsle : Label->Text;
		if (!bUnknown)
		{
			Hover.Gloss = FDragonIds::Gloss(Hover.Id).ToString();
			if (A)
			{
				for (const FDragonChartPlace& Pl : A->GetChartPlaces())
				{
					if (Pl.Id != Hover.Id || Pl.PeakM <= 0.f) continue;
					FFormatNamedArguments Args;
					Args.Add(TEXT("peak"), FDragonUIFormat::Altitude(Pl.PeakM));
					Hover.Line1 = FDragonStrings::Format(TEXT("ui.chart.peak"), Args).ToString();
					break;
				}
			}
		}
		break;
	}
	default:
		break;
	}

	// Distance and bearing from him.
	const FVector2D PosM = FDragonChartPainter::UVToM(Hover.UV, Frame.TerrainSizeM);
	if (Frame.bHaveDragon)
	{
		const FVector2D MeM = FDragonChartPainter::UVToM(Frame.DragonUV, Frame.TerrainSizeM);
		FFormatNamedArguments Args;
		Args.Add(TEXT("km"), FDragonUIFormat::Distance((float)FVector2D::Distance(MeM, PosM)));
		Args.Add(TEXT("deg"), FText::FromString(FString::Printf(TEXT("%03d"), BearingDeg(MeM, PosM))));
		Hover.Line2 = FDragonStrings::Format(TEXT("ui.chart.bearing"), Args).ToString();
	}

	// What the Tíund have been seen doing here (Mór's ink only): the level stands in for the age.
	if (A && Frame.Sheet != EDragonChartSheet::Charcoal)
	{
		const Atlas::HeatGrid& Heat = A->GetData().Heat;
		const int32 Level = Atlas::HeatGrid::LevelOf(Heat.At(PosM.X, PosM.Y));
		if (Level >= 1)
		{
			static const TCHAR* When[3] = { TEXT("ui.chart.when.0"), TEXT("ui.chart.when.1"), TEXT("ui.chart.when.2") };
			FFormatNamedArguments Args;
			Args.Add(TEXT("when"), FDragonStrings::Get(When[FMath::Clamp(3 - Level, 0, 2)]));
			Hover.Line3 = FDragonStrings::Format(TEXT("ui.chart.heat_seen"), Args).ToString();
		}
	}
}

void SDragonChart::UpdateReadout()
{
	UWorld* World = ChartWorld();
	FVector2D PosM;
	float Yaw = 0.f, AltM = 0.f;
	if (!DragonPose(World, PosM, Yaw, &AltM))
	{
		if (ReadoutKey != 0) { ReadoutKey = 0; ReadoutStr.Reset(); }
		return;
	}
	double DistCm = 0.0;
	const FName Isle = FDragonIds::IslandAt(World, FVector(PosM.X * 100.0, PosM.Y * 100.0, 0.0), &DistCm);
	const bool bOver = !Isle.IsNone() && DistCm < 0.0 && FDragonIds::IsKnown(Isle);
	const int32 Heading = (FMath::RoundToInt(FMath::RadiansToDegrees(Yaw) + 90.f) % 360 + 360) % 360;
	const int32 AltKey = FMath::RoundToInt(AltM / 10.f);

	// The distance to the tracked waypoint, else the story's objective (not in charcoal: Mór has not marked it).
	float ObjM = -1.f;
	if (const UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(World))
	{
		const Atlas::Track& T = A->GetTrack();
		if (T.Kind != Atlas::TrackKind::None && (Frame.Sheet != EDragonChartSheet::Charcoal || T.Kind == Atlas::TrackKind::Pin))
			ObjM = (float)FVector2D::Distance(PosM, FVector2D(T.X, T.Y));
	}
	if (ObjM < 0.f && Frame.Sheet != EDragonChartSheet::Charcoal)
	{
		if (const UDragonMarkerSubsystem* MS = UDragonMarkerSubsystem::Get(World))
		{
			for (const FDragonMarker& M : MS->GetAll())
			{
				if (M.Kind != EDragonMarkerKind::Story || !M.bVisible) continue;
				ObjM = (float)FVector2D::Distance(PosM, FVector2D(M.PosM.X, M.PosM.Y));
				break;
			}
		}
	}
	// (round 1) under -UiFake the faked objective is the one the HUD shows, so the readout agrees with it
	if (ObjM >= 0.f && FDragonUIFake::IsOn()) ObjM = FDragonUIFake::ObjectiveDistanceM;
	const int32 ObjKey = ObjM < 0.f ? -1 : FMath::RoundToInt(ObjM / 100.f);
	uint32 Key = HashCombine(GetTypeHash(bOver ? Isle : NAME_None), GetTypeHash(Heading));
	Key = HashCombine(Key, GetTypeHash(AltKey));
	Key = HashCombine(Key, GetTypeHash(ObjKey));
	if (Key == 0) Key = 1;
	if (Key == ReadoutKey) return;
	ReadoutKey = Key;

	FFormatNamedArguments Args;
	Args.Add(TEXT("place"), bOver ? FDragonIds::Display(Isle) : FDragonStrings::Get(TEXT("ui.chart.open_sea")));
	Args.Add(TEXT("hdg"), FText::FromString(FString::Printf(TEXT("%03d"), Heading)));
	Args.Add(TEXT("alt"), FDragonUIFormat::Altitude(AltM));
	if (ObjM >= 0.f)
	{
		Args.Add(TEXT("km"), FDragonUIFormat::Distance(ObjM));
		ReadoutStr = FDragonStrings::Format(TEXT("ui.chart.readout"), Args).ToString();
	}
	else
	{
		ReadoutStr = FDragonStrings::Format(TEXT("ui.chart.readout_noobj"), Args).ToString();
	}
}

// --- actions ------------------------------------------------------------------------------------------

bool SDragonChart::HandleAction(EDragonAction Action)
{
	if (!bAllowInput) return false;

	// Any key skips the ink reveal.
	if (Frame.InkReveal01 >= 0.f)
	{
		RevealStartedAt = -1.0;
		Frame.InkReveal01 = -1.f;
		return Action != EDragonAction::MenuBack;   // Back still closes what it would have closed
	}

	if (Picker.bOpen)
	{
		const int32 Slots = Picker.Stage == 0 ? 8 : Picker.Stage == 1 ? 4 : 8;
		int32& Sel = Picker.Stage == 0 ? Picker.Shape : Picker.Stage == 1 ? Picker.Ink : Picker.Preset;
		auto Step = [&](int32 D)
		{
			if (Picker.Stage == 2 && Picker.Preset < 0) return;   // typing: the arrows are not presets
			Sel = ((Sel + D) % Slots + Slots) % Slots;
			DragonWidgets::Sound(EUiSfx::Focus);
		};
		switch (Action)
		{
		case EDragonAction::MenuBack:
			// One stage back; from the shapes, the pin is not placed.
			if (Picker.Stage == 0) Picker.bOpen = false;
			else --Picker.Stage;
			DragonWidgets::Sound(EUiSfx::Back);
			return true;
		case EDragonAction::MenuAccept:
		case EDragonAction::MenuSecondary:
			if (Picker.Stage < 2)
			{
				++Picker.Stage;
				if (Picker.Stage == 2)
				{
					// Keyboard and mouse type a label; a pad picks one of the eight presets (no virtual keyboard in v1).
					Picker.Preset = IsPadDevice() ? 0 : -1;
					Picker.Label.Reset();
				}
				DragonWidgets::Sound(EUiSfx::Accept);
			}
			else
			{
				CommitPicker();
			}
			return true;
		case EDragonAction::MenuLeft:
		case EDragonAction::MenuUp:
		case EDragonAction::MenuSubPrev:
			Step(-1);
			return true;
		case EDragonAction::MenuRight:
		case EDragonAction::MenuDown:
		case EDragonAction::MenuSubNext:
			Step(1);
			return true;
		case EDragonAction::MenuTertiary:
			return true;
		default:
			// Anything else (a tab change) leaves the picker without a pin.
			Picker.bOpen = false;
			return false;
		}
	}

	if (bLegendFocus)
	{
		switch (Action)
		{
		case EDragonAction::MenuBack:
			bLegendFocus = false;
			DragonWidgets::Sound(EUiSfx::Back);
			return true;
		case EDragonAction::MenuUp:
		case EDragonAction::MenuDown:
		{
			const int32 Next = FMath::Clamp(LegendRow + (Action == EDragonAction::MenuUp ? -1 : 1), 0, GLegendRows - 1);
			if (Next != LegendRow) DragonWidgets::Sound(EUiSfx::Focus);
			LegendRow = Next;
			if (bPadCursor) Cursor = RectCentre(LegendRowRect(CachedSize, LegendRow));
			return true;
		}
		case EDragonAction::MenuAccept:
			ToggleLegendRow(LegendRow);
			return true;
		default:
			break;
		}
	}

	switch (Action)
	{
	case EDragonAction::MenuSecondary:
		PlaceOrRemovePin();
		return true;
	case EDragonAction::MenuTertiary:
		TrackHovered();
		return true;
	case EDragonAction::MenuAccept:
		if (Hover.Kind == FHover::EKind::None) return false;
		// Inspect: bring it to the middle of the sheet, close enough to read its neighbours.
		Centre = Hover.UV;
		ZoomAnchor = FVector2D(-1.0, -1.0);
		ZoomTarget = FMath::Clamp(FMath::Max(ZoomTarget, 3.f), GZoomMin, GZoomMax);
		ClampView();
		if (bPadCursor) Cursor = ViewFor(CachedSize).UVToLocal(Hover.UV);
		DragonWidgets::Sound(EUiSfx::Accept);
		return true;
	default:
		return false;
	}
}

void SDragonChart::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	if (!bAllowInput) return;
	if (Picker.bOpen)
	{
		Out.Add(BarItem(EDragonAction::MenuAccept, Picker.Stage < 2 ? Str.Choose : Str.SetPin));
		Out.Add(BarItem(EDragonAction::MenuBack, Str.Cancel));
		return;
	}
	if (bLegendFocus)
	{
		Out.Add(BarItem(EDragonAction::MenuAccept, Str.Toggle));
		Out.Add(BarItem(EDragonAction::MenuBack, Str.Cancel));
		return;
	}
	const UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(ChartWorld());
	const Atlas::Track* T = A ? &A->GetTrack() : nullptr;
	const bool bCharcoal = Frame.Sheet == EDragonChartSheet::Charcoal;
	auto IsTracked = [&]() -> bool
	{
		if (!T) return false;
		switch (Hover.Kind)
		{
		case FHover::EKind::Pin: return T->Kind == Atlas::TrackKind::Pin && T->Id == std::to_string(Hover.PinId);
		case FHover::EKind::Place:
		case FHover::EKind::Island: return T->Kind == Atlas::TrackKind::Place && T->Id == DragonBridge::ToStd(Hover.Id);
		case FHover::EKind::Marker: return T->Kind == Atlas::TrackKind::Story && T->Id == DragonBridge::ToStd(Hover.Id);
		default: return false;
		}
	};
	if (Hover.Kind == FHover::EKind::Pin)
	{
		Out.Add(BarItem(EDragonAction::MenuSecondary, Str.Unpin, true));
	}
	else
	{
		const bool bRoom = !A || (int32)A->GetData().Pins.All().size() < Atlas::MaxPins;
		Out.Add(BarItem(EDragonAction::MenuSecondary, Str.Pin, false, bRoom));
	}
	const bool bTrackable = Hover.Kind == FHover::EKind::Pin || (!bCharcoal && Hover.Kind != FHover::EKind::None);
	if (bTrackable) Out.Add(BarItem(EDragonAction::MenuTertiary, IsTracked() ? Str.Untrack : Str.Track));
	if (Hover.Kind != FHover::EKind::None) Out.Add(BarItem(EDragonAction::MenuAccept, Str.Inspect));
}

void SDragonChart::PlaceOrRemovePin()
{
	if (Hover.Kind == FHover::EKind::Pin && Hover.PinId != 0)
	{
		// Removing is a 0.4 s hold (Tick finishes it; letting go or moving off cancels). A hold
		// already running on this pin keeps its start.
		if (HoldPinId != Hover.PinId || HoldStartedAt < 0.0)
		{
			HoldPinId = Hover.PinId;
			HoldStartedAt = DragonUINow();
		}
		return;
	}
	UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(ChartWorld());
	if (!A || (int32)A->GetData().Pins.All().size() >= Atlas::MaxPins)
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	const FDragonChartPainter::FView V = ViewFor(CachedSize);
	const bool bAtCursor = (bPadCursor || bMouseInside) && InRect(V.SheetLocal, Cursor);
	Picker.bOpen = true;
	Picker.AtUV = bAtCursor ? V.LocalToUV(Cursor) : Centre;
	Picker.AtUV.X = FMath::Clamp(Picker.AtUV.X, 0.0, 1.0);
	Picker.AtUV.Y = FMath::Clamp(Picker.AtUV.Y, 0.0, 1.0);
	Picker.Stage = 0;
	Picker.Label.Reset();
	Picker.Preset = 0;
	// Shape and ink stay as last chosen: a run of the same pins is quick.
	bLegendFocus = false;
	DragonWidgets::Sound(EUiSfx::Accept);
}

void SDragonChart::CommitPicker()
{
	UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(ChartWorld());
	Picker.bOpen = false;
	if (!A)
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	const FString Label = Picker.Preset >= 0 ? Str.Presets[FMath::Clamp(Picker.Preset, 0, 7)] : Picker.Label.TrimStartAndEnd();
	const FVector2D PosM = FDragonChartPainter::UVToM(Picker.AtUV, Frame.TerrainSizeM);
	const int32 Id = A->AddPin(PosM, (Atlas::PinShape)FMath::Clamp(Picker.Shape, 0, 7), (Atlas::PinInk)FMath::Clamp(Picker.Ink, 0, 3), Label);
	DragonWidgets::Sound(Id > 0 ? EUiSfx::Accept : EUiSfx::Deny);
	FrameSerial = MAX_uint32;
}

void SDragonChart::TrackHovered()
{
	UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(ChartWorld());
	const bool bCharcoal = Frame.Sheet == EDragonChartSheet::Charcoal;
	if (!A || Hover.Kind == FHover::EKind::None || (bCharcoal && Hover.Kind != FHover::EKind::Pin))
	{
		// Nothing here to track (in charcoal only his own pins can be).
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	const Atlas::Track& T = A->GetTrack();
	switch (Hover.Kind)
	{
	case FHover::EKind::Pin:
		if (T.Kind == Atlas::TrackKind::Pin && T.Id == std::to_string(Hover.PinId)) A->ClearTrack();
		else A->TrackPin(Hover.PinId);
		break;
	case FHover::EKind::Place:
	case FHover::EKind::Island:
		if (T.Kind == Atlas::TrackKind::Place && T.Id == DragonBridge::ToStd(Hover.Id)) A->ClearTrack();
		else A->TrackPlace(Hover.Id);
		break;
	case FHover::EKind::Marker:
		if (T.Kind == Atlas::TrackKind::Story && T.Id == DragonBridge::ToStd(Hover.Id)) A->ClearTrack();
		else A->TrackStoryMarker(Hover.Id);
		break;
	default:
		break;
	}
	DragonWidgets::Sound(EUiSfx::Accept);
	FrameSerial = MAX_uint32;
	CardKey = 0;
}

// --- input -----------------------------------------------------------------------------------------

FReply SDragonChart::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (!bAllowInput) return FReply::Unhandled();
	const FKey Key = InKeyEvent.GetKey();

	// Any key skips the ink reveal.
	if (Frame.InkReveal01 >= 0.f && !InKeyEvent.IsRepeat())
	{
		RevealStartedAt = -1.0;
		Frame.InkReveal01 = -1.f;
		return FReply::Handled();
	}

	// Typing a pin's label: every key belongs to the field (the letters arrive in OnKeyChar).
	if (IsTypingLabel())
	{
		if (Key == EKeys::Enter && !InKeyEvent.IsRepeat()) CommitPicker();
		else if (Key == EKeys::BackSpace && Picker.Label.Len() > 0)
		{
			Picker.Label.LeftChopInline(1);
			// A surrogate pair goes as one character.
			if (Picker.Label.Len() > 0 && sizeof(TCHAR) == 2 && (uint32)Picker.Label[Picker.Label.Len() - 1] >= 0xD800 && (uint32)Picker.Label[Picker.Label.Len() - 1] <= 0xDBFF)
				Picker.Label.LeftChopInline(1);
		}
		else if (Key == EKeys::Escape) HandleAction(EDragonAction::MenuBack);
		return FReply::Handled();
	}

	// [X] and [Y] act once per press: a held button's repeats (the pad's start after 0.2 s) would run
	// through the picker's steps, or restart the pin's removal hold.
	if (InKeyEvent.IsRepeat() && (FDragonActions::Get().Matches(Key, EDragonAction::MenuSecondary) || FDragonActions::Get().Matches(Key, EDragonAction::MenuTertiary)))
		return FReply::Handled();

	// Raw keys (SYS_UI §8.5): L3/G Ink or Eagle, R3/H find him, L the legend.
	if (!InKeyEvent.IsRepeat())
	{
		if (Key == EKeys::G || Key == EKeys::Gamepad_LeftThumbstick)
		{
			if (Picker.bOpen) Picker.bOpen = false;
			ToggleStyle();
			return FReply::Handled();
		}
		if (Key == EKeys::H || Key == EKeys::Gamepad_RightThumbstick)
		{
			Picker.bOpen = false;
			CentreOnDragon(2.f);
			return FReply::Handled();
		}
		if (Key == EKeys::L && !Picker.bOpen)
		{
			bLegendFocus = !bLegendFocus;
			if (bLegendFocus) LegendRow = FMath::Clamp(LegendRow, 0, GLegendRows - 1);
			DragonWidgets::Sound(bLegendFocus ? EUiSfx::Focus : EUiSfx::Back);
			return FReply::Handled();
		}
	}

	// Accept belongs to the focused widget (SDragonScreen leaves it alone), so the chart takes it here.
	if (DragonWidgets::IsAccept(InKeyEvent))
	{
		if (!InKeyEvent.IsRepeat()) HandleAction(EDragonAction::MenuAccept);
		return FReply::Handled();
	}

	// The picker and the legend take the directions as choices, not pans.
	if (Picker.bOpen || bLegendFocus)
	{
		EDragonAction Act;
		if (FDragonActions::Get().FindAction(Key, DragonCore::Bindings::CtxMenu, Act))
		{
			const bool bDir = Act == EDragonAction::MenuUp || Act == EDragonAction::MenuDown || Act == EDragonAction::MenuLeft || Act == EDragonAction::MenuRight;
			if (bDir && HandleAction(Act)) return FReply::Handled();
		}
	}
	// Everything else bubbles to the screen (its menu actions reach HandleAction through the page).
	return FReply::Unhandled();
}

FReply SDragonChart::OnKeyUp(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (HoldPinId != 0 && FDragonActions::Get().Matches(InKeyEvent.GetKey(), EDragonAction::MenuSecondary))
	{
		// Let go before 0.4 s: the pin stays.
		HoldPinId = 0;
		HoldStartedAt = -1.0;
		return FReply::Handled();
	}
	return FReply::Unhandled();
}

FReply SDragonChart::OnKeyChar(const FGeometry& MyGeometry, const FCharacterEvent& InCharacterEvent)
{
	if (!bAllowInput || !IsTypingLabel()) return FReply::Unhandled();
	const TCHAR C = InCharacterEvent.GetCharacter();
	// Printable only (Enter, Tab, Backspace and Esc arrive here too on some platforms), 24 code points at most.
	if ((uint32)C < 32 || C == 127) return FReply::Handled();
	const bool bLowSurrogate = sizeof(TCHAR) == 2 && (uint32)C >= 0xDC00 && (uint32)C <= 0xDFFF;
	if (bLowSurrogate || CodePoints(Picker.Label) < Atlas::MaxPinLabelChars) Picker.Label.AppendChar(C);
	return FReply::Handled();
}

FReply SDragonChart::OnMouseWheel(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (!bAllowInput) return FReply::Unhandled();
	if (Picker.bOpen)
	{
		HandleAction(MouseEvent.GetWheelDelta() > 0.f ? EDragonAction::MenuLeft : EDragonAction::MenuRight);
		return FReply::Handled();
	}
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	if (!InRect(SheetRectFor(MyGeometry.GetLocalSize()), L)) return FReply::Unhandled();
	// x1.25 per notch about the cursor, 1x-8x.
	Zoom(MouseEvent.GetWheelDelta(), L);
	return FReply::Handled();
}

FReply SDragonChart::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (!bAllowInput) return FReply::Unhandled();
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();   // RMB stays Back
	// Local units from the geometry on both sides of every test: correct on Retina and at any DPI scale.
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	const FVector2D Size = MyGeometry.GetLocalSize();
	bPadCursor = false;
	Cursor = L;
	const FReply Focus = FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);

	if (Frame.InkReveal01 >= 0.f)
	{
		RevealStartedAt = -1.0;
		Frame.InkReveal01 = -1.f;
		return Focus;
	}
	if (Picker.bOpen)
	{
		const int32 Slot = PickerSlotAt(L);
		if (Slot >= 0 && Picker.Stage < 2)
		{
			(Picker.Stage == 0 ? Picker.Shape : Picker.Ink) = Slot;
			HandleAction(EDragonAction::MenuAccept);
		}
		else if (Slot == -2) HandleAction(EDragonAction::MenuAccept);
		else
		{
			// A click away from the picker puts it away; no pin.
			Picker.bOpen = false;
			DragonWidgets::Sound(EUiSfx::Back);
		}
		return Focus;
	}
	for (int32 Row = 0; Row < GLegendRows; ++Row)
	{
		if (InRect(LegendRowRect(Size, Row), L))
		{
			LegendRow = Row;
			ToggleLegendRow(Row);
			return Focus;
		}
	}
	if (!InRect(SheetRectFor(Size), L)) return Focus;
	bDragging = true;
	LastMouse = L;
	return FReply::Handled().CaptureMouse(SharedThis(this)).SetUserFocus(SharedThis(this), EFocusCause::Mouse);
}

FReply SDragonChart::OnMouseButtonUp(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	if (!bDragging) return HasMouseCapture() ? FReply::Handled().ReleaseMouseCapture() : FReply::Unhandled();
	bDragging = false;
	return FReply::Handled().ReleaseMouseCapture();
}

FReply SDragonChart::OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (!bAllowInput) return FReply::Unhandled();
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	bMouseInside = true;
	bPadCursor = false;
	Cursor = L;
	if (Picker.bOpen && Picker.Stage < 2)
	{
		// The slot under the pointer is the choice (a click takes it).
		const int32 Slot = PickerSlotAt(L);
		if (Slot >= 0)
		{
			int32& Sel = Picker.Stage == 0 ? Picker.Shape : Picker.Ink;
			if (Sel != Slot) { Sel = Slot; DragonWidgets::Sound(EUiSfx::Focus); }
		}
	}
	if (!bDragging) return FReply::Unhandled();
	// Drag: the sheet follows the hand.
	Pan(LastMouse - L);
	LastMouse = L;
	return FReply::Handled();
}

void SDragonChart::OnMouseLeave(const FPointerEvent& MouseEvent)
{
	SLeafWidget::OnMouseLeave(MouseEvent);
	bMouseInside = false;
}

FReply SDragonChart::OnAnalogValueChanged(const FGeometry& MyGeometry, const FAnalogInputEvent& InAnalogInputEvent)
{
	if (!bAllowInput) return FReply::Unhandled();
	// Sticks and triggers are the chart's own while it has focus (and so make no navigation events).
	const FKey Key = InAnalogInputEvent.GetKey();
	const float V = InAnalogInputEvent.GetAnalogValue();
	if (Key == EKeys::Gamepad_LeftX) StickCursor.X = V;
	else if (Key == EKeys::Gamepad_LeftY) StickCursor.Y = -V;      // stick up = screen up
	else if (Key == EKeys::Gamepad_RightX) StickPan.X = V;
	else if (Key == EKeys::Gamepad_RightY) StickPan.Y = -V;
	else if (Key == EKeys::Gamepad_LeftTriggerAxis) TriggerL = V;
	else if (Key == EKeys::Gamepad_RightTriggerAxis) TriggerR = V;
	else return FReply::Unhandled();
	return FReply::Handled();
}

FNavigationReply SDragonChart::OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent)
{
	if (!bAllowInput) return SLeafWidget::OnNavigation(MyGeometry, InNavigationEvent);
	// The left stick drives the soft cursor (or points into the picker); its navigation events must not also pan.
	if (InNavigationEvent.GetNavigationGenesis() == ENavigationGenesis::Controller && DeadZone(StickCursor).Size() > 0.2)
		return FNavigationReply::Stop();
	const EUINavigation Nav = InNavigationEvent.GetNavigationType();
	if (Picker.bOpen || bLegendFocus)
	{
		// Directions are choices there (their keys were taken in OnKeyDown; this is the rest).
		if (Nav == EUINavigation::Left) HandleAction(EDragonAction::MenuLeft);
		else if (Nav == EUINavigation::Right) HandleAction(EDragonAction::MenuRight);
		else if (Nav == EUINavigation::Up) HandleAction(EDragonAction::MenuUp);
		else if (Nav == EUINavigation::Down) HandleAction(EDragonAction::MenuDown);
		else return SLeafWidget::OnNavigation(MyGeometry, InNavigationEvent);
		return FNavigationReply::Stop();
	}
	switch (Nav)
	{
	case EUINavigation::Left: NavPan.X -= GNavPanStep; break;
	case EUINavigation::Right: NavPan.X += GNavPanStep; break;
	case EUINavigation::Up: NavPan.Y -= GNavPanStep; break;
	case EUINavigation::Down: NavPan.Y += GNavPanStep; break;
	default: return SLeafWidget::OnNavigation(MyGeometry, InNavigationEvent);
	}
	// Directions pan the sheet; focus stays on the chart (tabs and Back leave it).
	return FNavigationReply::Stop();
}
