// 黄铜转轴上的双面桌牌。窄边朝向镜头时收字，过轴后才揭示背面。
void build(float t){
 plane([shot[@"ground"] isEqual:@"dark"]?GROUND2:GROUND);
 float f=cue(0); bool back=f>=.5;
 shade(.092,.002,.126,4.118,1.897,.226,.58);
 box(0,.122,0,4.198,.213,1.93,PCB,.089);
 box(0,.233,0,4.141,.051,1.895,GOLD,.024);
 box(0,.377,0,4.073,.27,1.791,OAK,.087);
 Archive::disc(0,.544,0,.731,.103,BRASS,.69);
 Archive::disc(0,.636,0,.61,.096,TEAL,.476);
 Archive::disc(0,.883,0,.178,.421,GOLD);
 for(float x:{-1.73f,1.73f})for(float z:{-.61f,.61f})Archive::disc(x,.515,z,.066,.028,BRASS);
 Pose card;card.pos=V{0,2.172f,0};card.yaw=180*(f-back);
 place(card,[&]{
  box(0,0,0,4.93,2.259,.322,TEAL,.121);
  for(int side:{-1,1}){
   box(0,0,.146*side,4.802,2.132,.063,GOLD,.029);
   box(0,0,.179*side,4.666,1.988,.051,side==(back?-1:1)?PAPER:PCB,.023);
   for(int d:{-1,1})box(2.181*d,0,.211*side,.024,1.701,.017,BRASS);
  }
  if(f>.396f&&f<.604f)return;
  bool verdict=!shot[@"verdict"]||[shot[@"verdict"] boolValue];
  mark([shot[@"slots"][int(back)] intValue],verdict?.445:0,0,.214,verdict?3.161:4.01,1.051,back?PAPER:INK);
  if(!verdict)return;
  auto bar=[&](float x,float y,float a,float w){
   Pose b;b.pos=V{x,y,.234f};b.roll=a;
   place(b,[&]{box(0,0,0,w,.132,.054,back?MINT:STAMP,.022);});
  };
  if(back){bar(-1.772,-.115,-43,.419);bar(-1.484,.019,53,.746);}
  else for(int i:{-1,1})bar(-1.608,0,45*i,.894);
 });
 Archive::disc(0,3.338,0,.151,.113,BRASS,.095);
}
