#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonInput.h"
#include "UI/DragonUIMotion.h"

/**
 * One row of the rebinding table (SYS_UI §12.2):
 *
 *   Knife edge left            [ Q ]      [ L ]      [ LB ]        also: —          ↺
 *
 * Label (Body, Mist; Frost when the row has focus), then the cells KBM 1, KBM 2 and Pad 1 (a third
 * keyboard key, when bindings.json gives one, is listed as "also: K" in Faint and editable from the
 * row's tertiary action). Each cell is focusable on its own (Left/Right moves between cells);
 * Accept on a cell calls OnCapture(Action, Slot) (the page starts FDragonActions::BeginCapture and
 * shows the "Press a key…" overlay); MenuSecondary clears the slot (refused with Deny on a protected
 * last key); a changed row shows a Reset chip (MenuTertiary resets the action). Non-rebindable rows
 * draw their keys Faint with a small lock.
 */
class DRAGONFLIGHT_API SDragonKeyBindRow : public SCompoundWidget
{
public:
	DECLARE_DELEGATE_TwoParams(FOnCapture, EDragonAction, EDragonBindSlot);
	DECLARE_DELEGATE_TwoParams(FOnClear, EDragonAction, EDragonBindSlot);
	DECLARE_DELEGATE_OneParam(FOnReset, EDragonAction);

	SLATE_BEGIN_ARGS(SDragonKeyBindRow) {}
		SLATE_ARGUMENT(EDragonAction, Action)
		SLATE_EVENT(FOnCapture, OnCapture)
		SLATE_EVENT(FOnClear, OnClear)
		SLATE_EVENT(FOnReset, OnReset)
		SLATE_EVENT(FSimpleDelegate, OnFocused)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	EDragonAction GetAction() const { return Action; }
	/** The cell that should take focus when the row is entered (the first). */
	TSharedPtr<SWidget> GetFirstCell() const;
	/** The row's focusable cells left to right (key, alternate, also, pad), for column-keeping navigation. */
	int32 NumCells() const { return Cells.Num(); }
	TSharedPtr<SWidget> GetCell(int32 Index) const { return Cells.IsValidIndex(Index) ? Cells[Index] : TSharedPtr<SWidget>(); }
	/** Highlights a slot as "capturing" (pulsing Ember frame). */
	void SetCapturing(EDragonBindSlot Slot, bool bOn);
	void Refresh();

private:
	EDragonAction Action;
	FOnCapture OnCapture;
	FOnClear OnClear;
	FOnReset OnReset;
	FSimpleDelegate OnFocused;
	TArray<TSharedPtr<SWidget>> Cells;
	int32 CapturingSlot = -1;
};
