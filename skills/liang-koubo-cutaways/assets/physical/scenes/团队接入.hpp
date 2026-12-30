#pragma once
using namespace LedgerOffice;
namespace Rooms {
void central(float t){
    desk(-2.50f,OAK);
    folders();
    printer(t);
    stack(-2.128f,-1.846f,1.157f,1.293f,10,true);
    calculator(2.655f,-1.50f);
    box(-.007f,.369f,-1.863f,2.906f,.023f,1.478f,TEAL,.011f);
    monitor(t,.78f,false,!classic&&t>=3.08f);
    keyboard();
    mouse(1.079f,-1.77f,.381f,IVORY);
}

void coworkers(float t){
    desk(2.5f,IVORY);
    stack(-2.752f,3.055f,.551f,.915f,4,false);
    stack(2.388f,1.57f,.952f,.795f,7,true);
    // 桌面中部的双笔位和一册口袋笔记本。
    box(0,.379f,2.959f,.349f,.043f,1.262f,OAK,.018f);
    for(int side:{-1,1}){
        float x=side*.077f;
        box(x,.43f,2.95f,.062f,.057f,.921f,side>0?TEAL:GUN,.018f);
        box(x,.43f,2.5f,.062f,.057f,.094f,BRASS,.011f);
        box(x,.43f,3.431f,.039f,.035f,.065f,SILVER);
        box(x,.459f,2.739f,.018f,.007f,.265f,GOLD);
    }
    box(-2.771f,.41f,1.792f,.541f,.088f,.815f,TEAL,.023f);
    box(-2.772f,.46f,1.792f,.511f,.023f,.777f,PAPER);
    box(-2.771f,.489f,1.792f,.541f,.042f,.815f,TEAL,.014f);
    box(-2.612f,.512f,1.792f,.033f,.005f,.812f,BRASS);
    box(-2.78f,.513f,1.584f,.218f,.005f,.029f,GOLD);
    mouse(2.756f,3.102f,surface,GUN);
    notebook(-1.33f,t,3.60f,SILVER);
    notebook( 1.33f,t,4.50f,STEEL);
}

// 两张桌子的传递通路在中部真实分叉。光点沿折线流动，依次抵达两端。
void flow(float t){
    for(int r=0;r<2;r++){
        const float k=r?1.f:-1.f;
        const float x[5]={0,0,k*.448f,k*1.33f,k*1.33f};
        const float z[5]={-.941f,-.463f,-.015f,.48f,.963f};
        const float arrival=r?4.50f:3.60f;
        const float progress=clamp1((t-arrival+1.037f)/1.037f);
        for(int i=0;i<4;i++){
            const float dx=x[i+1]-x[i],dz=z[i+1]-z[i];
            if(!r||i>0) {
                line(x[i],z[i],x[i+1],z[i+1],.036f,.109f,.065f,GUN);
                line(x[i],z[i],x[i+1],z[i+1],.079f,.073f,.034f,GOLD);
            }
            const float a=clamp1(progress*4.f-i);
            if(a>.02f && (!r||i>0)) line(x[i],z[i],x[i]+a*dx,z[i]+a*dz,.10f,.044f,.012f,AMBER);
            for(int pulse=0;pulse<3;pulse++){
                float h=(t-arrival+1.037f-.821f*pulse)*4.f/1.037f-i;
                float l=clamp1(h-.44f), b=clamp1(h);
                if(b-l>.006f)line(x[i]+l*dx,z[i]+l*dz,x[i]+b*dx,z[i]+b*dz,.117f,.074f,.022f,LED);
            }
        }
        box(k*1.33f,.155f,.94f,.275f,.256f,.174f,GUN,.038f);
        box(k*1.33f,.258f,.938f,.194f,.067f,.185f,progress>.975f?MINT:BRASS,.018f);
    }
    box(0,.166f,-.94f,.288f,.25f,.156f,TEAL,.036f);
    box(0,.127f,-.856f,.148f,.069f,.019f,t>2.45f?AMBER:GOLD);
    box(0,.066f,-.463f,.183f,.115f,.172f,BRASS,.052f);
}
// 横屏让主机与两台收件电脑左右相对，分叉的金属导轨按原时序依次点亮。
void sideBySide(float t){
 bool cinema=[shot[@"wide"] isEqual:@"16:9"];
 float left=cinema?-3.19f:-2.53f,right=cinema?2.66f:2.24f;
 float k=cinema?1.20f:1.f;
 Pose main;main.pos=V{left,0,0};main.scale=V{k,1,1};
 place(main,[&]{
  Pose table;table.scale.x=.54f;place(table,[&]{desk(0,OAK);});
  Pose screen;screen.pos=V{0,.37f,-.51f};screen.origin=V{0,.38f,-2.72f};
  screen.labels[13]=[shot[@"summarySlot"] intValue];
  screen.scale=V{1.19f,1.23f,1.19f};
  place(screen,[&]{monitor(t,.78f,false,t>=.78f);});
  Pose input;input.pos.z=2.48f;place(input,[&]{keyboard();});
  mouse(1.18f,.70f,surface,IVORY);
  // 随手核票用的回单与笔，放在键盘外侧，不挡结果。
  stack(-1.365f,.30f,.46f,.76f,5,false);
  box(-1.376,.387,1.074,.489,.048,.491,TEAL,.016);
  box(-1.376,.418,1.074,.444,.02,.443,IVORY);
  for(int j=0;j<2;j++){
   float x=1.321f+j*.16f;
   box(x,.397,-.52,.065,.064,.814,j?PCB:TEAL,.019);
   box(x,.397,-.154,.066,.066,.058,BRASS,.01);
  }
 });
 Pose pair;pair.pos=V{right,0,0};pair.scale=V{k,1,1};
 place(pair,[&]{
  Pose table;table.scale.x=.77f;place(table,[&]{desk(0,IVORY);});
  Pose pad;pad.pos.z=-2.91f;
  place(pad,[&]{
   notebook(-1.117f,t,3.60f,SILVER);notebook(1.117f,t,4.50f,STEEL);
  });
  for(int i:{-1,1}){
   box(i*1.117,.379,1.21,1.112,.054,.195,PCB,.015);
   box(i*1.117,.41,1.21,1.019,.021,.128,t>=(i<0?3.6f:4.5f)?MINT:BRASS,.01);
  }
 });
 float start=left+1.71f*k,split=right-2.454f*k-.36f;
 for(int side:{-1,1}){
  float stop=right+side*1.117f*k;
  float phase=clamp1((t-(side<0?3.60f:4.50f)+1.04f)/1.04f);
  V route[]={{start,0,.05f},{split,0,.05f},{split,0,1.918f},{stop,0,1.918f},{stop,0,1.56f}};
  for(int i=0;i<4;i++){
   V a=route[i],b=route[i+1];
   float u=clamp1(phase*4-i);
   if(side<0||i==3||i==2){
    line(a.x,a.z,b.x,b.z,.102,.13,.153,PCB);
    line(a.x,a.z,b.x,b.z,.188,.092,.035,BRASS);
   }
   if(u>.001f && (side<0||i>=2)){
    V c=a+(b-a)*u;
    line(a.x,a.z,c.x,c.z,.216,.058,.026,MINT);
    if(u<1)Archive::disc(c.x,.254f,c.z,.114,.061,LED);
   }
  }
  box(stop,.167,1.564,.285,.31,.302,TEAL,.04);
  box(stop,.342,1.564,.186,.049,.185,phase==1?MINT:BRASS,.018);
 }
}
}
void build(float t){
    plane(GROUND2);
    if(shot[@"wide"]){Rooms::sideBySide(t);return;}
    Rooms::central(t);
    Rooms::coworkers(t);
    Rooms::flow(t);
    if(!classic)return;
    if(t<1.45f)camera(V{0,1,.05f},-19+5*t,38+3*t,20,10.0f-.43f*t,t);
    else if(t<3.08f)camera(V{-1.33f,1.04f,2.53f},14-7*(t-1.45f),23-3*t,9,3.24f-.38f*(t-1.45f),t);
    else camera(V{0,.72f,0},-3+(t-3.f)*3.9f,48-4*(t-3.f),22,7.93f+.12f*(t-3.f),t);
}
