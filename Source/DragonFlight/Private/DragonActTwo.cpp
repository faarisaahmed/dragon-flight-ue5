#include "DragonActTwo.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonFire.h"
#include "DragonFX.h"
#include "DragonGrabComponent.h"
#include "DragonHoard.h"
#include "DragonHuntProjectiles.h"
#include "DragonHuntSfx.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntTypes.h"
#include "DragonIds.h"
#include "DragonNeedsComponent.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSettlementDirector.h"
#include "DragonSky.h"
#include "DragonStoryDirector.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/GameInstance.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonHuntDirector.h"

// Act II, Chapter VI (DragonActTwo.h; Docs/Design/IMPL_M8.md).

namespace
{
	namespace Re = DragonCore::Rescue;
	constexpr double M = 100.0;
	const FName KolId(TEXT("npc_kolbeinn"));
	const FName TokiId(TEXT("npc_toki"));
	const FName LagId(TEXT("npc_fowl_leader"));
	const FName KetillHarbour(TEXT("place_ketilshofn"));   // "his crew are Ketill men" (STORY_BIBLE §6: Ketill's harbour families)
	constexpr float KetillRegard = 6.f;
	// The fowlers' real nets (IMPL_M8 §15): a hand fleyg-net (the hunt's projectile, FDragonHuntProjectiles: it drapes a wing,
	// Bind 24, a roll sheds it) cast off the ledge with Director::LeadThrow's lead on his flight. Fair: each fowler has three
	// nets and a cooldown, only one of their nets is in the air at a time, none is cast while he is already in a net.
	constexpr double FowlRangeM = 50.0;       // a hand net's reach off a rope (HandNetSpeed 26 m/s: 55 m)
	constexpr double FowlOutM = 4.0;          // he must be out from the face (no cast into the rock)
	constexpr float FowlWindS = 0.6f;         // the swing back
	constexpr float FowlPoseS = 1.4f;         // the throw's follow-through, then braced again
	constexpr float FowlCoolS = 9.f;          // per fowler, after a cast
	constexpr float FowlGapS = 2.5f;          // between any two casts
	constexpr int32 FowlNetsEach = 3;
	constexpr double FowlAccuracy = 0.8;      // practised hands, but a 6 m net flung from a rope
	constexpr float AutoRollAfterS = 3.2f;    // autoplay: rolls the net off once the hit's 2.5 s snare is past

	bool A2_Load(const TCHAR* Name, TSharedPtr<FJsonObject>& Out)
	{
		FString Text;
		const FString Rel = FString::Printf(TEXT("Data/Sites/%s.json"), Name);
		if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectDir() / Rel))
			&& !FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("WorldData/Sites") / FString(Name) + TEXT(".json")))) return false;
		return FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Out) && Out.IsValid();
	}
	FVector A2_Vec(const TSharedPtr<FJsonObject>& O, const TCHAR* Field)
	{
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (!O.IsValid() || !O->TryGetArrayField(Field, A) || A->Num() < 2) return FVector::ZeroVector;
		return FVector((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), A->Num() > 2 ? (*A)[2]->AsNumber() : 0.0);
	}
	FVector A2_Arr(const TSharedPtr<FJsonValue>& V)
	{
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (!V.IsValid() || !V->TryGetArray(A) || A->Num() < 2) return FVector::ZeroVector;
		return FVector((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), A->Num() > 2 ? (*A)[2]->AsNumber() : 0.0);
	}
	float A2_YawTo(const FVector& From, const FVector& To) { return FMath::RadiansToDegrees(FMath::Atan2(To.Y - From.Y, To.X - From.X)); }
}

UDragonActTwoSubsystem* UDragonActTwoSubsystem::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	return World ? World->GetSubsystem<UDragonActTwoSubsystem>() : nullptr;
}

bool UDragonActTwoSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	if (!Super::ShouldCreateSubsystem(Outer)) return false;
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UDragonActTwoSubsystem::Deinitialize()
{
	RopeMeshes.Reset();
	SinkerMesh = nullptr;
	Super::Deinitialize();
}

TStatId UDragonActTwoSubsystem::GetStatId() const { RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonActTwoSubsystem, STATGROUP_Tickables); }

ADragonPawn* UDragonActTwoSubsystem::GetPawn() const
{
	APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
}

double UDragonActTwoSubsystem::GroundM(double X, double Y) const
{
	const UGameInstance* GI = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* W = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	return W ? FMath::Max(0.0, W->HeightAt(X * M, Y * M) / M) : 0.0;
}

bool UDragonActTwoSubsystem::LoadSites()
{
	if (bLoaded) return true;
	TSharedPtr<FJsonObject> My, Fu;
	if (!A2_Load(TEXT("myrey"), My) || !A2_Load(TEXT("fuglabjarg"), Fu))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Fowl] Data/Sites/myrey.json or fuglabjarg.json missing (python3 Tools/WorldBake/hunt_sites.py --m8)"));
		return false;
	}
	LedgeM = A2_Vec(My, TEXT("ledge"));
	RoofsM = A2_Vec(My, TEXT("roofs"));
	const FVector Wv = A2_Vec(My, TEXT("wind"));
	Wind = FVector2D(Wv.X, Wv.Y);
	const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
	if (My->TryGetArrayField(TEXT("cutters"), Arr)) for (const TSharedPtr<FJsonValue>& V : *Arr) Cutters.Add(A2_Arr(V));
	if (My->TryGetArrayField(TEXT("brands"), Arr)) for (const TSharedPtr<FJsonValue>& V : *Arr) Brands.Add(A2_Arr(V));
	const TSharedPtr<FJsonObject>* G = nullptr;
	if (My->TryGetObjectField(TEXT("grid"), G))
	{
		const FVector O = A2_Vec(*G, TEXT("origin"));
		GridOrigin = FVector2D(O.X, O.Y);
		GridCell = (float)(*G)->GetNumberField(TEXT("cell"));
		GridNx = (int32)(*G)->GetNumberField(TEXT("nx"));
		GridNy = (int32)(*G)->GetNumberField(TEXT("ny"));
		for (const TCHAR* F : { TEXT("fuel"), TEXT("wet") })
		{
			TArray<float>& Out = FCString::Strcmp(F, TEXT("fuel")) == 0 ? GridFuel : GridWet;
			const TArray<TSharedPtr<FJsonValue>>* Rows = nullptr;
			if (!(*G)->TryGetArrayField(F, Rows)) continue;
			for (const TSharedPtr<FJsonValue>& R : *Rows)
			{
				const TArray<TSharedPtr<FJsonValue>>* Row = nullptr;
				if (R->TryGetArray(Row)) for (const TSharedPtr<FJsonValue>& C : *Row) Out.Add((float)C->AsNumber());
			}
		}
	}
	auto ReadRope = [](const TSharedPtr<FJsonObject>& O) -> FRope
	{
		FRope R;
		R.Id = FName(*O->GetStringField(TEXT("id")));
		R.AnchorM = A2_Vec(O, TEXT("anchor"));
		R.LipM = A2_Vec(O, TEXT("lip"));
		if (R.LipM.IsZero()) R.LipM = R.AnchorM;
		R.HangM = A2_Vec(O, TEXT("hang"));
		R.FootM = A2_Vec(O, TEXT("foot"));
		return R;
	};
	if (Fu->TryGetArrayField(TEXT("ropes"), Arr))
		for (const TSharedPtr<FJsonValue>& V : *Arr)
		{
			const TSharedPtr<FJsonObject>* O = nullptr;
			if (V->TryGetObject(O)) Ropes.Add(ReadRope(*O));
		}
	const FName Toki(*Fu->GetStringField(TEXT("toki")));
	for (int32 i = 0; i < Ropes.Num(); ++i)
	{
		if (Ropes[i].Id == Toki) TokiRope = i;
		Ropes[i].Cast = Ropes[i].Id == Toki ? TokiId : FName(*FString::Printf(TEXT("npc_fowler_%d"), i + 1));
	}
	const TSharedPtr<FJsonObject>* K = nullptr;
	if (Fu->TryGetObjectField(TEXT("kolbeinn"), K)) { KolRope = ReadRope(*K); KolRope.Cast = KolId; }
	FallM = A2_Vec(Fu, TEXT("fall"));
	CliffLedgeM = A2_Vec(Fu, TEXT("ledge"));
	SinkerM = A2_Vec(Fu, TEXT("sinker"));
	SinkerM.Z = GroundM(SinkerM.X, SinkerM.Y);
	BoatM = A2_Vec(Fu, TEXT("boat"));
	CapelinM = A2_Vec(Fu, TEXT("capelin"));
	if (Fu->TryGetArrayField(TEXT("run"), Arr)) for (const TSharedPtr<FJsonValue>& V : *Arr) Run.Add(A2_Arr(V));
	bLoaded = Ropes.Num() > 0 && GridNx > 0 && GridFuel.Num() == GridNx * GridNy;
	UE_LOG(LogDragon, Display, TEXT("[Fowl] sites: Mýrey ledge (%.0f, %.0f, %.0f), %d cutters, a %dx%d heather grid; Fuglabjarg %d ropes (Tóki on %s), Kolbeinn's rope at (%.0f, %.0f) %.0f m up, the ledge (%.0f, %.0f), %d run points"),
		LedgeM.X, LedgeM.Y, LedgeM.Z, Cutters.Num(), GridNx, GridNy, Ropes.Num(), Ropes.IsValidIndex(TokiRope) ? *Ropes[TokiRope].Id.ToString() : TEXT("-"),
		KolRope.HangM.X, KolRope.HangM.Y, KolRope.HangM.Z, CliffLedgeM.X, CliffLedgeM.Y, Run.Num());
	return bLoaded;
}

