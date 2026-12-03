#include "DragonArchipelagoBuilder.h"
#include "DragonFlight.h"
#include "AnimationRuntime.h"
#include "Animation/AnimSequence.h"
#include "Animation/Skeleton.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "AssetToolsModule.h"
#include "Dom/JsonObject.h"
#include "EditorAssetLibrary.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkinnedAssetCommon.h"
#include "Engine/SubsurfaceProfile.h"
#include "Engine/Texture2D.h"
#include "Factories/MaterialFactoryNew.h"
#include "Factories/MaterialInstanceConstantFactoryNew.h"
#include "HAL/FileManager.h"
#include "IAssetTools.h"
#include "InterchangeGenericAnimationPipeline.h"
#include "InterchangeGenericAssetsPipeline.h"
#include "InterchangeGenericAssetsPipelineSharedSettings.h"
#include "InterchangeGenericMaterialPipeline.h"
#include "InterchangeGenericMeshPipeline.h"
#include "InterchangeGenericTexturePipeline.h"
#include "InterchangeManager.h"
#include "InterchangeSourceData.h"
#include "MaterialEditingLibrary.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionMultiply.h"
#include "Materials/MaterialExpressionScalarParameter.h"
#include "Materials/MaterialExpressionTextureSampleParameter2D.h"
#include "Materials/MaterialExpressionVectorParameter.h"
#include "Materials/MaterialExpressionLinearInterpolate.h"
#include "Materials/MaterialExpressionComponentMask.h"
#include "Materials/MaterialInstanceConstant.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ReferenceSkeleton.h"
#include "Rendering/SkeletalMeshModel.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "SkeletalMeshEditorSubsystem.h"
#include "UObject/UnrealType.h"
#include "HAL/PlatformTime.h"

// FDragonArchipelagoBuilder::ImportPeople (IMPL_People2 §4): the skeletal people, headless, no hand work.
//
//   Data/People/Anims/SK_People_Ref.fbx   -> /Game/People/SK_People_Ref (the ONE USkeleton: the 1.78 m reference)
//   Data/People/<id>_LOD0.fbx (+LOD1/2)    -> /Game/People/<id>/<id>     (skeletal mesh on that skeleton, 3 LODs)
//   Data/People/textures/<id>_*.png        -> /Game/People/<id>/Textures (sRGB colour, linear ORM, normal)
//   code                                   -> /Game/People/Materials      (M_PersonSkin/Outfit/OutfitMasked/Card/Eye)
//   Data/People/Anims/A_<clip>.fbx         -> /Game/People/Anims/A_<clip> (anim sequences on the skeleton)
//   Data/People/people_runtime.json        -> Content/WorldData/People/   (staged NonUFS with WorldData)
//
// Run: Tools/mini.sh builder people -PeopleOnly (after Tools/mini.sh people-assets: §4.1). Fresh every run.

namespace
{
	void PLog(const FString& S) { UE_LOG(LogDragon, Display, TEXT("[Build] [People] %s"), *S); }

	const FString PeopleRoot = TEXT("/Game/People");
	FString DataDir() { return FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/People")); }

	TSharedPtr<FJsonObject> LoadJson(const FString& File)
	{
		FString Text;
		TSharedPtr<FJsonObject> J;
		if (FFileHelper::LoadFileToString(Text, *File)) FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J);
		return J;
	}

	/** Interchange import with our pipeline: onto Skel (or making one), no physics asset, no materials. */
	TArray<UObject*> ImportWith(const FString& File, const FString& Dest, USkeleton* Skel, bool bAnimOnly)
	{
		UInterchangeGenericAssetsPipeline* P = NewObject<UInterchangeGenericAssetsPipeline>(GetTransientPackage(), NAME_None, RF_Transient);
		P->CommonSkeletalMeshesAndAnimationsProperties->Skeleton = Skel;
		P->CommonSkeletalMeshesAndAnimationsProperties->bImportOnlyAnimations = bAnimOnly;
		P->CommonMeshesProperties->ForceAllMeshAsType = EInterchangeForceMeshType::IFMT_SkeletalMesh;
		P->CommonMeshesProperties->bImportLods = true;
		P->MeshPipeline->bCreatePhysicsAsset = false;   // no physics on people, ever (STORY_BIBLE §2.1)
		P->MeshPipeline->bImportMorphTargets = false;
		P->AnimationPipeline->bImportAnimations = bAnimOnly;
		P->MaterialPipeline->bImportMaterials = false;  // our own masters (below); slots keep the files' names
		if (P->MaterialPipeline->TexturePipeline) P->MaterialPipeline->TexturePipeline->bImportTextures = false;
		FImportAssetParameters Params;
		Params.bIsAutomated = true;
		Params.bReplaceExisting = true;
		Params.OverridePipelines.Add(FSoftObjectPath(P));
		TArray<UObject*> Out;
		UInterchangeManager::GetInterchangeManager().ImportAsset(Dest, UInterchangeManager::CreateSourceData(File), Params, Out);
		return Out;
	}

	template<class T> T* First(const TArray<UObject*>& Objs)
	{
		for (UObject* O : Objs) if (T* X = Cast<T>(O)) return X;
		return nullptr;
	}

