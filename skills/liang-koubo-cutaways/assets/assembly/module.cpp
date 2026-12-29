// Three-part package study. Deterministic CPU ray tracing, no textures or window system.
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>
using namespace std;
const double INF=1e10, EPS=1e-5;
double sat(double x){return clamp(x,0.,1.);}
double ease(double x){x=sat(x);return x*x*x*(10+x*(6*x-15));}
double sq(double x){return x*x;}
struct V{
    double x,y,z;
    double operator[](int i)const{return i==0?x:i==1?y:z;}
    V operator+(V a)const{return {x+a.x,y+a.y,z+a.z};}
    V operator-(V a)const{return {x-a.x,y-a.y,z-a.z};}
    V operator*(V a)const{return {x*a.x,y*a.y,z*a.z};}
    V operator*(double a)const{return {x*a,y*a,z*a};}
    double dot(V a)const{return x*a.x+y*a.y+z*a.z;}
    V cross(V a)const{return {y*a.z-z*a.y,z*a.x-x*a.z,x*a.y-y*a.x};}
    double norm()const{return sqrt(dot(*this));}
    V unit()const{return *this*(1/norm());}
};
V grey(double x){return {x,x,x};}
V mix(V a,V b,double t){return a+(b-a)*t;}
V low(V a,V b){return {min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)};}
V high(V a,V b){return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};}
thread_local unsigned rng;
double random01(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return (rng+.5)/4294967296.;}
V jitter(){return {random01()-.5,random01()-.5,random01()-.5};}

struct Ray{
    V p,d,id;
    Ray(V p,V d):p(p),d(d),id{1/d.x,1/d.y,1/d.z}{}
    V at(double t)const{return p+d*t;}
};
struct Box{
    V lo=grey(INF),hi=grey(-INF);
    double enter(const Ray &r, double limit)const{
        V a=(lo-r.p)*r.id,b=(hi-r.p)*r.id,u=low(a,b),v=high(a,b);
        double t=max(EPS,max(u.x,max(u.y,u.z)));
        return (t<limit && t<=min(v.x,min(v.y,v.z)))?t:INF;
    }
};
enum Finish {GOLD, BRASS, COPPER, TIN, CERAMIC, MASK, CORE, RESIN, WAFER, NICKEL, GRAPHITE, PASTE, CONTACT};
struct Obj{Box box;V p,half;double rad;Finish type;};
struct Hit{double t;V n;const Obj* o;};
struct Node{Box box;int a,b,l=-1,r=-1,axis=0;};
vector<Obj> objects;
vector<Node> tree;
double baseHeight=0;

void part(V center,V size,double rad,Finish mat){
    V half=size*.5;
    objects.push_back({{center-half,center+half},center,half-grey(rad),rad,mat});
}
void ball(V p,double r,Finish m){part(p,grey(2*r),r,m);}
int build(int a,int b){
    Box bounds;
    for(int i=a;i<b;i++){
        bounds.lo=low(bounds.lo,objects[i].box.lo);
        bounds.hi=high(bounds.hi,objects[i].box.hi);
    }
    int id=(int)tree.size();
    tree.push_back({bounds,a,b});
    if(b-a>4){
        V span=bounds.hi-bounds.lo;
        int k=span.x>span.y?0:1;
        if(span.z>span[k]) k=2;
        int mid=(a+b)/2;
        nth_element(objects.begin()+a,objects.begin()+mid,objects.begin()+b,
                    [k](const Obj& x,const Obj& y){return x.p[k]<y.p[k];});
        int l=build(a,mid),r=build(mid,b);
        tree[id].l=l;tree[id].r=r;tree[id].axis=k;
    }
    return id;
}
bool trace(const Ray &ray,Hit &hit,int index=0,bool shadow=false){
    if(tree.empty())return false;
    const Node& n=tree[index];
    if(n.box.enter(ray,hit.t)==INF)return false;
    if(n.l>=0){
        bool rev=ray.d[n.axis]<0;
        bool left=trace(ray,hit,rev?n.r:n.l,shadow);
        if(left&&shadow)return true;
        return trace(ray,hit,rev?n.l:n.r,shadow)||left;
    }
    bool found=false;
    for(int i=n.a;i<n.b;i++){
        const Obj& o=objects[i];
        double t=o.box.enter(ray,hit.t);
        if(t==INF)continue;
        // Convex rounded cuboid. Enter its tight bounds, then intersect tangent planes.
        for(int j=0;j<10&&t<hit.t;j++){
            V q=ray.at(t)-o.p;
            V d=q-low(o.half,high(o.half*(-1),q));
            double dist=d.norm(),slope=-d.dot(ray.d);
            if(slope<=0)break;
            if(dist<=o.rad+EPS*.1){
                if(shadow)return true;
                hit={t,d*(1/dist),&o};found=true;break;
            }
            t+=(dist-o.rad)*dist/slope;
        }
    }
    return found;
}

