#include "DragonPeopleLibrary.h"
#include "DragonFlight.h"
#include "Animation/AnimSequence.h"
#include "Animation/Skeleton.h"
#include "AnimationRuntime.h"
#include "Dom/JsonObject.h"
#include "Engine/SkeletalMesh.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ReferenceSkeleton.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include <initializer_list>
#include "HAL/PlatformTime.h"

// The skeletal people's table (IMPL_People2 §3). Parsing is plain FJsonObject walking; everything heavy
// (78 sequences, 9 meshes) loads once at world start. See DragonPeopleLibrary.h.

namespace
{
	const TCHAR* const PeopleJson = TEXT("people_runtime.json");

	FString PeopleJsonPath()
	{
		// Dev first: Data/People (make_people_runtime.py writes it there, mini.sh sync copies it), so a
		// regenerated table is read without re-running the builder (IMPL_People2 §10.5). A package has no
		// Data/: Content/WorldData/People (the builder copies it; staged NonUFS with WorldData). The same
		// order as DragonHuntData.cpp (Data/World/Hunt.json, then WorldData).
		const FString Dev = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/People") / PeopleJson);
		if (IFileManager::Get().FileExists(*Dev)) return Dev;
		return FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("WorldData/People") / PeopleJson);
	}

	float Num(const TSharedPtr<FJsonObject>& O, const TCHAR* K, float Def = 0.f)
	{
		double V = Def;
		return O.IsValid() && O->TryGetNumberField(K, V) ? (float)V : Def;
	}

	FVector Vec3(const TArray<TSharedPtr<FJsonValue>>& A)
	{
		return A.Num() >= 3 ? FVector(A[0]->AsNumber(), A[1]->AsNumber(), A[2]->AsNumber()) : FVector::ZeroVector;
	}

	/** A Blender 4x4 (rows, column-vector convention) into an FMatrix holding the same rows (NOT UE's
	 *  row-vector convention: only read through Row/Col helpers below). */
	bool Mat4(const TArray<TSharedPtr<FJsonValue>>* Rows, FMatrix& Out)
	{
		if (!Rows || Rows->Num() < 3) return false;
		Out = FMatrix::Identity;
		for (int32 r = 0; r < 4 && r < Rows->Num(); ++r)
		{
			const TArray<TSharedPtr<FJsonValue>>& Row = (*Rows)[r]->AsArray();
			for (int32 c = 0; c < 4 && c < Row.Num(); ++c) Out.M[r][c] = Row[c]->AsNumber();
		}
		return true;
	}

	TArray<FPeopleSpan> Spans(const TArray<TSharedPtr<FJsonValue>>& A)
	{
		TArray<FPeopleSpan> Out;
		for (const TSharedPtr<FJsonValue>& V : A)
		{
			const TArray<TSharedPtr<FJsonValue>>& P = V->AsArray();
			if (P.Num() >= 2) Out.Add({ (float)P[0]->AsNumber(), (float)P[1]->AsNumber() });
		}
		return Out;
	}

	FVector AxisOf(const FString& S)
	{
		const float Sign = S.StartsWith(TEXT("-")) ? -1.f : 1.f;
		if (S.EndsWith(TEXT("X"))) return FVector(Sign, 0, 0);
		if (S.EndsWith(TEXT("Y"))) return FVector(0, Sign, 0);
		return FVector(0, 0, Sign);
	}

	/** The rotation taking A1 -> B1 and A2 -> B2 (orthonormal pairs), as a proper rotation (a reflected
	 *  target keeps the two named axes and mirrors the third: the props are symmetric about it). */
	FQuat RotBetweenFrames(const FVector& A1, const FVector& A2, const FVector& B1, const FVector& B2)
	{
		const FVector A3 = FVector::CrossProduct(A1, A2), B3 = FVector::CrossProduct(B1, B2);
		// R = B * A^T, column convention; as UE rows (row-vector convention) the images of the basis vectors.
		FVector Img[3];
		for (int32 k = 0; k < 3; ++k)
		{
			const FVector E(k == 0, k == 1, k == 2);
			Img[k] = B1 * FVector::DotProduct(A1, E) + B2 * FVector::DotProduct(A2, E) + B3 * FVector::DotProduct(A3, E);
		}
		return FQuat(FMatrix(Img[0], Img[1], Img[2], FVector::ZeroVector));
	}
}

// =================================================================================================
// small accessors
// =================================================================================================

float FPeopleClipProp::WeightAt(float T, float Fps) const
{
	if (IkWeight.Num() == 0) return 0.f;
	if (IkWeight.Num() == 1) return IkWeight[0];
	const float X = FMath::Clamp(T * Fps, 0.f, (float)(IkWeight.Num() - 1));
	const int32 I = FMath::FloorToInt(X);
	const int32 J = FMath::Min(I + 1, IkWeight.Num() - 1);
	return FMath::Lerp(IkWeight[I], IkWeight[J], X - I);
}

bool FPeopleClipProp::AttachedAt(float T) const
{
	if (Attached.Num() == 0) return true;
	for (const FPeopleSpan& S : Attached) if (T >= S.A - 1e-3f && T <= S.B + 1e-3f) return true;
	return false;
}

float FPeopleClip::EventT(FName Event, float Default) const
{
	for (const FEvent& E : Events) if (E.Name == Event) return E.T;
	return Default;
}

const FPeopleClipProp* FPeopleClip::PropFor(int32 Hand) const
{
	for (const FPeopleClipProp& P : Props) if (P.Hand == Hand) return &P;
	return nullptr;
}

FDragonPeopleLibrary& FDragonPeopleLibrary::Get()
{
	static FDragonPeopleLibrary Lib;
	return Lib;
}

USkeletalMesh* FDragonPeopleLibrary::BodyMesh(FName Id) const
{
	const TObjectPtr<USkeletalMesh>* M = Meshes.Find(Id);
	return M ? M->Get() : nullptr;
}

