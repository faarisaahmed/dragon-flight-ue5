#include "DragonPerson.h"
#include "DragonFlight.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "UObject/UObjectGlobals.h"
#include "UObject/WeakObjectPtrTemplates.h"

// The M2 person kits (STORY_BIBLE §6.3 look, ROADMAP C3: one dyed role element and the lag's tab) and the
// engine-primitive stand-ins the rigid body uses until the HuntKit glbs are imported (IMPL_M2 §3.3, §9).
// Kits are code in M2 and become data in M7.

namespace
{
	// Mesh names: the contract with Tools/HuntKit/build_kit.py (IMPL_M2 §3.3).
	const TCHAR* const NTorso = TEXT("p_torso");
	const TCHAR* const NTorsoMail = TEXT("p_torso_mail");
	const TCHAR* const NHead = TEXT("p_head");
	const TCHAR* const NArm = TEXT("p_arm");          // the upper arm (shoulder to elbow, 0.30 m)
	const TCHAR* const NForearm = TEXT("p_forearm");  // the rope-guard forearm and the mitt (elbow to the fist, 0.32 m)
	const TCHAR* const NLeg = TEXT("p_leg");
	const TCHAR* const NBack = TEXT("p_back_drogues");
	const TCHAR* const NTab = TEXT("p_tab");
	const TCHAR* const NSash = TEXT("p_role_sash");
	const TCHAR* const NCap = TEXT("iron_cap");
	const TCHAR* const NHood = TEXT("sealskin_hood");
	const TCHAR* const NMask = TEXT("smoke_mask");
	const TCHAR* const NPole = TEXT("prop_fleyg_pole");
	const TCHAR* const NThrowNet = TEXT("prop_throw_net");
	const TCHAR* const NHorn = TEXT("prop_horn");
	const TCHAR* const NTorch = TEXT("prop_torch");
	const TCHAR* const NCord = TEXT("prop_cord");
	const TCHAR* const NFloat = TEXT("drogue_float");

	// Dyes (linear). Ochre for the net crews and woad for the horn-men are C3's role colours.
	const FLinearColor Ochre(0.55f, 0.42f, 0.18f);
	const FLinearColor Woad(0.13f, 0.22f, 0.42f);
	const FLinearColor RaudlagRed(0.55f, 0.08f, 0.06f);
	const FLinearColor GralagGrey(0.34f, 0.34f, 0.33f);
	const FLinearColor UndyedWool(0.62f, 0.58f, 0.50f);

	/** The stand-in materials: what each part is made of (STORY_BIBLE §6.3), as BasicShapeMaterial tints. */
	enum EMat : int32 { MHide, MMail, MSkin, MIron, MSealskin, MFelt, MWadmal, MBreeks, MWood, MNet, MHorn, MCord, MRole, MTab, MCount };

	const FLinearColor MatColours[MCount] =
	{
		FLinearColor(0.16f, 0.09f, 0.05f),     // walrus hide, boiled and dark
		FLinearColor(0.10f, 0.10f, 0.11f),     // mail shirt (lag-leader)
		FLinearColor(0.40f, 0.24f, 0.17f),     // weathered skin
		FLinearColor(0.025f, 0.025f, 0.028f),  // iron blackened with soot (no flash)
		FLinearColor(0.045f, 0.040f, 0.035f),  // sealskin, dark and wet
		FLinearColor(0.20f, 0.20f, 0.19f),     // grey felt
		FLinearColor(0.22f, 0.21f, 0.18f),     // quilted wadmal (sleeves)
		FLinearColor(0.11f, 0.10f, 0.09f),     // breeks and sealskin boots
		FLinearColor(0.18f, 0.11f, 0.06f),     // pole wood
		FLinearColor(0.07f, 0.05f, 0.035f),    // tarred net
		FLinearColor(0.55f, 0.45f, 0.30f),     // cow-horn
		FLinearColor(0.45f, 0.40f, 0.28f),     // cord scuffed pale by rope
		Ochre,                                  // role: replaced by the kit's RoleColour
		RaudlagRed,                             // tab: replaced by the kit's TabColour
	};

