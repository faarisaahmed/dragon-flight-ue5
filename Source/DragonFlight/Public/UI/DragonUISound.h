#pragma once

#include "CoreMinimal.h"
#include "UI/DragonUITypes.h"

/**
 * UI sounds, synthesised (SYS_UI §1.6): no assets, like DragonSfx. Each preset is a short recipe
 * rendered once into PCM (a couple of variants) on first use:
 *
 *   Focus      wood knock: 1.2 kHz sine, 25 ms exponential decay + 3 ms noise; -24 dB
 *   Accept     bone click (2.4 kHz, 15 ms) + low "thum" (140 Hz, 120 ms); -18 dB
 *   Back       Accept reversed, pitched 0.85
 *   Tab        noise band-passed 2-5 kHz, 90 ms, swept
 *   MapOpen    noise through a band-pass sweeping 600 Hz -> 3 kHz over 380 ms + 3 crackle ticks
 *   Toast      partials 880 + 1320 Hz, 300 ms decay; -22 dB
 *   Discovery  110 + 165 Hz + air noise, 1.4 s swell
 *   Saved      soft double tick
 *   Deny       two low knocks (refused: save blocked, locked chapter)
 *   Step       a 6 ms tick (slider step, choice change)
 *
 * Played 2D with UAudioComponent::bIsUISound = true so they sound while the game is paused. Stopped
 * by a real-time ticker (FTSTicker), not the world timer manager: world timers do not run while
 * paused, and a procedural wave never ends by itself (DragonSfx's StopAfter comment). Volume = the
 * UI volume setting x master. Rate-limited: the same preset at most once per 40 ms (focus sweeps).
 * Lives in Private/UI/DragonUISound.cpp, not DragonSfx.cpp, so M1C touches no existing audio code.
 */
namespace DragonUISfx
{
	DRAGONFLIGHT_API void Play(const UObject* WorldContext, EUiSfx Sound);
	/** 0..1 (FDragonSettingsApply sets it from VolUI x VolMaster). */
	DRAGONFLIGHT_API void SetVolume(float Volume);
	/** Renders every preset now (the boot screen calls it so the first menu sound has no hitch). */
	DRAGONFLIGHT_API void Warm();
}