// A substrate with plated pads, edge decoupling capacitors and a land grid.
void caps(double y,double edge,int count,double pitch,double side,double len){
    for(int i=0;i<count;i++)for(int sign:{-1,1}){
        double x=(i-(count-1)*.5)*pitch;
        auto item=[&](double shift,double l,Finish m,double height){
            for(int swap=0;swap<2;swap++){
                V center={x,y+height*.5,(edge+shift)*sign};
                V size={side,height,l};
                if(swap){std::swap(center.x,center.z);std::swap(size.x,size.z);}
                part(center,size,min(.009,l*.36),m);
            }
        };
        item(0,len*.62,CERAMIC,.052);
        for(int k:{-1,1})item(k*len*.41,len*.2,TIN,.057);
    }
}
void board(){
    for(int i=-10;i<=10;i++)for(int j=-10;j<=10;j++)
        ball({.176*i,.068,.176*j},.068,BRASS);
    part({0,.223,0},{4,.174,4},.048,CORE);
    part({0,.224,0},{4.008,.019,4.008},.009,COPPER);
    part({0,.316,0},{3.986,.035,3.986},.017,MASK);
    caps(.333,1.72,22,.144,.073,.192);
    for(int i=-8;i<=8;i++)for(int j=-8;j<=8;j++)
        part({i*.16,.341,j*.16},{.09,.015,.09},.007,CONTACT);
    for(int a:{-1,1})for(int b:{-1,1}){
        V p={a*1.737,.334,b*1.737};
        for(int j=0;j<3;j++)part(p+V{0,.009*j,0},V{.254-.073*j,.01,.254-.073*j},.004,
                               j==1?RESIN:GOLD);
    }
}
void silicon(double off){
    double y=off+.348;
    for(int i=-8;i<=8;i++)for(int j=-8;j<=8;j++)
        ball({i*.16,y+.048,j*.16},.048,BRASS);
    part({0,y+.147,0},{3,.102,3},.025,RESIN);
    part({0,y+.192,0},{2.99,.014,2.99},.006,BRASS);
    part({0,y+.214,0},{2.98,.036,2.98},.016,GRAPHITE);
    caps(y+.232,1.35,18,.13,.062,.143);
    auto die=[&](double x,double z,double w,double l){
        part({x,y+.256,z},{w+.032,.048,l+.032},.014,BRASS);
        part({x,y+.321,z},{w,.084,l},.017,WAFER);
    };
    die(-.4,0,1.60,2.25);
    for(int i:{-1,1})die(.846,.584*i,.704,1.083);
}
void sink(double off){
    double y=off+.711;
    part({0,y+.02,0},{2.46,.04,2.30},.015,PASTE);
    part({0,y+.12,0},{3.30,.16,3.28},.056,COPPER);
    part({0,y+.235,0},{3.42,.14,3.4},.055,NICKEL);
    part({0,y+.305,0},{3.305,.027,3.28},.013,GRAPHITE);
    for(int i=-11;i<=11;i++){
        double h=.46-.06*pow(abs(i)/11.,6);
        part({i*.142,y+.317+h*.5,0},{.066,h,3.24},.023,NICKEL);
    }
}

