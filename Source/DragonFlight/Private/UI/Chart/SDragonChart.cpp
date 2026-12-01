#include "UI/Chart/SDragonChart.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIAssets.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"
#include "DragonWorldSubsystem.h"
#include "DragonMarkers.h"
#include "DragonIds.h"
#include "DragonFlight.h"
#include "Rendering/DrawElements.h"
#include "Input/Events.h"
#include "Input/NavigationReply.h"
#include "InputCoreTypes.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Pawn.h"
#include "Engine/GameInstance.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"

namespace
{
	// Parity numbers from ADragonHUD::DrawMap (in local 1080-reference units, so no "* U").
	constexpr float GSheetOfH = 0.84f;
	constexpr float GSheetOfW = 0.62f;
	constexpr float GSheetDropY = 12.f;
	constexpr float GTitleAbove = 66.f;
	constexpr float GZoomMin = 1.f;
	constexpr float GZoomMax = 8.f;
	constexpr float GZoomPerNotch = 1.25f;
	// Pad (SYS_UI §8.5): cursor 380·d² px/s, 1100 after a 0.6 s hold; right stick pans 900 px/s;
	// triggers zoom 1.8x per second; island magnetism within 26 px.
	constexpr float GStickDead = 0.18f;
	constexpr float GCursorSlow = 380.f;
	constexpr float GCursorFast = 1100.f;
	constexpr float GCursorRampAfter = 0.6f;
	constexpr float GPanSpeed = 900.f;
	constexpr float GTriggerZoomPerS = 1.8f;
	constexpr float GMagnetPx = 26.f;
	constexpr float GNavPanStep = 90.f;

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

	// FSlateRect's GetCenter/GetSize return the 5.x deprecation wrappers; plain doubles keep the maths unambiguous.
	FVector2D RectCentre(const FSlateRect& R) { return FVector2D((R.Left + R.Right) * 0.5, (R.Top + R.Bottom) * 0.5); }
	double RectSide(const FSlateRect& R) { return (double)R.Right - (double)R.Left; }

	FLinearColor Halo()
	{
		// The canvas chart's soft dark halo, so names read over land and sea alike.
		return FLinearColor(0.f, 0.02f, 0.04f, 0.55f);
	}
}

void SDragonChart::Construct(const FArguments& InArgs)
{
	TitleStr = FDragonStrings::Get(TEXT("ui.chart.title")).ToString();
	NorthStr = FDragonStrings::Get(TEXT("ui.chart.north")).ToString();
	HoverFmt = FDragonStrings::Get(TEXT("ui.chart.hover"));
	ScaleStr[0] = FDragonStrings::Get(TEXT("ui.chart.scale.half")).ToString();
	const float Kms[3] = { 1.f, 2.f, 5.f };
	for (int32 i = 0; i < 3; ++i)
	{
		FFormatNamedArguments Args;
		Args.Add(TEXT("n"), FText::AsNumber((int32)Kms[i]));
		ScaleStr[i + 1] = FDragonStrings::Format(TEXT("ui.chart.scale.km"), Args).ToString();
	}
	ResetView();
}

// --- view --------------------------------------------------------------------------------------

FSlateRect SDragonChart::SheetRectFor(const FVector2D& Size) const
{
	const float W = (float)Size.X, H = (float)Size.Y;
	const float Sz = FMath::Max(FMath::Min(H * GSheetOfH, W * GSheetOfW), 64.f);
	const float X = (W - Sz) * 0.5f;
	// Centred, dropped a touch (as today), but never so high the title above it is cut off.
	const float Y = FMath::Max((H - Sz) * 0.5f + GSheetDropY, FMath::Min(GTitleAbove, H - Sz));
	return FSlateRect(X, Y, X + Sz, Y + Sz);
}

FSlateRect SDragonChart::SheetRect(const FGeometry& G) const
{
	return SheetRectFor(G.GetLocalSize());
}

FVector2D SDragonChart::LocalToUVAt(const FSlateRect& Sheet, const FVector2D& Local) const
{
	const double Sz = FMath::Max(RectSide(Sheet), 1.0);
	return Centre + (Local - RectCentre(Sheet)) / Sz / ZoomLevel;
}

