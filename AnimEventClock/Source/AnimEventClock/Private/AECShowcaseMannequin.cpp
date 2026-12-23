// P06 AnimEventClock (showcase) - AAECShowcaseMannequin, AAECShowcaseFighter, AAECShowcaseWalker.

#include "AECShowcaseMannequin.h"

#include "AECMontageTimeline.h"
#include "AECShowcaseAnimInstance.h"
#include "Animation/AnimMontage.h"
#include "Animation/AnimSequence.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "UObject/ConstructorHelpers.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AECShowcaseMannequin)

namespace AECShowcase
{
	// The dial (cm). Two rings of segments with a gap between them, the due ticks across both, and the needle.
	constexpr float RingGap = 9.f;
	constexpr float SegmentLength = 12.f;
	constexpr float SegmentFill = 0.72f;            // share of its arc a segment covers
	constexpr float SegmentHeight = 0.7f;
	constexpr int32 MaxTicks = 8;
	constexpr int32 NumDialInstances = 2 * AAECShowcaseFighter::FramesPerCycle + MaxTicks + 1;

	// Emissive levels (multiplied by the material's strength).
	constexpr float IdleLevel = 0.012f;
	constexpr float WindowLevel = 0.30f;
	constexpr float InstantLevel = 1.0f;
	constexpr float TickLevel = 0.30f;
	constexpr float NeedleLevel = 0.20f;
	constexpr int32 FadeFrames = 14;                // the last cycle's marks fade out over the first frames of a cycle

	// The impact.
	constexpr int32 SparksPerImpact = 44;
	constexpr int32 SparkPoolSize = 2 * SparksPerImpact;
	constexpr float SparkGravity = 700.f;
	constexpr float ShockSeconds = 0.32f;
	constexpr float LightSeconds = 0.28f;

	// The tyres: a damped swing, stiffer than a free pendulum so they hang still again before the next strike.
	constexpr float BagFrequency = 0.95f;           // Hz
	constexpr float BagDamping = 0.20f;
	constexpr float BagKick = 24.f;                 // degrees per second
	constexpr int32 TyresPerBag = 4;

	constexpr int32 NumPrints = 24;
	constexpr float PrintSeconds = 3.2f;

	/** The bone that carries a marker's reaction, from the marker's name (HitR, HitL, KickR, StepR, StepL, StepR2, StepL2). */
	FName BoneOfEvent(FName EventName)
	{
		const FString Name = EventName.ToString();
		const TCHAR* Limb = (Name.StartsWith(TEXT("Kick")) || Name.StartsWith(TEXT("Step"))) ? TEXT("ball") : TEXT("hand");
		return FName(FString::Printf(TEXT("%s_%s"), Limb, Name.Contains(TEXT("L"), ESearchCase::CaseSensitive) ? TEXT("l") : TEXT("r")));
	}

	bool IsStrike(FName EventName)
	{
		const FString Name = EventName.ToString();
		return Name.StartsWith(TEXT("Hit")) || Name.StartsWith(TEXT("Kick"));
	}

	/** Common settings of a component that draws glowing instances: no collision, no shadow, and outside the global
	 *  distance field, which would be rebuilt around every moving instance (about 6 ms of GPU time a frame in UE5-NetCostLab's showcase). */
	void SetupGlow(UInstancedStaticMeshComponent& Component, UStaticMesh* StaticMesh, int32 NumCustomData)
	{
		Component.SetStaticMesh(StaticMesh);
		Component.SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Component.SetCastShadow(false);
		Component.bAffectDistanceFieldLighting = false;
		Component.SetNumCustomDataFloats(NumCustomData);
	}

	void SetColor(UInstancedStaticMeshComponent& Component, int32 Instance, const FLinearColor& Color, bool bLast)
	{
		const float Data[3] = { Color.R, Color.G, Color.B };
		Component.SetCustomData(Instance, MakeArrayView(Data, 3), bLast);
	}

	const FTransform Hidden(FQuat::Identity, FVector::ZeroVector, FVector::ZeroVector);
}

// --- AAECShowcaseMannequin -------------------------------------------------------------------------------------------------