FName FDragonPeopleLibrary::BodyForRole(FName Role, uint32 Seed) const
{
	const TArray<FName>* L = Roles.Find(Role);
	if (!L || L->Num() == 0) return NAME_None;
	// Weighted to the first body (the role's own): crew 2:1 smoke-man : watch-body.
	DragonPeopleLogic::FRng R(Seed * 2654435761u + 17u);
	const float U = R.U();
	const int32 N = L->Num();
	const int32 I = N == 1 ? 0 : (U < 0.62f ? 0 : 1 + FMath::Min(N - 2, (int32)((U - 0.62f) / 0.38f * (N - 1))));
	const FName Id = (*L)[I];
	return Meshes.Contains(Id) ? Id : (*L)[0];
}

const FPeopleClipProp* FDragonPeopleLibrary::PropDefault(FName Id) const
{
	const FName* C = PropDefaultClip.Find(Id);
	const FPeopleClip* Cl = C ? Clip(*C) : nullptr;
	if (!Cl) return nullptr;
	for (const FPeopleClipProp& P : Cl->Props) if (P.Id == Id) return &P;
	return nullptr;
}

FVector FDragonPeopleLibrary::AxisDir(const FVector& B) const
{
	return FVector(Axis[0][0] * B.X + Axis[0][1] * B.Y + Axis[0][2] * B.Z,
		Axis[1][0] * B.X + Axis[1][1] * B.Y + Axis[1][2] * B.Z,
		Axis[2][0] * B.X + Axis[2][1] * B.Y + Axis[2][2] * B.Z);
}

FQuat FDragonPeopleLibrary::AxisRot(const FQuat& Bq) const
{
	// R_ue = A R_b A^T (A orthonormal, possibly a reflection: the conjugate is still a proper rotation).
	// Built from the images of UE's basis vectors; A^T e_k is row k of A.
	FVector Img[3];
	for (int32 k = 0; k < 3; ++k)
	{
		const FVector Bk(Axis[k][0], Axis[k][1], Axis[k][2]);
		Img[k] = AxisDir(Bq.RotateVector(Bk));
	}
	FQuat Q(FMatrix(Img[0], Img[1], Img[2], FVector::ZeroVector));
	Q.Normalize();
	return Q;
}

void FDragonPeopleLibrary::AddReferencedObjects(FReferenceCollector& Collector)
{
	Collector.AddReferencedObjects(Sequences);
	Collector.AddReferencedObjects(Meshes);
	Collector.AddReferencedObject(Skeleton);
}

// =================================================================================================
// loading
// =================================================================================================

bool FDragonPeopleLibrary::LoadDataOnly(const FString& JsonPath)
{
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *JsonPath)) return false;
	if (!ParseJson(Text)) return false;
	ConvertTracks();   // with the default (x, -y, z) axes
	return true;
}

bool FDragonPeopleLibrary::Load()
{
	if (bTried) return bReady;
	bTried = true;
	const double T0 = FPlatformTime::Seconds();
	const FString Path = PeopleJsonPath();
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *Path))
	{
		UE_LOG(LogDragon, Log, TEXT("[People] no %s: people stay on the rigid stand-in bodies"), *Path);
		return false;
	}
	if (!ParseJson(Text))
	{
		UE_LOG(LogDragon, Error, TEXT("[People] %s did not parse: rigid bodies"), *Path);
		return false;
	}
	if (!LoadAssets()) return false;
	ConvertTracks();
	bReady = true;
	UE_LOG(LogDragon, Display, TEXT("[People] ready: %d clips, %d bodies, skeleton %s (%.0f ms)"), Clips.Num(), Meshes.Num(),
		*GetNameSafe(Skeleton), (FPlatformTime::Seconds() - T0) * 1000.0);
	return true;
}