FVector2D SDragonChart::UVToLocalAt(const FSlateRect& Sheet, const FVector2D& UV) const
{
	return RectCentre(Sheet) + (UV - Centre) * ZoomLevel * RectSide(Sheet);
}

FVector2D SDragonChart::LocalToUV(const FGeometry& G, const FVector2D& Local) const
{
	return LocalToUVAt(SheetRect(G), Local);
}

FVector2D SDragonChart::UVToLocal(const FGeometry& G, const FVector2D& UV) const
{
	return UVToLocalAt(SheetRect(G), UV);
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
	// The canvas chart's rule: every opening shows the whole sheet, centred, at zoom 1.
	ZoomLevel = ZoomTarget = 1.f;
	Centre = FVector2D(0.5, 0.5);
	ZoomAnchor = FVector2D(-1.0, -1.0);
	NavPan = StickPan = StickCursor = FVector2D::ZeroVector;
	TriggerL = TriggerR = 0.f;
	StickHeldSince = -1.0;
	bDragging = false;
	// Reset mid-drag (MenuSecondary with the button held): the tabs and action bar need the mouse back.
	DragonWidgets::DropMouseCapture(*this);
	Hovered = -1;
	HoverName.Reset();
	HoverLine.Reset();
	OpenedAt = DragonUINow();

	// A pad user gets the soft cursor at once, in the middle of the sheet.
	const UDragonUISubsystem* UI = UDragonUISubsystem::Get(ChartWorld());
	bPadCursor = UI && UI->GetDevice() == EUiInputDevice::Gamepad;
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
		const FSlateRect Sheet = SheetRectFor(CachedSize);
		const FVector2D Anchor = (AboutLocal.X < 0.0 || AboutLocal.Y < 0.0) ? RectCentre(Sheet) : AboutLocal;
		const FVector2D At = LocalToUVAt(Sheet, Anchor);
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
	Centre = DragonUV;
	ClampView();
	if (bPadCursor) Cursor = UVToLocalAt(SheetRectFor(CachedSize), DragonUV);
	DragonWidgets::Sound(EUiSfx::Step);
}

// --- world copies (game thread, in Tick) -------------------------------------------------------

void SDragonChart::GatherWorld()
{
	UWorld* World = ChartWorld();
	if (!World) return;

	const UGameInstance* GI = World->GetGameInstance();
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	TerrainSizeCm = WS ? FMath::Max(WS->GetTerrainSize(), 1.0) : 4500000.0;
	const double S = TerrainSizeCm;
	auto ToUV = [S](const FVector& Cm) { return FVector2D((Cm.X + S * 0.5) / S, (Cm.Y + S * 0.5) / S); };

	const APlayerController* PC = World->GetFirstPlayerController();
	const APawn* Pawn = PC ? PC->GetPawn() : nullptr;
	bHaveDragon = Pawn != nullptr;
	const FVector Me = Pawn ? Pawn->GetActorLocation() : FVector::ZeroVector;
	if (Pawn)
	{
		DragonUV = ToUV(Me);
		DragonYawRad = FMath::DegreesToRadians((float)Pawn->GetActorRotation().Yaw);
	}

	if (WS)
	{
		const TArray<FDragonIsland>& Src = WS->GetIslands();
		if (Src.Num() != IslandSourceCount)
		{
			// Names and sizes are fixed for the session: build them once. Display names come from
			// FDragonIds (Places.csv), never World.json's bake names.
			IslandSourceCount = Src.Num();
			Islands.Reset(Src.Num());
			int32 Unmapped = 0;
			for (int32 i = 0; i < Src.Num(); ++i)
			{
				const FDragonIsland& I = Src[i];
				const FName Id = FDragonIds::FromWorldIsland(I.Name);
				if (Id.IsNone())
				{
					++Unmapped;
					continue;
				}
				FIslandLabel& L = Islands.AddDefaulted_GetRef();
				L.UV = ToUV(I.Centre);
				L.RadiusUV = (float)(I.Radius / S);
				L.Name = FDragonIds::Display(Id).ToString();
				L.Upper = PlaceUpper(L.Name);
				L.PeakM = (float)(I.Peak / 100.0);
				L.Source = i;
			}
			if (Unmapped > 0)
				UE_LOG(LogDragon, Warning, TEXT("[UI] chart: %d of %d islands have no id in WorldKeys.csv (left unlabelled)"), Unmapped, Src.Num());
		}
		for (FIslandLabel& L : Islands)
			if (Src.IsValidIndex(L.Source)) L.DistanceKm = (float)(FVector::Dist2D(Src[L.Source].Centre, Me) / 100000.0);

		HomeUV = ToUV(WS->GetHome());
		bHaveHome = true;
	}

	// Story markers: re-copied only when the marker set changes (its serial) or the world did.
	UDragonMarkerSubsystem* MS = UDragonMarkerSubsystem::Get(World);
	if (MS != MarkerSource.Get() || (MS && MS->GetSerial() != MarkerSerial))
	{
		MarkerSource = MS;
		MarkerSerial = MS ? MS->GetSerial() : MAX_uint32;
		Markers.Reset();
		if (MS)
		{
			for (const FDragonMarker& M : MS->GetAll())
			{
				// Hunt markers arrive with the hunters' chart layer (M2); the chart shows only what is known.
				if (!M.bVisible || M.Kind == EDragonMarkerKind::Hunt) continue;
				FMarkerDot& D = Markers.AddDefaulted_GetRef();
				D.UV = ToUV(M.PosM * 100.0);
				D.RadiusUV = (float)(M.RadiusM * 100.0 / S);
				D.bObjective = M.Kind == EDragonMarkerKind::Story;
				D.Kind = (uint8)M.Kind;
			}
		}
	}
}

