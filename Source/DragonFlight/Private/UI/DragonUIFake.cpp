#include "UI/DragonUIFake.h"
#include "DragonFlight.h"
#include "DragonDialogue.h"
#include "DragonIds.h"
#include "DragonPrompts.h"
#include "DragonReport.h"
#include "DragonSaveGame.h"
#include "UI/DragonUIStyle.h"
#include "UI/Hud/DragonHudHunt.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformTime.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"

// -UiFake (SYS_UI §14.4-14.5): believable view-models so the gallery and the nav test can run on a
// machine with no saves, no story past the test chapter and no hunters. Everything a player could
// read comes from the "ui.fake.*" rows of Content/UI/Strings/UI/data.csv (sample copy) or from the
// real place table (FDragonIds), so even the fake screens never show a World.json name.

namespace
{
	struct FFakeState
	{
		bool bInit = false;
		bool bOn = false;
		bool bSaga = true;
		EUiFakeScene Scene = EUiFakeScene::None;
		double Frozen = -1.0;
		double SceneStart = 0.0;
		uint32 SceneSerial = 1;     // bumps on every scene change, so the HUD's "new" animations replay
	};

	FFakeState& State()
	{
		static FFakeState S;
		if (!S.bInit)
		{
			S.bInit = true;
#if !UE_BUILD_SHIPPING
			FString Name;
			if (FParse::Value(FCommandLine::Get(), TEXT("UiFake="), Name))
			{
				S.bOn = true;
				EUiFakeScene Parsed = EUiFakeScene::None;
				if (FDragonUIFake::ParseScene(Name, Parsed)) S.Scene = Parsed;
				else UE_LOG(LogDragon, Warning, TEXT("[UI] -UiFake=%s: unknown scene (calm, objective, prompt, toasts, subtitles, cutscene, aim, ground, hurt, arrival, everything)"), *Name);
			}
			else if (FParse::Param(FCommandLine::Get(), TEXT("UiFake")))
			{
				S.bOn = true;
			}
			if (S.bOn) UE_LOG(LogDragon, Log, TEXT("[UI] fake data on (scene %s)"), FDragonUIFake::SceneName(S.Scene));
#endif
			S.SceneStart = FPlatformTime::Seconds();
		}
		return S;
	}

	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }

	FText Place(const TCHAR* Id)
	{
		const FText T = FDragonIds::Display(FName(Id));
		return T.IsEmpty() ? FText::FromString(Id) : T;
	}

	/** Scene time: frozen for shots, else seconds since the scene was chosen. */
	double SceneTime(double RealTime)
	{
		const FFakeState& S = State();
		return S.Frozen >= 0.0 ? S.Frozen : FMath::Max(0.0, RealTime - S.SceneStart);
	}

	/** Loops 0..1 over Period (a hold that fills, a skip ring) unless frozen, where it holds Frozen01. */
	float Cycle(double T, float Period, float Frozen01)
	{
		return State().Frozen >= 0.0 ? Frozen01 : (float)FMath::Fmod(T, (double)Period) / Period;
	}

	bool Has(EUiFakeScene Scene)
	{
		const EUiFakeScene S = State().Scene;
		return S == Scene || S == EUiFakeScene::Everything;
	}

	// --- a believable save thumbnail: dusk over a sound, an island ridge, the sun low ------------

	/** Cheap value noise for the ridge line (deterministic per seed). */
	float Ridge(float X, uint32 Seed)
	{
		float Sum = 0.f, Amp = 1.f, Freq = 1.f / 90.f;
		for (int32 O = 0; O < 4; ++O)
		{
			const float P = X * Freq + Seed * 13.37f + O * 7.1f;
			const int32 I = FMath::FloorToInt(P);
			const float F = P - I;
			auto H = [Seed, O](int32 N) { uint32 V = (uint32)N * 374761393u + Seed * 668265263u + O * 2246822519u; V = (V ^ (V >> 13)) * 1274126177u; return ((V >> 8) & 0xFFFF) / 65535.f; };
			const float S = F * F * (3.f - 2.f * F);
			Sum += FMath::Lerp(H(I), H(I + 1), S) * Amp;
			Amp *= 0.5f;
			Freq *= 2.1f;
		}
		return Sum / 1.875f;
	}

	TArray<uint8> MakeThumbnail(uint32 Seed)
	{
		static TMap<uint32, TArray<uint8>> Cache;
		if (const TArray<uint8>* Hit = Cache.Find(Seed)) return *Hit;
		constexpr int32 W = 480, H = 270;
		TArray<FColor> Px;
		Px.SetNumUninitialized(W * H);
		const float Horizon = 150.f + (Seed % 3) * 10.f;
		const float SunX = 120.f + (Seed * 97 % 260), SunY = Horizon - 26.f - (Seed % 4) * 6.f;
		const FLinearColor SkyTop(0.06f, 0.09f, 0.16f), SkyLow(0.78f, 0.47f, 0.26f), Sea(0.04f, 0.08f, 0.11f), Land(0.03f, 0.04f, 0.05f);
		for (int32 Y = 0; Y < H; ++Y)
		{
			for (int32 X = 0; X < W; ++X)
			{
				FLinearColor C;
				const float RidgeY = Horizon - 8.f - Ridge((float)X, Seed) * (46.f + (Seed % 5) * 6.f) * FMath::Clamp(1.f - FMath::Abs(X - 300.f + (Seed % 7) * 20.f) / 260.f, 0.f, 1.f);
				if (Y < Horizon)
				{
					const float T = FMath::Pow((float)Y / Horizon, 1.6f);
					C = FMath::Lerp(SkyTop, SkyLow, T);
					const float D = FVector2f(X - SunX, Y - SunY).Size();
					C += FLinearColor(1.f, 0.8f, 0.55f) * (FMath::Clamp(1.f - D / 11.f, 0.f, 1.f) * 0.9f + FMath::Exp(-D / 60.f) * 0.25f);
					if (Y > RidgeY) C = FMath::Lerp(C, Land, 0.92f);
				}
				else
				{
					const float T = (float)(Y - Horizon) / (H - Horizon);
					C = FMath::Lerp(SkyLow * 0.45f + Sea * 0.55f, Sea, FMath::Pow(T, 0.5f));
					// the sun's path on the water: broken by the swell
					const float Glint = FMath::Exp(-FMath::Abs(X - SunX) / (8.f + 40.f * T)) * (0.5f + 0.5f * FMath::Sin(Y * 1.7f + X * 0.05f));
					C += FLinearColor(1.f, 0.75f, 0.45f) * Glint * 0.35f * (1.f - T);
				}
				Px[Y * W + X] = C.ToFColor(true);
			}
		}
		TArray<uint8> Jpeg;
		IImageWrapperModule& IW = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
		TSharedPtr<IImageWrapper> J = IW.CreateImageWrapper(EImageFormat::JPEG);
		if (J.IsValid() && J->SetRaw(Px.GetData(), Px.Num() * sizeof(FColor), W, H, ERGBFormat::BGRA, 8))
		{
			const TArray64<uint8> Data = J->GetCompressed(85);
			Jpeg.Append(Data.GetData(), (int32)Data.Num());
		}
		Cache.Add(Seed, Jpeg);
		return Jpeg;
	}

	// --- sample sagas ------------------------------------------------------------------------------

	struct FFakeSave
	{
		EDragonSaveKind Kind;
		int32 Index;
		const TCHAR* Label;         // ui.fake.label.* or nullptr
		int32 Chapter;
		const TCHAR* Region;
		int64 Day;
		float Hours;
		float PlayedS;
		double AgoHours;
		float Pct;
	};

	// Saga I is a player mid-Act I; saga II a short second try; saga III is free (FirstFreeSaga).
	const FFakeSave GSaga1[] =
	{
		{ EDragonSaveKind::Auto, 0, nullptr, 3, TEXT("isle_lundr"), 6, 18.3f, 25920.f, 2.0, 38.f },
		{ EDragonSaveKind::Auto, 2, nullptr, 3, TEXT("isle_vardey"), 6, 15.1f, 24480.f, 3.2, 37.f },
		{ EDragonSaveKind::Rest, 1, nullptr, 2, TEXT("isle_mavastakkr"), 5, 22.6f, 21900.f, 26.0, 31.f },
		{ EDragonSaveKind::Auto, 1, nullptr, 2, TEXT("isle_vardey"), 4, 19.9f, 17400.f, 76.0, 27.f },
		{ EDragonSaveKind::Manual, 0, TEXT("ui.fake.label.camp"), 2, TEXT("isle_vardey"), 4, 14.0f, 16200.f, 79.5, 26.f },
	};
	const FFakeSave GSaga2[] =
	{
		{ EDragonSaveKind::Auto, 0, nullptr, 1, TEXT("isle_hvitserkr"), 1, 7.4f, 3900.f, 74.0, 6.f },
		{ EDragonSaveKind::Manual, 1, TEXT("ui.fake.label.cairn"), 0, TEXT("isle_kistan"), 0, 5.2f, 900.f, 98.0, 2.f },
	};

	void Sagas(int32 Saga, const FFakeSave*& Out, int32& Num)
	{
		Out = nullptr;
		Num = 0;
		if (Saga == 1) { Out = GSaga1; Num = UE_ARRAY_COUNT(GSaga1); }
		else if (Saga == 2) { Out = GSaga2; Num = UE_ARRAY_COUNT(GSaga2); }
	}

	FText ChapterTitle(int32 N)
	{
		return Str(*FString::Printf(TEXT("ui.fake.ch.%d"), N));
	}

	FText ChapterLine(int32 N)
	{
		FFormatNamedArguments A;
		A.Add(TEXT("title"), ChapterTitle(N));
		if (N <= 0) return FDragonStrings::Format(TEXT("ui.data.prologue_line"), A);
		A.Add(TEXT("numeral"), FDragonUIFormat::Roman(N));
		return FDragonStrings::Format(TEXT("ui.data.chapter_line"), A);
	}

	FUiSaveRow MakeRow(int32 Saga, const FFakeSave& F, bool bLatest)
	{
		static const TCHAR* const Kinds[] = { TEXT("auto"), TEXT("rest"), TEXT("manual") };
		FUiSaveRow R;
		R.Slot = FString::Printf(TEXT("saga%d_%s%d"), Saga, Kinds[(int32)F.Kind], F.Index);
		FDragonSaveHeader& H = R.Header;
		H.Saga = Saga;
		H.Kind = F.Kind;
		H.Index = F.Index;
		H.Reason = F.Kind == EDragonSaveKind::Manual ? EDragonSaveReason::Manual : F.Kind == EDragonSaveKind::Rest ? EDragonSaveReason::Rest : EDragonSaveReason::Checkpoint;
		H.Label = F.Label ? Str(F.Label).ToString() : FString();
		H.ChapterId = FName(*FString::Printf(TEXT("ch%02d"), F.Chapter));
		H.ChapterTitle = ChapterTitle(F.Chapter).ToString();
		H.RegionId = FName(F.Region);
		H.Day = F.Day;
		H.Hours = F.Hours;
		H.PlaytimeSeconds = F.PlayedS;
		// Relative to now (whole minutes), so "2 h ago" reads the same in every gallery run.
		const FDateTime Now = FDateTime::UtcNow();
		const FDateTime Minute(Now.GetYear(), Now.GetMonth(), Now.GetDay(), Now.GetHour(), Now.GetMinute());
		H.RealDate = Minute - FTimespan::FromHours(F.AgoHours);
		H.Difficulty = Saga == 2 ? TEXT("gentle") : TEXT("watchful");
		H.CompletionPct = F.Pct;
		H.BuildId = DragonReport::BuildId();
		H.ThumbnailJpeg = MakeThumbnail((uint32)(Saga * 16 + (int32)F.Kind * 5 + F.Index));
		R.bLatest = bLatest;
		return R;
	}

	FUiInjury Injury(EUiInjury Kind, const TCHAR* Key, float Remaining)
	{
		FUiInjury I;
		I.Kind = Kind;
		I.Name = Str(Key);
		I.Remaining01 = Remaining;
		return I;
	}

	FUiConditionView HurtCondition()
	{
		FUiConditionView C;
		C.Vigour01 = 0.42f;
		C.VigourGhost01 = 0.58f;
		C.bMending = false;
		C.Bind01 = 0.3f;
		C.Injuries.Add(Injury(EUiInjury::TornMembrane, TEXT("ui.fake.injury.torn"), 0.7f));
		C.Injuries.Add(Injury(EUiInjury::Soaked, TEXT("ui.data.injury.soaked"), 0.45f));
		return C;
	}

	FDragonSubtitle Line(const TCHAR* SpeakerKey, FName SpeakerId, const TCHAR* TextKey, int32 Colour, float Age)
	{
		FDragonSubtitle L;
		L.LineId = FName(TextKey);
		L.SpeakerId = SpeakerId;
		L.Speaker = Str(SpeakerKey);
		L.Text = Str(TextKey);
		L.ColourIdx = Colour;
		L.Alpha = 1.f;
		L.Age = Age;
		L.Duration = 5.f;
		return L;
	}
}