AAECShowcaseMannequin::AAECShowcaseMannequin()
{
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));

	// The mannequin faces +Y; turned so that it faces the actor's +X.
	Mesh = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Mesh"));
	Mesh->SetupAttachment(RootComponent);
	Mesh->SetRelativeRotation(FRotator(0.0, -90.0, 0.0));
	Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Mesh->SetAnimInstanceClass(UAECShowcaseAnimInstance::StaticClass());
	Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	Mesh->bEnableUpdateRateOptimizations = true;    // the director chooses the rate (a.URO.ForceAnimRate, as the benchmark does)

	Clock = CreateDefaultSubobject<UAECEventClockComponent>(TEXT("EventClock"));
}

FLinearColor AAECShowcaseMannequin::PathColor(EAECShowcasePath Path)
{
	return Path == EAECShowcasePath::Clock ? FLinearColor(0.02f, 0.85f, 0.62f) : FLinearColor(1.0f, 0.11f, 0.015f);
}

void AAECShowcaseMannequin::BeginPlay()
{
	Super::BeginPlay();
	Mesh->SetSkeletalMeshAsset(BodyMesh);
	if (UAECShowcaseAnimInstance* AnimInstance = Cast<UAECShowcaseAnimInstance>(Mesh->GetAnimInstance()))
	{
		AnimInstance->SetIdle(IdleAnim, IdleStart);
	}
	Clock->OnClockEvent.AddDynamic(this, &AAECShowcaseMannequin::HandleClockEvent);
	MarkerHookHandle = AnimEventClock::OnMarkerFiredByAnimation().AddUObject(this, &AAECShowcaseMannequin::HandleMarkerFiredByAnimation);
}

void AAECShowcaseMannequin::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	AnimEventClock::OnMarkerFiredByAnimation().Remove(MarkerHookHandle);
	Super::EndPlay(EndPlayReason);
}

void AAECShowcaseMannequin::RestartSchedule()
{
	Clock->StopAction();
}

void AAECShowcaseMannequin::UpdateSchedule(double Time, float DeltaSeconds, EAECShowcasePath DrivePath)
{
	ScheduleTime = Time;
	Drive = DrivePath;
}

void AAECShowcaseMannequin::HandleClockEvent(const FAECEventInfo& Event)
{
	HandleMarker(EAECShowcasePath::Clock, Event.EventName, Event.Phase);
}

void AAECShowcaseMannequin::HandleMarkerFiredByAnimation(const USkeletalMeshComponent* MeshComp, const UAnimSequenceBase* Animation, FName EventName, EAECEventPhase Phase)
{
	if (MeshComp == Mesh)   // the hook is shared by every mesh in the process
	{
		HandleMarker(EAECShowcasePath::Notify, EventName, Phase);
	}
}

// --- AAECShowcaseFighter ---------------------------------------------------------------------------------------------------

AAECShowcaseFighter::AAECShowcaseFighter()
{
	BagPivot = CreateDefaultSubobject<USceneComponent>(TEXT("BagPivot"));
	BagPivot->SetupAttachment(RootComponent);

	Dial = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Dial"));
	Dial->SetupAttachment(RootComponent);

	Sparks = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Sparks"));
	Sparks->SetupAttachment(RootComponent);
	Sparks->SetHasPerInstancePrevTransforms(true);   // motion vectors for the flying sparks

	Shock = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Shock"));
	Shock->SetupAttachment(RootComponent);

	ImpactLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("ImpactLight"));
	ImpactLight->SetupAttachment(RootComponent);
	ImpactLight->SetIntensityUnits(ELightUnits::Candelas);
	ImpactLight->SetIntensity(0.f);
	ImpactLight->SetAttenuationRadius(650.f);
	ImpactLight->SetSourceRadius(8.f);
}

