#pragma once

#include "CoreMinimal.h"

/**
 * The spark's voice (STORY_BIBLE §3.3, §13: "white-gold spark with its flat clap"; he never shrieks).
 * Synthesised like DragonSfx (procedural PCM, played through DragonSfx::PlayPcm), so no asset:
 *
 *   Clap   the launch: a flat, dry, broadband clap (a 4 ms noise burst through a 1.2-4 kHz band,
 *          a 60 ms low "thup" at 70-90 Hz, and a 0.25 s air crackle tail of sparse clicks fading),
 *          no tonal sweep, no pitch rising or falling. 6 variants (seeded), picked round-robin with a
 *          +/-4 % pitch spread. Heard to ~1.8 km (the M2 Noise radius is unchanged).
 *
 * DragonSfx::PlasmaShot calls Clap when FDragonLook::SparkLook().bClap (integrator edit F4); the
 * blast boom is unchanged. Implemented in Private/DragonSparkSfx.cpp (P8).
 */
namespace DragonSparkSfx
{
	DRAGONFLIGHT_API void Clap(const UObject* WorldContext, const FVector& AtCm);
	/** The variants' PCM (mono, DragonSfx's sample rate), built once; exposed for the -SfxDump tool and tests. */
	DRAGONFLIGHT_API const TArray<TArray<int16>>& ClapBank();
}