bool UDragonActTwoSubsystem::GetPoint(FName Id, FVector& OutM) const
{
	if (!bLoaded) const_cast<UDragonActTwoSubsystem*>(this)->LoadSites();
	const FString S = Id.ToString();
	auto Gr = [this](const FVector& P) { return FVector(P.X, P.Y, GroundM(P.X, P.Y)); };
	auto Idx = [&S](const TCHAR* Pre) -> int32 { return S.StartsWith(Pre) ? FCString::Atoi(*S.Mid(FCString::Strlen(Pre))) : -1; };
	if (S == TEXT("ledge")) { OutM = Gr(LedgeM); return true; }
	if (S == TEXT("roofs")) { OutM = Gr(RoofsM); return true; }
	if (S == TEXT("toki") && Ropes.IsValidIndex(TokiRope)) { OutM = Ropes[TokiRope].HangM; return true; }
	if (S == TEXT("kolbeinn")) { OutM = KolRope.HangM; return true; }
	if (S == TEXT("fall")) { OutM = FVector(FallM.X, FallM.Y, 0.0); return true; }
	if (S == TEXT("cliff_ledge")) { OutM = Gr(CliffLedgeM); return true; }
	if (S == TEXT("sinker")) { OutM = SinkerM; return true; }
	if (S == TEXT("boat")) { OutM = FVector(BoatM.X, BoatM.Y, 0.0); return true; }
	if (S == TEXT("capelin")) { OutM = FVector(CapelinM.X, CapelinM.Y, 0.0); return true; }
	if (S == TEXT("lagleader") && Ropes.IsValidIndex(TokiRope)) { const FVector A = Ropes[TokiRope].AnchorM; OutM = Gr(A + (A - Ropes[TokiRope].HangM).GetSafeNormal2D() * 6.0); return true; }
	int32 I = Idx(TEXT("cutter"));
	if (I >= 0 && Cutters.IsValidIndex(I)) { OutM = Gr(Cutters[I]); return true; }
	I = Idx(TEXT("brand"));
	if (I >= 0 && Brands.IsValidIndex(I)) { OutM = Gr(Brands[I]); return true; }
	I = Idx(TEXT("anchor"));
	if (I >= 0 && Ropes.IsValidIndex(I)) { OutM = Ropes[I].AnchorM; return true; }
	I = Idx(TEXT("rope"));
	if (I >= 0 && Ropes.IsValidIndex(I)) { OutM = Ropes[I].HangM; return true; }
	I = Idx(TEXT("run"));
	if (I >= 0 && Run.IsValidIndex(I)) { OutM = FVector(Run[I].X, Run[I].Y, 0.0); return true; }
	return false;
}

// --- story commands ---------------------------------------------------------------------------------------------------