	/** Moves an asset to Dest/Name (Interchange names assets after the file's nodes). */
	template<class T> T* Place(T* Asset, const FString& Dir, const FString& Name)
	{
		if (!Asset) return nullptr;
		const FString Want = Dir / Name;
		if (Asset->GetPathName() != Want + TEXT(".") + Name) UEditorAssetLibrary::RenameAsset(Asset->GetPathName(), Want);
		return LoadObject<T>(nullptr, *(Want + TEXT(".") + Name));
	}

	// --- materials --------------------------------------------------------------------------------------
	template<class TExpr> TExpr* Expr(UMaterial* M, int32 X, int32 Y)
	{
		return Cast<TExpr>(UMaterialEditingLibrary::CreateMaterialExpression(M, TExpr::StaticClass(), X, Y));
	}

	UMaterial* FreshMaterial(const FString& Name)
	{
		const FString Path = PeopleRoot / TEXT("Materials") / Name;
		if (UEditorAssetLibrary::DoesAssetExist(Path)) UEditorAssetLibrary::DeleteAsset(Path);
		IAssetTools& AT = FModuleManager::LoadModuleChecked<FAssetToolsModule>(TEXT("AssetTools")).Get();
		UMaterialFactoryNew* F = NewObject<UMaterialFactoryNew>();
		return Cast<UMaterial>(AT.CreateAsset(Name, PeopleRoot / TEXT("Materials"), UMaterial::StaticClass(), F));
	}

	UMaterialExpressionTextureSampleParameter2D* TexP(UMaterial* M, const TCHAR* Name, EMaterialSamplerType Type, int32 Y)
	{
		auto* E = Expr<UMaterialExpressionTextureSampleParameter2D>(M, -800, Y);
		E->ParameterName = Name;
		E->SamplerType = Type;
		// A texture parameter needs a default of the sampler's own kind, or the whole master fails to compile
		// (every person in the default material): the builder's T_Default_* (Data/Defaults), as the world uses.
		const TCHAR* Which = Type == SAMPLERTYPE_Normal ? TEXT("Normal") : Type == SAMPLERTYPE_Masks ? TEXT("ARM") : TEXT("Color");
		const FString DefName = FString::Printf(TEXT("T_Default_%s"), Which);
		E->Texture = FDragonArchipelagoBuilder::ImportTexture(FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Defaults")) / (DefName + TEXT(".png")),
			TEXT("/Game/World/Textures/Defaults"), DefName, Type == SAMPLERTYPE_Normal, Type == SAMPLERTYPE_Masks);
		return E;
	}

	UMaterialExpressionScalarParameter* ScalarP(UMaterial* M, const TCHAR* Name, float V, int32 Y)
	{
		auto* E = Expr<UMaterialExpressionScalarParameter>(M, -800, Y);
		E->ParameterName = Name;
		E->DefaultValue = V;
		return E;
	}

	/**
	 * The people's masters. Every one: BaseColor x Tint (the per-person dye lot), ORM (R occlusion, G
	 * roughness, B metal: the bodies' bake), tangent-space normal (OpenGL green: flipped at import), and a
	 * Wetness scalar (darker albedo, lower roughness: rain and the sea; PEOPLE_CAST "wet-ready").
	 *   Skin: Subsurface Profile (cast_built.json skin_shading). Outfit: opaque, two-sided. OutfitMasked: the
	 *   mail curtain, alpha clip 0.5. Card: hair, beard, brows, lashes (alpha clip 0.35, two-sided). Eye: opaque, glossy.
	 */
	UMaterial* MakeMaster(const TCHAR* Name, EMaterialShadingModel Model, EBlendMode Blend, bool bTwoSided, bool bOrm, bool bNormal, float ClipValue, USubsurfaceProfile* Sss)
	{
		UMaterial* M = FreshMaterial(Name);
		if (!M) return nullptr;
		M->SetUsageByFlag(MATUSAGE_SkeletalMesh, true);
		M->SetShadingModel(Model);
		M->BlendMode = Blend;
		M->TwoSided = bTwoSided;
		M->OpacityMaskClipValue = ClipValue;
		if (Sss) M->SubsurfaceProfile = Sss;
		auto* Base = TexP(M, TEXT("BaseColor"), SAMPLERTYPE_Color, -300);
		auto* Tint = Expr<UMaterialExpressionVectorParameter>(M, -800, -100);
		Tint->ParameterName = TEXT("Tint");
		Tint->DefaultValue = FLinearColor::White;
		auto* Wet = ScalarP(M, TEXT("Wetness"), 0.f, 700);
		auto* Mul = Expr<UMaterialExpressionMultiply>(M, -500, -250);
		UMaterialEditingLibrary::ConnectMaterialExpressions(Base, TEXT("RGB"), Mul, TEXT("A"));
		UMaterialEditingLibrary::ConnectMaterialExpressions(Tint, TEXT(""), Mul, TEXT("B"));
		// wet: albedo x (1 - 0.45 w), roughness toward 0.25
		auto* WetDark = Expr<UMaterialExpressionLinearInterpolate>(M, -300, -250);
		auto* Dark = Expr<UMaterialExpressionMultiply>(M, -400, -150);
		UMaterialEditingLibrary::ConnectMaterialExpressions(Mul, TEXT(""), Dark, TEXT("A"));
		Dark->ConstB = 0.55f;
		UMaterialEditingLibrary::ConnectMaterialExpressions(Mul, TEXT(""), WetDark, TEXT("A"));
		UMaterialEditingLibrary::ConnectMaterialExpressions(Dark, TEXT(""), WetDark, TEXT("B"));
		UMaterialEditingLibrary::ConnectMaterialExpressions(Wet, TEXT(""), WetDark, TEXT("Alpha"));
		UMaterialEditingLibrary::ConnectMaterialProperty(WetDark, TEXT(""), MP_BaseColor);
		if (Blend == BLEND_Masked) UMaterialEditingLibrary::ConnectMaterialProperty(Base, TEXT("A"), MP_OpacityMask);
		if (bOrm)
		{
			auto* Orm = TexP(M, TEXT("ORM"), SAMPLERTYPE_Masks, 100);   // ImportTexture(bLinear) makes them TC_Masks
			UMaterialEditingLibrary::ConnectMaterialProperty(Orm, TEXT("R"), MP_AmbientOcclusion);
			auto* Rough = Expr<UMaterialExpressionLinearInterpolate>(M, -300, 150);
			UMaterialEditingLibrary::ConnectMaterialExpressions(Orm, TEXT("G"), Rough, TEXT("A"));
			Rough->ConstB = 0.25f;
			UMaterialEditingLibrary::ConnectMaterialExpressions(Wet, TEXT(""), Rough, TEXT("Alpha"));
			UMaterialEditingLibrary::ConnectMaterialProperty(Rough, TEXT(""), MP_Roughness);
			UMaterialEditingLibrary::ConnectMaterialProperty(Orm, TEXT("B"), MP_Metallic);
		}
		else UMaterialEditingLibrary::ConnectMaterialProperty(ScalarP(M, TEXT("Roughness"), 0.6f, 100), TEXT(""), MP_Roughness);
		if (bNormal)
		{
			auto* N = TexP(M, TEXT("Normal"), SAMPLERTYPE_Normal, 400);
			UMaterialEditingLibrary::ConnectMaterialProperty(N, TEXT("RGB"), MP_Normal);
		}
		UMaterialEditingLibrary::ConnectMaterialProperty(ScalarP(M, TEXT("Specular"), Model == MSM_SubsurfaceProfile ? 0.4f : 0.5f, 900), TEXT(""), MP_Specular);
		UMaterialEditingLibrary::RecompileMaterial(M);
		UEditorAssetLibrary::SaveLoadedAsset(M, false);
		return M;
	}

