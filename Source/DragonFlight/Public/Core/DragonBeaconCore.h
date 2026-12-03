#pragma once

// UE-free (see DragonCoreTypes.h). The beacon relay (SYS_Hunters §3.8; STORY_BIBLE §6.4 "Beacon relay: a
// sighting lights fires headland to headland toward Ketill. Counter: outrun it to the next cairn and douse it
// (dive, then shake spray over it)"; §8 V beat 4 "Hestr -> Steðji -> Varpa -> Ketill"; IMPL_M6 §13).
//
//   Cold      the pyre stacked, the keeper in his hut
//   Noticing  a neighbour is burning: the keeper will see it after NoticeBaseS + NoticeRandS * rand (x NightMul
//             at night unless an owl keeps the post); whether he sees it at all depends on the air (clear 1,
//             overcast 0.5, fog 0.2: a keeper who misses it looks again a while later)
//   Catching  the tinder is lit: CatchS seconds until the pyre is ablaze (rain may put the tinder out: he tries again)
//   Lit       burning: its neighbours start Noticing (an edge joins posts that see each other: Data/World/Hunt.json)
//   Doused    he came over it wet and shook the spray down (2 s; 5 s once it is ablaze): it relays nothing
//
// Dousing (the counter): he hovers within DouseR of the pyre, below DouseAglMax and DouseSpeedMax, wet at least
// DouseWetMin (a skim or a dive first). A spark within 6 m LIGHTS an unlit pyre (fire is his betrayer).
// Deterministic for a seed; Dt in seconds; positions in metres.

#include "Core/DragonCoreTypes.h"
#include "Core/DragonHuntCore.h"
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Beacon
		{
			enum class State : uint8_t { Cold, Noticing, Catching, Lit, Doused, Count };
			const char* StateName(State S);

			struct Post
			{
				std::string Id;
				std::string Island;
				Vec3 Pos;                      // the pyre (top of the cairn)
				std::vector<int> Next;         // posts that can see this one burn (both ways: the graph is undirected)
				bool bOwl = false;             // a keeper awake at night (Ketill's rim post)
				bool bEnd = false;             // the chain's end (Ketill): lit = the Tíund knows
			};

			struct Params
			{
				double NoticeBaseS = 30.0;
				double NoticeRandS = 20.0;
				double NightMul = 2.5;
				double RetryS = 25.0;          // a keeper who missed it (fog) or whose tinder failed (rain) tries again
				double CatchS = 10.0;
				double DouseR = 14.0;
				double DouseAglMax = 22.0;
				double DouseSpeedMax = 14.0;
				double DouseWetMin = 0.55;
				double DouseColdS = 2.0;       // Cold, Noticing or Catching
				double DouseLitS = 5.0;        // ablaze
				double SparkLightR = 6.0;
			};

			struct Env
			{
				bool bNight = false;
				double Visibility01 = 1.0;     // 1 clear, 0.5 overcast, 0.2 fog
				double Rain01 = 0.0;
				Vec3 Dragon;
				double DragonAglM = 1e9;
				double DragonSpeed = 0.0;
				double DragonWet01 = 0.0;
			};

			struct Event
			{
				enum class Kind : uint8_t { Noticed, Catching, Lit, Doused, ReachedEnd } What = Kind::Lit;
				int PostIndex = -1;
				std::string Why;
			};

			struct PostState
			{
				State S = State::Cold;
				double T = 0.0;                // seconds in this state
				double NoticeAt = 0.0;         // Noticing: seconds until the keeper acts
				double DouseHeld = 0.0;        // seconds of his spray over it
				int From = -1;                 // the post whose fire it saw
			};

			class Relay
			{
			public:
				void SetPosts(const std::vector<Post>& InPosts, uint32_t Seed = 7);
				void Reset();
				int Find(const std::string& Id) const;
				int Num() const { return static_cast<int>(Posts.size()); }
				const Post& GetPost(int I) const { return Posts[static_cast<size_t>(I)]; }
				const PostState& GetState(int I) const { return St[static_cast<size_t>(I)]; }

				/** A sighting (or the story) lights this post's tinder now: Catching. False if it was not Cold/Noticing. */
				bool Ignite(int I, const std::string& Why);
				/** A spark burst at P: lights any unlit pyre within SparkLightR. */
				void SparkAt(const Vec3& P);
				/** Everything back to Cold (a new day: the pyres re-stacked). */
				void ColdAll();
				/** Shots: put a post in a state directly. */
				void Force(int I, State S);

				void Tick(double Dt, const Env& E, const Params& P, std::vector<Event>& Out);

				int CountIn(State S) const;
				bool EndLit() const;
				/** The post he is dousing now (-1 none) and how far through (0..1). */
				int Dousing(double* Out01 = nullptr) const { if (Out01) *Out01 = DousingFrac; return DousingIdx; }

			private:
				std::vector<Post> Posts;
				std::vector<PostState> St;
				Rng R;
				uint32_t SeedV = 7;
				int DousingIdx = -1;
				double DousingFrac = 0.0;
				std::vector<std::pair<int, std::string>> Pending;   // ignitions waiting for the next Tick (events go out there)
				void Enter(int I, State S, std::vector<Event>* Out, const std::string& Why);
				double NoticeDelay(int I, const Env& E, const Params& P);
			};

			/** Edges: posts within MaxM of each other whose pyres see each other (LineClear(a, b)); for hunt_sites.py's twin. */
			template <typename FClear>
			void Connect(std::vector<Post>& Posts, double MaxM, FClear LineClear)
			{
				for (Post& A : Posts) A.Next.clear();
				for (size_t i = 0; i < Posts.size(); ++i)
					for (size_t j = i + 1; j < Posts.size(); ++j)
						if (Dist(Posts[i].Pos, Posts[j].Pos) <= MaxM && LineClear(Posts[i].Pos, Posts[j].Pos))
						{
							Posts[i].Next.push_back(static_cast<int>(j));
							Posts[j].Next.push_back(static_cast<int>(i));
						}
			}
		}
	}
}