bool UDragonActTwoSubsystem::StoryCommand(const FString& Cmd)
{
	static const TCHAR* const Ours[] = { TEXT("myrey:"), TEXT("fire:"), TEXT("fowlers:"), TEXT("capelin:"), TEXT("storm:"), TEXT("kolbeinn:"), TEXT("sinker:"), TEXT("act2:") };
	bool bOurs = false;
	for (const TCHAR* P : Ours) bOurs |= Cmd.StartsWith(P);
	if (!bOurs) return false;
	if (!LoadSites()) return true;
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (Cmd == TEXT("myrey:brands")) StartMyrey();
	else if (Cmd == TEXT("myrey:off"))
	{
		if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this))
			for (int32 i = 0; i < Cutters.Num(); ++i) SD->Uncast(FName(*FString::Printf(TEXT("npc_cutter_%d"), i + 1)));
		bMyrey = false;
	}
	else if (Cmd == TEXT("fire:douse")) { if (ADragonHeatherFire* F = Fire.Get()) F->AutoplayPutOut(); }
	else if (Cmd == TEXT("fire:off")) { if (ADragonHeatherFire* F = Fire.Get()) F->Destroy(); Fire.Reset(); }
	else if (Cmd == TEXT("fowlers:on")) StartFowlers();
	else if (Cmd == TEXT("fowlers:off")) StopFowlers();
	else if (Cmd == TEXT("capelin:on") || Cmd == TEXT("capelin:off"))
	{
		bCapelin = Cmd == TEXT("capelin:on");
		UE_LOG(LogDragon, Display, TEXT("[Fowl] the capelin run under Fuglabjarg %s at (%.0f, %.0f)"), bCapelin ? TEXT("boils") : TEXT("passes"), CapelinM.X, CapelinM.Y);
	}
	else if (Cmd == TEXT("storm:on") || Cmd == TEXT("storm:off"))
	{
		bStorm = Cmd == TEXT("storm:on");
		if (WS)
		{
			if (bStorm) WS->LockWeather(EDragonWeather::Storm);
			else WS->UnlockWeather();
			WS->SetFlag(FName(TEXT("storm.on")), bStorm ? 1 : 0);
		}
		StrikeT = 4.f;
		UE_LOG(LogDragon, Display, TEXT("[Storm] %s"), bStorm ? TEXT("a storm rolls in from the west over Fuglabjarg (weather locked: storm; lightning reveals on the cliff)") : TEXT("the storm passes"));
	}
	else if (Cmd == TEXT("kolbeinn:part"))
	{
		// already falling or in the surf: nothing (the choice beat re-asks it so a checkpoint resumed there has him in the sea)
		if (bKolbeinnLive && !Kolbeinn.IsDone()) return true;
		if (WS && (WS->GetFlag(FName(TEXT("kolbeinn_saved"))) || WS->GetFlag(FName(TEXT("kolbeinn_left"))))) return true;
		if (!bFowlers) StartFowlers();
		FallFromM = KolRope.HangM;
		Kolbeinn.Hang(DragonBridge::ToVec3(FallFromM));
		Kolbeinn.Part(0.0);
		bKolbeinnLive = true;
		bFallHeld = false;
		if (WS) WS->SetFlag(FName(TEXT("kolbeinn.fell")), 1);
		UE_LOG(LogDragon, Display, TEXT("[Rescue] Kolbeinn swings out with the frame-net; his rope frays over the lip and parts: he falls %.0f m into the surf in his mail (%.0f kg)"),
			FallFromM.Z, Re::KolbeinnKg);
		if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this)) SD->SetCastPose(KolId, FallFromM, A2_YawTo(FallFromM, FallM), EHuntAct::Stagger);
	}
	else if (Cmd == TEXT("kolbeinn:auto"))
	{
		bAutoLeave = FParse::Param(FCommandLine::Get(), TEXT("Ch06Leave")) || (WS && WS->GetFlag(FName(TEXT("autoplay.leave_kolbeinn"))) != 0);
		if (!bKolbeinnLive) StoryCommand(TEXT("kolbeinn:part"));
		// he must be in the surf first: the pluck or the leave waits for the fall to end
		bAutoplayPluck = !bAutoLeave;
		AutoT = 0.f;
		UE_LOG(LogDragon, Display, TEXT("[Rescue] autoplay: %s"), bAutoLeave ? TEXT("leave him (-Ch06Leave or the flag autoplay.leave_kolbeinn)") : TEXT("pluck him from the surf and set him on the ledge"));
	}
	else if (Cmd == TEXT("sinker:wash"))
	{
		if (!RopeHolder.IsValid()) StartFowlers();
		if (AActor* H = RopeHolder.Get())
		{
			if (!SinkerMesh)
			{
				SinkerMesh = NewObject<UStaticMeshComponent>(H);
				UStaticMesh* Kit = DragonHoard::LoadKitMesh(TEXT("/Game/World/Hunt"), TEXT("gear_sinkers"));   // Lundr's gear-read sinkers (M6a)
				bSinkerKit = Kit != nullptr;
				SinkerMesh->SetStaticMesh(Kit ? Kit : LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere")));
				SinkerMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				SinkerMesh->SetMobility(EComponentMobility::Movable);
				SinkerMesh->SetupAttachment(H->GetRootComponent());
				SinkerMesh->RegisterComponent();
				if (UMaterialInterface* Mat = bSinkerKit ? nullptr : LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial")))
				{
					UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Mat, SinkerMesh);
					MID->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.32f, 0.33f, 0.3f));   // grey-green soapstone
					SinkerMesh->SetMaterial(0, MID);
				}
			}
			// a loom-weight: a fist-sized flattened stone with its hole (a squashed sphere at this size)
			SinkerMesh->SetWorldLocation((SinkerM + FVector(0.0, 0.0, 0.05)) * M);
			SinkerMesh->SetWorldScale3D(bSinkerKit ? FVector(1.0) : FVector(0.11, 0.11, 0.06));
			SinkerMesh->SetVisibility(true);
		}
		if (WS) WS->SetFlag(FName(TEXT("sinker.washed")), 1);
		UE_LOG(LogDragon, Display, TEXT("[Fowl] Kolbeinn's net-sinker bandolier tore loose in the surf: one incised soapstone sinker washes onto the ledge at (%.0f, %.0f)"), SinkerM.X, SinkerM.Y);
	}
	else if (Cmd == TEXT("act2:off")) StopAll();
	else UE_LOG(LogDragon, Warning, TEXT("[Fowl] story command '%s' unknown"), *Cmd);
	return true;
}

void UDragonActTwoSubsystem::StartMyrey()
{
	bMyrey = true;
	UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this);
	static const TCHAR* const Bodies[] = { TEXT("islander_oldman"), TEXT("islander_woman"), TEXT("islander_oldman") };
	for (int32 i = 0; i < Cutters.Num() && SD; ++i)
		SD->Cast(FName(*FString::Printf(TEXT("npc_cutter_%d"), i + 1)), Cutters[i], A2_YawTo(Cutters[i], LedgeM), FName(i == 1 ? TEXT("point") : TEXT("work")), FName(Bodies[i % 3]));
	ADragonHeatherFire* F = Fire.Get();
	if (!F)
	{
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		F = GetWorld()->SpawnActor<ADragonHeatherFire>(ADragonHeatherFire::StaticClass(), FTransform::Identity, P);
		Fire = F;
	}
	if (!F) return;
	F->Setup(FName(TEXT("myrey")), GridOrigin, GridNx, GridNy, GridCell, GridFuel, GridWet, FVector2D(RoofsM.X, RoofsM.Y), Wind);
	int32 Lit = 0;
	for (const FVector& B : Brands) Lit += F->IgniteAt(B, 0.45f) ? 1 : 0;
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(FName(TEXT("myrey.brands")), 1);
	UE_LOG(LogDragon, Display, TEXT("[Fire] Mýrey: the turf-cutters fire the heather round him with tar-brands (%d of %d fires caught, 18 m inland of the ledge; the drop behind him is %.0f m)"),
		Lit, Brands.Num(), LedgeM.Z);
}

