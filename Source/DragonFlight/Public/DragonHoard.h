#pragma once

#include "CoreMinimal.h"

class UStaticMesh;
class UObject;

/**
 * The Hoard (STORY_BIBLE §3.6 item 4: "The Hoard is the journal. Each object, when inspected, plays a three-line
 * memory"; ROADMAP M4 "DragonHoard.* (shelf sockets and memory lines)", "the Hoard tab (a list plus memory lines)";
 * IMPL_M4 §11.2). The items are the World blob's Hoard set (story actions "hoard"); their order on the shelf, their
 * meshes and their strings come from DragonCore::Lair (Catalogue, ShelfLayout, ItemKey). ADragonLair puts them on its
 * shelf; the Hub's Hoard leaf (SDragonCodexPage) lists them with their memories.
 */
namespace DragonHoard
{
	struct FItem
	{
		FName Id;
		FText Name;
		FText Lines[3];
		int32 Socket = 0;       // 0..7 on the shelf, 8.. beside it
		FString Shape;          // the LairKit mesh ("lid", "cast"... ), "" for an item outside the catalogue
	};

	/** What he holds, in shelf order (Override, when not empty, stands in for the World state: the AutoShots). */
	DRAGONFLIGHT_API void GetHeld(const UObject* WorldContext, TArray<FItem>& Out, const TArray<FName>* Override = nullptr);
	/** /Game/World/Lair/hoard_<shape>/hoard_<shape>, nullptr when the kit is not imported. */
	DRAGONFLIGHT_API UStaticMesh* MeshFor(const FString& Shape);
	/**
	 * A kit mesh imported by the builder as Root/<n>: tries Root/<n>/<n>, then Interchange's nestings
	 * Root/<n>/StaticMeshes/<n> and Root/<n>/<n>/StaticMeshes/<n> (DragonPersonKits.cpp's rule). nullptr when missing.
	 */
	DRAGONFLIGHT_API UStaticMesh* LoadKitMesh(const FString& Root, const FString& Name);
}
