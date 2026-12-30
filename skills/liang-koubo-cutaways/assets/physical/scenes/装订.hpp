#pragma once
void build(float t) {
 plane(GROUND);
 using namespace Archive;
 bool wide=shot[@"wide"]!=nil;
 float span=wide?([shot[@"wide"] isEqual:@"16:9"]?1.27f:1.05f):1;
 auto book=[&](auto draw){
  if(!wide){draw();return;}
  Pose p;p.scale.x=span;place(p,draw);
 };
 const float h=.971f;
 float add2=smooth(2.31,3.00,t),add3=smooth(4.92,5.54,t);
 float f2=smooth(2.47,3.05,t),f3=smooth(5.02,5.60,t);
 float raise=(add2+add3)*(h+.06f);
 float top=h+raise+.045f;
 float close=smooth(7.15,8.20,t);
 float overhead=smooth(1.92,2.45,t)-smooth(4.59,5.29,t);
 float av=blend(-14,8,smooth(0,4.15,t))-18*smooth(5.18,6.99,t)+22*close;
 float el=blend(53,37,smooth(0,2.32,t))+32*overhead-20*close;
 float width=6.96f+1.20f*smooth(0,2.36,t)-1.20f*overhead-.50f*close;
 if(classic)camera(V{0,top-.21f-1.23f*close,0},av,el,14.5,width,t);
 book([&]{
 shade(.19,.003,.19,5.55,3.83,.64,.41);
 shade(.39,.003,.29,5.50,3.73,1.25,.14);
 folio(0,0,.022,0,h);
 if(t>2.47)folio(1,8*(1-f2),h+.072+.65f*(1-f2),0,h);
 if(t>5.02)folio(2,-8*(1-f3),2*h+.138+.65f*(1-f3),0,h);
 });
 float a=smooth(-.49,.37,t),b=smooth(.36,1.49,t);
 float center=smooth(2.16,2.73,t);
 float slack=sin(M_PI*sat((t-2.31f)/.74f))*.96f+sin(M_PI*sat((t-4.92f)/.68f))*.86f;
 float y=top+slack;
 // 合盖遮到印章前必读。盖子经过时保留同样的油墨，让它自然被盖住。
 int stampLabel=close<.85f?29:(close<1.f?24:-1);
 // 加长的两张票在摆正前也要分开，不能让两个上角叠住。
 float gap=classic?0:.095f*(1-center), tilt=(classic?1.f:.76f)*(1-center);
 float spread=.97f*(span-1);
 ticket(-1.208-gap-1.63*(1-a)-spread,y+.039+2*(1-a),-.05-.86*(1-a),-6*tilt,0,t,stampLabel);
 ticket(1.20+gap+4.66*(1-b)+spread,y+.039+1.24*(1-b),.10*(1-center),8*tilt,1,t);
 if(t>4.93f && t<6.85f){
  float g=8.46f*(1-smooth(4.93,5.87,t))+8.74f*smooth(6.06,6.82,t);
  seal(1.51+spread,y+.065,.61,g);
 }
 if(close>.01f){
  book([&]{
  float g=(1-close)*7.85f;
  shade(0,top+.09,0,5.46,3.60,.25,.6f*close);
  box(0,top+.182+g,0,5.66,.163,3.96,DARK,.048);
  box(0,top+.30+g,0,5.68,.13,3.96,TEAL,.046);
  for(int i:{-1,1})box(i*2.61,top+.104+g,1.92,.256,.44,.148,GOLD,.036);
  if(classic){
   box(0,top+.37+g,0,3.10,.023,1.15,BRASS,.01);
   box(0,top+.39+g,0,2.98,.033,1.02,IVORY,.013);
   mark(3,0,top+.411+g,0,2.25,.54,TEAL,true);
  }else{
   // 浅角度看不到封面字。只留装订扣，名称读正面的书脊。
   for(int i:{-1,1}){
    box(i*2.607f,top+.371+g,1.669,.273,.025,.52,BRASS,.013);
    disc(i*2.607f,top+.396+g,1.527,.072,.031,GOLD);
   }
  }
  });
 }
}