double fract(double x){return x-floor(x);}
double cell(double x){return abs(fract(x)-.5);}
double surfaceNoise(double x,double z){return fract(sin(x*127.1+z*311.7)*43758.5453);}
struct Mat{V color;double metal,rough;};
Mat surface(const Obj& o,V q,V n,V view){
    double x=q.x,z=q.z;
    switch(o.type){
        case GOLD:return {{1,.58,.145},.93,.16};
        case BRASS:return {{.86,.46,.145},.88,.21};
        case COPPER:return {{.88,.36,.145},.92,.20};
        case CONTACT:return {{1,.70,.255},.84,.22};
        case TIN:return {{.63,.64,.61},.80,.27};
        case CERAMIC:return {{.21,.14,.085},.32,.42};
        case RESIN:return {{.026,.033,.039},.12,.35};
        case CORE:return {{.028,.093,.074},.28,.32};
        case GRAPHITE:return {{.055,.065,.073},.6,.27};
        case PASTE:return {{.235,.242,.246},.1,.6};
        case NICKEL:{
            double grain=(surfaceNoise(floor((x+q.y*.38)*940),floor(z*9))-.5)*.17;
            return {V{.66,.665,.65}*(1+grain),.88,.225+grain*.3};
        }
        case MASK:{
            // Paired perimeter buses with 45-degree bends and plated vias.
            double u=abs(x),v=abs(z); if(u>v)swap(u,v);
            double s=u+min(.083,max(0.,v-1.375))*.8;
            if(n.y>.9){
                if(v>1.82&&u<1.71&&(cell(v*51)>.32||sq(cell(u*13)) + sq(cell(v*13))<.03))
                    return {{.68,.42,.13},.88,.18};
                if(v>1.35&&v<1.70&&(cell(s*12.5)>.365||cell((s+.026)*12.5)>.41))
                    return {{.18,.34,.237},.68,.28};
            }
            return {{.021,.126,.091},.33,.29};
        }
        case WAFER:{
            if(n.y<.90)return {{.14,.165,.19},.86,.14};
            double u=x/(2*(o.half.x+o.rad))+.5,v=z/(2*(o.half.z+o.rad))+.5;
            double a=cell(u),b=cell(v);
            if(max(a,b)>.477)return {{.10,.125,.15},.81,.16};
            if(max(a,b)>.466)return {{.78,.518,.239},.88,.15};
            double f=u*6,g=v*8;
            double tile=surfaceNoise(floor(f),floor(g));
            double p=fract(f),r=fract(g);
            double thin=sin(8.2*view.x+10.3*view.z+u*1.65-v*.37+tile*.62);
            V tint=mix({.065,.088,.298},{.025,.34,.40},.5+.5*thin);
            if(a<.068||b>.34){
                tint=mix({.112,.058,.174},{.30,.14,.108},tile);
                if(cell(u*85)>.34||cell(v*71)>.427)tint=tint*1.63;
            } else {
                tint=tint*(.6+.88*tile);
                if(p<.31||r<.24)tint=tint*.35;
                if(cell(f*4.0)>.41||cell(g*5.0)>.415)tint=tint*1.54;
                if(p>.65&&r>.47&&tile>.44)tint=tint*.26;
                if(tile<.37&&r<.41)tint=mix(tint,{.18,.124,.056},.48);
                if(tile>.76&&cell(g*7)>.25)tint=tint*.54;
            }
            if(cell(f)>.46||cell(g)>.463)tint={.036,.045,.065};
            if(cell(f)>.493||cell(g)>.495)tint={.38,.285,.16};
            return {tint,.68,.09};
        }
    }
    return {grey(0),0,0};
}

// Four-sided studio with shaped softboxes. The finite white floor receives shadows.
V studio(V r,double rough){
    double s=rough*.4+.01;
    auto strip=[&](double v,double center,double half){return ease((half-abs(v-center))/s+.5);};
    V c=mix({.17,.14,.12},{.98,.97,.94},sat(.55+r.y*.6));
    if(r.y>0){
        c=c+V{1,.93,.80}*(4*strip(r.x,-.54,.19)*strip(r.z,-.37,.615));
        c=c+V{.75,.90,1}*(3.2*strip(r.z,.39,.18)*strip(r.x,.38,.56));
        c=c*(1-.84*strip(r.z,-.73,.09));
    }
    c=c+V{.88,.95,1}*(3.6*strip(r.y,.18,.11)*strip(r.x,.83,.18));
    c=c+V{1,.78,.54}*(2.8*strip(r.x,-.45,.23)*strip(r.y,.065,.10));
    c=c*(1-.80*strip(r.x,.28,.16)*strip(r.y,.1,.84));
    return c;
}
double lit(V p,V dir,double radius=INF){
    Hit h{radius,{},nullptr};
    return trace({p,dir},h,0,true)?0:1;
}
V shade(const Ray& ray,int depth){
    Hit h{INF,{},nullptr};
    double ground=ray.d.y<0?-ray.p.y/ray.d.y:INF;
    h.t=ground;
    if(!trace(ray,h)){
        if(ground==INF)return studio(ray.d,.13);
        V p=ray.at(ground);
        double vignette=exp(-.017*(sq(p.x+2)+sq(p.z-1.5)));
        // Area-averaged receiver. Approximate the penumbra continuously to avoid
        // flicker below the grid of 441 contacts as the virtual camera moves.
        auto penumbra=[&](double s,double dx,double dz){
            return ease((2+s-abs(p.x-dx))/s*.5)*ease((2+s-abs(p.z-dz))/s*.5);
        };
        double contact=exp(-5*baseHeight)*penumbra(.18,.03,.07);
        double soft=exp(-.9*baseHeight)*penumbra(.78+.1*baseHeight,.28,.24);
        double cast=exp(-.25*baseHeight)*penumbra(2.15+.32*baseHeight,.65,.52);
        double ambient=tree.empty()?1.:1.-.39*contact-.275*soft-.14*cast;
        V c=mix({.415,.403,.385},{.88,.789,.652},vignette)*ambient;
        if(depth==0&&p.dot(p)<20&&!tree.empty()){
            V r=ray.d+V{0,-2*ray.d.y,0};
            Hit refl{6,{},nullptr};
            if(trace({p,r},refl))c=mix(c,grey(.085),.058*exp(-sq(refl.t)*.58));
        }
        return c;
    }
    V n=h.n,p=ray.at(h.t),v=ray.d*(-1);
    Mat m=surface(*h.o,p-h.o->p,n,v);
    p=p+n*EPS*3;
    V key=(V{-3.8,7.2,2.5}+jitter()*3.9).unit();
    V fill=(V{4,2,-4.5}+jitter()*2.9).unit();
    double diffuse=.25+.13*n.y;
    if(n.dot(key)>0)diffuse+=.93*n.dot(key)*lit(p,key);
    if(n.dot(fill)>0)diffuse+=.53*n.dot(fill)*lit(p,fill);
    V hemi=(n+jitter()*1.15).unit();
    double ao=lit(p,hemi,.64);
    diffuse*=.46+.54*ao;
    V mirror=ray.d+n*(2*n.dot(v));
    V reflected=studio(mirror,m.rough);
    if(h.o->type==MASK) reflected=mix(reflected,grey(.34),.34);
    if(depth==0){
        V r=(mirror+jitter()*(2*m.rough*m.rough)).unit();
        if(r.dot(n)>0){
            Hit second{7,{},nullptr};
            Ray rr(p,r);
            if(trace(rr,second)){
                Mat m2=surface(*second.o,rr.at(second.t)-second.o->p,second.n,r*(-1));
                reflected=mix(m2.color*.37,reflected,.07);
            }
        }
    }
    double fres=.042+.958*pow(max(0.,1-n.dot(v)),5.);
    V f=mix(grey(fres),mix(m.color,grey(1),fres*.58),m.metal);
    return m.color*((1-m.metal)*diffuse)+f*reflected*(.60+.27*ao+.13*n.y);
}

