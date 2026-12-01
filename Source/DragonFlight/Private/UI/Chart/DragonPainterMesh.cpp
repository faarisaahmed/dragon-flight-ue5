#include "UI/DragonPainter.h"

#include "Rendering/DrawElements.h"
#include "Rendering/RenderingCommon.h"
#include "Rendering/SlateResourceHandle.h"
#include "Styling/SlateBrush.h"
#include "Textures/SlateShaderResource.h"

// FDragonPainter::TexturedMesh (IMPL_M3 P7): kept apart from DragonPainter.cpp so the M3 chart's one
// addition to the painter lands without touching the M1C file. The minimap disc and the ink reveal
// use it: a fan or ring of triangles that samples a texture at arbitrary UVs, which a box cannot do.

namespace
{
	// Below this alpha the mesh is invisible (the painter's own threshold).
	constexpr float KMinMeshA = 0.003f;
}

void FDragonPainter::TexturedMesh(const FSlateBrush* Brush, TArrayView<const FVector2D> LocalPoints, TArrayView<const FVector2D> UVs,
	TArrayView<const uint16> Indices, const FLinearColor& C)
{
	const int32 N = LocalPoints.Num();
	if (!Brush || N < 3 || UVs.Num() != N || Indices.Num() < 3) return;
	// A brush without a texture (missing art, the atlas's placeholder before its first upload) draws nothing.
	if (Brush->GetDrawType() == ESlateBrushDrawType::NoDrawType) return;
	if (!Brush->GetResourceObject() && Brush->GetResourceName().IsNone()) return;
	const FLinearColor Col = Apply(C);
	if (Col.A <= KMinMeshA) return;
	const FSlateResourceHandle& Handle = Brush->GetRenderingResource();
	const FSlateShaderResourceProxy* Proxy = Handle.IsValid() ? Handle.GetResourceProxy() : nullptr;
	if (!Proxy) return;

	const FSlateRenderTransform& RT = Geo.GetAccumulatedRenderTransform();
	// Custom verts skip the batcher's colour packing: pack as it does (sRGB vertex colours).
	const FColor VC = Col.ToFColor(true);
	const FVector2D O = Off();
	TArray<FSlateVertex> Verts;
	TArray<SlateIndex> Idx;
	Verts.Reserve(N);
	Idx.Reserve(Indices.Num());
	for (int32 i = 0; i < N; ++i)
	{
		// The texture may sit inside an atlas: map the brush UV into the resource's own region. UVs
		// clamp to the sheet (a disc near the world's edge must not wrap to the far side).
		const FVector2f UV((float)FMath::Clamp(UVs[i].X, 0.0, 1.0), (float)FMath::Clamp(UVs[i].Y, 0.0, 1.0));
		const FVector2f TexUV = Proxy->StartUV + Proxy->SizeUV * UV;
		const FVector2f Pos((float)(LocalPoints[i].X + O.X), (float)(LocalPoints[i].Y + O.Y));
		Verts.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(RT, Pos, TexUV, VC));
	}
	// Whole triangles only, and never an index past the vertices (a malformed mesh draws what is valid).
	const int32 Tri = Indices.Num() / 3 * 3;
	for (int32 i = 0; i < Tri; i += 3)
	{
		if (Indices[i] >= N || Indices[i + 1] >= N || Indices[i + 2] >= N) continue;
		Idx.Add((SlateIndex)Indices[i]);
		Idx.Add((SlateIndex)Indices[i + 1]);
		Idx.Add((SlateIndex)Indices[i + 2]);
	}
	if (Idx.Num() < 3) return;
	FSlateDrawElement::MakeCustomVerts(Out, CurrentLayer, Handle, Verts, Idx, nullptr, 0, 0);
	++Elements;
}