void UDragonActTwoSubsystem::StartFowlers()
{
	bFowlers = true;
	UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this);
	if (!RopeHolder.IsValid())
	{
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		AActor* H = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), FTransform(FVector(KolRope.AnchorM * M)), P);
		if (H)
		{
			USceneComponent* Root = NewObject<USceneComponent>(H, TEXT("Root"));
			H->SetRootComponent(Root);
			Root->RegisterComponent();
			Root->SetWorldLocation(KolRope.AnchorM * M);
		}
		RopeHolder = H;
	}
	for (int32 i = 0; i < Ropes.Num(); ++i)
	{
		const FRope& R = Ropes[i];
		const float Yaw = A2_YawTo(R.HangM, R.AnchorM);   // facing the rock
		if (SD)
		{
			SD->Cast(R.Cast, R.HangM, Yaw, FName(TEXT("brace")), FName(i == TokiRope ? TEXT("tiund_netthrower") : (i % 2 ? TEXT("tiund_thrownetter") : TEXT("tiund_netthrower"))));
			SD->SetCastHang(R.Cast, true, R.HangM.Z - 1.0);
		}
		DrawRopeOver(i, R, R.HangM + FVector(0.0, 0.0, 0.1));
	}
	if (SD)
	{
		SD->Cast(KolId, KolRope.HangM, A2_YawTo(KolRope.HangM, KolRope.AnchorM), FName(TEXT("brace")), FName(TEXT("tiund_lagleader")));
		SD->SetCastHang(KolId, true, KolRope.HangM.Z - 1.0);
		FVector Lag;
		if (GetPoint(FName(TEXT("lagleader")), Lag)) SD->Cast(LagId, Lag, A2_YawTo(Lag, Ropes[TokiRope].HangM), FName(TEXT("point")), FName(TEXT("tiund_hornman")));
	}
	DrawRopeOver(Ropes.Num(), KolRope, KolRope.HangM + FVector(0.0, 0.0, 0.1));
	ResetFowlNets();
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(FName(TEXT("fowlers.on")), 1);
	UE_LOG(LogDragon, Display, TEXT("[Fowl] the hired fowlers are on their ropes down Fuglabjarg: %d ropes (Tóki on %s at %.0f m), Kolbeinn leading from his own at %.0f m, the lag-leader on the top"),
		Ropes.Num(), Ropes.IsValidIndex(TokiRope) ? *Ropes[TokiRope].Id.ToString() : TEXT("-"), Ropes.IsValidIndex(TokiRope) ? Ropes[TokiRope].HangM.Z : 0.0, KolRope.HangM.Z);
}

void UDragonActTwoSubsystem::DrawRope(int32 Slot, const FVector& A, const FVector& B, float RadiusM)
{
	AActor* H = RopeHolder.Get();
	if (!H) return;
	while (RopeMeshes.Num() <= Slot)
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(H);
		C->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder")));
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(H->GetRootComponent());
		C->RegisterComponent();
		// the hunt kit's cord (M2's prop_cord: its own tarred-hide material) on the engine cylinder
		static TWeakObjectPtr<UStaticMesh> Cord;
		if (!Cord.IsValid()) Cord = DragonHoard::LoadKitMesh(TEXT("/Game/World/Hunt"), TEXT("prop_cord"));
		if (Cord.IsValid() && Cord->GetMaterial(0)) C->SetMaterial(0, Cord->GetMaterial(0));
		else if (UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial")))
		{
			UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Mat, C);
			MID->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.16f, 0.12f, 0.07f));   // tarred hide rope
			C->SetMaterial(0, MID);
		}
		RopeMeshes.Add(C);
	}
	UStaticMeshComponent* C = RopeMeshes[Slot];
	const FVector D = B - A;
	const double L = D.Size();
	if (L < 0.05) { C->SetVisibility(false); return; }
	// the engine cylinder: 1 m tall along Z, 1 m across, pivot at its middle
	C->SetWorldLocationAndRotation((A + D * 0.5) * M, FRotationMatrix::MakeFromZ(D / L).Rotator());
	C->SetWorldScale3D(FVector(RadiusM * 2.0, RadiusM * 2.0, L));
	C->SetVisibility(true);
}

void UDragonActTwoSubsystem::HideRopes()
{
	for (UStaticMeshComponent* C : RopeMeshes) if (C) C->SetVisibility(false);
	if (SinkerMesh) SinkerMesh->SetVisibility(false);
}

void UDragonActTwoSubsystem::StopFowlers()
{
	if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this))
	{
		for (const FRope& R : Ropes) SD->Uncast(R.Cast);
		SD->Uncast(LagId);
		if (!bKolbeinnLive || Kolbeinn.IsDone()) SD->Uncast(KolId);
	}
	HideRopes();
	bFowlers = false;
	FowlState.Reset();
	AutoRollT = -1.f;
	if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->SetFlag(FName(TEXT("fowlers.on")), 0);
}

void UDragonActTwoSubsystem::StopAll()
{
	StopFowlers();
	if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this))
	{
		SD->Uncast(KolId);
		for (int32 i = 0; i < Cutters.Num(); ++i) SD->Uncast(FName(*FString::Printf(TEXT("npc_cutter_%d"), i + 1)));
	}
	if (ADragonHeatherFire* F = Fire.Get()) F->Destroy();
	Fire.Reset();
	if (ADragonCreel* C = Creel.Get()) C->Destroy();
	Creel.Reset();
	if (bStorm) StoryCommand(TEXT("storm:off"));
	if (bHoldLoad)
		if (ADragonPawn* Pawn = GetPawn())
			if (UDragonNeedsComponent* N = Pawn->GetNeeds()) N->SetCarryLoad(0.f);
	bMyrey = bCapelin = bKolbeinnLive = bAutoplayPluck = bAutoLeave = bFallHeld = bHoldLoad = false;
	RunNext = 0;
	UE_LOG(LogDragon, Display, TEXT("[Fowl] Act II's Ch VI set cleared"));
}

// --- the tick ---------------------------------------------------------------------------------------------------------

void UDragonActTwoSubsystem::Tick(float DeltaTime)
{
	if (!IsActive() && !bCapelin) { LastTickMs = 0.f; return; }
	const double T0 = FPlatformTime::Seconds();
	const float Dt = FMath::Clamp(DeltaTime, 0.f, 0.5f);
	ADragonPawn* Pawn = GetPawn();
	if (bFowlers) TickFowlers(Dt, Pawn);
	if (bKolbeinnLive) TickKolbeinn(Dt, Pawn);
	if (bStorm) TickStorm(Dt, Pawn);
	if (bCapelin && (CapelinT -= Dt) <= 0.f)
	{
		// the capelin boil: the sea frothing where the shoal is driven up, seen from the cliff
		CapelinT = 0.35f;
		if (ADragonFX* FX = ADragonFX::Get(this))
		{
			const FVector P = CapelinM + FVector(FMath::FRandRange(-45.f, 45.f), FMath::FRandRange(-45.f, 45.f), 0.f);
			FDragonPuff S;
			S.Channel = 1;
			S.Kind = EDragonPuff::Spray;
			S.Pos = P * M;
			S.Vel = FVector(0.f, 0.f, FMath::FRandRange(250.f, 600.f));
			S.Gravity = 900.f;
			S.Life = 1.2f;
			S.Size0 = 150.f; S.Size1 = 600.f;
			S.Colour0 = S.Colour1 = FLinearColor(0.85f, 0.9f, 0.92f);
			S.Intensity = 0.6f;
			FX->Spawn(S);
		}
	}
	LastTickMs = (float)((FPlatformTime::Seconds() - T0) * 1000.0);
}

