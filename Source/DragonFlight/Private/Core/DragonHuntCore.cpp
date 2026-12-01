#include "Core/DragonHuntCore.h"

#include "Core/DragonCoreTypes.h"

namespace DragonCore
{
	namespace Hunt
	{
		namespace
		{
			// The web game's ATTN table (hunters.js:104) in Act order, then the M2 acts. An act with a
			// throw, a horn or a pointing arm in it is a man looking straight at the dragon (1); a man on
			// his back or cowering sees nothing he will act on (0).
			const double HuntAttnTable[static_cast<int>(Act::Count)] =
			{
				0.0,    // Sleep
				0.32,   // Eat
				0.4,    // Sit
				0.38,   // Chat
				0.42,   // Work
				0.5,    // Tend
				0.3,    // Stoop
				0.55,   // Haul
				0.65,   // Walk
				0.85,   // Patrol
				1.0,    // Guard
				1.0,    // Roused
				0.9,    // Run: sprinting, he watches his feet as much as the sky
				1.0,    // WindUp
				1.0,    // Throw
				1.0,    // Cast
				1.0,    // HornBlow
				1.0,    // Point
				1.0,    // Brace
				0.55,   // CartHaul: hauling, as Haul
				0.0,    // Lying
				0.0,    // GetUp
				0.0,    // Stagger
				0.0     // Cower
			};

			const char* const HuntRoleNames[static_cast<int>(Role::Count)] =
			{
				"lagleader", "netthrower", "thrownetter", "hornman", "watch", "crew"
			};

			const char* const HuntStateNames[static_cast<int>(State::Count)] =
			{
				"calm", "suspicious", "investigate", "search", "alert", "knocked", "gettingup", "staggered",
				"fleeing", "regroup", "duty", "sprawled"
			};

			const char* const HuntActNames[static_cast<int>(Act::Count)] =
			{
				"sleep", "eat", "sit", "chat", "work", "tend", "stoop", "haul", "walk", "patrol", "guard", "roused",
				"run", "windup", "throw", "cast", "hornblow", "point", "brace", "carthaul", "lying", "getup",
				"stagger", "cower"
			};

			const char* const HuntStageNames[static_cast<int>(Stage::Count)] =
			{
				"none", "shadow", "pin", "close", "bind", "secure", "fallback", "herd"
			};

			const char* const HuntHornNames[static_cast<int>(HornCall::Count)] =
			{
				"sighted", "converge", "down", "away", "rise"
			};

			/** The four Custom sliders are 0.5..1.5 in the settings screen; a hand-edited file cannot go wider. */
			double HuntSlider(double V)
			{
				return Clamp(V, 0.5, 1.5);
			}
		}

		double AttentionFor(Act A)
		{
			const int I = static_cast<int>(A);
			return (I >= 0 && I < static_cast<int>(Act::Count)) ? HuntAttnTable[I] : 0.6;   // web: ATTN[act] ?? 0.6
		}

		const char* RoleName(Role R)
		{
			const int I = static_cast<int>(R);
			return (I >= 0 && I < static_cast<int>(Role::Count)) ? HuntRoleNames[I] : "?";
		}

		const char* StateName(State S)
		{
			const int I = static_cast<int>(S);
			return (I >= 0 && I < static_cast<int>(State::Count)) ? HuntStateNames[I] : "?";
		}

		const char* ActName(Act A)
		{
			const int I = static_cast<int>(A);
			return (I >= 0 && I < static_cast<int>(Act::Count)) ? HuntActNames[I] : "?";
		}

		const char* StageName(Stage S)
		{
			const int I = static_cast<int>(S);
			return (I >= 0 && I < static_cast<int>(Stage::Count)) ? HuntStageNames[I] : "?";
		}

		const char* HornName(HornCall C)
		{
			const int I = static_cast<int>(C);
			return (I >= 0 && I < static_cast<int>(HornCall::Count)) ? HuntHornNames[I] : "?";
		}

		Tuning TuningFor(Difficulty D, double Sight, double Aim, double Grip, double Pursuit)
		{
			Tuning T;   // the struct's defaults are Watchful
			switch (D)
			{
			case Difficulty::Gentle:
				T.ReachMul = 0.75;
				T.Rate = 1.0;
				T.Stagger = 1.2;
				T.MaxInFlight = 1;
				// A net holds as much on Gentle as anywhere (24 / 30): at 0.7 two hand nets and two
				// throw-nets made 76 and the capture never closed. Gentle is gentler by cadence.
				T.BindMul = 1.0;
				T.MercyS = 3.0;
				T.AimMul = 0.7;
				T.PursuitMul = 0.9;
				T.OwnCooldownS = 5.0;
				T.GroundChainLockS = 10.0;
				T.CastWindUpS = 1.4;
				T.FirstNetDelayS = 2.0;
				T.StruggleAutoChance = 0.8;
				break;
			case Difficulty::Relentless:
				T.ReachMul = 1.2;
				T.Rate = 1.7;
				T.Stagger = 0.4;
				T.MaxInFlight = 3;
				T.BindMul = 1.25;
				T.MercyS = 1.2;
				T.AimMul = 1.15;
				T.PursuitMul = 1.1;
				T.OwnCooldownS = 2.2;
				T.GroundChainLockS = 1.5;
				T.FirstNetDelayS = 0.0;
				T.StruggleAutoChance = 0.45;
				break;
			case Difficulty::Custom:
				// Watchful scaled by the sliders. Pursuit drives both how fast they close and how fast
				// they make up their minds: a slow lag that notices instantly would not read as "slow".
				T.ReachMul *= HuntSlider(Sight);
				T.AimMul *= HuntSlider(Aim);
				T.BindMul *= HuntSlider(Grip);
				T.PursuitMul *= HuntSlider(Pursuit);
				T.Rate *= HuntSlider(Pursuit);
				break;
			case Difficulty::Watchful:
			case Difficulty::Count:
			default:
				break;
			}
			return T;
		}
	}
}