void SDragonChart::UpdateHover(const FSlateRect& Sheet, double Now)
{
	const double Span = 1.0 / ZoomLevel;
	const float Sz = (float)RectSide(Sheet);

	// Every label's place and size this frame (painting then only draws).
	for (FIslandLabel& L : Islands)
	{
		L.Local = UVToLocalAt(Sheet, L.UV);
		const float Rpx = (float)(L.RadiusUV / Span * Sz);
		L.Px = FMath::Clamp(Rpx * 0.20f, 15.f, 30.f);
		L.bShown = L.Local.X > Sheet.Left + 30.f && L.Local.X < Sheet.Right - 30.f && L.Local.Y > Sheet.Top + 30.f && L.Local.Y < Sheet.Bottom - 30.f;
		const float Px = FMath::RoundToFloat(L.Px * 2.f) * 0.5f;
		if (Px != L.FontPx)
		{
			L.FontPx = Px;
			L.Font = FDragonUIStyle::FaceFont(EDragonFace::Marcellus, Px);
		}
	}

	// Hover: the mouse over the sheet, or the pad cursor (never while dragging).
	int32 Best = -1;
	const bool bPointer = (bMouseInside || bPadCursor) && !bDragging;
	const bool bInSheet = Cursor.X >= Sheet.Left && Cursor.X <= Sheet.Right && Cursor.Y >= Sheet.Top && Cursor.Y <= Sheet.Bottom;
	if (bPointer && bInSheet)
	{
		double BestD = TNumericLimits<double>::Max();
		for (int32 i = 0; i < Islands.Num(); ++i)
		{
			const FIslandLabel& L = Islands[i];
			if (!L.bShown) continue;
			const float Rpx = (float)(L.RadiusUV / Span * Sz);
			const double D = FVector2D::Distance(Cursor, L.Local);
			if (D < FMath::Max(Rpx * 0.7f, GMagnetPx) && D < BestD)
			{
				BestD = D;
				Best = i;
			}
		}
	}

	// The hover line only changes when the island or the tenth of a kilometre does.
	const int32 KmTenths = Best >= 0 ? FMath::RoundToInt(Islands[Best].DistanceKm * 10.f) : -1;
	if (Best != Hovered || KmTenths != HoverKmTenths)
	{
		if (Best >= 0 && Best != Hovered) DragonWidgets::Sound(EUiSfx::Focus);
		Hovered = Best;
		HoverKmTenths = KmTenths;
		if (Best >= 0)
		{
			const FIslandLabel& L = Islands[Best];
			FFormatNamedArguments Args;
			Args.Add(TEXT("peak"), FDragonUIFormat::Altitude(L.PeakM));
			Args.Add(TEXT("dist"), FDragonUIFormat::Distance(L.DistanceKm * 1000.f));
			HoverName = L.Name;
			HoverLine = FText::Format(HoverFmt, Args).ToString();
		}
		else
		{
			HoverName.Reset();
			HoverLine.Reset();
		}
	}
}

