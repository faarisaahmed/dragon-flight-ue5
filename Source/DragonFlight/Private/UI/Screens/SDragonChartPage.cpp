#include "UI/Screens/SDragonChartPage.h"
#include "UI/Chart/SDragonChart.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonInput.h"
#include "DragonIds.h"
#include "DragonFlight.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"

namespace
{
	FDragonActionBarItem BarItem(EDragonAction Action, const FText& Label, bool bHold = false)
	{
		FDragonActionBarItem Item;
		Item.Action = (uint8)Action;
		Item.Label = Label;
		Item.bHold = bHold;
		return Item;
	}

	bool IsPadNow()
	{
		UWorld* World = GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
		const UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
		return UI && UI->GetDevice() == EUiInputDevice::Gamepad;
	}
}

void SDragonChartPage::Construct(const FArguments& InArgs)
{
	ChildSlot
	[
		SAssignNew(Chart, SDragonChart)
	];
}

void SDragonChartPage::OnShown(FName Page)
{
	// Every opening starts from the whole sheet, centred (the canvas chart's bMapWasOpen rule). The
	// hub plays MapOpen when it switches to this tab.
	if (Chart.IsValid()) Chart->ResetView();
}

TSharedPtr<SWidget> SDragonChartPage::GetInitialFocus() const
{
	// The chart takes focus so the sticks, triggers and keys drive it.
	return Chart;
}

bool SDragonChartPage::HandleMenuAction(EDragonAction Action)
{
	if (!Chart.IsValid()) return false;
	// M3: the chart handles its own actions first (Pin, Track, Style, Find him, the picker and legend).
	if (Chart->HandleAction(Action)) return true;
	switch (Action)
	{
	case EDragonAction::MenuSubPrev:
	case EDragonAction::MenuSubNext:
		// Z/C zoom a notch about the centre. On a pad the same buttons are the triggers, which the
		// chart already reads as a continuous zoom (OnAnalogValueChanged): don't zoom twice.
		if (!IsPadNow()) Chart->Zoom(Action == EDragonAction::MenuSubNext ? 1.f : -1.f, FVector2D(-1.0, -1.0));
		return true;
	default:
		return false;
	}
}

void SDragonChartPage::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	Out.Add(BarItem(EDragonAction::MenuSubNext, FDragonStrings::Get(TEXT("ui.chart.zoom"))));
	// M3: the chart adds Pin / Track / Style / Find him for what is under the cursor.
	if (Chart.IsValid()) Chart->GetActionBar(Out);
}

bool SDragonChartPage::HandleBack()
{
	// Esc / B steps the pin picker or the legend back before it closes the hub.
	return Chart.IsValid() && Chart->HandleAction(EDragonAction::MenuBack);
}

void SDragonChartPage::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	if (Chart.IsValid()) Out.Add(Chart.ToSharedRef());
}