int main(int argc,char** args){
    if(argc!=9)return 2;
    int w=atoi(args[1]),h=atoi(args[2]),samples=atoi(args[3]);
    double insert=atof(args[4]),cover=atof(args[5]),close=atof(args[6]),time=atof(args[7]);
    if(w<16||h<16||w>8192||h>8192||samples<1||samples>1024)return 2;
    double first=atof(args[8]);
    baseHeight=1.26*(1-ease(first));
    double die=3.12*(1-ease(close/.76))+2.72*(1-ease(insert));
    double lid=die+1.96*(1-ease((close-.24)/.76))+1.25*(1-ease(cover));
    if(first>0){
        board();
        if(baseHeight>0)for(auto &o:objects){
            o.box.lo.y+=baseHeight;o.box.hi.y+=baseHeight;o.p.y+=baseHeight;
        }
    }
    if(insert>0)silicon(die);
    if(cover>0)sink(lid);
    if(!objects.empty())build(0,(int)objects.size());
    double a=.585+.21*(ease(time)-.5);
    double elevation=.487+.235*(1-ease(insert))+.135*ease(close);
    double center=.22+1.42*ease(insert)+.895*ease(cover)-2.125*ease(close);
    V target={0,center,0};
    V forward=V{-sin(a)*cos(elevation),-sin(elevation),-cos(a)*cos(elevation)};
    V right=forward.cross({0,1,0}).unit(),up=right.cross(forward);
    V eye=target-forward*15;
    double view=max(6.25, (5.18+2.38*ease(insert)+1.89*ease(cover)-4.33*ease(close))*w/h);
    vector<unsigned char> image((size_t)w*h*3);
    atomic<int> next{0};
    auto worker=[&](){
        for(int y;(y=next++)<h;){
            for(int x=0;x<w;x++){
                V c={};
                int grid=int(sqrt(samples));
                for(int k=0;k<samples;k++){
                    rng=(y*w+x+1u)*0x9e3779b9u ^ (k+7)*0x85ebca6bu;
                    double u=(x+(k%grid+random01())/grid-.5*w)*view/w;
                    double v=(.5*h-y-((k/grid)%grid+random01())/grid)*view/w;
                    c=c+shade({eye,(forward*15+right*u+up*v).unit()},0);
                }
                auto channel=[&](double t){
                    t=max(0.,t/samples*1.03);
                    t=t*(2.51*t+.03)/(t*(2.43*t+.59)+.14);
                    return (unsigned char)(255*pow(sat(t),.4545)+.5);
                };
                size_t i=((size_t)y*w+x)*3;
                image[i]=channel(c.x);image[i+1]=channel(c.y);image[i+2]=channel(c.z);
            }
        }
    };
    vector<thread> pool;
    for(unsigned i=0;i<min(12u,max(1u,thread::hardware_concurrency()));i++)pool.emplace_back(worker);
    for(auto& t:pool)t.join();
    return fwrite(image.data(),1,image.size(),stdout)==image.size()?0:1;
}
