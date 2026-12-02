#include "UI/Screens/SDragonJourneyPage.h"
#include "UI/Widgets/SDragonChoice.h"
#include "UI/Widgets/SDragonSettingRow.h"
#include "UI/Widgets/SDragonText.h"
#include "UI/Widgets/SDragonPanel.h"
#include "UI/Widgets/SDragonRule.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"
#include "DragonPawn.h"
#include "DragonWebRigComponent.h"
#include "DragonIds.h"
#include "DragonFlight.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Rendering/DrawElements.h"
#include "GameFramework/PlayerController.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"

// SDragonDragonPage is declared in SDragonJourneyPage.h (a Journey sub-page).

namespace
{
	/** The model's seven fin designs and the bare frame, in UDragonWebRigComponent's style order. */
	const TCHAR* GFinKeys[] = {
		TEXT("ui.dragon.fin.black"), TEXT("ui.dragon.fin.red"), TEXT("ui.dragon.fin.brown"), TEXT("ui.dragon.fin.blue"),
		TEXT("ui.dragon.fin.purple"), TEXT("ui.dragon.fin.flames"), TEXT("ui.dragon.fin.strike"), TEXT("ui.dragon.fin.bare") };
	constexpr int32 GNumFins = (int32)UE_ARRAY_COUNT(GFinKeys);

	UWorld* DragonWorld()
	{
		return GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	/** The tail-fin rig, only when it is the Fulo model (the other rigs have no fin styles). */
	UDragonWebRigComponent* FinRig()
	{
		UWorld* World = DragonWorld();
		const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		const ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
		UDragonWebRigComponent* Rig = Pawn ? Pawn->WebRig.Get() : nullptr;
		return Rig && Rig->IsFulo() ? Rig : nullptr;
	}

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
	}