	enum class EPrim : uint8 { Cube, Cylinder, Sphere };

	// Spelled out rather than FRotator::ZeroRotator: these tables are static data, and another module's
	// statics are not guaranteed to be initialised first in a monolithic build.
	const FRotator NoRot(0.f, 0.f, 0.f);

	/** A stand-in: the primitive, where it sits on its joint (m) and its size (m; the basic shapes are 1 m). */
	struct FShape
	{
		const TCHAR* Name;
		EPrim Prim;
		FVector LocM;
		FVector SizeM;
		FRotator Rot;
		EMat Mat;
	};

	// Silhouettes over detail: each piece is sized to read at 200 m (the curtain flare, the pole, the drogues'
	// bulk, the wide sash), like the kit (IMPL_M2 §9). Placement is relative to the slot's joint.
	const FShape Shapes[] =
	{
		{ NTorso,     EPrim::Cube,     FVector(0.f, 0.f, -0.09f),    FVector(0.30f, 0.36f, 0.72f), NoRot, MHide },
		{ NTorsoMail, EPrim::Cube,     FVector(0.f, 0.f, -0.11f),    FVector(0.31f, 0.37f, 0.78f), NoRot, MMail },
		{ NHead,      EPrim::Sphere,   FVector(0.01f, 0.f, 0.07f),   FVector(0.21f, 0.19f, 0.25f), NoRot, MSkin },
		{ NCap,       EPrim::Sphere,   FVector(-0.04f, 0.f, 0.10f),  FVector(0.27f, 0.27f, 0.30f), NoRot, MIron },
		{ NHood,      EPrim::Sphere,   FVector(-0.04f, 0.f, 0.08f),  FVector(0.28f, 0.27f, 0.33f), NoRot, MSealskin },
		{ NMask,      EPrim::Sphere,   FVector(0.09f, 0.f, -0.01f),   FVector(0.13f, 0.17f, 0.13f), NoRot, MFelt },
		{ NArm,       EPrim::Cylinder, FVector(0.f, 0.f, -0.15f),    FVector(0.11f, 0.11f, 0.30f), NoRot, MWadmal },
		{ NLeg,       EPrim::Cylinder, FVector(0.f, 0.f, -0.46f),    FVector(0.15f, 0.15f, 0.92f), NoRot, MBreeks },
		{ NBack,      EPrim::Sphere,   FVector(-0.26f, 0.f, -0.04f), FVector(0.24f, 0.52f, 0.42f), NoRot, MSealskin },
		{ NFloat,     EPrim::Sphere,   FVector(0.f, 0.f, 0.f),       FVector(0.25f, 0.25f, 0.35f), NoRot, MSealskin },
		{ NTab,       EPrim::Cube,     FVector(-0.02f, -0.15f, 0.12f), FVector(0.06f, 0.03f, 0.08f), NoRot, MTab },
		// The sash crosses the chest shoulder to hip: a band a little larger than the torso, rolled 30 degrees.
		{ NSash,      EPrim::Cube,     FVector(0.f, 0.f, -0.10f),    FVector(0.33f, 0.39f, 0.16f), FRotator(0.f, 0.f, 30.f), MRole },
		// Props hang off the hand joint (the end of the arm): the pole stands up from the grip, the horn
		// carries on past the hand, the bundle and the coil hang in it.
		{ NPole,      EPrim::Cylinder, FVector(0.f, 0.f, 1.0f),      FVector(0.05f, 0.05f, 3.2f),  NoRot, MWood },
		{ NThrowNet,  EPrim::Sphere,   FVector(0.10f, 0.f, -0.10f),  FVector(0.32f, 0.28f, 0.36f), NoRot, MNet },
		{ NHorn,      EPrim::Cylinder, FVector(0.f, 0.f, -0.14f),    FVector(0.08f, 0.08f, 0.36f), NoRot, MHorn },
		{ NTorch,     EPrim::Cylinder, FVector(0.f, 0.f, 0.30f),     FVector(0.05f, 0.05f, 0.75f), NoRot, MWood },
		{ NCord,      EPrim::Sphere,   FVector(0.02f, 0.f, -0.06f),  FVector(0.13f, 0.13f, 0.17f), NoRot, MCord },
		{ NForearm,   EPrim::Cylinder, FVector(0.f, 0.f, -0.16f),    FVector(0.10f, 0.10f, 0.32f), NoRot, MHide },
	};