void UDragonActTwoSubsystem::TickFowlers(float Dt, ADragonPawn* Pawn)
{
	UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this);
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (!Pawn || !SD || !Ropes.IsValidIndex(TokiRope)) return;
	const FVector P = Pawn->GetPosM();
	const UDragonHuntSubsystem* HuntSub = UDragonHuntSubsystem::Get(this);
	const bool bRealNets = HuntSub && !UDragonHuntSubsystem::IsHuntDisabled() && FowlState.Num() == Ropes.Num();
	// skimming past within 60 m of the ropes, the fowlers swing their nets out at him - all but Tóki
	const double DToki = FVector::Dist(P, Ropes[TokiRope].HangM);
	if (DToki < 60.0 && SwingT <= 0.f)
	{
		SwingT = 3.0f;
		// the others' swings are real casts now (TickFowlNets); with no hunt (-NoHunt) they are the old pose
		if (!bRealNets)
			for (int32 i = 0; i < Ropes.Num(); ++i)
			{
				if (i == TokiRope) continue;
				SD->SetCastPose(Ropes[i].Cast, Ropes[i].HangM - FVector(0.0, 0.0, 1.0), A2_YawTo(Ropes[i].HangM, P), EHuntAct::WindUp);
			}
		SD->SetCastPose(Ropes[TokiRope].Cast, Ropes[TokiRope].HangM - FVector(0.0, 0.0, 1.0), A2_YawTo(Ropes[TokiRope].HangM, P), EHuntAct::Brace);
		FVector Lag;
		if (GetPoint(FName(TEXT("lagleader")), Lag)) SD->SetCastPose(LagId, Lag, A2_YawTo(Lag, Ropes[TokiRope].HangM), EHuntAct::Point);
		if (!bRefusedLogged)
		{
			bRefusedLogged = true;
			if (WS) WS->SetFlag(FName(TEXT("toki.refused")), 1);
			UE_LOG(LogDragon, Display, TEXT("[Fowl] he skims past the ropes %.0f m off at %.0f m/s: the fowlers swing their nets; Tóki will not swing his (his lag-leader shouts at him)"),
				DToki, Pawn->GetSpeedMS());
		}
	}
	if (SwingT > 0.f)
	{
		const float Was = SwingT;
		SwingT -= Dt;
		if (!bRealNets && Was > 2.2f && SwingT <= 2.2f)
			for (int32 i = 0; i < Ropes.Num(); ++i)
				if (i != TokiRope) SD->SetCastPose(Ropes[i].Cast, Ropes[i].HangM - FVector(0.0, 0.0, 1.0), A2_YawTo(Ropes[i].HangM, P), EHuntAct::Throw);
		if (SwingT <= 0.f)
			for (int32 i = 0; i < Ropes.Num(); ++i)
			{
				// a fowler mid-cast keeps his own pose (TickFowlNets braces him after the follow-through)
				const bool bBusy = bRealNets && i != TokiRope && FowlState.IsValidIndex(i) && (FowlState[i].WindT >= 0.f || FowlState[i].PoseT > 0.f);
				if (!bBusy) SD->SetCastPose(Ropes[i].Cast, Ropes[i].HangM - FVector(0.0, 0.0, 1.0), A2_YawTo(Ropes[i].HangM, Ropes[i].AnchorM), EHuntAct::Brace);
			}
	}
	if (bRealNets) TickFowlNets(Dt, Pawn, P);
	// the surf-height run along the face: run points passed low, in order
	if (Run.IsValidIndex(RunNext))
	{
		const double Agl = P.Z - GroundM(P.X, P.Y);
		if (FVector::Dist2D(P, Run[RunNext]) < 80.0 && Agl < 30.0)
		{
			++RunNext;
			if (WS) WS->SetFlag(FName(TEXT("run.points")), RunNext);
			UE_LOG(LogDragon, Display, TEXT("[Fowl] the surf-height run: point %d of %d passed %.0f m up at %.0f m/s"), RunNext, Run.Num(), Agl, Pawn->GetSpeedMS());
		}
	}
}

void UDragonActTwoSubsystem::ResetFowlNets()
{
	FowlState.Reset();
	FowlState.SetNum(Ropes.Num());
	for (FFowlCast& F : FowlState) F.Nets = FowlNetsEach;
	FowlGapT = 0.f;
	AutoRollT = -1.f;
	AutoRollWait = 0.f;
	FowlCasts = FowlHits = FowlMisses = FowlSheds = 0;
	LastFowlNet = INDEX_NONE;
}