// ------------------------------------------------------------------------------------------------

bool FDragonUIFake::IsOn()
{
#if UE_BUILD_SHIPPING
	return false;
#else
	return State().bOn;
#endif
}

void FDragonUIFake::SetOn(bool bOn)
{
#if !UE_BUILD_SHIPPING
	FFakeState& S = State();
	if (S.bOn == bOn) return;
	S.bOn = bOn;
	UE_LOG(LogDragon, Log, TEXT("[UI] fake data %s"), bOn ? TEXT("on") : TEXT("off"));
#endif
}

EUiFakeScene FDragonUIFake::GetScene()
{
	return IsOn() ? State().Scene : EUiFakeScene::None;
}

void FDragonUIFake::SetScene(EUiFakeScene Scene)
{
	FFakeState& S = State();
	if (S.Scene == Scene) return;
	S.Scene = Scene;
	S.SceneStart = FPlatformTime::Seconds();
	++S.SceneSerial;
}

bool FDragonUIFake::ParseScene(const FString& Name, EUiFakeScene& Out)
{
	const FString N = Name.TrimStartAndEnd().ToLower();
	for (int32 I = 0; I <= (int32)EUiFakeScene::Captive; ++I)   // the M2 hunt scenes follow Everything
	{
		if (N == SceneName((EUiFakeScene)I))
		{
			Out = (EUiFakeScene)I;
			return true;
		}
	}
	// the shot names' short forms (ui_hud_subs, ui_hud_full)
	if (N == TEXT("subs")) { Out = EUiFakeScene::Subtitles; return true; }
	if (N == TEXT("full") || N == TEXT("all")) { Out = EUiFakeScene::Everything; return true; }
	if (N == TEXT("off")) { Out = EUiFakeScene::None; return true; }
	return false;
}