void SDragonChart::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	const double Now = DragonUINow();
	const float Dt = FMath::Clamp(InDeltaTime, 0.f, 0.1f);
	CachedSize = AllottedGeometry.GetLocalSize();
	const FSlateRect Sheet = SheetRectFor(CachedSize);
	const bool bReduced = FDragonUIStyle::IsReducedMotion();

	if (bCursorToCentre)
	{
		// The size is only known now (ResetView can run before the first layout).
		bCursorToCentre = false;
		Cursor = RectCentre(Sheet);
	}

	GatherWorld();

	// Eased zoom toward the target, keeping the anchor point still under the cursor.
	if (!FMath::IsNearlyEqual(ZoomLevel, ZoomTarget, 1e-4f))
	{
		const FVector2D Anchor = (ZoomAnchor.X < 0.0 || ZoomAnchor.Y < 0.0) ? RectCentre(Sheet) : ZoomAnchor;
		const FVector2D At = LocalToUVAt(Sheet, Anchor);
		float NewZoom = bReduced ? ZoomTarget : FMath::Lerp(ZoomLevel, ZoomTarget, 1.f - FMath::Exp(-16.f * Dt));
		if (FMath::Abs(NewZoom - ZoomTarget) < ZoomTarget * 0.002f) NewZoom = ZoomTarget;
		Centre = At + (Centre - At) * (ZoomLevel / NewZoom);
		ZoomLevel = NewZoom;
		ClampView();
	}

	// Pad: the triggers zoom continuously about the cursor (or the centre).
	const float Trig = TriggerR - TriggerL;
	if (FMath::Abs(Trig) > 0.08f)
	{
		const FVector2D Anchor = bPadCursor ? Cursor : RectCentre(Sheet);
		const FVector2D At = LocalToUVAt(Sheet, Anchor);
		const float NewZoom = FMath::Clamp(ZoomLevel * FMath::Pow(GTriggerZoomPerS, Trig * Dt), GZoomMin, GZoomMax);
		Centre = At + (Centre - At) * (ZoomLevel / NewZoom);
		ZoomLevel = ZoomTarget = NewZoom;
		ClampView();
	}

	// Pad: the right stick pans (constant on screen, so slower over the land the closer you are).
	const FVector2D PanStick = DeadZone(StickPan);
	if (!PanStick.IsNearlyZero()) Pan(PanStick * GPanSpeed * Dt);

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

	// Pad: the soft cursor on the left stick, slowed and then caught by islands near it.
	const FVector2D Move = DeadZone(StickCursor);
	int32 Near = -1;
	double NearD = GMagnetPx;
	for (int32 i = 0; i < Islands.Num(); ++i)
	{
		if (!Islands[i].bShown) continue;
		const double D = FVector2D::Distance(Cursor, Islands[i].Local);
		if (D < NearD) { NearD = D; Near = i; }
	}
	if (!Move.IsNearlyZero())
	{
		bPadCursor = true;
		if (StickHeldSince < 0.0) StickHeldSince = Now;
		const double M = Move.Size();
		const float Ramp = FMath::Clamp((float)((Now - StickHeldSince - GCursorRampAfter) / 0.5), 0.f, 1.f);
		float Speed = FMath::Lerp(GCursorSlow, GCursorFast, Ramp) * (float)(M * M);
		if (Near >= 0) Speed *= 0.5f;
		Cursor += Move / M * Speed * Dt;
		// Pushing against the sheet's edge pans instead: the cursor never has to leave to look further.
		FVector2D Push = FVector2D::ZeroVector;
		if (Cursor.X < Sheet.Left + 24.f && Move.X < 0.0) Push.X = Move.X;
		if (Cursor.X > Sheet.Right - 24.f && Move.X > 0.0) Push.X = Move.X;
		if (Cursor.Y < Sheet.Top + 24.f && Move.Y < 0.0) Push.Y = Move.Y;
		if (Cursor.Y > Sheet.Bottom - 24.f && Move.Y > 0.0) Push.Y = Move.Y;
		if (!Push.IsNearlyZero()) Pan(Push * GPanSpeed * 0.6f * Dt);
	}
	else
	{
		StickHeldSince = -1.0;
		if (bPadCursor && Near >= 0)
		{
			// Released near an island: settle onto it.
			const FVector2D Target = Islands[Near].Local;
			Cursor = bReduced ? Target : FMath::Lerp(Cursor, Target, 1.f - FMath::Exp(-14.f * Dt));
		}
	}
	if (bPadCursor)
	{
		Cursor.X = FMath::Clamp(Cursor.X, Sheet.Left + 6.0, Sheet.Right - 6.0);
		Cursor.Y = FMath::Clamp(Cursor.Y, Sheet.Top + 6.0, Sheet.Bottom - 6.0);
	}

	UpdateHover(Sheet, Now);
	// The pulse ring never rests, and everything above changed copies OnPaint reads: repaint (cheap,
	// and correct even if the viewport ever runs under global invalidation).
	Invalidate(EInvalidateWidgetReason::Paint);
}

