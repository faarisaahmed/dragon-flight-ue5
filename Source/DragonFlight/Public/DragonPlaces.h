#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Core/DragonApproachCore.h"
#include "Core/DragonPerchCore.h"
#include "DragonPlaces.generated.h"

class ADragonPawn;

/**
 * What is near him (ROADMAP M4 "DragonPlaces.* (perch, viewpoint, stone and cairn proximity at 4 Hz)", "Perch points
 * and perch-and-listen (Listen beats and ambient barks)", "Approach gently"; IMPL_M4 §11.3). On ADragonPawn, ticked by
 * the pawn after it moved (TickPlaces). Reads UDragonPlacesSubsystem's index through DragonCore::Perch.
 *
 *   Probe (4 Hz)     the nearest perch, viewpoint, picture stone, cairn and story lair within 300 m and the settlement
 *                    he is in (+150 m); the perch assist's candidate (flying < 30 m/s within 25 m of a reachable top).
 *   Islanders        one watcher per settlement (DragonCore::Approach::Islander) measured from its centre: Calm, Alert
 *                    (people stop and stare), Flee (doors bar). The roofs' listeners also hear a thump on the roof.
 *   Listen           perched on a "listen" roof (or any roof perch inside a settlement), arrived quietly and still: a
 *                    Listen beat of three lines from the settlement's pool (UDragonDialogueSubsystem::SayText). A loud
 *                    arrival hushes the house for a minute.
 *   Barks            near a settlement, low and slow: the village's own life, or the alarm when they bolt.
 *
 * Logs: "[Places] near perch=... view=... stone=... cairn=... lair=... in=..." when the set changes (with telemetry),
 * "[Listen] <perch> <pool>: <line>", "[Listen] <perch>: hushed (loudness ...)", "[Bark] <key>: <text>",
 * "[Approach] <settlement> islanders <level> (loudness ..., ... m)" on every change of level.
 */
UCLASS(ClassGroup = (Dragon), meta = (BlueprintSpawnableComponent))
class DRAGONFLIGHT_API UDragonPlacesComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UDragonPlacesComponent();
	virtual void BeginPlay() override;

	/** Every pawn frame (the probe itself runs at 4 Hz). */
	void TickPlaces(float Dt);

	/** The perch assist's candidate now (flying, slow, near a reachable top), nullptr when none. */
	const DragonCore::Places::Place* GetAssistPerch() const { return AssistPerch; }
	/** Still on the perch he landed on: within its radius + 2.5 m. True when he is not perched on a known place. */
	bool IsOnPerchTop(const FVector& PosM) const;
	const DragonCore::Perch::ProbeResult& GetProbe() const { return Probe; }
	/** The islanders of the settlement he is in (Calm when he is in none). */
	DragonCore::Approach::Level GetIslanderLevel() const { return Islanders.Get(); }
	/** Lines said this session by perch-and-listen (the shots check it). */
	int32 GetListenLines() const { return ListenLines; }
	FString GetLastLine() const { return LastLine; }
	/** Shots: the next listen line comes at once (the shot is short), the beat otherwise as in play. */
	void SetListenHurry(bool bOn) { bHurry = bOn; }

private:
	ADragonPawn* GetPawn() const;
	void RunProbe();
	void Say(const std::string& Key, float Seconds, const TCHAR* Tag);

	DragonCore::Perch::ProbeResult Probe;
	const DragonCore::Places::Place* AssistPerch = nullptr;
	const DragonCore::Places::Place* PerchedOn = nullptr;
	DragonCore::Approach::Watcher Islanders;
	DragonCore::Approach::Level LastLevel = DragonCore::Approach::Level::Calm;
	const DragonCore::Places::Settlement* LastSettlement = nullptr;
	DragonCore::Perch::Listener Listener;
	DragonCore::Perch::Barker Barker;
	float ProbeT = 0.f;
	float Accum = 0.f;
	float RoofThumpS = 0.f;   // a loud landing on a roof: the house heard it (seconds left)
	int32 ListenLines = 0;
	FString LastLine;
	FString LastNear;
	bool bTelemetry = false;
	bool bHurry = false;
};
