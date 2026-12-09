// Narrow declarations for the Windows x64 desktop ABI. All integer widths are explicit.
#include <stdint.h>
#include <stddef.h>
#include <wchar.h>
typedef void* H;
typedef uintptr_t U;
typedef intptr_t S;
typedef uint32_t D;
typedef struct {int x,y;} Point;
typedef struct {int l,t,r,b;} Rect;
typedef struct {H hwnd; D msg; U w; S l; D time; Point pt; D priv;} Msg;
typedef struct {H dc; int erase; Rect paint; int restore,update; unsigned char extra[32];} Paint;
typedef struct {D style; S (*proc)(H,D,U,S); int cls,win; H instance,icon,cursor,brush; const wchar_t *menu,*name;} Class;
typedef struct {D size; int width,height; uint16_t planes,bits; D compression,bytes; int xp,yp; D used,important;} BitmapInfo;
#define API(d,r,n,a) extern r n a;
API(kernel32,H,GetModuleHandleW,(const wchar_t*))
API(kernel32,void,ExitProcess,(D))
API(user32,int,SetProcessDpiAwarenessContext,(S))
API(user32,uint16_t,RegisterClassW,(const Class*))
API(user32,H,CreateWindowExW,(D,const wchar_t*,const wchar_t*,D,int,int,int,int,H,H,H,H))
API(user32,S,DefWindowProcW,(H,D,U,S))
API(user32,int,ShowWindow,(H,int))
API(user32,int,GetMessageW,(Msg*,H,D,D))
API(user32,int,TranslateMessage,(const Msg*))
API(user32,S,DispatchMessageW,(const Msg*))
API(user32,void,PostQuitMessage,(int))
API(user32,H,BeginPaint,(H,Paint*))
API(user32,int,EndPaint,(H,const Paint*))
API(user32,int,FillRect,(H,const Rect*,H))
API(user32,int,InvalidateRect,(H,const Rect*,int))
API(user32,int,GetClientRect,(H,Rect*))
API(user32,H,LoadCursorW,(H,const wchar_t*))
API(gdi32,H,SelectObject,(H,H))
API(gdi32,int,DeleteObject,(H))
API(gdi32,H,CreateFontW,(int,int,int,int,int,D,D,D,D,D,D,D,D,const wchar_t*))
API(gdi32,int,SetBkMode,(H,int))
API(gdi32,D,SetTextColor,(H,D))
API(gdi32,int,ExtTextOutW,(H,int,int,D,const Rect*,const wchar_t*,D,const int*))
API(gdi32,H,GetStockObject,(int))
API(gdi32,H,CreateSolidBrush,(D))
#undef API
_Static_assert(sizeof(wchar_t)==2 && sizeof(Class)==72 && sizeof(Msg)==48 && sizeof(Paint)==72 && sizeof(BitmapInfo)==40,"Windows x64 ABI");