bool FDragonPeopleLibrary::ParseJson(const FString& Text)
{
	TSharedPtr<FJsonObject> J;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J.IsValid()) return false;

	// Idempotent: every container is rebuilt (a test's Lib() can parse twice: Load(), then LoadDataOnly).
	RestHeadsM.Reset();
	for (FSocketDef& So : Sockets) So = FSocketDef{ NAME_None, FMatrix::Identity };
	Clips.Reset();
	ClipIndex.Reset();
	RawProps.Reset();
	StateMap.Reset();
	VariantMap.Reset();
	GaitsM.Reset();
	GaitsF.Reset();
	Bodies.Reset();
	Roles.Reset();
	RawPropMeshes.Reset();
	PropMeshes.Reset();
	PropDefaultClip.Reset();
	KnockSegs.Reset();
	FidgetsM.Reset();
	FidgetsF.Reset();

	// --- skeleton rest heads and sockets ---
	if (const TSharedPtr<FJsonObject>* Sk; J->TryGetObjectField(TEXT("skeleton"), Sk))
		if (const TSharedPtr<FJsonObject>* Heads; (*Sk)->TryGetObjectField(TEXT("rest_heads_m"), Heads))
			for (const auto& KV : (*Heads)->Values) RestHeadsM.Add(FName(*KV.Key), Vec3(KV.Value->AsArray()));
	if (const TSharedPtr<FJsonObject>* So; J->TryGetObjectField(TEXT("sockets"), So))
		for (int32 H = 0; H < 2; ++H)
			if (const TSharedPtr<FJsonObject>* S; (*So)->TryGetObjectField(H == 0 ? TEXT("hand_l_prop") : TEXT("hand_r_prop"), S))
			{
				Sockets[H].Bone = FName(*(*S)->GetStringField(TEXT("bone")));
				const TArray<TSharedPtr<FJsonValue>>* M = nullptr;
				(*S)->TryGetArrayField(TEXT("rest_armature_m"), M);
				Mat4(M, Sockets[H].RestArmature);
			}

	// --- clips ---
	const TSharedPtr<FJsonObject>* CO = nullptr;
	if (!J->TryGetObjectField(TEXT("clips"), CO)) return false;
	Clips.Reset();
	ClipIndex.Reset();
	RawProps.Reset();
	for (const auto& KV : (*CO)->Values)
	{
		const TSharedPtr<FJsonObject> O = KV.Value->AsObject();
		FPeopleClip C;
		C.Name = FName(*KV.Key);
		C.Asset = O->GetStringField(TEXT("asset"));
		C.bLoop = O->GetBoolField(TEXT("loop"));
		C.Frames = (int32)Num(O, TEXT("frames"));
		C.Fps = Num(O, TEXT("fps"), 30.f);
		C.Seconds = Num(O, TEXT("seconds"));
		C.SpeedMps = Num(O, TEXT("speed_mps"));
		const FString R = O->GetStringField(TEXT("root"));
		C.Root = R == TEXT("linear") ? EPeopleRoot::Linear : R == TEXT("baked") ? EPeopleRoot::Baked : EPeopleRoot::None;
		const TArray<TSharedPtr<FJsonValue>>* Tr = nullptr;
		if (O->TryGetArrayField(TEXT("travel_m"), Tr) && Tr->Num() >= 2) C.TravelM = FVector2D((*Tr)[0]->AsNumber(), (*Tr)[1]->AsNumber());
		C.YawDeg = Num(O, TEXT("yaw_deg"));
		if (const TSharedPtr<FJsonObject>* Ct; O->TryGetObjectField(TEXT("contacts"), Ct))
		{
			C.Contacts[0] = Spans((*Ct)->GetArrayField(TEXT("l")));
			C.Contacts[1] = Spans((*Ct)->GetArrayField(TEXT("r")));
		}
		const TArray<TSharedPtr<FJsonValue>>* Cyc = nullptr;
		if (O->TryGetArrayField(TEXT("cycle"), Cyc))
			for (const TSharedPtr<FJsonValue>& P : *Cyc) C.CycleT.Add((float)P->AsArray()[0]->AsNumber());
		const TArray<TSharedPtr<FJsonValue>>* Ss = nullptr;
		if (O->TryGetArrayField(TEXT("step_speed_mps"), Ss))
			for (const TSharedPtr<FJsonValue>& P : *Ss) C.StepSpeed.Add(P->IsNull() ? C.SpeedMps : (float)P->AsNumber());
		FString Actor;
		if (O->TryGetStringField(TEXT("actor"), Actor)) C.Actor = FName(*Actor);
		for (const TSharedPtr<FJsonValue>& EV : O->GetArrayField(TEXT("events")))
		{
			const TSharedPtr<FJsonObject> E = EV->AsObject();
			FPeopleClip::FEvent Ev;
			Ev.Name = FName(*E->GetStringField(TEXT("name")));
			Ev.T = Num(E, TEXT("t"));
			Ev.YawDeg = Num(E, TEXT("point_yaw_deg"), Num(E, TEXT("throw_yaw_deg")));
			C.Events.Add(Ev);
		}
		if (const TSharedPtr<FJsonObject>* Ag; O->TryGetObjectField(TEXT("aim_grid"), Ag))
			for (const TSharedPtr<FJsonValue>& PV : (*Ag)->GetArrayField(TEXT("poses")))
			{
				const TSharedPtr<FJsonObject> P = PV->AsObject();
				C.AimGrid.Add({ Num(P, TEXT("t")), Num(P, TEXT("yaw_deg")), Num(P, TEXT("pitch_deg")) });
			}
		TArray<FRawProp>& Raw = RawProps.AddDefaulted_GetRef();
		for (const TSharedPtr<FJsonValue>& PV : O->GetArrayField(TEXT("props")))
		{
			const TSharedPtr<FJsonObject> P = PV->AsObject();
			FPeopleClipProp Pr;
			Pr.Id = FName(*P->GetStringField(TEXT("id")));
			Pr.Hand = P->GetStringField(TEXT("hand")) == TEXT("l") ? 0 : 1;
			Pr.Place = FName(*P->GetStringField(TEXT("place")));
			// Held at the fist: the prop follows the (blended, IK'd) hand. Free: it follows its own track.
			static const FName Whirl(TEXT("whirl")), Between(TEXT("between")), Rope(TEXT("rope")), Planted(TEXT("planted")), Hang(TEXT("hang"));
			Pr.Mode = (Pr.Place == Whirl || Pr.Place == Between || Pr.Place == Rope || Pr.Place == Planted || Pr.Place == Hang)
				? EPeoplePropPlace::Track : EPeoplePropPlace::Socket;
			Pr.GripOtherM = Num(P, TEXT("grip_other_m"), -1.f);
			const TSharedPtr<FJsonValue> W = P->TryGetField(TEXT("ik_weight"));
			if (W.IsValid() && W->Type == EJson::Array) for (const TSharedPtr<FJsonValue>& X : W->AsArray()) Pr.IkWeight.Add((float)X->AsNumber());
			else if (W.IsValid() && W->Type == EJson::Number) Pr.IkWeight.Add((float)W->AsNumber());
			Pr.Attached = Spans(P->GetArrayField(TEXT("attached_s")));
			Pr.ReleaseS = Num(P, TEXT("release_s"), -1.f);
			FRawProp RP;
			const TArray<TSharedPtr<FJsonValue>>* Rel = nullptr;
			if (P->TryGetArrayField(TEXT("rel_to_socket"), Rel)) RP.bRel = Mat4(Rel, RP.Rel);
			Pr.bHasRel = RP.bRel;
			if (const TSharedPtr<FJsonObject>* Tk; P->TryGetObjectField(TEXT("track"), Tk))
			{
				for (const TSharedPtr<FJsonValue>& X : (*Tk)->GetArrayField(TEXT("pos"))) RP.Pos.Add(Vec3(X->AsArray()));
				for (const TSharedPtr<FJsonValue>& X : (*Tk)->GetArrayField(TEXT("quat_wxyz")))
				{
					const TArray<TSharedPtr<FJsonValue>>& Q = X->AsArray();
					if (Q.Num() >= 4) RP.Rot.Add(FQuat(Q[1]->AsNumber(), Q[2]->AsNumber(), Q[3]->AsNumber(), Q[0]->AsNumber()));
				}
			}
			const TArray<TSharedPtr<FJsonValue>>* Cord = nullptr;
			if (P->TryGetArrayField(TEXT("cord_from"), Cord)) for (const TSharedPtr<FJsonValue>& X : *Cord) RP.Cord.Add(Vec3(X->AsArray()));
			if (Pr.Mode == EPeoplePropPlace::Track && RP.Pos.Num() == 0) Pr.Mode = EPeoplePropPlace::Socket;
			C.Props.Add(Pr);
			Raw.Add(MoveTemp(RP));
		}
		ClipIndex.Add(C.Name, Clips.Num());
		Clips.Add(MoveTemp(C));
	}

	// --- tables ---
	auto NameList = [](const TArray<TSharedPtr<FJsonValue>>& A) { TArray<FName> O; for (const TSharedPtr<FJsonValue>& V : A) O.Add(FName(*V->AsString())); return O; };
	if (const TSharedPtr<FJsonObject>* SM; J->TryGetObjectField(TEXT("state_map"), SM))
		for (const auto& KV : (*SM)->Values) StateMap.Add(FName(*KV.Key), NameList(KV.Value->AsArray()));
	if (const TSharedPtr<FJsonObject>* VM; J->TryGetObjectField(TEXT("variants"), VM))
		for (const auto& KV : (*VM)->Values) VariantMap.Add(FName(*KV.Key), NameList(KV.Value->AsArray()));
	if (const TSharedPtr<FJsonObject>* G; J->TryGetObjectField(TEXT("gaits"), G))
		for (int32 F = 0; F < 2; ++F)
		{
			TArray<FPeopleGait>& Out = F ? GaitsF : GaitsM;
			const TArray<TSharedPtr<FJsonValue>>* L = nullptr;
			if (!(*G)->TryGetArrayField(F ? TEXT("female") : TEXT("male"), L)) continue;
			for (const TSharedPtr<FJsonValue>& GV : *L)
			{
				const TSharedPtr<FJsonObject> GO = GV->AsObject();
				FPeopleGait Ga;
				Ga.Name = FName(*GO->GetStringField(TEXT("name")));
				for (const TSharedPtr<FJsonValue>& P : GO->GetArrayField(TEXT("points"))) Ga.Points.Add(FName(*P->AsObject()->GetStringField(TEXT("clip"))));
				Ga.UpMps = Num(GO, TEXT("up_mps"), 0.f);
				Out.Add(Ga);
			}
		}
	if (const TArray<TSharedPtr<FJsonValue>>* RW; J->TryGetArrayField(TEXT("rate_window"), RW) && RW->Num() == 2) { RateMin = (*RW)[0]->AsNumber(); RateMax = (*RW)[1]->AsNumber(); }
	if (const TArray<TSharedPtr<FJsonValue>>* WW; J->TryGetArrayField(TEXT("warp_window"), WW) && WW->Num() == 2) { WarpMin = (*WW)[0]->AsNumber(); WarpMax = (*WW)[1]->AsNumber(); }
	GaitDownK = Num(J, TEXT("gait_down_k"), 0.85f);

	if (const TSharedPtr<FJsonObject>* BO; J->TryGetObjectField(TEXT("bodies"), BO))
		for (const auto& KV : (*BO)->Values)
		{
			const TSharedPtr<FJsonObject> O = KV.Value->AsObject();
			FPeopleBody B;
			B.Id = FName(*KV.Key);
			B.MeshPath = O->GetStringField(TEXT("mesh"));
			B.HeightM = Num(O, TEXT("height_m"), 1.78f);
			B.bFemale = O->GetStringField(TEXT("set")) == TEXT("female");
			FString Fa;
			if (O->TryGetStringField(TEXT("faction"), Fa)) B.Faction = FName(*Fa);
			B.RootMotionScale = Num(O, TEXT("root_motion_scale"), 1.f);
			if (const TSharedPtr<FJsonObject>* CS; O->TryGetObjectField(TEXT("clip_speed_mps"), CS))
				for (const auto& S : (*CS)->Values) if (!S.Value->IsNull()) B.ClipSpeed.Add(FName(*S.Key), (float)S.Value->AsNumber());
			if (const TSharedPtr<FJsonObject>* RS; O->TryGetObjectField(TEXT("role_set"), RS))
				for (const auto& S : (*RS)->Values) B.RoleSet.Add(FName(*S.Key), FName(*S.Value->AsString()));
			for (const TSharedPtr<FJsonValue>& PV : O->GetArrayField(TEXT("props")))
			{
				const TSharedPtr<FJsonObject> P = PV->AsObject();
				B.Props.Add({ P->GetStringField(TEXT("hand")) == TEXT("l") ? 0 : 1, FName(*P->GetStringField(TEXT("prop"))) });
			}
			B.Materials = NameList(O->GetArrayField(TEXT("materials")));
			Bodies.Add(B.Id, B);
		}
	if (const TSharedPtr<FJsonObject>* RO; J->TryGetObjectField(TEXT("roles"), RO))
		for (const auto& KV : (*RO)->Values) Roles.Add(FName(*KV.Key), NameList(KV.Value->AsArray()));
	if (const TSharedPtr<FJsonObject>* PM; J->TryGetObjectField(TEXT("prop_meshes"), PM))
		for (const auto& KV : (*PM)->Values)
		{
			const TSharedPtr<FJsonObject> O = KV.Value->AsObject();
			FPeoplePropMesh M;
			M.Id = FName(*KV.Key);
			const FString Mesh = O->GetStringField(TEXT("mesh"));
			M.Mesh = Mesh.IsEmpty() ? NAME_None : FName(*Mesh);
			FString Prim;
			M.bCylinder = O->TryGetStringField(TEXT("primitive"), Prim) && Prim == TEXT("cylinder");
			M.LenM = Num(O, TEXT("len_m"), 1.f);
			M.RadiusM = Num(O, TEXT("radius_m"), 0.016f);
			FRawProp R;
			R.KitLong = O->GetStringField(TEXT("kit_long"));
			R.KitSide = O->GetStringField(TEXT("kit_side"));
			const float Scale = Num(O, TEXT("scale"), 1.f);
			const TArray<TSharedPtr<FJsonValue>>* Off = nullptr;
			FVector OffM = FVector::ZeroVector;
			if (O->TryGetArrayField(TEXT("mesh_offset_m"), Off)) OffM = Vec3(*Off);
			R.Pos = { OffM, FVector(Scale) };
			RawPropMeshes.Add(M.Id, R);
			PropMeshes.Add(M.Id, M);
		}
	if (const TSharedPtr<FJsonObject>* PD; J->TryGetObjectField(TEXT("prop_defaults"), PD))
		for (const auto& KV : (*PD)->Values) PropDefaultClip.Add(FName(*KV.Key), FName(*KV.Value->AsObject()->GetStringField(TEXT("clip"))));
	if (const TSharedPtr<FJsonObject>* KD; J->TryGetObjectField(TEXT("knocked_down"), KD))
		for (const TSharedPtr<FJsonValue>& SV : (*KD)->GetArrayField(TEXT("segments")))
		{
			const TSharedPtr<FJsonObject> S = SV->AsObject();
			FPeopleKnockSeg Seg;
			Seg.Clip = FName(*S->GetStringField(TEXT("clip")));
			const TArray<TSharedPtr<FJsonValue>>* Sec = nullptr;
			if (S->TryGetArrayField(TEXT("seconds"), Sec) && Sec->Num() == 2) { Seg.bHold = true; Seg.Lo = (*Sec)[0]->AsNumber(); Seg.Hi = (*Sec)[1]->AsNumber(); }
			KnockSegs.Add(Seg);
		}
	if (const TSharedPtr<FJsonObject>* FP; J->TryGetObjectField(TEXT("fidget"), FP))
	{
		FidgetsM = NameList((*FP)->GetArrayField(TEXT("male")));
		FidgetsF = NameList((*FP)->GetArrayField(TEXT("female")));
	}
	return Clips.Num() > 0 && Bodies.Num() > 0;
}

