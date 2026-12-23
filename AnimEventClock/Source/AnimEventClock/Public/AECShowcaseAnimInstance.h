// P06 AnimEventClock (showcase) - the smallest anim graph the Showcase mannequins need, written in C++. Media only.

#pragma once

#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimNode_SequencePlayer.h"
#include "AnimNodes/AnimNode_Slot.h"
#include "AECShowcaseAnimInstance.generated.h"

class UAnimSequence;

/** The graph: an idle sequence -> DefaultSlot -> output. A montage plays over the idle and blends back to it. */
USTRUCT()
struct FAECShowcaseAnimProxy : public FAnimInstanceProxy
{
	GENERATED_BODY()

	FAECShowcaseAnimProxy() = default;
	explicit FAECShowcaseAnimProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}

	/** Before the instance initializes: what plays under the montages, and where in it to start (seconds). */
	void SetIdle(UAnimSequence* Sequence, float StartPosition);

protected:
	//~ Begin FAnimInstanceProxy
	virtual void Initialize(UAnimInstance* InAnimInstance) override;
	virtual FAnimNode_Base* GetCustomRootNode() override { return &Slot; }
	virtual void GetCustomNodes(TArray<FAnimNode_Base*>& OutNodes) override;
	//~ End FAnimInstanceProxy

private:
	UPROPERTY(Transient)
	FAnimNode_SequencePlayer_Standalone Idle;

	UPROPERTY(Transient)
	FAnimNode_Slot Slot;
};

/**
 * Idle under montages, without an Animation Blueprint. The benchmark characters use a plain UAnimInstance (no pose under a
 * montage); the Showcase mannequins stand between strikes, so they need an idle below the slot. Root motion is taken out
 * of the pose and not applied, so a fighter stays on its spot.
 */
UCLASS(Transient)
class UAECShowcaseAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	/** Sets the idle and starts the graph again with it. */
	void SetIdle(UAnimSequence* Sequence, float StartPosition);

protected:
	//~ Begin UAnimInstance
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FAECShowcaseAnimProxy(this); }
	//~ End UAnimInstance
};
