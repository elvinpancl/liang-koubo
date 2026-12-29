// 输入一张照片或一段真录屏。材质外框固定，画面等比内接，不裁字、不补画。
#include "荧光笔.hpp"
void build(float t){
 using namespace LedgerOffice;
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
 NSString* face=shot[@"surface"];
 V c{},r{},u{};
 if([face isEqual:@"monitor"]){
  Pose shell;shell.origin=V{0,.38f,-2.72f};shell.scale=V{2,2,2};
  place(shell,[&]{monitor(t,0,true);});
  c=V{0,2.576f,.177f};r=V{2.39f,0,0};u=V{0,1.323f,0};
  shade(.084,.003,.203,1.912,1.302,.205,.59);
 }else if([face isEqual:@"phone"]){
  shade(.07,.002,.081,2.43,4.869,.23,.56);
  box(0,.139,0,2.443,.243,4.89,STEEL,.117);
  box(0,.227,0,2.401,.187,4.85,DARK,.093);
  box(0,.315,0,2.302,.039,4.689,GLASS,.018);
  box(0,.34,-2.188,.391,.016,.046,GUN,.008);
  box(-.337,.341,-2.188,.079,.018,.077,PCB,.008);
  for(int j=0;j<2;j++)box(-1.239,.163,-1.124+j*.519,.056,.085,.398,SILVER,.022);
  box(1.231,.149,-.864,.059,.103,.778,STEEL,.024);
  box(0,.338,2.233,.716,.012,.043,SILVER,.006);
  c=V{0,.341f,0};r=V{1.111f,0,0};u=V{0,0,-2.091f};
 }else{
  shade(.05,.002,.076,3.678,5.011,.177,.663);
  box(0,.083,0,3.699,.14,5.049,TAN,.061);
  box(0,.167,0,3.614,.036,4.962,TEAL,.017);
  for(int i=0;i<5;i++)box(.005*i,.191+.012*i,.007*i,3.31,.012,4.72,i%2?IVORY:PAPER);
  box(0,.291,-2.33,1.434,.085,.414,STEEL,.033);
  box(0,.341,-2.51,.915,.081,.345,BRASS,.031);
  box(0,.323,-2.173,1.386,.031,.054,GOLD,.012);
  c=V{0,.255f,.07f};r=V{1.55f,0,0};u=V{0,0,-2.103f};
 }
 surfaceImage(0,c,r,u,true,drawHighlighter);
}
