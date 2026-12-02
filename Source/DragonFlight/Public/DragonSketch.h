#pragma once

#include "CoreMinimal.h"

class UObject;
class UTexture2D;

/**
 * Ink sketches for the Saga page (ROADMAP M5 "DragonSketch.* (ink-filtered captures)"; IMPL_M5 §5.5). A story
 * "sketch" action grabs the game view (FScreenshotRequest, no HUD) to Saved/Sketches/saga<N>/<id>.png; the Saga leaf
 * shows each as an ink drawing on the page: the frame turned to luminance, its edges drawn in iron-gall ink
 * (a Sobel magnitude, thresholded softly), the shadows hatched in a light wash, on the page's vellum, in a
 * 480 x 270 texture made once per sketch (UTexture2D::CreateTransient, kept rooted in a small cache).
 * Skipped in unattended runs (-AutoShot/-Bench: the shots' own frames) and when the saga has no slot.
 */
namespace DragonSketch
{
	DRAGONFLIGHT_API void Capture(const UObject* WorldContext, FName Id);
	/** The ink texture for a captured sketch (nullptr when there is none yet). Game thread. */
	DRAGONFLIGHT_API UTexture2D* InkTexture(const UObject* WorldContext, FName Id);
	/** Where a sketch's raw capture lives. */
	DRAGONFLIGHT_API FString PathFor(const UObject* WorldContext, FName Id);
	/** The filter itself (BGRA8 in, BGRA8 out, same size), for tests. */
	DRAGONFLIGHT_API void InkFilter(const TArray64<uint8>& InBGRA, int32 W, int32 H, TArray64<uint8>& OutBGRA, int32 OutW, int32 OutH);
}
