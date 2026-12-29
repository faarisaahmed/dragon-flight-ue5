// Quick look at an exported file without waiting for a renderer: z-buffer, sky light from many shadow maps.
#include <math.h>
#include <stdlib.h>
#include <string.h>
#define RAS(W,H,NT,...) for(int t=0;t<NT;t++){const int*q=T+3*t;const float*a=S+4*q[0],*b=S+4*q[1],*c=S+4*q[2]; \
 if(a[2]<=0||b[2]<=0||c[2]<=0)continue; \
 float ar=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]); if(fabsf(ar)<1e-9f)continue; \
 float mx=fminf(a[0],fminf(b[0],c[0])),Mx=fmaxf(a[0],fmaxf(b[0],c[0])),my=fminf(a[1],fminf(b[1],c[1])),My=fmaxf(a[1],fmaxf(b[1],c[1])); \
 int x0=(int)fmaxf(0,ceilf(mx-.5f)),x1=(int)fminf(W-1,floorf(Mx-.5f)),y0=(int)fmaxf(0,ceilf(my-.5f)),y1=(int)fminf(H-1,floorf(My-.5f)); \
 for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){float px=x+.5f,py=y+.5f; \
 float u=((b[0]-px)*(c[1]-py)-(b[1]-py)*(c[0]-px))/ar,v=((c[0]-px)*(a[1]-py)-(c[1]-py)*(a[0]-px))/ar,w=1-u-v; \
 if(u<-1e-5f||v<-1e-5f||w<-1e-5f)continue; __VA_ARGS__ }}
// S: screen x,y, 1/depth (bigger is nearer), pad. id/bary buffers out
void vis(const float*S,const int*T,int NT,int W,int H,float*Z,int*I,float*B,int first){
 RAS(W,H,NT,{float z=u*a[2]+v*b[2]+w*c[2];int k=y*W+x;if(z>Z[k]){Z[k]=z;I[k]=t+first;float ua=u*a[2]/z,vb=v*b[2]/z;B[2*k]=ua;B[2*k+1]=vb;}})
}
// orthographic depth only (larger is nearer the light; S z made positive by the caller)
void dep(const float*S,const int*T,int NT,int W,int H,float*Z){
 RAS(W,H,NT,{float z=u*a[2]+v*b[2]+w*c[2];int k=y*W+x;if(z>Z[k])Z[k]=z;})
}

// the same with a cut-out: uv per vertex, alpha picture of A x A2, only for triangles whose flag is set
void visa(const float*S,const int*T,int NT,int W,int H,float*Z,int*I,float*B,int first,const float*UV,const int*al,const float*A,const int*aw,const int*ah){
 RAS(W,H,NT,{float z=u*a[2]+v*b[2]+w*c[2];int k=y*W+x;if(z>Z[k]){float ua=u*a[2]/z,vb=v*b[2]/z,wc=1-ua-vb;int o=al[t];
  if(o>=0){float tu=ua*UV[2*q[0]]+vb*UV[2*q[1]]+wc*UV[2*q[2]],tv=ua*UV[2*q[0]+1]+vb*UV[2*q[1]+1]+wc*UV[2*q[2]+1];int ww=aw[0],hh=ah[0];
   int ix=((int)floorf(tu*ww)%ww+ww)%ww,iy=((int)floorf((1-tv)*hh)%hh+hh)%hh;if(A[o+iy*ww+ix]<.35f)continue;}
  Z[k]=z;I[k]=t+first;B[2*k]=ua;B[2*k+1]=vb;}})
}