	/** The smoke-mask carried at the belt (the lag-leader's in M2), on the pelvis joint at his left hip. */
	const FShape BeltMask = { NMask, EPrim::Sphere, FVector(0.06f, -0.24f, -0.05f), FVector(0.10f, 0.07f, 0.16f), NoRot, MFelt };

	/** When a kit name is unknown to the table: a plain piece for its slot, so nothing is ever invisible. */
	const FShape& ShapeForSlot(EPersonSlot Slot)
	{
		switch (Slot)
		{
		case EPersonSlot::Torso: return Shapes[0];
		case EPersonSlot::Head: return Shapes[2];
		case EPersonSlot::Headgear: return Shapes[4];
		case EPersonSlot::Mask: return Shapes[5];
		case EPersonSlot::ArmL: case EPersonSlot::ArmR: return Shapes[6];
		case EPersonSlot::ForearmL: case EPersonSlot::ForearmR: return Shapes[17];
		case EPersonSlot::LegL: case EPersonSlot::LegR: return Shapes[7];
		case EPersonSlot::Back: return Shapes[8];
		case EPersonSlot::Tab: return Shapes[10];
		case EPersonSlot::Role: return Shapes[11];
		case EPersonSlot::PropR: return Shapes[13];
		default: return Shapes[16];
		}
	}

	UStaticMesh* Primitive(EPrim P)
	{
		// Engine content: loaded once and kept by weak pointer (the components that use it hold it).
		static TWeakObjectPtr<UStaticMesh> Cache[3];
		static const TCHAR* const Paths[3] = { TEXT("/Engine/BasicShapes/Cube.Cube"), TEXT("/Engine/BasicShapes/Cylinder.Cylinder"), TEXT("/Engine/BasicShapes/Sphere.Sphere") };
		const int32 I = (int32)P;
		UStaticMesh* M = Cache[I].Get();
		if (!M)
		{
			M = LoadObject<UStaticMesh>(nullptr, Paths[I]);
			Cache[I] = M;
		}
		return M;
	}
}

// The stand-in table for the rigid body (DragonPerson.cpp declares these; they are not public API, so they
// stay out of DragonPerson.h).
namespace DragonPersonKitsPrivate
{
	int32 NumMats() { return MCount; }
	int32 RoleMat() { return MRole; }
	int32 TabMat() { return MTab; }
	FLinearColor MatColour(int32 Mat) { return MatColours[FMath::Clamp(Mat, 0, MCount - 1)]; }

	UMaterialInterface* BaseMaterial()
	{
		static TWeakObjectPtr<UMaterialInterface> Cache;
		UMaterialInterface* M = Cache.Get();
		if (!M)
		{
			M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
			Cache = M;
		}
		return M;
	}

	UStaticMesh* Fallback(FName Mesh, EPersonSlot Slot, bool bAtBelt, FVector& OutLocM, FRotator& OutRot, FVector& OutSizeM, int32& OutMat)
	{
		const FShape* S = nullptr;
		if (bAtBelt && Slot == EPersonSlot::Mask) S = &BeltMask;
		else
		{
			for (const FShape& Sh : Shapes)
				if (Mesh == FName(Sh.Name)) { S = &Sh; break; }
			if (!S) S = &ShapeForSlot(Slot);
		}
		OutLocM = S->LocM;
		OutRot = S->Rot;
		OutSizeM = S->SizeM;
		OutMat = S->Mat;
		return Primitive(S->Prim);
	}

