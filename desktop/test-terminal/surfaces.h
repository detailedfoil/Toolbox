static int length(const wchar_t *s){int n=0;while(s[n])n++;return n;}
static H font(const wchar_t *face,int height,int quality){return CreateFontW(-height,0,0,0,400,0,0,0,1,0,0,quality,49,face);}
static int clamp(int x,int lo,int hi){return x<lo?lo:x>hi?hi:x;}
