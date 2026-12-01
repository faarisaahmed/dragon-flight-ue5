#pragma once

#include "CoreMinimal.h"
#include "DragonHuntTypes.h"

/**
 * The hunt's sounds, synthesised like every sound in the game (DragonSfx.cpp's pipeline: PCM rendered
 * once per variant at 48 kHz, played through a fresh USoundWaveProcedural). DragonHuntSfx.cpp renders
 * the banks and plays them through DragonSfx::PlayPcm (integrator edit: the existing anonymous PlayPCM
 * gets a public wrapper with the Near/Far attenuations). Positions in CENTIMETRES (as DragonSfx).
 *
 *   Horn        a cow-horn / lur: sawtooth 150-190 Hz through two formant band-passes (500, 1,100 Hz),
 *               breathy attack, the call's pattern (one long 2.5 s; two short; three short; long-short-long;
 *               a rising glide). Far attenuation (heard 1.5 km).
 *   NetWhirr    the fleyg-net swinging round the head in the 0.8 s wind-up: a 1.25 Hz amplitude-modulated
 *               swish (the TELL, audible 120 m)
 *   NetCast     the throw-net's wind-up (its tell): mesh shaken out, sinker stones clacking (~1 s)
 *   Grunt       the caster's effort on the release (a voiced "hnh", never a cry)
 *   NetWhoosh   release: a short low whoosh
 *   NetSnap     the bloom: a cloth-snap crack (the readable "snap" of STORY_BIBLE §6.4)
 *   NetThump    a net striking him: a heavy damp slap with rope creak
 *   HaulDrum    the chant's beat (2D, the captivity and the last struggle): a frame-drum thump; accent on heaves
 *   Knockdown   a body hitting turf: a soft thump (never a crack)
 *   Groan       a winded man on his back: a low voiced "mmh" with a breathy fall (the knock-down's beats: he is
 *               alive and hurting his pride, never a death rattle)
 *   Huff        his seal-like huff (C32: no shriek): a chesty noise burst through a 300 Hz formant
 *   TailSweep   a heavy swish through grass
 *   CartCreak   wood and iron straining (rocking), the tip's crash into water uses DragonSfx::Splash
 *   Bars        the guard banging the cage bars (night route)
 * Max 12 hunt voices at once (oldest/furthest dropped), so a full camp never floods the mixer.
 */
namespace DragonHuntSfx
{
	DRAGONFLIGHT_API void Horn(const UObject* WorldContext, const FVector& AtCm, EHornCall Call);
	DRAGONFLIGHT_API float HornSeconds(EHornCall Call);
	DRAGONFLIGHT_API void NetWhirr(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void NetCast(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void Grunt(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void NetWhoosh(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void NetSnap(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void NetThump(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void HaulDrum(const UObject* WorldContext, bool bAccent);
	DRAGONFLIGHT_API void Knockdown(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void Groan(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void Huff(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void TailSweep(const UObject* WorldContext, const FVector& AtCm);
	DRAGONFLIGHT_API void CartCreak(const UObject* WorldContext, const FVector& AtCm, float Strength);
	DRAGONFLIGHT_API void Bars(const UObject* WorldContext, const FVector& AtCm);
}