// --- input -------------------------------------------------------------------------------------

FReply SDragonChart::OnMouseWheel(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	const FSlateRect Sheet = SheetRect(MyGeometry);
	if (L.X < Sheet.Left || L.X > Sheet.Right || L.Y < Sheet.Top || L.Y > Sheet.Bottom) return FReply::Unhandled();
	// The canvas chart's zoom: x1.25 per notch about the cursor, 1x-8x.
	Zoom(MouseEvent.GetWheelDelta(), L);
	return FReply::Handled();
}

FReply SDragonChart::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();   // RMB stays Back
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	const FSlateRect Sheet = SheetRect(MyGeometry);
	bPadCursor = false;
	Cursor = L;
	if (L.X < Sheet.Left || L.X > Sheet.Right || L.Y < Sheet.Top || L.Y > Sheet.Bottom)
		return FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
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
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	bMouseInside = true;
	bPadCursor = false;
	Cursor = L;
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
	// The left stick drives the soft cursor; a navigation event made from it must not also pan.
	if (InNavigationEvent.GetNavigationGenesis() == ENavigationGenesis::Controller && DeadZone(StickCursor).Size() > 0.2)
		return FNavigationReply::Stop();
	switch (InNavigationEvent.GetNavigationType())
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

// --- paint -------------------------------------------------------------------------------------

