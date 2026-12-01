#include "UI/Screens/SDragonScreen.h"
#include "DragonFlight.h"
#include "UI/Screens/SDragonBootScreen.h"
#include "UI/Screens/SDragonTitleScreen.h"
#include "UI/Screens/SDragonMainMenu.h"
#include "UI/Screens/SDragonNewSaga.h"
#include "UI/Screens/SDragonSlots.h"
#include "UI/Screens/SDragonChapters.h"
#include "UI/Screens/SDragonCredits.h"
#include "UI/Screens/SDragonSettingsPage.h"
#include "UI/Screens/SDragonHub.h"
#include "UI/Screens/SDragonTakenCard.h"
#include "UI/Screens/SDragonModal.h"
#include "UI/Screens/SDragonVeil.h"
#include "Widgets/DeclarativeSyntaxSupport.h"

// FDragonScreenFactory: the one place that knows every screen class (IMPL_M1C §1.2). Its own file so
// the subsystem compiles against SDragonScreen alone, and a new screen is one line here.

TSharedPtr<SDragonScreen> FDragonScreenFactory::Make(EDragonScreen Screen, const FDragonScreenArgs& Args)
{
	// Args reach the screen through OnActivated (the subsystem calls it right after), so every
	// screen is built the same way and re-activation with new args needs no rebuild.
	switch (Screen)
	{
	case EDragonScreen::Boot: return SNew(SDragonBootScreen);
	case EDragonScreen::Title: return SNew(SDragonTitleScreen);
	case EDragonScreen::MainMenu: return SNew(SDragonMainMenu);
	case EDragonScreen::NewSaga: return SNew(SDragonNewSaga);
	case EDragonScreen::Slots: return SNew(SDragonSlots);
	case EDragonScreen::Chapters: return SNew(SDragonChapters);
	case EDragonScreen::Credits: return SNew(SDragonCredits);
	case EDragonScreen::Settings: return SNew(SDragonSettingsScreen);
	case EDragonScreen::Hub: return SNew(SDragonHub);
	case EDragonScreen::Taken: return SNew(SDragonTakenCard);
	case EDragonScreen::None:
	case EDragonScreen::Photo:      // photo mode is a later milestone: no widget yet
	case EDragonScreen::Veil:       // its own layer: MakeVeil
	case EDragonScreen::Modal:      // its own layer: MakeModal
	default:
		break;
	}
	UE_LOG(LogDragon, Warning, TEXT("[UI] factory: no stack widget for screen %d"), (int32)Screen);
	return nullptr;
}

TSharedPtr<SWidget> FDragonScreenFactory::MakeModal(const FDragonModalSpec& Spec)
{
	return SNew(SDragonModal).Spec(Spec);
}

TSharedPtr<SWidget> FDragonScreenFactory::MakeVeil(const FDragonVeilJob& Job)
{
	return SNew(SDragonVeil).Job(Job);
}
