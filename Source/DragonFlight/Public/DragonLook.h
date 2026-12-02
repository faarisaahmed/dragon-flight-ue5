#pragma once

#include "CoreMinimal.h"

class USkinnedMeshComponent;   // the pawn's DragonMesh is a UPoseableMeshComponent (a skinned mesh, not a skeletal one)
class UMaterialInstanceDynamic;

/**
 * Gestr's look on the stand-in mesh (ROADMAP M3, C35; STORY_BIBLE §3.3, §13; IMPL_M3 §5): the cheap
 * retints that make the fan mesh read as his own animal until the replacement mesh lands (M11).
 *
 *   hide      dark as wet basalt, matte dry, glossy wet; a cormorant's green-bronze sheen at grazing
 *             light (M_FuloSurface "SheenCol", integrator edit B2), stroke-bars (pale bone-grey tally
 *             notches along each wing's leading edge) and the tide-mark throat baked into
 *             T_Gestr_Body_D by Tools/DragonModel/gestr_look.py
 *   eyes      peat-amber with a dark ring, FIXED ROUND pupils (T_Gestr_Eye_D); never green, never slit
 *   fins      one crescent fluke (Tools/DragonModel/gestr_fin.py rebuilds the mesh's "Fin" section on
 *             Body's UVs and deletes the prosthetic's cloth and hardware; critique round 2: the mirrored
 *             pair of scalloped fins was the film species' healthy tail); the fin hides are Body-UV maps
 *             (T_Gestr_Fin_<look>). The old prosthetic slots stay listed as hidden so a mesh imported
 *             before gestr_fin.py still hides them.
 *   heat      NO spine glow (glowing dorsal plates before the shot are the film species' signature): the
 *             glow texture is the tide-mark throat's ember (T_Gestr_Throat_Glow), pulsed by SetHeat with
 *             the gular flutter as he looses a spark (round 2)
 *   spark     the bolt, its sheath, light and blast sprites white-gold with a copper fringe (DragonFX
 *             and ADragonPlasma read Spark(); integrator edits F1-F3), and a flat CLAP instead of the
 *             shriek (DragonSparkSfx.h)
 *
 * Data: Data/Dragon/look.json (tracked; schema in IMPL_M3 §5.1), read once (game thread) from
 * Content/DragonData/look.json in a package (copied by the builder) or Data/Dragon/look.json; a
 * missing or bad file leaves the built-in defaults below (the same values), logged once.
 * Textures: /Game/DragonFulo/Textures/T_Gestr_* (imported by ImportDragonFulo, integrator edit B1);
 * a missing texture keeps the slot's current one and applies only the tint (logged once).
 *
 * -OldLook restores the fan colours (A/B shots); DF.Look.Reload re-reads the file and re-applies.
 */
struct DRAGONFLIGHT_API FDragonLookSlot
{
	FName Slot;                         // the mesh's material slot ("Body", "Eyes", "Fin", ...)
	FName Texture;                      // T_Gestr_* (None: keep the slot's texture)
	FLinearColor Tint = FLinearColor::White;
	float SheenDry = -1.f, SheenWet = -1.f;         // < 0: leave the MI's value
	float RoughMinDry = -1.f, RoughMinWet = -1.f;
	FLinearColor SheenColour = FLinearColor(-1.f, -1.f, -1.f);   // R < 0: leave
	// M3 round 1: what light passing through the hide turns (M_FuloSurface SubsurfaceTint/SubsurfaceAmount;
	// the builder's red default made the tide-mark read as a wound and the backlit wing tan), and the
	// slot's colour saturation (the MI's Saturation)
	FLinearColor SubsurfaceColour = FLinearColor(-1.f, -1.f, -1.f);   // R < 0: leave
	float SubsurfaceAmount = -1.f;      // < 0: leave
	float Saturation = -1.f;            // < 0: leave
	float Specular = -1.f;              // < 0: leave (the near-black hide's look is mostly its specular)
	bool bHidden = false;               // hide every section using this slot (the prosthetic's parts)
};

struct DRAGONFLIGHT_API FDragonFinLook
{
	FName Id;                           // "basalt" (default), "tideworn", "storm"
	FName Texture;                      // T_Gestr_Fin_Basalt ...
	FName LabelKey;                     // ui.dragon.fin.basalt (Journey ▸ Dragon page)
	FLinearColor Swatch = FLinearColor::Black;
};

struct DRAGONFLIGHT_API FDragonSparkLook
{
	// defaults = the values look.json ships (STORY_BIBLE §3.3: white-gold, copper fringe)
	FLinearColor Hot = FLinearColor(1.00f, 0.95f, 0.84f);      // the heart (was PlasmaHot 0.85,0.9,1)
	FLinearColor Core = FLinearColor(1.00f, 0.80f, 0.46f);     // the sheath and burst (was PlasmaBlue)
	FLinearColor Fringe = FLinearColor(0.86f, 0.42f, 0.15f);   // the copper edge, embers (was PlasmaViolet)
	FLinearColor Light = FLinearColor(1.00f, 0.83f, 0.58f);    // ADragonPlasma::Glow and the flashes
	FLinearColor GlowColour = FLinearColor(3.6f, 2.5f, 1.2f);  // M_FuloSurface GlowColor (was 0.2,0.6,4)
	bool bClap = true;                  // DragonSparkSfx::Clap instead of the shriek bank
};

struct DRAGONFLIGHT_API FDragonLook
{
	TArray<FDragonLookSlot> Slots;
	TArray<FDragonFinLook> Fins;
	FDragonSparkLook Spark;
	FName GlowTexture = TEXT("T_Gestr_Throat_Glow");
	float HeatPeak = 0.3f;              // look.json glow.heatPeak: M_FuloSurface GlowAmount at the top of a heat pulse
	bool bLoaded = false;
	bool bOld = false;                  // -OldLook: Apply does nothing, Spark() returns the fan colours

	/** The look (loaded on first use). */
	static const FDragonLook& Get();
	static bool Reload();
	/** The spark colours (the fan's when -OldLook), for DragonFX and ADragonPlasma. */
	static const FDragonSparkLook& SparkLook();

	/**
	 * Applies the look to the dragon's mesh: one MID per affected slot (created once, reused), its
	 * textures, tints, sheen colour, hidden sections (every LOD), the glow colour. Idempotent; call
	 * after the mesh is set (integrator edit L1 in DragonWebRigFulo.cpp, after the Fulo setup).
	 */
	/** True unless -NewLook: the dragon keeps its original look (the user's choice) and every look call is a no-op. */
	static bool IsOldLook() { return Get().bOld; }
	static void Apply(USkinnedMeshComponent* Mesh);
	/** Wet sheen: lerps Sheen and RoughMin between the dry and wet values. Cheap; skips when |Wet01 - last| < 0.02. */
	static void ApplyWetness(USkinnedMeshComponent* Mesh, float Wet01);
	/** The throat's heat (0..1, times HeatPeak = the Body MID's GlowAmount). Cheap; skips steps under 0.01. No-op under -OldLook. */
	static void SetHeat(USkinnedMeshComponent* Mesh, float Heat01);
	/** The fin look (replaces the fan fin styles): index into Fins; saved as GameUserSettings [/Script/DragonFlight.DragonControls] FinLook=<id>. */
	static void ApplyFin(USkinnedMeshComponent* Mesh, int32 FinIndex);
	static int32 SavedFin();
	static void SaveFin(int32 FinIndex);
	static int32 NumFins();
	static FText FinName(int32 FinIndex);
};