const TCHAR* FDragonUIFake::SceneName(EUiFakeScene Scene)
{
	switch (Scene)
	{
	case EUiFakeScene::None: return TEXT("none");
	case EUiFakeScene::Calm: return TEXT("calm");
	case EUiFakeScene::Objective: return TEXT("objective");
	case EUiFakeScene::Prompt: return TEXT("prompt");
	case EUiFakeScene::Toasts: return TEXT("toasts");
	case EUiFakeScene::Subtitles: return TEXT("subtitles");
	case EUiFakeScene::Cutscene: return TEXT("cutscene");
	case EUiFakeScene::Aim: return TEXT("aim");
	case EUiFakeScene::Ground: return TEXT("ground");
	case EUiFakeScene::Hurt: return TEXT("hurt");
	case EUiFakeScene::Arrival: return TEXT("arrival");
	case EUiFakeScene::Everything: return TEXT("everything");
	case EUiFakeScene::Near: return TEXT("near");
	case EUiFakeScene::Hunted: return TEXT("hunted");
	case EUiFakeScene::Snared: return TEXT("snared");
	case EUiFakeScene::Pinned: return TEXT("pinned");
	case EUiFakeScene::Captive: return TEXT("captive");
	default: return TEXT("?");
	}
}

void FDragonUIFake::SetFrozenTime(double T)
{
	State().Frozen = T;
}

