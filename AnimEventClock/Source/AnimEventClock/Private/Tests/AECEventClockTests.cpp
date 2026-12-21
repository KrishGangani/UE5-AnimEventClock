// P06 AnimEventClock (demo) - the event clock component in a real (minimal) world: due times, and a handler that destroys the
// actor in the middle of dispatch (02 §8). Run: Tools\run_tests.bat, filter
// "AnimEventClock.Clock". Needs Tools\make_assets.bat first (it uses the demo montages).

#include "AECClockTestListener.h"
#include "AECDemoMontages.h"
#include "AECEventClockComponent.h"
#include "Animation/AnimMontage.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "Misc/AutomationTest.h"
#include "Tests/AutomationCommon.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AECClockTestListener)

void UAECClockTestListener::HandleEvent(const FAECEventInfo& Event)
{
	Received.Add(Event);
	if (bReacted || Reaction == EReaction::None || Event.EventName != ReactTo || Event.Phase != ReactToPhase)
	{
		return;
	}
	bReacted = true;
	AActor* Owner = Event.Owner;
	UAECEventClockComponent* Clock = Owner ? Owner->FindComponentByClass<UAECEventClockComponent>() : nullptr;
	switch (Reaction)
	{
	case EReaction::DestroyOwner: if (Owner) { Owner->Destroy(); } break;
	case EReaction::StopAction:   if (Clock) { Clock->StopAction(); } break;
	case EReaction::PlayAnother:  if (Clock) { Clock->PlayAction(Another, 1.f); } break;
	case EReaction::JumpTo:       if (Clock) { Clock->JumpToSection(JumpSection); } break;
	default: break;
	}
}

#if WITH_DEV_AUTOMATION_TESTS

namespace AECClockTests
{
	constexpr EAutomationTestFlags Flags = EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter;

	/** A game world that has begun play (the engine's test world: created, played, ended and destroyed by
	 *  FTestWorldWrapper), with one actor that owns a clock (no mesh: the clock alone). */
	struct FClockWorld
	{
		FTestWorldWrapper Wrapper;   // first, so it is destroyed last
		UWorld* World = nullptr;
		AActor* Actor = nullptr;
		UAECEventClockComponent* Clock = nullptr;
		UAECClockTestListener* Listener = nullptr;

		FClockWorld()
		{
			if (!Wrapper.CreateTestWorld(EWorldType::Game) || !Wrapper.BeginPlayInTestWorld())
			{
				return;   // IsReady() is false; the wrapper keeps the reason
			}
			World = Wrapper.GetTestWorld();
			Actor = World->SpawnActor<AActor>();
			Clock = NewObject<UAECEventClockComponent>(Actor);
			Clock->bDriveMontage = false;
			Clock->RegisterComponent();
			Listener = NewObject<UAECClockTestListener>();
			Clock->OnClockEvent.AddDynamic(Listener, &UAECClockTestListener::HandleEvent);
		}

		/** False if the world could not be made; the test reports the wrapper's messages. */
		bool IsReady(FAutomationTestBase& Test) const
		{
			Wrapper.ForwardErrorMessages(&Test);
			return Clock != nullptr;
		}

		/** The clock reads the world's game time: move it, then let the clock tick once. */
		void TickAt(double Time)
		{
			World->TimeSeconds = Time;
			if (IsValid(Clock) && Clock->IsActionActive())
			{
				Clock->TickComponent(0.f, LEVELTICK_All, nullptr);
			}
		}

		/** The events received, as "Name/phase[!]" (! = interrupted); only one action's with Action set. */
		FString Sequence(int32 Action = INDEX_NONE) const
		{
			TArray<FString> Parts;
			for (const FAECEventInfo& Event : Listener->Received)
			{
				if (Action != INDEX_NONE && Event.ActionId != Action)
				{
					continue;
				}
				const TCHAR* Phase = (Event.Phase == EAECEventPhase::WindowBegin) ? TEXT("b") : (Event.Phase == EAECEventPhase::WindowEnd) ? TEXT("e") : TEXT("i");
				Parts.Add(FString::Printf(TEXT("%s/%s%s"), *Event.EventName.ToString(), Phase, Event.bInterrupted ? TEXT("!") : TEXT("")));
			}
			return FString::Join(Parts, TEXT(" "));
		}
	};