	FVector KitOffsetM(EPersonSlot Slot, bool bAtBelt)
	{
		// The kit as Tools/HuntKit built it (Data/Hunt/kit_stats.json "origin"): torso, sash, drogues and
		// the tab are modelled about the Chest joint (1.30), head, headgear and mask about the Head joint
		// (1.62), limbs at their joint, props at the grip. So a piece on its own joint needs no shift; the
		// tab rides the Head joint here (it turns with the head) but was modelled on the chest.
		switch (Slot)
		{
		case EPersonSlot::Tab:
			return FVector(0.f, 0.f, -0.32f);   // chest-modelled, on the Head joint (1.62 - 1.30)
		case EPersonSlot::Mask:
			// At the belt: the face-centred mask hung at the left hip, on the Pelvis joint (0.95).
			return bAtBelt ? FVector(-0.05f, -0.22f, -0.03f) : FVector::ZeroVector;
		default:
			return FVector::ZeroVector;
		}
	}

	float Upright(FName Mesh)
	{
		// How much a hand prop keeps its own world up against the arm's swing: the fleyg pole is held
		// upright and tilts a little with the arm; a torch stays straight up (the web's torch); the rest
		// swing with the hand.
		static const FName Pole(NPole), Torch(NTorch);
		if (Mesh == Pole) return 0.85f;
		if (Mesh == Torch) return 1.f;
		return 0.f;
	}
}

FLinearColor FDragonPersonKits::LagColour(FName Lag)
{
	// Each lag sews its own wool tab to the hood patch (STORY_BIBLE §6.3). FName compares ignore case.
	static const FName Raudlag(TEXT("raudlag")), Gralag(TEXT("gralag"));
	if (Lag == Raudlag) return RaudlagRed;
	if (Lag == Gralag) return GralagGrey;
	return UndyedWool;
}