	/** Sets a float or a colour field of a struct property by name (engine struct layouts move between versions). */
	void SetStructField(UObject* Obj, const TCHAR* StructProp, const TCHAR* Field, const FLinearColor* Col, const float* F)
	{
		FStructProperty* SP = FindFProperty<FStructProperty>(Obj->GetClass(), StructProp);
		if (!SP) return;
		void* S = SP->ContainerPtrToValuePtr<void>(Obj);
		FProperty* P = SP->Struct->FindPropertyByName(FName(Field));
		if (!P) { PLog(FString::Printf(TEXT("  (subsurface field %s not in this engine: skipped)"), Field)); return; }
		if (F) if (FFloatProperty* FP = CastField<FFloatProperty>(P)) FP->SetPropertyValue_InContainer(S, *F);
		if (Col) if (FStructProperty* CP = CastField<FStructProperty>(P)) *CP->ContainerPtrToValuePtr<FLinearColor>(S) = *Col;
	}

	USubsurfaceProfile* MakeSkinProfile(const TSharedPtr<FJsonObject>& Shading)
	{
		const FString Path = PeopleRoot / TEXT("Materials/SP_PersonSkin");
		if (UEditorAssetLibrary::DoesAssetExist(Path)) UEditorAssetLibrary::DeleteAsset(Path);
		UPackage* Pkg = CreatePackage(*Path);
		USubsurfaceProfile* SP = NewObject<USubsurfaceProfile>(Pkg, TEXT("SP_PersonSkin"), RF_Public | RF_Standalone);
		const TSharedPtr<FJsonObject>* Prof = nullptr;
		if (Shading.IsValid() && Shading->TryGetObjectField(TEXT("subsurface_profile"), Prof))
		{
			auto Col = [&](const TCHAR* K) { const TArray<TSharedPtr<FJsonValue>>& A = (*Prof)->GetArrayField(K); return A.Num() >= 3 ? FLinearColor(A[0]->AsNumber(), A[1]->AsNumber(), A[2]->AsNumber()) : FLinearColor::White; };
			const FLinearColor Alb = Col(TEXT("SurfaceAlbedo")), Mfp = Col(TEXT("MeanFreePathColor"));
			const float Dist = (*Prof)->GetNumberField(TEXT("MeanFreePathDistance_cm")), Unit = (*Prof)->GetNumberField(TEXT("WorldUnitScale"));
			const float R0 = (*Prof)->GetNumberField(TEXT("Roughness0")), R1 = (*Prof)->GetNumberField(TEXT("Roughness1")), Mix = (*Prof)->GetNumberField(TEXT("LobeMix"));
			SetStructField(SP, TEXT("Settings"), TEXT("SurfaceAlbedo"), &Alb, nullptr);
			SetStructField(SP, TEXT("Settings"), TEXT("MeanFreePathColor"), &Mfp, nullptr);
			SetStructField(SP, TEXT("Settings"), TEXT("MeanFreePathDistance"), nullptr, &Dist);
			SetStructField(SP, TEXT("Settings"), TEXT("WorldUnitScale"), nullptr, &Unit);
			SetStructField(SP, TEXT("Settings"), TEXT("Roughness0"), nullptr, &R0);
			SetStructField(SP, TEXT("Settings"), TEXT("Roughness1"), nullptr, &R1);
			SetStructField(SP, TEXT("Settings"), TEXT("LobeMix"), nullptr, &Mix);
		}
		SP->PostEditChange();
		FAssetRegistryModule::AssetCreated(SP);
		UEditorAssetLibrary::SaveLoadedAsset(SP, false);
		return SP;
	}

