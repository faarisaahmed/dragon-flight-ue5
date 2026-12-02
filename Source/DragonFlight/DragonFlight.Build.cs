using UnrealBuildTool;

public class DragonFlight : ModuleRules
{
	public DragonFlight(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		// Each .cpp keeps small helpers in an anonymous namespace; unity builds would collide them.
		bUseUnity = false;
		PublicDependencyModuleNames.AddRange(new string[] {
			"Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput",
			"Landscape", "Water", "Niagara", "UMG", "Slate", "SlateCore",
			"Json", "JsonUtilities", "RenderCore", "RHI", "PhysicsCore",
			"DeveloperSettings", "ImageWrapper", "ProceduralMeshComponent", "HTTP",
			// IMPL_People2: two-bone IK for the skeletal people (TwoBoneIK.h)
			"AnimationCore",
			// M1C interface: the boot veil (MoviePlayer) and the Mac pointer bridge (ApplicationCore cursor).
			"MoviePlayer", "ApplicationCore"
		});
		// The Mac cursor fix (DragonGameMode.cpp) warps the system cursor.
		if (Target.Platform == UnrealTargetPlatform.Mac) PublicFrameworks.Add("CoreGraphics");
	}
}