FDragonPersonKit FDragonPersonKits::ForRole(EHuntRole Role, FName Lag, uint32 Seed)
{
	FDragonPersonKit K;
	auto Set = [&K](EPersonSlot Slot, const TCHAR* Name) { K.Meshes[(int32)Slot] = FName(Name); };

	// Every man: hide over wadmal, rope-guard sleeves, sealskin boots, the lag's tab.
	Set(EPersonSlot::Torso, NTorso);
	Set(EPersonSlot::Head, NHead);
	Set(EPersonSlot::ArmL, NArm);
	Set(EPersonSlot::ArmR, NArm);
	Set(EPersonSlot::ForearmL, NForearm);
	Set(EPersonSlot::ForearmR, NForearm);
	Set(EPersonSlot::LegL, NLeg);
	Set(EPersonSlot::LegR, NLeg);
	Set(EPersonSlot::Tab, NTab);
	K.TabColour = LagColour(Lag);
	K.Seed = Seed;

	// Seeded variation so a lag is not eight copies of one man (Rng: the Core's, deterministic for shots).
	DragonCore::Hunt::Rng R(Seed ^ 0x9E3779B9u);
	K.Height = 1.70f + 0.16f * (float)(0.5 * (R.U() + R.U()));   // 1.70-1.86, most near 1.78
	K.Bulk = 0.92f + 0.18f * (float)R.U();
	const float Dye = 0.92f + 0.16f * (float)R.U();               // dye lots differ a little

	switch (Role)
	{
	case EHuntRole::LagLeader:
		// The mail shirt, the iron cap, the knotted measuring cord in hand at the belt, and the felt
		// smoke-mask hung at the belt (M2: the smoke-men proper arrive with smoke in H2). No dyed role element.
		K.Id = FName(TEXT("lagleader"));
		Set(EPersonSlot::Torso, NTorsoMail);
		Set(EPersonSlot::Headgear, NCap);
		Set(EPersonSlot::PropL, NCord);
		Set(EPersonSlot::Mask, NMask);
		K.Bulk += 0.04f;
		K.RoleColour = UndyedWool;
		break;
	case EHuntRole::NetThrower:
		// The fleyg-net on its forked pole (the silhouette at 200 m), drogue floats on the back, ochre.
		K.Id = FName(TEXT("netthrower"));
		Set(EPersonSlot::Headgear, NCap);
		Set(EPersonSlot::PropR, NPole);
		Set(EPersonSlot::Back, NBack);
		Set(EPersonSlot::Role, NSash);
		K.RoleColour = Ochre * Dye;
		break;
	case EHuntRole::ThrowNetter:
		K.Id = FName(TEXT("thrownetter"));
		Set(EPersonSlot::Headgear, NHood);
		Set(EPersonSlot::PropR, NThrowNet);
		Set(EPersonSlot::Role, NSash);
		K.RoleColour = Ochre * Dye;
		break;
	case EHuntRole::HornMan:
		K.Id = FName(TEXT("hornman"));
		Set(EPersonSlot::Headgear, NCap);
		Set(EPersonSlot::PropL, NHorn);
		Set(EPersonSlot::Role, NSash);
		K.RoleColour = Woad * Dye;
		break;
	case EHuntRole::Watch:
		// The hood; his torch is not in the kit: the actor swaps it into PropL while the record carries one.
		K.Id = FName(TEXT("watch"));
		Set(EPersonSlot::Headgear, NHood);
		K.RoleColour = UndyedWool;
		break;
	case EHuntRole::Crew:
	default:
		K.Id = FName(TEXT("crew"));
		Set(EPersonSlot::Headgear, NHood);
		K.RoleColour = UndyedWool;
		break;
	}
	K.RoleColour.A = 1.f;
	return K;
}

UStaticMesh* FDragonPersonKits::LoadKitMesh(FName Name)
{
	if (Name.IsNone()) return nullptr;
	// Hits by weak pointer (the parts that use a mesh keep it loaded; if GC took it, load again), misses
	// remembered so a rebind never retries LoadObject: the kit does not appear mid-run (the builder
	// imports it, IMPL_M2 §12 step 4), so a miss holds until the next launch.
	static TMap<FName, TWeakObjectPtr<UStaticMesh>> Hits;
	static TSet<FName> Misses;
	if (const TWeakObjectPtr<UStaticMesh>* W = Hits.Find(Name))
		if (UStaticMesh* M = W->Get()) return M;
	if (Misses.Contains(Name)) return nullptr;

	// /Game/World/Hunt/<n>/<n>, then the Interchange nestings (<n>/StaticMeshes/<n>, and the village's
	// <n>/<n>/StaticMeshes/<n>: ADragonVillage::LoadKit found that one in practice).
	const FString N = Name.ToString();
	const FString Paths[] =
	{
		FString::Printf(TEXT("/Game/World/Hunt/%s/%s.%s"), *N, *N, *N),
		FString::Printf(TEXT("/Game/World/Hunt/%s/StaticMeshes/%s.%s"), *N, *N, *N),
		FString::Printf(TEXT("/Game/World/Hunt/%s/%s/StaticMeshes/%s.%s"), *N, *N, *N, *N),
	};
	for (const FString& P : Paths)
	{
		if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *P, nullptr, LOAD_NoWarn | LOAD_Quiet))
		{
			Hits.Add(Name, M);
			UE_LOG(LogDragon, Verbose, TEXT("[Hunt] kit mesh %s: %s"), *N, *P);
			return M;
		}
	}
	if (Misses.Num() == 0)
		UE_LOG(LogDragon, Log, TEXT("[Hunt] hunt kit not imported (first missing: %s): people use primitive stand-ins"), *N);
	Misses.Add(Name);
	return nullptr;
}
