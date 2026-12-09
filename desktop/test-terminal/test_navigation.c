// Drive the same window procedure that Windows uses and check every text position.
#include <assert.h>
#include <stdio.h>
#include "app.c"

static int frameWidth=1004, frameHeight=625;
static int textCalls, fills, invalidations;
int GetClientRect(H win,Rect *r){*r=(Rect){0,0,frameWidth,frameHeight};return 1;}
H GetStockObject(int n){return (H)1;}
H CreateSolidBrush(D colour){return (H)2;}
int FillRect(H dc,const Rect *r,H brush){
    assert(r->l>=0&&r->t>=0&&r->r<=frameWidth&&r->b<=frameHeight);
    fills++;
    return 1;
}
H CreateFontW(int height,int b,int c,int d,int e,D f,D g,D h,D i,D j,D k,D l,D m,const wchar_t *name){
    assert(height<=-7);
    return (H)1;
}
H SelectObject(H dc,H object){return (H)1;}
int SetBkMode(H dc,int mode){return 1;}
D SetTextColor(H dc,D colour){return 0;}
int ExtTextOutW(H dc,int x,int y,D flags,const Rect *r,const wchar_t *s,D n,const int *advance){
    for(D i=0;i<n;i++)x+=advance[i];
    assert(x<=frameWidth&&y>=0&&y<frameHeight);
    textCalls++;
    return 1;
}
int DeleteObject(H object){return 1;}
int InvalidateRect(H win,const Rect *r,int erase){invalidations++;return 1;}
H BeginPaint(H win,Paint *ps){return (H)1;}
int EndPaint(H win,const Paint *ps){return 1;}
void PostQuitMessage(int code){}
S DefWindowProcW(H win,D msg,U w,S l){return 0;}

int main(void){
    for(int size=0;size<2;size++){
        if(size){frameWidth=774;frameHeight=510;}
        for(int i=0;i<TOTAL;i++){
            assert(current==i);
            textCalls=fills=0;
            windowProc((H)1,0x318,1,0);
            if(i<SCREEN_COUNT){
                assert(textCalls>=7);
                assert(fills==1+screens[i].boxCount);
            }else{
                assert(textCalls>=pages[i-SCREEN_COUNT].rows);  // every row drawn
                assert(fills>=1);
            }
            windowProc((H)1,0x100,13,0);
            windowProc((H)1,0x100,13,1u<<30);
        }
        assert(current==0);
    }
    windowProc((H)1,0x100,8,0);
    assert(current==TOTAL-1);
    windowProc((H)1,0x100,36,0);
    assert(current==0&&invalidations==2*TOTAL+2);
    printf("Passed %d screen paints at two sizes, Enter cycling, held-key handling, Backspace and Home.\n",TOTAL);
}