int32 SDragonChart::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);

	const FSlateRect Sheet = SheetRect(AllottedGeometry);
	const float MX = Sheet.Left, MY = Sheet.Top, Sz = (float)RectSide(Sheet);
	const double Span = 1.0 / ZoomLevel;
	const FVector2D UV0 = Centre - FVector2D(Span * 0.5), UV1 = Centre + FVector2D(Span * 0.5);
	const double Now = DragonUINow();
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
	const FLinearColor Night = FDragonUIStyle::Color(EDragonColor::Night);

	// A soft shadow so the sheet lies on the glass instead of floating on it.
	for (int32 k = 3; k >= 1; --k)
	{
		const float O = 6.f * k;
		P.Rect(MX - O * 0.5f, MY + O * 0.5f, Sz + O, Sz + O, FDragonPainter::WithA(Night, 0.16f));
	}
	P.NextLayer();

	// The sheet (the relief chart through the zoom window).
	P.Img(EDragonTex::Map, MX, MY, Sz, Sz, FLinearColor::White, UV0, UV1);
	P.NextLayer();

	P.PushClip(Sheet);
	{
		// Story markers: the objective as a breathing Ember ring (search areas as their circle).
		const float Breath = bReduced ? 1.f : DragonEase::Breathe(Now);
		const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
		for (const FMarkerDot& M : Markers)
		{
			const FVector2D Pt = UVToLocalAt(Sheet, M.UV);
			const float Rpx = (float)(M.RadiusUV / Span * Sz);
			if (M.bObjective)
			{
				const float R = FMath::Max(Rpx, 12.f) * FMath::Lerp(0.92f, 1.f, Breath);
				P.Ring((float)Pt.X, (float)Pt.Y, R + 1.5f, FDragonPainter::WithA(Night, 0.45f), 3.f);
				P.Ring((float)Pt.X, (float)Pt.Y, R, FDragonPainter::WithA(Ember, FMath::Lerp(0.7f, 1.f, Breath)), 2.f);
				if (Rpx < 12.f) P.Diamond((float)Pt.X, (float)Pt.Y, 4.f, Ember, true);
			}
			else
			{
				const FLinearColor C = M.Kind == (uint8)EDragonMarkerKind::Pin ? FDragonUIStyle::Color(EDragonColor::Woad) : Frost;
				P.Diamond((float)Pt.X, (float)Pt.Y, 6.5f, FDragonPainter::WithA(Night, 0.6f), true);
				P.Diamond((float)Pt.X, (float)Pt.Y, 5.f, C, true);
			}
		}

		// Home: the knot at the village.
		if (bHaveHome)
		{
			const FVector2D HP = UVToLocalAt(Sheet, HomeUV);
			if (HP.X > MX + 10.f && HP.X < MX + Sz - 10.f && HP.Y > MY + 10.f && HP.Y < MY + Sz - 10.f)
				P.Knot((float)HP.X, (float)HP.Y, 22.f, Bronze);
		}
		P.NextLayer();

		// Island names, sized by the island, haloed, Bronze when hovered.
		for (int32 i = 0; i < Islands.Num(); ++i)
		{
			const FIslandLabel& L = Islands[i];
			if (!L.bShown || L.FontPx <= 0.f) continue;
			const FString& Name = L.FontPx > 17.f ? L.Upper : L.Name;
			const float X = (float)L.Local.X, Y = (float)L.Local.Y - L.FontPx * 0.6f;
			for (int32 o = 0; o < 8; ++o)
			{
				const float A = o * UE_PI / 4.f;
				P.TxtFont(Name, X + FMath::Cos(A) * 1.6f, Y + FMath::Sin(A) * 1.6f, L.Font, Halo(), 0.5f, EDragonTextFx::None);
			}
			P.TxtFont(Name, X, Y, L.Font, i == Hovered ? Bronze : Frost, 0.5f, EDragonTextFx::None);
		}
		P.NextLayer();

		// The dragon: a bronze-edged arrowhead pointing his way, with a slow pulse ring (2 s).
		if (bHaveDragon)
		{
			FVector2D Pt = UVToLocalAt(Sheet, DragonUV);
			Pt.X = FMath::Clamp(Pt.X, (double)MX + 8.0, (double)(MX + Sz) - 8.0);
			Pt.Y = FMath::Clamp(Pt.Y, (double)MY + 8.0, (double)(MY + Sz) - 8.0);
			const FVector2D F(FMath::Cos(DragonYawRad), FMath::Sin(DragonYawRad)), Rt(-F.Y, F.X);
			const float Len = 15.f;
			if (bReduced)
			{
				P.Ring((float)Pt.X, (float)Pt.Y, 20.f, FDragonPainter::WithA(Frost, 0.3f), 1.2f);
			}
			else
			{
				const float Pulse = (float)FMath::Fmod(Now - OpenedAt, 2.0) / 2.f;
				P.Ring((float)Pt.X, (float)Pt.Y, 10.f + 26.f * Pulse, FDragonPainter::WithA(Frost, 0.5f * (1.f - Pulse)), 1.2f);
			}
			const FVector2D Tip = Pt + F * Len, BL = Pt - F * Len * 0.6 + Rt * Len * 0.6, BR = Pt - F * Len * 0.6 - Rt * Len * 0.6, Notch = Pt - F * Len * 0.25;
			const FVector2D Left[] = { Tip, BL, Notch };
			const FVector2D Right[] = { Tip, Notch, BR };
			P.Tris(MakeArrayView(Left), Frost);
			P.Tris(MakeArrayView(Right), FLinearColor(0.78f, 0.82f, 0.86f, 0.96f));
			const FVector2D Edge[] = { Tip, BL, Notch, BR };
			P.Lines(MakeArrayView(Edge), Bronze, 1.5f, true);
		}

		// The pad's soft cursor: a small ring with four ticks, Bronze when it has caught an island.
		if (bPadCursor)
		{
			const FLinearColor C = Hovered >= 0 ? Bronze : Frost;
			const float CX = (float)Cursor.X, CY = (float)Cursor.Y;
			P.Ring(CX, CY, 10.f, FDragonPainter::WithA(Night, 0.5f), 3.f);
			P.Ring(CX, CY, 9.f, C, 1.5f);
			P.Line(CX - 16.f, CY, CX - 12.f, CY, C, 1.5f);
			P.Line(CX + 12.f, CY, CX + 16.f, CY, C, 1.5f);
			P.Line(CX, CY - 16.f, CX, CY - 12.f, C, 1.5f);
			P.Line(CX, CY + 12.f, CX, CY + 16.f, C, 1.5f);
		}
	}
	P.PopClip();
	P.NextLayer();

	// The frame: a hairline on the edge and ring-chain corners, one ornament per edge (the extra
	// BronzeDim line 8 px out made a double frame: round 1, item 4).
	const FLinearColor Hair = FDragonUIStyle::Color(EDragonColor::Hairline);
	P.Line(MX, MY, MX + Sz, MY, Hair);
	P.Line(MX, MY + Sz, MX + Sz, MY + Sz, Hair);
	P.Line(MX, MY, MX, MY + Sz, Hair);
	P.Line(MX + Sz, MY, MX + Sz, MY + Sz, Hair);
	P.Corners(MX - 8.f, MY - 8.f, Sz + 16.f, Sz + 16.f, 40.f, FDragonPainter::WithA(Bronze, 0.85f));
	P.NextLayer();

	// The rose, in the sheet's right margin, level with its top: the interlace ring, the knot, and
	// north. Inside the sheet it sat on Kópey, and the scale bar on Eilean nan Eas (round 1, item 20):
	// a chart keeps its furniture in the margins.
	{
		const float R = 62.f, RX = MX + Sz + 34.f + R, RY = MY + R + 30.f;
		P.Img(EDragonTex::Ring, RX - R, RY - R, 2.f * R, 2.f * R, FDragonPainter::WithA(Bronze, 0.9f));
		P.Knot(RX, RY, 40.f, FDragonPainter::WithA(Bronze, 0.95f));
		P.Line(RX, RY - R + 4.f, RX, RY - R - 4.f, Frost, 1.5f);
		P.Txt(NorthStr, RX, RY - R - 28.f, EDragonType::H3, Frost, 0.5f, EDragonTextFx::Outline, 20.f);
	}

	// The scale bar, bottom left: 0.5 / 1 / 2 / 5 km, whichever is nearest 120 px.
	{
		const double KmPerPx = TerrainSizeCm / 100000.0 * Span / Sz;
		const double Probe = KmPerPx * 120.0;
		const int32 Pick = Probe > 4.0 ? 3 : Probe > 1.6 ? 2 : Probe > 0.8 ? 1 : 0;
		const float Km = Pick == 3 ? 5.f : Pick == 2 ? 2.f : Pick == 1 ? 1.f : 0.5f;
		const float Len = (float)(Km / KmPerPx);
		const float BX = MX + Sz + 34.f, BY = MY + Sz - 4.f;   // the right margin, level with the sheet's foot
		P.Line(BX, BY, BX + Len, BY, Frost, 1.5f);
		P.Line(BX, BY - 6.f, BX, BY + 2.f, Frost, 1.5f);
		P.Line(BX + Len, BY - 6.f, BX + Len, BY + 2.f, Frost, 1.5f);
		P.Txt(ScaleStr[Pick], BX + Len * 0.5f, BY - 28.f, EDragonType::Small, Frost, 0.5f, EDragonTextFx::Outline);
	}

	// The title above the sheet, and the hovered island's line opposite it.
	P.Txt(TitleStr, MX, MY - GTitleAbove, EDragonType::H2, Frost, 0.f, EDragonTextFx::Shadow, 30.f);
	if (!HoverName.IsEmpty())
	{
		P.Txt(HoverName, MX + Sz, MY - GTitleAbove, EDragonType::H2, Bronze, 1.f, EDragonTextFx::Shadow, 22.f);
		P.Txt(HoverLine, MX + Sz, MY - 36.f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist), 1.f, EDragonTextFx::Shadow);
	}

	return P.EndLayer();
}