void FDragonUIFake::SetSagaMode(bool bSaga)
{
	State().bSaga = bSaga;
}

bool FDragonUIFake::IsSagaMode()
{
	return State().bSaga;
}

// ------------------------------------------------------------------------------------------------
// HUD
// ------------------------------------------------------------------------------------------------

void FDragonUIFake::FillHud(FUiHudFrame& Frame, double RealTime)
{
	if (!IsOn()) return;
	FFakeState& S = State();
	const EUiFakeScene Scene = S.Scene;
	if (Scene == EUiFakeScene::None) return;
	const double T = SceneTime(RealTime);
	const uint32 Serial = 0xFA4E0000u + S.SceneSerial * 16u;
	const FVector2D V = Frame.ViewSize;
	Frame.bFake = true;
	Frame.bValid = true;
	Frame.bSaga = S.bSaga;

	// Every scene sits over Varðey in the saga, so the region and clock read as the game will.
	Frame.Region.IslandId = FName(TEXT("isle_vardey"));
	Frame.Region.Name = Place(TEXT("isle_vardey"));
	Frame.Region.Gloss = FDragonIds::Gloss(Frame.Region.IslandId);
	Frame.Region.bOver = true;
	Frame.Region.DistanceKm = 0.f;
	// The tell goes through the model's own sentence format, so the gallery shows what a saga shows.
	if (S.bSaga)
	{
		FFormatNamedArguments TellArgs;
		TellArgs.Add(TEXT("name"), Str(TEXT("ui.fake.tell")));
		Frame.Region.Tell = FDragonStrings::Format(TEXT("ui.hud.tell.format"), TellArgs);
	}
	else Frame.Region.Tell = FText::GetEmpty();
	Frame.Clock.bSaga = S.bSaga;
	Frame.Clock.Day = S.bSaga ? 6 : 0;
	Frame.Clock.WindFromDeg = 250.f;
	Frame.Clock.WindMS = 7.5f;

	// Calm clears what the real frame may carry, so the shot shows the quiet HUD only.
	if (Scene == EUiFakeScene::Calm)
	{
		Frame.Objective = FUiObjectiveView();
		Frame.Markers.Reset();
		Frame.Prompts = FUiPromptView();
		Frame.Toasts.Reset();
		Frame.Subtitles = FUiSubtitleView();
		Frame.Condition = FUiConditionView();
		return;
	}

	if (Has(EUiFakeScene::Objective))
	{
		FUiObjectiveView& O = Frame.Objective;
		O.Objective.Chapter = Str(TEXT("ui.fake.obj.chapter"));
		O.Objective.Line = Str(TEXT("ui.fake.obj.line"));
		O.Objective.Sub = Str(TEXT("ui.fake.obj.sub"));
		O.Objective.Directions = Str(TEXT("ui.fake.obj.directions"));
		O.Objective.bHasTarget = true;
		O.Objective.bDone = false;
		O.Objective.Serial = Serial + 1;
		O.DistanceM = ObjectiveDistanceM;
		O.BearingDeg = FMath::Fmod(Frame.Flight.HeadingDeg + 18.f + 360.f, 360.f);
		O.DeltaHeightM = -60.f;
		O.bTold = false;

		Frame.Markers.Reset();
		FUiMarkerView Camp;
		Camp.Id = FName(TEXT("fake_camp"));
		Camp.Kind = EDragonMarkerKind::Story;
		Camp.Label = Str(TEXT("ui.fake.marker.camp"));
		Camp.ScreenPos = FVector2D(V.X * 0.585, V.Y * 0.47);
		Camp.bOnScreen = true;
		Camp.DistanceM = ObjectiveDistanceM;
		Camp.BearingDeg = O.BearingDeg;
		Camp.CompassOffsetDeg = 18.f;
		Camp.Alpha = 1.f;
		Frame.Markers.Add(Camp);
		FUiMarkerView Cairn;
		Cairn.Id = FName(TEXT("fake_cairn"));
		Cairn.Kind = EDragonMarkerKind::Place;
		Cairn.Label = Str(TEXT("ui.fake.marker.cairn"));
		Cairn.Icon = FName(TEXT("marker.place"));
		Cairn.ScreenPos = FVector2D(64.0 + 20.0, V.Y * 0.52);
		Cairn.bOnScreen = false;
		Cairn.EdgeAngleRad = PI;      // pinned to the left edge, pointing left
		Cairn.DistanceM = 5200.f;
		Cairn.BearingDeg = FMath::Fmod(Frame.Flight.HeadingDeg + 262.f, 360.f);
		Cairn.CompassOffsetDeg = -98.f;
		Cairn.Alpha = 0.85f;
		Frame.Markers.Add(Cairn);
	}

	if (Has(EUiFakeScene::Prompt))
	{
		FUiPromptView& P = Frame.Prompts;
		P.bHasPrimary = true;
		P.Primary = FDragonPrompt();
		P.Primary.Source = FName(TEXT("fake"));
		P.Primary.Text = Str(TEXT("ui.fake.prompt.land"));
		P.Primary.Action = FName(TEXT("Land"));
		P.Primary.Hold = Cycle(T, 1.8f, 0.62f);
		P.Primary.Priority = EDragonPromptPriority::Movement;
		P.bHasSecondary = true;
		P.Secondary = FDragonPrompt();
		P.Secondary.Source = FName(TEXT("fake2"));
		P.Secondary.Text = Str(TEXT("ui.fake.prompt.perch"));
		P.Secondary.Action = FName(TEXT("Interact"));
		P.Secondary.bBlocked = true;
		P.Secondary.Reason = Str(TEXT("ui.fake.prompt.too_fast"));
		P.Secondary.Priority = EDragonPromptPriority::Story;
		P.Serial = Serial + 2;
	}

	if (Has(EUiFakeScene::Toasts))
	{
		Frame.Toasts.Reset();
		const bool bFrozen = S.Frozen >= 0.0;
		auto Add = [&](uint32 Id, const TCHAR* Kind, FText L1, FText L2, float Offset, int32 Count)
		{
			FUiToastView Tv;
			Tv.Id = 0xFA4E7000u + Id;
			Tv.Kind = FName(Kind);
			Tv.Line1 = MoveTemp(L1);
			Tv.Line2 = MoveTemp(L2);
			Tv.Duration = 6.f;
			// frozen: three toasts at different ages; live: they cycle in and out every 8 s
			Tv.Age = bFrozen ? FMath::Max(0.3f, (float)T - Offset) : (float)FMath::Fmod(FMath::Max(0.0, T - Offset), 8.0);
			Tv.Count = Count;
			if (Tv.Age < Tv.Duration) Frame.Toasts.Add(Tv);
		};
		Add(1, TEXT("discovery"), Str(TEXT("ui.fake.toast.discovered")), Place(TEXT("isle_mavastakkr")), 0.f, 1);
		Add(2, TEXT("saga"), Str(TEXT("ui.fake.toast.saga")), Str(TEXT("ui.fake.toast.saga2")), 0.6f, 1);
		Add(3, TEXT("wildlife"), Str(TEXT("ui.fake.toast.wildlife")), Str(TEXT("ui.fake.toast.gannet")), 1.2f, 2);
		Frame.bSaving = true;
	}

	if (Has(EUiFakeScene::Subtitles) || Scene == EUiFakeScene::Cutscene)
	{
		FUiSubtitleView& Sv = Frame.Subtitles;
		Sv = FUiSubtitleView();
		const FName Mor(TEXT("mor")), Solvi(TEXT("solvi"));
		if (Scene == EUiFakeScene::Cutscene)
		{
			Sv.Lines.Add(Line(TEXT("ui.fake.speaker.mor"), Mor, TEXT("ui.fake.sub.mor2"), 0, 1.2f));
			Sv.OffscreenSide.Add(0);
		}
		else
		{
			Sv.Lines.Add(Line(TEXT("ui.fake.speaker.mor"), Mor, TEXT("ui.fake.sub.mor1"), 0, 2.4f));
			Sv.Lines.Add(Line(TEXT("ui.fake.speaker.solvi"), Solvi, TEXT("ui.fake.sub.solvi1"), 2, 0.8f));
			Sv.OffscreenSide.Add(0);
			Sv.OffscreenSide.Add(-1);      // Sǫlvi is behind the camera, to the left
		}
		Sv.bHasCard = true;
		Sv.Card.SpeakerId = Mor;
		Sv.Card.Name = Str(TEXT("ui.fake.speaker.mor"));
		Sv.Card.Role = Str(TEXT("ui.fake.speaker.mor_role"));
		Sv.Card.Age = 1.0f;
		Sv.Card.Duration = 3.5f;
	}

	if (Scene == EUiFakeScene::Cutscene)
	{
		Frame.Cinema.bScene = true;
		Frame.Cinema.Letterbox01 = 1.f;
		Frame.Cinema.Fade01 = 0.f;
		Frame.Cinema.bSkipPrompt = true;
		Frame.Cinema.SkipHold01 = Cycle(T, 2.f, 0.6f);
	}

	if (Has(EUiFakeScene::Aim))
	{
		Frame.Flight.bValid = true;
		Frame.Flight.bAiming = true;
		Frame.Flight.MaxShots = 6;
		Frame.Flight.Shots = 4;
		Frame.Flight.ShotRecharge01 = Cycle(T, 2.5f, 0.55f);
	}

	if (Scene == EUiFakeScene::Ground)
	{
		Frame.Flight.bValid = true;
		Frame.Flight.bGrounded = true;
		Frame.Flight.bAiming = false;
		Frame.Flight.SpeedMS = 2.4f;
		Frame.Flight.AglM = 0.f;
		Frame.Flight.ModeName = Str(TEXT("ui.fake.mode.walk"));
		Frame.Prompts.bHasPrimary = true;
		Frame.Prompts.Primary = FDragonPrompt();
		Frame.Prompts.Primary.Source = FName(TEXT("fake"));
		Frame.Prompts.Primary.Text = Str(TEXT("ui.fake.prompt.takeoff"));
		Frame.Prompts.Primary.Action = FName(TEXT("Climb"));
		Frame.Prompts.bHasSecondary = false;
		Frame.Prompts.Serial = Serial + 3;
	}

	if (Has(EUiFakeScene::Hurt))
	{
		Frame.Condition = HurtCondition();
		Frame.Flight.Health = 42.f;
	}

	if (Has(EUiFakeScene::Arrival))
	{
		// a new serial per scene activation: the banner plays once, on its own clock
		Frame.Region.ArrivalSerial = Serial + 4;
		Frame.Region.bArrivalFirstVisit = true;
	}

	// M2: the hunt scenes (near, hunted, snared, pinned, captive) on the scene's own (freezable) clock.
	FDragonUIFakeHunt::Fill(SceneName(Scene), T, Frame);
}

