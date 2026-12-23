// P06 AnimEventClock (showcase) - UAECShowcaseAnimInstance.

#include "AECShowcaseAnimInstance.h"

#include "Animation/AnimMontage.h"
#include "Animation/AnimSequence.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(AECShowcaseAnimInstance)

void FAECShowcaseAnimProxy::SetIdle(UAnimSequence* Sequence, float StartPosition)
{
	Idle.SetSequence(Sequence);
	Idle.SetStartPosition(StartPosition);
	Idle.SetLoopAnimation(true);
}

void FAECShowcaseAnimProxy::Initialize(UAnimInstance* InAnimInstance)
{
	// Linked before Super: it initializes the root node, and through the link the idle player.
	Slot.SlotName = FAnimSlotGroup::DefaultSlotName;
	Slot.Source.SetLinkNode(&Idle);
	FAnimInstanceProxy::Initialize(InAnimInstance);
}

void FAECShowcaseAnimProxy::GetCustomNodes(TArray<FAnimNode_Base*>& OutNodes)
{
	OutNodes.Add(&Idle);
	OutNodes.Add(&Slot);
}

void UAECShowcaseAnimInstance::SetIdle(UAnimSequence* Sequence, float StartPosition)
{
	SetRootMotionMode(ERootMotionMode::IgnoreRootMotion);
	GetProxyOnGameThread<FAECShowcaseAnimProxy>().SetIdle(Sequence, StartPosition);
	InitializeAnimation();   // the graph starts again, now with a sequence to play
}