	UMaterialInstanceConstant* MakeInstance(UMaterial* Parent, const FString& Dir, const FString& Name)
	{
		const FString Path = Dir / Name;
		if (UEditorAssetLibrary::DoesAssetExist(Path)) UEditorAssetLibrary::DeleteAsset(Path);
		IAssetTools& AT = FModuleManager::LoadModuleChecked<FAssetToolsModule>(TEXT("AssetTools")).Get();
		UMaterialInstanceConstantFactoryNew* F = NewObject<UMaterialInstanceConstantFactoryNew>();
		F->InitialParent = Parent;
		UMaterialInstanceConstant* MI = Cast<UMaterialInstanceConstant>(AT.CreateAsset(Name, Dir, UMaterialInstanceConstant::StaticClass(), F));
		if (MI) MI->SetParentEditorOnly(Parent);
		return MI;
	}
}

// =================================================================================================

void FDragonArchipelagoBuilder::CopyPeopleData()
{
	// Content/WorldData/People/people_runtime.json: the game's one table (CopyRuntimeData wipes WorldData,
	// so it calls this too).
	IFileManager& FM = IFileManager::Get();
	const FString Src = DataDir() / TEXT("people_runtime.json");
	const FString Dst = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("WorldData/People"));
	if (!FM.FileExists(*Src)) return;
	FM.MakeDirectory(*Dst, true);
	FM.Copy(*(Dst / TEXT("people_runtime.json")), *Src);
}