// ------------------------------------------------------------------------------------------------
// Front end
// ------------------------------------------------------------------------------------------------

void FDragonUIFake::FillSlots(int32 Saga, EDragonSlotsMode Mode, TArray<FUiSaveRow>& Out)
{
	// Rows carry headers only; FDragonUIData formats them exactly as it formats real ones.
	Out.Reset();
	const FFakeSave* Saves = nullptr;
	int32 Num = 0;
	Sagas(Saga, Saves, Num);
	if (Mode == EDragonSlotsMode::Save)
	{
		for (int32 I = 0; I < 5; ++I)
		{
			const FFakeSave* Found = nullptr;
			for (int32 K = 0; K < Num; ++K)
			{
				if (Saves[K].Kind == EDragonSaveKind::Manual && Saves[K].Index == I) Found = &Saves[K];
			}
			if (Found)
			{
				Out.Add(MakeRow(Saga, *Found, false));
			}
			else
			{
				FUiSaveRow Empty;
				Empty.bEmpty = true;
				Empty.Header.Saga = Saga;
				Empty.Header.Kind = EDragonSaveKind::Manual;
				Empty.Header.Index = I;
				Out.Add(Empty);
			}
		}
		return;
	}
	for (int32 K = 0; K < Num; ++K) Out.Add(MakeRow(Saga, Saves[K], K == 0));
}

