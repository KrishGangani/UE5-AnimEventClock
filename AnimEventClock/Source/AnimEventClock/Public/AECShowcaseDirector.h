// P06 AnimEventClock (showcase) - runs the Showcase's schedule, for a rendered sequence or a live take. Media only.

#pragma once

#include "AECShowcaseMannequin.h"
#include "GameFramework/Actor.h"
#include "AECShowcaseDirector.generated.h"

class APlayerController;
class UCameraComponent;
class UCanvas;

/**
 * Tells every mannequin the schedule time once per frame, before the animation. The schedule is plain game time counted
 * from a restart, so the same cue always shows the same moment.
 *
 * A Level Sequence keys the Interp properties: a new CueSerial restarts the schedule at CueTime (Movie Render Queue's
 * warm-up frames play from there), AnimUpdateRate is the benchmark's own condition (a.URO.ForceAnimRate: 4 = "uro4",
 * 0 = the engine's choice), and bDriveByClock chooses which path the impacts follow.
 *
 * Command line, for a live take:
 *   -AECShowcaseLive           use this actor's camera and draw the status lines
 *   -AECShowcaseRate=N         AnimUpdateRate (4)
 *   -AECShowcaseSwitch=SEC     the impacts follow the notifies until then, and the event clock after it (20)
 *   -AECShowcaseShadowLamps=N  only the N lamps nearest to LiveLook cast shadows, and no impact light, to hold 60 fps (all do)
 * The live values are this run's own and illustrative; every result of the project comes from the benchmark batches.
 */
UCLASS()
class AAECShowcaseDirector : public AActor
{
	GENERATED_BODY()

public:
	AAECShowcaseDirector();

	//~ Begin AActor
	virtual void Tick(float DeltaSeconds) override;
	//~ End AActor

protected:
	//~ Begin AActor
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor

	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	int32 CueSerial = 0;

	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	float CueTime = 0.f;

	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	int32 AnimUpdateRate = 4;

	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	bool bDriveByClock = true;

	/** The live camera moves between these two places and back, looking at LiveLook (one way takes LiveSeconds). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	FVector LiveFrom = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	FVector LiveTo = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	FVector LiveLook = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	float LiveSeconds = 20.f;

private:
	/** Sets the benchmark's update-rate condition. Movie Render Queue switches URO off for a render; it is switched on again. */
	void ApplyAnimUpdateRate() const;
	void LimitShadowLamps() const;
	void UpdateLive();
	void DrawStatus(UCanvas* Canvas, APlayerController* PlayerController);

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UCameraComponent> Camera;

	UPROPERTY(Transient)
	TArray<TObjectPtr<AAECShowcaseMannequin>> Mannequins;

	double RestartTime = 0.0;
	int32 LastCueSerial = MIN_int32;
	bool bLive = false;
	float SwitchSeconds = 20.f;
	FDelegateHandle DrawHandle;
};
