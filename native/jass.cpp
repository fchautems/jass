// Même numérotation que actions.py : 4 couleurs, As à Six.
#include <algorithm>
#include <bit>
#include <cstdint>
#include <tuple>

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C"
#endif
using Mask = uint64_t;
constexpr Mask bit(int c) { return Mask(1) << c; }
constexpr Mask suit(int s) { return s<4 ? Mask(511) << (9*s) : 0; }
constexpr int power9[]={6,5,4,8,3,7,2,1,0};
constexpr int base[]={11,4,3,2,10,0,0,0,0};
constexpr int squares[]={100,100,100,200,100,150,0,0,0};
struct Rules {
    int trump,cut,under,match;
    int power(int c) const {
        return c/9==trump ? power9[c%9] : trump==5 ? c%9 : 8-c%9;
    }
    int points(int c) const {
        int r=c%9;
        if(c/9==trump && (r==3 || r==5)) return r==3?20:14;
        if(trump>=4 && r==6) return 8;
        if(trump==5 && (r==0 || r==8)) return r==0?0:11;
        return base[r];
    }
};
struct Trick {
    int n=0, lead=-1, best=-1, winner=-1, pts=0;
    void add(int c,int p,const Rules& r) {
        if(!n++) lead=c/9;
        if(best<0 || (c/9==r.trump && best/9!=r.trump) ||
           (c/9==best/9 && r.power(c)>r.power(best))) { best=c; winner=p; }
        pts+=r.points(c);
    }
    Mask legal(Mask h,const Rules& r) const {
        if(!n) return h;
        Mask f=h&suit(lead), t=h&suit(r.trump);
        if(r.trump>=4) return f?f:h;
        if(lead==r.trump) return (t&~bit(9*lead+3))?t:h;
        if(f && !r.cut) return f;
        Mask all=f?f|t:h;
        if(r.under==2 || (r.under==1 && h==t) || best/9!=r.trump) return all;
        Mask ok=all;
        for(;t;t&=t-1) {
            int c=std::countr_zero(t);
            if(r.power(c)<=r.power(best)) ok^=bit(c);
        }
        return ok?ok:all;
    }
};

using Key=std::tuple<int,int,int,int,int>;
int meld(Mask h,int trump,int order,Key& top) {
    int sum=0;
    auto record=[&](int pts,int len,int high,int color){
        sum+=pts;
        top=std::max(top,Key{pts,len,8-high,int(color==trump),-order});
    };
    for(int s=0;s<4;++s) {
        int len=0;
        for(int i=0;i<=9;++i){
            if(i<9 && (h&bit(9*s+i))) ++len;
            else {
                if(len>=3) record(len==3?20:len==4?50:100,len,i-len,s);
                len=0;
            }
        }
    }
    for(int i=0;i<6;++i){
        Mask four=(bit(0)|bit(9)|bit(18)|bit(27))<<i;
        if((h&four)==four) record(squares[i],4,i,-1);
    }
    return sum;
}

// Entrée d'une ligne : 4 mains, entame, contrat, coupe, sous-coupe,
// match, multiplicateur, annonces, stöck, 36 cartes. Sortie : 36 masques,
// 9 gagnants, 9 points de pli, 4 totaux d'annonces, 2 stöck, 2 scores.
static void replay(const Mask* a,Mask* out) {
    Mask h[4]={a[0],a[1],a[2],a[3]};
    int p=int(a[4]);
    Rules r{int(a[5]),int(a[6]),int(a[7]),int(a[8])};
    int total[2]={},wins[2]={},bonus[2]={},owner=-1;
    Key top{};
    for(int i=0;i<4;++i){
        int seat=(p+4-i)%4;
        auto prev=top;
        int m=a[10]?meld(h[seat],r.trump,i,top):0;
        out[54+seat]=m;
        bonus[seat%2]+=m;
        if(prev<top) owner=seat%2;
        if(a[11] && r.trump<4){
            Mask pair=Mask(6)<<(9*r.trump);
            if((h[seat]&pair)==pair) total[seat%2]+=20;
        }
    }
    out[58]=total[0];out[59]=total[1];
    if(owner>=0) total[owner]+=bonus[owner];
    Trick t;
    for(int i=0;i<36;++i){
        out[i]=t.legal(h[p],r);
        int c=int(a[12+i]);
        t.add(c,p,r); h[p]^=bit(c); p=(p+3)%4;
        if(t.n==4){
            p=t.winner;
            out[36+i/4]=p;
            out[45+i/4]=t.pts+(i==35?5:0);
            total[p%2]+=int(out[45+i/4]);
            ++wins[p%2];
            t={};
        }
    }
    for(int k=0;k<2;++k) out[60+k]=a[9]*(total[k]+(wins[k]==9?r.match:0));
}
API void replay_v2(const Mask* input,Mask* output,int n) {
    #pragma omp parallel for schedule(static) if(n>64)
    for(int i=0;i<n;++i) replay(input+48*i,output+62*i);
}