FUiSagaSummary FDragonUIFake::FillSaga(int32 Saga)
{
	FUiSagaSummary S;
	S.Saga = Saga;
	const FFakeSave* Saves = nullptr;
	int32 Num = 0;
	Sagas(Saga, Saves, Num);
	if (Num == 0) return S;
	const FUiSaveRow Latest = MakeRow(Saga, Saves[0], true);
	S.bExists = true;
	S.LatestSlot = Latest.Slot;
	S.ChapterLine = ChapterLine(Saves[0].Chapter);
	S.Place = Place(Saves[0].Region);
	FFormatNamedArguments A;
	A.Add(TEXT("day"), FText::AsNumber(Saves[0].Day));
	A.Add(TEXT("played"), FDragonUIFormat::Playtime(Saves[0].PlayedS));
	A.Add(TEXT("ago"), FDragonUIFormat::Ago(Latest.Header.RealDate));
	S.Meta = FDragonStrings::Format(TEXT("ui.data.meta"), A);
	S.Difficulty = Str(Saga == 2 ? TEXT("ui.data.diff.gentle") : TEXT("ui.data.diff.watchful"));
	S.CompletionPct = Saves[0].Pct;
	return S;
}

void FDragonUIFake::FillChapters(TArray<FUiChapterCard>& Out)
{
	// The gallery's state (IMPL_M1C §9.1 ui_chapters): the Prologue and I done, II played, III
	// reached, IV-XI locked.
	Out.Reset();
	for (int32 N = 0; N <= 11; ++N)
	{
		FUiChapterCard C;
		C.Id = FName(*FString::Printf(TEXT("ch%02d"), N));
		C.Number = N;
		C.Numeral = N == 0 ? Str(TEXT("ui.data.prologue")) : FDragonUIFormat::Roman(N);
		C.Title = ChapterTitle(N);
		C.State = N <= 1 ? EUiChapterState::Done : N == 2 ? EUiChapterState::Played : N == 3 ? EUiChapterState::Reached : EUiChapterState::Locked;
		if (C.State != EUiChapterState::Locked)
		{
			C.Blurb = Str(*FString::Printf(TEXT("ui.fake.ch.%d.blurb"), N));
			FFormatNamedArguments A;
			A.Add(TEXT("lore"), FText::FromString(FString::Printf(TEXT("%d/%d"), FMath::Min(N + 2, 7), 7)));
			A.Add(TEXT("wild"), FText::FromString(FString::Printf(TEXT("%d/%d"), N == 3 ? 1 : 5, 5)));
			C.Counts = FDragonStrings::Format(TEXT("ui.fake.chapter_counts"), A);
		}
		const FString Art = FString::Printf(TEXT("Chapters/Ch%02d.jpg"), N);
		if (FPaths::FileExists(FPaths::ProjectContentDir() / TEXT("UI") / Art)) C.ArtPath = Art;
		Out.Add(C);
	}
}