bool FDragonPeopleLibrary::LoadAssets()
{
	// Every body on the one skeleton; every clip on it too (the builder's -PeopleOnly step).
	for (const auto& KV : Bodies)
	{
		const FString& P = KV.Value.MeshPath;   // /Game/People/<id>/<id>
		const FString Name = FPaths::GetBaseFilename(P);
		USkeletalMesh* M = LoadObject<USkeletalMesh>(nullptr, *(P + TEXT(".") + Name), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!M) { UE_LOG(LogDragon, Warning, TEXT("[People] body %s not imported (%s)"), *KV.Key.ToString(), *P); continue; }
		if (!Skeleton) Skeleton = M->GetSkeleton();
		if (M->GetSkeleton() != Skeleton)
		{
			UE_LOG(LogDragon, Error, TEXT("[People] body %s is on skeleton %s, not %s: skipped"), *KV.Key.ToString(), *GetNameSafe(M->GetSkeleton()), *GetNameSafe(Skeleton));
			continue;
		}
		Meshes.Add(KV.Key, M);
	}
	if (!Skeleton || Meshes.Num() == 0)
	{
		UE_LOG(LogDragon, Log, TEXT("[People] no people meshes imported (Tools/mini.sh builder people -PeopleOnly): rigid bodies"));
		return false;
	}
	Sequences.SetNum(Clips.Num());
	int32 Missing = 0;
	for (int32 i = 0; i < Clips.Num(); ++i)
	{
		const FString P = FString::Printf(TEXT("/Game/People/Anims/%s.%s"), *Clips[i].Asset, *Clips[i].Asset);
		UAnimSequence* S = LoadObject<UAnimSequence>(nullptr, *P, nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (S && S->GetSkeleton() != Skeleton) { UE_LOG(LogDragon, Error, TEXT("[People] %s is not on the people skeleton"), *P); S = nullptr; }
		Sequences[i] = S;
		Missing += S == nullptr;
	}
	// The essentials: an idle, a walk and the knock-down (S4: a knocked man must breathe on screen).
	for (const TCHAR* Need : { TEXT("idle"), TEXT("walk"), TEXT("lie_breathe"), TEXT("get_up"), TEXT("fall_back") })
		if (!Sequence(ClipIdx(FName(Need))))
		{
			UE_LOG(LogDragon, Error, TEXT("[People] essential clip %s missing (%d of %d missing): rigid bodies"), Need, Missing, Clips.Num());
			return false;
		}
	if (Missing) UE_LOG(LogDragon, Warning, TEXT("[People] %d of %d clips not imported (their states fall back to idle)"), Missing, Clips.Num());
	return SolveAxes(Skeleton->GetReferenceSkeleton());
}

bool FDragonPeopleLibrary::SolveAxes(const FReferenceSkeleton& Ref)
{
	// M = (sum u b^T)(sum b b^T)^-1 over every bone in both: u the UE reference component-space head (cm),
	// b the Blender rest head (m). Expected: an axis permutation with signs, times 100.
	double UB[3][3] = {}, BB[3][3] = {};
	int32 N = 0;
	for (const auto& KV : RestHeadsM)
	{
		const int32 I = Ref.FindBoneIndex(KV.Key);
		if (I == INDEX_NONE) continue;
		const FVector U = FAnimationRuntime::GetComponentSpaceTransformRefPose(Ref, I).GetLocation();
		const FVector B = KV.Value;
		for (int32 r = 0; r < 3; ++r)
			for (int32 c = 0; c < 3; ++c)
			{
				UB[r][c] += U[r] * B[c];
				BB[r][c] += B[r] * B[c];
			}
		++N;
	}
	if (N < 8) { UE_LOG(LogDragon, Error, TEXT("[People] axis solve: only %d bones matched the rig spec"), N); return false; }
	FMatrix BBm(FPlane(BB[0][0], BB[0][1], BB[0][2], 0), FPlane(BB[1][0], BB[1][1], BB[1][2], 0), FPlane(BB[2][0], BB[2][1], BB[2][2], 0), FPlane(0, 0, 0, 1));
	const FMatrix Inv = BBm.Inverse();
	double Mx[3][3];
	for (int32 r = 0; r < 3; ++r)
		for (int32 c = 0; c < 3; ++c)
			Mx[r][c] = UB[r][0] * Inv.M[0][c] + UB[r][1] * Inv.M[1][c] + UB[r][2] * Inv.M[2][c];
	// Snap to a signed permutation (the FBX/Interchange conventions only ever permute and flip axes).
	bool bClean = true;
	for (int32 r = 0; r < 3; ++r)
		for (int32 c = 0; c < 3; ++c)
		{
			const double V = Mx[r][c] / 100.0;
			const double S = FMath::RoundToDouble(V);
			if (FMath::Abs(V - S) > 0.08) bClean = false;
			Axis[r][c] = FMath::Clamp(S, -1.0, 1.0);
		}
	double Res = 0.0;
	for (const auto& KV : RestHeadsM)
	{
		const int32 I = Ref.FindBoneIndex(KV.Key);
		if (I == INDEX_NONE) continue;
		Res = FMath::Max(Res, (FAnimationRuntime::GetComponentSpaceTransformRefPose(Ref, I).GetLocation() - AxisPos(KV.Value)).Size());
	}
	UE_LOG(LogDragon, Display, TEXT("[People] axes: ue = [%+.0f %+.0f %+.0f | %+.0f %+.0f %+.0f | %+.0f %+.0f %+.0f] * blender * 100, max residual %.1f cm over %d bones%s"),
		Axis[0][0], Axis[0][1], Axis[0][2], Axis[1][0], Axis[1][1], Axis[1][2], Axis[2][0], Axis[2][1], Axis[2][2], Res, N,
		(bClean && Res < 2.0) ? TEXT("") : TEXT(" -- NOT a clean axis map: check the FBX export axes (IMPL_People2 §4.4)"));
	if (!bClean || Res > 5.0) return false;

	// The hand sockets relative to their hand bones, from the reference pose (convention-free: the
	// socket's armature-space rest and the hand's reference component-space transform).
	for (int32 H = 0; H < 2; ++H)
	{
		const int32 I = Ref.FindBoneIndex(Sockets[H].Bone.IsNone() ? HandBone(H) : Sockets[H].Bone);
		if (I == INDEX_NONE) continue;
		// Conjugated like every other Blender frame (BlenderXf): a prop-local Blender vector v is A v in UE,
		// so the axis map's possible reflection never makes an improper rotation.
		const FTransform SocketCS = BlenderXf(Sockets[H].RestArmature);
		SocketRelToHand[H] = SocketCS.GetRelativeTransform(FAnimationRuntime::GetComponentSpaceTransformRefPose(Ref, I));
	}
	return true;
}

FTransform FDragonPeopleLibrary::BlenderXf(const FMatrix& M) const
{
	// A Blender 4x4 (rows as written, column-vector convention): R_ue = A R A^T, t_ue = A t (cm). Built from
	// the images of UE's basis vectors: e_k -> A^T e_k (row k of A) -> R -> A.
	FVector Img[3];
	for (int32 k = 0; k < 3; ++k)
	{
		const FVector Bk(Axis[k][0], Axis[k][1], Axis[k][2]);
		const FVector RB(M.M[0][0] * Bk.X + M.M[0][1] * Bk.Y + M.M[0][2] * Bk.Z,
			M.M[1][0] * Bk.X + M.M[1][1] * Bk.Y + M.M[1][2] * Bk.Z,
			M.M[2][0] * Bk.X + M.M[2][1] * Bk.Y + M.M[2][2] * Bk.Z);
		Img[k] = AxisDir(RB);
	}
	FQuat Q(FMatrix(Img[0], Img[1], Img[2], FVector::ZeroVector));
	Q.Normalize();
	return FTransform(Q, AxisPos(FVector(M.M[0][3], M.M[1][3], M.M[2][3])));
}

void FDragonPeopleLibrary::ConvertTracks()
{
	auto Xf = [this](const FMatrix& M) { return BlenderXf(M); };
	for (int32 c = 0; c < Clips.Num() && c < RawProps.Num(); ++c)
	{
		FPeopleClip& C = Clips[c];
		for (int32 p = 0; p < C.Props.Num() && p < RawProps[c].Num(); ++p)
		{
			const FRawProp& R = RawProps[c][p];
			FPeopleClipProp& P = C.Props[p];
			if (R.bRel) P.RelToSocket = Xf(R.Rel);
			P.Track.SetNum(R.Pos.Num());
			for (int32 i = 0; i < R.Pos.Num(); ++i)
				P.Track[i] = FTransform(R.Rot.IsValidIndex(i) ? AxisRot(R.Rot[i]) : FQuat::Identity, AxisPos(R.Pos[i]));
			P.CordFrom.SetNum(R.Cord.Num());
			for (int32 i = 0; i < R.Cord.Num(); ++i) P.CordFrom[i] = AxisPos(R.Cord[i]);
		}
		// A baked one-shot's end delta: the travel and the turn on the root, in component space.
		if (C.Root == EPeopleRoot::Baked)
			C.EndRootDeltaCS = FTransform(AxisRot(FQuat(FVector(0, 0, 1), FMath::DegreesToRadians(C.YawDeg))),
				AxisPos(FVector(C.TravelM.X, C.TravelM.Y, 0.0)));
	}
	// Prop meshes: the kit's long and side axes onto the prop frame's +X and +Z (in UE, A applied).
	for (auto& KV : PropMeshes)
	{
		const FRawProp* R = RawPropMeshes.Find(KV.Key);
		if (!R) continue;
		const FQuat Q = RotBetweenFrames(AxisOf(R->KitLong), AxisOf(R->KitSide), AxisDir(FVector(1, 0, 0)), AxisDir(FVector(0, 0, 1)));
		const float S = R->Pos.Num() > 1 ? R->Pos[1].X : 1.f;
		KV.Value.MeshToProp = FTransform(Q, R->Pos.Num() ? AxisPos(R->Pos[0]) : FVector::ZeroVector, FVector(S));
	}
}

// =================================================================================================
// DragonPeopleLogic (Tools/People/people_logic.py)
// =================================================================================================

namespace DragonPeopleLogic
{
	float PhaseToTime(const FPeopleClip& C, double S)
	{
		const int32 N = C.CycleT.Num();
		if (N < 2 || C.Seconds <= 0.f) return 0.f;
		double s = FMath::Fmod(S, (double)N);
		if (s < 0.0) s += N;
		const int32 I = FMath::Min(N - 1, (int32)FMath::FloorToDouble(s));
		const double F = s - I;
		const double T0 = C.CycleT[I];
		const double T1 = I + 1 < N ? C.CycleT[I + 1] : C.CycleT[0] + C.Seconds;
		double T = FMath::Fmod(T0 + (T1 - T0) * F, (double)C.Seconds);
		if (T < 0.0) T += C.Seconds;
		return (float)T;
	}

	double TimeToPhase(const FPeopleClip& C, float T)
	{
		const int32 N = C.CycleT.Num();
		if (N < 2 || C.Seconds <= 0.f) return 0.0;
		double t = FMath::Fmod((double)T, (double)C.Seconds);
		if (t < 0.0) t += C.Seconds;
		for (int32 i = 0; i < N; ++i)
		{
			const double T0 = C.CycleT[i];
			const double T1 = i + 1 < N ? C.CycleT[i + 1] : C.CycleT[0] + C.Seconds;
			const double tt = t >= T0 ? t : t + C.Seconds;
			if (tt >= T0 && tt < T1) return i + (tt - T0) / FMath::Max(1e-6, T1 - T0);
		}
		return 0.0;
	}

	float Contact(const FPeopleClip& C, int32 Side, float T)
	{
		for (const FPeopleSpan& S : C.Contacts[Side & 1]) if (T >= S.A - 1e-4f && T <= S.B + 1e-4f) return 1.f;
		return 0.f;
	}

	float ClipSpeed(const FPeopleBody& B, FName Clip)
	{
		if (const float* V = B.ClipSpeed.Find(Clip)) if (*V > 0.f) return *V;
		const FPeopleClip* C = FDragonPeopleLibrary::Get().Clip(Clip);
		return C ? C->SpeedMps * B.RootMotionScale : 1.4f;
	}

	void GaitPoints(const FPeopleBody& B, int32 Gait, TArray<FName, TInlineAllocator<4>>& Out)
	{
		const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
		const TArray<FPeopleGait>& Gs = L.Gaits(B.bFemale);
		Out.Reset();
		if (!Gs.IsValidIndex(Gait)) return;
		const FPeopleGait& G = Gs[Gait];
		const FName* RW = B.RoleSet.Find(FName(TEXT("walk")));
		const FPeopleClip* RC = RW ? L.Clip(*RW) : nullptr;
		if (!RC) { Out.Append(G.Points); return; }
		const FString Role = RW->ToString();
		if (G.Name == FName(TEXT("walk")))
		{
			if (G.Points.Contains(*RW)) { Out.Append(G.Points); return; }
			FName VariantOf = NAME_None;
			for (const auto& KV : L.Variants()) if (KV.Value.Contains(*RW)) { VariantOf = KV.Key; break; }
			if (RC->Props.Num() > 0 || VariantOf.IsNone() || !G.Points.Contains(VariantOf)) { Out.Add(*RW); return; }
			const FString V = VariantOf.ToString();
			const FString Suffix = Role.StartsWith(V) ? Role.RightChop(V.Len()) : FString();
			for (const FName P : G.Points)
			{
				const FName Q = P == VariantOf ? *RW : (Suffix.IsEmpty() ? P : FName(*(P.ToString() + Suffix)));
				const FPeopleClip* QC = L.Clip(Q);
				if (!QC || QC->Actor != RC->Actor) { Out.Reset(); Out.Add(*RW); return; }
				Out.Add(Q);
			}
			return;
		}
		FString Suffix;
		for (const TCHAR* X : { TEXT("_b"), TEXT("_m") }) if (Role.EndsWith(X)) Suffix = X;
		for (const FName P : G.Points)
		{
			const FName Q = Suffix.IsEmpty() ? P : FName(*(P.ToString() + Suffix));
			Out.Add(L.Clip(Q) ? Q : P);
		}
	}

	int32 PickGait(const FPeopleBody& B, float V, int32 Gait)
	{
		const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
		const TArray<FPeopleGait>& Gs = L.Gaits(B.bFemale);
		if (Gs.Num() == 0 || Gs[0].Points.Num() == 0) return 0;
		const FPeopleClip* C0 = L.Clip(Gs[0].Points[0]);
		const float K = C0 && C0->SpeedMps > 0.f ? ClipSpeed(B, Gs[0].Points[0]) / C0->SpeedMps : B.RootMotionScale;
		Gait = FMath::Clamp(Gait, 0, Gs.Num() - 1);
		while (Gait + 1 < Gs.Num() && Gs[Gait].UpMps > 0.f && V > Gs[Gait].UpMps * K) ++Gait;
		while (Gait > 0 && V < Gs[Gait - 1].UpMps * K * L.GaitDownK) --Gait;
		return Gait;
	}

	FLocoBlend BlendForSpeed(const FPeopleBody& B, TConstArrayView<FName> Points, float V)
	{
		const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
		FLocoBlend Out;
		if (Points.Num() == 0) return Out;
		float Sp[4];
		const int32 N = FMath::Min(Points.Num(), 4);
		for (int32 i = 0; i < N; ++i) Sp[i] = ClipSpeed(B, Points[i]);
		float Nat;
		if (V <= Sp[0]) { Out.Clip[0] = Points[0]; Out.Num = 1; Nat = Sp[0]; }
		else if (V >= Sp[N - 1]) { Out.Clip[0] = Points[N - 1]; Out.Num = 1; Nat = Sp[N - 1]; }
		else
		{
			int32 i = 0;
			for (int32 k = 0; k < N; ++k) if (Sp[k] <= V) i = k;
			const float A = (V - Sp[i]) / FMath::Max(1e-6f, Sp[i + 1] - Sp[i]);
			Out.Clip[0] = Points[i]; Out.Weight[0] = 1.f - A;
			Out.Clip[1] = Points[i + 1]; Out.Weight[1] = A;
			Out.Num = 2;
			Nat = V;
		}
		Out.Rate = FMath::Clamp(V / FMath::Max(1e-6f, Nat), L.RateMin, L.RateMax);
		Out.Warp = FMath::Clamp(V / FMath::Max(1e-6f, Nat * Out.Rate), L.WarpMin, L.WarpMax);
		return Out;
	}

	double AdvancePhase(const FLocoBlend& Lb, double S, float Dt)
	{
		const FPeopleClip* C = FDragonPeopleLibrary::Get().Clip(Lb.Leader());
		if (!C || !C->IsCycle()) return S;
		const int32 N = C->CycleT.Num();
		const float T = PhaseToTime(*C, S) + Dt * Lb.Rate;
		const double SNew = TimeToPhase(*C, T);
		double Base = FMath::Fmod(S, (double)N);
		if (Base < 0.0) Base += N;
		double D = FMath::Fmod(SNew - Base + N, (double)N);
		if (D > N * 0.5) D = 0.0;
		return S + D;
	}

	void KnockSchedule(float KnockTotalS, float GetUpS, uint32 Seed, bool bSprawl, TArray<FKnockStep, TInlineAllocator<8>>& Out)
	{
		const FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
		Out.Reset();
		auto Len = [&L](const TCHAR* N) { const FPeopleClip* C = L.Clip(FName(N)); return C ? C->Seconds : 1.f; };
		const FName Fall(TEXT("fall_back")), Breathe(TEXT("lie_breathe")), Stir(TEXT("lie_stir")), Propped(TEXT("lie_propped")), Sink(TEXT("lie_sink")), GetUp(TEXT("get_up"));
		const float End = KnockTotalS + GetUpS;
		const float FallS = Len(TEXT("fall_back")), GuS = Len(TEXT("get_up"));
		if (bSprawl)
		{
			const float Avail = FMath::Max(0.5f, End - FallS);
			const float Rate = FMath::Clamp(GuS / Avail, 1.f, 1.6f);
			const float T0 = FMath::Max(0.f, GuS - Avail * Rate);
			Out.Add({ Fall, 0.f, FallS, 0.f, 1.f });
			Out.Add({ GetUp, FallS, End, T0, Rate });
			return;
		}
		// The holds draw in the json's order (people_logic: lie_breathe, lie_propped, lie_breathe).
		FRng R(Seed);
		TArray<float, TInlineAllocator<2>> BreatheWant;
		float PropWant = 8.f;
		for (const FPeopleKnockSeg& S : L.KnockSegments())
		{
			if (!S.bHold) continue;
			const float W = R.Range(S.Lo, S.Hi);
			if (S.Clip == Propped) PropWant = W; else BreatheWant.Add(W);
		}
		while (BreatheWant.Num() < 2) BreatheWant.Add(12.f);
		const float StirS = Len(TEXT("lie_stir")), SinkS = Len(TEXT("lie_sink"));
		const float RoomFull = End - (FallS + StirS + SinkS + GuS) - PropWant;
		const bool bSkip = KnockTotalS < 52.f || RoomFull < 8.f;
		const float Room = bSkip ? End - FallS - GuS : RoomFull;
		const float K = Room / FMath::Max(1e-6f, BreatheWant[0] + BreatheWant[1]);
		const float H0 = FMath::Max(1.f, BreatheWant[0] * K), H1 = FMath::Max(1.f, BreatheWant[1] * K);
		float T = 0.f;
		auto Put = [&Out, &T](FName C, float D) { Out.Add({ C, T, T + D, 0.f, 1.f }); T += D; };
		Put(Fall, FallS);
		if (bSkip) Put(Breathe, H0 + H1);   // one long hold (two back-to-back holds of one loop are one)
		else
		{
			Put(Breathe, H0);
			Put(Stir, StirS);
			Put(Propped, PropWant);
			Put(Sink, SinkS);
			Put(Breathe, H1);
		}
		Put(GetUp, GuS);
		// land exactly on the gameplay end: the last hold absorbs the rounding
		const float Drift = End - T;
		if (FMath::Abs(Drift) > 1e-4f && Out.Num() >= 2)
		{
			Out[Out.Num() - 2].End += Drift;
			Out.Last().Start += Drift;
			Out.Last().End += Drift;
		}
	}
}