void UDragonActTwoSubsystem::TickFowlNets(float Dt, ADragonPawn* Pawn, const FVector& P)
{
	namespace Dir = DragonCore::Hunt::Director;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
	UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this);
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
	if (!Hunt || !SD || !Pawn) return;
	FDragonHuntProjectiles& Nets = Hunt->GetProjectiles();
	FowlGapT = FMath::Max(0.f, FowlGapT - Dt);
	auto Who = [this](int32 i) { return Ropes[i].Cast.ToString(); };

	// 1. follow the nets already cast: on him (a hit), away from him (a miss), and a hit that came off (a shed)
	bool bInAir = false;
	for (int32 i = 0; i < FowlState.Num(); ++i)
	{
		FFowlCast& F = FowlState[i];
		if (F.NetId == INDEX_NONE) continue;
		const FHuntNet* N = Nets.Find(F.NetId);
		if (!F.bHit)
		{
			if (N && N->State == EHuntNetState::Drape)
			{
				F.bHit = true;
				F.RestraintId = N->RestraintId;
				++FowlHits;
				if (WS) WS->AddFlag(FName(TEXT("fowl.hits")), 1);
				UE_LOG(LogDragon, Display, TEXT("[Fowl] %s's net hits: it drapes his %s %.0f m off the face at %.0f m/s (bind %.0f; a roll sheds it)"),
					*Who(i), N->Attach == ERestraintAttach::WingR ? TEXT("right wing") : N->Attach == ERestraintAttach::WingL ? TEXT("left wing") : TEXT("back"),
					FVector::Dist(P, Ropes[i].HangM), Pawn->GetSpeedMS(), Rc ? Rc->GetBind() : 0.f);
				const UDragonStoryDirector* Story = UDragonStoryDirector::Get(this);
				if (Story && Story->IsAutoplay()) AutoRollWait = AutoRollAfterS;
			}
			else if (!N || !N->bAtDragon || N->State == EHuntNetState::Falling || N->State == EHuntNetState::Ground || N->State == EHuntNetState::Burning)
			{
				++FowlMisses;
				if (WS) WS->AddFlag(FName(TEXT("fowl.misses")), 1);
				const TCHAR* How = !N ? TEXT("gone") : N->State == EHuntNetState::Burning ? TEXT("split by his spark, it burns as it falls")
					: TEXT("it falls away toward the sea");
				UE_LOG(LogDragon, Display, TEXT("[Fowl] %s's net misses (by %.1f m): %s"), *Who(i), N ? FMath::Max(0.f, N->ClosestM) : 0.f, How);
				F.NetId = INDEX_NONE;
			}
			else bInAir = true;
		}
		else if (F.RestraintId > 0 && (!Rc || !Rc->HasRestraint(F.RestraintId)))
		{
			++FowlSheds;
			if (WS) WS->AddFlag(FName(TEXT("fowl.sheds")), 1);
			UE_LOG(LogDragon, Display, TEXT("[Fowl] he sheds %s's net (bind now %.0f): it falls toward the sea"), *Who(i), Rc ? Rc->GetBind() : 0.f);
			F.NetId = INDEX_NONE;
			F.RestraintId = 0;
			F.bHit = false;
		}
		else if (F.RestraintId <= 0) { F.NetId = INDEX_NONE; F.bHit = false; }
	}

	// 2. autoplay (the story's): roll the net off once the snare is past, as a player's double tap of the knife key
	if (AutoRollWait > 0.f && (AutoRollWait -= Dt) <= 0.f) AutoRollT = 0.f;
	if (AutoRollT >= 0.f)
	{
		ADragonPawn::FDragonScript& Sc = Pawn->EditScript();
		const float RT = AutoRollT;
		if (Sc.bOn) Sc.Knife = (RT < 0.08f || (RT >= 0.16f && RT < 0.24f)) ? 1 : 0;
		AutoRollT += Dt;
		if (AutoRollT >= 0.26f)
		{
			AutoRollT = -1.f;
			if (Sc.bOn) Sc.Knife = 0;
			if (Rc && Rc->IsBound()) AutoRollWait = 1.2f;   // the roll did not take (a snare, a stall): again
			UE_LOG(LogDragon, Display, TEXT("[Fowl] autoplay: he rolls to shed the net (bind %.0f)"), Rc ? Rc->GetBind() : 0.f);
		}
	}

	// 3. new casts: the nearest ready fowler in reach with him out from the face; one net in the air, none while he is netted
	int32 Winding = INDEX_NONE;
	for (int32 i = 0; i < FowlState.Num(); ++i) if (FowlState[i].WindT >= 0.f) Winding = i;
	const bool bBound = Rc && Rc->IsBound();
	if (Winding == INDEX_NONE && !bInAir && !bBound && FowlGapT <= 0.f && !Pawn->IsGrounded())
	{
		int32 Best = INDEX_NONE;
		double BestD = FowlRangeM;
		for (int32 i = 0; i < Ropes.Num(); ++i)
		{
			const FFowlCast& F = FowlState[i];
			if (i == TokiRope || F.CoolT > 0.f || F.Nets <= 0 || F.PoseT > 0.f) continue;
			const FVector Out = (Ropes[i].HangM - Ropes[i].AnchorM).GetSafeNormal2D();
			if (FVector::DotProduct(P - Ropes[i].HangM, Out) < FowlOutM) continue;
			const double D = FVector::Dist(P, Ropes[i].HangM);
			if (D < BestD) { BestD = D; Best = i; }
		}
		if (Best != INDEX_NONE)
		{
			FowlState[Best].WindT = FowlWindS;
			SD->SetCastPose(Ropes[Best].Cast, Ropes[Best].HangM - FVector(0.0, 0.0, 1.0), A2_YawTo(Ropes[Best].HangM, P), EHuntAct::WindUp);
		}
	}

	// 4. the swing, the cast, the follow-through
	for (int32 i = 0; i < FowlState.Num(); ++i)
	{
		FFowlCast& F = FowlState[i];
		F.CoolT = FMath::Max(0.f, F.CoolT - Dt);
		if (F.PoseT > 0.f && (F.PoseT -= Dt) <= 0.f)
			SD->SetCastPose(Ropes[i].Cast, Ropes[i].HangM - FVector(0.0, 0.0, 1.0), A2_YawTo(Ropes[i].HangM, Ropes[i].AnchorM), EHuntAct::Brace);
		if (F.WindT < 0.f) continue;
		F.WindT -= Dt;
		if (F.WindT > 0.f) continue;
		F.WindT = -1.f;
		// he swung, but the dragon may have gone out of reach (or into the rock's lee) while he wound up: he holds his net
		const FRope& R = Ropes[i];
		const FVector Out = (R.HangM - R.AnchorM).GetSafeNormal2D();
		if (FVector::Dist(P, R.HangM) > FowlRangeM * 1.15 || FVector::DotProduct(P - R.HangM, Out) < FowlOutM || (Rc && Rc->IsBound()))
		{
			SD->SetCastPose(R.Cast, R.HangM - FVector(0.0, 0.0, 1.0), A2_YawTo(R.HangM, R.AnchorM), EHuntAct::Brace);
			F.CoolT = 1.5f;
			continue;
		}
		// from his right hand, held out from the rock at the top of the swing
		const FVector From = R.HangM + Out * 0.7 + FVector(0.0, 0.0, 0.7);
		const FHuntDragonGeometry& G = Hunt->GetGeometry();
		const FVector Target = G.bValid ? G.BodyM : P + FVector(0.0, 0.0, 1.45);
		const FVector TVel = G.bValid ? G.VelM : Pawn->GetVelocityM();
		DragonCore::Hunt::Rng Rr((uint32)(i * 7919 + F.Seq * 104729 + FowlCasts * 31 + 17));
		double Tti = 0.0;
		const FVector Vel = DragonBridge::ToFVector(Dir::LeadThrow(DragonBridge::ToVec3(From), FDragonHuntProjectiles::HandNetSpeed, DragonBridge::ToVec3(Target),
			DragonBridge::ToVec3(TVel), FowlAccuracy, Rr, Tti));
		const int32 Id = Nets.Launch(EHuntGear::HandNet, From, Vel, (float)Tti, INDEX_NONE, true);
		SD->SetCastPose(R.Cast, R.HangM - FVector(0.0, 0.0, 1.0), A2_YawTo(R.HangM, P), EHuntAct::Throw);
		F.PoseT = FowlPoseS;
		if (Id == INDEX_NONE) { F.CoolT = 2.f; continue; }
		--F.Nets;
		++F.Seq;
		F.CoolT = FowlCoolS;
		F.NetId = Id;
		F.bHit = false;
		F.RestraintId = 0;
		FowlGapT = FowlGapS;
		++FowlCasts;
		LastFowlNet = Id;
		if (WS) WS->AddFlag(FName(TEXT("fowl.casts")), 1);
		DragonHuntSfx::NetWhoosh(this, From * M);
		UE_LOG(LogDragon, Display, TEXT("[Fowl] %s casts a fleyg-net off %s at him %.0f m out (%.0f m/s, he at %.0f m/s; tti %.1f s, net=%d, %d left on his belt)"),
			*Who(i), *R.Id.ToString(), FVector::Dist(P, R.HangM), Vel.Size(), TVel.Size(), Tti, Id, F.Nets);
	}
}