FUiJourneyView FDragonUIFake::FillJourney()
{
	FUiJourneyView J;
	const FFakeState& S = State();
	J.bSaga = S.bSaga;
	J.bOpenSkies = !S.bSaga;
	if (!S.bSaga)
	{
		J.Eyebrow = Str(TEXT("ui.data.journey.free_eyebrow"));
		J.Line = Str(TEXT("ui.data.journey.free_line"));
		J.Sub = Str(TEXT("ui.data.journey.free_sub"));
		J.bCanSave = false;
		J.SaveBlockedWhy = Str(TEXT("ui.data.save_blocked.free"));
		return J;
	}
	J.Eyebrow = Str(TEXT("ui.fake.obj.chapter"));
	J.Line = Str(TEXT("ui.fake.obj.line"));
	J.Sub = Str(TEXT("ui.fake.obj.sub"));
	J.Condition.Vigour01 = 0.86f;
	J.Condition.VigourGhost01 = 0.86f;
	J.Condition.bMending = true;
	J.Condition.Injuries.Add(Injury(EUiInjury::TornMembrane, TEXT("ui.fake.injury.torn"), 0.35f));
	J.ConditionNote = Str(TEXT("ui.fake.condition_note"));
	FFormatNamedArguments A;
	A.Add(TEXT("day"), FText::AsNumber(6));
	A.Add(TEXT("played"), FDragonUIFormat::Playtime(25920.f));
	A.Add(TEXT("pct"), FText::AsNumber(38));
	J.SagaStats = FDragonStrings::Format(TEXT("ui.data.journey.stats_charted"), A);
	J.Counts = Str(TEXT("ui.fake.counts"));
	J.bCanSave = true;
	J.bCanRest = false;
	J.LastSavedAgo = FDragonUIFormat::Ago(FDateTime::UtcNow() - FTimespan::FromMinutes(4.0));
	return J;
}