	UAnimMontage* LoadDemo(int32 SpecIndex)
	{
		return LoadObject<UAnimMontage>(nullptr, *AECDemo::GetMontageObjectPath(AECDemo::GetMontageSpecs()[SpecIndex], false));
	}

	/** A key's position in montage time, by name and phase; -1 if the timeline has no such key. */
	double KeyPosition(const FAECMontageTimeline& Timeline, FName Name, EAECEventPhase Phase)
	{
		for (const FAECTimelineKey& Key : Timeline.GetKeys())
		{
			if (Key.Name == Name && Key.Phase == Phase)
			{
				return Key.Position;
			}
		}
		return -1.0;
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FAECClockDueTimesTest, "AnimEventClock.Clock.DueTimesAndDestroyDuringDispatch", AECClockTests::Flags)
bool FAECClockDueTimesTest::RunTest(const FString& Parameters)
{
	using namespace AECClockTests;
	UAnimMontage* Attack = LoadDemo(0);
	if (!TestNotNull(TEXT("demo montage loads"), Attack))
	{
		return false;
	}
	FClockWorld W;
	if (!TestTrue(TEXT("a test world"), W.IsReady(*this)))
	{
		return false;
	}
	const double Start = W.World->GetTimeSeconds();
	const int32 Action = W.Clock->PlayAction(Attack, 2.f);
	TestTrue(TEXT("an action id"), Action != INDEX_NONE);
	for (int32 Frame = 1; Frame <= 300; ++Frame)
	{
		W.TickAt(Start + Frame / 60.0);
	}
	TestEqual(TEXT("every key once, in order"), W.Sequence(), FString(TEXT("Wind/i HitWindow/b Hit1/i Hit2/i HitWindow/e Recover/i")));
	const FAECMontageTimeline Timeline = FAECMontageTimeline::Build(*Attack);
	for (const FAECEventInfo& Event : W.Listener->Received)
	{
		const FAECTimelineKey& Key = Timeline.GetKeys()[Event.KeyIndex];
		TestNearlyEqual(*FString::Printf(TEXT("%s due at start + position / rate"), *Event.EventName.ToString()), Event.DueTime, Start + Key.Position / 2.0, 1e-4);
		TestTrue(*FString::Printf(TEXT("%s never early, and less than one frame late"), *Event.EventName.ToString()),
			Event.LatenessSeconds >= -1e-6f && Event.LatenessSeconds < 1.f / 60.f);
		TestEqual(TEXT("the action id"), Event.ActionId, Action);
	}
	TestFalse(TEXT("the action ends at the montage's end"), W.Clock->IsActionActive());

	// A handler that destroys the actor in the middle of dispatch: dispatch stops, later frames are safe (02 §8).
	FClockWorld D;
	if (!TestTrue(TEXT("a second test world"), D.IsReady(*this)))
	{
		return false;
	}
	D.Listener->ReactOn(UAECClockTestListener::EReaction::DestroyOwner, TEXT("Wind"), EAECEventPhase::Instant);
	const double DStart = D.World->GetTimeSeconds();
	D.Clock->PlayAction(Attack, 1.f);
	D.TickAt(DStart + 3.0);   // Wind's handler destroys the actor; the window's begin and Hit1 were due in the same frame
	TestEqual(TEXT("dispatch stops with the actor"), D.Sequence(), FString(TEXT("Wind/i")));
	D.TickAt(DStart + 7.0);
	TestEqual(TEXT("nothing fires after the actor is gone"), D.Listener->Received.Num(), 1);
	return true;
}

// The other three things a handler may do while events are being dispatched (02 §6.1, §8): stop the action, start another,
// jump. Each takes effect at the due time of the event being handled, not at the frame's time.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FAECClockHandlerReactionsTest, "AnimEventClock.Clock.HandlersStopReplaceAndJumpDuringDispatch", AECClockTests::Flags)
bool FAECClockHandlerReactionsTest::RunTest(const FString& Parameters)
{
	using namespace AECClockTests;
	using EReaction = UAECClockTestListener::EReaction;
	UAnimMontage* Attack = LoadDemo(0);
	UAnimMontage* Combo = LoadDemo(1);
	if (!TestNotNull(TEXT("attack montage loads"), Attack) || !TestNotNull(TEXT("combo montage loads"), Combo))
	{
		return false;
	}
	const FAECMontageTimeline AttackKeys = FAECMontageTimeline::Build(*Attack);
	const FAECMontageTimeline ComboKeys = FAECMontageTimeline::Build(*Combo);
	const double Hit1Position = KeyPosition(AttackKeys, TEXT("Hit1"), EAECEventPhase::Instant);
	const double A1Position = KeyPosition(ComboKeys, TEXT("A1"), EAECEventPhase::Instant);
	const double B1Position = KeyPosition(ComboKeys, TEXT("B1"), EAECEventPhase::Instant);
	const double C1Position = KeyPosition(ComboKeys, TEXT("C1"), EAECEventPhase::Instant);
	const double WindowBegin = KeyPosition(ComboKeys, TEXT("ComboWindow"), EAECEventPhase::WindowBegin);
	if (!TestTrue(TEXT("the demo keys exist"), Hit1Position > 0.0 && A1Position > 0.0 && B1Position > 0.0 && C1Position > 0.0 && WindowBegin > 0.0)
		|| !TestEqual(TEXT("the combo has three sections"), ComboKeys.GetSections().Num(), 3))
	{
		return false;
	}

	// Stop: one long frame in which every key of the attack is due. Hit1's handler stops the action, so the keys after it
	// do not fire, and the window that was open closes at Hit1's due time.
	{
		FClockWorld W;
		if (!TestTrue(TEXT("stop: a test world"), W.IsReady(*this)))
		{
			return false;
		}
		W.Listener->ReactOn(EReaction::StopAction, TEXT("Hit1"), EAECEventPhase::Instant);
		const double Start = W.World->GetTimeSeconds();
		W.Clock->PlayAction(Attack, 1.f);
		W.TickAt(Start + 7.0);
		TestEqual(TEXT("stop: nothing after the handled event; the open window closes"), W.Sequence(), FString(TEXT("Wind/i HitWindow/b Hit1/i HitWindow/e!")));
		if (W.Listener->Received.Num() == 4)
		{
			TestNearlyEqual(TEXT("stop: the window closes at the handled event's due time"), W.Listener->Received[3].DueTime, Start + Hit1Position, 1e-4);
		}
		TestFalse(TEXT("stop: the action is over"), W.Clock->IsActionActive());
		TestFalse(TEXT("stop: no window is open"), W.Clock->IsWindowOpen(TEXT("HitWindow")));
	}

	// Replace: Hit1's handler starts the combo. The attack ends there (its window closes), and the rest of the same frame
	// is advanced on the combo, whose due times count from Hit1's due time.
	{
		FClockWorld W;
		if (!TestTrue(TEXT("replace: a test world"), W.IsReady(*this)))
		{
			return false;
		}
		W.Listener->ReactOn(EReaction::PlayAnother, TEXT("Hit1"), EAECEventPhase::Instant);
		W.Listener->Another = Combo;
		const double Start = W.World->GetTimeSeconds();
		const int32 First = W.Clock->PlayAction(Attack, 1.f);
		W.TickAt(Start + 7.0);
		TestEqual(TEXT("replace: the old action ends at the handled event"), W.Sequence(First), FString(TEXT("Wind/i HitWindow/b Hit1/i HitWindow/e!")));
		TestEqual(TEXT("replace: the new action is the running one"), W.Clock->GetActionId(), First + 1);
		TestEqual(TEXT("replace: the rest of the frame is advanced on the new action"), W.Sequence(First + 1), FString(TEXT("A1/i ComboWindow/b ComboWindow/e B1/i")));
		for (const FAECEventInfo& Event : W.Listener->Received)
		{
			if (Event.ActionId == First + 1 && ComboKeys.GetKeys().IsValidIndex(Event.KeyIndex))
			{
				TestNearlyEqual(*FString::Printf(TEXT("replace: %s is due from the handled event's due time"), *Event.EventName.ToString()),
					Event.DueTime, Start + Hit1Position + ComboKeys.GetKeys()[Event.KeyIndex].Position, 1e-4);
			}
		}
	}

	// Jump forward out of a window: the window's begin handler jumps to section C. The window closes right there
	// (interrupted), section B's key never fires, and section C's keys are due from the jump.
	{
		FClockWorld W;
		if (!TestTrue(TEXT("jump forward: a test world"), W.IsReady(*this)))
		{
			return false;
		}
		W.Listener->ReactOn(EReaction::JumpTo, TEXT("ComboWindow"), EAECEventPhase::WindowBegin);
		W.Listener->JumpSection = TEXT("C");
		const double Start = W.World->GetTimeSeconds();
		W.Clock->PlayAction(Combo, 1.f);
		W.TickAt(Start + 2.0);
		TestEqual(TEXT("jump forward: the window it leaves closes at the handled event"), W.Sequence(), FString(TEXT("A1/i ComboWindow/b ComboWindow/e!")));
		TestFalse(TEXT("jump forward: the window is closed"), W.Clock->IsWindowOpen(TEXT("ComboWindow")));
		for (int32 Frame = 1; Frame <= 300; ++Frame)
		{
			W.TickAt(Start + 2.0 + Frame / 60.0);
		}
		TestEqual(TEXT("jump forward: the skipped section's key never fires"), W.Sequence(), FString(TEXT("A1/i ComboWindow/b ComboWindow/e! C1/i End/i")));
		if (W.Listener->Received.Num() == 5)
		{
			TestNearlyEqual(TEXT("jump forward: the closing end is due at the handled event"), W.Listener->Received[2].DueTime, Start + WindowBegin, 1e-4);
			TestNearlyEqual(TEXT("jump forward: C1 is due from the jump"), W.Listener->Received[3].DueTime,
				Start + WindowBegin + (C1Position - ComboKeys.GetSections()[2].Start), 1e-4);
			TestEqual(TEXT("jump forward: no new pass"), W.Listener->Received[3].Pass, 0);
		}
		TestFalse(TEXT("jump forward: the action ends at the montage's end"), W.Clock->IsActionActive());
	}

	// Jump back: B1's handler jumps to section A. Montage time already passed is a new pass: its keys fire again with
	// pass 1, due from B1's due time, and the rest of the frame is advanced on the new path.
	{
		FClockWorld W;
		if (!TestTrue(TEXT("jump back: a test world"), W.IsReady(*this)))
		{
			return false;
		}
		W.Listener->ReactOn(EReaction::JumpTo, TEXT("B1"), EAECEventPhase::Instant);
		W.Listener->JumpSection = TEXT("A");
		const double Start = W.World->GetTimeSeconds();
		W.Clock->PlayAction(Combo, 1.f);
		W.TickAt(Start + 4.0);
		TestEqual(TEXT("jump back: the rest of the frame is advanced on the new path"), W.Sequence(), FString(TEXT("A1/i ComboWindow/b ComboWindow/e B1/i A1/i")));
		if (W.Listener->Received.Num() == 5)
		{
			TestEqual(TEXT("jump back: the handled event is on the first pass"), W.Listener->Received[3].Pass, 0);
			TestEqual(TEXT("jump back: the repeated key is a new pass"), W.Listener->Received[4].Pass, 1);
			TestNearlyEqual(TEXT("jump back: the repeated key is due from the handled event's due time"), W.Listener->Received[4].DueTime, Start + B1Position + A1Position, 1e-4);
		}
		for (int32 Frame = 1; Frame <= 400; ++Frame)
		{
			W.TickAt(Start + 4.0 + Frame / 60.0);
		}
		TestEqual(TEXT("jump back: the second pass plays to the end, and the handler's key does not jump again"), W.Sequence(),
			FString(TEXT("A1/i ComboWindow/b ComboWindow/e B1/i A1/i ComboWindow/b ComboWindow/e B1/i C1/i End/i")));
		for (int32 Index = 4; Index < W.Listener->Received.Num(); ++Index)
		{
			TestEqual(*FString::Printf(TEXT("jump back: event %d is on the second pass"), Index), W.Listener->Received[Index].Pass, 1);
		}
		TestFalse(TEXT("jump back: the action ends at the montage's end"), W.Clock->IsActionActive());
	}
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
