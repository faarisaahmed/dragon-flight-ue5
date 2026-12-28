/* Position-based dynamics for nets, cloth, rope and hides (small steps, Gauss-Seidel). Built and called by sim.py.  clang -O3 -shared */
#include <math.h>
#include <stdlib.h>
#include <string.h>
typedef double D;
static inline D len(const D*a){return sqrt(a[0]*a[0]+a[1]*a[1]+a[2]*a[2]);}

static D gh(int gx,int gy,D x0,D y0,D h,const float*H,D x,D y){
  D u=(x-x0)/h,v=(y-y0)/h; if(u<0)u=0; if(v<0)v=0; if(u>gx-1.001)u=gx-1.001; if(v>gy-1.001)v=gy-1.001;
  int i=(int)u,j=(int)v; u-=i; v-=j; const float*q=H+i*gy+j;
  return (q[0]*(1-u)+q[gy]*u)*(1-v)+(q[1]*(1-u)+q[gy+1]*u)*v;
}
/* cons: pairs, rest, compliance a (0 stiff), uni: 1 pulls only
   caps: ax ay az bx by bz r mu ; boxes: cx cy cz yaw hx hy hz mu
   H: height field (gx,gy,x0,y0,h) with friction muG; thick: self distance; wind: constant force per node plus gust */
