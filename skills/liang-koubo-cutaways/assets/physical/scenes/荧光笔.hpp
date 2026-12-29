// 对齐等比内接后的原图。笔尖贴着字下留白，笔画随纸张或屏幕一起运动。
void drawHighlighter(V center,V right,V up){
 NSDictionary* pen=shot[@"highlight"];
 if(!pen)return;
 NSDictionary* line=shot[@"media"][0][@"read"][[pen[@"line"] intValue]];
 if(tick<[line[@"in"] intValue]||tick>=[line[@"out"] intValue])return;
 NSArray* b=line[@"box"];
 float x=[b[0] floatValue],y=[b[1] floatValue],w=[b[2] floatValue],h=[b[3] floatValue];
 float t=phase([pen[@"cue"] intValue]),f=smooth(.19f,.79f,t);
 float len=2*w*simd_length(right),ink=2*h*simd_length(up)*.25f;
 Pose page;page.pos=center+right*(2*x-1)+up*(1-2*y-2.54f*h);
 if(up.y>0)page.pitch=90;
 place(page,[&]{
  box(len*f/2,.003,0,len*f,.004,ink,AMBER);
  box(len*f/2,.006,ink*.43,len*f,.003,.14*ink,TOPAZ);
  if(t<=0||t>=1)return;
  float off=1-smooth(0,.19,t)+smooth(.79,1,t);
  Pose nib;nib.pos=V{len*f+off*6,.012f+.44f*off,off*.27f};
  if(!page.pitch)shade(nib.pos.x+.21,.009,.16,.59,.32,.149,.47*(1-off));
  nib.pitch=51-off*17;nib.yaw=45+6*f;nib.scale=V{1,1,1}*std::clamp(ink*9,.71f,1.28f);
  place(nib,[&]{
   box(0,.059,0,.118,.112,.052,TOPAZ,.012);
   Archive::disc(0,.18,0,.085,.16,DARK,.132);
   box(0,.32,0,.321,.158,.267,GUN,.056);
   box(0,1.138,0,.354,1.55,.286,AMBER,.082);
   box(0,1.927,0,.364,.356,.299,PCB,.068);
   box(0,1.744,0,.363,.043,.291,GOLD,.019);
   box(.187,1.665,0,.045,.659,.106,TEAL,.022);
   for(int i=0;i<4;i++)box(0,.46+.063*i,0,.362,.025,.29,TOPAZ,.01);
  });
 });
}
