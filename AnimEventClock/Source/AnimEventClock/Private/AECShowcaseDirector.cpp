// P06 AnimEventClock (showcase) - AAECShowcaseDirector.

#include "AECShowcaseDirector.h"

#include "Algo/Sort.h"
#include "Camera/CameraComponent.h"
#include "CanvasItem.h"
#include "Components/PointLightComponent.h"
#include "Debug/DebugDrawService.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/PointLight.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AECShowcaseDirector)

DEFINE_LOG_CATEGORY_STATIC(LogAECShowcase, Log, All);

namespace AECShowcaseDirector
{
	void SetConsoleInt(IConsoleVariable* Variable, int32 Value)
	{
		if (Variable && Variable->GetInt() != Value)
		{
			Variable->Set(Value, ECVF_SetByConsole);
		}
	}
}

AAECShowcaseDirector::AAECShowcaseDirector()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;   // every mannequin waits for it (BeginPlay)
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	RootComponent = Camera;
	Camera->SetFieldOfView(62.f);
}

void AAECShowcaseDirector::BeginPlay()
{
	Super::BeginPlay();
	for (TActorIterator<AAECShowcaseMannequin> It(GetWorld()); It; ++It)
	{
		Mannequins.Add(*It);
		// A montage started in this tick is then advanced by the clock and the mesh in the same frame, as in the benchmark.
		It->ForEachComponent(false, [this](UActorComponent* Component) { Component->AddTickPrerequisiteActor(this); });
	}

	const TCHAR* CommandLine = FCommandLine::Get();
	bLive = FParse::Param(CommandLine, TEXT("AECShowcaseLive"));
	if (bLive)
	{
		FParse::Value(CommandLine, TEXT("AECShowcaseRate="), AnimUpdateRate);
		FParse::Value(CommandLine, TEXT("AECShowcaseSwitch="), SwitchSeconds);
		LimitShadowLamps();
		DrawHandle = UDebugDrawService::Register(TEXT("Game"), FDebugDrawDelegate::CreateUObject(this, &AAECShowcaseDirector::DrawStatus));
	}
	UE_LOG(LogAECShowcase, Display, TEXT("%d mannequins, live %d, anim update rate %d"), Mannequins.Num(), bLive, AnimUpdateRate);
}

void AAECShowcaseDirector::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UDebugDrawService::Unregister(DrawHandle);
	Super::EndPlay(EndPlayReason);
}

void AAECShowcaseDirector::ApplyAnimUpdateRate() const
{
	static IConsoleVariable* Enable = IConsoleManager::Get().FindConsoleVariable(TEXT("a.URO.Enable"));
	static IConsoleVariable* ForceRate = IConsoleManager::Get().FindConsoleVariable(TEXT("a.URO.ForceAnimRate"));
	AECShowcaseDirector::SetConsoleInt(Enable, 1);
	AECShowcaseDirector::SetConsoleInt(ForceRate, AnimUpdateRate);
}

void AAECShowcaseDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	ApplyAnimUpdateRate();

	const double Now = GetWorld()->GetTimeSeconds();
	if (CueSerial != LastCueSerial)
	{
		LastCueSerial = CueSerial;
		RestartTime = Now;
		for (AAECShowcaseMannequin* Mannequin : Mannequins)
		{
			Mannequin->RestartSchedule();
		}
		UE_LOG(LogAECShowcase, Display, TEXT("Cue %d: schedule from %.3f s, rate %d, impacts from the %s"), CueSerial, CueTime,
			AnimUpdateRate, bDriveByClock ? TEXT("event clock") : TEXT("notifies"));
	}
	if (bLive)
	{
		UpdateLive();
	}

	const EAECShowcasePath Drive = bDriveByClock ? EAECShowcasePath::Clock : EAECShowcasePath::Notify;
	for (AAECShowcaseMannequin* Mannequin : Mannequins)
	{
		Mannequin->UpdateSchedule(Now - RestartTime + CueTime, DeltaSeconds, Drive);
	}
}

