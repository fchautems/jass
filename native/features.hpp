// Même schéma que features.encode. Les mains des autres joueurs ne sont
// jamais transmises. Seuls les plis joués et les annonces sont publics.
struct Observation {
    uint32_t target, match, multiplier[6], scores[6];
    uint8_t trump, me, dealer, chooser, passed, flags, under;
    uint8_t table, tricks, nHand, nLegal, nShown, stoeck, padding[3];
    uint8_t hand[9], legal[9], played[36], shown[36], end[2];
};
static_assert(sizeof(Observation)==164);
constexpr int width=742, suitWidth=175;
static int offset(int c){ return (c/9)*suitWidth+(c%9)*19; }

static bool encode(const Observation& o, float* x, uint8_t* mask){
    if(!o.target || o.me>3 || o.trump>6 || o.under>2 || o.table>3 ||
       o.tricks>8 || o.nHand>9 || o.nLegal>9 || !o.nLegal || o.nShown>36) return false;
    const bool contract=o.trump<6;
    Rules r{o.trump,0,0,0};
    auto relative=[&](int seat){return (o.me+4-seat)%4;};
    Mask seen=0;
    int length[4]={};
    if(contract){
        for(int c=0;c<36;++c){
            x[offset(c)+14]=r.power(c)/8.f;
            x[offset(c)+15]=r.points(c)/20.f;
        }
    }
    for(int i=0;i<o.nHand;++i){
        int c=o.hand[i];
        if(c>=36) return false;
        x[offset(c)]=1;
        ++length[c/9];
        seen|=bit(c);
    }
    Trick trick;
    for(int i=0;i<4*o.tricks+o.table;++i){
        int code=o.played[i], c=code&63, player=code>>6;
        if(c>=36) return false;
        bool current=i>=4*o.tricks;
        x[offset(c)+(current?6:2)+relative(player)]=1;
        x[offset(c)+16]=(i+1)/36.f;
        seen|=bit(c);
        if(current) trick.add(c,player,r);
    }
    for(int i=0;i<o.nShown;++i){
        int c=o.shown[i]&63;
        if(c>=36) return false;
        x[offset(c)+10+relative(o.shown[i]>>6)]=1;
    }
    for(int i=0;i<o.nLegal;++i){
        int c=o.legal[i];
        if(c>=43 || (contract && c>=36)) return false;
        mask[c]=1;
        if(contract){
            Trick after=trick;
            after.add(c,o.me,r);
            x[offset(c)+1]=1;
            x[offset(c)+17]=after.winner==o.me;
            bool highest=true;
            for(Mask left=suit(c/9)&~seen;left;left&=left-1)
                if(r.power(std::countr_zero(left))>r.power(c)) highest=false;
            x[offset(c)+18]=highest;
        }
    }
    for(int s=0;s<4;++s){
        float* block=x+(s+1)*suitWidth-4;
        block[0]=s==o.trump;
        block[1]=trick.lead==s;
        block[2]=float(o.multiplier[s]/3.);
        block[3]=length[s]/9.f;
    }
    float* g=x+4*suitWidth;
    for(int i=0;i<6;++i){
        double scale=i<2?o.target:i<4?157:200;
        g[i]=float(o.scores[i^(o.me%2)]/scale);
    }
    g[6]=float(o.target/2500.);
    g[7]=float(o.match/100.);
    for(int i=0;i<6;++i) g[8+i]=(o.flags>>i)&1;
    for(int i=4;i<6;++i) g[10+i]=float(o.multiplier[i]/3.);
    g[16]=o.tricks/9.f;
    g[17]=o.table/4.f;
    g[18+o.under]=1;
    g[21]=!contract;
    g[22]=o.trump<4;
    g[23]=o.trump==4;
    g[24]=o.trump==5;
    g[25]=o.passed;
    if(o.dealer<4) g[26+relative(o.dealer)]=1;
    if(o.chooser<4) g[30+relative(o.chooser)]=1;
    for(int seat=0;seat<4;++seat) if(o.stoeck&(1<<seat)) g[34+relative(seat)]=1;
    if(trick.n) g[38+relative(trick.winner)]=1;
    return true;
}

// Tampons de sortie initialisés à zéro par NumPy, un aller-retour par lot.
API int encode_public_v1(const Observation* rows, float* features, uint8_t* legal, int count){
    for(int i=0;i<count;++i)
        if(!encode(rows[i],features+i*width,legal+i*43)) return 0;
    return 1;
}
