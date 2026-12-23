// P06 AnimEventClock (showcase) - the mannequins of the Showcase courtyard. Media only: no benchmark or test uses them,
// and they change nothing in the event clock; they are ordinary users of UAECEventClockComponent.

#pragma once

#include "AECEventClockComponent.h"
#include "GameFramework/Actor.h"
#include "AECShowcaseMannequin.generated.h"

class UAnimMontage;
class UAnimSequence;
class UAnimSequenceBase;
class UInstancedStaticMeshComponent;
class UMaterialInterface;
class UPointLightComponent;
class USkeletalMesh;
class USkeletalMeshComponent;
class UStaticMesh;

/** Which path a Showcase reaction listens to: the montage's own notifies, or the event clock. */
enum class EAECShowcasePath : uint8
{
	Notify,
	Clock
};

/**
 * A mannequin whose montage is played by its event clock. The montage holds one set of markers, and both paths fire from
 * it: the engine's notify when the animation update reaches a marker, and the event clock when gameplay time does. This
 * class turns both into one call, HandleMarker, so a subclass can show them side by side.
 */
UCLASS(Abstract)
class AAECShowcaseMannequin : public AActor
{
	GENERATED_BODY()

public:
	AAECShowcaseMannequin();

	/** 60 frames per second: the benchmark's fixed step, and the unit of the dials (one segment = one frame). */
	static constexpr double FramesPerSecond = 60.0;

	/** The colours of the two paths, everywhere in the Showcase. */
	static FLinearColor PathColor(EAECShowcasePath Path);

	/** The director starts its schedule again. */
	virtual void RestartSchedule();

	/** Once per frame from the director, before this frame's animation. Time is schedule time in seconds; DrivePath is the
	 *  path the visible reactions follow in this shot. */
	virtual void UpdateSchedule(double Time, float DeltaSeconds, EAECShowcasePath DrivePath);

protected:
	//~ Begin AActor
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor

	/** One marker from one path, on the game thread, in the frame that path fired it. */
	virtual void HandleMarker(EAECShowcasePath Path, FName EventName, EAECEventPhase Phase) {}

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<USkeletalMeshComponent> Mesh;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UAECEventClockComponent> Clock;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	TObjectPtr<USkeletalMesh> BodyMesh;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	TObjectPtr<UAnimSequence> IdleAnim;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float IdleStart = 0.f;

	/** Emissive; its colour is the instance's custom data 0..2. */
	UPROPERTY(EditAnywhere, Category = "Showcase")
	TObjectPtr<UMaterialInterface> GlowMaterial;

	/** Additive ring; the instance's custom data 0..2 is its colour, 3 its size (0..1 of the plane). */
	UPROPERTY(EditAnywhere, Category = "Showcase")
	TObjectPtr<UMaterialInterface> RingMaterial;

	double ScheduleTime = 0.0;
	EAECShowcasePath Drive = EAECShowcasePath::Clock;

private:
	UFUNCTION()
	void HandleClockEvent(const FAECEventInfo& Event);

	void HandleMarkerFiredByAnimation(const USkeletalMeshComponent* MeshComp, const UAnimSequenceBase* Animation, FName EventName, EAECEventPhase Phase);

	FDelegateHandle MarkerHookHandle;
};

/**
 * Strikes a hanging stack of tyres once per cycle. All fighters aim their first strike at the same frame of the cycle
 * (BeatFrame), whichever montage they play, so one look at the row shows whether the reactions come together.
 *
 * The dial on the ground is the measurement: 150 segments for the 150 frames of a cycle, two rings. The inner ring lights
 * the frame in which the event clock fired a marker, the outer ring the frame in which the notify fired. A white tick
 * marks where the marker was due. A segment covers the frame that ended at its number, so a path is on time when its lit
 * segment touches the tick.
 */
UCLASS()
class AAECShowcaseFighter : public AAECShowcaseMannequin
{
	GENERATED_BODY()

public:
	AAECShowcaseFighter();

	static constexpr int32 FramesPerCycle = 150;
	static constexpr int32 BeatFrame = 70;

	//~ Begin AAECShowcaseMannequin
	virtual void RestartSchedule() override;
	virtual void UpdateSchedule(double Time, float DeltaSeconds, EAECShowcasePath DrivePath) override;
	//~ End AAECShowcaseMannequin

	/** Milliseconds between the due time and this path's first strike of the cycle; false until it fired. */
	bool GetStrikeError(EAECShowcasePath Path, float& OutMilliseconds) const;

protected:
	//~ Begin AActor
	virtual void BeginPlay() override;
	//~ End AActor

	//~ Begin AAECShowcaseMannequin
	virtual void HandleMarker(EAECShowcasePath Path, FName EventName, EAECEventPhase Phase) override;
	//~ End AAECShowcaseMannequin