void AAECShowcaseDirector::LimitShadowLamps() const
{
	int32 MaxLamps = -1;
	if (!FParse::Value(FCommandLine::Get(), TEXT("AECShowcaseShadowLamps="), MaxLamps) || MaxLamps < 0)
	{
		return;
	}
	TArray<UPointLightComponent*> Lamps;
	for (TActorIterator<APointLight> It(GetWorld()); It; ++It)
	{
		if (It->PointLightComponent && It->PointLightComponent->CastShadows)
		{
			Lamps.Add(It->PointLightComponent);
		}
	}
	Algo::SortBy(Lamps, [this](const UPointLightComponent* Lamp) { return FVector::DistSquared(Lamp->GetComponentLocation(), LiveLook); });
	for (int32 Index = MaxLamps; Index < Lamps.Num(); ++Index)
	{
		Lamps[Index]->SetCastShadows(false);
	}
	// The impact lights flash together on the beat: six more shadowed lights in the same few frames.
	for (const AAECShowcaseMannequin* Mannequin : Mannequins)
	{
		Mannequin->ForEachComponent<UPointLightComponent>(false, [](UPointLightComponent* Light) { Light->SetCastShadows(false); });
	}
	UE_LOG(LogAECShowcase, Display, TEXT("Live: %d of %d lamps cast shadows"), FMath::Min(MaxLamps, Lamps.Num()), Lamps.Num());
}

void AAECShowcaseDirector::UpdateLive()
{
	APlayerController* PlayerController = GetWorld()->GetFirstPlayerController();
	if (PlayerController && PlayerController->GetViewTarget() != this)
	{
		PlayerController->SetViewTarget(this);
	}
	const double Time = GetWorld()->GetTimeSeconds() - RestartTime;
	const bool bClock = Time >= SwitchSeconds;
	if (bClock && !bDriveByClock)
	{
		UE_LOG(LogAECShowcase, Display, TEXT("Live: impacts from the event clock"));   // capture_gameplay.py reads its time
	}
	bDriveByClock = bClock;
	const double Alpha = 0.5 - 0.5 * FMath::Cos(UE_DOUBLE_PI * Time / LiveSeconds);
	const FVector Location = FMath::Lerp(LiveFrom, LiveTo, Alpha);
	SetActorLocationAndRotation(Location, (LiveLook - Location).Rotation());
}

void AAECShowcaseDirector::DrawStatus(UCanvas* Canvas, APlayerController* PlayerController)
{
	// The debug canvas belongs to no world; the player controller tells which world is being drawn.
	if (!Canvas || (PlayerController && PlayerController->GetWorld() != GetWorld()))
	{
		return;
	}
	const float Scale = Canvas->ClipY / 1080.f;
	const auto DrawLine = [Canvas, Scale](float X, float Y, const FString& Text, const FLinearColor& Color, float Size)
	{
		FCanvasTextItem Item(FVector2D(X, Y) * Scale, FText::FromString(Text), GEngine->GetLargeFont(), Color);
		Item.Scale = FVector2D(Size * Scale);
		Item.EnableShadow(FLinearColor(0.f, 0.f, 0.f, 0.8f));
		Canvas->DrawItem(Item);
	};

	// The last cycle's first strike of every fighter, on both paths. A value stays until the next cycle starts.
	const auto DescribePath = [this](EAECShowcasePath Path)
	{
		FString Text;
		for (const AAECShowcaseMannequin* Mannequin : Mannequins)
		{
			float Error = 0.f;
			if (const AAECShowcaseFighter* Fighter = Cast<AAECShowcaseFighter>(Mannequin))
			{
				Text += Fighter->GetStrikeError(Path, Error) ? FString::Printf(TEXT("%+5.0f"), Error) : FString(TEXT("    -"));
			}
		}
		return Text + TEXT(" ms");
	};
	DrawLine(60.f, 880.f, bDriveByClock ? TEXT("IMPACTS DRIVEN BY: EVENT CLOCK") : TEXT("IMPACTS DRIVEN BY: ANIM NOTIFIES"),
		AAECShowcaseMannequin::PathColor(bDriveByClock ? EAECShowcasePath::Clock : EAECShowcasePath::Notify), 1.7f);
	DrawLine(60.f, 930.f, TEXT("Strike error, notify:  ") + DescribePath(EAECShowcasePath::Notify), AAECShowcaseMannequin::PathColor(EAECShowcasePath::Notify), 1.3f);
	DrawLine(60.f, 965.f, TEXT("Strike error, clock:   ") + DescribePath(EAECShowcasePath::Clock), AAECShowcaseMannequin::PathColor(EAECShowcasePath::Clock), 1.3f);
	DrawLine(60.f, 1005.f, FString::Printf(TEXT("Animation updated every %d frames. Live values of this run, illustrative; results are in the benchmark."), AnimUpdateRate),
		FLinearColor(0.8f, 0.8f, 0.8f), 1.0f);
}
