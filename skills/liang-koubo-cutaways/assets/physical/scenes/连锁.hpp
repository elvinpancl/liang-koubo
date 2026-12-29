// 从最前面的活动牌反推接触角。前牌右上角贴住后牌左侧，未轮到的牌保持直立。
void build(float t){
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
 NSArray* labels=shot[@"slots"];
 int n=(int)labels.count,stop=[shot[@"stop"] intValue];
 constexpr float gap=2.30f,h=2.94f,w=.43f;
 float span=(n-1)*gap+h+w+.39f,x0=-span/2+w+.2f;
 float q=phase(0); q=stop*(.28f*q+.72f*smooth(0,1,q));
 int lead=std::min(stop-1,int(q));
 float touch=asinf((gap-w)/h),angle=(q-lead)*(lead==n-1?float(M_PI_2):touch);
 shade(.105,.002,.16,span,2.137,.278,.59);
 box(0,.174,0,span+.074,.314,2.276,PCB,.089);
 box(0,.332,0,span+.022,.05,2.22,GOLD,.018);
 box(0,.687,0,span,.678,2.16,OAK,.086);
 box(0,1.026,0,span-.21,.077,1.784,GUN,.032);
 for(int i=n-1;i>=0;i--){
  float x=x0+i*gap,c=(i-(n-1)*.5f)*gap;
  if(i<lead)angle+=asinf((gap*cosf(angle)-w)/h);
  float a=i>lead?0:angle;
  shade(x+.5*h*sinf(a),1.068,0,w+h*sinf(a),1.267,.168,.54);
  Pose tile;tile.pos=V{x,1.069f,0};tile.roll=-a*180/M_PI;
  place(tile,[&]{
   int body=i==n-1?STAMP:i%2?TAN:TEAL;
   box(-w/2,h/2,0,w,h,1.287,body,.069);
   for(float y:{.28f,h-.28f})box(-w/2,y,0,w+.008,.062,1.291,GOLD,.017);
   box(-w/2,h*.68,.649,.121,.723,.038,IVORY,.018);
   box(-w/2,h*.156,.652,.109,.111,.043,a>.01?MINT:GOLD,.021);
   for(int j:{-1,1})box(-w-.003,h/2,.473*j,.018,2.198,.033,BRASS);
  });
  box(c,.648,1.112,2.261,.783,.098,BRASS,.044);
  box(c,.648,1.17,2.19,.695,.046,PCB,.022);
  mark([labels[i] intValue],c,.652,1.205,2.098,.546,PAPER);
 }
}
