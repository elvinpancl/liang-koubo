#pragma once
// 单据与分类夹。动画时钟按 60 帧的原人声切点计时。
namespace Archive {
void disc(float x,float y,float z,float r,float h,int m,float topRadius=-1) {
 float r2=topRadius<0?r:topRadius;
 for(int i=0;i<64;i++){
  auto v=[&](int j){float a=j*M_PI/32.;return V{cosf(a),0,sinf(a)};};
  V l=v(i),q=v(i+1),c={x,y-h/2,z},p={x,y+h/2,z};
  V e=l,f=q;e.y=f.y=(r-r2)/h;e=simd_normalize(e);f=simd_normalize(f);
  quad(verts,vertex(c+l*r,e,0,0,m),vertex(c+q*r,f,0,0,m),vertex(p+l*r2,e,0,0,m),vertex(p+q*r2,f,0,0,m));
  V up={0,1,0};
  quad(verts,vertex(p,up,0,0,m),vertex(p+q*r2,up,0,0,m),vertex(p+l*r2,up,0,0,m),vertex(p+l*r2,up,0,0,m));
 }
}
void folio(int i,float x,float y,float z,float h){
 const int cover[]={TEAL,TAN,TEAL};int m=cover[i];
 float w=5.64f,d=3.95f;
 shade(x+.06,y+.005,z+.075,w-.04,d-.045,.22,.64);
 shade(x+.09,y+.005,z+.08,w-.09,d-.04,.47,.26);
 box(x,y+.055,z,w,.10,d,m,.044);
 box(x,y+h*.5f,z+.01,w-.15,h-.17,d-.16,IVORY,.04);
 for(int k=0;k<19;k++){
  float py=y+.128f+(h-.25f)*k/18;
  box(x,py,z,w-.147f+.006f*(k%3),.008,d-.145f-.01f*(k%4),k%4==0?THIN:PAPER);
 }
 box(x,y+h-.056,z,w,.112,d,m,.05);
 box(x,y+h*.5f,z+d/2-.084,w,h,.184,m,.068);
 float fy=y+h*.5f,fz=z+d/2+.008;
 for(int side:{-1,1}){
  for(float dx:{2.42f,2.50f})box(x+dx*side,fy,fz,.026,h-.116,.012,BRASS,.005);
  box(x+side*2.70,fy,fz,.058,h-.12,.024,m,.01);
  for(int j=-12;j<=12;j++)for(int r:{-1,1})box(x+j*.18,fy+r*(h*.5f-.071f),fz,.10,.009,.008,i==1?BRASS:GLAZE);
  box(x+2.65*side,y+h+.008,z-1.83,.32,.028,.26,BRASS,.01);
 }
 box(x,fy,fz+.019,3.49,h-.18,.072,BRASS,.034);
 box(x,fy,fz+.056,3.40,h-.21,.026,GOLD,.011);
 box(x,fy,fz+.073,3.05,h-.30,.014,PAPER,.006);
 mark(i,x,fy,fz+.086,classic?1.97:2.74,classic?.392f:.608f,INK);
 for(int side:{-1,1}){
  box(x+side*1.61,fy,fz+.08,.068,.067,.022,BRASS,.01);
  box(x+side*1.61,fy,fz+.094,.047,.012,.005,DARK);
 }
 mark(7+i,x-2.09,fy,fz+.012,classic?.346:.58,classic?.235:.47,PAPER);
 box(x+2.09,fy+.04,fz,.293,.21,.055,BRASS,.021);
 box(x+2.09,fy+.035,fz+.034,.23,.155,.039,DARK,.017);
}
void ticket(float x,float y,float z,float a,int which,float t,int stampLabel=29){
 turn(a,x,z);
 // 纸面从中心量起，票名上下各留半字，计入纸叠错位和分隔线的半宽。
 constexpr float half=1.71f,title=1.04f,letter=.568f,rule=.43f;
 static_assert(half-.027f-title>=letter && title-rule-.007f>=letter);
 float w=2.19f,d=classic?2.92f:2*half;
 shade(x+.035,y-.028,z+.06,w-.016,d-.07,.23,.61);
 for(int i=0;i<4;i++)box(x+.008*i,y-.020f+.005*i,z+.009*i,w,.009,d,i==3?PAPER:IVORY,.003);
 auto rect=[&](float u,float v,float width,float depth,int mat){
  box(x+u,y+.003f,z+v,width,.005,depth,mat);
 };
 if(classic)for(int i=0;i<9;i++)rect(-.92+i*.23,-1.335,.11,.018,CORAL);
 mark(4,x,y+.012,z-(classic?1.024:title),classic?.68:1.18,classic?.294:letter,STAMP,true);
 rect(0,classic?-.777:-rule,1.9,.014,CORAL);
 float focus=smooth(2.98f+which*.29f,3.47f+which*.29f,t);
 const double number=classic?-.45:-.04;
 if(focus>0)rect(-.895+.895*focus,number,1.79*focus,classic?.444:.55,TOPAZ);
 mark(classic?5:22,x,y+.017f,z+number,classic?1.60:1.84,classic?.292:.525,INK,true);
 const bool paid=!which&&!classic;
 const int rows=classic?5:(paid?3:4);
 const double grid=classic?-.12:.285;
 for(int i=0;i<=rows;i++)rect(0,grid+.181*i,1.91,.008,TAN);
 for(float dx:{-.95f,-.45f,.265f,.95f})rect(dx,classic?.333:grid+.0905*rows,.008,classic?.91:.181*rows,TAN);
 for(int i=0;i<rows-1;i++){
  float line=(classic?-.026:grid+.094)+.182*i;
  rect(-.70,line,.303,.023,THIN);
  rect(-.15,line,.40+.074*(i%3),.022,THIN);
  rect(.63,line,.26+.08*(i%2),.023,GUN);
 }
 if(!paid)for(int i=0;i<34;i++)rect(-.935+.024*i,classic?1.09:1.31,(i%3==0)?.017:.008,.305-(i%3)*.02,GUN);
 if(paid){
  // 原票整行留给报销章。票号相同，右票仍空着，等复核章落下。
  turn(a-2,x,z);
  float center=z+1.225f;
  for(int k=0;k<2;k++)for(int r:{-1,1}){
   box(x,y+.018+k*.005,center+r*(.354-.032*k),1.91-.064*k,.005,.015,STAMP);
   box(x+r*(.947-.032*k),y+.018+k*.005,center,.015,.005,.72-.064*k,STAMP);
  }
  mark(stampLabel,x,y+.033,center,1.73,.558,STAMP,true);
 }else if(!which){
  turn(a-6,x,z);
  for(int k=0;k<2;k++)for(int r:{-1,1}){
   box(x+.402,y+.018+k*.005,z+.95+r*(.197-.025*k),1.08-.05*k,.005,.014,STAMP);
   box(x+.402+r*(.54-.025*k),y+.018+k*.005,z+.95,.014,.006,.405-.05*k,STAMP);
  }
  mark(29,x+.402,y+.033,z+.95,.84,.234,STAMP,true);
 }
 if(which && t>5.85f){
  float xx=x+.28f,zz=z+.66f;
  turn(a-10,x,z);
  for(int r:{-1,1}){
   box(xx,y+.022,zz+.309f*r,1.30,.02,.039,STAMP);
   box(xx+.637f*r,y+.022,zz,.039,.02,.637,STAMP);
  }
  mark(6,xx,y+.039,zz,1.04,classic?.452:.491,STAMP,true);
 }
 turn(0);
}
void seal(float x,float y,float z,float gap) {
 turn(-10,x,z);
 shade(x+.12*gap,y+.011,z+.16*gap,1.33,.674,.18+gap*.25,.46f/(1+gap*gap));
 y+=gap;
 box(x,y+.064,z,1.40,.098,.776,STAMP,.038);
 box(x,y+.147,z,1.46,.11,.813,GUN,.028);
 box(x,y+.268,z,1.51,.206,.84,TAN,.043);
 box(x,y+.379,z,1.36,.04,.723,BRASS,.017);
 mark(6,x,y+.264,z+.43,.37,.146,PAPER);
 disc(x,y+.42,z,.28,.08,GOLD,.262);
 disc(x,y+.59,z,.229,.286,TEAL,.148);
 disc(x,y+.817,z,.15,.176,TEAL,.229);
 disc(x,y+.926,z,.226,.046,BRASS,.25);
 disc(x,y+1.047,z,.25,.20,TEAL,.327);
 disc(x,y+1.205,z,.327,.12,TEAL,.261);
 disc(x,y+1.290,z,.261,.05,TEAL,.15);
 turn(0);
}
}
// 尺寸均按桌面模型比例。朝 +Z 的屏幕和朝 +Y 的票面使用独立墨层。
namespace LedgerOffice {
constexpr float surface = .356f;
inline float clamp1(float x) {return x<0.f?0.f:(x>1.f?1.f:x);}
inline float ease(float x) {x=clamp1(x);return x*x*(3.f-2.f*x);}
inline float hi(float a,float b){return a>b?a:b;}
inline float lo(float a,float b){return a<b?a:b;}

void desk(float z,int finish){
    shade(.085f,.003f,z+.13f,6.38f,3.20f,.41f,.57f);
    shade(0,.004f,z,6.20f,3.00f,.14f,.81f);
    box(0,.094f,z,6.13f,.154f,2.955f,GUN,.063f);
    box(0,.169f,z,6.29f,.055f,3.075f,BRASS,.022f);
    box(0,.262f,z,6.36f,.188f,3.12f,finish,.071f);
    box(0,.217f,z+1.559f,6.065f,.009f,.006f,BRASS);
}

// 票据：左上表名、右上联次、细线表格、金额栏及经办章。
void slip(float x,float y,float z,float w,float d,bool stamp){
    box(x,y-.005f,z,w,.010f,d,PAPER);
    auto ink=[&](float u,float v,float a,float b,int m){
        box(x+u*w,y+.002f,z+v*d,a*w,.003f,b*d,m);
    };
    mark(14,x-.14f*w,y+.0045f,z-.36f*d,.45f*w,.10f*d,GUN,true);
    for(int i=0;i<5;i++) ink(.16f+.055f*i,-.36f,.032f,.024f,BRASS);
    ink(0,-.239f,.86f,.012f,TEAL);
    for(int i=0;i<5;i++) ink(0,.135f*i-.143f,.86f,.004f,STEEL);
    for(float u : {-.428f,-.112f,.126f,.428f}) ink(u,.127f,.005f,.54f,STEEL);
    for(int i=0;i<3;i++){
        float v=-.08f+.135f*i;
        ink(-.27f,v,.198f,.018f,GUN);
        ink(.007f,v,.115f,.018f,STEEL);
        ink(.289f,v,.166f-.032f*i,.018f,GUN);
    }
    if(stamp){
        for(int i=0;i<20;i++){
            float a=.314159265f*i, b=a+.314159265f;
            float h=x+.258f*w,k=z+.273f*d,r=.091f*w;
            line(h+r*std::cos(a),k+r*std::sin(a),h+r*std::cos(b),k+r*std::sin(b),y+.005f,.012f*w,.004f,CORAL);
        }
        ink(.26f,.266f,.115f,.013f,CORAL);
        ink(.26f,.292f,.085f,.013f,CORAL);
    }
}

void stack(float x,float z,float w,float d,int n,bool stamped){
    shade(x+.028f,surface+.002f,z+.039f,w+.014f,d+.025f,.07f,.56f);
    for(int i=0;i<n;i++){
        float dx=.012f*((3*i+2)%7-3),dz=.012f*((5*i+4)%7-3);
        box(x+dx,surface+.012f+i*.024f,z+dz,w,.024f,d,(i%3==0)?IVORY:PAPER);
        if(i%4==1)box(x+dx,surface+.021f+i*.024f,z+dz,w+.008f,.005f,d+.008f,STEEL);
        if(i==2||i==5)box(x+w*.43f,surface+.022f+i*.024f,z+(i==2?-.15f:.09f),w*.23f,.01f,.13f,i==2?TEAL:CORAL);
    }
    slip(x,surface+n*.024f+.011f,z,w,d,stamped);
}

void folders(){
    const int cols[5]={GUN,TEAL,IVORY,CORAL,TEAL};
    float x=-2.18f, z=-3.31f;
    shade(x+.08f,surface+.004f,z+.065f,1.58f,1.06f,.13f,.71f);
    box(x,surface+.027f,z,1.565f,.054f,1.02f,GUN,.018f);
    for(int side:{-1,1}) box(x+side*.75f,surface+.25f,z,.041f,.50f,1.01f,GUN,.018f);
    for(int i=0;i<5;i++){
        float X=x+(i-2)*.281f, h=1.05f+((i+2)%3)*.054f, Y=surface+.056f+h*.5f;
        box(X,Y-.017f,z,.231f,h-.036f,.865f,PAPER);
        for(int side:{-1,1})box(X+.121f*side,Y,z,.015f,h,.943f,cols[i]);
        box(X,Y,z+.45f,.265f,h,.085f,cols[i],.022f);
        box(X,Y+.156f,z+.494f,.185f,.415f,.009f,PAPER);
        for(int k=0;k<4;k++)box(X,Y+.27f-.044f*k,z+.501f,.135f-.023f*(k%2),.016f,.006f,STEEL);
        box(X,Y+.028f,z+.501f,.147f,.055f,.006f,i==1?CORAL:TEAL);
        box(X,Y-.274f,z+.504f,.107f,.107f,.03f,SILVER,.014f);
        box(X,Y-.274f,z+.523f,.065f,.065f,.010f,DARK);
    }
}

void printer(float t){
    const float x=2.12f,z=-3.145f;
    shade(x+.085f,surface+.003f,z+.08f,1.61f,1.24f,.17f,.65f);
    box(x,.432f,z,1.451f,.138f,1.005f,GUN,.048f);
    box(x,.707f,z,1.55f,.50f,1.105f,IVORY,.074f);
    box(x,.672f,z+.554f,1.274f,.213f,.044f,DARK,.019f);
    box(x,1.002f,z,1.53f,.149f,1.105f,TEAL,.051f);
    box(x,1.111f,z-.044f,1.492f,.116f,.951f,IVORY,.042f);
    box(x,1.172f,z-.054f,1.12f,.012f,.731f,PAPER);
    box(x-.395f,1.003f,z+.563f,.426f,.097f,.039f,GLASS,.012f);
    for(int i=0;i<4;i++)box(x+.313f+i*.09f,1.004f,z+.56f,.044f,.043f,.014f,i==3?MINT:SILVER);
    box(x,.576f,z+.905f,1.106f,.066f,.754f,GUN,.022f);
    // 出纸槽中露出的票据，始终用槽口作裁切边。
    const float len=.226f+.625f*ease((t-3.52f)/1.01f);
    box(x,.625f,z+.579f+len*.5f,.888f,.014f,len,PAPER);
    for(int i=0;i<8;i++){
        float depth=len-.071f-.078f*i;
        if(depth>.04f)box(x-.095f,.636f,z+.579f+depth,.554f-.04f*(i%3),.004f,.009f,STEEL);
    }
    shade(x,surface+.005f,z+.888f,1.1f,.66f,.08f,.34f);
}

void keys(float x,float y,float z,float w,float d,int material){
    float dx=w/14.f,dz=d/5.f;
    for(int j=0;j<5;j++) {
        for(int i=0;i<14;i++) {
            float u=x+(i-6.5f)*dx,v=z+(j-2.f)*dz;
            if(j==4 && i>=4 && i<=9){
                if(i==4)box(x,y,v,5.89f*dx,.016f,.82f*dz,material);
                continue;
            }
            if(i==13 && j==2)box(u,y,v,.84f*dx,.016f,.82f*dz,TEAL);
            else box(u,y,v,.858f*dx,.016f,.82f*dz,material);
            if(i>0&&i<13&&j!=4)box(u-dx*.14f,y+.0094f,v-.146f*dz,.19f*dx,.002f,.112f*dz,STEEL);
        }
    }
}

void mouse(float x,float z,float base,int material){
    shade(x+.014f,base+.002f,z+.01f,.283f,.447f,.055f,.61f);
    box(x,base+.031f,z,.251f,.055f,.414f,GUN,.025f);
    box(x,base+.091f,z,.284f,.13f,.44f,material,.064f);
    box(x,base+.1565f,z-.092f,.007f,.003f,.152f,STEEL);
    box(x,base+.162f,z-.053f,.035f,.032f,.088f,DARK,.01f);
}

void calculator(float x,float z){
    shade(x+.024f,surface+.003f,z+.034f,.52f,.736f,.051f,.55f);
    box(x,.414f,z,.52f,.11f,.736f,TEAL,.043f);
    box(x,.47f,z-.220f,.412f,.013f,.144f,GLASS);
    for(int i=0;i<5;i++)box(x+.153f-i*.04f,.478f,z-.223f,.021f,.004f,.058f,SILVER);
    for(int j=0;j<4;j++)for(int i=0;i<4;i++)
        box(x+(i-1.5f)*.112f,.49f,z-.064f+.105f*j,.085f,.051f,.076f,i==3?CORAL:IVORY,.009f);
}

// 实体屏幕上的核验界面。核对完成与报销获批是不同状态。
void screen(float x,float y,float z,float s,float t,float trigger,bool summary=false){
    auto pane=[&](float u,float v,float w,float h,int m,int layer=0){
        box(x+s*u,y+s*v,z+.0035f*s*layer,s*w,s*h,.003f*s,m);
    };
    auto type=[&](int id,float u,float v,float w,float h,int m){
        mark(id,x+s*u,y+s*v,z+.035f*s,w*s,h*s,m,false);
    };
    const bool done=t>=trigger;
    if(summary && done){
        // 回到全景时主屏只留核对结果，两台笔记本照常依次接收。
        pane(0,0,1.927f,1.076f,TEAL);
        pane(0,.407f,1.68f,.018f,GOLD,1);
        pane(0,-.407f,1.68f,.018f,GOLD,1);
        type(13,0,0,1.61f,.491f,WHITE);
        return;
    }
    pane(0,0,1.927f,1.076f,IVORY);
    pane(0,.388f,1.927f,.3f,TEAL,1);
    type(11,-.466f,.387f,classic?.755f:.894f,classic?.176f:.21f,WHITE);
    for(int i=0;i<3;i++)pane(.712f+.072f*i,.39f,.032f,.032f,i==2?LED:SILVER,2);
    pane(-.362f,-.152f,1.092f,.655f,PAPER,1);
    pane(.561f,-.152f,.667f,.655f,done?TEAL:GUN,1);
    for(int i=0;i<3;i++){
        float v=.047f-.186f*i;
        bool filed=t>trigger-.97f+.31f*i;
        pane(-.803f,v,.091f,.091f,filed?TEAL:SILVER,2);
        if(filed)pane(-.803f,v,.04f,.04f,MINT,3);
        pane(-.466f-.037f*(i%2),v+.025f,.423f-.074f*(i%2),.035f,GUN,2);
        pane(-.533f,v-.035f,.288f,.02f,STEEL,2);
        pane(.016f,v,.166f,.034f,filed?TEAL:STEEL,2);
        if(i<2)pane(-.365f,v-.094f,.935f,.007f,SILVER,2);
    }
    if(!done) {
        for(int i=0;i<3;i++){
            float h=.071f+.090f*(.5f+.5f*std::sin(t*7.4f-i*1.42f));
            pane(.561f+(i-1)*.108f,-.006f,.062f,h,AMBER,3);
        }
    } else {
        // 以 2 段轮廓逐笔勾选。按列绘制，正视、斜视均有厚实轮廓。
        float q=ease((t-trigger)/.36f);
        for(int i=0;i<44;i++){
            float u=i/43.f;
            if(u>q)break;
            float v=u<.345f ? -.14f*u/.345f : -.14f+.262f*(u-.345f)/.655f;
            pane(.361f+.402f*u,.004f+v,.0105f,.091f,MINT,3);
        }
    }
    type(done?13:12,.562f,-.323f,classic?.47f:.58f,classic?.146f:.17f,done?WHITE:LED);
}

void notebook(float x,float t,float trigger,int casing) {
    shade(x+.041f,surface+.004f,3.033f,2.04f,1.463f,.098f,.65f);
    shade(x+.044f,surface+.003f,2.144f,1.936f,.139f,.13f,.55f);
    box(x,.395f,2.982f,2.063f,.049f,1.464f,GUN,.022f);
    box(x,.437f,2.975f,2.09f,.062f,1.48f,casing,.029f);
    box(x,.439f,3.715f,.419f,.018f,.004f,STEEL);
    box(x,.47f,2.870f,1.926f,.009f,.733f,DARK);
    keys(x,.481f,2.87f,1.905f,.715f,GUN);
    box(x,.47f,3.458f,.771f,.008f,.372f,STEEL);
    box(x,.476f,3.458f,.749f,.007f,.351f,casing);
    for(int i=0;i<41;i++) box(x+(i-20)*.0435f,.4695f,2.421f,.021f,.004f,.044f,STEEL);
    for(int side:{-1,1})box(x+side*.686f,.476f,2.26f,.343f,.091f,.141f,GUN,.030f);
    box(x,1.11f,2.24f,2.061f,1.277f,.074f,casing,.034f);
    box(x,1.117f,2.279f,2.028f,1.237f,.019f,DARK,.009f);
    box(x,1.694f,2.291f,.03f,.03f,.005f,GUN);
    box(x+.042f,1.694f,2.291f,.011f,.011f,.005f,LED);
    screen(x,1.107f,2.293f,1.0f,t,trigger);
}


void monitor(float t,float trigger,bool live=false,bool summary=false){
    shade(.09f,.384f,-2.333f,1.254f,.491f,.18f,.45f);
    box(0,.422f,-2.628f,.927f,.085f,.607f,STEEL,.035f);
    box(0,.759f,-2.765f,.341f,.708f,.184f,SILVER,.039f);
    box(0,1.62f,-2.72f,2.59f,1.565f,.128f,STEEL,.057f);
    box(0,1.658f,-2.653f,2.54f,1.459f,.026f,DARK,.011f);
    box(0,.918f,-2.654f,2.504f,.114f,.03f,SILVER,.014f);
    box(0,.92f,-2.634f,.117f,.018f,.013f,GUN);
    if(!live)screen(0,1.668f,-2.636f,1.24f,t,trigger,summary);
}
void keyboard(){
    shade(-.122f,.384f,-1.746f,1.855f,.626f,.058f,.49f);
    box(-.152f,.413f,-1.77f,1.858f,.065f,.647f,SILVER,.024f);
    keys(-.152f,.453f,-1.77f,1.782f,.578f,GUN);
}
}