int32 FDragonArchipelagoBuilder::ImportPeople()
{
	const FString Dir = DataDir();
	const TSharedPtr<FJsonObject> Rt = LoadJson(Dir / TEXT("people_runtime.json"));
	const TSharedPtr<FJsonObject> CastJson = LoadJson(Dir / TEXT("cast_built.json"));
	if (!Rt.IsValid() || !CastJson.IsValid())
	{
		PLog(TEXT("no Data/People/people_runtime.json or cast_built.json (Tools/People/make_people_runtime.py; Tools/mini.sh people-assets): people stay rigid"));
		return 0;
	}
	const double T0 = FPlatformTime::Seconds();
	// Fresh every run (a regenerated cast replaces the old one completely).
	for (const TCHAR* Sub : { TEXT("SK_People_Ref"), TEXT("Anims"), TEXT("Materials") })
		if (UEditorAssetLibrary::DoesDirectoryExist(PeopleRoot / Sub)) UEditorAssetLibrary::DeleteDirectory(PeopleRoot / Sub);

	// --- 1 the skeleton: the reference body ------------------------------------------------------------
	USkeletalMesh* RefMesh = First<USkeletalMesh>(ImportWith(Dir / TEXT("Anims/SK_People_Ref.fbx"), PeopleRoot / TEXT("SK_People_Ref"), nullptr, false));
	USkeleton* Skel = RefMesh ? RefMesh->GetSkeleton() : nullptr;
	if (!Skel) { PLog(TEXT("! SK_People_Ref.fbx produced no skeleton: stop")); return 0; }
	RefMesh->SetPhysicsAsset(nullptr);
	// Translation retargeting (PEOPLE_CAST "the skeleton"; crit_render.py plays it this way): bones keep the
	// body's own lengths, the pelvis height scales with the body, the root carries the clip's own motion.
	{
		const FReferenceSkeleton& Ref = Skel->GetReferenceSkeleton();
		for (int32 i = 0; i < Ref.GetNum(); ++i)
		{
			const FName N = Ref.GetBoneName(i);
			Skel->SetBoneTranslationRetargetingMode(i, N == FName(TEXT("Root")) ? EBoneTranslationRetargetingMode::Animation
				: N == FName(TEXT("pelvis")) ? EBoneTranslationRetargetingMode::AnimationScaled : EBoneTranslationRetargetingMode::Skeleton, false);
		}
		// self-check: the reference right hand where the rig spec puts it under the expected (x, -y, z) map
		// (the game solves the map itself and logs it; a mismatch here is worth reading first)
		const TSharedPtr<FJsonObject>* Sk = nullptr;
		const TSharedPtr<FJsonObject>* Heads = nullptr;
		const int32 Hi = Ref.FindBoneIndex(TEXT("hand_r"));
		if (Hi != INDEX_NONE && Rt->TryGetObjectField(TEXT("skeleton"), Sk) && (*Sk)->TryGetObjectField(TEXT("rest_heads_m"), Heads))
		{
			const TArray<TSharedPtr<FJsonValue>>& H = (*Heads)->GetArrayField(TEXT("hand_r"));
			const FVector Want(H[0]->AsNumber() * 100.0, -H[1]->AsNumber() * 100.0, H[2]->AsNumber() * 100.0);
			const FVector Got = FAnimationRuntime::GetComponentSpaceTransformRefPose(Ref, Hi).GetLocation();
			PLog(FString::Printf(TEXT("axis check: hand_r ref %s, rig spec (x,-y,z) %s -> %s"), *Got.ToString(), *Want.ToString(),
				(Got - Want).Size() < 2.0 ? TEXT("OK") : TEXT("DIFFERENT (the game's SolveAxes copes; props and look axes follow the solved map)")));
		}
	}
	Skel->MarkPackageDirty();
	UEditorAssetLibrary::SaveLoadedAsset(Skel, false);
	UEditorAssetLibrary::SaveLoadedAsset(RefMesh, false);
	PLog(FString::Printf(TEXT("skeleton %s: %d bones"), *Skel->GetPathName(), Skel->GetReferenceSkeleton().GetNum()));

	// --- 2 materials ----------------------------------------------------------------------------------
	TSharedPtr<FJsonObject> Shading;
	for (const auto& KV : CastJson->Values) { const TSharedPtr<FJsonObject>* SS; if (KV.Value->AsObject()->TryGetObjectField(TEXT("skin_shading"), SS)) { Shading = *SS; break; } }
	USubsurfaceProfile* Sss = MakeSkinProfile(Shading);
	UMaterial* MSkin = MakeMaster(TEXT("M_PersonSkin"), MSM_SubsurfaceProfile, BLEND_Opaque, false, true, true, 0.333f, Sss);
	UMaterial* MOutfit = MakeMaster(TEXT("M_PersonOutfit"), MSM_DefaultLit, BLEND_Opaque, true, true, true, 0.333f, nullptr);
	UMaterial* MMasked = MakeMaster(TEXT("M_PersonOutfitMasked"), MSM_DefaultLit, BLEND_Masked, true, true, true, 0.5f, nullptr);
	UMaterial* MCard = MakeMaster(TEXT("M_PersonCard"), MSM_DefaultLit, BLEND_Masked, true, false, false, 0.35f, nullptr);
	UMaterial* MEye = MakeMaster(TEXT("M_PersonEye"), MSM_DefaultLit, BLEND_Opaque, false, false, false, 0.333f, nullptr);
	if (!MSkin || !MOutfit || !MMasked || !MCard || !MEye) { PLog(TEXT("! could not make the people materials")); return 0; }

	// --- 3 bodies -------------------------------------------------------------------------------------
	int32 Bodies = 0;
	for (const auto& KV : CastJson->Values)
	{
		const FString Id(*KV.Key);
		const FString BDir = PeopleRoot / Id;
		if (UEditorAssetLibrary::DoesDirectoryExist(BDir)) UEditorAssetLibrary::DeleteDirectory(BDir);
		USkeletalMesh* Mesh = Place(First<USkeletalMesh>(ImportWith(Dir / (Id + TEXT("_LOD0.fbx")), BDir, Skel, false)), BDir, Id);
		if (!Mesh) { PLog(FString::Printf(TEXT("! %s: no skeletal mesh"), *Id)); continue; }
		if (Mesh->GetSkeleton() != Skel) { PLog(FString::Printf(TEXT("! %s imported on %s, not the people skeleton"), *Id, *GetNameSafe(Mesh->GetSkeleton()))); continue; }
		Mesh->SetPhysicsAsset(nullptr);
		// LODs 1 and 2 from the bodies' own decimations (same bones, same slots)
		for (int32 Lod = 1; Lod <= 2; ++Lod)
		{
			const FString F = Dir / FString::Printf(TEXT("%s_LOD%d.fbx"), *Id, Lod);
			if (IFileManager::Get().FileExists(*F) && USkeletalMeshEditorSubsystem::ImportLOD(Mesh, Lod, F) == INDEX_NONE)
				PLog(FString::Printf(TEXT("! %s LOD%d import failed"), *Id, Lod));
		}
		// screen sizes: LOD1 from ~15 m, LOD2 from ~45 m at the game's 55-62 deg FOV (verify with people_cast / r.ForceLOD)
		const float Sizes[3] = { 1.f, 0.30f, 0.10f };
		for (int32 Lod = 0; Lod < Mesh->GetLODNum() && Lod < 3; ++Lod)
			if (FSkeletalMeshLODInfo* Info = Mesh->GetLODInfo(Lod)) Info->ScreenSize = FPerPlatformFloat(Sizes[Lod]);
		// textures and instances, by slot (<id>_skin, _eyes, _lashes, _brows, _beard, _hair, _outfit, _outfit_masked)
		const FString TexDir = Dir / TEXT("textures");
		auto Tex = [&](const FString& Name, bool bNormal, bool bLinear) -> UTexture2D*
		{
			const FString File = TexDir / (Name + TEXT(".png"));
			if (!IFileManager::Get().FileExists(*File)) return nullptr;
			UTexture2D* T = ImportTexture(File, BDir / TEXT("Textures"), TEXT("T_") + Name, bNormal, bLinear);
			// the bodies bake OpenGL normals (green up): UE wants DirectX
			if (T && bNormal && !T->bFlipGreenChannel) { T->bFlipGreenChannel = true; T->PostEditChange(); UEditorAssetLibrary::SaveLoadedAsset(T, false); }
			return T;
		};
		int32 Dressed = 0;
		for (FSkeletalMaterial& SM : Mesh->GetMaterials())
		{
			const FString Slot = SM.MaterialSlotName.ToString();
			const FString Part = Slot.StartsWith(Id + TEXT("_")) ? Slot.RightChop(Id.Len() + 1) : Slot;
			UMaterial* Parent = nullptr;
			FString Set;
			if (Part == TEXT("skin")) { Parent = MSkin; Set = TEXT("skin"); }
			else if (Part == TEXT("outfit")) { Parent = MOutfit; Set = TEXT("outfit"); }
			else if (Part == TEXT("outfit_masked")) { Parent = MMasked; Set = TEXT("outfit"); }
			else if (Part == TEXT("eyes")) { Parent = MEye; Set = TEXT("eyes"); }
			else if (Part == TEXT("hair") || Part == TEXT("beard") || Part == TEXT("brows") || Part == TEXT("lashes")) { Parent = MCard; Set = Part; }
			if (!Parent) { PLog(FString::Printf(TEXT("  %s: slot %s has no master"), *Id, *Slot)); continue; }
			UMaterialInstanceConstant* MI = MakeInstance(Parent, BDir, TEXT("MI_") + Slot);
			if (!MI) continue;
			const bool bPbr = Set == TEXT("skin") || Set == TEXT("outfit");
			if (UTexture2D* C = Tex(bPbr ? FString::Printf(TEXT("%s_%s_BaseColor"), *Id, *Set) : FString::Printf(TEXT("%s_%s"), *Id, *Set), false, false))
				UMaterialEditingLibrary::SetMaterialInstanceTextureParameterValue(MI, TEXT("BaseColor"), C);
			if (bPbr)
			{
				if (UTexture2D* O = Tex(FString::Printf(TEXT("%s_%s_ORM"), *Id, *Set), false, true)) UMaterialEditingLibrary::SetMaterialInstanceTextureParameterValue(MI, TEXT("ORM"), O);
				if (UTexture2D* N = Tex(FString::Printf(TEXT("%s_%s_Normal"), *Id, *Set), true, false)) UMaterialEditingLibrary::SetMaterialInstanceTextureParameterValue(MI, TEXT("Normal"), N);
			}
			if (Set == TEXT("eyes")) UMaterialEditingLibrary::SetMaterialInstanceScalarParameterValue(MI, TEXT("Roughness"), 0.12f);
			if (Set != TEXT("skin") && Set != TEXT("outfit") && Set != TEXT("eyes")) UMaterialEditingLibrary::SetMaterialInstanceScalarParameterValue(MI, TEXT("Roughness"), 0.55f);
			UMaterialEditingLibrary::UpdateMaterialInstance(MI);
			UEditorAssetLibrary::SaveLoadedAsset(MI, false);
			SM.MaterialInterface = MI;
			++Dressed;
		}
		Mesh->PostEditChange();
		Mesh->MarkPackageDirty();
		UEditorAssetLibrary::SaveLoadedAsset(Mesh, false);
		UEditorAssetLibrary::SaveDirectory(BDir, false, true);
		PLog(FString::Printf(TEXT("body %s: %d LODs, %d of %d slots dressed"), *Id, Mesh->GetLODNum(), Dressed, Mesh->GetMaterials().Num()));
		++Bodies;
	}

	// --- 4 clips --------------------------------------------------------------------------------------
	int32 Clips = 0, Failed = 0;
	const TSharedPtr<FJsonObject>* CO = nullptr;
	if (Rt->TryGetObjectField(TEXT("clips"), CO))
		for (const auto& KV : (*CO)->Values)
		{
			const FString Asset = KV.Value->AsObject()->GetStringField(TEXT("asset"));   // A_walk
			const FString File = Dir / TEXT("Anims") / (Asset + TEXT(".fbx"));
			UAnimSequence* Seq = Place(First<UAnimSequence>(ImportWith(File, PeopleRoot / TEXT("Anims"), Skel, true)), PeopleRoot / TEXT("Anims"), Asset);
			if (!Seq || Seq->GetSkeleton() != Skel) { ++Failed; PLog(FString::Printf(TEXT("! clip %s did not import onto the skeleton"), *Asset)); continue; }
			// root motion is never extracted (the hunt record moves the actor); the proxy holds or carries the root
			Seq->bEnableRootMotion = false;
			Seq->bForceRootLock = false;
			Seq->Interpolation = EAnimInterpolationType::Linear;
			Seq->PostEditChange();
			UEditorAssetLibrary::SaveLoadedAsset(Seq, false);
			++Clips;
		}
	UEditorAssetLibrary::SaveDirectory(PeopleRoot, false, true);
	CopyPeopleData();
	PLog(FString::Printf(TEXT("done: %d bodies, %d clips (%d failed) in %.0f s"), Bodies, Clips, Failed, FPlatformTime::Seconds() - T0));
	return Bodies > 0 && Clips > 0 ? Bodies + Clips : 0;
}