	/** Played in turn: montage (cycle + FighterIndex) mod N. All of them must reach the same BagDistance. */
	UPROPERTY(EditAnywhere, Category = "Showcase")
	TArray<TObjectPtr<UAnimMontage>> Montages;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	int32 FighterIndex = 0;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	TObjectPtr<UStaticMesh> TyreMesh;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	TObjectPtr<UMaterialInterface> ChainMaterial;

	/** Distance from the fighter to the middle of the tyres, their radius, and the height they hang from (cm). */
	UPROPERTY(EditAnywhere, Category = "Showcase")
	float BagDistance = 128.f;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float BagRadius = 34.f;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float BagPivotHeight = 420.f;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float TyreScale = 1.f;

	/** Where the tyre mesh's own middle is, and the turn that lays it flat (from the import report; set by the scene script). */
	UPROPERTY(EditAnywhere, Category = "Showcase")
	FVector TyreCentre = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	FRotator TyreRotation = FRotator::ZeroRotator;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float TyreThickness = 20.f;

	/** The dial's middle radius (cm) and the world yaw at which the beat lies, so a camera can read it. */
	UPROPERTY(EditAnywhere, Category = "Showcase")
	float DialRadius = 118.f;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float DialBeatYaw = 0.f;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float ImpactCandelas = 60.f;

private:
	struct FSpark
	{
		FVector Position = FVector::ZeroVector;
		FVector Velocity = FVector::ZeroVector;
		float Age = 0.f;
		float Life = 0.f;          // 0: not alive
	};

	/** One path's marks of the current cycle. */
	struct FPathState
	{
		TArray<float> Levels;      // one per segment
		int32 OpenWindows = 0;
		double StrikeTime = -1.0;  // schedule time of the first strike of the cycle
	};

	void BuildBag();
	void BuildDial();
	void StartCycle(int32 NewCycle);
	void UpdateDial(int32 Frame);
	void UpdateBag(float DeltaSeconds);
	void UpdateImpact(float DeltaSeconds);
	void PlayImpact(FName EventName);

	/** The dial's transform of a mark at an angle (in frames), radius and size. */
	FTransform DialTransform(double AngleFrames, float Radius, const FVector& SizeCm, float Height) const;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Dial;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Sparks;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Shock;

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UPointLightComponent> ImpactLight;

	/** Turns about the point the tyres hang from. */
	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<USceneComponent> BagPivot;

	int32 Cycle = INDEX_NONE;
	int32 StartFrame = 0;                  // frame of the cycle in which this cycle's montage starts
	bool bStarted = false;

	UPROPERTY(Transient)
	TObjectPtr<UAnimMontage> CurrentMontage;

	double StrikeDueTime = 0.0;            // schedule time at which the first strike is due
	TArray<double> DueFrames;              // of every marker key, in frames of the cycle
	FPathState Paths[2];

	TArray<FSpark> SparkPool;
	int32 NextSpark = 0;
	FRandomStream Random;
	FLinearColor ImpactColor;
	float ImpactAge = 1000.f;              // seconds since the last impact
	float BagAngle = 0.f;                  // degrees, away from the fighter
	float BagSpeed = 0.f;                  // degrees per second
};

/**
 * Walks round the fighters on the wet stones. Every footstep marker leaves a ring at the foot's position at the moment it
 * fired: one per path, in the path's colour. Two rings apart are the error, in centimetres walked.
 */
UCLASS()
class AAECShowcaseWalker : public AAECShowcaseMannequin
{
	GENERATED_BODY()

public:
	AAECShowcaseWalker();

	//~ Begin AAECShowcaseMannequin
	virtual void RestartSchedule() override;
	virtual void UpdateSchedule(double Time, float DeltaSeconds, EAECShowcasePath DrivePath) override;
	//~ End AAECShowcaseMannequin

protected:
	//~ Begin AActor
	virtual void BeginPlay() override;
	//~ End AActor

	//~ Begin AAECShowcaseMannequin
	virtual void HandleMarker(EAECShowcasePath Path, FName EventName, EAECEventPhase Phase) override;
	//~ End AAECShowcaseMannequin

	UPROPERTY(EditAnywhere, Category = "Showcase")
	TObjectPtr<UAnimMontage> WalkMontage;

	/** The path: a rectangle with half-circle ends, centred here, long side along X. */
	UPROPERTY(EditAnywhere, Category = "Showcase")
	FVector PathCentre = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float PathHalfLength = 850.f;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float PathRadius = 330.f;

	UPROPERTY(EditAnywhere, Category = "Showcase")
	float PathStart = 0.f;

	/** The walk animation's own ground speed (cm/s). */
	UPROPERTY(EditAnywhere, Category = "Showcase")
	float WalkSpeed = 300.f;

private:
	struct FPrint
	{
		FLinearColor Color;
		float Age = 1000.f;
	};

	void PlaceOnPath(double Time);

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UInstancedStaticMeshComponent> Prints;

	TArray<FPrint> PrintPool;
	int32 NextPrint = 0;
};