void UDragonActTwoSubsystem::TickKolbeinn(float Dt, ADragonPawn* Pawn)
{
	UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this);
	UDragonGrabComponent* Grab = Pawn ? Pawn->GetGrab() : nullptr;
	const Re::Phase Was = Kolbeinn.GetPhase();
	if (bFallHeld) return;
	Re::Dragon D;
	if (Pawn)
	{
		D.Pos = DragonBridge::ToVec3(Pawn->GetPosM());
		D.AglM = Pawn->GetPosM().Z - FMath::Max(0.0, GroundM(D.Pos.X, D.Pos.Y));
		D.SpeedMS = Pawn->GetSpeedMS();
		D.bCanGrab = Grab && !Grab->IsCarrying() && !Pawn->IsGrounded();
	}
	// the autoplay's pluck: in close and low over him once he is in the surf
	if (bAutoplayPluck && Pawn && (Was == Re::Phase::InSurf || Was == Re::Phase::Held))
	{
		const FVector K = DragonBridge::ToFVector(Kolbeinn.GetPos());
		Pawn->PhotoPose(K + FVector(-1.0, 0.0, 3.0), A2_YawTo(K, FVector(CliffLedgeM.X, CliffLedgeM.Y, 0.0)));
		Pawn->PhotoSpeed(8.f);
		D.Pos = DragonBridge::ToVec3(Pawn->GetPosM());
		D.AglM = 3.0;
		D.SpeedMS = 8.0;
		D.bCanGrab = Grab && !Grab->IsCarrying();
	}
	if (bAutoLeave && (Was == Re::Phase::InSurf || Was == Re::Phase::Held)) Kolbeinn.CloseWindow(RescueP);
	// the fall goes out from the face into the swell: its height from the core, its line from the hang to the fall point
	const bool bChanged = Kolbeinn.Tick(Dt, D, DragonBridge::ToVec3(FVector(KolRope.FootM.X, KolRope.FootM.Y, 0.0)), RescueP);
	const Re::Phase Ph = Kolbeinn.GetPhase();
	FVector KP = DragonBridge::ToFVector(Kolbeinn.GetPos());
	if (Ph == Re::Phase::Falling)
	{
		const double F = FMath::Clamp(1.0 - KP.Z / FMath::Max(1.0, FallFromM.Z), 0.0, 1.0);
		KP.X = FMath::Lerp(FallFromM.X, FallM.X, F);
		KP.Y = FMath::Lerp(FallFromM.Y, FallM.Y, F);
		if (SD) SD->SetCastPose(KolId, KP - FVector(0.0, 0.0, 1.0), A2_YawTo(FallFromM, FallM), EHuntAct::Lying);
		DrawRopeOver(Ropes.Num(), KolRope, FMath::Lerp(KolRope.LipM, FallFromM, 0.85));   // the frayed end left hanging off the lip
	}
	if (bChanged && Ph == Re::Phase::InSurf)
	{
		// re-anchor the core on the fall point (the core falls straight down; the swell has him out past the foot)
		Kolbeinn.Hang(DragonBridge::ToVec3(FVector(FallM.X, FallM.Y, 0.0)));
		Kolbeinn.Part(0.0);
		Kolbeinn.Tick(0.01, Re::Dragon(), DragonBridge::ToVec3(FVector(KolRope.FootM.X, KolRope.FootM.Y, 0.0)), RescueP);
		KP = DragonBridge::ToFVector(Kolbeinn.GetPos());
		if (SD) { SD->SetCastHang(KolId, true, -0.9); SD->SetCastPose(KolId, FVector(KP.X, KP.Y, -0.9), 90.f, EHuntAct::Lying); }
		if (ADragonFX* FX = ADragonFX::Get(this))
			for (int32 k = 0; k < 6; ++k)
			{
				FDragonPuff S;
				S.Kind = EDragonPuff::Spray;
				S.Pos = KP * M;
				S.Vel = FVector(FMath::FRandRange(-300.f, 300.f), FMath::FRandRange(-300.f, 300.f), FMath::FRandRange(500.f, 900.f));
				S.Gravity = 980.f;
				S.Life = 1.4f;
				S.Size0 = 150.f; S.Size1 = 500.f;
				S.Colour0 = S.Colour1 = FLinearColor(0.9f, 0.93f, 0.95f);
				FX->Spawn(S);
			}
		UE_LOG(LogDragon, Display, TEXT("[Rescue] Kolbeinn is in the surf at (%.0f, %.0f), %.0f m off the cliff foot: %.0f s before his crew can reach him (hover over him, pluck him, or leave him)"),
			KP.X, KP.Y, FVector::Dist2D(KP, KolRope.FootM), RescueP.SurfWindowS);
		if (UDragonStoryDirector* Story = UDragonStoryDirector::Get(this))
			Story->PushToast(FName(TEXT("hunt")), FDragonStrings::Get(TEXT("ui.hunt.rescue.title")), FDragonStrings::Get(TEXT("ui.hunt.rescue.body")));
	}
	else if (Ph == Re::Phase::InSurf || Ph == Re::Phase::Held)
	{
		// bobbing in the swell, his mail dragging him down; held, his head and shoulders lifted clear on the rope
		const float Bob = 0.25f * FMath::Sin((float)Kolbeinn.GetT() * 1.7f);
		if (SD) SD->SetCastPose(KolId, FVector(KP.X, KP.Y, (Ph == Re::Phase::Held ? -0.3 : -0.9) + Bob), 90.f);
	}
	// taking his weight on the trailing rope: the rope from his claws, and the load on his wings (the short-lift band of
	// DragonCore::Carry: no burst, climb x0.35, Wind drained 3/s, so a long hold tires him)
	UDragonNeedsComponent* Needs = Pawn ? Pawn->GetNeeds() : nullptr;
	if (Ph == Re::Phase::Held && Pawn)
	{
		DrawRope(8 * Ropes.Num() + 7, Pawn->GetPosM() - FVector(0.0, 0.0, 0.8), KP + FVector(0.0, 0.0, 0.6), 0.05f);
		if (!bHoldLoad && Needs && !(Grab && Grab->IsCarrying()))
		{
			bHoldLoad = true;
			Needs->SetCarryLoad(Re::KolbeinnKg);
			UE_LOG(LogDragon, Display, TEXT("[Rescue] he takes Kolbeinn's weight on the trailing rope, hovering %.0f m over him (%.0f kg: the short-lift band)"), D.AglM, Re::KolbeinnKg);
		}
	}
	else if (bHoldLoad)
	{
		bHoldLoad = false;
		if (Needs && !(Grab && Grab->IsCarrying())) Needs->SetCarryLoad(0.f);
		if (RopeMeshes.IsValidIndex(8 * Ropes.Num() + 7) && RopeMeshes[8 * Ropes.Num() + 7]) RopeMeshes[8 * Ropes.Num() + 7]->SetVisibility(false);
	}
	if (bChanged && Ph == Re::Phase::Carried && Pawn && Grab)
	{
		if (SD) SD->Uncast(KolId);
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		ADragonCreel* C = GetWorld()->SpawnActor<ADragonCreel>(ADragonCreel::StaticClass(), FTransform(KP * M), P);
		if (C)
		{
			C->SetRescue(true);
			Creel = C;
			const bool bOk = Grab->PickUp(C);
			UE_LOG(LogDragon, Display, TEXT("[Rescue] he plucks Kolbeinn from the surf in his forefeet (%.0f kg in mail: the short-lift band, climb x0.35) %s"),
				C->GetMassKg(), bOk ? TEXT("") : TEXT("- the grab refused"));
		}
		AutoT = 0.f;
	}
	if (Ph == Re::Phase::Carried)
	{
		ADragonCreel* C = Creel.Get();
		if (C) Kolbeinn.CarriedAt(DragonBridge::ToVec3(C->GetGripM()));
		// autoplay: carry him to the ledge and land there (the grab sets him down on landing)
		if (bAutoplayPluck && Pawn)
		{
			AutoT += Dt;
			if (AutoT > 1.5f && AutoT - Dt <= 1.5f) Pawn->PhotoGround(FVector(CliffLedgeM.X, CliffLedgeM.Y, GroundM(CliffLedgeM.X, CliffLedgeM.Y)), A2_YawTo(FallM, CliffLedgeM));
			if (AutoT > 2.5f && Grab && Grab->IsCarrying()) Grab->SetDown(TEXT("autoplay: on the ledge"));
		}
		if (!C || !Grab || !Grab->IsCarrying() || Grab->GetHeld() != C)
		{
			const FVector At = C ? C->GetGripM() : (Pawn ? Pawn->GetPosM() : CliffLedgeM);
			if (C) C->Destroy();
			Creel.Reset();
			Kolbeinn.SetDown();
			Saved(Re::How::Pluck, At);
		}
	}
	if (bChanged && Ph == Re::Phase::Saved && Kolbeinn.GetHow() == Re::How::Hover) Saved(Re::How::Hover, CliffLedgeM);
	if (bChanged && Ph == Re::Phase::Hauled) Left();
}