// =================================================================================================
// M6a (IMPL_M6 §3.4): the elkhound. One skinned quadruped built from scratch (Tools/Hound/build_hound.py), on its
// own skeleton; the game poses it procedurally (ADragonHound, a poseable mesh), so no clips. Its one slot
// ("elkhound_outfit") wears M_PersonOutfit (BaseColor x Tint, ORM, Normal, Wetness): the coat tints the three dogs.
//   Data/Hound/SK_Elkhound_LOD0.fbx (+LOD1)  -> /Game/Hunt/Hound/SK_Elkhound
//   Data/Hound/T_Elkhound_{BaseColor,ORM,Normal}.png -> /Game/Hunt/Hound/Textures
// Run: Tools/mini.sh hound-assets, then Tools/mini.sh builder hound -HoundOnly (needs the people's materials).

int32 FDragonArchipelagoBuilder::ImportHound()
{
	const FString Dir = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Hound"));
	const FString Lod0 = Dir / TEXT("SK_Elkhound_LOD0.fbx");
	if (!IFileManager::Get().FileExists(*Lod0)) { PLog(TEXT("[Hound] no Data/Hound/SK_Elkhound_LOD0.fbx (Tools/Hound/build_hound.py; Tools/mini.sh hound-assets): no hounds")); return 0; }
	UMaterial* Outfit = LoadObject<UMaterial>(nullptr, TEXT("/Game/People/Materials/M_PersonOutfit.M_PersonOutfit"));
	if (!Outfit) { PLog(TEXT("[Hound] ! /Game/People/Materials/M_PersonOutfit missing: run -PeopleOnly first")); return 0; }
	const double T0 = FPlatformTime::Seconds();
	const FString HDir = TEXT("/Game/Hunt/Hound");
	if (UEditorAssetLibrary::DoesDirectoryExist(HDir)) UEditorAssetLibrary::DeleteDirectory(HDir);
	USkeletalMesh* Mesh = Place(First<USkeletalMesh>(ImportWith(Lod0, HDir, nullptr, false)), HDir, TEXT("SK_Elkhound"));
	if (!Mesh || !Mesh->GetSkeleton()) { PLog(TEXT("[Hound] ! SK_Elkhound_LOD0.fbx gave no skeletal mesh")); return 0; }
	Mesh->SetPhysicsAsset(nullptr);
	const FString L1 = Dir / TEXT("SK_Elkhound_LOD1.fbx");
	if (IFileManager::Get().FileExists(*L1) && USkeletalMeshEditorSubsystem::ImportLOD(Mesh, 1, L1) == INDEX_NONE) PLog(TEXT("[Hound] ! LOD1 import failed"));
	const float Sizes[2] = { 1.f, 0.12f };
	for (int32 Lod = 0; Lod < Mesh->GetLODNum() && Lod < 2; ++Lod)
		if (FSkeletalMeshLODInfo* Info = Mesh->GetLODInfo(Lod)) Info->ScreenSize = FPerPlatformFloat(Sizes[Lod]);
	auto Tex = [&](const TCHAR* Name, bool bNormal, bool bLinear) -> UTexture2D*
	{
		const FString File = Dir / (FString(Name) + TEXT(".png"));
		if (!IFileManager::Get().FileExists(*File)) return nullptr;
		UTexture2D* T = ImportTexture(File, HDir / TEXT("Textures"), Name, bNormal, bLinear);
		if (T && bNormal && !T->bFlipGreenChannel) { T->bFlipGreenChannel = true; T->PostEditChange(); UEditorAssetLibrary::SaveLoadedAsset(T, false); }
		return T;
	};
	UMaterialInstanceConstant* MI = MakeInstance(Outfit, HDir, TEXT("MI_Elkhound_Coat"));
	if (MI)
	{
		if (UTexture2D* C = Tex(TEXT("T_Elkhound_BaseColor"), false, false)) UMaterialEditingLibrary::SetMaterialInstanceTextureParameterValue(MI, TEXT("BaseColor"), C);
		if (UTexture2D* O = Tex(TEXT("T_Elkhound_ORM"), false, true)) UMaterialEditingLibrary::SetMaterialInstanceTextureParameterValue(MI, TEXT("ORM"), O);
		if (UTexture2D* N = Tex(TEXT("T_Elkhound_Normal"), true, false)) UMaterialEditingLibrary::SetMaterialInstanceTextureParameterValue(MI, TEXT("Normal"), N);
		UMaterialEditingLibrary::UpdateMaterialInstance(MI);
		UEditorAssetLibrary::SaveLoadedAsset(MI, false);
		for (FSkeletalMaterial& SM : Mesh->GetMaterials()) SM.MaterialInterface = MI;
	}
	Mesh->PostEditChange();
	Mesh->MarkPackageDirty();
	UEditorAssetLibrary::SaveLoadedAsset(Mesh, false);
	UEditorAssetLibrary::SaveLoadedAsset(Mesh->GetSkeleton(), false);
	UEditorAssetLibrary::SaveDirectory(HDir, false, true);
	PLog(FString::Printf(TEXT("[Hound] SK_Elkhound: %d bones, %d LODs, %d slots, coat %s, in %.0f s"), Mesh->GetRefSkeleton().GetNum(), Mesh->GetLODNum(),
		Mesh->GetMaterials().Num(), MI ? TEXT("dressed") : TEXT("MISSING"), FPlatformTime::Seconds() - T0));
	return 1;
}

