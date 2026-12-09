#include "win.h"
#include "surfaces.h"
#include "screens.h"
#include "pages.h"

enum { Columns=80, Rows=23, Margin=10, MaxColumns=160 };
#define TOTAL (SCREEN_COUNT+PAGE_COUNT)
static int current;

typedef struct {
    H dc;
    int cellWidth, cellHeight, left, top;
    D foreground;
} Terminal;

// Draws text in exactly this colour (black included).
static void putIn(Terminal t,int col,int row,const wchar_t *text,D colour){
    int advances[MaxColumns];
    int count=length(text);
    if(count>MaxColumns)count=MaxColumns;
    for(int i=0;i<count;i++)advances[i]=t.cellWidth;
    SetTextColor(t.dc,colour);
    ExtTextOutW(t.dc,t.left+col*t.cellWidth,t.top+row*t.cellHeight,0,0,text,count,advances);
}

// Colour 0 means the screen's usual text colour.
static void put(Terminal t,int col,int row,const wchar_t *text,D colour){
    putIn(t,col,row,text,colour?colour:t.foreground);
}

static void drawLines(Terminal t,const Line *line){
    for(;line&&line->text;line++)put(t,line->col,line->row,line->text,line->colour);
}

static void drawBox(Terminal t,WindowBox box){
    Rect area={t.left+box.left*t.cellWidth,t.top+box.top*t.cellHeight,
        t.left+(box.right+1)*t.cellWidth,t.top+(box.bottom+1)*t.cellHeight};
    FillRect(t.dc,&area,GetStockObject(4));
    const wchar_t *border=box.doubleLine?L"╔╗╚╝═║":L"┌┐└┘─│";
    wchar_t edge[Columns+1];
    int width=box.right-box.left;
    for(int i=1;i<width;i++)edge[i]=border[4];
    edge[0]=border[0];edge[width]=border[1];edge[width+1]=0;
    put(t,box.left,box.top,edge,0);
    edge[0]=border[2];edge[width]=border[3];
    put(t,box.left,box.bottom,edge,0);
    wchar_t side[]={border[5],0};
    for(int row=box.top+1;row<box.bottom;row++){
        put(t,box.left,row,side,0);
        put(t,box.right,row,side,0);
    }
}

// One of the made-up pages: each run of cells in one colour drawn in one go, reverse video as a
// block of colour with the letters in the background colour.
static void drawPage(H window,H dc,const Page *page){
    Rect area;
    if(!GetClientRect(window,&area))return;
    H back=CreateSolidBrush(page->colours[0]);
    FillRect(dc,&area,back);
    DeleteObject(back);
    int cellWidth=(area.r-2*Margin)/page->cols;
    int cellHeight=(area.b-2*Margin)/page->rows;
    if(cellWidth<4||cellHeight<7)return;
    Terminal t={dc,cellWidth,cellHeight,Margin,Margin,page->colours[1]};
    int height=clamp(cellWidth*9/5,7,cellHeight-1);
    H face=font(page->face,height,0); // the PC's own smoothing, ClearType on most
    if(!face)return;
    H previous=SelectObject(dc,face);
    SetBkMode(dc,1);
    for(int row=0;row<page->rows;row++){
        const wchar_t *text=page->text[row];
        const char *attr=page->attr[row];
        for(int col=0;col<page->cols;){
            int end=col;
            while(end<page->cols&&attr[end]==attr[col])end++;
            char a=attr[col];
            int inverse=a>='A'&&a<='Z';
            if(inverse)a=(char)(a-'A'+'a');
            D colour=page->colours[a=='b'?2:a=='d'?3:a=='a'?4:1];
            if(inverse){
                Rect cells={t.left+col*cellWidth,t.top+row*cellHeight,t.left+end*cellWidth,t.top+(row+1)*cellHeight};
                H brush=CreateSolidBrush(colour);
                FillRect(dc,&cells,brush);
                DeleteObject(brush);
                colour=page->colours[0];
            }
            wchar_t run[MaxColumns+1];
            int n=0;
            for(int c=col;c<end&&n<MaxColumns;c++)run[n++]=text[c];
            run[n]=0;
            putIn(t,col,row,run,colour); // a reverse-video bar on black has black letters
            col=end;
        }
    }
    SelectObject(dc,previous);
    DeleteObject(face);
}