void AAECShowcaseFighter::BeginPlay()
{
	Super::BeginPlay();
	Random.Initialize(101 + FighterIndex);
	BuildBag();
	BuildDial();

	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	AECShowcase::SetupGlow(*Sparks, Cube, 3);
	Sparks->SetMaterial(0, GlowMaterial);
	SparkPool.SetNum(AECShowcase::SparkPoolSize);
	for (int32 Index = 0; Index < SparkPool.Num(); ++Index)
	{
		Sparks->AddInstance(AECShowcase::Hidden, /*bWorldSpace=*/ true);
	}

	AECShowcase::SetupGlow(*Shock, LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane")), 4);
	Shock->SetMaterial(0, RingMaterial);
	Shock->AddInstance(AECShowcase::Hidden);
}

void AAECShowcaseFighter::BuildBag()
{
	BagPivot->SetRelativeLocation(FVector(BagDistance, 0.0, BagPivotHeight));
	const auto AddPart = [this](UStaticMesh* PartMesh, const FTransform& Transform, UMaterialInterface* Material)
	{
		UStaticMeshComponent* Part = NewObject<UStaticMeshComponent>(this);
		Part->SetStaticMesh(PartMesh);
		Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Part->bAffectDistanceFieldLighting = false;   // it moves every frame
		if (Material)
		{
			Part->SetMaterial(0, Material);
		}
		Part->SetupAttachment(BagPivot);
		Part->SetRelativeTransform(Transform);
		Part->RegisterComponent();
	};

	const float StackHeight = AECShowcase::TyresPerBag * TyreThickness;
	const float StackTop = 122.f + 0.5f * StackHeight;      // the middle of the stack hangs at chest height
	for (int32 Index = 0; Index < AECShowcase::TyresPerBag; ++Index)
	{
		// The scan's middle goes to the stack's axis; each tyre is turned a little differently.
		const FQuat Rotation = FQuat(FVector::UpVector, FMath::DegreesToRadians(47.0 * Index + 31.0 * FighterIndex)) * TyreRotation.Quaternion();
		const FVector Centre(1.5 * ((Index % 2) * 2 - 1), 0.0, StackTop - (Index + 0.5) * TyreThickness - BagPivotHeight);
		AddPart(TyreMesh, FTransform(Rotation, Centre - Rotation.RotateVector(TyreCentre * TyreScale), FVector(TyreScale)), nullptr);
	}
	// Three chains from the rim to a ring, and one from the ring up to the beam.
	UStaticMesh* Cylinder = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	const FVector Knot(0.0, 0.0, StackTop + 55.f - BagPivotHeight);
	const auto AddRod = [&AddPart, Cylinder, this](const FVector& From, const FVector& To)
	{
		const FVector Along = To - From;
		AddPart(Cylinder, FTransform(FQuat::FindBetweenVectors(FVector::UpVector, Along), 0.5 * (From + To), FVector(0.014, 0.014, Along.Size() / 100.0)), ChainMaterial);
	};
	AddRod(Knot, FVector::ZeroVector);
	for (int32 Index = 0; Index < 3; ++Index)
	{
		const double Angle = UE_TWO_PI * Index / 3.0 + 0.5;
		AddRod(FVector(0.75 * BagRadius * FMath::Cos(Angle), 0.75 * BagRadius * FMath::Sin(Angle), StackTop - 4.0 - BagPivotHeight), Knot);
	}
}

FTransform AAECShowcaseFighter::DialTransform(double AngleFrames, float Radius, const FVector& SizeCm, float Height) const
{
	// Clockwise seen from above, the beat at DialBeatYaw. The dial is laid out in world directions (its yaw is a camera's choice).
	const double Yaw = DialBeatYaw + (AngleFrames - BeatFrame) * 360.0 / FramesPerCycle;
	const FRotator Rotation(0.0, Yaw, 0.0);
	const FVector Centre = GetActorLocation() + Rotation.Vector() * Radius + FVector(0.0, 0.0, Height);
	return FTransform(Rotation, Centre, SizeCm / 100.0);
}

void AAECShowcaseFighter::BuildDial()
{
	AECShowcase::SetupGlow(*Dial, LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube")), 3);
	Dial->SetMaterial(0, GlowMaterial);
	for (int32 Ring = 0; Ring < 2; ++Ring)
	{
		// Paths[0] is the notify (outer ring), Paths[1] the clock (inner ring): the enum's own values.
		Paths[Ring].Levels.SetNumZeroed(FramesPerCycle);
		const float Side = Ring == int32(EAECShowcasePath::Clock) ? -1.f : 1.f;
		const float Radius = DialRadius + Side * 0.5f * (AECShowcase::RingGap + AECShowcase::SegmentLength);
		const float Width = UE_TWO_PI * Radius / FramesPerCycle * AECShowcase::SegmentFill;
		for (int32 Segment = 0; Segment < FramesPerCycle; ++Segment)
		{
			Dial->AddInstance(DialTransform(Segment - 0.5, Radius, FVector(AECShowcase::SegmentLength, Width, AECShowcase::SegmentHeight), 0.4f), true);
		}
	}
	for (int32 Index = 0; Index < AECShowcase::MaxTicks + 1; ++Index)
	{
		Dial->AddInstance(AECShowcase::Hidden, true);
	}
}

void AAECShowcaseFighter::RestartSchedule()
{
	Super::RestartSchedule();
	Cycle = INDEX_NONE;
	bStarted = false;
	CurrentMontage = nullptr;
	DueFrames.Reset();
	for (FPathState& Path : Paths)
	{
		Path.Levels.Init(0.f, FramesPerCycle);
		Path.OpenWindows = 0;
		Path.StrikeTime = -1.0;
	}
	for (FSpark& Spark : SparkPool)
	{
		Spark.Life = 0.f;
	}
	ImpactAge = 1000.f;
	BagAngle = BagSpeed = 0.f;
}

void AAECShowcaseFighter::StartCycle(int32 NewCycle)
{
	Cycle = NewCycle;
	bStarted = false;
	DueFrames.Reset();
	Paths[0].StrikeTime = Paths[1].StrikeTime = -1.0;
	CurrentMontage = Montages.IsEmpty() ? nullptr : Montages[(NewCycle + FighterIndex) % Montages.Num()];
	if (!CurrentMontage)
	{
		return;
	}

	// The montage starts in the frame that puts its first strike just before BeatFrame.
	const FAECMontageTimeline Timeline = FAECMontageTimeline::Build(*CurrentMontage);
	const FAECTimelineKey* Strike = Timeline.GetKeys().FindByPredicate([](const FAECTimelineKey& Key)
		{ return Key.Phase == EAECEventPhase::Instant && AECShowcase::IsStrike(Key.Name); });   // not the windows of the same name
	StartFrame = BeatFrame - FMath::CeilToInt32((Strike ? Strike->Position : 0.f) * FramesPerSecond);
	StrikeDueTime = (double(NewCycle) * FramesPerCycle + StartFrame) / FramesPerSecond + (Strike ? Strike->Position : 0.f);
	for (const FAECTimelineKey& Key : Timeline.GetKeys())
	{
		DueFrames.Add(StartFrame + Key.Position * FramesPerSecond);
	}
}

void AAECShowcaseFighter::UpdateSchedule(double Time, float DeltaSeconds, EAECShowcasePath DrivePath)
{
	Super::UpdateSchedule(Time, DeltaSeconds, DrivePath);
	const int32 TotalFrame = FMath::RoundToInt32(Time * FramesPerSecond);
	if (TotalFrame >= 0)
	{
		const int32 NewCycle = TotalFrame / FramesPerCycle;
		const int32 Frame = TotalFrame % FramesPerCycle;
		if (NewCycle != Cycle)
		{
			StartCycle(NewCycle);
		}
		if (!bStarted && CurrentMontage && Frame >= StartFrame)
		{
			bStarted = true;
			if (Frame <= StartFrame + 2)
			{
				Clock->PlayAction(CurrentMontage);
			}
			else
			{
				DueFrames.Reset();   // the schedule was restarted in the middle of a cycle: stand still until the next one
			}
		}
		UpdateDial(Frame);
	}
	UpdateBag(DeltaSeconds);
	UpdateImpact(DeltaSeconds);
}

void AAECShowcaseFighter::HandleMarker(EAECShowcasePath Path, FName EventName, EAECEventPhase Phase)
{
	const int32 TotalFrame = FMath::RoundToInt32(ScheduleTime * FramesPerSecond);
	if (TotalFrame < 0)
	{
		return;
	}
	FPathState& State = Paths[int32(Path)];
	float& Level = State.Levels[TotalFrame % FramesPerCycle];
	switch (Phase)
	{
	case EAECEventPhase::Instant:
		Level = AECShowcase::InstantLevel;
		break;
	case EAECEventPhase::WindowBegin:
		++State.OpenWindows;
		Level = FMath::Max(Level, AECShowcase::WindowLevel);
		break;
	case EAECEventPhase::WindowEnd:
		State.OpenWindows = FMath::Max(0, State.OpenWindows - 1);
		Level = FMath::Max(Level, AECShowcase::WindowLevel);
		break;
	}
	if (Phase == EAECEventPhase::Instant && AECShowcase::IsStrike(EventName))
	{
		if (State.StrikeTime < 0.0)
		{
			State.StrikeTime = ScheduleTime;
		}
		if (Path == Drive)
		{
			PlayImpact(EventName);
		}
	}
}

bool AAECShowcaseFighter::GetStrikeError(EAECShowcasePath Path, float& OutMilliseconds) const
{
	const double Fired = Paths[int32(Path)].StrikeTime;
	OutMilliseconds = float((Fired - StrikeDueTime) * 1000.0);
	return Fired >= 0.0;
}

void AAECShowcaseFighter::UpdateDial(int32 Frame)
{
	for (int32 Ring = 0; Ring < 2; ++Ring)
	{
		FPathState& Path = Paths[Ring];
		const FLinearColor Color = PathColor(EAECShowcasePath(Ring));
		if (Path.OpenWindows > 0)
		{
			Path.Levels[Frame] = FMath::Max(Path.Levels[Frame], AECShowcase::WindowLevel);
		}
		for (int32 Segment = 0; Segment < FramesPerCycle; ++Segment)
		{
			float& Level = Path.Levels[Segment];
			if (Frame < AECShowcase::FadeFrames && Segment > Frame)
			{
				Level *= 0.72f;   // left over from the last cycle
			}
			AECShowcase::SetColor(*Dial, Ring * FramesPerCycle + Segment, Color * (AECShowcase::IdleLevel + Level), false);
		}
	}

	const int32 FirstTick = 2 * FramesPerCycle;
	const float Span = 2.f * AECShowcase::SegmentLength + AECShowcase::RingGap;
	for (int32 Index = 0; Index < AECShowcase::MaxTicks; ++Index)
	{
		const bool bUsed = DueFrames.IsValidIndex(Index);
		Dial->UpdateInstanceTransform(FirstTick + Index, bUsed ? DialTransform(DueFrames[Index], DialRadius, FVector(Span + 5.f, 0.8, 1.0), 0.8f) : AECShowcase::Hidden, true);
		AECShowcase::SetColor(*Dial, FirstTick + Index, FLinearColor(1.f, 0.93f, 0.82f) * AECShowcase::TickLevel, false);
	}
	const int32 Needle = FirstTick + AECShowcase::MaxTicks;
	Dial->UpdateInstanceTransform(Needle, DialTransform(Frame, DialRadius - Span, FVector(Span, 1.2, 0.8), 0.6f), true);
	AECShowcase::SetColor(*Dial, Needle, FLinearColor(1.f, 0.93f, 0.82f) * AECShowcase::NeedleLevel, true);
}

void AAECShowcaseFighter::PlayImpact(FName EventName)
{
	// The contact point: the tyres' near side, at the height of the limb that strikes.
	const FVector Forward = GetActorForwardVector();
	const FVector Limb = Mesh->GetBoneLocation(AECShowcase::BoneOfEvent(EventName));
	const float Height = FMath::Clamp(float(Limb.Z), 85.f, 155.f);
	const FVector Contact = GetActorLocation() + Forward * (BagDistance - BagRadius - 3.f) + FVector(0.0, 0.0, Height);

	ImpactAge = 0.f;
	ImpactColor = PathColor(Drive);
	ImpactLight->SetWorldLocation(Contact - Forward * 14.f);
	ImpactLight->SetLightColor(ImpactColor);
	Shock->UpdateInstanceTransform(0, FTransform(FRotationMatrix::MakeFromZ(-Forward).ToQuat(), Contact - Forward * 2.f, FVector(1.5)), true, true);
	BagSpeed += AECShowcase::BagKick;

	for (int32 Index = 0; Index < AECShowcase::SparksPerImpact; ++Index)
	{
		FSpark& Spark = SparkPool[NextSpark];
		NextSpark = (NextSpark + 1) % SparkPool.Num();
		// Off the tyre's face: mostly sideways and up, a little back at the fighter.
		const FVector Side = Random.VRandCone(-Forward, FMath::DegreesToRadians(82.f));
		Spark.Position = Contact + Side * 4.f;
		Spark.Velocity = Side * Random.FRandRange(140.f, 620.f) + FVector(0.0, 0.0, Random.FRandRange(20.f, 190.f));
		Spark.Age = 0.f;
		Spark.Life = Random.FRandRange(0.28f, 0.85f);
	}
}

void AAECShowcaseFighter::UpdateImpact(float DeltaSeconds)
{
	const float Shown = ImpactAge;          // the frame of the impact is drawn at age 0
	ImpactAge += DeltaSeconds;

	const float Light = FMath::Square(FMath::Max(0.f, 1.f - Shown / AECShowcase::LightSeconds));
	ImpactLight->SetIntensity(ImpactCandelas * Light);
	ImpactLight->SetVisibility(Light > 0.f);

	const float ShockAlpha = Shown / AECShowcase::ShockSeconds;
	const FLinearColor ShockColor = ShockAlpha < 1.f ? ImpactColor * FMath::Square(1.f - ShockAlpha) : FLinearColor::Transparent;
	const float ShockData[4] = { ShockColor.R, ShockColor.G, ShockColor.B, FMath::Clamp(FMath::Pow(ShockAlpha, 0.45f), 0.05f, 1.f) };
	Shock->SetCustomData(0, MakeArrayView(ShockData, 4), true);

	TArray<FTransform, TInlineAllocator<AECShowcase::SparkPoolSize>> Transforms;
	for (int32 Index = 0; Index < SparkPool.Num(); ++Index)
	{
		FSpark& Spark = SparkPool[Index];
		if (Spark.Age >= Spark.Life)
		{
			Transforms.Add(FTransform(FQuat::Identity, Spark.Position, FVector::ZeroVector));
			AECShowcase::SetColor(*Sparks, Index, FLinearColor::Black, false);
			continue;
		}
		const float Left = 1.f - Spark.Age / Spark.Life;
		const float Length = 2.5f + 0.022f * float(Spark.Velocity.Size());
		const float Width = 0.35f + 0.65f * Left;
		Transforms.Add(FTransform(Spark.Velocity.ToOrientationQuat(), Spark.Position, FVector(Length, Width, Width) / 100.0));
		AECShowcase::SetColor(*Sparks, Index, FMath::Lerp(ImpactColor, FLinearColor::White, 0.25f * Left) * (1.6f * Left * Left), false);

		Spark.Age += DeltaSeconds;
		Spark.Velocity.Z -= AECShowcase::SparkGravity * DeltaSeconds;
		Spark.Velocity *= FMath::Exp(-1.6f * DeltaSeconds);
		Spark.Position += Spark.Velocity * DeltaSeconds;
		if (Spark.Position.Z < 1.0)
		{
			Spark.Position.Z = 1.0;
			Spark.Velocity *= FVector(0.45, 0.45, -0.3);
		}
	}
	Sparks->BatchUpdateInstancesTransforms(0, MakeArrayView(Transforms), /*bWorldSpace=*/ true, /*bMarkRenderStateDirty=*/ true, /*bTeleport=*/ false);
}

void AAECShowcaseFighter::UpdateBag(float DeltaSeconds)
{
	const float Omega = UE_TWO_PI * AECShowcase::BagFrequency;
	BagSpeed += (-Omega * Omega * BagAngle - 2.f * AECShowcase::BagDamping * Omega * BagSpeed) * DeltaSeconds;
	BagAngle += BagSpeed * DeltaSeconds;
	BagPivot->SetRelativeRotation(FRotator(BagAngle, 0.0, 0.0));   // pitch up: the hanging end swings to +X, away from the fighter
}

// --- AAECShowcaseWalker ----------------------------------------------------------------------------------------------------

AAECShowcaseWalker::AAECShowcaseWalker()
{
	Prints = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Prints"));
	Prints->SetupAttachment(RootComponent);
	Prints->SetUsingAbsoluteLocation(true);     // the rings stay where the foot was
	Prints->SetUsingAbsoluteRotation(true);
}

void AAECShowcaseWalker::BeginPlay()
{
	Super::BeginPlay();
	AECShowcase::SetupGlow(*Prints, LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane")), 4);
	Prints->SetMaterial(0, RingMaterial);
	PrintPool.SetNum(AECShowcase::NumPrints);
	for (int32 Index = 0; Index < PrintPool.Num(); ++Index)
	{
		Prints->AddInstance(AECShowcase::Hidden, true);
	}
	if (WalkMontage && !WalkMontage->CompositeSections.IsEmpty())
	{
		// The walk loops: its one section leads back to itself. Set here because the script that makes the montage has no
		// access to section links; it changes the loaded montage of this process only.
		WalkMontage->CompositeSections[0].NextSectionName = WalkMontage->CompositeSections[0].SectionName;
	}
	PlaceOnPath(0.0);
}

void AAECShowcaseWalker::RestartSchedule()
{
	Super::RestartSchedule();
	for (FPrint& Print : PrintPool)
	{
		Print.Age = 1000.f;
	}
	Clock->PlayAction(WalkMontage);   // one section that loops: it walks until the next restart
}

void AAECShowcaseWalker::PlaceOnPath(double Time)
{
	const double Straight = 2.0 * PathHalfLength;
	const double Turn = UE_DOUBLE_PI * PathRadius;
	double Along = FMath::Fmod(PathStart + WalkSpeed * Time, 2.0 * (Straight + Turn));
	if (Along < 0.0)
	{
		Along += 2.0 * (Straight + Turn);
	}
	const bool bSecondHalf = Along >= Straight + Turn;      // the second half is the first one turned by 180 degrees
	Along -= bSecondHalf ? Straight + Turn : 0.0;

	FVector Position;
	double Yaw;
	if (Along < Straight)
	{
		Position = FVector(-PathHalfLength + Along, -PathRadius, 0.0);
		Yaw = 0.0;
	}
	else
	{
		const double Angle = (Along - Straight) / PathRadius;
		Position = FVector(PathHalfLength + PathRadius * FMath::Sin(Angle), -PathRadius * FMath::Cos(Angle), 0.0);
		Yaw = FMath::RadiansToDegrees(Angle);
	}
	if (bSecondHalf)
	{
		Position = -Position;
		Yaw += 180.0;
	}
	SetActorLocationAndRotation(PathCentre + Position, FRotator(0.0, Yaw, 0.0));
}

void AAECShowcaseWalker::UpdateSchedule(double Time, float DeltaSeconds, EAECShowcasePath DrivePath)
{
	Super::UpdateSchedule(Time, DeltaSeconds, DrivePath);
	PlaceOnPath(Time);
	for (int32 Index = 0; Index < PrintPool.Num(); ++Index)
	{
		FPrint& Print = PrintPool[Index];
		const float Alpha = FMath::Min(Print.Age / AECShowcase::PrintSeconds, 1.f);
		const FLinearColor Color = Print.Color * FMath::Square(1.f - Alpha);
		const float Data[4] = { Color.R, Color.G, Color.B, FMath::Clamp(0.25f + 0.75f * FMath::Pow(Alpha, 0.4f), 0.f, 1.f) };
		Prints->SetCustomData(Index, MakeArrayView(Data, 4), Index == PrintPool.Num() - 1);
		Print.Age += DeltaSeconds;
	}
}

void AAECShowcaseWalker::HandleMarker(EAECShowcasePath Path, FName EventName, EAECEventPhase Phase)
{
	if (Phase != EAECEventPhase::Instant || PrintPool.IsEmpty())
	{
		return;
	}
	FVector Foot = Mesh->GetBoneLocation(AECShowcase::BoneOfEvent(EventName));
	Foot.Z = GetActorLocation().Z + (Path == EAECShowcasePath::Clock ? 0.7 : 0.5);
	PrintPool[NextPrint].Color = PathColor(Path) * 0.6f;
	PrintPool[NextPrint].Age = 0.f;
	Prints->UpdateInstanceTransform(NextPrint, FTransform(FQuat::Identity, Foot, FVector(0.62)), true, true, true);
	NextPrint = (NextPrint + 1) % PrintPool.Num();
}