// ------------------------------------------------------------------------------------------------
// DF.UiFake (non-Shipping)
// ------------------------------------------------------------------------------------------------

#if !UE_BUILD_SHIPPING
namespace
{
	void UiFakeCommand(const TArray<FString>& Args, UWorld* World)
	{
		if (Args.Num() == 0)
		{
			FDragonUIFake::SetOn(!FDragonUIFake::IsOn());
			UE_LOG(LogDragon, Display, TEXT("[UI] DF.UiFake: fake data %s (scene %s)"), FDragonUIFake::IsOn() ? TEXT("on") : TEXT("off"), FDragonUIFake::SceneName(State().Scene));
			return;
		}
		const FString A0 = Args[0].ToLower();
		if (A0 == TEXT("off"))
		{
			FDragonUIFake::SetScene(EUiFakeScene::None);
			FDragonUIFake::SetOn(false);
			FDragonUIFake::SetFrozenTime(-1.0);
			return;
		}
		if (A0 == TEXT("skies") || A0 == TEXT("saga"))
		{
			FDragonUIFake::SetSagaMode(A0 == TEXT("saga"));
			UE_LOG(LogDragon, Display, TEXT("[UI] DF.UiFake: fake play mode %s"), *A0);
			return;
		}
		EUiFakeScene Scene = EUiFakeScene::None;
		if (!FDragonUIFake::ParseScene(A0, Scene))
		{
			UE_LOG(LogDragon, Warning, TEXT("[UI] DF.UiFake <calm|objective|prompt|toasts|subtitles|cutscene|aim|ground|hurt|arrival|everything|none|off|saga|skies>"));
			return;
		}
		FDragonUIFake::SetOn(true);
		FDragonUIFake::SetScene(Scene);
		FDragonUIFake::SetFrozenTime(-1.0);
		UE_LOG(LogDragon, Display, TEXT("[UI] DF.UiFake: scene %s"), FDragonUIFake::SceneName(Scene));
	}

	FAutoConsoleCommandWithWorldAndArgs GCmdUiFake(TEXT("DF.UiFake"),
		TEXT("DF.UiFake <scene>|off|saga|skies: sample HUD scenes and front-end data (calm, objective, prompt, toasts, subtitles, cutscene, aim, ground, hurt, arrival, everything)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&UiFakeCommand));
}
#endif
