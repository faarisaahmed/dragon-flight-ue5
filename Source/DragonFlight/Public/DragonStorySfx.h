#pragma once

#include "CoreMinimal.h"

class UObject;

/**
 * M5's story and village sounds (IMPL_M5 §5.4), synthesised like every sound in the game (DragonSfx's pipeline:
 * 48 kHz mono PCM rendered once, played through DragonSfx::PlayPcm). Positions in CENTIMETRES.
 *
 *   HerdHorn   an islander's shieling herd-horn (MUSIC.md §5.4b: islanders' horns sound on D4 and A4, never the
 *              Tíund's C-E♭-F-G): a cow-horn's buzz through two formants, a long call that rises a fifth, far
 *              attenuation. bAnswer: the second horn of the Prologue, from another island (A4 to D4).
 *   Bell       Varðvík's alarm bell: a struck hand-bell (inharmonic partials 1, 2.0, 2.76, 5.4), struck 6 times.
 *   Bark       a farm dog: two or three sharp barks (a voiced burst through a 700 Hz formant).
 *   Calving    an ice front calving: a thunder-crack and a long rumble (DragonSfx::Thunder, near) plus the slump.
 *   WindRush   the drop off Kistan's lip: a 2 s rising roar of air, unspatialised.
 *   WingsOpen  the wings snapping open: DragonSfx::Wingbeat at full strength.
 * Every one is quiet under -NoSound (the engine has no audio device then).
 */
namespace DragonStorySfx
{
	DRAGONFLIGHT_API void HerdHorn(const UObject* WorldContext, const FVector& AtCm, bool bAnswer);
	DRAGONFLIGHT_API void Bell(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void Bark(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void Calving(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void WindRush(const UObject* WorldContext);
	DRAGONFLIGHT_API void WingsOpen(const UObject* WorldContext, const FVector& AtCm);
	/** A scene's "sfx" event by name (horn_lyngey, horn_saetrey, horn_vardvik, calving, bell, bark, wind_rush, wings_open). */
	DRAGONFLIGHT_API bool PlayNamed(const UObject* WorldContext, const FString& Name, const FVector& NearCm);
}