// Alpha-bêta à information complète pour une répartition tirée.
// La valeur est toujours exprimée pour les sièges pairs, hors points déjà acquis.
struct Position {
    Mask h[4];
    Trick table;
    int player, sweep, remaining;
    int play(int c,const Rules& rules){
        h[player]^=bit(c);
        --remaining;
        table.add(c,player,rules);
        player=(player+3)%4;
        if(table.n!=4) return 0;
        player=table.winner;
        int team=player%2;
        if(sweep==2) sweep=team;
        if(sweep!=team) sweep=-1;
        int score=table.pts;
        if(!remaining) score+=5+(sweep>=0?rules.match:0);
        table={};
        return team?-score:score;
    }
};

// Entre deux plis, la répartition racine fixe le propriétaire de chaque
// carte restante. Ne jamais réutiliser ce cache pour un autre tirage.
struct Cache {
    struct Entry {
        Mask key;
        unsigned epoch;
        int lo,hi;
    };
    Entry entries[4096]{};
    unsigned epoch=0;
    void start(){
        if(!++epoch){
            for(auto& e:entries) e.epoch=0;
            ++epoch;
        }
    }
};

static int solve(const Position& p,const Rules& r,int alpha,int beta,Cache& cache){
    if(!p.remaining) return 0;
    if(p.remaining+p.table.n==4){
        Position next=p;
        int result=0;
        while(next.remaining) result=next.play(std::countr_zero(next.h[next.player]),r);
        return result;
    }
    Cache::Entry* slot=nullptr;
    Mask key=0;
    if(!p.table.n){
        Mask cards=p.h[0]|p.h[1]|p.h[2]|p.h[3];
        key=(cards<<4)|(p.player<<2)|(p.sweep+1);
        slot=&cache.entries[(key*0x9e3779b97f4a7c15ULL)>>52];
        if(slot->epoch==cache.epoch && slot->key==key){
            if(slot->lo==slot->hi || slot->lo>=beta) return slot->lo;
            if(slot->hi<=alpha) return slot->hi;
            alpha=std::max(alpha,slot->lo);
            beta=std::min(beta,slot->hi);
        }
    }
    const int low=alpha,high=beta;
    bool maximize=p.player%2==0;
    int best=maximize?-1000000:1000000;
    Mask legal=p.table.legal(p.h[p.player],r);
    while(legal){
        int c=std::countr_zero(legal);
        legal&=legal-1;
        Position next=p;
        int gain=next.play(c,r);
        int value=gain+solve(next,r,alpha-gain,beta-gain,cache);
        if(maximize){ best=std::max(best,value); alpha=std::max(alpha,best); }
        else { best=std::min(best,value); beta=std::min(beta,best); }
        if(alpha>=beta) break;
    }
    if(slot){
        if(slot->epoch!=cache.epoch || slot->key!=key)
            *slot={key,cache.epoch,-1000000,1000000};
        if(best>low) slot->lo=best;
        if(best<high) slot->hi=best;
    }
    return best;
}

// Une ligne par simulation. Le préfixe de pli est déjà absent des mains.
// action = -1 demande la valeur optimale, sinon impose le coup racine.
API void solve_v2(const Mask* hands,const int* args,int* result,int n,int threads){
    #pragma omp parallel for schedule(dynamic,4) num_threads(threads) if(n>=8)
    for(int i=0;i<n;++i){
        const int* a=args+11*i;
        Rules r{a[0],a[1],a[2],a[3]};
        Position p{};
        for(int j=0;j<4;++j){
            p.h[j]=hands[4*i+j];
            p.remaining+=std::popcount(p.h[j]);
        }
        p.player=a[4];
        p.sweep=a[5];
        for(int j=0;j<a[6];++j) p.table.add(a[7+j],(p.player+a[6]-j)%4,r);
        int gain=a[10]<0?0:p.play(a[10],r);
        static thread_local Cache cache;
        cache.start();
        result[i]=gain+solve(p,r,-1000000,1000000,cache);
    }
}

#include "features.hpp"
