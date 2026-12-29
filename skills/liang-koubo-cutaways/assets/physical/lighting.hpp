#pragma once
// Metal 不可用时的离屏材质。位置以桌面单位计算，灯光、木纹和反射不跟着屏幕移动。
namespace Light {
inline V rgb(unsigned c){return V{float(c>>16&255),float(c>>8&255),float(c&255)}/255.f;}
static unsigned swatch[]={0x151c20,0x37444d,0x718088,0xc7c8c5,0xe8b65d,0x9b692c,0x163236,0x112229,0xf4f3f0,0xfff9e1,0xffcf70,0x78ddfc,0x424642,0xd7ae7c,0xe8e2d3,0x135454,0xf9f6ec,0xdc5938,0x43e7b9,0,0,0x122d2c,0xb73722,0xe1a04e,0x569888,0xbd7349,0x9d9f98};
static V paint[sizeof(swatch)/sizeof(*swatch)];
static V key=simd_normalize(V{-.56f,.81f,.42f}),fill=simd_normalize(V{.63f,.4f,-.56f});
inline void prepare(){for(unsigned i=0;i<sizeof(swatch)/sizeof(*swatch);i++)paint[i]=rgb(swatch[i]);}
inline float shine(float x,float w){return expf(-x*x/w);}
inline float noise(int x,int y){
 float a=x*.1031f, b=y*.1031f;
 a-=floorf(a);b-=floorf(b);
 float d=a*(b+33.33f)+b*(a+33.33f)+a*(a+33.33f);
 float f=((a+d)+(b+d))*(a+d);
 return f-floorf(f)-.5f;
}
inline V ground(int m,float x,float y){
 x-=.5f;y-=.5f;
 float v=.95f*x*x+1.4f*y*y;
 if(m==GROUND){
   V a=rgb(0xe3d4bc), b=rgb(0xfaf4e9);
   return a+(b-a)*(.68f-.33f*x-.40f*y)-V{.088f,.103f,.119f}*v+
      (.031f*cosf(4*(x+y))-.052f*v-.028f*smooth(-.04f,.28f,x-1.2f*y));
 }
 V a=rgb(0x4e6262),b=rgb(0x273534);
 return a+(b-a)*smooth(0,.94f,y+.5f+.12f*x)+V{.16f,.105f,.05f}*
    expf(-6.f*((x+.47f)*(x+.47f)+(y+.2f)*(y+.2f)))-v*.15f;
}
inline V surface(int m,V p,V n,V eye,float grain){
 V base=paint[m];
 if(m==LED||m==AMBER||m==ICE||m==MINT)return base+grain*.015f;
 n=simd_normalize(n);
 V view=simd_normalize(eye-p);
 float d=simd_dot(n,view), ndv=sat(d), fr=(1-ndv)*(1-ndv);
 fr*=fr;
 V r=n*(2.f*d)-view;
 float pr=sat(simd_dot(n,key)),se=sat(simd_dot(n,fill));
 float stripe=shine(r.x+.56f-.057f*p.x,.031f)*smooth(-.45f,.75f,r.y);
 if(m==GLASS)return base*(.58f+.5f*ndv)+V{.035f,.06f,.073f}*(.5f+.5f*cosf(2.2f*p.x+3*p.y))+.05f*stripe+.085f*fr+grain*.015f;
 float stripe2=shine(r.x-.72f+.04f*p.z,.014f)*smooth(-.45f,.7f,r.y);
 float top=sat(simd_dot(r,key)), t2=top*top, t4=t2*t2, t8=t4*t4;
 top*=t8*t8*t4*t2;
 V c;
 if(m>=GUN&&m<=BRASS){
   float a=simd_dot(r,V{.36f,.94f,-.07f});
   float soft=shine(a-.85f,.045f)+.45f*shine(a-.22f,.007f);
   c=base*(.59f+.17f*pr+.21f*n.y+.38f*soft+.47f*stripe+.44f*stripe2+.12f*cosf(p.x*2.8f+p.z));
   c+=V{1,.95f,.84f}*(.23f*top+.45f*fr+.33f*stripe+.28f*stripe2+.19f*shine(a-.48f,.006f));
   c+=.015f*sinf(650.f*p.y+19.f*p.x);
 }else{
   c=base*(V{.53f,.54f,.56f}+V{.45f,.43f,.39f}*pr+V{.14f,.16f,.18f}*se+.086f*n.y);
   c+=.035f*top+.095f*fr+.035f*(stripe+stripe2);
   if(m==OAK){
     float t=122*p.z+1.34f*sinf(3.1f*p.x+4*p.z)+1.25f*sinf(.9f*p.x+11*p.z);
     c*=.985f+.017f*sinf(t)+.011f*sinf(1.8f*t)+.012f*cosf(p.z*20);
   }else if(m==TEAL)c+=.022f*sinf(.9f*p.x+p.z)*pr;
 }
 return c+grain*.015f;
}
}
