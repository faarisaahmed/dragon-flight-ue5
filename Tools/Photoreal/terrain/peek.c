#include <math.h>
#include <stdlib.h>
#include <dispatch/dispatch.h>
static inline float bil(const float*H,int nj,int ni,float y,float x){ if(y<0||x<0||y>=nj-1||x>=ni-1) return -50; int j=(int)y,i=(int)x; float v=y-j,u=x-i; const float*p=H+(size_t)j*ni+i; return (p[0]*(1-u)+p[1]*u)*(1-v)+(p[ni]*(1-u)+p[ni+1]*u)*v; }
// H heights (cell m), A linear albedo (3 per vertex-scale texel at an res x as many), cam in metres (x east, z south, y up) relative to the crop
void peek(const float*H,int nj,int ni,float cell,const float*A,int an,const float*AO,float cx,float cz,float cy,float head,float pitch,float fov,const float*sun,int w,int h,float haze,float*out){
  float ch=cosf(head),shh=sinf(head),cp=cosf(pitch),sp=sinf(pitch); float f=0.5f*w/tanf(fov/2);
  float ext=(ni-1)*cell; float hmax=0; for(size_t k=0;k<(size_t)nj*ni;k++) if(H[k]>hmax) hmax=H[k];
  dispatch_apply(h,dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^(size_t r){
    for(int c=0;c<w;c++){ float u=(c+.5f-w/2.f)/f,v=-(r+.5f-h/2.f)/f;
      // forward: (sin head, -cos head) in (x,z); right: (cos head, sin head)
      float fy=sp+v*cp, ff=cp-v*sp; float dx=shh*ff+ch*u, dz=-ch*ff+shh*u, dy=fy; float n=sqrtf(dx*dx+dy*dy+dz*dz); dx/=n;dy/=n;dz/=n;
      float t=2,pt=0,hit=-1; float x,y,z;
      for(int k=0;k<4000;k++){ x=cx+dx*t;z=cz+dz*t;y=cy+dy*t; if(y>hmax&&dy>0)break; if(t>ext*1.5f)break;
        float g=bil(H,nj,ni,z/cell,x/cell); if(g<0)g=0; float d=y-g; if(d<0){ float a=pt,b=t; for(int q=0;q<12;q++){float m=(a+b)/2; float gg=bil(H,nj,ni,(cz+dz*m)/cell,(cx+dx*m)/cell); if(gg<0)gg=0; if(cy+dy*m<gg)b=m;else a=m;} hit=b;break;} pt=t; t+=fmaxf(d*0.35f,fmaxf(1.2f,t*0.0012f)); }
      if(hit<0&&dy<0){hit=-cy/dy;}
      float sky[3]={0.30f+0.32f*(1-fmaxf(dy,0)),0.45f+0.25f*(1-fmaxf(dy,0)),0.72f+0.06f*(1-fmaxf(dy,0))};
      float*o=out+((size_t)r*w+c)*3; if(hit<0){for(int q=0;q<3;q++)o[q]=sky[q];continue;}
      x=cx+dx*hit;z=cz+dz*hit;y=cy+dy*hit; float gy=z/cell,gx=x/cell; float g=bil(H,nj,ni,gy,gx); float alb[3]; float nx=0,ny=1,nz=0; int sea=g<=0.02f;
      if(!sea){ float e=0.7f; nx=-(bil(H,nj,ni,gy,gx+e)-bil(H,nj,ni,gy,gx-e))/(2*e*cell); nz=-(bil(H,nj,ni,gy+e,gx)-bil(H,nj,ni,gy-e,gx))/(2*e*cell); float m=sqrtf(nx*nx+nz*nz+1); nx/=m;nz/=m;ny=1/m;
        float ay=z/ext*an-.5f,ax=x/ext*an-.5f; int j=(int)fminf(fmaxf(ay,0),an-2),i=(int)fminf(fmaxf(ax,0),an-2); float vv=fminf(fmaxf(ay-j,0),1),uu=fminf(fmaxf(ax-i,0),1); const float*p=A+((size_t)j*an+i)*3; for(int q=0;q<3;q++) alb[q]=(p[q]*(1-uu)+p[q+3]*uu)*(1-vv)+(p[an*3+q]*(1-uu)+p[an*3+q+3]*uu)*vv; }
      else {alb[0]=0.018f;alb[1]=0.045f;alb[2]=0.055f; float fr=powf(1-fmaxf(-dy,0),5); for(int q=0;q<3;q++)alb[q]+=fr*sky[q]*0.35f; }
      float sh=1; float s=6; for(int k=0;k<160;k++){ float yy=y+1+sun[1]*s; if(yy>hmax)break; float gg=bil(H,nj,ni,(z+sun[2]*s)/cell,(x+sun[0]*s)/cell); float d=yy-gg; sh=fminf(sh,0.5f+d/(s*0.02f)); if(sh<=0){sh=0;break;} s+=fmaxf(4,d*0.6f);} if(sh<0)sh=0; if(sh>1)sh=1;
      float l=fmaxf(nx*sun[0]+ny*sun[1]+nz*sun[2],0)*sh; float ao=sea?1:bil(AO,nj,ni,gy,gx); if(ao<0)ao=1; float am=(0.55f+0.45f*ny)*ao;
      float S[3]={3.0f,2.75f,2.4f},K[3]={0.55f,0.72f,1.0f}; float T=expf(-hit/haze); float hz[3]={0.52f,0.62f,0.76f};
      for(int q=0;q<3;q++){ float v2=alb[q]*(l*S[q]+am*K[q])*1.25f; o[q]=v2*T+hz[q]*(1-T);} } });
}