void pbd(int n,D*x,D*v,const D*w,int m,const int*c,const D*rest,const D*al,const unsigned char*uni,
  int ncap,const D*cap,int nbox,const D*box,int gx,int gy,D x0,D y0,D h,const float*H,D muG,D pad,
  D thick,int steps,int sub,D dt,D damp,D grav,const D*force,int seed){
  D*p=malloc(sizeof(D)*3*n); int*ord=malloc(sizeof(int)*m);
  for(int i=0;i<m;i++)ord[i]=i; srand(seed);
  for(int i=m-1;i>0;i--){int j=rand()%(i+1),t=ord[i];ord[i]=ord[j];ord[j]=t;}
  D hs=dt/sub; int hn=1; while(hn<n*2)hn<<=1; int*head=malloc(sizeof(int)*hn),*next=malloc(sizeof(int)*n);
  int mp=n*14; int*pr=thick>0?malloc(sizeof(int)*2*mp):0; 
  D cell=thick*1.6; int np=0;
  D kd=exp(-damp*hs);
  for(int s=0;s<steps;s++){
    if(thick>0){
      memset(head,-1,sizeof(int)*hn); np=0;
      for(int i=0;i<n;i++){ long a=(long)floor(x[3*i]/cell),b=(long)floor(x[3*i+1]/cell),e=(long)floor(x[3*i+2]/cell);
        for(long q=-1;q<=1;q++)for(long r=-1;r<=1;r++)for(long t=-1;t<=1;t++){
          unsigned k=((a+q)*73856093u)^((b+r)*19349663u)^((e+t)*83492791u); k&=hn-1;
          for(int j=head[k];j>=0;j=next[j]){ D d0=x[3*i]-x[3*j],d1=x[3*i+1]-x[3*j+1],d2=x[3*i+2]-x[3*j+2];
            if(d0*d0+d1*d1+d2*d2<cell*cell && np<mp){ int dup=0; for(int z=np-1;z>=0&&pr[2*z]==i;z--)if(pr[2*z+1]==j){dup=1;break;} if(!dup){pr[2*np]=i;pr[2*np+1]=j;np++;} } } }
        unsigned k=(a*73856093u)^(b*19349663u)^(e*83492791u); k&=hn-1; next[i]=head[k]; head[k]=i; }
    }
    for(int u=0;u<sub;u++){
      for(int i=0;i<n;i++){ D*q=x+3*i; memcpy(p+3*i,q,24); if(w[i]<=0)continue;
        v[3*i]+=hs*force[3*i]; v[3*i+1]+=hs*force[3*i+1]; v[3*i+2]+=hs*(force[3*i+2]-grav);
        for(int k=0;k<3;k++){v[3*i+k]*=kd; q[k]+=hs*v[3*i+k];} }
      int fw=u&1;
      for(int z=0;z<m;z++){ int e=ord[fw?z:m-1-z]; int a=c[2*e],b=c[2*e+1]; D W=w[a]+w[b]; if(W<=0)continue;
        D d[3]={x[3*a]-x[3*b],x[3*a+1]-x[3*b+1],x[3*a+2]-x[3*b+2]}; D l=len(d); if(l<1e-9)continue; D C=l-rest[e]; if(uni[e]&&C<0)continue;
        D g=C/(W+al[e]/(hs*hs))/l; for(int k=0;k<3;k++){x[3*a+k]-=w[a]*g*d[k]; x[3*b+k]+=w[b]*g*d[k];} }
      if(thick>0) for(int z=0;z<np;z++){ int a=pr[2*z],b=pr[2*z+1]; D W=w[a]+w[b]; if(W<=0)continue;
        D d[3]={x[3*a]-x[3*b],x[3*a+1]-x[3*b+1],x[3*a+2]-x[3*b+2]}; D l=len(d); if(l>=thick||l<1e-9)continue;
        D g=(thick-l)/W/l*.6; for(int k=0;k<3;k++){x[3*a+k]+=w[a]*g*d[k]; x[3*b+k]-=w[b]*g*d[k];}
        /* friction between touching strands */
        D r[3]; for(int k=0;k<3;k++) r[k]=(x[3*a+k]-p[3*a+k])-(x[3*b+k]-p[3*b+k]);
        D rn=(r[0]*d[0]+r[1]*d[1]+r[2]*d[2])/(l*l); for(int k=0;k<3;k++){ D t=(r[k]-rn*d[k])*.35/W; x[3*a+k]-=w[a]*t; x[3*b+k]+=w[b]*t; } }
      for(int i=0;i<n;i++){ if(w[i]<=0)continue; D*q=x+3*i,*o=p+3*i;
        for(int k=0;k<ncap;k++){ const D*Q=cap+8*k; D ab[3]={Q[3]-Q[0],Q[4]-Q[1],Q[5]-Q[2]},ap[3]={q[0]-Q[0],q[1]-Q[1],q[2]-Q[2]};
          D L2=ab[0]*ab[0]+ab[1]*ab[1]+ab[2]*ab[2]+1e-12; D t=(ab[0]*ap[0]+ab[1]*ap[1]+ab[2]*ap[2])/L2; t=t<0?0:t>1?1:t;
          D d[3]={ap[0]-t*ab[0],ap[1]-t*ab[1],ap[2]-t*ab[2]}; D l=len(d),R=Q[6]+pad; if(l>=R||l<1e-9)continue;
          D dep=R-l; for(int z=0;z<3;z++)q[z]+=d[z]/l*dep;
          D r[3]={q[0]-o[0],q[1]-o[1],q[2]-o[2]}; D rn=(r[0]*d[0]+r[1]*d[1]+r[2]*d[2])/(l*l); D tn[3]; for(int z=0;z<3;z++)tn[z]=r[z]-rn*d[z];
          D tl=len(tn),f=Q[7]*dep; if(tl>1e-12){ D s2=tl<=f*1.3?1:f/tl; for(int z=0;z<3;z++)q[z]-=tn[z]*s2; } }
        for(int k=0;k<nbox;k++){ const D*B=box+8*k; D cs=cos(B[3]),sn=sin(B[3]),dx=q[0]-B[0],dy=q[1]-B[1]; D l[3]={cs*dx+sn*dy,-sn*dx+cs*dy,q[2]-B[2]};
          D e[3]={B[4]+pad-fabs(l[0]),B[5]+pad-fabs(l[1]),B[6]+pad-fabs(l[2])}; if(e[0]<=0||e[1]<=0||e[2]<=0)continue;
          int a=e[0]<e[1]?(e[0]<e[2]?0:2):(e[1]<e[2]?1:2); D dep=e[a]; l[a]+=l[a]>0?dep:-dep;
          D ox=o[0]-B[0],oy=o[1]-B[1]; D lo[3]={cs*ox+sn*oy,-sn*ox+cs*oy,o[2]-B[2]}; D tl=0; for(int z=0;z<3;z++)if(z!=a)tl+=(l[z]-lo[z])*(l[z]-lo[z]); tl=sqrt(tl);
          D f=B[7]*dep; if(tl>1e-12){D s2=tl<=f*1.3?1:f/tl; for(int z=0;z<3;z++)if(z!=a)l[z]-=(l[z]-lo[z])*s2;}
          q[0]=B[0]+cs*l[0]-sn*l[1]; q[1]=B[1]+sn*l[0]+cs*l[1]; q[2]=B[2]+l[2]; }
        if(gx>0){ D g=gh(gx,gy,x0,y0,h,H,q[0],q[1])+pad; if(q[2]<g){ D dep=g-q[2]; q[2]=g; D tx=q[0]-o[0],ty=q[1]-o[1],tl=sqrt(tx*tx+ty*ty),f=muG*dep; if(tl>1e-12){D s2=tl<=f*1.3?1:f/tl; q[0]-=tx*s2;q[1]-=ty*s2;} } }
      }
      for(int i=0;i<n;i++) for(int k=0;k<3;k++){ D q=(x[3*i+k]-p[3*i+k])/hs; if(q>8)q=8; if(q<-8)q=-8; v[3*i+k]=q; }
    }
  }
  free(p);free(ord);free(head);free(next);if(pr)free(pr);
}