// M6b (IMPL_M6 §12): the gyrfalcon. One skinned bird built from scratch (Tools/Falcon/build_falcon.py), on its own skeleton,
// modelled wings spread; the game poses it procedurally (ADragonFalcon). Its slot ("gyrfalcon_outfit") wears M_PersonOutfit.
//   Data/Falcon/SK_Gyrfalcon_LOD0.fbx (+LOD1)  -> /Game/Hunt/Falcon/SK_Gyrfalcon
//   Data/Falcon/T_Gyrfalcon_{BaseColor,ORM,Normal}.png -> /Game/Hunt/Falcon/Textures
// The perched bird (Data/Hunt/gyrfalcon_perched.glb) comes in with the hunt kit (-HuntOnly).

int32 FDragonArchipelagoBuilder::ImportFalcon()
{
	const FString Dir = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Falcon"));
	const FString Lod0 = Dir / TEXT("SK_Gyrfalcon_LOD0.fbx");
	if (!IFileManager::Get().FileExists(*Lod0)) { PLog(TEXT("[Falcon] no Data/Falcon/SK_Gyrfalcon_LOD0.fbx (Tools/Falcon/build_falcon.py; Tools/mini.sh hound-assets): no falcons")); return 0; }
	UMaterial* Outfit = LoadObject<UMaterial>(nullptr, TEXT("/Game/People/Materials/M_PersonOutfit.M_PersonOutfit"));
	if (!Outfit) { PLog(TEXT("[Falcon] ! /Game/People/Materials/M_PersonOutfit missing: run -PeopleOnly first")); return 0; }
	const double T0 = FPlatformTime::Seconds();
	const FString FDir = TEXT("/Game/Hunt/Falcon");
	if (UEditorAssetLibrary::DoesDirectoryExist(FDir)) UEditorAssetLibrary::DeleteDirectory(FDir);
	USkeletalMesh* Mesh = Place(First<USkeletalMesh>(ImportWith(Lod0, FDir, nullptr, false)), FDir, TEXT("SK_Gyrfalcon"));
	if (!Mesh || !Mesh->GetSkeleton()) { PLog(TEXT("[Falcon] ! SK_Gyrfalcon_LOD0.fbx gave no skeletal mesh")); return 0; }
	Mesh->SetPhysicsAsset(nullptr);
	const FString L1 = Dir / TEXT("SK_Gyrfalcon_LOD1.fbx");
	if (IFileManager::Get().FileExists(*L1) && USkeletalMeshEditorSubsystem::ImportLOD(Mesh, 1, L1) == INDEX_NONE) PLog(TEXT("[Falcon] ! LOD1 import failed"));
	const float Sizes[2] = { 1.f, 0.08f };
	for (int32 Lod = 0; Lod < Mesh->GetLODNum() && Lod < 2; ++Lod)
		if (FSkeletalMeshLODInfo* Info = Mesh->GetLODInfo(Lod)) Info->ScreenSize = FPerPlatformFloat(Sizes[Lod]);
	auto Tex = [&](const TCHAR* Name, bool bNormal, bool bLinear) -> UTexture2D*
	{
		const FString File = Dir / (FString(Name) + TEXT(".png"));
		if (!IFileManager::Get().FileExists(*File)) return nullptr;
		UTexture2D* T = ImportTexture(File, FDir / TEXT("Textures"), Name, bNormal, bLinear);
		if (T && bNormal && !T->bFlipGreenChannel) { T->bFlipGreenChannel = true; T->PostEditChange(); UEditorAssetLibrary::SaveLoadedAsset(T, false); }
		return T;
	};
	UMaterialInstanceConstant* MI = MakeInstance(Outfit, FDir, TEXT("MI_Gyrfalcon_Plumage"));
	if (MI)
	{
		if (UTexture2D* C = Tex(TEXT("T_Gyrfalcon_BaseColor"), false, false)) UMaterialEditingLibrary::SetMaterialInstanceTextureParameterValue(MI, TEXT("BaseColor"), C);
		if (UTexture2D* O = Tex(TEXT("T_Gyrfalcon_ORM"), false, true)) UMaterialEditingLibrary::SetMaterialInstanceTextureParameterValue(MI, TEXT("ORM"), O);
		if (UTexture2D* N = Tex(TEXT("T_Gyrfalcon_Normal"), true, false)) UMaterialEditingLibrary::SetMaterialInstanceTextureParameterValue(MI, TEXT("Normal"), N);
		UMaterialEditingLibrary::UpdateMaterialInstance(MI);
		UEditorAssetLibrary::SaveLoadedAsset(MI, false);
		for (FSkeletalMaterial& SM : Mesh->GetMaterials()) SM.MaterialInterface = MI;
	}
	Mesh->PostEditChange();
	Mesh->MarkPackageDirty();
	UEditorAssetLibrary::SaveLoadedAsset(Mesh, false);
	UEditorAssetLibrary::SaveLoadedAsset(Mesh->GetSkeleton(), false);
	UEditorAssetLibrary::SaveDirectory(FDir, false, true);
	PLog(FString::Printf(TEXT("[Falcon] SK_Gyrfalcon: %d bones, %d LODs, %d slots, plumage %s, in %.0f s"), Mesh->GetRefSkeleton().GetNum(), Mesh->GetLODNum(),
		Mesh->GetMaterials().Num(), MI ? TEXT("dressed") : TEXT("MISSING"), FPlatformTime::Seconds() - T0));
	return 1;
}