	/**
	 * A swatch of the chosen fin: the tail fin's two-lobed silhouette in the style's colours, its
	 * spars inked, the outline a bronze hairline. Bare frame shows only the spars and outline. It is
	 * a reading aid for the choice beside it (colour names alone say little), never the model itself.
	 */
	class SDragonFinSwatch : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonFinSwatch) : _Px(220.f) {}
			SLATE_ATTRIBUTE(int32, Style)
			SLATE_ARGUMENT(float, Px)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			Style = InArgs._Style;
			Px = InArgs._Px;
		}

		virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override { return FVector2D(Px * 1.5f, Px); }

		virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override
		{
			SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
			// The style is read through an attribute; repaint only when it actually changed.
			const int32 Now = Style.Get(0);
			if (Now != Shown)
			{
				Shown = Now;
				Invalidate(EInvalidateWidgetReason::Paint);
			}
		}

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const int32 S = FMath::Clamp(Style.Get(0), 0, GNumFins - 1);
			const float W = P.W(), H = P.H();
			auto At = [W, H](float U, float V) { return FVector2D(U * W, V * H); };

			// (Round 2, item 13) A real tail-fin silhouette seen from above, not a paper dart: the tail's
			// last stretch tapers in from the left, and a pair of membrane lobes spreads from it, each
			// with a curved leading edge, three spars fanning out to the trailing edge and the membrane
			// scalloped between them. Each lobe is star-shaped about its root, so it fills as one fan.
			const FVector2D Root = At(0.30f, 0.50f);
			auto Lobe = [&](float Sgn, TArray<FVector2D>& Out, TArray<FVector2D>& SparEnds)
			{
				Out.Reset();
				SparEnds.Reset();
				auto Pt = [&](float U, float V) { return At(U, 0.5f + Sgn * (V - 0.5f)); };
				// Leading edge: a quadratic arc from the root out to the tip, bowed forward.
				const FVector2D A = Pt(0.30f, 0.46f), C = Pt(0.40f, 0.02f), T = Pt(0.70f, 0.05f);
				for (int32 i = 0; i <= 10; ++i)
				{
					const float t = i / 10.f;
					Out.Add(A * (double)((1.f - t) * (1.f - t)) + C * (double)(2.f * t * (1.f - t)) + T * (double)(t * t));
				}
				// Trailing edge: spar ends with the membrane scalloped (pulled toward the root) between them.
				// The last spar ends well clear of the tail, so a notch opens between the two lobes and
				// they read as a pair, not one round fan.
				const FVector2D Ends[] = { T, Pt(0.88f, 0.15f), Pt(0.96f, 0.28f), Pt(0.86f, 0.40f) };
				for (int32 e = 0; e < 4; ++e)
				{
					SparEnds.Add(Ends[e]);
					if (e > 0) Out.Add(Ends[e]);
					if (e < 3)
					{
						const FVector2D Mid = (Ends[e] + Ends[e + 1]) * 0.5;
						Out.Add(FMath::Lerp(Mid, Root, 0.16));
					}
				}
				Out.Add(Pt(0.60f, 0.475f));
			};
			TArray<FVector2D> Upper, Lower, UpperSpars, LowerSpars;
			Lobe(-1.f, Upper, UpperSpars);
			Lobe(1.f, Lower, LowerSpars);
			auto Fan = [&](const TArray<FVector2D>& Outline, TArray<FVector2D>& Tri)
			{
				Tri.Reset();
				for (int32 i = 0; i + 1 < Outline.Num(); ++i) { Tri.Add(Root); Tri.Add(Outline[i]); Tri.Add(Outline[i + 1]); }
				Tri.Add(Root); Tri.Add(Outline.Last()); Tri.Add(Outline[0]);
			};
			// The tail's last stretch: a tapering band into the root, and its tip just past the fins.
			const FVector2D Shaft[] = { At(0.02f, 0.45f), At(0.30f, 0.475f), At(0.30f, 0.525f), At(0.02f, 0.45f), At(0.30f, 0.525f), At(0.02f, 0.55f),
				At(0.30f, 0.475f), At(0.90f, 0.493f), At(0.90f, 0.507f), At(0.30f, 0.475f), At(0.90f, 0.507f), At(0.30f, 0.525f) };

			// A soft glass well behind it, so dark fins read on the panel.
			P.SoftEllipse(W * 0.5f, H * 0.5f, W * 0.5f, H * 0.55f, FLinearColor(1.f, 1.f, 1.f, 0.05f));
			P.NextLayer();

			static const FLinearColor Fill[] = {
				FLinearColor(0.035f, 0.035f, 0.045f, 1.f),     // black
				FLinearColor(0.50f, 0.06f, 0.05f, 1.f),        // red
				FLinearColor(0.26f, 0.15f, 0.08f, 1.f),        // brown
				FLinearColor(0.07f, 0.17f, 0.42f, 1.f),        // blue
				FLinearColor(0.24f, 0.08f, 0.34f, 1.f),        // purple
				FLinearColor(0.55f, 0.08f, 0.03f, 1.f),        // flames (base)
				FLinearColor(0.06f, 0.10f, 0.22f, 1.f),        // strike (base)
				FLinearColor(0.f, 0.f, 0.f, 0.f) };            // bare frame
			const bool bBare = S == GNumFins - 1;
			P.Tris(MakeArrayView(Shaft), bBare ? FDragonUIStyle::Color(EDragonColor::Mist, 0.5f) : FLinearColor(0.03f, 0.03f, 0.04f, 1.f));
			if (!bBare)
			{
				TArray<FVector2D> Tri;
				Fan(Upper, Tri);
				P.Tris(MakeArrayView(Tri), Fill[S]);
				Fan(Lower, Tri);
				P.Tris(MakeArrayView(Tri), Fill[S]);
				P.NextLayer();
				if (S == 5)
				{
					// Flames: warm tongues licking out from the root along each lobe.
					const FLinearColor Flame(0.95f, 0.45f, 0.08f, 0.9f), Core(1.f, 0.78f, 0.30f, 0.85f);
					for (const float Sg : { -1.f, 1.f })
					{
						auto Pt = [&](float U, float V) { return At(U, 0.5f + Sg * (V - 0.5f)); };
						const FVector2D Tongues[] = { Root, Pt(0.64f, 0.12f), Pt(0.56f, 0.30f), Pt(0.42f, 0.45f), Pt(0.84f, 0.22f), Pt(0.68f, 0.38f) };
						P.Tris(MakeArrayView(Tongues), Flame);
						const FVector2D Inner[] = { Root, Pt(0.50f, 0.28f), Pt(0.48f, 0.42f) };
						P.Tris(MakeArrayView(Inner), Core);
					}
				}
				else if (S == 6)
				{
					// Strike: a pale bolt across each lobe.
					for (const float Sg : { -1.f, 1.f })
					{
						auto Pt = [&](float U, float V) { return At(U, 0.5f + Sg * (V - 0.5f)); };
						const FVector2D Bolt[] = { Pt(0.46f, 0.14f), Pt(0.60f, 0.30f), Pt(0.54f, 0.33f), Pt(0.74f, 0.44f) };
						P.Lines(MakeArrayView(Bolt), FLinearColor(0.85f, 0.92f, 1.f, 0.95f), 3.f);
					}
				}
				P.NextLayer();
			}

			// Spars and the outline: always drawn, so the bare frame still reads as a fin.
			const FLinearColor Spar = bBare ? FDragonUIStyle::Color(EDragonColor::Mist) : FLinearColor(0.f, 0.f, 0.f, 0.55f);
			for (const TArray<FVector2D>* Ends : { &UpperSpars, &LowerSpars })
				for (const FVector2D& E : *Ends) P.Line(Root.X, Root.Y, E.X, E.Y, Spar, 1.4f);
			const FLinearColor Edge = FDragonUIStyle::Color(EDragonColor::Bronze);
			TArray<FVector2D> Closed = Upper;
			Closed.Insert(Root, 0);
			P.Lines(MakeArrayView(Closed), Edge, 1.4f, true);
			Closed = Lower;
			Closed.Insert(Root, 0);
			P.Lines(MakeArrayView(Closed), Edge, 1.4f, true);
			P.Disc(Root.X, Root.Y, 3.5f, Edge, 12);
			return P.EndLayer();
		}

	private:
		TAttribute<int32> Style;
		float Px = 220.f;
		int32 Shown = -1;
	};

	/** A focusable holder: a page with nothing to change still needs somewhere for focus (and Back) to land. */
	class SDragonFocusHolder : public SCompoundWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonFocusHolder) {}
			SLATE_DEFAULT_SLOT(FArguments, Content)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			ChildSlot
			[
				InArgs._Content.Widget
			];
		}

		virtual bool SupportsKeyboardFocus() const override { return true; }
	};
}