void UDragonActTwoSubsystem::Saved(Re::How H, const FVector& AtM)
{
	bAutoplayPluck = false;
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this);
	// on the ledge (set down by him, or hauled up by his crew while he held him above the swell), coughing
	FVector L = H == Re::How::Pluck ? AtM : CliffLedgeM;
	if (GroundM(L.X, L.Y) < 0.3) L = CliffLedgeM;
	L.Z = GroundM(L.X, L.Y);
	if (SD)
	{
		SD->Cast(KolId, L, A2_YawTo(L, FallM), FName(TEXT("lying")), FName(TEXT("tiund_lagleader")));
		SD->SetCastHang(KolId, false);
	}
	const float Before = WS ? WS->GetRegard(KetillHarbour) : 0.f;
	if (WS)
	{
		WS->SetFlag(FName(TEXT("kolbeinn_saved")), 1);
		WS->SetFlag(FName(TEXT("kolbeinn.how")), H == Re::How::Hover ? 1 : 2);
		WS->AddRegard(KetillHarbour, KetillRegard);
	}
	UE_LOG(LogDragon, Display, TEXT("[Rescue] Kolbeinn saved by %s: on the ledge at (%.0f, %.0f), coughing; he looks at Gest for a long time and says nothing"),
		ANSI_TO_TCHAR(Re::HowName(H)), L.X, L.Y);
	UE_LOG(LogDragon, Display, TEXT("[Story] flag kolbeinn_saved=1 → ketill_regard %+.0f (%s %.1f -> %.1f: his crew are Ketill men; by %s)"), KetillRegard, *KetillHarbour.ToString(),
		Before, WS ? WS->GetRegard(KetillHarbour) : 0.f, ANSI_TO_TCHAR(Re::HowName(H)));
	bKolbeinnLive = false;
}

void UDragonActTwoSubsystem::Left()
{
	bAutoplayPluck = bAutoLeave = false;
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this))
	{
		SD->SetCastHang(KolId, false);
		SD->Cast(KolId, FVector(BoatM.X, BoatM.Y, 0.0), A2_YawTo(BoatM, KolRope.FootM), FName(TEXT("sit")), FName(TEXT("tiund_lagleader")));   // in his crew's færing
	}
	if (WS) WS->SetFlag(FName(TEXT("kolbeinn_left")), 1);
	UE_LOG(LogDragon, Display, TEXT("[Rescue] left: his crew haul Kolbeinn out half-drowned with a boathook into their færing at (%.0f, %.0f); he lives, and he doesn't forgive"), BoatM.X, BoatM.Y);
	UE_LOG(LogDragon, Display, TEXT("[Story] flag kolbeinn_left=1 → ketill_regard +0 (%s %.1f)"), *KetillHarbour.ToString(), WS ? WS->GetRegard(KetillHarbour) : 0.f);
	bKolbeinnLive = false;
}

void UDragonActTwoSubsystem::TickStorm(float Dt, ADragonPawn* Pawn)
{
	if (!Pawn || Run.Num() == 0) return;
	const FVector P = Pawn->GetPosM();
	double Best = 1e18;
	for (const FVector& R : Run) Best = FMath::Min(Best, FVector::Dist2D(P, R));
	if (Best > 3000.0) return;
	if ((StrikeT -= Dt) > 0.f) return;
	StrikeT = FMath::FRandRange(7.f, 12.f);
	DebugStrike();
}

void UDragonActTwoSubsystem::DebugStrike(const FVector* AtM)
{
	ADragonSky* Sky = ADragonSky::Get(this);
	ADragonPawn* Pawn = GetPawn();
	if (!Sky || !Pawn) return;
	// the reveal: a stroke into the sea off the face ahead of him, so the cliff, the colonies and the ropes stand out white
	const FVector P = Pawn->GetPosM();
	const FVector Fw = Pawn->GetVelocityM().GetSafeNormal2D().IsNearlyZero() ? FVector(0.0, -1.0, 0.0) : Pawn->GetVelocityM().GetSafeNormal2D();
	FVector At = AtM ? *AtM : P + Fw * FMath::FRandRange(350.f, 800.f) + FVector(FMath::FRandRange(-60.f, 140.f), FMath::FRandRange(-150.f, 150.f), 0.f);
	At.Z = GroundM(At.X, At.Y);
	Sky->StrikeNear(At * M, 1.2f);
	UE_LOG(LogDragon, Display, TEXT("[Storm] lightning reveal at (%.0f, %.0f), %.0f m from him: the face and the colonies lit white"), At.X, At.Y, FVector::Dist(At, P));
}

void UDragonActTwoSubsystem::DebugHoldFall(float ZM)
{
	if (!bKolbeinnLive) StoryCommand(TEXT("kolbeinn:part"));
	bFallHeld = true;
	HeldFallZ = ZM;
	const double F = FMath::Clamp(1.0 - ZM / FMath::Max(1.0, FallFromM.Z), 0.0, 1.0);
	const FVector K(FMath::Lerp(FallFromM.X, FallM.X, F), FMath::Lerp(FallFromM.Y, FallM.Y, F), ZM);
	if (UDragonSettlementDirector* SD = UDragonSettlementDirector::Get(this))
	{
		SD->SetCastHang(KolId, true, ZM - 1.0);
		SD->SetCastPose(KolId, K - FVector(0.0, 0.0, 1.0), A2_YawTo(FallFromM, FallM), EHuntAct::Lying);
	}
	DrawRopeOver(Ropes.Num(), KolRope, FMath::Lerp(KolRope.LipM, FallFromM, 0.85));   // the frayed end left hanging off the lip
	// the parted end whipping down after him, flung out from the face
	DrawRope(8 * Ropes.Num() + 7, K + FVector(0.0, 0.0, 0.5), K + FVector(2.5, 1.0, 3.0), 0.05f);
}

void UDragonActTwoSubsystem::DrawRopeOver(int32 Index, const FRope& R, const FVector& To)
{
	// over the top from the anchor to the lip draped on the ground (6 pieces, 0.3 m proud), then straight down the face to To
	const float Rad = R.Cast == KolId ? 0.05f : 0.045f;
	FVector Prev = R.AnchorM;
	for (int32 k = 1; k <= 6; ++k)
	{
		FVector P = FMath::Lerp(R.AnchorM, R.LipM, k / 6.0);
		if (k < 6) P.Z = FMath::Max(P.Z, GroundM(P.X, P.Y) + 0.3);
		DrawRope(8 * Index + k - 1, Prev, P, Rad);
		Prev = P;
	}
	DrawRope(8 * Index + 6, R.LipM, To, Rad);
}