static void draw(H window,H dc){
    if(current>=SCREEN_COUNT){
        drawPage(window,dc,&pages[current-SCREEN_COUNT]);
        return;
    }
    Rect area;
    if(!GetClientRect(window,&area))return;
    FillRect(dc,&area,GetStockObject(4));
    int cellWidth=(area.r-2*Margin)/Columns;
    int cellHeight=(area.b-2*Margin)/Rows;
    if(cellWidth<4||cellHeight<7)return;
    if(current==SCREEN_COUNT-1){
        cellHeight=cellHeight*3/4; // Compressed rows and small, dim glyphs.
    }
    D green=current==SCREEN_COUNT-1?0x358a3c:0x56ee65;
    Terminal t={dc,cellWidth,cellHeight,Margin,Margin,green};
    int height=clamp(cellWidth*5/3,7,cellHeight-1);
    if(current==SCREEN_COUNT-1)height=height*4/5;
    H face=font(current>=5?L"Lucida Console":L"Consolas",height,current>=5?4:3);
    if(!face)return;
    H previous=SelectObject(dc,face);
    SetBkMode(dc,1);
    const Screen *screen=&screens[current];
    drawLines(t,screen->lines);
    for(int i=0;i<screen->boxCount;i++){
        drawBox(t,screen->boxes[i]);
        drawLines(t,screen->contents[i]);
    }
    put(t,2,21,L"ENTER NEXT   BACKSPACE PREVIOUS   HOME FIRST",0);
    wchar_t page[]=L"SCREEN 1 / 32";
    page[7]=L'1'+current;
    page[11]=L'0'+TOTAL/10;
    page[12]=L'0'+TOTAL%10;
    put(t,64,21,page,0);
    SelectObject(dc,previous);
    DeleteObject(face);
}

static S windowProc(H window,D message,U w,S l){
    switch(message){
        case 0x318: // WM_PRINTCLIENT
        case 0x317: // WM_PRINT
            draw(window,(H)w);
            return 0;
        case 15: {
            Paint ps;
            H dc=BeginPaint(window,&ps);
            draw(window,dc);
            EndPaint(window,&ps);
            return 0;
        }
        case 0x100: // WM_KEYDOWN
            if(w==13||w==8||w==36){
                if((U)l&(1u<<30))return 0; // Require a fresh press for the next screen.
                if(w==13)current=(current+1)%TOTAL;
                if(w==8)current=(current+TOTAL-1)%TOTAL;
                if(w==36)current=0;
                InvalidateRect(window,0,0);
                return 0;
            }
            break;
        case 2:
            PostQuitMessage(0);
            return 0;
    }
    return DefWindowProcW(window,message,w,l);
}

void entry(void){
    SetProcessDpiAwarenessContext(-4);
    H instance=GetModuleHandleW(0);
    Class cls={0};
    cls.name=L"ClearTermStressWindow";
    cls.proc=windowProc;
    cls.style=3;
    cls.instance=instance;
    cls.cursor=LoadCursorW(0,(void*)32512);
    if(!RegisterClassW(&cls))ExitProcess(1);
    H window=CreateWindowExW(0,cls.name,L"Trade Counter Test Terminal",
        0x00cf0000,60,60,1020,665,0,0,instance,0);
    if(!window)ExitProcess(2);
    ShowWindow(window,5);
    Msg msg;
    while(GetMessageW(&msg,0,0,0)>0){
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    ExitProcess(0);
}