void SDragonDragonPage::Construct(const FArguments& InArgs)
{
	const bool bFins = FinRig() != nullptr;
	TSharedPtr<SWidget> Body;

	if (bFins)
	{
		TArray<FText> Names;
		for (const TCHAR* Key : GFinKeys) Names.Add(Str(Key));
		auto Current = []() -> int32
		{
			const UDragonWebRigComponent* Rig = FinRig();
			return Rig ? FMath::Clamp(Rig->GetFinStyle(), 0, GNumFins - 1) : 0;
		};

		// (Round 2, item 13) The fin first, large and centred, then its row and the note: the 1000 px
		// panel with one row beside a small swatch read as a placeholder.
		Body = SNew(SVerticalBox)
			+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 0.f, 0.f, FDragonUIStyle::Space(EDragonSpace::L))
			[
				SNew(SDragonFinSwatch)
				.Style_Lambda(Current)
				.Px(200.f)
			]
			+ SVerticalBox::Slot().AutoHeight()
			[
				SNew(SDragonSettingRow)
				.Label(Str(TEXT("ui.dragon.fin")))
				.Description(Str(TEXT("ui.dragon.fin.desc")))
				.ValueColumn(0.45f)
				[
					SAssignNew(FinChoice, SDragonChoice)
					.Options(Names)
					.Width(300.f)
					.Selected_Lambda(Current)
					.OnChanged_Lambda([](int32 Index)
					{
						UDragonWebRigComponent* Rig = FinRig();
						if (!Rig || Index < 0 || Index >= GNumFins) return;
						// Applied live and remembered for the next start (the canvas rows did the same two calls).
						Rig->SetFinStyle(Index);
						UDragonWebRigComponent::SaveFinStyle(Index);
						UE_LOG(LogDragon, Log, TEXT("[UI] dragon: fin style %d"), Index);
					})
				]
			]
			+ SVerticalBox::Slot().AutoHeight().Padding(28.f, FDragonUIStyle::Space(EDragonSpace::M), 0.f, 0.f)
			[
				SNew(SDragonText)
				.Text(Str(TEXT("ui.dragon.fin.desc")))
				.Type(EDragonType::Small)
				.Color(EDragonColor::Faint)
				.AutoWrap(true)
			];
	}
	else
	{
		// No fin styles on this rig: one honest line, and the page stays reachable (Back works).
		Body = SNew(SBox)
			.Padding(FMargin(18.f, 8.f, 0.f, 8.f))
			[
				SAssignNew(FinChoice, SDragonFocusHolder)
				[
					SNew(SDragonText)
					.Text(Str(TEXT("ui.dragon.no_fin")))
					.Type(EDragonType::Body)
					.Color(EDragonColor::Mist)
					.AutoWrap(true)
				]
			];
	}

	ChildSlot
	[
		SNew(SBox)
		.WidthOverride(760.f)
		[
			SNew(SDragonPanel)
			.Title(Str(TEXT("ui.dragon.title")))
			.Padding(FMargin(44.f, 36.f))
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot().AutoHeight()
				[
					SNew(SDragonText)
					.Text(Str(TEXT("ui.dragon.eyebrow")))
					.Type(EDragonType::Eyebrow)
					.Color(EDragonColor::Bronze)
				]
				+ SVerticalBox::Slot().AutoHeight().Padding(0.f, FDragonUIStyle::Space(EDragonSpace::M), 0.f, 0.f)
				[
					Body.ToSharedRef()
				]
			]
		]
	];
}

TSharedPtr<SWidget> SDragonDragonPage::GetInitialFocus() const
{
	// The fin choice, or (no fin styles on this rig) the focusable note, so Back still has a target.
	return FinChoice;
}

void SDragonDragonPage::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	if (FinChoice.IsValid()) Out.Add(FinChoice.ToSharedRef());
}
